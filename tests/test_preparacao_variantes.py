"""Forçar o caminho de escala em fixtures pequenas; nenhuma rede."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from rdflib import Literal, URIRef, RDF
from scripts.preparacao_variantes import Stage, PREFIX, check_no_pending
from scripts.servicos_atualizacao import EscritaIncerta, ConflitoAtualizacao
from tests.support.auditoria_versoes import workflow, ScaleStore, TEST_URL
from tests.support.verificar_avaliacoes_variantes import seed_rows,V,ADS
from tests.test_avaliacoes_variantes import Local

class StageTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.s=Local()
    def test_exact_stage_and_cleanup(self):
        rows={(URIRef('urn:a'),URIRef('urn:p'),Literal('x'))}
        stage=Stage(self.s); g=stage.add(rows)
        self.assertEqual(set(self.s.dataset.graph(g)),rows)
        self.assertFalse(set(self.s.dataset.default_graph))
        with self.assertRaises(EscritaIncerta): Stage(self.s)
        stage.clean(); check_no_pending(self.s)
        self.assertFalse(set(self.s.dataset.graph(g)))
    def test_stage_fingerprint_mismatch(self):
        orig=self.s.select
        with patch.object(self.s,'select',side_effect=lambda q: [] if 'GRAPH' in q else orig(q)):
            with self.assertRaises(EscritaIncerta): Stage(self.s).add({(URIRef('urn:a'),URIRef('urn:p'),Literal('x'))})
        with self.assertRaises(EscritaIncerta): check_no_pending(self.s)
    def test_forced_workflow(self):
        for t in seed_rows(): self.s.dataset.default_graph.add(t)
        before=set(self.s.dataset.default_graph)
        with patch('scripts.servicos_variantes.needs_stage',return_value=True),patch('scripts.servicos_ciclo_versoes.needs_stage',return_value=True):
            r,allowed=workflow(self.s,str(V),expected=3,root=self.root,cycle=True)
        self.assertEqual(r['estado'],'em-vigor');self.assertEqual(r['ocorrencias_alteradas'],1)
        self.assertTrue(before<=set(self.s.dataset.default_graph));check_no_pending(self.s)
    def test_stage_endpoint_guard(self):
        s=ScaleStore()
        with patch.object(s.opener,'open',side_effect=AssertionError('unexpected network')):
            with self.assertRaises(ValueError):s.stage_upload('urn:invalid',self.root/'x')
            with self.assertRaises(ValueError):s.stage_fingerprint('urn:invalid')
    def accounts(self):
        from scripts.autenticacao import Contas
        c=Contas(self.root/'accounts.sqlite3');pw='Synthetic-only-6f2-password'
        c.bootstrap('admin',pw);admin=c.login('admin',pw)
        c.criar(admin,'alice',pw,['utilizador']);return c,c.login('alice',pw)
    def test_creation_concurrent_origin(self):
        from scripts.servicos_variantes import Variantes,REG
        from scripts.bases_variantes import inspect
        for t in seed_rows(): self.s.dataset.default_graph.add(t)
        c,token=self.accounts();g=self.s.dataset.default_graph; a=inspect(self.s,V).membros[0].aula
        orig=self.s.update
        def update(q):
            if q.startswith('INSERT { ?newS'): g.set((a,ADS.inscritosTurno,Literal(123)))
            return orig(q)
        with patch('scripts.servicos_variantes.needs_stage',return_value=True),patch.object(self.s,'update',side_effect=update):
            with self.assertRaises(ConflitoAtualizacao):Variantes(c,self.s).criar(token,str(V),nome='Synthetic')
        self.assertEqual(set(g.subjects(RDF.type,ADS.VersaoHorario)),{V})
        self.assertFalse(set(self.s.dataset.graph(REG)))
        with self.assertRaises(EscritaIncerta):check_no_pending(self.s)
    def test_creation_collision_after_preparation(self):
        from scripts.servicos_variantes import Variantes,REG
        from types import SimpleNamespace
        for t in seed_rows():self.s.dataset.default_graph.add(t)
        c,token=self.accounts();fixed='a'*32;v=ADS['versaohorario-variante-'+fixed];orig=self.s.update
        def update(q):
            if q.startswith('INSERT { ?newS'):self.s.dataset.graph(URIRef('urn:other')).add((URIRef('urn:x'),URIRef('urn:p'),v))
            return orig(q)
        with patch('scripts.servicos_variantes.needs_stage',return_value=True),patch('scripts.servicos_variantes.uuid4',return_value=SimpleNamespace(hex=fixed)),patch.object(self.s,'update',side_effect=update):
            with self.assertRaises(ConflitoAtualizacao):Variantes(c,self.s).criar(token,str(V),nome='Synthetic')
        self.assertNotIn((v,RDF.type,ADS.VersaoHorario),self.s.dataset.default_graph)
        self.assertFalse(set(self.s.dataset.graph(REG)))
    def test_lifecycle_concurrent_content(self):
        from scripts.servicos_autorizados import ServicosAutorizados
        from scripts.servicos_ciclo_versoes import REG
        from scripts.bases_variantes import inspect,plan
        for t in seed_rows():self.s.dataset.default_graph.add(t)
        c,token=self.accounts();svc=ServicosAutorizados(c,self.s);g=self.s.dataset.default_graph
        v=svc.criar_variante(token,str(V),nome='Synthetic')['versao'];a=plan(inspect(self.s,V),v)[0][2]
        etag=svc.estado_variante(token,v)['etag'];orig=self.s.update
        def update(q):
            if q.startswith('DELETE {'):g.set((a,ADS.inscritosTurno,Literal(123)))
            return orig(q)
        with patch('scripts.servicos_ciclo_versoes.needs_stage',return_value=True),patch.object(self.s,'update',side_effect=update):
            with self.assertRaises(ConflitoAtualizacao):svc.submeter_variante(token,v,etag=etag)
        self.assertEqual(g.value(URIRef(v),ADS.estadoVersao),ADS['estado-rascunho'])
        self.assertFalse(set(self.s.dataset.graph(REG)))
    def test_stage_upload_transport(self):
        from io import BytesIO
        from urllib.parse import urlencode
        s=ScaleStore();p=self.root/'x.nt';p.write_bytes(b'<urn:a> <urn:p> "x" .\n');g=URIRef(PREFIX+'a'*32)
        def open_req(req,timeout):
            self.assertEqual(req.full_url,TEST_URL+'/data?'+urlencode({'graph':str(g)}))
            self.assertEqual(req.get_method(),'POST');self.assertEqual(req.data.read(),p.read_bytes());return BytesIO(b'')
        with patch.object(s.opener,'open',side_effect=open_req): s.stage_upload(g,p)
        self.assertEqual(s.max_stage,p.stat().st_size)
    def test_construct_equivalence(self):
        from scripts.servicos_variantes import snapshot
        from io import BytesIO
        from types import SimpleNamespace
        for t in seed_rows():self.s.dataset.default_graph.add(t)
        expected=snapshot(self.s,V)
        def construct(q):return set(self.s.dataset.query(q).graph)
        with patch.object(self.s,'construct_triples',side_effect=construct,create=True):
            self.assertEqual(snapshot(self.s,V),expected)
        class Response(BytesIO):headers=SimpleNamespace(get_content_type=lambda:'application/n-triples')
        remote=ScaleStore(); query='CONSTRUCT { ?a ?p ?o } WHERE { ?a ?p ?o }'
        with patch.object(remote.opener,'open',return_value=Response(b'<urn:a> <urn:p> "x" .\n')) as req:
            self.assertEqual(remote.construct_triples(query),{(URIRef('urn:a'),URIRef('urn:p'),Literal('x'))})
            self.assertEqual(req.call_args.args[0].full_url,TEST_URL+'/query')
