"""Publicação 4F.2: transações SPARQL sobre Dataset local; sem servidor real."""
import tempfile
from io import BytesIO
from email.message import Message
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs
import unittest
from pathlib import Path
from rdflib import Dataset, Graph, Literal, RDF, URIRef, XSD
from scripts import publicar_avaliacoes_fuseki as p
from scripts import avaliacoes_versionadas as a
from tests.test_avaliacoes_versionadas import sample, config, V


class Fake:
    def __init__(self):
        self.dataset=Dataset(); self.uploads=0; self.updates=0
        for t in sample(): self.dataset.default_graph.add(t)
        for t in a.load_model(): self.dataset.default_graph.add(t)
    def select(self,q): return self.dataset.query(q)
    def upload(self,graph,path):
        self.uploads+=1;self.dataset.graph(graph).parse(path,format='nt')
    def fingerprint(self,graph):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'data.nt';self.dataset.graph(URIRef(graph)).serialize(destination=str(path),format='nt',encoding='utf-8');return p.fingerprint(path)
    def update(self,q): self.updates+=1;self.dataset.update(q)


class PublicationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.client=Fake()
        a.register(self.root/'hist',config());a.register(self.root/'hist',config(240));self.rows=a.history(self.root/'hist')
    def export(self,run,rows=None):
        a.export(sample(),V,self.rows if rows is None else rows,run,self.root/'runs');return self.root/'runs'/run
    def test_evolution_and_history(self):
        before=set(self.client.dataset.default_graph)
        one=self.export('one',self.rows[:1]);two=self.export('two')
        first=p.publish(self.client,one);second=p.publish(self.client,two)
        self.assertNotEqual(first['grafo'],second['grafo']);self.assertEqual(p.verify(self.client,one)['verificacao'],'equivalente')
        self.assertEqual(p.verify(self.client,two)['verificacao'],'equivalente')
        self.assertEqual(p.results(self.client,first['execucao'])['regras']['R02']['Violação'],1)
        self.assertEqual(p.results(self.client,second['execucao'])['regras']['R02']['Violação'],0)
        listing=p.listing(self.client);self.assertEqual(listing['revisoes'],self.rows);self.assertEqual(len(listing['execucoes']),2)
        self.assertEqual(set(self.client.dataset.default_graph),before)
    def test_query_violation_evidence(self):
        one=self.export('one',self.rows[:1]);info=p.publish(self.client,one)
        found=p.violations(self.client,info['execucao'],1)['violacoes']
        self.assertEqual(len(found),1);self.assertEqual(found[0]['evidencia']['regra'],'R02');self.assertEqual(len(found[0]['evidencia']['aulas']),2)
        with self.assertRaises(ValueError):p.violations(self.client,info['execucao'],0)
    def test_duplicate_and_branch(self):
        one=self.export('one',self.rows[:1]);p.publish(self.client,one)
        with self.assertRaisesRegex(ValueError,'já publicada'):p.publish(self.client,one)
        a.register(self.root/'other',config(300));other=self.export('other',a.history(self.root/'other'))
        with self.assertRaisesRegex(ValueError,'bifurcação'):p.publish(self.client,other)
        self.assertEqual(self.client.uploads,1);self.assertEqual(self.client.updates,1)
    def test_old_revision_after_new(self):
        two=self.export('two');one=self.export('one',self.rows[:1]);p.publish(self.client,two);p.publish(self.client,one)
        self.assertEqual(p.listing(self.client)['revisoes'],self.rows)
    def test_orphan_blocks_new_publication(self):
        one=self.export('one',self.rows[:1]);graph=URIRef(p.GRAPH_PREFIX+'a'*32)
        self.client.dataset.graph(graph).add((URIRef('urn:s'),URIRef('urn:p'),Literal('x')))
        with self.assertRaisesRegex(ValueError,'não registados'):p.publish(self.client,one)
        self.assertEqual(self.client.uploads,0)
        self.assertEqual(p.diagnose(self.client)['nao_registados'],[str(graph)])
    def test_remote_tamper_detected(self):
        one=self.export('one',self.rows[:1]);info=p.publish(self.client,one)
        self.client.dataset.graph(URIRef(info['grafo'])).add((URIRef('urn:s'),URIRef('urn:p'),Literal('x')))
        with self.assertRaisesRegex(ValueError,'divergente'):p.verify(self.client,one)
    def test_modified_snapshot_refuses(self):
        one=self.export('one',self.rows[:1]);from tests.test_duracao_regras import add
        add(self.client.dataset.default_graph,'3','14:00:00','16:00:00')
        with self.assertRaisesRegex(ValueError,'Projeção atual diverge'):p.publish(self.client,one)
        self.assertEqual(self.client.uploads,0)
    def test_failure_leaves_graph_without_registration(self):
        one=self.export('one',self.rows[:1]);self.client.update=lambda q: (_ for _ in ()).throw(OSError('timeout'))
        with self.assertRaisesRegex(ValueError,'não confirmada'):p.publish(self.client,one)
        self.assertEqual(p.read_registry(self.client)[0],{});self.assertEqual(len(p.graphs(self.client)),1)
        with self.assertRaisesRegex(ValueError,'não registados'):p.publish(self.client,one)
    def test_conditional_register_no_overwrite(self):
        one=self.export('one',self.rows[:1]);info=p.publish(self.client,one);m,rows,fp=p.package(one)
        before=set(self.client.dataset.graph(p.REG));g=URIRef(p.GRAPH_PREFIX+'b'*32);self.client.upload(g,one/'avaliacao.nt')
        self.client.update(p.register_query(p.run_iri(m['execucao']),g,m,rows,fp))
        self.assertEqual(set(self.client.dataset.graph(p.REG)),before)
    def test_fingerprint_types_order_and_lexical(self):
        left=self.root/'l.nt';right=self.root/'r.nt';s='<urn:s> <urn:p> '
        left.write_text(s+'"030"^^<'+str(XSD.integer)+'> .\n'+s+'"Olá" .\n',encoding='utf-8')
        right.write_text(s+'"Ol\\u00e1"^^<'+str(XSD.string)+'> .\n'+s+'"30"^^<'+str(XSD.integer)+'> .\n',encoding='utf-8')
        self.assertEqual(p.fingerprint(left),p.fingerprint(right))
        right.write_text(right.read_text(encoding='utf-8').replace(str(XSD.integer),str(XSD.decimal)),encoding='utf-8')
        self.assertNotEqual(p.fingerprint(left),p.fingerprint(right))
    def test_http_graph_store_protocol(self):
        path=self.root/'tiny.nt';path.write_text('<urn:s> <urn:p> "olá" .\n',encoding='utf-8')
        graph=URIRef(p.GRAPH_PREFIX+'a'*32);client=p.Store();requests=[]
        class Response(BytesIO):
            headers=Message();headers['Content-Type']='application/n-triples; charset=UTF-8'
        def open_request(req,timeout):
            requests.append(req);self.assertEqual(timeout,600)
            self.assertEqual(urlsplit(req.full_url).netloc,'127.0.0.1:3030')
            self.assertEqual(urlsplit(req.full_url).path,'/ads/data')
            self.assertEqual(parse_qs(urlsplit(req.full_url).query),{'graph':[str(graph)]})
            return Response(path.read_bytes() if req.get_method()=='GET' else b'')
        with patch.object(client.opener,'open',side_effect=open_request):
            client.upload(graph,path);self.assertEqual(client.fingerprint(graph),p.fingerprint(path))
        self.assertEqual([r.get_method() for r in requests],['POST','GET'])
        self.assertEqual(requests[0].data,path.read_bytes());self.assertEqual(requests[0].get_header('Content-type'),'application/n-triples')
        self.assertEqual(requests[1].get_header('Accept'),'application/n-triples')
        with self.assertRaises(ValueError):client.upload(URIRef('urn:other'),path)
    def test_atomic_conflicting_revision(self):
        one=self.export('one',self.rows[:1]);p.publish(self.client,one)
        a.register(self.root/'other',config(300));other=self.export('other',a.history(self.root/'other'))
        m,rows,fp=p.package(other);g=URIRef(p.GRAPH_PREFIX+'c'*32);self.client.upload(g,other/'avaliacao.nt')
        before=set(self.client.dataset.graph(p.REG));self.client.update(p.register_query(p.run_iri(m['execucao']),g,m,rows,fp))
        self.assertEqual(set(self.client.dataset.graph(p.REG)),before)
    def test_invalid_package(self):
        one=self.export('one',self.rows[:1]);(one/'avaliacao.nt').write_bytes(b'')
        with self.assertRaises(ValueError):p.publish(self.client,one)
        self.assertEqual(self.client.uploads,0)

if __name__=='__main__':unittest.main()
