from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from rdflib import RDF,Literal,XSD
from scripts.servicos_ciclo_versoes import AUD,REG,ADS,PROPOSTA,VIGOR,ARQUIVADA,BaseInvalida,ConflitoAtualizacao,EscritaIncerta
from scripts.servicos_atualizacao import DRAFT,iri
from scripts.autenticacao import Contas,NaoAutorizado,NaoAutenticado
from scripts.servicos_autorizados import ServicosAutorizados
from tests.support.verificar_criacao_variantes import fixture,V
from tests.support.verificar_ciclo_versoes import verify
from scripts.servicos_variantes import snapshot
from scripts.bases_variantes import inspect,plan
from tests.test_servicos_atualizacao import Store

class LifecycleTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory(); cls.addClassCleanup(tmp.cleanup)
        cls.c=Contas(Path(tmp.name)/'accounts.sqlite3'); pw='Synthetic-only-6d-password'
        cls.c.bootstrap('admin',pw); cls.admin=cls.c.login('admin',pw)
        for n,r in [('alice','utilizador'),('bob','utilizador'),('manager','responsavel_horarios')]: cls.c.criar(cls.admin,n,pw,[r])
        cls.alice,cls.bob,cls.manager=[cls.c.login(n,pw) for n in ('alice','bob','manager')]
        s=Store(); g=s.ds.default_graph
        for t in fixture(): g.add(t)
        svc=ServicosAutorizados(cls.c,s); cls.va=svc.criar_variante(cls.alice,str(V),nome='A')['versao']; cls.vb=svc.criar_variante(cls.bob,str(V),nome='B')['versao']
        cls.a,cls.b=map(iri,(cls.va,cls.vb)); cls.lesson=plan(inspect(g,V),cls.va)[0][2]; cls.rows=set(g)
    def setUp(self):
        self.s=Store(); self.g=self.s.ds.default_graph
        for t in self.rows:self.g.add(t)
        self.svc=ServicosAutorizados(self.c,self.s)
    def status(self,v=None):return self.svc.estado_variante(self.manager,v or self.va)
    def submit(self,v=None,t=None,etag=None):
        v=v or self.va;return self.svc.submeter_variante(t or self.alice,v,etag=etag or self.status(v)['etag'])
    def publish(self,v=None,t=None,etag=None):
        v=v or self.va;return self.svc.publicar_versao(t or self.manager,v,etag=etag or self.status(v)['etag'])
    def events(self):return set(self.s.ds.graph(REG).subjects(RDF.type,AUD.Transicao))
    def test_submit_freezes_and_preserves(self):
        before=set(self.g); result=self.submit()
        self.assertEqual(self.g.value(self.a,ADS.estadoVersao),PROPOSTA);self.assertEqual(len(self.events()),1)
        self.assertEqual(before-set(self.g),{(self.a,ADS.estadoVersao,DRAFT)})
        self.assertEqual(set(self.g)-before,{(self.a,ADS.estadoVersao,PROPOSTA)})
        self.assertEqual(result['ator'],self.c.principal(self.alice).pessoa)
        with self.assertRaises(NaoAutorizado):self.svc.estado_edicao(self.alice,self.va,str(self.lesson))
        with self.assertRaises(NaoAutorizado):self.submit()
    def test_publish_replaces_atomically(self):
        self.submit();self.submit(self.vb,self.bob);self.publish(); old=self.status(self.vb)['etag'];self.publish(self.vb,etag=old)
        self.assertEqual(self.g.value(self.a,ADS.estadoVersao),ARQUIVADA);self.assertEqual(self.g.value(self.b,ADS.estadoVersao),VIGOR)
        self.assertEqual(set(self.g.subjects(ADS.estadoVersao,VIGOR)),{self.b});self.assertEqual(len(self.events()),4)
        self.assertEqual(set(self.g)-self.rows,{(self.a,ADS.estadoVersao,ARQUIVADA),(self.b,ADS.estadoVersao,VIGOR)})
    def test_denial_and_original(self):
        for t,e in ((None,NaoAutenticado),(self.admin,NaoAutorizado),(self.alice,NaoAutorizado)):
            with self.assertRaises(e):self.svc.publicar_versao(t,self.va,etag='0'*64)
        self.assertEqual(self.s.calls,[])
        with self.assertRaises(NaoAutorizado):self.submit(t=self.bob)
        with self.assertRaises(NaoAutorizado):self.publish()
        with self.assertRaises(BaseInvalida):self.svc.estado_variante(self.alice,str(V))
        self.assertEqual(set(self.g),self.rows);self.assertEqual(len(self.events()),0)
    def test_stale_content(self):
        etag=self.status()['etag'];self.g.remove((self.lesson,ADS.ocorreEm,None))
        # A primeira ocorrência pode ter sala: mudar explicitamente um campo mutável.
        self.g.set((self.lesson,ADS.horaInicio,Literal('08:00:00',datatype=XSD.time)))
        with self.assertRaises(ConflitoAtualizacao):self.submit(etag=etag)
        self.assertEqual(len(self.events()),0)
    def test_stale_active(self):
        self.submit();self.submit(self.vb,self.bob);etag=self.status(self.vb)['etag'];self.publish()
        with self.assertRaises(ConflitoAtualizacao):self.publish(self.vb,etag=etag)
        self.assertEqual(set(self.g.subjects(ADS.estadoVersao,VIGOR)),{self.a})
    def test_concurrent_state(self):
        self.submit(); self.submit(self.vb,self.bob); etag=self.status()['etag']
        self.s.before_update=lambda:self.g.set((self.b,ADS.estadoVersao,VIGOR))
        with self.assertRaises(ConflitoAtualizacao):self.publish(etag=etag)
        self.assertEqual(set(self.g.subjects(ADS.estadoVersao,VIGOR)),{self.b});self.assertEqual(len(self.events()),2)
    def test_concurrent_content(self):
        etag=self.status()['etag']; self.s.before_update=lambda:self.g.remove((self.lesson,ADS.horaFim,None))
        with self.assertRaises(ConflitoAtualizacao):self.submit(etag=etag)
        self.assertEqual(self.g.value(self.a,ADS.estadoVersao),DRAFT);self.assertFalse(self.events())
    def test_invalid_multiple_active_or_immutable(self):
        self.g.set((self.a,ADS.estadoVersao,VIGOR));self.g.set((self.b,ADS.estadoVersao,VIGOR))
        with self.assertRaises(BaseInvalida):self.status()
        self.g.set((self.a,ADS.estadoVersao,DRAFT));self.g.set((self.b,ADS.estadoVersao,DRAFT));self.g.set((self.lesson,ADS.inscritosTurno,Literal(999)))
        with self.assertRaises(BaseInvalida):self.status()
    def test_failure_no_retry(self):
        etag=self.status()['etag'];self.s.fail=True
        with self.assertRaises(EscritaIncerta):self.submit(etag=etag)
        self.assertEqual(self.s.calls.count('update'),1);self.assertFalse(self.events());self.assertEqual(set(self.g),self.rows)
    def test_demo_and_nonempty_guard(self):
        s=Store(); result=verify(s);self.assertEqual(result['eventos_transicao'],4);self.assertEqual(result['versoes_em_vigor'],1)
        before=set(s.ds.quads());n=s.calls.count('update')
        with self.assertRaises(ValueError):verify(s)
        self.assertEqual(before,set(s.ds.quads()));self.assertEqual(n,s.calls.count('update'))
