"""Configuração, evolução e exportação RDF local; sem Fuseki real."""
import json
import tempfile
from datetime import datetime, timezone
import unittest
from pathlib import Path
from rdflib import Graph, Literal, RDF, XSD
from scripts import avaliacoes_versionadas as a
from scripts.motor_regras import ADS
from tests.test_duracao_regras import add,V


def config(limit=180): return {'regras':{'R02':'obrigatoria'},'limite_duracao':limit,'equivalencias':{},'mancha':None}

def sample():
    g=Graph();add(g,'1',end='12:00:00');add(g,'2','12:00:00','14:00:00');return g

class VersionedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.hist=self.root/'historico';self.out=self.root/'execucoes'
    def revisions(self):
        a.register(self.hist,config());a.register(self.hist,config(240));return a.history(self.hist)
    def test_revision_history(self):
        rows=self.revisions();self.assertEqual(rows[1]['anterior_sha256'],rows[0]['sha256']);self.assertEqual(rows[0]['configuracao']['limite_duracao'],180)
        with self.assertRaises(ValueError):a.register(self.hist,config(240))
        self.assertEqual(a.history(self.hist),rows)
    def test_revision_tampering(self):
        self.revisions();p=self.hist/'revisao-000001.json';row=a.read_json(p);row['configuracao']['limite_duracao']=300;p.write_text(json.dumps(row))
        with self.assertRaises(ValueError):a.history(self.hist)
    def test_gap_and_invalid_config(self):
        self.revisions();(self.hist/'revisao-000001.json').unlink()
        with self.assertRaises(ValueError):a.history(self.hist)
        for bad in [0,True,180.5,'180']:
            with self.assertRaises(ValueError):a.validate_config(config(bad))
        c=config();c['regras']={'R99':'obrigatoria'}
        with self.assertRaises(ValueError):a.validate_config(c)
    def test_duplicate_json_key(self):
        p=self.root/'bad.json';p.write_text('{"a":1,"a":2}')
        with self.assertRaises(ValueError):a.read_json(p)
    def test_evolution_and_rdf_links(self):
        rows=self.revisions();g=sample();before=set(g)
        first,_,f=a.build(g,V,rows[:1],'original');second,_,s=a.build(g,V,rows,'revista')
        self.assertEqual(f['resumo']['regras']['R02']['Violação'],1);self.assertEqual(s['resumo']['regras']['R02']['Conforme'],1)
        self.assertEqual(f['referencia'],s['referencia']);self.assertEqual(set(g),before)
        v=list(first.subjects(RDF.type,ADS.Violacao));self.assertEqual(len(v),1);self.assertEqual(len(list(first.objects(v[0],ADS.violacaoDaAula))),2)
        self.assertEqual(len(list(second.subjects(RDF.type,ADS.Violacao))),0)
        self.assertTrue(all(t in second for t in first if str(t[0]).startswith(str(ADS)+'4f-regra-')))
        self.assertEqual(len(list(second.objects(None,ADS.revisaoAnteriorRegra))),9)
    def test_export_verify_and_no_overwrite(self):
        rows=self.revisions();g=sample();a.export(g,V,rows[:1],'original',self.out)
        p=self.out/'original';before={x.name:x.read_bytes() for x in p.iterdir()}
        self.assertEqual(a.verify_package(p,replay=True)['reexecucao'],'equivalente')
        a.export(g,V,rows,'revista',self.out)
        self.assertEqual(before,{x.name:x.read_bytes() for x in p.iterdir()})
        with self.assertRaises(ValueError):a.export(g,V,rows,'original',self.out)
        (p/'avaliacao.nt').write_bytes(b'')
        with self.assertRaises(ValueError):a.verify_package(p)
    def test_rules_and_catalog_guards(self):
        c=config();c['regras']['R05']='preferencial';rows=[a.register(self.hist,c)]
        with self.assertRaises(ValueError):a.build(sample(),V,rows,'id')
        c=config();c['mancha']={'versao':str(V),'identificador':'x','dias':{}}
        with self.assertRaises(ValueError):a.validate_config(c)
    def test_remote_and_scope(self):
        g=sample();rows=self.revisions()
        class Remote:
            def select(self,q):return g.query(q)
        now=datetime(2030,1,1,tzinfo=timezone.utc)
        local,_,l=a.build(g,V,rows,'id',now=now);remote,_,r=a.build(Remote(),V,rows,'id',now=now)
        self.assertEqual(l,r)
        with self.assertRaises(ValueError):a.build(g,ADS.unknown,rows,'id')
        with self.assertRaises(ValueError):a.export(g,V,rows,'../id',self.out)
    def test_capacity_violation_typed(self):
        from tests.test_motor_regras import fixture,A,S
        g=fixture();g.set((A,ADS.inscritosTurno,Literal(45)))
        c=config();c['regras']={'R01':'obrigatoria'};rows=[a.register(self.hist,c)]
        delta,_,manifest=a.build(g,V,rows,'capacidade')
        v=list(delta.subjects(RDF.type,ADS.ViolacaoCapacidade));self.assertEqual(len(v),1)
        self.assertEqual(delta.value(v[0],ADS.excesso).toPython(),15)
        self.assertEqual(delta.value(v[0],ADS.violacaoNaSala),S)
        self.assertEqual(manifest['resumo']['regras']['R01']['Violação'],1)
    def test_replay_rejects_modified_summary(self):
        rows=self.revisions();a.export(sample(),V,rows[:1],'original',self.out)
        p=self.out/'original';manifest=a.read_json(p/'manifesto.json');manifest['resumo']['regras']['R02']['Violação']=0
        (p/'manifesto.json').write_text(a.canonical(manifest),encoding='utf-8')
        with self.assertRaises(ValueError):a.verify_package(p,replay=True)
    def test_replay_preserves_noncanonical_lexical_form(self):
        from tests.test_motor_regras import fixture,A
        g=fixture();g.set((A,ADS.inscritosTurno,Literal('030',datatype=XSD.integer,normalize=False)))
        c=config();c['regras']={'R01':'obrigatoria'};rows=[a.register(self.hist,c)]
        a.export(g,V,rows,'lexical',self.out)
        self.assertEqual(a.verify_package(self.out/'lexical',replay=True)['reexecucao'],'equivalente')
    def test_all_rules_export(self):
        c=config();c['regras']={r:'obrigatoria' for r in a.m.RULES}
        rows=[a.register(self.hist,c)];g=sample();cat=a.m.ROOT/'data/sample/salas.csv'
        delta,_,manifest=a.build(g,V,rows,'todas',catalog_path=cat)
        self.assertEqual(set(manifest['resumo']['regras']),set(a.m.RULES));self.assertEqual(manifest['diagnosticos'],0)
        self.assertEqual(len(list(delta.subjects(RDF.type,ADS.ExecucaoAvaliacao))),1)

if __name__=='__main__':unittest.main()
