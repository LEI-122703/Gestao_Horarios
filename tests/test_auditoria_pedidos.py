from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from rdflib import RDF,RDFS,Literal
from tests.support import auditoria_pedidos as f
from tests.support.verificar_comparacao_qualidade import demo_seed,V,ADS,ROOM,SMALL
from scripts.modelo_ontologia import load_model
from tests.test_avaliacoes_variantes import Local

class Phase8AuditTests(TestCase):
    def fixture(self,root):
        src=Local();g=src.dataset.default_graph
        feature=ADS['8c-demo-feature'];alt=ADS['8c-demo-room']
        seed=demo_seed()|{(feature,RDF.type,ADS.CaracteristicaSala),(feature,RDFS.label,Literal('Projetor')),
                        (alt,RDF.type,ADS.Sala),(alt,ADS.capacidadeNormal,Literal(40)),(alt,RDFS.label,Literal('Alternativa')),
                        (alt,ADS.temCaracteristica,feature),(ROOM,RDFS.label,Literal('Origem')),(ROOM,ADS.temCaracteristica,feature),
                        (SMALL,RDFS.label,Literal('Pequena'))}
        for j in range(10):seed.add((ADS[f'6b-demo-aula-{j}'],ADS.caracteristicaPedida,Literal('Projetor')))
        for t in seed:g.add(t)
        path=root/'catalogo.csv';path.write_text('Edifício;Nome sala;Capacidade Normal;Capacidade Exame;Nº características;Projetor\nTeste;Origem;30;30;1;X\nTeste;Alternativa;40;40;1;X\nTeste;Pequena;10;10;0;\n',encoding='utf-8')
        return src,path,alt
    def test_select_confirmed_and_readonly(self):
        with TemporaryDirectory() as tmp:
            src,path,alt=self.fixture(Path(tmp));before=set(src.dataset.default_graph)
            selected=f.candidate(f.snapshot(src,V),f.query_rows(src,f.room_pattern()),f.m.load_catalog(path))
            self.assertEqual(selected['sala_teste'],str(alt));self.assertEqual(set(src.dataset.default_graph),before)
    def test_no_candidate(self):
        with TemporaryDirectory() as tmp:
            src,path,alt=self.fixture(Path(tmp));src.dataset.default_graph.remove((alt,ADS.temCaracteristica,None))
            with self.assertRaisesRegex(ValueError,'Nenhuma alternativa'):
                f.candidate(f.snapshot(src,V),f.query_rows(src,f.room_pattern()),f.m.load_catalog(path))
            self.assertEqual(src.updates,0)
    def test_nonempty_guard(self):
        with TemporaryDirectory() as tmp:
            src,_,_=self.fixture(Path(tmp))
            with patch.object(src,'update',side_effect=AssertionError('unexpected write')):
                with self.assertRaises(ValueError):f.guard_empty(src)
    def test_workflow_complete(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);src,path,alt=self.fixture(root);g=src.dataset.default_graph
            before=root/'before.nt';g.serialize(before,format='nt');baseline=f.audit.scan(before)
            result,allowed=f.workflow(src,str(V),expected=10,root=root,catalog_path=path)
            self.assertEqual(result['estado'],'aplicado');self.assertEqual(result['ocorrencias_iguais'],9)
            self.assertEqual(result['alteracao']['sala_teste'],str(alt));self.assertEqual(result['operacoes_recusadas'],2)
            self.assertEqual(result['avaliacoes_publicadas'],1)
            after=root/'after.nt';g.serialize(after,format='nt');f.audit.preserved(baseline,f.audit.scan(after,baseline=baseline,allowed=allowed))
            full=load_model()
            for t in g:full.add(t)
            f.validate_final(full)
