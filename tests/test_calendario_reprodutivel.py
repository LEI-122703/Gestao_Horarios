import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.gerar_ontologia import load_classes, source_calendar, source_fingerprints, write_quality_report
from scripts.modelo_ontologia import BASE as ADS, ROOT, load_model


class CalendarioReprodutivelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.directory = Path(temporary.name)
        cls.originals = {
            path: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (ROOT / "data/sample/horarios.csv", ROOT / "data/sample/salas.csv",
                         ROOT / "data/scraped/docentes_uc_parcial.csv", ROOT / "ontology/modelo.owl")
        }
        source = ROOT / "data/sample/horarios.csv"
        lf = source.read_bytes().replace(b"\r\n", b"\n")
        cls.lf = cls.directory / "horarios-lf.csv"
        cls.crlf = cls.directory / "horarios-crlf.csv"
        cls.lf.write_bytes(lf)
        cls.crlf.write_bytes(lf.replace(b"\n", b"\r\n"))

    def test_reconhece_as_duas_variantes_e_distingue_os_hashes_binarios(self):
        expected_lf = "b734574dcac8ea5a88c14b883bd4bf71459c5ff22ef6fcb0e655b75b7b83a72a"
        expected_crlf = "7ec3e6a523679a42ca521929b2e402028ddb101d37f51ec9f434c04a1ebfac80"
        self.assertEqual(source_fingerprints(self.crlf), (expected_crlf, expected_lf))
        self.assertEqual(source_fingerprints(self.lf), (expected_lf, expected_lf))
        self.assertNotEqual(expected_crlf, expected_lf)
        binary_crlf, calendar_crlf = source_calendar(self.crlf)
        binary_lf, calendar_lf = source_calendar(self.lf)
        self.assertEqual((binary_crlf, binary_lf), (expected_crlf, expected_lf))
        self.assertIsNotNone(calendar_crlf)
        self.assertEqual(calendar_crlf, calendar_lf)
        self.assertEqual(calendar_crlf["sha256_horarios_canonico"], expected_lf)

    def test_preserva_conteudo_espacos_ordem_bom_e_cr_isolado(self):
        original = self.lf.read_bytes()
        header, first, second, rest = original.split(b"\n", 3)
        mutated = self.directory / "horarios-alterado.csv"
        for change in (
            b"\n".join((header, first + b" ", second, rest)),
            b"\n".join((header, second, first, rest)),
            b"\n".join((header, first.replace(b";", b":", 1), second, rest)),
            b"\xef\xbb\xbf" + original,
            original.replace(b"\n", b"\r", 1),
        ):
            with self.subTest(prefix=change[:16]):
                self.assertNotEqual(change, original)
                mutated.write_bytes(change)
                self.assertIsNone(source_calendar(mutated)[1])

    def test_as_aulas_ocorrencias_e_classificacoes_da_amostra_sao_identicas(self):
        crlf_graph, lf_graph = load_model(), load_model()
        for graph, source in ((crlf_graph, self.crlf), (lf_graph, self.lf)):
            self.assertEqual(load_classes(graph, source, limite=50), 50)
            self.assertEqual(list(graph.objects(None, ADS.sha256Fonte))[0].toPython(),
                             source_fingerprints(source)[0])
        for property_ in (ADS.representaOcorrencia, ADS.identificadorOcorrencia, ADS.emSemestre):
            expected = set(crlf_graph.subject_objects(property_))
            self.assertTrue(expected)
            self.assertEqual(expected, set(lf_graph.subject_objects(property_)))

    def test_relatorios_temporais_e_ficheiros_originais(self):
        temporal = []
        for source in (self.crlf, self.lf):
            report = source.with_suffix(".md")
            write_quality_report(source, ROOT / "data/sample/salas.csv", [], report)
            section = report.read_text(encoding="utf-8").split("## Distribuição temporal e semestres", 1)[1]
            temporal.append(section.split("## Salas e capacidades", 1)[0])
        self.assertEqual(*temporal)
        self.assertIn("1.º semestre — 25849", temporal[0])
        self.assertIn("2.º semestre — 33", temporal[0])
        for path, digest in self.originals.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest, path.name)
