"""Equivalência do replay, transporte e impressão digital sem alterar 4F."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from rdflib import BNode, Dataset, Graph, Literal, RDF, URIRef, XSD
from scripts import avaliacoes_versionadas as a
from scripts import comparar_qualidade as c
from scripts import indicadores_qualidade as i
from scripts import publicar_avaliacoes_fuseki as p
from tests.test_avaliacoes_versionadas import sample, config, V


class OptimizationTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);self.path=Path(tmp.name)

    def package(self):
        cfg=config();cfg['regras']={r:'obrigatoria' for r in i.m.RULES}
        rows=[a.register(self.path/'hist',cfg)]
        a.export(sample(),V,rows,'all',self.path/'runs',catalog_path=i.m.ROOT/'data/sample/salas.csv')
        return self.path/'runs/all'

    def test_replay_graph_matches_original_and_no_second_parse(self):
        dest=self.package()
        original=a.parse_exact_nt(dest/'avaliacao.nt')
        self.assertEqual(a.verify_package(dest,replay=True)['reexecucao'],'equivalente')
        manifest=a.read_json(dest/'manifesto.json');rows=a.read_json(dest/'revisoes.json')
        snapshot,delta=i._reexecutar(dest,manifest,rows,None)
        self.assertEqual(set(original),set(delta))
        def results(graph):
            return {code:sorted(a.canonical(r.as_dict()) for r in rr) for code,rr in
                    i.resultados_pacote(graph,manifest,rows[-1]['configuracao'],snapshot).items()}
        self.assertEqual(results(original),results(delta))
        with patch.object(a,'parse_exact_nt',wraps=a.parse_exact_nt) as parse:
            result=i.calcular(dest)
        self.assertEqual([x.args[0].name for x in parse.call_args_list],['projecao.nt'])
        self.assertEqual(result.proveniencia['reexecucao'],'equivalente')

    def test_rehashed_altered_delta_still_refused(self):
        dest=self.package();path=dest/'avaliacao.nt'
        path.write_bytes(path.read_bytes()+b'<urn:s> <urn:p> <urn:o> .\n')
        manifest=a.read_json(dest/'manifesto.json')
        manifest['ficheiros_sha256']['avaliacao.nt']=hashlib.sha256(path.read_bytes()).hexdigest()
        (dest/'manifesto.json').write_text(a.canonical(manifest),encoding='utf-8')
        a.verify_package(dest)
        for replay in (lambda:a.verify_package(dest,replay=True),lambda:i.calcular(dest)):
            with self.assertRaisesRegex(ValueError,'reexecução'):replay()

    def test_fingerprint_exact_bytes_and_multiplicity(self):
        subject=URIRef('urn:á');predicate=URIRef('urn:p')
        terms=[URIRef('urn:o'),Literal('Olá\n"\\'),Literal('030',datatype=XSD.integer,normalize=False),
               Literal('30',datatype=XSD.decimal),Literal('x',lang='PT'),Literal(True),
               Literal('2026-01-01T01:00:00+01:00',datatype=XSD.dateTime)]
        triples=[(subject,predicate,t) for t in terms]+[(subject,predicate,terms[0])]
        expected=hashlib.sha256(b''.join(sorted(hashlib.sha256(a.canonical([p.term_key(t) for t in row]).encode('utf-8')).digest() for row in triples))).hexdigest()
        fp=p.Fingerprint()
        for row in reversed(triples):fp.triple(*row)
        self.assertEqual(fp.finish(),{'triplos':len(triples),'sha256_valores_rdf':expected})
        with self.assertRaises(ValueError):fp.triple(subject,predicate,BNode())

    def test_graph_listing_keeps_only_nonempty_named_graphs(self):
        ds=Dataset();row=(URIRef('urn:s'),URIRef('urn:p'),Literal('x'))
        ds.default_graph.add(row);ds.graph(URIRef('urn:empty'))
        ds.graph(URIRef('urn:registered')).add(row)
        ds.graph(URIRef(p.GRAPH_PREFIX+'a'*32)).add(row)
        class Remote:
            def select(self,query):return ds.query(query)
        src=Remote()
        old={str(r.g) for r in src.select('SELECT DISTINCT ?g WHERE { GRAPH ?g { ?s ?p ?o } }')}
        self.assertEqual(p.graphs(src),old)
        with self.assertRaisesRegex(ValueError,'não registados'):p.check_graphs(src,{})

    def test_construct_projection_matches_original_select(self):
        graph=sample()
        for lesson in list(graph.subjects(a.ADS.pertenceAVersao,V)):
            graph.remove((lesson,a.ADS.pertenceAVersao,V))
            graph.add((V,a.ADS.incluiAulaNaVersao,lesson))
        class Remote:
            def select(self,query):return graph.query(query)
            def construct_triples(self,query):
                if not query.startswith('CONSTRUCT '):raise AssertionError(query)
                return set(graph.query(query).graph)
        source=Remote()
        old=a.m.project(source,V);new=c._current_projection(source,V)
        self.assertEqual(set(old),set(new))
        self.assertEqual(a.projection_bytes(old),a.projection_bytes(new))

    def test_graph_fingerprint_equals_file_and_remote_proof(self):
        from tests.test_avaliacoes_variantes import Local
        dest=self.package();manifest=a.read_json(dest/'manifesto.json')
        graph=a.parse_exact_nt(dest/'avaliacao.nt')
        self.assertEqual(p.fingerprint_graph(graph),p.fingerprint(dest/'avaliacao.nt'))
        source=Local()
        # Verificar o caminho sem depender da publicação de uma versão de teste.
        fp=p.fingerprint(dest/'avaliacao.nt'); rows=a.read_json(dest/'revisoes.json')
        entry={'manifesto':manifest,'impressao':fp,'grafo':p.GRAPH_PREFIX+'a'*32}
        with patch.object(p,'read_registry',return_value=({manifest['execucao']:entry},rows)), \
             patch.object(p,'check_graphs'),patch.object(source,'fingerprint',return_value=fp):
            expected=p.verify(source,dest)
            with patch.object(p,'fingerprint',side_effect=AssertionError('releitura NT desnecessária')):
                self.assertEqual(i.calcular(dest,client=source).proveniencia['publicacao'],expected)
            with patch.object(source,'fingerprint',return_value={'triplos':0,'sha256_valores_rdf':'bad'}):
                with self.assertRaisesRegex(ValueError,'Conteúdo publicado divergente'):
                    i.calcular(dest,client=source)

    def test_frozen_hashes_equal_full_comparison_and_reuse_root(self):
        from tests.test_avaliacoes_variantes import Local
        from tests.support.verificar_comparacao_qualidade import prepare
        from scripts import servicos_diferencas as d
        src=Local(); data=prepare(src,self.path/'proof')
        va,vb=map(URIRef,data['versions']); original,_=d.root(src,va)
        expected=[d.compare(src,str(original),str(v),limite=1) for v in (va,vb)]
        proof=d.FrozenComparison(src)
        with patch.object(d,'_projection_records',wraps=d._projection_records) as project,patch.object(d,'inspect',wraps=d.inspect) as inspect:
            for version,full in zip((va,vb),expected):
                self.assertEqual(proof.hashes(src,str(original),str(version)),
                    {k:full[k] for k in ('sha256_esquerda','sha256_direita')})
            self.assertEqual(inspect.call_count,1)
            self.assertEqual([x.args[1] for x in project.call_args_list],[original,va,vb])
        # Cada tarefa tem cache independente e verifica alterações imutáveis.
        g=src.dataset.default_graph
        lesson=next(g.subjects(a.ADS.pertenceAVersao,va))
        g.set((lesson,a.ADS.inscritosTurno,Literal(999)))
        with self.assertRaisesRegex(ValueError,'Atributo não editável'):
            d.FrozenComparison(src).hashes(src,str(original),str(va))

    def test_external_sort_is_exact_and_preserves_duplicate_lines(self):
        from scripts.qualidade_hash import graph_hash, file_hash
        graph=Graph();predicate=URIRef('urn:p')
        for j in range(130):
            graph.add((URIRef(f'urn:s{j}'),predicate,Literal('a\r\n"\\é'+str(j),lang='pt')))
        graph.add((URIRef('urn:integer'),predicate,Literal('003',datatype=XSD.integer,normalize=False)))
        graph.add((URIRef('urn:date'),predicate,Literal('2026-01-01T01:00:00+01:00',datatype=XSD.dateTime)))
        path=self.path/'sort.nt';graph.serialize(destination=path,format='nt')
        expected=hashlib.sha256(a.projection_bytes(graph)).hexdigest()
        for size in (1,128,1024*1024):
            self.assertEqual(graph_hash(graph,chunk_bytes=size),expected)
            self.assertEqual(file_hash(path,chunk_bytes=size),expected)
        path.write_bytes(path.read_bytes()+path.read_bytes().splitlines(keepends=True)[0])
        self.assertNotEqual(file_hash(path,chunk_bytes=128),expected)
        self.assertEqual(file_hash(path,chunk_bytes=128),hashlib.sha256(b''.join(sorted(path.read_bytes().splitlines(keepends=True)))).hexdigest())
        graph.add((BNode(),predicate,Literal('x')))
        with self.assertRaises(ValueError):graph_hash(graph)

    def test_streamed_structural_hash_matches_canonical_with_repeated_and_escaped_values(self):
        from scripts import servicos_diferencas as d
        from scripts.bases_variantes import BaseVariante,Membro
        from scripts.servicos_atualizacao import digest
        g=Graph();h=a.ADS['h'];semester=a.ADS['s'];year=a.ADS['y'];members=[];rows=set()
        for j in range(90):
            lesson=a.ADS[f'a-{j}'];occ=a.ADS[f'o-{89-j}'];members.append(Membro(lesson,occ,()))
            rows.update({(lesson,RDF.type,a.ADS.Aula),(lesson,a.ADS.pertenceAVersao,V),
                         (lesson,a.ADS.representaOcorrencia,occ),(lesson,a.ADS.pertenceAHorario,h),
                         (lesson,a.ADS.emSemestre,semester),(lesson,a.ADS.inscritosTurno,Literal(str(j%5),datatype=XSD.integer)),
                         (lesson,a.ADS.caracteristicaPedida,Literal('a\n"é',lang='pt'))})
        base=BaseVariante(V,h,semester,year,1,'2022/2023',tuple(members))
        with patch.object(d,'snapshot',return_value=rows):
            expected=digest(d.project(g,V,base))
            actual,original=d._frozen_hash(g,V,base)
            self.assertEqual(actual,expected)
            self.assertEqual(d._frozen_hash(g,V,base,original)[0],expected)
