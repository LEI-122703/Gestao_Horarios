"""Testes de unidade do motor; não dependem de Fuseki nem de ficheiros gerados."""
import unittest
from rdflib import Graph, Literal, RDF, XSD
from scripts.motor_regras import ADS, load_snapshot, evaluate, summarize, project

V, V2, A, B, O, S = (ADS[x] for x in ('v', 'v2', 'a', 'b', 'o', 's'))


def fixture():
    g = Graph()
    for s, p, o in ((V,RDF.type,ADS.VersaoHorario),(V2,RDF.type,ADS.VersaoHorario),
                    (A,RDF.type,ADS.Aula),(B,RDF.type,ADS.Aula),(O,RDF.type,ADS.OcorrenciaAula),
                    (A,ADS.pertenceAVersao,V),(B,ADS.pertenceAVersao,V2),
                    (A,ADS.representaOcorrencia,O),(B,ADS.representaOcorrencia,O),
                    (A,ADS.ocorreEm,S),(S,RDF.type,ADS.Sala),
                    (A,ADS.inscritosTurno,Literal(30)),(S,ADS.capacidadeNormal,Literal(30)),
                    (A,ADS.dataAula,Literal('2022-10-10',datatype=XSD.date)),
                    (A,ADS.horaInicio,Literal('10:00:00',datatype=XSD.time)),
                    (A,ADS.horaFim,Literal('12:00:00',datatype=XSD.time))):
        g.add((s,p,o))
    return g


def results(g, version=V):
    return evaluate(load_snapshot(g,version))


class RuleEngineTests(unittest.TestCase):
    def test_isolation_and_no_writes(self):
        g=fixture(); before=set(g)
        s=load_snapshot(g,V); r=evaluate(s)
        self.assertEqual(len(s.aulas),1)
        self.assertEqual(r['R01'][0].aulas,(A,))
        self.assertEqual(r['R01'][0].ocorrencias,(O,))
        self.assertEqual(summarize(s,r)['regras']['R01']['Conforme'],1)
        self.assertEqual(results(g,V2)['R01'][0].estado,'Indeterminado')
        self.assertEqual(set(g),before)
        g.set((S,ADS.capacidadeNormal,Literal(1)))
        self.assertEqual(evaluate(s)['R01'][0].estado,'Conforme')

    def test_capacity_limit_and_excess(self):
        for n,c,state,excess in ((0,0,'Conforme',0),(20,30,'Conforme',0),
                                  (30,30,'Conforme',0),(45,30,'Violação',15),(1,0,'Violação',1)):
            with self.subTest(n=n,c=c):
                g=fixture(); g.set((A,ADS.inscritosTurno,Literal(n))); g.set((S,ADS.capacidadeNormal,Literal(c)))
                r=results(g)['R01'][0]; self.assertEqual(r.estado,state); self.assertEqual(r.evidencia['excesso'],excess)

    def test_capacity_unknown_not_replaced(self):
        for subject,prop in ((A,ADS.ocorreEm),(A,ADS.inscritosTurno),(S,ADS.capacidadeNormal),(S,RDF.type)):
            with self.subTest(prop=prop):
                g=fixture(); g.remove((subject,prop,None)); g.add((A,ADS.lotacaoReportada,Literal(100)))
                self.assertEqual(results(g)['R01'][0].estado,'Indeterminado')

    def test_capacity_invalid_or_multiple(self):
        for term in (Literal(-1),Literal(True),Literal('30'),Literal(1.5)):
            for node,p in ((A,ADS.inscritosTurno),(S,ADS.capacidadeNormal)):
                with self.subTest(term=term,p=p):
                    g=fixture(); g.set((node,p,term)); self.assertEqual(results(g)['R01'][0].estado,'Indeterminado')
        for node,p,v in ((A,ADS.inscritosTurno,Literal(31)),(S,ADS.capacidadeNormal,Literal(31)),(A,ADS.ocorreEm,ADS.other)):
            g=fixture(); g.add((node,p,v)); self.assertEqual(results(g)['R01'][0].estado,'Indeterminado')

    def test_temporal_limits(self):
        for end,state in (('10:00:00','Violação'),('09:59:59','Violação'),('10:00:01','Conforme')):
            g=fixture(); g.set((A,ADS.horaFim,Literal(end,datatype=XSD.time)))
            self.assertEqual(results(g)['R07'][0].estado,state)
        g.remove((A,ADS.dataAula,None)); self.assertEqual(results(g)['R07'][0].estado,'Indeterminado')
        g.set((A,ADS.horaFim,Literal('09:00:00',datatype=XSD.time)))
        self.assertEqual(results(g)['R07'][0].estado,'Violação')

    def test_temporal_unknown_and_ambiguous(self):
        for p in (ADS.dataAula,ADS.horaInicio,ADS.horaFim):
            g=fixture(); g.remove((A,p,None)); self.assertEqual(results(g)['R07'][0].estado,'Indeterminado')
            g=fixture(); g.add((A,p,Literal('outro'))); self.assertEqual(results(g)['R07'][0].estado,'Indeterminado')
        for v in (Literal('10:00:00'),Literal('10:00:00Z',datatype=XSD.time),Literal('10:00:00+01:00',datatype=XSD.time)):
            g=fixture(); g.set((A,ADS.horaInicio,v)); self.assertEqual(results(g)['R07'][0].estado,'Indeterminado')

    def test_scope_and_identity_rejected(self):
        for triple in ((A,ADS.pertenceAVersao,V2),(V2,ADS.incluiAulaNaVersao,A),(B,ADS.pertenceAVersao,V),
                       (A,ADS.representaOcorrencia,ADS.other)):
            g=fixture(); g.add(triple)
            with self.assertRaises(ValueError): load_snapshot(g,V)
        g=fixture(); g.remove((A,ADS.representaOcorrencia,None))
        with self.assertRaises(ValueError): load_snapshot(g,V)
        with self.assertRaises(ValueError): load_snapshot(g,ADS.unknown)
        with self.assertRaises(ValueError): load_snapshot(g,'urn:x> } INSERT DATA {')

    def test_inverse_and_remote_projection(self):
        g=fixture()
        for old,new in (((A,ADS.pertenceAVersao,V),(V,ADS.incluiAulaNaVersao,A)),
                        ((A,ADS.representaOcorrencia,O),(O,ADS.temRepresentacao,A)),
                        ((A,ADS.ocorreEm,S),(S,ADS.recebeAula,A))):
            g.remove(old);g.add(new)
        g.add((A,ADS.temTurno,ADS.t));g.add((ADS.u,ADS.temTurnoDaUnidade,ADS.t))
        class Remote:
            calls=0
            def select(self,q):
                self.calls+=1
                return g.query(q)
        remote=Remote()
        self.assertEqual(set(project(g,V)),set(project(remote,V)))
        self.assertEqual(evaluate(load_snapshot(g,V)),evaluate(load_snapshot(remote,V)))
        self.assertEqual(remote.calls,2)
        self.assertEqual(results(g)['R01'][0].estado,'Conforme')

    def test_rule_selection(self):
        s=load_snapshot(fixture(),V)
        self.assertEqual(set(evaluate(s,['R07'])),{'R07'})
        self.assertEqual(set(evaluate(s,['R02'])),{'R02'})
        for rules in ([],['R99'],['R01','R01']):
            with self.assertRaises(ValueError): evaluate(s,rules)
