"""7D: classificação, proveniência, guardas de leitura e demonstração completa."""
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType
from unittest import TestCase
from rdflib import Literal, URIRef
from scripts import comparar_qualidade as c, criterios_qualidade as q, indicadores_qualidade as i
from scripts import politicas_qualidade as p
from tests.support.verificar_comparacao_qualidade import prepare, verify, ADS, SMALL, ROOM
from tests.test_avaliacoes_variantes import Local

KEY='aulas-sobrelotadas'
DUR='aulas-excesso-duracao'

class RankingTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory();cls.addClassCleanup(tmp.cleanup);cls.path=Path(tmp.name)
        cls.src=Local();cls.data=prepare(cls.src,cls.path)
        cls.va,cls.vb=cls.data['versions'];cls.hist=cls.data['history'];cls.paths=cls.data['paths']
        cls.items=[i.calcular(path,client=c.ReadOnly(cls.src)) for path in cls.paths]
        cls.proofs,errors=c._source_proof(c.ReadOnly(cls.src),cls.items)
        if errors: raise AssertionError(errors)
        cls.base=set(cls.src.dataset.default_graph)

    def report(self,items=None,rev=2):
        items=self.items if items is None else items
        reasons,refs=c._metadata_reasons(items)
        return c._report(items,self.hist[rev-1],self.proofs,reasons,refs)

    def modified(self,item,**updates):
        return replace(item,proveniencia=MappingProxyType(dict(item.proveniencia,**updates)))

    def test_integration_partial_and_strict(self):
        counts=(self.src.uploads,self.src.updates)
        strict=c.comparar_pacotes(self.src,self.paths,historico=self.hist,revisao=1)
        result=c.comparar_pacotes(self.src,self.paths,historico=self.hist,revisao=2)
        self.assertFalse(strict['comparavel']);self.assertEqual(strict['classificacao'],[])
        self.assertTrue(result['comparavel']);self.assertEqual(result['modo_resultado'],'parcial')
        rank=result['classificacao'];self.assertEqual([x['versao'] for x in rank],[self.vb,self.va])
        self.assertEqual(rank[1]['pontuacao']['numerador'],805);self.assertEqual(rank[1]['pontuacao']['denominador'],9)
        self.assertEqual(result['criterios'][KEY]['comuns'],9);self.assertEqual(result['criterios'][DUR]['comuns'],10)
        self.assertEqual(result['propostas'][self.vb]['viabilidade']['estado'],'informacao-incompleta')
        self.assertNotEqual(result['confirmacao_fonte'][self.va]['autor'],result['confirmacao_fonte'][self.vb]['autor'])
        self.assertEqual(result['decisao_publicacao'],'manual-independente')
        self.assertEqual(counts,(self.src.uploads,self.src.updates));self.assertEqual(self.base,set(self.src.dataset.default_graph))

    def test_distinct_projection_and_exclusive_reference(self):
        a,b=self.items
        self.assertNotEqual(a.proveniencia['referencia']['projecao_sha256'],b.proveniencia['referencia']['projecao_sha256'])
        self.assertIn(str(SMALL),a.referencias);self.assertNotIn(str(SMALL),b.referencias)
        self.assertTrue(self.report()['comparavel'])
        self.assertEqual(self.report()['referencias_observadas_uniao'],len(set(a.referencias)|set(b.referencias)))

    def test_incompatible_revisions_engines_and_catalogues(self):
        a,b=self.items
        for key in ('revisao','configuracao_sha256','mecanismo','motor_sha256','produtor_sha256','modelo_sha256','regras','ambito'):
            with self.subTest(key=key):
                # keep scope structure valid where tested
                val=dict(b.proveniencia['ambito'],semestres_aulas=['other']) if key=='ambito' else {'R07':'obrigatoria'} if key=='regras' else 'different'
                r=self.report([a,self.modified(b,**{key:val})]);self.assertFalse(r['comparavel']);self.assertIn('incompatibilidade-'+key,r['motivos']);self.assertEqual(r['classificacao'],[])
        ref=dict(b.proveniencia['referencia'],catalogo_sha256='different')
        self.assertIn('catalogos-diferentes',self.report([a,self.modified(b,referencia=ref)])['motivos'])

    def test_same_version_and_execution(self):
        a,b=self.items
        ref=dict(b.proveniencia['referencia'],versao=self.va)
        r=self.report([a,self.modified(b,referencia=ref)])
        self.assertIn('versoes-repetidas',r['motivos']);self.assertEqual(len(r['avaliacoes']),2)
        self.assertIn('execucoes-repetidas',self.report([a,self.modified(b,execucao=a.proveniencia['execucao'])])['motivos'])

    def test_population_and_unknown_scope(self):
        a,b=self.items
        self.assertIn('ocorrencias-diferentes',self.report([a,replace(b,ocorrencias=frozenset())])['motivos'])
        info=dict(b.proveniencia['ambito'],aulas_sem_semestre_univoco=1)
        self.assertIn('ambito-semestral-indeterminado',self.report([a,self.modified(b,ambito=info)])['motivos'])

    def test_unverified_publication(self):
        a,b=self.items
        self.assertIn('publicacao-nao-verificada',self.report([a,self.modified(b,publicacao=None)])['motivos'])
        self.assertIn('publicacao-nao-verificada',self.report([a,self.modified(b,reexecucao='bad')])['motivos'])

    def test_shared_reference_divergence(self):
        a,b=self.items
        refs=dict(b.referencias);refs[str(ROOM)]='different'
        r=self.report([a,replace(b,referencias=refs)])
        self.assertIn('referencia-partilhada-divergente:'+str(ROOM),r['motivos']);self.assertIsNone(r['sha256_referencias_observadas_uniao'])

    def test_current_reference_divergence(self):
        g=self.src.dataset.default_graph
        for room in (ROOM,SMALL):
            previous=list(g.objects(room,ADS.capacidadeNormal))
            try:
                g.set((room,ADS.capacidadeNormal,Literal(999)))
                proofs,reasons=c._source_proof(c.ReadOnly(self.src),self.items)
                self.assertTrue(any('Projeção atual diverge' in r for r in reasons));self.assertNotIn(self.va,proofs)
            finally:
                g.remove((room,ADS.capacidadeNormal,None))
                for value in previous:g.add((room,ADS.capacidadeNormal,value))

    def test_unsubmitted_state(self):
        g=self.src.dataset.default_graph;v=URIRef(self.va);old=list(g.objects(v,ADS.estadoVersao))
        try:
            g.set((v,ADS.estadoVersao,ADS['estado-rascunho']))
            proofs,reasons=c._source_proof(c.ReadOnly(self.src),self.items)
            self.assertNotIn(self.va,proofs);self.assertTrue(any('versao-incompativel:'+self.va in r for r in reasons))
        finally:
            g.remove((v,ADS.estadoVersao,None))
            for x in old:g.add((v,ADS.estadoVersao,x))

    def test_exact_tie_no_arbitrary_winner(self):
        a,b=self.items
        tied=replace(a,metricas=b.metricas)
        r=self.report([tied,b]);self.assertTrue(r['comparavel']);self.assertEqual([x['posicao'] for x in r['classificacao']],[1,1])
        self.assertEqual(r,self.report([b,tied]))

    def test_integral_and_three_way_tie(self):
        a,b=self.items
        def complete(x):
            ms=dict(x.metricas);m=ms[KEY];ms[KEY]=replace(m,estados={o:q.C if st==q.I else st for o,st in m.estados.items()})
            return replace(x,metricas=ms)
        a,b=complete(a),complete(b)
        third=self.modified(b,referencia=dict(b.proveniencia['referencia'],versao=str(ADS['demo-third'])),execucao='third')
        r=self.report([a,b,third],rev=1);self.assertEqual(r['modo_resultado'],'integral')
        self.assertEqual([x['posicao'] for x in r['classificacao']],[1,1,3])
        self.assertEqual([x['pontuacao']['percentagem'] for x in r['classificacao']],[100.0,100.0,90.0])

    def test_missing_criterion_no_reweighting(self):
        a,b=self.items
        metrics=dict(b.metricas);metrics[DUR]=None
        r=self.report([a,replace(b,metricas=metrics)]);self.assertFalse(r['comparavel']);self.assertEqual(r['classificacao'],[])
        self.assertTrue(any('criterio-nao-executado' in x for x in r['motivos']))

    def test_excluded_violation_visible(self):
        a,b=self.items
        sa=dict(a.metricas[KEY].estados);sb=dict(b.metricas[KEY].estados)
        missing=next(o for o,s in sb.items() if s==q.I);sa[missing]=q.V
        ma=dict(a.metricas);ma[KEY]=replace(ma[KEY],estados=sa)
        r=self.report([replace(a,metricas=ma),b]);self.assertTrue(r['comparavel'])
        detail=r['criterios'][KEY]['por_versao'][self.va];self.assertEqual(detail['violacoes_excluidas'],1)
        self.assertEqual(detail['ocorrencias_em_violacao_excluidas'],[str(missing)])

    def test_policy_and_input_guards(self):
        for args in ([self.paths[0]], [self.paths[0]]*2, self.paths*6):
            with self.assertRaises(ValueError):c.comparar_pacotes(self.src,args,historico=self.hist,revisao=1)
        with self.assertRaises(ValueError):c.comparar_pacotes(self.src,self.paths,historico=self.hist,revisao=True)
        bad=[dict(self.hist[0],sha256='fake')]
        with self.assertRaises(ValueError):c.comparar_pacotes(self.src,self.paths,historico=bad,revisao=1)
        reader=c.ReadOnly(self.src);self.assertFalse(hasattr(reader,'update'));self.assertFalse(hasattr(reader,'upload'))

    def test_report_exclusive_and_tamper(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'report.json';r=self.report();sha=c.guardar_relatorio(path,r)
            self.assertEqual(sha,c.a.digest(r));self.assertEqual(c.ler_relatorio(path),r)
            with self.assertRaises(FileExistsError):c.guardar_relatorio(path,r)
            saved=c.a.read_json(path);saved['relatorio']['classificacao'][0]['posicao']=9
            path.write_text(c.a.canonical(saved),encoding='utf-8')
            with self.assertRaises(ValueError):c.ler_relatorio(path)

    def test_demo_and_nonempty_guard(self):
        s=Local();result=verify(s);self.assertEqual(result['autores_distintos'],2);self.assertEqual(result['classificacao'][0]['variante'],'B')
        before=s.updates,s.uploads
        with self.assertRaises(ValueError):verify(s)
        self.assertEqual(before,(s.updates,s.uploads))
