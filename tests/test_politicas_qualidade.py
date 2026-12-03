import copy
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from rdflib import URIRef
from scripts import criterios_qualidade as q, politicas_qualidade as p

KEY='aulas-sobrelotadas'


def policy(mode='estrita', threshold=100):
    return {'pesos':{k:int(k==KEY) for k in q.CRITERIOS},'modo':mode,'cobertura_minima_percentagem':threshold}


def metric(*states, key=KEY):
    return q.Metrica(key, MappingProxyType({URIRef(f'urn:test:o{i}'):s for i,s in enumerate(states)}),len(states),states.count(q.V))


class QualityPolicyTests(unittest.TestCase):
    def test_examples(self):
        for mode in p.MODOS:
            config=p.read_json(p.ROOT/f'knowledge/configuracoes/qualidade-demo-{mode}.json')
            self.assertEqual(p.validate_config(config),config)

    def test_weight_validation(self):
        for invalid in (-1,101,True,0.5,'1',None):
            config=policy(); config['pesos'][KEY]=invalid
            with self.assertRaises(ValueError): p.validate_config(config)
        for change in ({'pesos':{}},{'pesos':{k:0 for k in q.CRITERIOS}},{'modo':'desconhecido'},{'cobertura_minima_percentagem':99},{'cobertura_minima_percentagem':True},{'extra':1}):
            with self.assertRaises(ValueError): p.validate_config(dict(policy(),**change))
        for invalid in (0,101,False,90.5):
            with self.assertRaises(ValueError): p.validate_config(policy('intersecao-comum',invalid))

    def test_revision_history(self):
        with tempfile.TemporaryDirectory() as root:
            a=p.register(root,policy(),expected_revision=0)
            before=(Path(root)/'revisao-000001.json').read_bytes()
            b=p.register(root,policy('intersecao-comum',90),expected_revision=1)
            self.assertEqual(b['anterior_sha256'],a['sha256'])
            self.assertEqual(p.history(root),[a,b]); self.assertEqual((Path(root)/'revisao-000001.json').read_bytes(),before)
            self.assertNotEqual(a['sha256'],b['sha256'])
            with self.assertRaises(ValueError): p.register(root,policy(),expected_revision=1)
            with self.assertRaises(ValueError): p.register(root,policy('intersecao-comum',90),expected_revision=2)
            self.assertEqual(p.history(root),[a,b])

    def test_tampering_gap_and_duplicate_json(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root); p.register(root,policy(),expected_revision=0); p.register(root,policy('intersecao-comum',90),expected_revision=1)
            path=root/'revisao-000002.json'; original=path.read_text(); row=json.loads(original); row['configuracao']['pesos'][KEY]=2; path.write_text(json.dumps(row))
            with self.assertRaises(ValueError): p.history(root)
            path.write_text(original); path.rename(root/'revisao-000003.json')
            with self.assertRaises(ValueError): p.history(root)
            path=root/'duplicate.json'; path.write_text('{"pesos":{},"pesos":{}}')
            with self.assertRaises(ValueError): p.read_json(path)

    def test_strict_complete(self):
        r=p.cobertura_comum(KEY,{'A':metric(q.C,q.V,q.N),'B':metric(q.C,q.C,q.N)},policy())
        self.assertTrue(r.comparavel); self.assertFalse(r.parcial); self.assertEqual(r.cobertura,100)
        self.assertEqual(r.por_versao['A']['pontuacao_comum'],50); self.assertEqual(r.por_versao['B']['pontuacao_comum'],100)
        self.assertEqual(len(r.nao_aplicaveis),1)

    def test_partial_exact_intersection_and_excluded_violation(self):
        r=p.cobertura_comum(KEY,{'A':metric(q.V,q.C,q.V,q.I,q.N),'B':metric(q.C,q.C,q.I,q.V,q.N)},policy('intersecao-comum',50))
        self.assertTrue(r.comparavel); self.assertTrue(r.parcial); self.assertEqual(r.cobertura,50)
        self.assertEqual(len(r.comuns),2); self.assertEqual(len(r.excluidas),2)
        for side in ('A','B'):
            self.assertEqual(r.por_versao[side]['cobertura_individual'],75)
            self.assertEqual(r.por_versao[side]['violacoes_excluidas'],1)
        self.assertEqual(r.por_versao['A']['pontuacao_comum'],50); self.assertEqual(r.por_versao['B']['pontuacao_comum'],100)
        for cfg in (policy(),policy('intersecao-comum',51)):
            invalid=p.cobertura_comum(KEY,{'A':metric(q.V,q.C,q.V,q.I,q.N),'B':metric(q.C,q.C,q.I,q.V,q.N)},cfg)
            self.assertFalse(invalid.comparavel); self.assertIsNone(invalid.por_versao['A']['pontuacao_comum'])

    def test_nary_intersection_not_pairwise(self):
        a=metric(q.C,q.C,q.I,q.C); b=metric(q.C,q.I,q.C,q.C); c=metric(q.I,q.C,q.C,q.V)
        cfg=policy('intersecao-comum',50)
        self.assertTrue(p.cobertura_comum(KEY,{'A':a,'B':b},cfg).comparavel)
        self.assertFalse(p.cobertura_comum(KEY,{'A':a,'B':b,'C':c},cfg).comparavel)
        r=p.cobertura_comum(KEY,{'C':c,'A':a,'B':b},policy('intersecao-comum',25))
        self.assertEqual(r.cobertura,25); self.assertEqual(r.por_versao['C']['pontuacao_comum'],0)

    def test_empty_and_disjoint(self):
        cfg=policy('intersecao-comum',1)
        for a,b,reason in [(metric(q.N),metric(q.N),'sem-elegiveis'),(metric(q.C,q.I),metric(q.I,q.C),'sem-avaliacao-comum'),(metric(),metric(),'sem-elegiveis')]:
            r=p.cobertura_comum(KEY,{'A':a,'B':b},cfg); self.assertFalse(r.comparavel); self.assertIn(reason,r.motivos)

    def test_applicability_and_population(self):
        cfg=policy('intersecao-comum',1)
        for b,reason in [(metric(q.C,q.N),'aplicabilidade-diferente'),(metric(q.C),'ocorrencias-diferentes')]:
            r=p.cobertura_comum(KEY,{'A':metric(q.N,q.C),'B':b},cfg)
            self.assertIn(reason,r.motivos); self.assertFalse(r.comparavel)

    def test_missing_and_invalid_metric(self):
        r=p.cobertura_comum(KEY,{'A':metric(q.C),'B':None},policy()); self.assertFalse(r.comparavel); self.assertIn('B:criterio-nao-executado',r.motivos)
        for bad in (metric('bad'),metric(q.C,key='aulas-conflito-sala')):
            with self.assertRaises(ValueError): p.cobertura_comum(KEY,{'A':metric(q.C),'B':bad},policy())
        with self.assertRaises(ValueError): p.cobertura_comum(KEY,{'A':metric(q.C)},policy())
        with self.assertRaises(ValueError): p.cobertura_comum('aulas-conflito-sala',{'A':metric(q.C),'B':metric(q.C)},policy())

    def test_exact_fractions_and_missing_result(self):
        r=p.cobertura_comum(KEY,{'A':metric(q.C,q.V,q.SEM_RESULTADO),'B':metric(q.C,q.C,q.C)},policy('intersecao-comum',66))
        self.assertEqual(r.cobertura,Fraction(200,3)); self.assertEqual(r.por_versao['A']['sem_resultado_excluidas'],1)
        self.assertEqual(r.por_versao['B']['conformes_excluidas'],1)
        self.assertEqual(r.por_versao['A']['pontuacao_comum'],50)
        self.assertFalse(p.cobertura_comum(KEY,{'A':metric(q.C,q.V,q.SEM_RESULTADO),'B':metric(q.C,q.C,q.C)},policy('intersecao-comum',67)).comparavel)

    def test_config_defensive_copy_and_metric_readonly(self):
        cfg=policy(); saved=p.validate_config(cfg); cfg['pesos'][KEY]=2; self.assertEqual(saved['pesos'][KEY],1)
        a=metric(q.C); b=metric(q.V); before=dict(a.estados)
        r=p.cobertura_comum(KEY,{'A':a,'B':b},saved)
        self.assertEqual(dict(a.estados),before)
        with self.assertRaises(TypeError): r.por_versao['A']['pontuacao_comum']=100
