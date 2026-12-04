"""6F: testes pequenos da auditoria; sem servidor ou dados reais escritos."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
from io import BytesIO
from rdflib import URIRef
from tests.support.auditoria_versoes import scan, preserved, workflow, ScaleStore, download, BASE_URL, TEST_URL, MAX_REQUEST_BYTES
from tests.support.verificar_avaliacoes_variantes import seed_rows, V
from tests.test_avaliacoes_variantes import Local

class Phase6AuditTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root=Path(tmp.name)
    def nt(self,name,text):
        p=self.root/name; p.write_text(text,encoding='utf-8'); return p
    def baseline(self):
        return scan(self.nt('base.nt','<urn:a> <urn:p> "x" .\n<urn:a> <urn:q> _:x .\n_:x <urn:p> "y" .\n'))
    def test_isomorphic_and_order_independent(self):
        base=self.baseline(); p=self.nt('copy.nt','_:z <urn:p> "y" .\n<urn:a> <urn:q> _:z .\n<urn:a> <urn:p> "x" .\n')
        copy=scan(p,baseline=base); preserved(base,copy,exact=True)
        self.assertEqual(copy.fingerprint(),base.fingerprint())
    def test_new_subjects_and_exact_copy(self):
        base=self.baseline(); p=self.nt('new.nt',(self.root/'base.nt').read_text()+'<urn:new> <urn:p> "z" .\n')
        after=scan(p,baseline=base,allowed={'urn:new'}); preserved(base,after)
        with self.assertRaises(ValueError): preserved(base,after,exact=True)
        with self.assertRaises(ValueError): preserved(base,scan(p,baseline=base))
    def test_deletion_and_blank_node_mutation(self):
        base=self.baseline(); text=(self.root/'base.nt').read_text()
        for changed in (text.replace('"x"','"z"'),text.replace('"y"','"z"')):
            with self.assertRaises(ValueError): preserved(base,scan(self.nt('bad.nt',changed),baseline=base))
    def test_seed_nonempty_guard(self):
        store=ScaleStore(); p=self.nt('seed.nt','<urn:a> <urn:p> "x" .\n')
        with patch.object(store,'ask',return_value=True),patch.object(store.opener,'open',side_effect=AssertionError('unexpected POST')):
            with self.assertRaises(ValueError): store.seed(p)
    def test_large_request_guard(self):
        store=ScaleStore()
        with patch.object(store.opener,'open',side_effect=AssertionError('unexpected network')):
            with self.assertRaises(ValueError): store._post('/update','x'*(MAX_REQUEST_BYTES+1),'application/sparql-update')
    def test_fixed_transport(self):
        class Response(BytesIO):
            headers=SimpleNamespace(get_content_type=lambda:'application/n-triples')
        store=ScaleStore(); p=self.nt('seed.nt','<urn:a> <urn:p> "x" .\n')
        with patch.object(store,'ask',return_value=False),patch.object(store.opener,'open',side_effect=lambda *a,**k:Response(b'')) as request:
            store.seed(p); req=request.call_args.args[0]
            self.assertEqual((req.full_url,req.get_method()),(TEST_URL+'/data?default','POST'))
            for isolated,url in ((False,BASE_URL),(True,TEST_URL)):
                download(store,isolated=isolated,path=self.root/('get-'+str(isolated)+'.nt'))
                req=request.call_args.args[0]; self.assertEqual((req.full_url,req.get_method()),(url+'/data?default','GET'))
    def test_workflow_complete(self):
        src=Local(); g=src.dataset.default_graph
        for t in seed_rows(): g.add(t)
        original=self.root/'before.nt'; g.serialize(original,format='nt'); before=scan(original)
        result,allowed=workflow(src,str(V),expected=3,root=self.root,cycle=True)
        self.assertEqual(result['ocorrencias_alteradas'],1)
        self.assertEqual(result['estado'],'em-vigor')
        self.assertEqual(result['avaliacao']['R07']['Conforme'],3)
        final=self.root/'after.nt'; g.serialize(final,format='nt')
        preserved(before,scan(final,baseline=before,allowed=allowed))
