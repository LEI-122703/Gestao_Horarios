"""Testes locais do contrato de carregamento (sem servidor real)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import importar_fuseki as imp


class FusekiImportTests(unittest.TestCase):
    def test_refuses_nonempty_default(self):
        with patch.object(imp, 'count', return_value=1), patch.object(imp, 'http') as send:
            with self.assertRaisesRegex(ValueError, 'contém dados'):
                imp.load(Path('inexistente.owl'))
            send.assert_not_called()

    def test_refuses_nonempty_named(self):
        with patch.object(imp, 'count', side_effect=[0, 1]), patch.object(imp, 'http') as send:
            with self.assertRaisesRegex(ValueError, 'contém dados'):
                imp.load(Path('inexistente.owl'))
            send.assert_not_called()

    def test_rejects_wrong_snapshot_before_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'snapshot.owl'
            path.write_text('<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"/>', encoding='utf-8')
            with patch.object(imp, 'count', return_value=0), patch.object(imp, 'http') as send:
                with self.assertRaisesRegex(ValueError, 'não corresponde'):
                    imp.load(path)
                send.assert_not_called()

    def test_post_and_verify(self):
        from rdflib import Graph, Namespace, RDF
        ads = Namespace('https://example.org/ads/iscte#')
        g = Graph()
        g.add((ads.sample, RDF.type, ads.Aula))
        expected = dict.fromkeys(imp.EXPECTED, 0)
        expected.update(triplos=1, aulas=1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'sample.owl'
            g.serialize(destination=path, format='xml')
            with patch.object(imp, 'EXPECTED', expected), patch.object(imp, 'count', return_value=0), patch.object(imp, 'http', return_value=(200, b'')) as send, patch.object(imp, 'snapshot', return_value=expected):
                self.assertEqual(imp.load(path), expected)
                send.assert_called_once_with('/data?default', path.read_bytes(), 'application/rdf+xml')

    def test_verify_rejects_different_count(self):
        altered = dict(imp.EXPECTED, triplos=0)
        with patch.object(imp, 'snapshot', return_value=altered):
            with self.assertRaisesRegex(ValueError, 'Totais divergentes'):
                imp.verify()

if __name__ == '__main__':
    unittest.main()
