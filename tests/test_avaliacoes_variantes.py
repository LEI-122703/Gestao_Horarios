"""6E: guardas de avaliação de variantes e prova integrada em Dataset isolado."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from rdflib import Dataset, Literal, RDF, URIRef, XSD
from scripts import avaliacoes_versionadas as a, publicar_avaliacoes_fuseki as p
from scripts.autenticacao import Contas, NaoAutorizado
from scripts.servicos_autorizados import ServicosAutorizados
from scripts.servicos_ciclo_versoes import AUD, REG, PROPOSTA, VIGOR, ARQUIVADA
from scripts.servicos_atualizacao import DRAFT, iri
from scripts.bases_variantes import inspect, plan
from tests.support.verificar_avaliacoes_variantes import seed_rows, verify, CONFIG, V, SMALL, ADS
from tests.test_publicar_avaliacoes_fuseki import Fake

class Local(Fake):
    def __init__(self):
        self.dataset=Dataset(); self.uploads=0; self.updates=0
    def ask(self,q): return bool(self.dataset.query(q))

class VariantEvaluationTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory(); cls.addClassCleanup(tmp.cleanup)
        cls.c=Contas(Path(tmp.name)/'accounts.sqlite3'); pw='Synthetic-only-6e-password'
        cls.c.bootstrap('admin',pw); cls.admin=cls.c.login('admin',pw)
        for name,role in [('alice','utilizador'),('manager','responsavel_horarios')]: cls.c.criar(cls.admin,name,pw,[role])
        cls.reader,cls.manager=[cls.c.login(n,pw) for n in ('alice','manager')]
        src=Local(); g=src.dataset.default_graph
        for t in seed_rows(): g.add(t)
        svc=ServicosAutorizados(cls.c,src)
        cls.v=svc.criar_variante(cls.reader,str(V),nome='Synthetic proposal')['versao']; cls.node=iri(cls.v)
        cls.lesson=plan(inspect(src,V),cls.v)[0][2]
        svc.atualizar_aula(cls.reader,cls.v,str(cls.lesson),etag=svc.estado_edicao(cls.reader,cls.v,str(cls.lesson))['etag'],alteracoes={'sala':str(SMALL)})
        svc.submeter_variante(cls.reader,cls.v,etag=svc.estado_variante(cls.reader,cls.v)['etag'])
        cls.base=set(g); cls.named={ctx.identifier:set(ctx) for ctx in src.dataset.graphs() if ctx.identifier!=g.identifier}
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);self.path=Path(tmp.name)
        self.s=Local(); self.g=self.s.dataset.default_graph
        for t in self.base:self.g.add(t)
        for name,rows in self.named.items():
            for t in rows:self.s.dataset.graph(name).add(t)
        self.svc=ServicosAutorizados(self.c,self.s,avaliacoes_root=self.path)
        self.svc.registar_configuracao(self.manager,CONFIG,anterior_sha256=None)
    def evaluate(self):return self.svc.avaliar_publicar(self.manager,self.v,revisao=1)
    def test_denial_and_draft(self):
        with patch.object(self.s,'select',side_effect=AssertionError('unexpected query')):
            for token in (self.reader,self.admin):
                with self.assertRaises(NaoAutorizado):self.svc.avaliar_publicar(token,self.v,revisao=1)
        self.g.set((self.node,ADS.estadoVersao,DRAFT))
        with self.assertRaises(NaoAutorizado):self.evaluate()
        self.assertEqual(self.s.uploads,0);self.assertFalse((self.path/'execucoes').exists())
    def test_ambiguous_state(self):
        self.g.add((self.node,ADS.estadoVersao,VIGOR))
        with self.assertRaises(NaoAutorizado):self.evaluate()
        self.assertEqual(self.s.uploads,0)
    def test_missing_submission(self):
        self.s.dataset.graph(REG).remove((None,None,None))
        with self.assertRaisesRegex(ValueError,'submissão'):self.evaluate()
        self.assertEqual(self.s.uploads,0)
    def test_changed_frozen_content(self):
        self.g.set((self.lesson,ADS.horaInicio,Literal('08:00:00',datatype=XSD.time)))
        with self.assertRaisesRegex(ValueError,'submissão'):self.evaluate()
        self.assertEqual(self.s.uploads,0)
    def test_changed_after_export(self):
        original=a.export
        def mutate(*args,**kwargs):
            result=original(*args,**kwargs)
            self.g.set((self.lesson,ADS.horaInicio,Literal('08:00:00',datatype=XSD.time)))
            return result
        with patch.object(a,'export',side_effect=mutate):
            with self.assertRaisesRegex(ValueError,'submissão'):self.evaluate()
        self.assertEqual(self.s.uploads,0)
    def test_shared_reference_changed_after_export(self):
        original=a.export
        def mutate(*args,**kwargs):
            result=original(*args,**kwargs)
            self.g.set((SMALL,ADS.capacidadeNormal,Literal(99)))
            return result
        with patch.object(a,'export',side_effect=mutate):
            with self.assertRaisesRegex(ValueError,'Projeção atual diverge'):self.evaluate()
        self.assertEqual(self.s.uploads,0)
    def test_proposal_and_later_states(self):
        # Real submission exists. States here model the subsequent frozen lifecycle;
        # operational transitions themselves are tested in the 6D suite.
        first=None
        for state in (PROPOSTA,VIGOR,ARQUIVADA):
            self.g.set((self.node,ADS.estadoVersao,state)); before=set(self.g)
            run=self.evaluate(); self.assertEqual(set(self.g),before)
            self.assertEqual(self.svc.resultados_avaliacao(self.reader,run['execucao'])['regras']['R01']['Violação'],1)
            if first is None:first=run
            self.assertEqual(self.s.fingerprint(p.graph_iri(first['grafo']))['sha256_valores_rdf'],first['sha256_valores_rdf'])
        self.assertEqual(len(p.listing(self.s)['execucoes']),3)
        self.assertEqual(self.s.uploads,3)
    def test_demo_and_nonempty_guard(self):
        source=Local(); result=verify(source)
        self.assertEqual(result['R01_violacoes'],{'A':1,'B':0}); self.assertEqual(result['pacotes_verificados'],2)
        self.assertEqual(result['operacoes_recusadas'],3)
        before=set(source.dataset.quads()); n=source.updates
        with self.assertRaises(ValueError):verify(source)
        self.assertEqual(before,set(source.dataset.quads()));self.assertEqual(n,source.updates)
