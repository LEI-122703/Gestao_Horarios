import tempfile
import unittest
from pathlib import Path
from rdflib import Literal, URIRef, RDF
from scripts import indicadores_qualidade as i, avaliacoes_versionadas as a, publicar_avaliacoes_fuseki as p
from scripts import criterios_qualidade as q
from tests.test_avaliacoes_versionadas import sample,config,V
from tests.test_publicar_avaliacoes_fuseki import Fake
from tests.test_motor_regras import fixture,A,S

class IndicatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        a.register(self.root/'hist',config());a.register(self.root/'hist',config(240));self.rows=a.history(self.root/'hist')
    def export(self,run,rows=None,g=None,version=V):
        a.export(sample() if g is None else g,version,self.rows[:1] if rows is None else rows,run,self.root/'runs');return self.root/'runs'/run
    def test_occurrences_not_blocks(self):
        result=i.calcular(self.export('one')); metric=result.metricas['aulas-excesso-duracao'].resumo()
        self.assertEqual((metric['violacoes_distintas'],metric['violacoes_registadas'],metric['pontuacao']),(2,1,0))
        self.assertEqual(len(result.ocorrencias),2);self.assertIsNone(result.metricas['aulas-sobrelotadas'])
        self.assertIn('R02',result.viabilidade);self.assertIsNone(result.viabilidade['R07'])
    def test_revisions_and_reference(self):
        x=i.calcular(self.export('one')); y=i.calcular(self.export('two',self.rows))
        self.assertEqual(y.metricas['aulas-excesso-duracao'].resumo()['pontuacao'],100)
        self.assertEqual(x.referencias,y.referencias);self.assertEqual(x.ocorrencias,y.ocorrencias)
        self.assertNotEqual(x.proveniencia['configuracao_sha256'],y.proveniencia['configuracao_sha256'])
        self.assertEqual(x.proveniencia['referencia'],y.proveniencia['referencia'])
    def test_immutable_files_and_serial(self):
        dest=self.export('one');before={x.name:x.read_bytes() for x in dest.iterdir()}
        result=i.calcular(dest).resumo();self.assertEqual(result['criterios']['aulas-excesso-duracao']['indicadores']['cobertura']['percentagem'],100)
        self.assertEqual(result['criterios']['aulas-sobrelotadas']['estado'],'nao-executada')
        self.assertIsNone(result['proveniencia']['publicacao']);self.assertEqual(before,{x.name:x.read_bytes() for x in dest.iterdir()})
    def test_tampering(self):
        dest=self.export('one');(dest/'avaliacao.nt').write_bytes(b'')
        with self.assertRaises(ValueError):i.calcular(dest)
    def test_replay_required(self):
        dest=self.export('one');manifest=a.read_json(dest/'manifesto.json');manifest['resumo']['regras']['R02']['Violação']=0
        (dest/'manifesto.json').write_text(a.canonical(manifest),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'reexecução'):i.calcular(dest)
    def test_published_read_only_and_tamper(self):
        dest=self.export('one');client=Fake();info=p.publish(client,dest);counts=client.uploads,client.updates
        result=i.calcular(dest,client=client);self.assertEqual(result.proveniencia['publicacao']['verificacao'],'equivalente');self.assertEqual(counts,(client.uploads,client.updates))
        client.dataset.graph(URIRef(info['grafo'])).add((URIRef('urn:s'),URIRef('urn:p'),Literal('x')))
        with self.assertRaises(ValueError):i.calcular(dest,client=client)
        self.assertEqual(counts,(client.uploads,client.updates))
    def test_unpublished_refused(self):
        with self.assertRaises(ValueError):i.calcular(self.export('one'),client=Fake())
    def test_reference_hash_changes_with_capacity_not_hours(self):
        g=fixture();x=i.referencias(i.m.load_snapshot(g,V));g.set((A,i.ADS.horaFim,Literal('13:00:00',datatype=i.m.XSD.time)))
        self.assertEqual(x,i.referencias(i.m.load_snapshot(g,V)));g.set((S,i.ADS.capacidadeNormal,Literal(80)))
        self.assertNotEqual(x[str(S)],i.referencias(i.m.load_snapshot(g,V))[str(S)])
    def test_partial_and_unknown_scope(self):
        g=fixture();g.remove((A,i.ADS.ocorreEm,None));c=config();c['regras']={'R01':'obrigatoria','R07':'obrigatoria'}
        rows=[a.register(self.root/'other',c)];r=i.calcular(self.export('partial',rows,g));self.assertIsNone(r.metricas['aulas-sobrelotadas'].resumo()['pontuacao']);self.assertEqual(r.metricas['aulas-sem-sala'].resumo()['indeterminadas'],1)
        self.assertEqual(r.proveniencia['ambito']['aulas_sem_semestre_univoco'],1)
        self.assertEqual(r.viabilidade['R07'].resumo()['conformes'],1)
    def test_transport_read_only(self):
        client=i.LeituraPublicacoes();self.assertFalse(client.allow_update);self.assertFalse(hasattr(client,'upload'))
        with self.assertRaises(i.FusekiError):client.update('DELETE WHERE { ?s ?p ?o }')
    def test_all_nine_rules(self):
        c=config();c['regras']={r:'obrigatoria' for r in i.m.RULES}
        rows=[a.register(self.root/'all',c)];g=sample()
        a.export(g,V,rows,'all',self.root/'runs',catalog_path=i.m.ROOT/'data/sample/salas.csv')
        r=i.calcular(self.root/'runs/all')
        self.assertEqual(set(r.viabilidade),set(i.m.RULES))
        self.assertEqual(set(r.metricas),set(q.CRITERIOS))
        self.assertTrue(all(v is not None and v.resumo()['total']==2 and v.resumo()['sem_resultado']==0 for v in r.metricas.values()))
    def test_reference_hash_independent_of_representation(self):
        from tests.test_duracao_regras import add
        from rdflib import Graph
        g=Graph();add(g,'1');first=i.m.load_snapshot(g,V)
        # Same permanent occurrence and references, different representation and version.
        new=i.ADS.v2; old_a=i.ADS.a1; new_a=i.ADS.other_a
        h=Graph()
        for s,p,o in g:
            h.add((new if s==V else new_a if s==old_a else s,p,new if o==V else new_a if o==old_a else o))
        second=i.m.load_snapshot(h,new)
        self.assertEqual(i.referencias(first),i.referencias(second))
        self.assertEqual(set(q.identidades(first).values()),set(q.identidades(second).values()))
        self.assertNotEqual(first.versao,second.versao)
