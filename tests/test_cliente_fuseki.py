import json
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import URLError, HTTPError
from rdflib import Graph, URIRef, Literal, RDF, XSD
from scripts.cliente_fuseki import FusekiClient, FusekiError
from scripts.consultar_dados import query_text, run_remote, run_query, ADS

class ClientTests(unittest.TestCase):
    def test_select_typed_terms_and_unbound(self):
        client=FusekiClient()
        obj={'head':{'vars':['a','data','hora','n','missing']},'results':{'bindings':[{
            'a':{'type':'uri','value':'urn:a'},'data':{'type':'literal','value':'2022-10-01','datatype':str(XSD.date)},
            'hora':{'type':'literal','value':'10:00:00','datatype':str(XSD.time)},'n':{'type':'literal','value':'01','datatype':str(XSD.integer)}}]}}
        with patch.object(client,'_post',return_value=json.dumps(obj).encode()) as post:
            row=list(client.select('SELECT * WHERE {}'))[0]
            self.assertEqual(row.a, URIRef('urn:a')); self.assertEqual(row.data.datatype,XSD.date)
            self.assertEqual(row.hora.datatype,XSD.time); self.assertEqual(str(row.n),'01'); self.assertIsNone(row.missing)
            self.assertEqual(post.call_args.args[0],'/query')
    def test_ask_and_malformed_response(self):
        c=FusekiClient()
        for value in (True,False):
            with patch.object(c,'_post',return_value=json.dumps({'boolean':value}).encode()):
                self.assertIs(c.ask('ASK {}'),value)
        for body in (b'not json',b'[]',b'{"boolean":"false"}'):
            with patch.object(c,'_post',return_value=body):
                with self.assertRaises(FusekiError): c.ask('ASK {}')
        with patch.object(c,'_post',return_value=b'{"head":{"vars":["x"]},"results":{"bindings":[{"x":{"type":"bad","value":"x"}}]}}'):
            with self.assertRaises(FusekiError): c.select('SELECT * WHERE {}')
    def test_transport_local_post_and_errors(self):
        c=FusekiClient(timeout=7)
        with patch.object(c.opener,'open') as op:
            op.return_value.__enter__.return_value.read.return_value=b'{"boolean":true}'
            self.assertTrue(c.ask('ASK {}'))
            req=op.call_args.args[0]
            self.assertEqual(req.full_url,'http://127.0.0.1:3030/ads/query'); self.assertEqual(req.get_method(),'POST')
            self.assertEqual(req.get_header('Content-type'),'application/sparql-query'); self.assertEqual(op.call_args.kwargs['timeout'],7)
            for exc in (URLError('offline'), HTTPError(req.full_url,503,'failed',{},None), TimeoutError()):
                op.side_effect=exc
                with self.assertRaises(FusekiError): c.ask('ASK {}')
    def test_update_explicit_no_retry(self):
        c=FusekiClient()
        with patch.object(c,'_post') as post:
            with self.assertRaises(FusekiError): c.update('INSERT DATA {}')
            post.assert_not_called()
        c=FusekiClient(allow_update=True)
        with patch.object(c,'_post',side_effect=FusekiError('timeout')) as post:
            with self.assertRaises(FusekiError): c.update('INSERT DATA {}')
            post.assert_called_once_with('/update','INSERT DATA {}','application/sparql-update')
    def test_safe_parameters_and_required_scope(self):
        for name,bindings in [('docentes',{'versao':ADS.v}),('docentes',{'docente':URIRef('urn:x> } INSERT DATA {')}),('aulas_por_versao',{}),('ucs_por_docente',{'semestre':Literal(3)}),('proveniencia_docentes',{'estado':URIRef('urn:a')})]:
            with self.subTest(name=name):
                with self.assertRaises(ValueError):query_text(name,bindings)
        s=query_text('proveniencia_docentes',{'estado':Literal('a" } # \\ \n',datatype=XSD.string)})
        self.assertIn('VALUES (?estado)',s)
        Graph().query(s) # escaped value remains a valid query
    def test_remote_query_filters_and_missing_version(self):
        g=Graph(); v=ADS.v; w=ADS.w; room=ADS.room; t=ADS.turn
        for version in (v,w):g.add((version,RDF.type,ADS.VersaoHorario))
        g.add((t,ADS.eDeUnidade,ADS.uc));g.add((room,RDF.type,ADS.Sala));g.add((room,ADS.capacidadeNormal,Literal(30)))
        for i,version,n in [(1,v,45),(2,w,40),(3,v,20)]:
            a=ADS[f'a{i}']
            for p,o in [(RDF.type,ADS.Aula),(ADS.pertenceAVersao,version),(ADS.representaOcorrencia,ADS[f'o{i}']),(ADS.temTurno,t),(ADS.ocorreEm,room),(ADS.inscritosTurno,Literal(n))]:g.add((a,p,o))
        client=MagicMock(); client.ask.side_effect=lambda q:bool(g.query(q).askAnswer); client.select.side_effect=g.query
        for name in ('aulas_por_versao','sobrelotacao_por_versao','capacidade_indeterminada_por_versao'):
            self.assertEqual(list(run_remote(client,name,{'versao':v})),list(run_query(g,name,{'versao':v})))
        with self.assertRaises(ValueError):run_remote(client,'aulas_por_versao',{'versao':ADS.missing})
