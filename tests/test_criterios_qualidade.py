import unittest
from fractions import Fraction
from rdflib import URIRef, Graph, RDF, Literal
from scripts import criterios_qualidade as q
from scripts import motor_regras as m
from tests.test_motor_regras import fixture, V, A, O, S


def snap(n=4):
    return m.Snapshot(m.ADS.v,tuple(m.AulaDados(m.ADS[f'a{i}'],m.ADS[f'o{i}'],{}) for i in range(n)),{})


def row(s, state, indices, rule='R04'):
    aa=[s.aulas[i] for i in indices]
    return m.Resultado(rule,state,tuple(a.iri for a in aa),tuple(a.ocorrencia for a in aa),'teste',{})


class QualityContractTests(unittest.TestCase):
    def test_catalogue(self):
        g=Graph().parse(m.ROOT/'ontology/modelo.owl')
        self.assertEqual(set(q.CRITERIOS),{str(c) for x in g.subjects(RDF.type,m.ADS.CriterioQualidade) for c in g.objects(x,m.ADS.codigoCriterio)})
        self.assertEqual(set(q.CRITERIOS.values())-{None}|set(q.VIABILIDADE),set(m.RULES))

    def test_deduplicate_and_precedence(self):
        s=snap(); r=q.agregar(s,'R04',[row(s,q.V,[0,1]),row(s,q.V,[0,2]),row(s,q.I,[0,3]),row(s,q.C,[3])])
        a=r.resumo(); self.assertEqual((a['violacoes_distintas'],a['violacoes_registadas'],a['indeterminadas']),(3,2,1))
        self.assertEqual(a['cobertura'],75); self.assertEqual(a['taxa_incumprimento'],100)

    def test_fraction_and_nonapplicability(self):
        s=snap(5); r=q.agregar(s,'R04',[row(s,q.V,[0]),row(s,q.C,[1,2]),row(s,q.I,[3]),row(s,q.N,[4])]).resumo()
        self.assertEqual(r['elegiveis'],4); self.assertEqual(r['avaliadas'],3)
        self.assertEqual(r['taxa_incumprimento'],Fraction(100,3)); self.assertEqual(r['pontuacao'],Fraction(200,3)); self.assertEqual(r['cobertura'],75)

    def test_missing_and_no_data(self):
        s=snap(2); r=q.agregar(s,'R04',[row(s,q.I,[0])]).resumo()
        self.assertEqual(r['sem_resultado'],1); self.assertEqual(r['cobertura'],0); self.assertIsNone(r['pontuacao'])
        r=q.agregar(s,'R04',[row(s,q.N,[0,1])]).resumo(); self.assertIsNone(r['cobertura']); self.assertIsNone(r['taxa_incumprimento'])

    def test_invalid_result(self):
        s=snap(1)
        for r in (row(s,'bad',[0]),row(s,q.C,[0],'R03'),m.Resultado('R04',q.C,(m.ADS.outside,),(m.ADS.o0,),'',{}),m.Resultado('R04',q.C,(m.ADS.a0,),(m.ADS.o9,),'',{})):
            with self.assertRaises(ValueError): q.agregar(s,'R04',[r])
        with self.assertRaises(ValueError): q.agregar(s,'R04',[row(s,q.C,[0]),row(s,q.N,[0])])

    def test_duplicate_identity(self):
        s=snap(1); bad=m.Snapshot(s.versao,s.aulas+s.aulas,{})
        with self.assertRaises(ValueError): q.agregar(bad,'R04',[])

    def test_coverage_guard(self):
        s=snap(3); a=q.agregar(s,'R04',[row(s,q.C,[0,1]),row(s,q.N,[2])]); b=q.agregar(s,'R04',[row(s,q.V,[0]),row(s,q.C,[1]),row(s,q.N,[2])]); self.assertEqual(q.diferencas_cobertura(a,b),())
        b=q.agregar(s,'R04',[row(s,q.C,[0,2]),row(s,q.N,[1])]); self.assertIn('aplicabilidade-diferente',q.diferencas_cobertura(a,b))
        b=q.agregar(s,'R04',[row(s,q.C,[0]),row(s,q.I,[1]),row(s,q.N,[2])]); self.assertIn('direita-cobertura-incompleta',q.diferencas_cobertura(a,b))
        c=q.agregar(snap(2),'R04',[row(snap(2),q.C,[0,1])]); self.assertIn('ocorrencias-diferentes',q.diferencas_cobertura(a,c))

    def test_absence_not_inferred(self):
        g=fixture(); g.add((A,m.ADS.caracteristicaPedida,Literal('Lab')))
        self.assertEqual(q.ausencia_sala(m.load_snapshot(g,V)).resumo()['conformes'],1)
        g.remove((A,m.ADS.ocorreEm,None)); self.assertEqual(q.ausencia_sala(m.load_snapshot(g,V)).resumo()['indeterminadas'],1)
        g.set((A,m.ADS.caracteristicaPedida,Literal('Não necessita de sala'))); self.assertEqual(q.ausencia_sala(m.load_snapshot(g,V)).resumo()['nao_aplicaveis'],1)

    def test_actual_motor(self):
        g=fixture(); s=m.load_snapshot(g,V); before=set(g)
        for code,rows in m.evaluate(s).items():
            r=q.agregar(s,code,rows).resumo(); self.assertEqual(r['total'],1); self.assertEqual(r['sem_resultado'],0)
        self.assertEqual(set(g),before)

    def test_same_coverage_different_unknown(self):
        s=snap(2); a=q.agregar(s,'R04',[row(s,q.C,[0]),row(s,q.I,[1])]); b=q.agregar(s,'R04',[row(s,q.C,[1]),row(s,q.I,[0])]); self.assertEqual(a.resumo()['cobertura'],b.resumo()['cobertura']); self.assertTrue(q.diferencas_cobertura(a,b))
