"""Testes locais da recolha preparada e da reconciliação, sem fazer scraping."""
import csv
import hashlib
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import analisar_docentes as analysis
from scripts import docentes_iscte as scraper


def teacher(**changes):
    row = dict(docente_id="pessoa-1", docente="Pessoa Um", ano_letivo="2022/2023",
               semestre="1º", unidade_curricular="Álgebra I", codigo_uc_fonte="00123",
               cursos_fonte="Curso A;", coordenador="Sim",
               url_uc="https://fenix-mais.iscte-iul.pt/courses/00123-987654",
               url_fonte="https://ciencia.iscte-iul.pt/authors/pessoa-1/teaching",
               recolhido_em="2026-10-21T13:35:24+00:00", _linha=2)
    row.update(changes)
    return row


def lesson(**changes):
    row = {"Curso": "CA", "Unidade de execução": "Álgebra I", "Turno": "00123TP01",
           "Dia": "21/10/2022", "_linha": 2}
    row.update(changes)
    return row


def match(row, lessons=None):
    targets, by_code, by_name = analysis.build_index(lessons or [lesson()])
    return analysis.match_row(row, targets, by_code, by_name)


class CorrespondenciaDocentesTests(unittest.TestCase):
    def test_normalizacao_preserva_prefixos_e_distincao_i_ii(self):
        self.assertEqual(analysis.normalize_name(" ÁLGEBRA   I "), analysis.normalize_name("Algebra I"))
        self.assertNotEqual(analysis.normalize_name("Álgebra I"), analysis.normalize_name("Álgebra II"))
        self.assertEqual(analysis.normalize_code("00123"), "123")
        self.assertEqual(analysis.normalize_code("L00123"), "l00123")
        self.assertNotEqual(analysis.normalize_code("L00123"), analysis.normalize_code("00123"))
        self.assertEqual(analysis.normalize_code("--"), "")

    def test_codigos_em_urls_preservam_underscore_e_rejeitam_host_alheio(self):
        self.assertEqual(analysis.url_code("https://fenix-mais.iscte-iul.pt/courses/tea_0-123"), "tea_0")
        self.assertEqual(analysis.url_code("https://fenix-mais.iscte-iul.pt/courses/00123-0-987654"), "123")
        self.assertEqual(analysis.url_code("https://outro.example/courses/00123-123"), "")
        unknown = "https://fenix-mais.iscte-iul.pt/courses/00123-outra-edicao-123"
        self.assertEqual(analysis.url_code(unknown), "")
        self.assertEqual(match(teacher(url_uc=unknown))["estado_correspondencia"], analysis.AMBIGUOUS)

    def test_codigo_de_turno_requer_sufixo_reconhecido(self):
        for value in ("00123TP01", "L00123T02", "M8315PL01"):
            self.assertIsNotNone(analysis.TURN_CODE.fullmatch(value))
        for value in ("TMI_TP01", "00123", "00123XYZ01", "T01"):
            self.assertIsNone(analysis.TURN_CODE.fullmatch(value))

    def test_codigo_nome_e_ano_confirmam_uc(self):
        result = match(teacher())
        self.assertEqual(result["estado_correspondencia"], analysis.CONFIRMED)
        self.assertEqual(result["curso_horarios"], "CA")
        self.assertEqual(result["codigo_comparacao"], "123")
        self.assertEqual(result["numero_candidatos"], 1)

    def test_apenas_nome_nao_confirma_correspondencia(self):
        result = match(teacher(codigo_uc_fonte="", url_uc=""))
        self.assertEqual(result["estado_correspondencia"], analysis.AMBIGUOUS)
        self.assertEqual(result["uc_horarios"], "")
        self.assertEqual(result["numero_candidatos"], 1)

    def test_apenas_codigo_nao_ignora_nome_divergente(self):
        result = match(teacher(unidade_curricular="Álgebra II"))
        self.assertEqual(result["estado_correspondencia"], analysis.AMBIGUOUS)
        self.assertEqual(result["curso_horarios"], "")

    def test_varios_contextos_nao_escolhem_primeiro_candidato(self):
        result = match(teacher(), [lesson(), lesson(Curso="CB")])
        self.assertEqual(result["estado_correspondencia"], analysis.AMBIGUOUS)
        self.assertEqual(result["numero_candidatos"], 2)
        self.assertEqual(result["uc_horarios"], "")

    def test_codigo_campo_url_contraditorio_impede_confirmacao(self):
        result = match(teacher(url_uc="https://fenix-mais.iscte-iul.pt/courses/456-987654"))
        self.assertEqual(result["estado_correspondencia"], analysis.AMBIGUOUS)
        self.assertIn("codigo_campo_url_divergente", result["avisos_dados"])

    def test_ano_incompativel_ou_desconhecido_fica_ambiguo(self):
        for row, timetable in ((teacher(ano_letivo="2023/2024"), lesson()),
                               (teacher(ano_letivo="inválido"), lesson()),
                               (teacher(), lesson(Dia=""))):
            with self.subTest(row=row, timetable=timetable):
                self.assertEqual(match(row, [timetable])["estado_correspondencia"], analysis.AMBIGUOUS)
        self.assertEqual(analysis.inferred_year(analysis.parse_date("31/08/2023")), "2022/2023")
        self.assertEqual(analysis.inferred_year(analysis.parse_date("01/09/2023")), "2023/2024")

    def test_codigo_reutilizado_na_recolha_exige_revisao(self):
        rows = [teacher(), teacher(unidade_curricular="Outro nome")]
        results, _, stats = analysis.analyse(rows, [lesson()])
        self.assertIn("123", stats["codigos_com_varios_nomes"])
        self.assertTrue(all(row["estado_correspondencia"] == analysis.AMBIGUOUS for row in results))

    def test_ausencia_de_candidatos_e_nao_encontrada(self):
        result = match(teacher(unidade_curricular="Sem equivalente", codigo_uc_fonte="99999",
                               url_uc="https://fenix-mais.iscte-iul.pt/courses/99999-123"))
        self.assertEqual(result["estado_correspondencia"], analysis.NOT_FOUND)
        self.assertEqual(json.loads(result["candidatos"]), [])

    def test_qualidade_distingue_duplicados_timestamp_e_marcadores(self):
        rows = [teacher(cursos_fonte="--"), teacher(cursos_fonte="--"),
                teacher(cursos_fonte="--", recolhido_em="2026-10-22T10:00:00+00:00")]
        stats = analysis.quality(rows)
        self.assertEqual(stats["duplicados_integrais"], 1)
        self.assertEqual(stats["duplicados_sem_timestamp"], 2)
        self.assertEqual(stats["repeticoes_associacao"], 2)
        self.assertEqual(stats["ausentes_com_marcadores"]["cursos_fonte"], 3)
        self.assertEqual(stats["vazios"]["cursos_fonte"], 0)
        self.assertEqual(stats["docentes"], 1)

    def test_identificadores_perfis_e_coordenacao_sao_verificados(self):
        rows = [teacher(), teacher(coordenador="Não"),
                teacher(docente="Outra designação"),
                teacher(docente_id="outro-id", url_fonte="https://ciencia.iscte-iul.pt/authors/outro-id/teaching")]
        stats = analysis.quality(rows)
        self.assertEqual(stats["ids_com_varios_nomes"], 1)
        self.assertEqual(stats["nomes_com_varios_ids"], 1)
        self.assertEqual(stats["coordenacao_contraditoria"], 1)
        self.assertFalse(analysis.profile_valid(teacher(docente_id="id-errado")))

    def test_cobertura_nao_confunde_pessoas_com_atividades(self):
        rows = [teacher(), teacher(semestre="2º"),
                teacher(docente_id="pessoa-2", docente="Pessoa Dois",
                        url_fonte="https://ciencia.iscte-iul.pt/authors/pessoa-2/teaching")]
        _, coverage, stats = analysis.analyse(rows, [lesson()])
        self.assertEqual(stats["resultados"][analysis.CONFIRMED], 3)
        self.assertEqual(stats["ucs_confirmadas"], 1)
        self.assertEqual(coverage[0]["docentes_id_coerente"], 2)
        self.assertEqual(coverage[0]["registos_confirmados"], 3)

    def test_csv_preserva_unicode_bom_e_cursos_com_ponto_virgula(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "docentes.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=scraper.FIELDS, delimiter=";")
                writer.writeheader()
                writer.writerow({field: teacher()[field] for field in scraper.FIELDS})
            rows = analysis.read_csv(path, scraper.FIELDS)
            self.assertEqual(rows[0]["unidade_curricular"], "Álgebra I")
            self.assertEqual(rows[0]["cursos_fonte"], "Curso A;")
            self.assertEqual(rows[0]["_linha"], 2)
            path.write_text("campo;outro\na;b\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Colunas ausentes"):
                analysis.read_csv(path, scraper.FIELDS)


class ScraperPreparadoTests(unittest.TestCase):
    def test_caminhos_relativos_independem_da_pasta_atual(self):
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as directory:
            try:
                os.chdir(directory)
                self.assertEqual(scraper.project_path("data/scraped/novo.csv"),
                                 scraper.ROOT / "data/scraped/novo.csv")
            finally:
                os.chdir(previous)

    def test_ajuda_e_dependencia_ausente_nao_contactam_rede(self):
        with patch.object(scraper, "urlopen", side_effect=AssertionError("Sem rede")), \
             patch.object(scraper, "Client") as client:
            with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as caught:
                scraper.main(["--help"])
            self.assertEqual(caught.exception.code, 0)
            with patch.object(scraper.importlib.util, "find_spec", return_value=None):
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
                    scraper.main([])
            self.assertEqual(caught.exception.code, 2)
            client.assert_not_called()

    def test_descoberta_de_links_respeita_dominio_e_tipo_de_pagina(self):
        document = Mock()
        document.xpath.return_value = ["/authors/a", "/authors/a", "/authors/a/cv",
                                      "/authors/index", "https://outro.example/authors/b"]
        self.assertEqual(scraper.links(document, "/authors"), [scraper.BASE + "/authors/a"])


class DadosDocentesReaisTests(unittest.TestCase):
    def test_relatorios_reais_reconciliam_e_nao_alteram_fontes_ou_owl(self):
        source = scraper.ROOT / "data/scraped/docentes_uc_parcial.csv"
        timetable = scraper.ROOT / "data/sample/horarios.csv"
        protected = [source, timetable, scraper.ROOT / "ontology/modelo.owl", scraper.ROOT / "ontology/horarios.owl"]
        before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in protected}
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(scraper, "urlopen", side_effect=AssertionError("Sem rede")), \
             patch.object(scraper, "Client", side_effect=AssertionError("Sem recolha")):
            folder = Path(directory)
            stats = analysis.create_report(source, timetable, folder)
            self.assertEqual(stats["linhas"], 2421)
            self.assertEqual(stats["docentes"], 467)
            self.assertEqual(stats["resultados"], {analysis.CONFIRMED: 712, analysis.AMBIGUOUS: 425, analysis.NOT_FOUND: 1284})
            self.assertEqual((stats["ucs_confirmadas"], stats["ucs_horarios"]), (417, 759))
            outputs = {path.relative_to(folder).as_posix(): path.read_bytes()
                       for path in folder.rglob("*") if path.is_file()}
            self.assertEqual(set(outputs), {"generated/correspondencias_docentes_uc.csv",
                                            "generated/cobertura_docentes_uc.csv",
                                            "docentes_qualidade_correspondencias.md"})
            analysis.create_report(source, timetable, folder)
            self.assertEqual(outputs, {path.relative_to(folder).as_posix(): path.read_bytes()
                                       for path in folder.rglob("*") if path.is_file()})
            with (folder / "generated/correspondencias_docentes_uc.csv").open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream, delimiter=";"))
            self.assertEqual(len(rows), 2421)
            self.assertTrue(all(not row["uc_horarios"] for row in rows if row["estado_correspondencia"] != analysis.CONFIRMED))
        self.assertEqual(before, {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in protected})


if __name__ == "__main__":
    unittest.main()
