import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from rdflib import Dataset, Graph, Literal, URIRef, XSD
from tests.support import validar_persistencia_fuseki as p


class LocalStore:
    def __init__(self):
        self.graph = Dataset()
    def select(self, text):
        return self.graph.query(text)
    def ask(self, text):
        return bool(self.graph.query(text).askAnswer)
    def update(self, text):
        self.graph.update(text)


class PersistenceTests(unittest.TestCase):
    def test_marker_cycle_isolated(self):
        client = LocalStore()
        original = (URIRef('urn:real'), URIRef('urn:p'), Literal(1))
        client.graph.default_context.add(original)
        with tempfile.TemporaryDirectory() as d, patch.object(p, 'verify_snapshot'), patch.object(p, 'verify_queries'), patch.object(p, 'compare_all', return_value=15):
            state = Path(d)/'state'
            p.prepare(client, state)
            token = state.read_text().strip()
            self.assertEqual(p.named_graphs(client), {p.NS+token})
            p.check_marker(client, token)
            p.confirm(client, state)
            self.assertFalse(state.exists())
            self.assertEqual(p.named_graphs(client), set())
            self.assertEqual(set(client.graph.default_context), {original})

    def test_refuses_existing_state_or_graph(self):
        client = LocalStore()
        with tempfile.TemporaryDirectory() as d, patch.object(p, 'verify_snapshot'):
            state=Path(d)/'state'
            state.write_text('existing')
            with self.assertRaises(ValueError): p.prepare(client,state)
            state.unlink()
            client.graph.graph(URIRef('urn:other')).add((URIRef('urn:s'),URIRef('urn:p'),Literal(1)))
            with self.assertRaises(ValueError): p.prepare(client,state)
            self.assertFalse(state.exists())

    def test_unexpected_content_not_deleted(self):
        client = LocalStore()
        with tempfile.TemporaryDirectory() as d, patch.object(p,'verify_snapshot'):
            state=Path(d)/'state'; p.prepare(client,state)
            token=state.read_text().strip()
            graph=client.graph.graph(URIRef(p.NS+token))
            graph.add((URIRef('urn:unexpected'),URIRef('urn:p'),Literal(2)))
            with self.assertRaises(ValueError): p.confirm(client,state)
            self.assertEqual(len(graph),5); self.assertTrue(state.exists())

    def test_comparison_preserves_multiplicity_types_and_missing(self):
        g=Graph()
        a=g.query('SELECT ?v ?missing WHERE { VALUES ?v { "a" "a" } }')
        b=g.query('SELECT ?v ?missing WHERE { VALUES ?v { "a"^^<http://www.w3.org/2001/XMLSchema#string> "a" } }')
        self.assertEqual(p.compare_results(a,b,'test'),2)
        for q in ('SELECT ?v ?missing WHERE { VALUES ?v { "a" } }', 'SELECT ?v ?missing WHERE { VALUES ?v { "a" "a" } BIND(1 AS ?missing) }'):
            with self.assertRaises(ValueError): p.compare_results(a,g.query(q),'test')
        self.assertNotEqual(p.term_key(Literal('1')),p.term_key(Literal(1)))
        self.assertNotEqual(p.term_key(Literal('2022-09-02',datatype=XSD.date)),p.term_key(Literal('2022-09-02')))

    def test_invalid_token_and_failed_write_retains_state(self):
        with self.assertRaises(ValueError): p.marker('bad> DROP ALL')
        client=LocalStore()
        with tempfile.TemporaryDirectory() as d, patch.object(p,'verify_snapshot'), patch.object(client,'update',side_effect=p.FusekiError('timeout')) as update:
            state=Path(d)/'state'
            with self.assertRaises(p.FusekiError): p.prepare(client,state)
            self.assertTrue(state.exists()); update.assert_called_once()

if __name__=='__main__': unittest.main()
