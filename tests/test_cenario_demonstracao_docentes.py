import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from rdflib import Graph, RDF, Literal, XSD
from scripts import criar_cenario_demonstracao as d
from scripts import motor_regras as m
from scripts.autenticacao import Contas, NaoAutorizado
from scripts.servicos_variantes import Variantes, REG, AUD
from scripts.bases_variantes import inspect, plan as identity_plan
from tests.test_bases_variantes import fixture,V,A,B,O,P
from tests.test_servicos_atualizacao import Store
ADS=d.ADS

class Remote(Store):
    def construct_triples(self,q): return set(self.ds.query(q).graph)

def activity(g, key, teacher, uc, *, status='Confirmada', coordinator='Não', semester=1, year='2022/2023'):
    a=ADS[key]; g.add((a,RDF.type,ADS.AtividadeDocente)); g.add((teacher,RDF.type,ADS.Professor)); g.add((uc,RDF.type,ADS.UnidadeCurricular))
    for field,v in {'docenteDaAtividade':teacher,'ucReconciliadaAtividade':uc,'estadoCorrespondenciaAtividade':Literal(status),
                    'anoLetivoAtividade':Literal(year),'semestreAtividade':Literal(semester),'indicacaoCoordenacaoAtividade':Literal(coordinator)}.items():
        g.add((a,ADS[field],v))
    return a

class DemoTests(TestCase):
    def setUp(self):
        self.s=Remote(); self.g=self.s.ds.default_graph
        for t in fixture(): self.g.add(t)
        for a,t,u,start,end in [(A,ADS.t1,ADS.u1,'10:00:00','12:00:00'),(B,ADS.t2,ADS.u2,'11:00:00','13:00:00')]:
            self.g.add((a,ADS.temTurno,t)); self.g.add((t,ADS.eDeUnidade,u))
            self.g.add((a,ADS.horaInicio,Literal(start,datatype=XSD.time))); self.g.add((a,ADS.horaFim,Literal(end,datatype=XSD.time)))
        activity(self.g,'act1',ADS.p1,ADS.u1); activity(self.g,'act2',ADS.p1,ADS.u2); activity(self.g,'act3',ADS.p2,ADS.u2)
    def test_plan_and_real_motor(self):
        g=self.g; before=set(g); snap=d.read_snapshot(g,V); c=d.candidates(g,d.YEAR,1); plan=d.plan(snap,c)
        self.assertEqual(plan,d.plan(snap,c)); self.assertEqual(plan['atribuidas'],2); self.assertIsNotNone(plan['introducao'])
        report=d.report(snap,plan)['resultados']; self.assertEqual(report['conflitos']['regras']['R08']['Violação'],1)
        self.assertEqual(report['corrigido']['regras']['R08']['Violação'],0); self.assertEqual(report['corrigido']['regras']['R08']['Conforme'],2)
        self.assertEqual(set(g),before)
    def test_filter_and_remote_equivalence(self):
        g=self.g; activity(g,'amb',ADS.p3,ADS.u2,status='Ambígua'); activity(g,'coord',ADS.p4,ADS.u2,coordinator='Sim')
        activity(g,'sem',ADS.p5,ADS.u2,semester=2); activity(g,'year',ADS.p6,ADS.u2,year='2023/2024')
        x=activity(g,'multi',ADS.p7,ADS.u2); g.add((x,ADS.docenteDaAtividade,ADS.p8))
        self.assertEqual(d.candidates(g,d.YEAR,1)[ADS.u2],{ADS.p1,ADS.p2})
        self.assertEqual(d.candidates(g,d.YEAR,1),d.candidates(self.s,d.YEAR,1))
        self.assertEqual(d.plan(d.read_snapshot(g,V),d.candidates(g,d.YEAR,1)),d.plan(d.read_snapshot(self.s,V),d.candidates(self.s,d.YEAR,1)))
    def test_remote_projection_inverse_scope_and_read_only(self):
        g=self.g
        # Inverse-only links, plus unrelated variant using the same turn.
        g.remove((B,ADS.temTurno,ADS.t2)); g.add((ADS.t2,ADS.temAula,B))
        g.remove((ADS.t2,ADS.eDeUnidade,ADS.u2)); g.add((ADS.u2,ADS.temTurnoDaUnidade,ADS.t2))
        g.add((ADS.p2,ADS.leciona,B))
        other=ADS.otherVersion; outsider=ADS.outsideLesson
        g.add((other,RDF.type,ADS.VersaoHorario)); g.add((outsider,ADS.pertenceAVersao,other))
        g.add((outsider,ADS.temTurno,ADS.t2)); g.add((ADS.p1,ADS.leciona,outsider))
        before=set(g); queries=[]
        original=self.s.construct_triples
        def checked(query):
            queries.append(query)
            self.assertNotIn('UNION',query); self.assertNotIn('VALUES',query)
            return original(query)
        self.s.construct_triples=checked
        self.assertEqual(d.read_snapshot(g,V),d.read_snapshot(self.s,V))
        self.assertEqual(d.candidates(g,d.YEAR,1),d.candidates(self.s,d.YEAR,1))
        self.assertTrue(queries); self.assertNotIn('update',self.s.calls)
        self.assertEqual(set(g),before)

    def test_partial_coverage_and_window(self):
        g=self.g; snap=d.read_snapshot(g,V); plan=d.plan(snap,{ADS.u1:{ADS.p1}})
        self.assertEqual(plan['sem_atribuicao'],1); r=m.evaluate(d.simulate(snap,plan['corrigido']),['R08'])['R08']
        self.assertEqual({x.estado for x in r},{'Indeterminado'})
        window=d.demo_window(V); window['dias']['1']=[['10:00:00','12:00:00']]
        rows=m.evaluate(snap,['R09'],window=m.load_window(window))['R09']; self.assertEqual({x.estado for x in rows},{'Conforme','Violação'})
    def test_authenticated_creation_and_duplicate(self):
        with TemporaryDirectory() as tmp:
            c=Contas(Path(tmp)/'contas.sqlite3'); pw='Synthetic-only-demo-password'; c.bootstrap('admin',pw); admin=c.login('admin',pw)
            c.criar(admin,'gestor',pw,['responsavel_horarios']); token=c.login('gestor',pw)
            c.criar(admin,'aluno',pw,['utilizador']); aluno=c.login('aluno',pw)
            svc=Variantes(c,self.s); snap=d.read_snapshot(self.g,V); planned=d.plan(snap,d.candidates(self.g,d.YEAR,1)); before=set(self.g)
            name=d.PREFIX+'Teste'
            with self.assertRaises(NaoAutorizado): svc.criar(aluno,str(V),nome=name,simulacao=planned['conflitos'])
            with self.assertRaises(ValueError): svc.criar(token,str(V),nome=name,simulacao={str(O):str(ADS.p2)})
            self.assertEqual(set(self.g),before); self.assertNotIn('update',self.s.calls)
            r=svc.criar(token,str(V),nome=name,simulacao=planned['conflitos']); v=ADS[str(r['versao']).split('#')[-1]]
            self.assertTrue(before<=set(self.g)); self.assertEqual(len(list(self.g.subjects(RDF.type,ADS.OcorrenciaAula))),2)
            for occurrence,old,new in identity_plan(inspect(self.g,V),v):
                self.assertEqual(str(self.g.value(new,ADS.lecionadaPor)),planned['conflitos'][str(occurrence)])
                self.assertIsNone(self.g.value(old,ADS.lecionadaPor))
            payload=json.loads(str(next(self.s.ds.graph(REG).objects(None,AUD.dados)))); self.assertTrue(payload['simulacao_docentes']); self.assertEqual(payload['atribuicoes_simuladas'],2)
            after=set(self.g)
            with self.assertRaises(ValueError): svc.criar(token,str(V),nome=name,simulacao=planned['conflitos'])
            self.assertEqual(set(self.g),after)
