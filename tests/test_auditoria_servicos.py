"""Exercita a auditoria integrada com publicações sintéticas, sem Fuseki real."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from rdflib import RDF
from scripts import avaliacoes_versionadas as a, publicar_avaliacoes_fuseki as p
from tests.support.auditoria_servicos import audit
from tests.test_avaliacoes_versionadas import config, V
from tests.test_publicar_avaliacoes_fuseki import Fake


class Phase5AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory(); cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cls.source = Fake()
        g = cls.source.dataset.default_graph
        g.add((a.ADS['audit-horario'], RDF.type, a.ADS.Horario))
        g.add((V, a.ADS.tipoVersao, a.ADS['tipo-original-importada']))
        g.add((V, a.ADS.estadoVersao, a.ADS['estado-arquivada']))
        cls.source.ask = lambda q: bool(cls.source.dataset.query(q))
        cls.runs = {}
        for n, limit in enumerate((180, 240), 1):
            a.register(root/'hist', config(limit))
            key = 'audit-'+str(n)
            a.export(g,V,a.history(root/'hist'),key,root/'runs')
            info = p.publish(cls.source,root/'runs'/key)
            cls.runs[info['execucao']] = (n,limit,str(V),{'Conforme':int(n==2),'Violação':int(n==1),'Indeterminado':0,'Não aplicável':0})

    def test_integrated_read_only(self):
        before=set(self.source.dataset.quads()); counts=(self.source.uploads,self.source.updates)
        result=audit(self.source,{str(V):2},self.runs,schedules=1)
        self.assertEqual(result['operacoes_recusadas'],8)
        self.assertEqual(result['tentativas_escrita_fuseki'],0)
        self.assertEqual(set(self.source.dataset.quads()),before)
        self.assertEqual((self.source.uploads,self.source.updates),counts)

    def test_wrong_reference_refused(self):
        before=set(self.source.dataset.quads()); counts=(self.source.uploads,self.source.updates)
        with self.assertRaisesRegex(ValueError,'aulas por versão'):
            audit(self.source,{str(V):3},self.runs,schedules=1)
        self.assertEqual(set(self.source.dataset.quads()),before)
        self.assertEqual((self.source.uploads,self.source.updates),counts)
