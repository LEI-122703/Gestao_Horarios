import unittest
from rdflib import Graph, RDF, RDFS, Literal, XSD
from scripts.servicos_consulta import ADS, consultar, primeira_data, contar_aulas

V,V2,H,A,B,C,D,T,U,K,G,S,P,Q,E=(ADS[x] for x in ('v','v2','h','a','b','c','d','t','u','k','g','s','p','q','e'))

def fixture():
    g=Graph()
    for node,cls,label in ((H,'Horario','Histórico'),(V,'VersaoHorario','Original'),(V2,'VersaoHorario','Variante'),
        (A,'Aula','Álgebra A'),(B,'Aula','Álgebra B'),(C,'Aula','Aula C'),(D,'Aula','Outra versão'),
        (T,'Turno','T1'),(U,'UnidadeCurricular','Álgebra'),(K,'Curso','LEI'),(G,'Turma',' A1,  A10 , B2 '),
        (S,'Sala','Sala 1'),(P,'Professor','Docente P'),(Q,'Professor','Docente Q'),(E,'AtividadeDocente','Atividade')):
        g.add((node,RDF.type,ADS[cls])); g.add((node,RDFS.label,Literal(label,lang='pt')))
    for node in (A,B,C,D):
        g.add((node,ADS.temTurno,T)); g.add((node,ADS.representaOcorrencia,ADS['o-'+str(node).split('#')[-1]]))
    for triple in [(A,ADS.pertenceAVersao,V),(V,ADS.incluiAulaNaVersao,A),(V,ADS.incluiAulaNaVersao,B),(C,ADS.pertenceAVersao,V),(D,ADS.pertenceAVersao,V2),
        (H,ADS.temVersao,V),(V2,ADS.versaoDe,H),(U,ADS.temTurnoDaUnidade,T),(T,ADS.pertenceACurso,K),
        (A,ADS.temTurma,G),(B,ADS.temTurma,ADS.g2),(ADS.g2,RDFS.label,Literal('A10')),
        (S,ADS.recebeAula,A),(A,ADS.ocorreEm,S),(A,ADS.inscritosTurno,Literal(0)),(A,ADS.inscritosTurno,Literal(30)),
        (A,ADS.dataAula,Literal('2022-10-10',datatype=XSD.date)),(B,ADS.dataAula,Literal('2022-10-11',datatype=XSD.date)),
        (P,ADS.nomePessoa,Literal('Docente P')),(Q,ADS.nomePessoa,Literal('Docente Q')),
        (P,ADS.leciona,A),(A,ADS.lecionadaPor,P),(T,ADS.turnoLecionadoPor,Q),
        (E,ADS.docenteDaAtividade,Q),(E,ADS.ucReconciliadaAtividade,U),(E,ADS.nomeUCOrigemAtividade,Literal('Álgebra')),
        (E,ADS.estadoCorrespondenciaAtividade,Literal('Confirmada')),(S,ADS.capacidadeNormal,Literal(40))]: g.add(triple)
    return g

class Remote:
    def __init__(self,g): self.g=g; self.calls=[]
    def select(self,q): self.calls.append(q); return self.g.query(q)
    def ask(self,q): self.calls.append(q); return bool(self.g.query(q))
    def update(self,q): raise AssertionError('Escrita proibida')

class QueryTests(unittest.TestCase):
    def setUp(self): self.g=fixture()
    def aulas(self,**f): return consultar(self.g,'aulas',filtros={'versao':str(V),**f})
    def ids(self,result): return [r['id'] for r in result['itens']]
    def test_pagination_unique_and_bounded(self):
        pages=[consultar(self.g,'aulas',filtros={'versao':str(V)},pagina=p,limite=2,total=True) for p in (1,2,3)]
        self.assertEqual(self.ids(pages[0])+self.ids(pages[1]),list(map(str,(A,B,C))))
        self.assertTrue(pages[0]['tem_seguinte']); self.assertFalse(pages[1]['tem_seguinte']); self.assertEqual(pages[2]['itens'],[])
        self.assertEqual([p['total'] for p in pages],[3]*3)
    def test_version_required_and_exists(self):
        for f in ({},{'versao':str(ADS.missing)},{'versao':'urn:outside'}):
            with self.assertRaises(ValueError): consultar(self.g,'aulas',filtros=f)
    def test_exact_filters_and_inverse(self):
        for key,value in [('sala',S),('docente',P)]: self.assertEqual(self.ids(self.aulas(**{key:str(value)})),[str(A)])
        for key,value in [('uc',U),('curso',K),('turno',T)]: self.assertEqual(len(self.aulas(**{key:str(value)})['itens']),3)
    def test_turma_token(self):
        self.assertEqual(self.ids(self.aulas(turma='a1')),[str(A)])
        self.assertEqual(self.ids(self.aulas(turma='A10')),[str(A),str(B)])
        self.assertEqual(self.ids(self.aulas(turma='A')),[])
    def test_date_range(self):
        self.assertEqual(self.ids(self.aulas(data_de='2022-10-10',data_ate='2022-10-10')),[str(A)])
        for f in ({'data_de':'2022-02-30'},{'data_de':'2022-10-11','data_ate':'2022-10-10'}):
            with self.assertRaises(ValueError): self.aulas(**f)
    def test_teacher_activity_not_assignment(self):
        self.assertEqual(self.ids(self.aulas(docente=str(Q))),[])
        self.assertEqual(self.ids(consultar(self.g,'atividades',filtros={'docente':str(Q)})),[str(E)])
        self.assertEqual(self.ids(consultar(self.g,'docentes',filtros={'pesquisa':'docente q'})),[str(Q)])
    def test_missing_and_multiple_values_preserved(self):
        fields=self.aulas()['itens'][0]['campos']; self.assertEqual({x['valor'] for x in fields['inscritos']},{'0','30'})
        self.assertEqual(fields['fim'],[]); self.assertEqual(fields['sala'][0]['rotulos'],['Sala 1'])
        self.assertEqual(fields['data'][0]['datatype'],str(XSD.date))
    def test_schedules_versions_rooms(self):
        self.assertEqual(self.ids(consultar(self.g,'horarios')),[str(H)])
        self.assertEqual(self.ids(consultar(self.g,'versoes',filtros={'horario':str(H)})),[str(V),str(V2)])
        self.assertEqual(self.ids(consultar(self.g,'salas',filtros={'pesquisa':'sala 1'})),[str(S)])
    def test_literal_search_and_injection(self):
        self.assertEqual(self.ids(self.aulas(pesquisa='álgebra a')),[str(A)])
        self.assertEqual(self.ids(self.aulas(pesquisa='álgebra')),[str(A),str(B),str(C)])
        self.assertEqual(self.ids(self.aulas(pesquisa='" ) } UNION { ?id ?p ?o } #')),[])
        for f in ({'versao':str(V)+'> } UNION {'},{'pesquisa':'x\n'},{'turma':'A1,B2'},{'unknown':'x'}):
            with self.assertRaises(ValueError): self.aulas(**f)
    def test_variant_search_by_uc_and_turno(self):
        self.g.set((D, RDFS.label, Literal('Representação ocorrencia-d', lang='pt')))
        self.g.add((D, ADS.dataAula, Literal('2023-02-08', datatype=XSD.date)))
        filtros = {'versao': str(V2), 'pesquisa': 'ÁLGEB'}
        for search in ('ÁLGEB', 't1', 'ocorrencia-d'):
            result = consultar(self.g, 'aulas', filtros=dict(filtros, pesquisa=search), total=True)
            self.assertEqual(self.ids(result), [str(D)])
            self.assertEqual(result['total'], 1)
        self.assertEqual(primeira_data(self.g, str(V2), filtros={'pesquisa': 'álgeb'}), '2023-02-08')
        self.assertEqual(contar_aulas(self.g, filtros), 1)
        self.assertEqual(self.ids(self.aulas(pesquisa='ocorrencia-d')), [])
        self.assertEqual(self.ids(consultar(Remote(self.g), 'aulas', filtros=filtros)), [str(D)])

    def test_remote_bounded_and_no_writes(self):
        remote=Remote(self.g); before=set(self.g); kwargs=dict(filtros={'versao':str(V)},pagina=2,limite=1,total=True)
        self.assertEqual(consultar(remote,'aulas',**kwargs),consultar(self.g,'aulas',**kwargs))
        self.assertIn('LIMIT 2 OFFSET 1',remote.calls[1]); self.assertIn('VALUES ?id { <'+str(B)+'> }',remote.calls[2]); self.assertEqual(set(self.g),before)
    def test_validation_before_query(self):
        remote=Remote(self.g)
        for kwargs in ({'pagina':0},{'limite':201},{'limite':True},{'total':1},{'filtros':{'sala':'x'}}):
            with self.assertRaises(ValueError): consultar(remote,'salas',**kwargs)
        self.assertEqual(remote.calls,[])

    def test_historical_sample(self):
        from scripts.gerar_ontologia import build_ontology, ROOT
        data=ROOT/'data/sample'
        graph,n,_=build_ontology(data/'horarios.csv',data/'salas.csv',limite=100)
        self.assertEqual(n,100)
        version=str(ADS['versaohorario-csv-iscte-2022-2023-s1-original'])
        result=consultar(graph,'aulas',filtros={'versao':version,'turma':'MEA1'},limite=2,total=True)
        self.assertEqual(result['total'],20); self.assertEqual(len(result['itens']),2)
        self.assertEqual(consultar(graph,'salas',limite=2,total=True)['total'],131)
