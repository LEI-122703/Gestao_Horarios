"""5E: authenticated facade, local revisions and publication in synthetic Dataset."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import avaliacoes_versionadas as a, publicar_avaliacoes_fuseki as p
from scripts.autenticacao import Contas, NaoAutenticado, NaoAutorizado
from scripts.servicos_autorizados import ServicosAutorizados
from scripts.servicos_avaliacoes import AuditoriaIncerta
from tests.test_avaliacoes_versionadas import config, V
from tests.test_publicar_avaliacoes_fuseki import Fake
from tests.test_duracao_regras import add

PW='temporary synthetic password only'
ADS=a.ADS

class EvaluationServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory(); cls.addClassCleanup(tmp.cleanup)
        cls.accounts=Contas(Path(tmp.name)/'accounts.sqlite3')
        cls.accounts.bootstrap('admin',PW); cls.admin=cls.accounts.login('admin',PW)
        cls.accounts.criar(cls.admin,'reader',PW,['utilizador']); cls.reader=cls.accounts.login('reader',PW)
        cls.manager_id=cls.accounts.criar(cls.admin,'manager',PW,['responsavel_horarios']); cls.manager=cls.accounts.login('manager',PW)

    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root=Path(tmp.name)
        self.source=Fake(); self.g=self.source.dataset.default_graph
        self.g.add((V,ADS.tipoVersao,ADS['tipo-original-importada']))
        self.g.add((V,ADS.estadoVersao,ADS['estado-arquivada']))
        self.s=ServicosAutorizados(self.accounts,self.source,avaliacoes_root=self.root)

    def register(self,limit=180,previous=None):
        return self.s.registar_configuracao(self.manager,config(limit),anterior_sha256=previous)

    def evaluate(self,n=1): return self.s.avaliar_publicar(self.manager,str(V),revisao=n)

    def test_denial_before_source_or_files(self):
        with patch.object(self.source,'select',side_effect=AssertionError('unexpected query')):
            for call in (lambda:self.s.configuracoes(None),lambda:self.s.historico_avaliacoes(None),lambda:self.s.resultados_avaliacao(None,'x'),lambda:self.s.violacoes_avaliacao(None,'x')):
                with self.assertRaises(NaoAutenticado): call()
            for token in (self.reader,self.admin):
                with self.assertRaises(NaoAutorizado): self.s.registar_configuracao(token,config(),anterior_sha256=None)
                with self.assertRaises(NaoAutorizado): self.s.avaliar_publicar(token,str(V),revisao=1)
            with self.assertRaises(NaoAutorizado): self.s.configuracoes(self.admin)
        self.assertEqual(list(self.root.iterdir()),[]); self.assertEqual(self.source.updates,0)

    def test_revision_creation_cas_and_pending(self):
        first=self.register(); second=self.register(240,first['sha256'])
        with self.assertRaisesRegex(ValueError,'desatualizada'): self.register(300,first['sha256'])
        rows=self.s.configuracoes(self.reader,limite=1)
        self.assertTrue(rows['tem_seguinte']);self.assertFalse(rows['itens'][0]['publicada'])
        self.assertEqual(self.s.configuracoes(self.reader,pagina=2,limite=1)['itens'][0]['sha256'],second['sha256'])
        self.assertEqual(self.source.updates,0)

    def test_evolution_publication_and_audit(self):
        before=set(self.g); first=self.register(); self.register(240,first['sha256'])
        one=self.evaluate(); two=self.evaluate(2)
        self.assertNotEqual(one['execucao'],two['execucao'])
        self.assertEqual(self.s.resultados_avaliacao(self.reader,one['execucao'])['regras']['R02']['Violação'],1)
        self.assertEqual(self.s.resultados_avaliacao(self.reader,two['execucao'])['regras']['R02']['Violação'],0)
        self.assertTrue(all(r['publicada'] for r in self.s.configuracoes(self.reader)['itens']))
        self.assertEqual(set(self.g),before);self.assertEqual(len(self.s.historico_avaliacoes(self.reader)['itens']),2)
        with self.accounts.db() as c:
            rows=list(c.execute('SELECT ator,resultado FROM auditoria WHERE acao=? AND recurso=?',('publicar_avaliacao',one['execucao'])))
        self.assertEqual({(r[0],r[1]) for r in rows},{(self.manager_id,'iniciado'),(self.manager_id,'ok')})

    def test_violation_pagination_and_scope(self):
        for n in range(3): add(self.g,'extra'+str(n),end='14:00:00',turma='Z'+str(n))
        first=self.register(); one=self.evaluate(); run=one['execucao']
        pages=[self.s.violacoes_avaliacao(self.reader,run,pagina=i,limite=2) for i in (1,2,3)]
        self.assertEqual([len(x['itens']) for x in pages],[2,2,0]);self.assertEqual([x['tem_seguinte'] for x in pages],[True,False,False])
        ids=[r['resultado'] for x in pages for r in x['itens']];self.assertEqual(len(ids),len(set(ids)))
        self.assertTrue(all(r['evidencia']['regra']=='R02' for x in pages for r in x['itens']))
        with self.assertRaises(ValueError): self.s.violacoes_avaliacao(self.reader,p.RUN_PREFIX+'unknown')

    def test_published_prefix_without_local_files(self):
        self.register();self.evaluate()
        other=ServicosAutorizados(self.accounts,self.source,avaliacoes_root=self.root/'empty')
        self.assertTrue(other.configuracoes(self.reader)['itens'][0]['publicada'])
        with self.assertRaisesRegex(ValueError,'incompleto'): other.registar_configuracao(self.manager,config(240),anterior_sha256=None)
        self.assertFalse((self.root/'empty').exists())

    def test_incompatible_local_history(self):
        self.register();self.evaluate()
        other=self.root/'other';a.register(other/'configuracoes',config(300))
        service=ServicosAutorizados(self.accounts,self.source,avaliacoes_root=other)
        with self.assertRaisesRegex(ValueError,'bifurcação'): service.configuracoes(self.reader)
        with self.assertRaises(ValueError):service.avaliar_publicar(self.manager,str(V),revisao=1)
        self.assertEqual(self.source.uploads,1)

    def test_draft_rejected_and_missing_revision(self):
        self.register()
        with self.assertRaises(ValueError):self.evaluate(2)
        self.g.set((V,ADS.estadoVersao,ADS['estado-rascunho']))
        with self.assertRaises(NaoAutorizado): self.evaluate()
        self.assertEqual(self.source.uploads,0);self.assertFalse((self.root/'execucoes').exists())

    def test_input_guards_and_no_client_paths(self):
        with patch.object(self.source,'select',side_effect=AssertionError('unexpected query')):
            for v in (0,True,201):
                with self.assertRaises(ValueError):self.s.violacoes_avaliacao(self.reader,p.RUN_PREFIX+'x',limite=v)
            with self.assertRaises(ValueError): self.s.violacoes_avaliacao(self.reader,'x> } INSERT DATA {')
            with self.assertRaises(ValueError): self.s.avaliar_publicar(self.manager,'../local',revisao=1)
            with self.assertRaises(ValueError):self.s.registar_configuracao(self.manager,dict(config(),path='../local'),anterior_sha256=None)
            with self.assertRaises(TypeError):self.s.avaliar_publicar(self.manager,str(V),revisao=1,catalogo='../local')

    def test_session_rechecked_after_export(self):
        self.register(); original=a.export
        # use independent session; revoke it after expensive export but before publication
        token=self.accounts.login('manager',PW)
        def revoke(*args,**kwargs):
            result=original(*args,**kwargs);self.accounts.logout(token);return result
        with patch.object(a,'export',side_effect=revoke):
            with self.assertRaises(NaoAutenticado):self.s.avaliar_publicar(token,str(V),revisao=1)
        self.assertEqual(self.source.uploads,0);self.assertEqual(self.source.updates,0)

    def test_failed_publication_no_retry(self):
        self.register()
        with patch.object(self.source,'update',side_effect=RuntimeError('simulated')) as update:
            with self.assertRaisesRegex(ValueError,'não confirmada'):self.evaluate()
            self.assertEqual(update.call_count,1)
        self.assertEqual(self.source.uploads,1)
        self.assertEqual(len(p.diagnose(self.source)['nao_registados']),1)
        with self.assertRaises(ValueError):self.evaluate()
        self.assertEqual(self.source.uploads,1)

    def test_audit_failure_after_publication(self):
        self.register(); audit=self.s._avaliacoes._audit
        def fail_final(actor,action,resource,result):
            if action=='publicar_avaliacao' and result=='ok': raise OSError('simulated')
            return audit(actor,action,resource,result)
        with patch.object(self.s._avaliacoes,'_audit',side_effect=fail_final):
            with self.assertRaisesRegex(AuditoriaIncerta,'publicada'):self.evaluate()
        self.assertEqual(self.source.uploads,1);self.assertEqual(len(self.s.historico_avaliacoes(self.reader)['itens']),1)

    def test_read_only_backend_not_publicable(self):
        self.register();self.source.allow_update=False
        with self.assertRaisesRegex(ValueError,'Publicador'):self.evaluate()
        self.assertEqual(self.source.uploads,0)
        self.assertFalse((self.root/'execucoes').exists())

if __name__=='__main__': unittest.main()
