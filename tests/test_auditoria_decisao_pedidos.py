import unittest
from rdflib import Literal, RDF, XSD
from tests.support.verificar_decisao_pedidos import preservation,inspect_existing,verify
from scripts.servicos_decisao_pedidos import ADS,VIGOR,ARCHIVED
from tests.test_servicos_atualizacao import Store

class DecisionAuditTests(unittest.TestCase):
    def test_representation_and_real_changes(self):
        v,actor=ADS['test-v'],ADS['test-person']
        base={(v,ADS.estadoVersao,VIGOR),(v,ADS.identificadorVersao,Literal('a',datatype=XSD.string)),(actor,RDF.type,ADS.Pessoa)}
        expected={(v,ADS.estadoVersao,ARCHIVED),(v,ADS.identificadorVersao,Literal('a',datatype=XSD.string)),(actor,RDF.type,ADS.Pessoa),(actor,RDF.type,ADS.ResponsavelHorario)}
        returned=(expected-{(v,ADS.identificadorVersao,Literal('a',datatype=XSD.string))})|{(v,ADS.identificadorVersao,Literal('a'))}
        self.assertTrue(preservation(base,returned,v,actor,exact=False)['equivalente'])
        self.assertFalse(preservation(base,returned,v,actor)['equivalente'])
        before=(base-{(v,ADS.identificadorVersao,Literal('a',datatype=XSD.string))})|{(v,ADS.identificadorVersao,Literal('a'))}
        self.assertTrue(preservation(before,returned,v,actor)['equivalente'])
        self.assertFalse(preservation(before,returned|{(v,ADS.identificadorVersao,Literal('b'))},v,actor)['equivalente'])
        self.assertFalse(preservation(base,returned-{(actor,RDF.type,ADS.ResponsavelHorario)},v,actor,exact=False)['equivalente'])
    def test_readonly_recovery(self):
        store=Store(); verify(store); n=store.calls.count('update')
        r=inspect_existing(store); self.assertTrue(r['estado_confirmado']); self.assertEqual(n,store.calls.count('update'))
        store.ds.default_graph.add((ADS['versaohorario-demo-1e-v001'],ADS.identificadorVersao,Literal('changed')))
        self.assertFalse(inspect_existing(store)['estado_confirmado']); self.assertEqual(n,store.calls.count('update'))
