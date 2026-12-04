"""Equivalência, sem limites de tempo dependentes da máquina."""
from collections import defaultdict
from fractions import Fraction
from types import MappingProxyType
from unittest import TestCase
from rdflib import Literal, RDF, XSD
from scripts import servicos_diferencas as d, criterios_qualidade as q
from scripts.bases_variantes import inspect
from scripts.servicos_variantes import snapshot
from tests.support.verificar_criacao_variantes import fixture,V
from tests.test_servicos_atualizacao import Store

class PerformanceEquivalenceTests(TestCase):
    def test_project_matches_previous_normalization(self):
        s=Store()
        for t in fixture(): s.ds.default_graph.add(t)
        base=inspect(s,V);rows=snapshot(s,V)
        # Repeated literals, lexical variations, multiple values, unknown values.
        for m in base.membros:
            rows.add((m.aula,d.ADS.inscritosTurno,Literal('020',datatype=XSD.integer,normalize=False)))
            rows.add((m.aula,d.ADS.caracteristicaPedida,Literal('Sala')))
        by=defaultdict(lambda:defaultdict(set))
        for a,p,o in rows:by[a][p].add(o)
        expected={str(m.ocorrencia):{'aula':str(m.aula),'campos':{str(p).split('#')[-1]:d.value_set(by[m.aula][p]) for p in d.FIELDS}} for m in base.membros}
        actual=d.project(s,V,base,rows=rows)
        self.assertEqual(actual,expected);self.assertEqual(d.digest(actual),d.digest(expected))
        a,b=list(actual.values())[:2];a['campos']['caracteristicaPedida'][0][2]='modificado'
        self.assertEqual(b['campos']['caracteristicaPedida'],list(expected.values())[1]['campos']['caracteristicaPedida'])
        # Não há cache entre operações.
        rows.add((base.membros[0].aula,d.ADS.caracteristicaPedida,Literal('Nova')))
        self.assertNotEqual(d.project(s,V,base,rows=rows),expected)
    def test_summary_exact(self):
        states=MappingProxyType({i:s for i,s in enumerate([q.C,q.C,q.V,q.I,q.N,q.SEM_RESULTADO])})
        m=q.Metrica('R01',states,5,1);actual=m.resumo()
        self.assertEqual([actual[x] for x in ('conformes','violacoes_distintas','indeterminadas','nao_aplicaveis','sem_resultado')],[2,1,1,1,1])
        self.assertEqual(actual['taxa_incumprimento'],Fraction(100,3));self.assertEqual(actual['cobertura'],60);self.assertEqual(actual['pontuacao'],Fraction(200,3))
