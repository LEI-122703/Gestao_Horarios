"""Regressões da integração histórica, sem rede e sem tocar nos CSV."""
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from rdflib import RDF, RDFS, OWL
from rdflib.compare import isomorphic
from scripts.analisar_docentes import FIELDS, CONFIRMED, analyse, read_csv
from scripts.importar_docentes import import_teachers, professor_iri
from scripts.modelo_ontologia import BASE as ADS, ROOT, load_model, make, stable_id

TEACHERS = ROOT / 'data/scraped/docentes_uc_parcial.csv'
TIMETABLE = ROOT / 'data/sample/horarios.csv'


class TeacherImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = read_csv(TEACHERS, FIELDS)
        timetable = read_csv(TIMETABLE, ('Curso', 'Unidade de execução', 'Turno', 'Dia'))
        cls.results, cls.coverage, _ = analyse(rows, timetable)
        cls.graph = load_model()
        for row in cls.coverage:
            make(cls.graph, 'UnidadeCurricular', stable_id(row['curso'],row['unidade_curricular']), row['unidade_curricular'], iri_prefix='unidadeexecucao')
        cls.before = set(cls.graph)
        cls.summary = import_teachers(cls.graph, TEACHERS, TIMETABLE)
        cls.activities = set(cls.graph.subjects(RDF.type, ADS.AtividadeDocente))

    def test_counts_and_unchanged_base(self):
        self.assertEqual(self.summary, {'docentes':467,'atividades':2421,'correspondencias':{'Confirmada':712,'Ambígua':425,'Não encontrada':1284}})
        self.assertEqual(len(self.activities),2421)
        self.assertEqual(len(set(self.graph.subjects(RDF.type, ADS.Professor))),467)
        self.assertTrue(self.before <= set(self.graph))
        self.assertEqual(len(set(self.graph.subjects(RDF.type, ADS.UnidadeCurricular))),759)

    def test_all_evidence_and_targets(self):
        expected = {json.dumps({k:r[k] for k in FIELDS},ensure_ascii=False,sort_keys=True,separators=(',',':')):r for r in self.results}
        actual = set()
        states = Counter()
        pairs = set()
        for activity in self.activities:
            raw = str(self.graph.value(activity, ADS.registoOrigemAtividade, any=False))
            actual.add(raw)
            row = expected[raw]
            state = str(self.graph.value(activity, ADS.estadoCorrespondenciaAtividade, any=False))
            states[state] += 1
            self.assertEqual(state,row['estado_correspondencia'])
            teacher = self.graph.value(activity, ADS.docenteDaAtividade, any=False)
            self.assertEqual(teacher,professor_iri(row['docente_id']))
            self.assertEqual(int(self.graph.value(activity, ADS.semestreAtividade, any=False)),int(row['semestre'][0]))
            self.assertEqual(str(self.graph.value(activity, ADS.indicacaoCoordenacaoAtividade, any=False)),row['coordenador'])
            targets = set(self.graph.objects(activity, ADS.ucReconciliadaAtividade))
            if state == CONFIRMED:
                self.assertEqual(targets,{ADS['unidadeexecucao-'+stable_id(row['curso_horarios'],row['uc_horarios'])]})
                pairs.add((teacher,next(iter(targets))))
            else:
                self.assertFalse(targets)
        self.assertEqual(actual,set(expected))
        self.assertEqual(len(pairs),643)
        self.assertEqual(len({p for p,u in pairs}),327)
        self.assertEqual(states,Counter({'Confirmada':712,'Ambígua':425,'Não encontrada':1284}))

    def test_no_invented_assignments(self):
        for prop in (ADS.associadoAUnidade, ADS.temProfessorAssociado, ADS.coordenaUnidade, ADS.coordenadaPor, ADS.leciona, ADS.lecionadaPor, ADS.lecionaTurno, ADS.turnoLecionadoPor, OWL.sameAs):
            self.assertFalse(list(self.graph.subject_objects(prop)))

    def test_repeat_and_lf_crlf(self):
        before=set(self.graph)
        import_teachers(self.graph,TEACHERS,TIMETABLE)
        self.assertEqual(before,set(self.graph))
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'teachers.csv'
            raw=TEACHERS.read_bytes().replace(b'\r\n',b'\n')
            path.write_bytes(raw if raw!=TEACHERS.read_bytes() else raw.replace(b'\n',b'\r\n'))
            import_teachers(self.graph,path,TIMETABLE)
            added=set(self.graph)-before
            self.assertEqual(len(added),2421)
            self.assertTrue(all(p==ADS.sha256FonteAtividade for s,p,o in added))
            for triple in added: self.graph.remove(triple)
        self.assertEqual(before,set(self.graph))

    def test_missing_target_rejected_without_writes(self):
        graph=load_model()
        before=set(graph)
        with self.assertRaisesRegex(ValueError,'UC reconciliada ausente'):
            import_teachers(graph,TEACHERS,TIMETABLE)
        self.assertEqual(before,set(graph))

    def test_homonyms_not_merged(self):
        self.assertNotEqual(professor_iri('id-a'),professor_iri('id-b'))
        people=set(self.graph.subjects(RDF.type,ADS.Professor))
        self.assertEqual(len({self.graph.value(p,ADS.identificadorPessoa,any=False) for p in people}),467)
