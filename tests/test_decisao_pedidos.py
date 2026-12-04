import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from rdflib import RDF,Literal,URIRef,XSD
from scripts.servicos_decisao_pedidos import ADS,DecisaoPedidos,ConflitoAtualizacao,EscritaIncerta,actor_triples,VIGOR,ARCHIVED
from tests.support.verificar_decisao_pedidos import fixture,verify
from scripts.autenticacao import Contas,NaoAutorizado
from scripts.modelo_ontologia import load_model
from scripts.validar_integridade_pedidos import validate_requests
from scripts.validar_integridade_versoes import validate_versions
from scripts.servicos_autorizados import ServicosAutorizados
from tests.test_servicos_atualizacao import Store

class DecisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory();cls.addClassCleanup(tmp.cleanup);cls.root=Path(tmp.name)
        cls.c=Contas(cls.root/'contas.sqlite3');pw='8B-Synthetic-password';cls.c.bootstrap('admin',pw);cls.admin=cls.c.login('admin',pw)
        for name,role in [('a','utilizador'),('b','utilizador'),('m','responsavel_horarios')]:cls.c.criar(cls.admin,'demo-'+name,pw,[role])
        cls.a,cls.b,cls.m=[cls.c.login('demo-'+x,pw) for x in ('a','b','m')];cls.actor=URIRef(cls.c.principal(cls.m).pessoa)
    def setUp(self):
        self.s=Store();self.g=self.s.ds.default_graph;self.catalog=self.root/'catalogo.csv';seed,self.rooms,self.vs,self.lessons,self.o=fixture(self.catalog)
        seed|=actor_triples(self.actor)|{(self.vs[1],ADS.criadaPor,self.actor),(self.vs[2],ADS.criadaPor,self.actor)}
        for t in seed:self.g.add(t)
        self.seed=set(seed);self.svc=DecisaoPedidos(self.c,self.s,self.catalog)
    def submit(self,t=None):return self.svc.submeter(t or self.a,str(self.vs[1]),str(self.lessons[1]),motivo='Ruído',sala_pretendida=str(self.rooms[2]))
    def analyze(self,r=None,t=None):
        r=r or self.submit();return self.svc.analisar(t or self.m,r['pedido'],etag=r['etag'])
    def approve(self,r=None):
        r=r or self.analyze();return self.svc.decidir(self.m,r['pedido'],etag=r['etag'],aprovar=True,sala=str(self.rooms[2]),motivo='Verificado')
    def apply(self,r=None):
        r=r or self.approve();return self.svc.aplicar(self.m,r['pedido'],etag=r['etag'])
    def integrity(self):
        g=load_model()
        for t in self.g:g.add(t)
        self.assertEqual(validate_requests(g),[]);self.assertEqual(validate_versions(g),[])
    def test_complete_and_preservation(self):
        r=self.apply();self.assertEqual(r['estado'],'aplicado');v=URIRef(r['versao_resultante']);a=next(self.g.subjects(ADS.pertenceAVersao,v))
        self.assertEqual(self.g.value(a,ADS.ocorreEm),self.rooms[2]);self.assertEqual(self.g.value(a,ADS.representaOcorrencia),self.o)
        self.assertFalse(list(self.g.objects(a,ADS.lotacaoReportada)));self.assertFalse(list(self.g.objects(a,ADS.caracteristicaReal)))
        self.assertEqual(set(self.g.subjects(ADS.estadoVersao,VIGOR)),{v});self.assertEqual(self.g.value(self.vs[1],ADS.estadoVersao),ARCHIVED)
        self.assertEqual(len(self.svc.analises(self.a,r['pedido'])),3);self.integrity()
        self.assertIsNotNone(ServicosAutorizados(self.c,self.s)._avaliacoes._immutable(v))
        with self.assertRaises(NaoAutorizado):self.apply(r)
    def test_reject(self):
        r=self.analyze();r=self.svc.decidir(self.m,r['pedido'],etag=r['etag'],aprovar=False,motivo='Não necessário');self.assertEqual(r['estado'],'rejeitado');self.integrity()
        self.assertEqual(len(self.svc.analises(self.a,r['pedido'])),1)
    def test_permission_and_stale(self):
        r=self.submit();before=len(self.s.calls)
        with self.assertRaises(NaoAutorizado):self.analyze(r,self.a)
        self.assertEqual(len(self.s.calls),before)
        new=self.analyze(r)
        with self.assertRaises(ConflitoAtualizacao):self.svc.decidir(self.m,new['pedido'],etag=r['etag'],aprovar=True,sala=str(self.rooms[2]),motivo='x')
        with self.assertRaises(NaoAutorizado):self.svc.analises(self.b,r['pedido'])
    def test_capacity_blocks(self):
        r=self.analyze();self.g.set((self.rooms[2],ADS.capacidadeNormal,Literal(1)))
        with self.assertRaises(ConflitoAtualizacao):self.approve(r)
        self.assertEqual(self.svc.obter(self.a,r['pedido'])['estado'],'em-analise')
    def test_revalidate_after_approval(self):
        r=self.approve();self.g.set((self.rooms[2],ADS.capacidadeNormal,Literal(1)))
        with self.assertRaises(ConflitoAtualizacao):self.apply(r)
        self.assertEqual(self.svc.obter(self.a,r['pedido'])['estado'],'aprovado');self.assertEqual(self.g.value(self.vs[1],ADS.estadoVersao),VIGOR)
    def test_unknown_suitability(self):
        r=self.submit();self.g.remove((self.rooms[2],ADS.temCaracteristica,None));r=self.analyze(r)
        self.assertNotEqual(r['analise']['recomendada'],str(self.rooms[2]))
        with self.assertRaises(ConflitoAtualizacao):self.approve(r)
    def test_concurrent_reference(self):
        r=self.analyze();self.s.before_update=lambda:self.g.set((self.rooms[2],ADS.capacidadeNormal,Literal(1)))
        with self.assertRaises(ConflitoAtualizacao):self.approve(r)
        self.assertEqual(self.g.value(URIRef(r['pedido']),ADS.estadoMudancaSala),ADS['pedido-em-analise'])
    def test_second_request_not_reapplied(self):
        r=self.submit();other=self.submit(self.b);r=self.approve(self.analyze(r));other=self.approve(self.analyze(other));self.apply(r)
        with self.assertRaises(ConflitoAtualizacao):self.apply(other)
    def test_no_retry(self):
        r=self.analyze();self.s.fail=True;n=self.s.calls.count('update')
        with self.assertRaises(EscritaIncerta):self.approve(r)
        self.assertEqual(self.s.calls.count('update'),n+1)
    def _second(self,*,same_day=False,room=None):
        from scripts.versoes_horarios import representation_iri
        occurrence=ADS['8b-second-occ'];self.g.add((occurrence,RDF.type,ADS.OcorrenciaAula))
        for v,old in zip(self.vs,self.lessons):
            a=representation_iri(occurrence,v)
            for p,o in self.g.predicate_objects(old):
                if p not in (ADS.representaOcorrencia,ADS.ocorreEm,ADS.dataAula):self.g.add((a,p,o))
            self.g.add((a,ADS.representaOcorrencia,occurrence));self.g.add((a,ADS.ocorreEm,room or self.rooms[1]))
            self.g.add((a,ADS.dataAula,Literal('2030-10-10' if same_day else '2030-10-11',datatype=XSD.date)))
        return occurrence,representation_iri(occurrence,self.vs[1])
    def test_occupied_and_adjacent(self):
        _,other=self._second(same_day=True,room=self.rooms[2]);r=self.analyze()
        by={x['sala']:x for x in r['analise']['alternativas']};self.assertEqual(by[str(self.rooms[2])]['disponibilidade'],'Violação')
        with self.assertRaises(ConflitoAtualizacao):self.approve(r)
        self.g.set((other,ADS.horaInicio,Literal('12:00:00',datatype=XSD.time)));self.g.set((other,ADS.horaFim,Literal('13:00:00',datatype=XSD.time)))
        self.assertEqual(self.approve(r)['estado'],'aprovado')
    def test_ambiguous_occupancy(self):
        _,other=self._second(same_day=True,room=self.rooms[2]);self.g.remove((other,ADS.dataAula,None));r=self.analyze()
        by={x['sala']:x for x in r['analise']['alternativas']};self.assertEqual(by[str(self.rooms[2])]['disponibilidade'],'Indeterminado')
        with self.assertRaises(ConflitoAtualizacao):self.approve(r)
    def test_rebase_preserves_unaffected_occurrence(self):
        from scripts.versoes_horarios import representation_iri
        second,lesson=self._second();r=self.submit();other=self.svc.submeter(self.b,str(self.vs[1]),str(lesson),motivo='Outra aula',sala_pretendida=str(self.rooms[2]))
        r=self.approve(self.analyze(r));other=self.approve(self.analyze(other));r=self.apply(r);other=self.apply(other)
        v=URIRef(other['versao_resultante']);self.assertEqual(other['versao_base_aplicacao'],r['versao_resultante']);self.assertEqual(other['versao'],str(self.vs[1]))
        for o in (self.o,second):self.assertEqual(self.g.value(representation_iri(o,v),ADS.ocorreEm),self.rooms[2])
        self.integrity()
    def test_reject_stale_analysis(self):
        r=self.analyze();self.g.set((self.vs[1],ADS.estadoVersao,ARCHIVED));self.g.set((self.vs[2],ADS.estadoVersao,VIGOR))
        self.assertEqual(self.svc.decidir(self.m,r['pedido'],etag=r['etag'],aprovar=False,motivo='Versão substituída')['estado'],'rejeitado');self.integrity()
    def test_analysis_tamper(self):
        r=self.analyze();a=URIRef(r['analise']['iri']);alt=next(self.g.subjects(ADS.alternativaDaAnalise,a));self.g.set((alt,ADS.capacidadeAlternativa,ADS['validacao-violacao']))
        with self.assertRaises(ConflitoAtualizacao):self.svc.analises(self.a,r['pedido'])
        with self.assertRaises(ConflitoAtualizacao):self.approve(r)
    def test_forced_stage_and_proof(self):
        from unittest.mock import patch
        from scripts.preparacao_variantes import PREFIX
        with patch('scripts.servicos_decisao_pedidos.needs_stage',lambda rows:bool(rows)):
            r=self.apply()
        self.assertFalse(any(str(g.identifier).startswith(PREFIX) and len(g) for g in self.s.ds.graphs()))
        self.integrity();v=URIRef(r['versao_resultante']);svc=ServicosAutorizados(self.c,self.s)
        self.assertIsNotNone(svc._avaliacoes._immutable(v));a=next(self.g.subjects(ADS.pertenceAVersao,v));self.g.set((a,ADS.inscritosTurno,Literal(99)))
        with self.assertRaises(ValueError):svc._avaliacoes._immutable(v)
    def test_manager_identity_reuse(self):
        r=self.analyze();self.assertIn((self.actor,RDF.type,ADS.ResponsavelHorario),self.g)
        self.assertEqual(self.submit(self.m)['autor'],str(self.actor))
        v=ServicosAutorizados(self.c,self.s).criar_variante(self.m,str(self.vs[0]),nome='Outra proposta')
        self.assertEqual(v['autor'],str(self.actor))
    def test_subsequent_proposal_after_application(self):
        r=self.apply();svc=ServicosAutorizados(self.c,self.s);v=svc.criar_variante(self.a,str(self.vs[0]),nome='Nova proposta')
        state=svc.estado_variante(self.a,v['versao']);svc.submeter_variante(self.a,v['versao'],etag=state['etag'])
        state=svc.estado_variante(self.m,v['versao'])
        with self.assertRaises(ConflitoAtualizacao):svc.publicar_versao(self.m,v['versao'],etag=state['etag'])
        self.assertEqual(self.g.value(URIRef(r['versao_resultante']),ADS.estadoVersao),VIGOR)
        self.assertEqual(self.g.value(URIRef(v['versao']),ADS.estadoVersao),ADS['estado-proposta']);self.integrity()
    def test_after_commit_divergence_is_uncertain(self):
        r=self.approve();update=self.s.update
        def changed(query):
            update(query)
            if 'estadoMudancaSala' in query and 'pedido-aplicado' in query:
                self.g.set((URIRef(r['pedido']),ADS.motivoPedido,Literal('Adulterado após escrita')))
        self.s.update=changed
        with self.assertRaises(EscritaIncerta):self.apply(r)
    def test_demo(self):
        result=verify(Store());self.assertEqual(result['aplicados'],1);self.assertEqual(result['diagnosticos_pedidos'],0)

if __name__=='__main__':unittest.main()
