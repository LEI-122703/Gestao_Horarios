import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
from rdflib import Literal, RDF, XSD
from scripts.autenticacao import Contas,NaoAutorizado,NaoAutenticado
from scripts.servicos_variantes import ADS,REG,AUD,Variantes,snapshot,BaseInvalida,ConflitoAtualizacao,EscritaIncerta
from scripts.servicos_autorizados import ServicosAutorizados
from scripts.bases_variantes import inspect,plan
from scripts.validar_integridade_versoes import validate_versions
from tests.test_bases_variantes import fixture,V,A,B,O,P,H
from tests.test_servicos_atualizacao import Store

class VariantTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory(); cls.addClassCleanup(tmp.cleanup)
        cls.c=Contas(Path(tmp.name)/'accounts.sqlite3'); pw='Synthetic-only-6b-password'
        cls.c.bootstrap('admin',pw); cls.admin=cls.c.login('admin',pw)
        cls.author=cls.c.criar(cls.admin,'alice',pw,['utilizador']); cls.alice=cls.c.login('alice',pw)
        cls.other=cls.c.criar(cls.admin,'bob',pw,['utilizador']); cls.bob=cls.c.login('bob',pw)
    def setUp(self):
        self.s=Store(); self.g=self.s.ds.default_graph
        for t in fixture(): self.g.add(t)
        self.g.add((A,ADS.horaInicio,Literal('10:00:00',datatype=XSD.time)))
        self.g.add((A,ADS.horaFim,Literal('11:30:00',datatype=XSD.time)))
        self.g.add((A,ADS.caracteristicaPedida,Literal('Sala normal')))
        self.g.add((A,ADS.inscritosTurno,Literal(20)))
        self.g.add((ADS.room,ADS.recebeAula,A)); self.g.add((ADS.room,RDF.type,ADS.Sala))
        self.g.add((ADS.teacher,ADS.leciona,A)); self.g.add((ADS.teacher,RDF.type,ADS.Professor))
        self.svc=Variantes(self.c,self.s)
    def create(self,token=None): return self.svc.criar(token or self.alice,str(V),nome='Variante teste')
    def new(self,r): return ADS[str(r['versao']).split('#')[-1]]
    def test_create_complete(self):
        before=set(self.g); base=inspect(self.g,V); r=self.create(); v=self.new(r)
        self.assertTrue(before<=set(self.g)); self.assertEqual(r['autor'],self.author)
        self.assertEqual(r['aulas'],2); self.assertEqual(r['estado'],'rascunho')
        for occ,old,new in plan(base,v):
            self.assertEqual(self.g.value(new,ADS.representaOcorrencia),occ)
            if old==A:
                self.assertEqual(self.g.value(new,ADS.ocorreEm),ADS.room)
                self.assertEqual(self.g.value(new,ADS.lecionadaPor),ADS.teacher)
                self.assertEqual(self.g.value(new,ADS.inscritosTurno),Literal(20))
            else: self.assertIsNone(self.g.value(new,ADS.ocorreEm))
        self.assertEqual(len(list(self.s.ds.graph(REG).objects(None,AUD.dados))),1)
        self.assertEqual(self.s.calls.count('update'),1)
    def test_two_authors_and_reuse(self):
        base=inspect(self.g,V); a=self.create(); b=self.create(self.bob); c=self.create()
        self.assertEqual(b['autor'],self.other); self.assertNotEqual(a['versao'],b['versao'])
        targets=[{x[2] for x in plan(base,self.new(r))} for r in (a,b,c)]
        self.assertEqual(len(set.union(*targets)),6)
        self.assertEqual(len(list(self.g.subjects(RDF.type,ADS.OcorrenciaAula))),2)
    def test_denial_before_query(self):
        for token,err in ((None,NaoAutenticado),(self.admin,NaoAutorizado)):
            with self.assertRaises(err): self.svc.criar(token,str(V),nome='x')
        self.assertEqual(self.s.calls,[])
    def test_invalid_name_or_origin(self):
        for name in ('','x\n','a'*121):
            with self.assertRaises(ValueError): self.svc.criar(self.alice,str(V),nome=name)
        with self.assertRaises(ValueError): self.svc.criar(self.alice,str(V)+' > }',nome='x')
        self.assertEqual(self.s.calls,[])
        self.g.set((V,ADS.estadoVersao,ADS['estado-proposta']))
        with self.assertRaises(BaseInvalida): self.create()
        self.assertNotIn('update',self.s.calls)
    def test_no_copy_derived(self):
        self.g.add((A,ADS.temViolacao,ADS.violation)); self.g.add((A,RDF.type,ADS.AulaSobrelotada))
        r=self.create(); new=next(x[2] for x in plan(inspect(self.g,V),self.new(r)) if x[1]==A)
        self.assertIsNone(self.g.value(new,ADS.temViolacao)); self.assertNotIn((new,RDF.type,ADS.AulaSobrelotada),self.g)
    def test_concurrent_value(self):
        self.s.before_update=lambda:self.g.set((A,ADS.inscritosTurno,Literal(21)))
        with self.assertRaises(ConflitoAtualizacao): self.create()
        self.assertEqual(set(self.g.subjects(RDF.type,ADS.VersaoHorario)),{V})
        self.assertFalse(list(self.s.ds.graph(REG)))
    def test_concurrent_removed_value(self):
        self.s.before_update=lambda:self.g.remove((A,ADS.inscritosTurno,None))
        with self.assertRaises(ConflitoAtualizacao): self.create()
        self.assertEqual(set(self.g.subjects(RDF.type,ADS.VersaoHorario)),{V})
    def test_concurrent_new_member(self):
        self.s.before_update=lambda:self.g.add((ADS.extra,ADS.pertenceAVersao,V))
        with self.assertRaises(ConflitoAtualizacao): self.create()
        self.assertEqual(set(self.g.subjects(RDF.type,ADS.VersaoHorario)),{V})
    def test_collision(self):
        fake='a'*32; v=ADS['versaohorario-variante-'+fake]
        self.s.ds.graph(ADS.extra).add((ADS.some,ADS.link,v))
        with patch('scripts.servicos_variantes.uuid4',return_value=SimpleNamespace(hex=fake)):
            with self.assertRaises(ConflitoAtualizacao): self.create()
        self.assertNotIn('update',self.s.calls)
    def test_author_conflict(self):
        actor=ADS[self.author.split('#')[-1]]; self.g.add((actor,RDF.type,ADS.Professor))
        with self.assertRaises(BaseInvalida): self.create()
        self.assertNotIn('update',self.s.calls)
    def test_failure_no_retry(self):
        self.s.fail=True; before=set(self.g)
        with self.assertRaises(EscritaIncerta): self.create()
        self.assertEqual(self.s.calls.count('update'),1); self.assertEqual(set(self.g),before)
    def test_post_commit_failure(self):
        ask=self.s.ask
        def fail(q):
            if 'update' in self.s.calls and str(REG) in q: raise OSError('synthetic read failure')
            return ask(q)
        self.s.ask=fail
        with self.assertRaises(EscritaIncerta): self.create()
        self.assertEqual(self.s.calls.count('update'),1)
        self.assertEqual(len(list(self.s.ds.graph(REG).objects(None,AUD.dados))),1)
    def test_recheck_session(self):
        original=self.s.ask
        # token próprio de teste: não revogar a sessão partilhada da classe
        pw='Synthetic-only-6b-password'; t=self.c.login('alice',pw)
        def revoke(q):
            result=original(q); self.c.logout(t); return result
        self.s.ask=revoke
        with self.assertRaises(NaoAutenticado): self.create(t)
        self.assertNotIn('update',self.s.calls)
    def test_facade(self):
        svc=ServicosAutorizados(self.c,self.s)
        r=svc.criar_variante(self.alice,str(V),nome='Teste')
        self.assertEqual(svc.consultar(self.alice,'aulas',filtros={'versao':r['versao']},total=True)['total'],2)
    def test_historical_sample(self):
        from scripts.gerar_ontologia import build_ontology,ROOT
        p=ROOT/'data/sample'; g,n,_=build_ontology(p/'horarios.csv',p/'salas.csv',limite=10)
        store=Store(); store.ds.default_graph += g
        v=ADS['versaohorario-csv-iscte-2022-2023-s1-original']; before=set(store.ds.default_graph)
        r=Variantes(self.c,store).criar(self.alice,str(v),nome='Amostra de teste')
        self.assertEqual(r['aulas'],n); self.assertTrue(before<=set(store.ds.default_graph))
        self.assertEqual(validate_versions(store.ds.default_graph),[])

    def test_isolated_demo_and_refusal(self):
        from tests.support.verificar_criacao_variantes import verify
        store=Store(); result=verify(store)
        self.assertEqual(result['representacoes_total'],9)
        before=set(store.ds.quads()); calls=store.calls.count('update')
        with self.assertRaises(ValueError): verify(store)
        self.assertEqual(calls,store.calls.count('update')); self.assertEqual(before,set(store.ds.quads()))
    def test_isolated_endpoint(self):
        from tests.support.verificar_criacao_variantes import IsolatedClient,TEST_URL
        from unittest.mock import MagicMock
        s=IsolatedClient(); mock=MagicMock(); mock.__enter__.return_value.read.return_value=b''
        s.opener.open=MagicMock(return_value=mock); s.update('INSERT DATA {}')
        req=s.opener.open.call_args.args[0]
        self.assertEqual(req.full_url,TEST_URL+'/update'); self.assertEqual(req.method,'POST')
        with self.assertRaises(ValueError): s._post('/data','x','text/plain')
