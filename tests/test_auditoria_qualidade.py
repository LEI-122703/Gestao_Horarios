from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from rdflib import RDF, Literal
from tests.support import auditoria_qualidade as f
from tests.support.verificar_comparacao_qualidade import demo_seed, V, ADS
from tests.support.verificar_avaliacoes_variantes import SMALL
from tests.test_avaliacoes_variantes import Local

class Phase7AuditTests(TestCase):
    def source(self):
        source=Local()
        for row in demo_seed():source.dataset.default_graph.add(row)
        return source
    def test_select_deliberate_violation(self):
        source=self.source();before=set(source.dataset.default_graph)
        edit=f.select_edit(source,str(V))
        self.assertEqual(edit['variante_editada'],'A')
        self.assertEqual(f.expected_violations(edit),{'A':1,'B':0})
        self.assertEqual(set(source.dataset.default_graph),before)
    def test_select_repair(self):
        source=self.source();g=source.dataset.default_graph
        aula=ADS['6b-demo-aula-1'];g.set((aula,ADS.inscritosTurno,Literal(31)))
        g.add((ADS['7f-big-room'],RDF.type,ADS.Sala));g.add((ADS['7f-big-room'],ADS.capacidadeNormal,Literal(60)))
        edit=f.select_edit(source,str(V))
        self.assertEqual(edit['variante_editada'],'B');self.assertEqual(f.expected_violations(edit),{'A':1,'B':0})
    def test_policy(self):
        p=f.policy();self.assertEqual(sum(p['pesos'].values()),1);self.assertEqual(p['pesos'][f.CRITERION],1)
        self.assertEqual(p['cobertura_minima_percentagem'],90)
    def test_nonempty_guard(self):
        src=self.source()
        with patch.object(src,'update',side_effect=AssertionError('unexpected write')):
            with self.assertRaises(ValueError):f.guard_empty(src)
    def test_workflow_complete(self):
        src=self.source();g=src.dataset.default_graph
        with TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'before.nt';g.serialize(p,format='nt');before=f.audit.scan(p)
            result,allowed=f.workflow(src,str(V),expected=10,root=root)
            self.assertTrue(result['comparavel']);self.assertEqual(result['escritas_rdf_durante_qualidade'],0)
            self.assertEqual([x['variante'] for x in result['classificacao']],['B','A'])
            self.assertEqual(result['relatorios_persistidos'],1)
            p=root/'after.nt';g.serialize(p,format='nt');f.audit.preserved(before,f.audit.scan(p,baseline=before,allowed=allowed))
    def test_refusal_low_coverage(self):
        src=self.source();g=src.dataset.default_graph
        # A second missing room: exactly eight of ten remain evaluable.
        aula=ADS['6b-demo-aula-3'];g.remove((aula,ADS.ocorreEm,None))
        with TemporaryDirectory() as tmp:
            result,_=f.workflow(src,str(V),expected=10,root=Path(tmp))
            self.assertFalse(result['comparavel']);self.assertEqual(result['classificacao'],[])
            self.assertIn(f.CRITERION+':cobertura-comum-insuficiente',result['motivos'])
            self.assertEqual(result['cobertura_comum']['percentagem'],80.0)
            self.assertEqual(result['relatorios_persistidos'],1)
    def test_no_discriminating_room(self):
        src=self.source();g=src.dataset.default_graph
        g.remove((SMALL,ADS.capacidadeNormal,None))
        before=f.writes(src)
        with self.assertRaisesRegex(ValueError,'Nenhuma alteração'):
            f.select_edit(src,str(V))
        self.assertEqual(f.writes(src),before)
