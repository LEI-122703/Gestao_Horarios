"""Testes de consultas e integridade, offline e sem artefactos prévios."""
import unittest
from rdflib import Graph, Literal, RDF, RDFS, XSD
from scripts.modelo_ontologia import BASE as ADS, load_model, make, stable_id
from scripts.analisar_docentes import FIELDS, analyse, read_csv
from scripts.importar_docentes import import_teachers
from scripts.validar_integridade_docentes import validate_teachers, TEACHERS, TIMETABLE
from scripts.consultar_dados import run_query


class TeacherIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph=load_model()
        _,coverage,_=analyse(read_csv(TEACHERS,FIELDS),read_csv(TIMETABLE,('Curso','Unidade de execução','Turno','Dia')))
        for row in coverage:
            u=make(cls.graph,'UnidadeCurricular',stable_id(row['curso'],row['unidade_curricular']),row['unidade_curricular'],iri_prefix='unidadeexecucao')
            if row['curso']:
                c=make(cls.graph,'Curso',row['curso'],row['curso']); cls.graph.add((c,ADS.temUnidadeExecucao,u))
        import_teachers(cls.graph,TEACHERS,TIMETABLE)
        cls.confirmed=next(a for a in cls.graph.subjects(RDF.type,ADS.AtividadeDocente) if str(cls.graph.value(a,ADS.estadoCorrespondenciaAtividade))=='Confirmada')
        cls.ambiguous=next(a for a in cls.graph.subjects(RDF.type,ADS.AtividadeDocente) if str(cls.graph.value(a,ADS.estadoCorrespondenciaAtividade))=='Ambígua')
        cls.teacher=cls.graph.value(cls.confirmed,ADS.docenteDaAtividade)
        cls.unit=cls.graph.value(cls.confirmed,ADS.ucReconciliadaAtividade)

    def test_valid_snapshot(self):
        before=set(self.graph)
        self.assertEqual(validate_teachers(self.graph),[])
        self.assertEqual(before,set(self.graph))

    def test_negative_mutations(self):
        # Alterações independentes, revertidas para não contaminar outros testes.
        cases=[(self.confirmed,ADS.semestreAtividade,Literal(3,datatype=XSD.integer),'evidencia-divergente'),
               (self.confirmed,ADS.docenteDaAtividade,ADS['nao-existe'],'docente-ou-atividade-invalido'),
               (self.confirmed,ADS.sha256FonteAtividade,Literal('a'*64,datatype=XSD.string),'proveniencia-invalida'),
               (self.ambiguous,ADS.ucReconciliadaAtividade,self.unit,'evidencia-divergente'),
               (self.teacher,ADS.lecionaTurno,ADS['turno-ficticio'],'atribuicao-sem-suporte-no-snapshot'),
               (self.teacher,ADS.temAtividadeDocente,self.ambiguous,'inversa-incoerente')]
        # Para a inversa, escolhe inequivocamente um docente diferente do real.
        a=self.ambiguous; other=next(t for t in self.graph.subjects(RDF.type,ADS.Professor) if t!=self.graph.value(a,ADS.docenteDaAtividade))
        cases[-1]=(other,ADS.temAtividadeDocente,a,'inversa-incoerente')
        for s,p,o,code in cases:
            with self.subTest(code=code,p=p):
                before=set(self.graph.objects(s,p))
                try:
                    self.graph.set((s,p,o))
                    self.assertIn(code,{x[0] for x in validate_teachers(self.graph)})
                finally:
                    self.graph.remove((s,p,None))
                    for v in before:self.graph.add((s,p,v))

    def test_missing_and_duplicate(self):
        p=ADS.identificadorPessoa; original=self.graph.value(self.teacher,p)
        other=next(t for t in self.graph.subjects(RDF.type,ADS.Professor) if t!=self.teacher)
        try:
            self.graph.remove((self.teacher,p,None))
            self.assertIn('identificador-invalido',{x[0] for x in validate_teachers(self.graph)})
            self.graph.set((self.teacher,p,self.graph.value(other,p)))
            self.assertIn('identificador-duplicado',{x[0] for x in validate_teachers(self.graph)})
        finally:self.graph.set((self.teacher,p,original))

    def test_queries_and_coverage(self):
        expected={'docentes':467,'ucs_por_docente':712,'docentes_por_uc':712,'coordenacao_docentes':445,'proveniencia_docentes':2421,'cobertura_docentes':759}
        for name,count in expected.items():
            with self.subTest(name=name):
                rows=list(run_query(self.graph,name)); self.assertEqual(len(rows),count)
                if name=='cobertura_docentes': self.assertEqual(sum(int(r.totalDocentes)>0 for r in rows),417)
        semester=self.graph.value(self.confirmed,ADS.semestreAtividade)
        rows=list(run_query(self.graph,'ucs_por_docente',{'docente':self.teacher,'semestre':semester}))
        self.assertTrue(rows);self.assertTrue(all(r.docente==self.teacher and r.semestre==semester for r in rows))
        rows=list(run_query(self.graph,'proveniencia_docentes',{'estado':Literal('Ambígua',datatype=XSD.string)}))
        self.assertEqual(len(rows),425);self.assertTrue(all(r.uc is None for r in rows))
        rows=list(run_query(self.graph,'docentes_por_uc',{'uc':self.unit}))
        self.assertTrue(rows);self.assertTrue(all(r.uc==self.unit for r in rows))


class TimetableQueryTests(unittest.TestCase):
    def test_scope_and_capacity(self):
        graph=Graph(); v=ADS['test-v']; other=ADS['test-other']; u=ADS['test-uc']; t=ADS['test-turno']; room=ADS['test-sala']
        graph.add((v,RDF.type,ADS.VersaoHorario));graph.add((other,RDF.type,ADS.VersaoHorario));graph.add((t,ADS.eDeUnidade,u));graph.add((room,RDF.type,ADS.Sala));graph.add((room,ADS.capacidadeNormal,Literal(30)))
        def aula(name,version,number,has_room=True):
            a=ADS[name]
            for p,o in [(RDF.type,ADS.Aula),(ADS.pertenceAVersao,version),(ADS.representaOcorrencia,ADS[name+'-occ']),(ADS.temTurno,t)]:graph.add((a,p,o))
            if number is not None:graph.add((a,ADS.inscritosTurno,Literal(number)))
            if has_room:graph.add((a,ADS.ocorreEm,room))
            return a
        a=aula('a',v,45); aula('b',v,30); c=aula('c',v,20,False); d=aula('d',v,-1); e=aula('e',v,40); graph.add((e,ADS.inscritosTurno,Literal(41))); aula('f',other,99)
        self.assertEqual(len(list(run_query(graph,'aulas_por_versao',{'versao':v}))),6) # e has two asserted enrolments
        self.assertEqual({r.aula for r in run_query(graph,'sobrelotacao_por_versao',{'versao':v})},{a})
        self.assertEqual({r.aula for r in run_query(graph,'capacidade_indeterminada_por_versao',{'versao':v})},{c,d,e})
        with self.assertRaises(ValueError):run_query(graph,'aulas_por_versao')
        with self.assertRaises(ValueError):run_query(graph,'docentes',{'versao':v})
        with self.assertRaises(ValueError):run_query(graph,'aulas_por_versao',{'versao':ADS['inexistente']})
