import csv
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from rdflib import Literal, OWL, RDF, RDFS, XSD

from scripts.calendario_letivo import classify_date, load_calendar
from scripts.gerar_ontologia import as_date, load_classes
from scripts.modelo_ontologia import BASE as ADS, ROOT, load_model, make


class IdentidadeTemporalidadeTests(unittest.TestCase):
    def setUp(self):
        self.graph = load_model()
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "horarios.csv"

    def write_rows(self, rows):
        fields = ["Curso", "Unidade de execução", "Turno", "Sala da aula", "Dia", "Início", "Fim"]
        with self.path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter=";")
            writer.writerow(fields)
            writer.writerows(rows)

    @staticmethod
    def row(course="Curso A", room="AA1.01", day="12/09/2022"):
        return (course, "Unidade", "T1", room, day, "09:00", "10:00")

    def test_classes_dominios_contradominios_e_inversas(self):
        for cls in (ADS.OcorrenciaAula, ADS.AnoLetivo, ADS.Semestre):
            self.assertIn((cls, RDF.type, OWL.Class), self.graph)
        pairs = (
            (ADS.representaOcorrencia, ADS.temRepresentacao, ADS.Aula, ADS.OcorrenciaAula),
            (ADS.temSemestre, ADS.pertenceAAnoLetivo, ADS.AnoLetivo, ADS.Semestre),
            (ADS.referenteASemestre, ADS.temHorario, ADS.Horario, ADS.Semestre),
            (ADS.referenteAAnoLetivo, ADS.temHorarioNoAno, ADS.Horario, ADS.AnoLetivo),
        )
        for prop, inverse, domain, range_ in pairs:
            self.assertIn((prop, OWL.inverseOf, inverse), self.graph)
            for subject, owner, target in ((prop, domain, range_), (inverse, range_, domain)):
                self.assertIn((subject, RDF.type, OWL.ObjectProperty), self.graph)
                self.assertIn((subject, RDFS.domain, owner), self.graph)
                self.assertIn((subject, RDFS.range, target), self.graph)
        for prop, domain, datatype in (
            (ADS.identificadorOcorrencia, ADS.OcorrenciaAula, XSD.string),
            (ADS.codigoAnoLetivo, ADS.AnoLetivo, XSD.string),
            (ADS.numeroSemestre, ADS.Semestre, XSD.integer),
            (ADS.dataInicioSemestre, ADS.Semestre, XSD.date),
            (ADS.dataFimSemestre, ADS.Semestre, XSD.date),
            (ADS.sha256Fonte, ADS.VersaoHorario, XSD.string),
            (ADS.emSemestre, ADS.Aula, ADS.Semestre),
        ):
            self.assertIn((prop, RDFS.domain, domain), self.graph)
            self.assertIn((prop, RDFS.range, datatype), self.graph)

    def test_restricoes_de_identidade_e_temporalidade(self):
        for cls, prop, cardinality, target in (
            (ADS.Aula, ADS.representaOcorrencia, OWL.qualifiedCardinality, ADS.OcorrenciaAula),
            (ADS.Aula, ADS.emSemestre, OWL.maxQualifiedCardinality, ADS.Semestre),
            (ADS.Horario, ADS.referenteAAnoLetivo, OWL.maxQualifiedCardinality, ADS.AnoLetivo),
            (ADS.Horario, ADS.referenteASemestre, OWL.maxQualifiedCardinality, ADS.Semestre),
            (ADS.OcorrenciaAula, ADS.identificadorOcorrencia, OWL.cardinality, None),
            (ADS.AnoLetivo, ADS.codigoAnoLetivo, OWL.cardinality, None),
            (ADS.Semestre, ADS.pertenceAAnoLetivo, OWL.qualifiedCardinality, ADS.AnoLetivo),
            (ADS.Semestre, ADS.numeroSemestre, OWL.cardinality, None),
            (ADS.Semestre, ADS.dataInicioSemestre, OWL.maxCardinality, None),
            (ADS.Semestre, ADS.dataFimSemestre, OWL.maxCardinality, None),
        ):
            with self.subTest(property=prop):
                matches = [node for node in self.graph.objects(cls, RDFS.subClassOf)
                           if (node, OWL.onProperty, prop) in self.graph]
                self.assertEqual(len(matches), 1)
                self.assertIn((matches[0], cardinality, Literal(1, datatype=XSD.nonNegativeInteger)), self.graph)
                self.assertEqual(self.graph.value(matches[0], OWL.onClass), target)
        self.assertIn((ADS.OcorrenciaAula, OWL.disjointWith, ADS.Aula), self.graph)
        self.assertIn((ADS.AnoLetivo, OWL.disjointWith, ADS.Semestre), self.graph)

    def test_identidade_reimportacao_ordem_duplicados_e_colisao_legada(self):
        first, second = self.row(), self.row(course="CURSO A")
        self.write_rows([first, second, first])
        self.assertEqual(load_classes(self.graph, self.path), 3)
        pairs = dict(self.graph.subject_objects(ADS.representaOcorrencia))
        identifiers = {self.graph.value(node, ADS.identificadorOcorrencia) for node in pairs.values()}
        self.assertEqual(len(pairs), 3)
        self.assertEqual(len(identifiers), 3)
        self.assertTrue(set(pairs).isdisjoint(pairs.values()))
        self.write_rows([second, first, first])
        reordered = load_model()
        self.assertEqual(load_classes(reordered, self.path), 3)
        self.assertEqual(dict(reordered.subject_objects(ADS.representaOcorrencia)), pairs)
        equivalent = load_model()
        load_classes(equivalent, self.path)
        self.assertEqual(dict(equivalent.subject_objects(ADS.representaOcorrencia)), pairs)

    def test_novas_representacoes_conservam_ocorrencia_com_outra_sala_data_e_horas(self):
        self.write_rows([self.row()])
        load_classes(self.graph, self.path)
        original, occurrence = next(self.graph.subject_objects(ADS.representaOcorrencia))
        identifier = self.graph.value(occurrence, ADS.identificadorOcorrencia, any=False)
        version = make(self.graph, "VersaoHorario", "variante-teste")
        for key, prop, value in (
            ("sala", ADS.ocorreEm, make(self.graph, "Sala", "outra")),
            ("horas", ADS.horaInicio, Literal("11:00:00", datatype=XSD.time)),
            ("data", ADS.dataAula, Literal("2022-09-13", datatype=XSD.date)),
        ):
            with self.subTest(field=key):
                variation = make(self.graph, "Aula", "variante-" + key)
                for predicate, original_value in list(self.graph.predicate_objects(original)):
                    self.graph.add((variation, predicate, original_value))
                self.graph.set((variation, ADS.pertenceAVersao, version))
                self.graph.set((variation, prop, value))
                self.assertNotEqual(self.graph.value(original, prop), value)
                self.assertEqual(self.graph.value(variation, ADS.representaOcorrencia, any=False), occurrence)
        self.assertEqual(self.graph.value(occurrence, ADS.identificadorOcorrencia, any=False), identifier)

    def test_fronteiras_do_calendario_oficial(self):
        calendar = load_calendar()
        for day, expected in (
            ("2022-09-01", (1, "período de aulas")),
            ("2022-12-17", (1, "período de aulas")),
            ("2022-12-18", (None, "fora dos períodos de aulas")),
            ("2022-12-19", (None, "interrupção letiva")),
            ("2023-01-03", (None, "período de avaliação")),
            ("2023-01-30", (2, "período de aulas")),
            ("2023-02-20", (None, "interrupção letiva")),
            ("2023-04-15", (None, "interrupção letiva")),
            ("2023-05-27", (2, "período de aulas")),
            ("2023-06-07", (None, "período de avaliação")),
            ("2023-07-10", (None, "época especial")),
            ("2026-09-01", (None, "fora dos períodos de aulas")),
            ("", (None, "sem data")),
            ("2022-02-31", (None, "data inválida")),
            ("45000.5", (None, "data inválida")),
        ):
            with self.subTest(day=day):
                self.assertEqual(classify_date(day, as_date(day), calendar), expected)

    def test_importa_ano_semestre_e_lacunas_com_proveniencia(self):
        self.write_rows([self.row(day=day) for day in (
            "2022-09-12", "2023-02-01", "", "2022-02-31", "2023-06-07", "2026-09-01",
        )])
        with patch("scripts.gerar_ontologia.source_calendar", return_value=("fonte-teste", load_calendar())):
            self.assertEqual(load_classes(self.graph, self.path), 6)
        self.assertEqual(list(self.graph.objects(None, ADS.codigoAnoLetivo)), [Literal("2022/2023", datatype=XSD.string)])
        self.assertEqual(Counter(int(self.graph.value(term, ADS.numeroSemestre))
                                 for term in self.graph.objects(None, ADS.emSemestre)), {1: 1, 2: 1})
        aulas = list(self.graph.subjects(RDF.type, ADS.Aula))
        self.assertEqual(sum(self.graph.value(aula, ADS.dataAula) is None for aula in aulas), 2)
        self.assertEqual(len(list(self.graph.subject_objects(ADS.representaOcorrencia))), 6)
        self.assertEqual(Counter(int(self.graph.value(term, ADS.numeroSemestre))
                                 for term in self.graph.objects(None, ADS.referenteASemestre)), {1: 1, 2: 1})
        pending = set(self.graph.subjects(RDF.type, ADS.HorarioImportacaoIndeterminada))
        self.assertEqual(len(pending), 1)
        pending_schedule = next(iter(pending))
        self.assertFalse(list(self.graph.objects(pending_schedule, ADS.referenteASemestre)))
        self.assertEqual(len(list(self.graph.subjects(ADS.pertenceAHorario, pending_schedule))), 4)
        self.assertEqual(list(self.graph.objects(None, ADS.sha256Fonte)),
                         [Literal("fonte-teste", datatype=XSD.string)] * 3)

    def test_csv_externo_com_data_compativel_fica_sem_semestre(self):
        self.write_rows([self.row()])
        self.assertEqual(load_classes(self.graph, self.path), 1)
        self.assertFalse(list(self.graph.objects(None, ADS.emSemestre)))
        self.assertFalse(list(self.graph.objects(None, ADS.referenteAAnoLetivo)))
        fingerprints = list(self.graph.objects(None, ADS.sha256Fonte))
        self.assertEqual(len(fingerprints), 1)
        self.assertRegex(str(fingerprints[0]), r"^[0-9a-f]{64}$")

    def test_fonte_historica_ativa_o_calendario_em_amostra(self):
        path = ROOT / "data/sample/horarios.csv"
        self.assertEqual(load_classes(self.graph, path, limite=50), 50)
        self.assertEqual(len(list(self.graph.subjects(RDF.type, ADS.AnoLetivo))), 1)
        self.assertEqual(len(list(self.graph.subjects(RDF.type, ADS.Semestre))), 2)
        self.assertTrue(list(self.graph.objects(None, ADS.emSemestre)))
