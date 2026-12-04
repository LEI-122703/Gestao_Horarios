from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from rdflib import RDF, Literal, XSD
from scripts.servicos_diferencas import compare, BaseInvalida, ADS
from scripts.servicos_autorizados import ServicosAutorizados
from scripts.autenticacao import Contas,NaoAutorizado,NaoAutenticado
from tests.support.verificar_criacao_variantes import fixture,V,ROOM
from tests.support.verificar_edicao_variantes import verify,ROOM2,TEACHER
from scripts.servicos_variantes import snapshot
from scripts.bases_variantes import inspect,plan
from tests.test_servicos_atualizacao import Store

class DifferenceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory(); cls.addClassCleanup(tmp.cleanup)
        cls.c=Contas(Path(tmp.name)/'accounts.sqlite3'); pw='Synthetic-only-6c-password'
        cls.c.bootstrap('admin',pw); cls.admin=cls.c.login('admin',pw)
        for n in ('alice','bob'): cls.c.criar(cls.admin,n,pw,['utilizador'])
        cls.alice=cls.c.login('alice',pw); cls.bob=cls.c.login('bob',pw)
        s=Store(); g=s.ds.default_graph
        for t in fixture()|{(ROOM2,RDF.type,ADS.Sala),(TEACHER,RDF.type,ADS.Professor)}: g.add(t)
        svc=ServicosAutorizados(cls.c,s); cls.va=svc.criar_variante(cls.alice,str(V),nome='A')['versao']; cls.vb=svc.criar_variante(cls.bob,str(V),nome='B')['versao']
        base=inspect(g,V); cls.pa=[a for _,_,a in plan(base,cls.va)]; cls.pb=[a for _,_,a in plan(base,cls.vb)]; cls.rows=set(g)
    def setUp(self):
        self.s=Store(); self.g=self.s.ds.default_graph
        for t in self.rows: self.g.add(t)
        self.svc=ServicosAutorizados(self.c,self.s)
    def diff(self,**kwargs): return self.svc.comparar_variantes(self.alice,self.va,self.vb,**kwargs)
    def test_equal_and_read_only(self):
        before=set(self.s.ds.quads()); result=self.diff()
        self.assertEqual((result['alteradas'],result['iguais']),(0,3)); self.assertEqual(result['diferencas'],[])
        self.assertEqual(before,set(self.s.ds.quads())); self.assertNotIn('update',self.s.calls)
    def test_changes_pagination_and_direction(self):
        self.g.set((self.pa[0],ADS.ocorreEm,ROOM2)); self.g.set((self.pb[1],ADS.horaInicio,Literal('09:00:00',datatype=XSD.time)))
        a=self.diff(limite=1); b=self.diff(pagina=2,limite=1); c=self.diff(pagina=3,limite=1)
        self.assertEqual(a['alteradas'],2); self.assertTrue(a['tem_seguinte']); self.assertFalse(b['tem_seguinte']); self.assertEqual(c['diferencas'],[])
        self.assertNotEqual(a['diferencas'][0]['ocorrencia'],b['diferencas'][0]['ocorrencia'])
        self.assertEqual(a['por_campo'],{'horaInicio':1,'ocorreEm':1})
        forward=self.diff(); reverse=compare(self.s,self.vb,self.va)
        for x,y in zip(forward['diferencas'],reverse['diferencas']):
            self.assertEqual(x['aula_esquerda'],y['aula_direita'])
            for k in x['campos']: self.assertEqual(x['campos'][k]['esquerda'],y['campos'][k]['direita'])
    def test_inverse_and_missing(self):
        self.g.remove((self.pa[0],ADS.ocorreEm,None)); self.g.add((ROOM,ADS.recebeAula,self.pa[0])); self.assertEqual(self.diff()['alteradas'],0)
        self.g.remove((ROOM,ADS.recebeAula,self.pa[0])); result=self.diff(); self.assertEqual(result['alteradas'],1)
        self.assertEqual(result['diferencas'][0]['campos']['ocorreEm']['esquerda'],[])
    def test_immutable_and_membership(self):
        self.g.set((self.pa[0],ADS.inscritosTurno,Literal(999)))
        with self.assertRaises(BaseInvalida): self.diff()
        self.g.remove((self.pa[0],ADS.pertenceAVersao,None))
        with self.assertRaises(BaseInvalida): self.diff()
    def test_ambiguous_occurrence_and_parent(self):
        self.g.add((self.pa[0],ADS.representaOcorrencia,ADS.extra))
        with self.assertRaises(BaseInvalida): self.diff()
        self.g.set((ADS[self.va.split('#')[-1]],ADS.derivaDeVersao,ADS.other))
        with self.assertRaises(BaseInvalida): self.diff()
    def test_auth_and_invalid_input(self):
        for t,e in ((None,NaoAutenticado),(self.admin,NaoAutorizado)):
            with self.assertRaises(e): self.svc.comparar_variantes(t,self.va,self.vb)
        for args in ({'pagina':True},{'limite':201},{'pagina':0}):
            with self.assertRaises(ValueError): self.diff(**args)
        with self.assertRaises(ValueError): compare(self.s,self.va,self.va)
        with self.assertRaises(ValueError): compare(self.s,self.va,self.vb+' > }')
        self.assertEqual(self.s.calls,[])
    def test_original_and_hash(self):
        old=compare(self.s,str(V),self.va); self.assertEqual(old['alteradas'],0)
        self.g.add((self.pa[0],ADS.lecionadaPor,TEACHER)); new=compare(self.s,str(V),self.va)
        self.assertEqual(new['alteradas'],1); self.assertEqual(old['sha256_esquerda'],new['sha256_esquerda']); self.assertNotEqual(old['sha256_direita'],new['sha256_direita'])
    def test_demo_and_nonempty_guard(self):
        store=Store(); r=verify(store); self.assertEqual(r['eventos_atualizacao'],3); self.assertEqual(r['alteradas'],2)
        before=set(store.ds.quads()); writes=store.calls.count('update')
        with self.assertRaises(ValueError): verify(store)
        self.assertEqual(before,set(store.ds.quads())); self.assertEqual(writes,store.calls.count('update'))
