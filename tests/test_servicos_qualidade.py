from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from scripts import servicos_qualidade as q
from scripts.autenticacao import Contas,NaoAutorizado,NaoAutenticado
from scripts.servicos_autorizados import ServicosAutorizados
from tests.support.verificar_comparacao_qualidade import prepare,pub
from tests.support.verificar_servicos_qualidade import verify
from tests.test_avaliacoes_variantes import Local

class QualityServiceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory();cls.addClassCleanup(tmp.cleanup);cls.path=Path(tmp.name)
        cls.src=Local();cls.data=prepare(cls.src,cls.path)
        cls.ids=[pub.RUN_PREFIX+x.name for x in cls.data['paths']]
        cls.cfg=cls.data['history'][0]['configuracao']
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);path=Path(tmp.name)
        self.accounts=Contas(path/'accounts.sqlite3');pw='Test-long-password-7e'
        self.accounts.bootstrap('admin',pw);self.admin=self.accounts.login('admin',pw)
        for name,role in [('reader','utilizador'),('manager','responsavel_horarios')]: self.accounts.criar(self.admin,name,pw,[role])
        self.user=self.accounts.login('reader',pw);self.manager=self.accounts.login('manager',pw)
        self.svc=ServicosAutorizados(self.accounts,self.src,avaliacoes_root=self.path/'avaliacoes',politicas_root=path/'policies')
        self.service=self.svc._quality()
    def policy(self):
        head=None
        for row in self.data['history']:
            saved=self.svc.registar_politica_qualidade(self.manager,row['configuracao'],revisao_esperada=row['revisao']-1,anterior_sha256=head);head=saved['sha256']
    def test_denial_before_source(self):
        with patch.object(self.src,'select',side_effect=AssertionError('unexpected query')):
            for call in (lambda:self.svc.politicas_qualidade(self.admin),lambda:self.svc.indicadores_qualidade(self.admin,self.ids[0]),lambda:self.svc.comparar_qualidade(self.admin,self.ids,revisao=1),lambda:self.svc.historico_qualidade(self.admin),lambda:self.svc.relatorio_qualidade(self.admin,'a'*32),lambda:self.svc.registar_politica_qualidade(self.user,self.cfg,revisao_esperada=0,anterior_sha256=None)):
                with self.assertRaises(NaoAutorizado):call()
            with self.assertRaises(NaoAutenticado):self.svc.indicadores_qualidade('fake',self.ids[0])
    def test_policy_history_cas(self):
        self.policy();rows=self.svc.politicas_qualidade(self.user,limite=1);self.assertTrue(rows['tem_seguinte']);self.assertEqual(rows['itens'][0],self.data['history'][0])
        with self.assertRaises(ValueError):self.svc.registar_politica_qualidade(self.manager,self.cfg,revisao_esperada=2,anterior_sha256='wrong')
        self.assertEqual(len(self.svc.politicas_qualidade(self.user)['itens']),2)
    def test_policy_audit_failure(self):
        original=self.accounts.audit
        def fail(db,actor,action,resource,result):
            if result=='ok':raise RuntimeError('audit failed')
            return original(db,actor,action,resource,result)
        with patch.object(self.accounts,'audit',side_effect=fail):
            with self.assertRaises(q.AuditoriaIncerta):self.svc.registar_politica_qualidade(self.manager,self.cfg,revisao_esperada=0,anterior_sha256=None)
        self.assertEqual(len(self.svc.politicas_qualidade(self.user)['itens']),1)
    def test_invalid_inputs_before_source(self):
        self.policy()
        with patch.object(self.src,'select',side_effect=AssertionError('unexpected query')):
            for ids in ([self.ids[0]],self.ids*6,[self.ids[0]]*2,['../x',self.ids[1]],['http://example.org/a',self.ids[1]]):
                with self.assertRaises(ValueError):self.svc.comparar_qualidade(self.user,ids,revisao=1)
            with self.assertRaises(ValueError):self.svc.comparar_qualidade(self.user,self.ids,revisao=True)
            with self.assertRaises(ValueError):self.svc.relatorio_qualidade(self.user,'../x')
    def test_unpublished_and_missing_package(self):
        with self.assertRaisesRegex(ValueError,'não publicada'):self.svc.indicadores_qualidade(self.user,pub.RUN_PREFIX+'nonexistent')
        self.service.packages=self.service.policies/'nonexistent'
        with self.assertRaisesRegex(ValueError,'Pacote local'):self.svc.indicadores_qualidade(self.user,self.ids[0])
    def test_manifest_mismatch(self):
        # Substitute a valid manifest from a different run only in memory.
        original=q.a.read_json
        def changed(path):
            if Path(path)==self.data['paths'][0]/'manifesto.json':return original(self.data['paths'][1]/'manifesto.json')
            return original(path)
        with patch.object(q.a,'read_json',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'Manifesto local'):self.svc.indicadores_qualidade(self.user,self.ids[0])
    def test_indicators_readonly(self):
        counts=self.src.uploads,self.src.updates
        r=self.svc.indicadores_qualidade(self.user,self.ids[0]);self.assertEqual(r['ocorrencias'],10);self.assertEqual(r['proveniencia']['execucao'],self.ids[0]);self.assertEqual(counts,(self.src.uploads,self.src.updates))
    def test_compare_persist_and_reopen(self):
        self.policy();counts=self.src.uploads,self.src.updates
        self.assertEqual(self.svc.historico_qualidade(self.user)['itens'],[])
        strict=self.svc.comparar_qualidade(self.user,self.ids,revisao=1);partial=self.svc.comparar_qualidade(self.manager,self.ids,revisao=2)
        self.assertFalse(strict['relatorio']['comparavel']);self.assertTrue(partial['relatorio']['comparavel'])
        reopened=ServicosAutorizados(Contas(self.accounts.path),self.src,avaliacoes_root=self.path/'avaliacoes',politicas_root=self.service.policies)
        self.assertEqual(reopened.relatorio_qualidade(self.user,partial['id']),partial)
        self.assertTrue(reopened.historico_qualidade(self.user,limite=1)['tem_seguinte']);self.assertEqual(counts,(self.src.uploads,self.src.updates))
        with self.accounts.db() as db:self.assertEqual(db.execute("SELECT COUNT(*) FROM auditoria WHERE acao='comparar_qualidade'").fetchone()[0],2)
    def test_revoked_after_comparison(self):
        self.policy();original=q.c.comparar_pacotes
        def revoke(*args,**kw):
            r=original(*args,**kw);self.accounts.logout(self.user);return r
        with patch.object(q.c,'comparar_pacotes',side_effect=revoke):
            with self.assertRaises(NaoAutenticado):self.svc.comparar_qualidade(self.user,self.ids,revisao=2)
        self.assertEqual(self.svc.historico_qualidade(self.manager)['itens'],[])
    def test_transaction_rollback_on_audit_failure(self):
        self.policy()
        with patch.object(self.accounts,'audit',side_effect=RuntimeError('audit failed')):
            with self.assertRaises(RuntimeError):self.svc.comparar_qualidade(self.user,self.ids,revisao=2)
        self.assertEqual(self.svc.historico_qualidade(self.manager)['itens'],[])
    def test_report_tampering(self):
        self.policy();r=self.svc.comparar_qualidade(self.user,self.ids,revisao=2)
        with self.accounts.db(write=True) as db:db.execute('UPDATE qualidade_relatorios SET autor=? WHERE id=?',('fake',r['id']))
        with self.assertRaisesRegex(ValueError,'Auditoria'):self.svc.relatorio_qualidade(self.manager,r['id'])
        with self.accounts.db(write=True) as db:db.execute('UPDATE qualidade_relatorios SET relatorio=? WHERE id=?',('{}',r['id']))
        with self.assertRaisesRegex(ValueError,'adulterado'):self.svc.relatorio_qualidade(self.manager,r['id'])
    def test_demo_nonempty_guard(self):
        src=Local();r=verify(src);self.assertEqual(r['pontuacoes'],[100.0,89.444444]);self.assertEqual(r['relatorios_persistidos'],2)
        with self.assertRaises(ValueError):verify(src)
