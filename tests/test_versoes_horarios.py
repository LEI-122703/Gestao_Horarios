import hashlib
import unittest
from collections import Counter

from rdflib import Graph, Literal, OWL, RDF, RDFS, XSD
from rdflib.collection import Collection

from scripts.modelo_ontologia import BASE as ADS, ROOT, load_model, make
from scripts.validar_integridade_versoes import validate_versions
from scripts.versoes_horarios import (
    ARQUIVADA, EM_VIGOR, ORIGINAL, PROPOSTA, add_version_scenarios, register_version,
    representation_iri,
)


class CenariosVersoesTests(unittest.TestCase):
    def setUp(self):
        self.graph = load_model()
        add_version_scenarios(self.graph)
        self.schedule = ADS["horario-demo-versoes"]
        self.occurrence = ADS["ocorrenciaaula-demo-o001"]
        self.v1, self.v2, self.v3 = (ADS[f"versaohorario-demo-v00{number}"] for number in (1, 2, 3))
        self.a1, self.a2, self.a3 = (
            representation_iri(self.occurrence, version) for version in (self.v1, self.v2, self.v3)
        )

    def check_issues(self, *expected):
        original = set(self.graph)
        issues = validate_versions(self.graph)
        self.assertEqual(set(self.graph), original)
        self.assertEqual({code for code, _, _ in issues}, set(expected))

    def other_schedule(self):
        schedule = make(self.graph, "Horario", "demo-outro")
        term = make(self.graph, "Semestre", "demo-s2")
        self.graph.add((term, ADS.pertenceAAnoLetivo, ADS["anoletivo-demo-versoes"]))
        self.graph.add((term, ADS.numeroSemestre, Literal(2, datatype=XSD.integer)))
        self.graph.add((schedule, ADS.referenteASemestre, term))
        version = register_version(self.graph, "demo-outra-original", "Outro original",
                                   schedule, ORIGINAL, ARQUIVADA)
        return schedule, term, version

    def test_pares_dominios_contradominios_e_metadados(self):
        for prop, domain, range_, inverse in (
            (ADS.temVersao, ADS.Horario, ADS.VersaoHorario, ADS.versaoDe),
            (ADS.criadaPor, ADS.VersaoHorario, ADS.Pessoa, ADS.criouVersao),
            (ADS.estadoVersao, ADS.VersaoHorario, ADS.EstadoVersao, None),
            (ADS.tipoVersao, ADS.VersaoHorario, ADS.TipoVersao, None),
            (ADS.dataCriacaoVersao, ADS.VersaoHorario, XSD.dateTime, None),
            (ADS.dataPublicacaoVersao, ADS.VersaoHorario, XSD.dateTime, None),
            (ADS.dataImportacaoVersao, ADS.VersaoHorario, XSD.dateTime, None),
        ):
            self.assertIn((prop, RDFS.domain, domain), self.graph)
            self.assertIn((prop, RDFS.range, range_), self.graph)
            if inverse is not None:
                self.assertIn((prop, OWL.inverseOf, inverse), self.graph)
                self.assertIn((inverse, RDFS.domain, range_), self.graph)
                self.assertIn((inverse, RDFS.range, domain), self.graph)
        self.assertIn((ADS.derivaDeVersao, RDF.type, OWL.IrreflexiveProperty), self.graph)
        self.assertFalse(list(self.graph.subjects(OWL.hasKey, None)))
        self.assertFalse(list(self.graph.subjects(RDF.type, OWL.InverseFunctionalProperty)))

    def test_cardinalidades_e_vocabularios_fechados(self):
        for cls, prop, kind, value, target in (
            (ADS.VersaoHorario, ADS.versaoDe, OWL.qualifiedCardinality, 1, ADS.Horario),
            (ADS.VersaoHorario, ADS.identificadorVersao, OWL.cardinality, 1, None),
            (ADS.VersaoHorario, ADS.tipoVersao, OWL.qualifiedCardinality, 1, ADS.TipoVersao),
            (ADS.VersaoHorario, ADS.estadoVersao, OWL.qualifiedCardinality, 1, ADS.EstadoVersao),
            (ADS.VersaoHorario, ADS.criadaPor, OWL.maxQualifiedCardinality, 1, ADS.Pessoa),
            (ADS.VersaoHorario, ADS.derivaDeVersao, OWL.maxQualifiedCardinality, 1, ADS.VersaoHorario),
            (ADS.Aula, ADS.pertenceAVersao, OWL.qualifiedCardinality, 1, ADS.VersaoHorario),
            (ADS.HorarioImportacaoIndeterminada, ADS.referenteASemestre, OWL.maxQualifiedCardinality, 0, ADS.Semestre),
        ):
            node, = [node for node in self.graph.objects(cls, RDFS.subClassOf)
                     if (node, OWL.onProperty, prop) in self.graph]
            self.assertIn((node, kind, Literal(value, datatype=XSD.nonNegativeInteger)), self.graph)
            self.assertEqual(self.graph.value(node, OWL.onClass), target)
        for cls, count in ((ADS.EstadoVersao, 4), (ADS.TipoVersao, 3)):
            enum = self.graph.value(cls, OWL.equivalentClass)
            members = set(Collection(self.graph, self.graph.value(enum, OWL.oneOf)))
            self.assertEqual(len(members), count)
            self.assertEqual(members, set(self.graph.subjects(RDF.type, cls)))

    def test_tres_versoes_validas_autoria_e_original_preservada(self):
        self.check_issues()
        self.assertEqual({self.graph.value(aula, ADS.representaOcorrencia)
                          for aula in (self.a1, self.a2, self.a3)}, {self.occurrence})
        self.assertEqual(len({self.a1, self.a2, self.a3}), 3)
        self.assertEqual(self.graph.value(self.a1, ADS.ocorreEm), ADS["sala-demo-a101"])
        self.assertEqual(self.graph.value(self.a2, ADS.ocorreEm), ADS["sala-demo-b202"])
        self.assertEqual(self.graph.value(self.a3, ADS.ocorreEm), ADS["sala-demo-a101"])
        self.assertEqual([str(self.graph.value(aula, ADS.horaInicio)) for aula in (self.a1, self.a2, self.a3)],
                         ["10:00:00", "10:00:00", "14:00:00"])
        self.assertEqual([str(self.graph.value(aula, ADS.horaFim)) for aula in (self.a1, self.a2, self.a3)],
                         ["12:00:00", "12:00:00", "16:00:00"])
        self.assertEqual(self.graph.value(self.v1, ADS.tipoVersao), ORIGINAL)
        self.assertEqual(self.graph.value(self.v1, ADS.estadoVersao), ARQUIVADA)
        self.assertIsNone(self.graph.value(self.v1, ADS.criadaPor))
        for version in (self.v2, self.v3):
            self.assertEqual(self.graph.value(version, ADS.tipoVersao), PROPOSTA)
            self.assertEqual(self.graph.value(version, ADS.derivaDeVersao), self.v1)
        self.assertNotEqual(self.graph.value(self.v2, ADS.criadaPor), self.graph.value(self.v3, ADS.criadaPor))

    def test_duplicacao_da_mesma_ocorrencia_na_versao(self):
        duplicate = make(self.graph, "Aula", "demo-repetida")
        for prop, target in list(self.graph.predicate_objects(self.a2)):
            self.graph.add((duplicate, prop, target))
        self.check_issues("representacao-repetida")

    def test_versao_com_dois_horarios(self):
        schedule, _, _ = self.other_schedule()
        self.graph.add((self.v2, ADS.versaoDe, schedule))
        self.check_issues("versao-horario")

    def test_derivacao_intersemestral(self):
        _, _, other = self.other_schedule()
        self.graph.set((self.v2, ADS.derivaDeVersao, other))
        self.check_issues("derivacao-entre-horarios")

    def test_ciclo_de_derivacao(self):
        self.graph.set((self.v3, ADS.derivaDeVersao, self.v2))
        self.graph.set((self.v2, ADS.derivaDeVersao, self.v3))
        self.check_issues("ciclo-derivacao")

    def test_autoderivacao(self):
        self.graph.set((self.v2, ADS.derivaDeVersao, self.v2))
        self.check_issues("autoderivacao")

    def test_semestre_incompativel_e_semestre_em_falta(self):
        _, term, _ = self.other_schedule()
        self.graph.set((self.a2, ADS.emSemestre, term))
        self.graph.remove((self.a3, ADS.emSemestre, None))
        self.check_issues("aula-semestre-incoerente")
        self.assertEqual(len(validate_versions(self.graph)), 2)

    def test_horario_da_aula_incoerente(self):
        schedule, _, _ = self.other_schedule()
        self.graph.set((self.a2, ADS.pertenceAHorario, schedule))
        self.check_issues("aula-horario-incoerente")

    def test_duas_versoes_em_vigor_e_identificador_repetido(self):
        for version in (self.v2, self.v3):
            self.graph.set((version, ADS.estadoVersao, EM_VIGOR))
        self.graph.set((self.v3, ADS.identificadorVersao, self.graph.value(self.v2, ADS.identificadorVersao)))
        self.check_issues("em-vigor-unica", "identificador-repetido")

    def test_duas_versoes_originais(self):
        self.graph.set((self.v2, ADS.tipoVersao, ORIGINAL))
        self.graph.remove((self.v2, ADS.derivaDeVersao, None))
        self.check_issues("original-unica")

    def test_estado_e_tipo_fora_das_enumeracoes_mesmo_se_tipados(self):
        state = make(self.graph, "EstadoVersao", "demo-estado-estranho")
        kind = make(self.graph, "TipoVersao", "demo-tipo-estranho")
        self.graph.set((self.v2, ADS.estadoVersao, state))
        self.graph.set((self.v2, ADS.tipoVersao, kind))
        self.check_issues("estado-versao", "tipo-versao")

    def test_data_fora_do_semestre_historico_mesmo_com_relacao_correta(self):
        day = Literal("2023-02-01", datatype=XSD.date)
        year = ADS["anoletivo-demo-versoes"]
        self.graph.set((year, ADS.codigoAnoLetivo, Literal("2022/2023", datatype=XSD.string)))
        for lesson in (self.a1, self.a3):
            self.graph.add((lesson, ADS.dataAula, Literal("2022-10-10", datatype=XSD.date)))
        self.graph.add((self.a2, ADS.dataAula, day))
        self.check_issues("data-fora-do-semestre")


class ExportacaoVersoesTests(unittest.TestCase):
    def test_reconcilia_exportacao_real_por_horario_e_versao(self):
        graph = Graph().parse(ROOT / "ontology/horarios.owl", format="xml")
        lessons = set(graph.subjects(RDF.type, ADS.Aula))
        links = set(graph.subject_objects(ADS.representaOcorrencia))
        occurrences = set(graph.subjects(RDF.type, ADS.OcorrenciaAula))
        self.assertEqual(len(lessons), 26019)
        self.assertEqual({subject for subject, _ in links}, lessons)
        self.assertEqual({obj for _, obj in links}, occurrences)
        self.assertEqual(len(lessons), len(links))
        self.assertEqual(len(occurrences), len(links))
        old_ids = "\n".join(sorted(map(str, lessons)))
        self.assertEqual(hashlib.sha256(old_ids.encode()).hexdigest(),
                         "10f8913f6e22217c8bbe670dbdf92a9ff687fc14cf3b0612056ad903ed0ffb23")
        expected = Counter({"s1-original": 25849, "s2-original": 33, "indeterminado-original": 137})
        prefix = "csv-iscte-2022-2023-"
        ids = Counter(str(graph.value(graph.value(aula, ADS.pertenceAVersao, any=False),
                                      ADS.identificadorVersao, any=False)).removeprefix(prefix) for aula in lessons)
        self.assertEqual(ids, expected)
        self.assertEqual(len(list(graph.subjects(ADS.tipoVersao, ORIGINAL))), 3)
        unknown, = graph.subjects(RDF.type, ADS.HorarioImportacaoIndeterminada)
        self.assertEqual(sum(graph.value(aula, ADS.dataAula) is None
                             for aula in graph.subjects(ADS.pertenceAHorario, unknown)), 16)
        self.assertEqual(validate_versions(graph), [])
