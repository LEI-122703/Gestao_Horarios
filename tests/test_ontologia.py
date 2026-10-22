"""Testes da importação, do modelo OWL e da capacidade, incluindo os dois ficheiros gerados.

As verificações estruturais são operacionais e não substituem um reasoner OWL.
Executar na raiz: python -m unittest discover -s tests -v
"""
import csv
import hashlib
import shutil
from collections import Counter
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from rdflib import BNode, Graph, Literal, Node, OWL, RDF, RDFS, URIRef, XSD
from rdflib.compare import isomorphic
from rdflib.collection import Collection

from scripts.gerar_ontologia import (
    add_controlled_scenarios, build_controlled_ontology, build_ontology,
    csv_rows, integer, load_classes,
)
from scripts.modelo_ontologia import (
    BASE as ADS, CAPACITY_QUERY, KNOWLEDGE_DIR, KNOWLEDGE_FILES,
    ROOT, RULE, SQWRL, SQWRL_QUERY, SWRL, SWRLB, SWRL_RULE,
    declare, load_knowledge, make, schema_graph,
)
from scripts.validar_capacidade import materialize_violations, validate_graph, write_report


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_structure(graph):
    """Verificações operacionais sobre asserções; respeita lacunas sob mundo aberto."""
    require(isomorphic(schema_graph(graph), declare(Graph())),
            "Os axiomas diferem da definição central do modelo.")
    require(not list(graph.triples((None, OWL.imports, None))), "Existem imports externos.")
    require((SWRL_RULE, RDF.type, SWRL.Imp) in graph, "Falta a regra SWRL.")
    require((SQWRL_QUERY, RDF.type, SWRL.Imp) in graph, "Falta a consulta SQWRL.")
    aulas = set(graph.subjects(RDF.type, ADS.Aula))
    salas = set(graph.subjects(RDF.type, ADS.Sala))
    require(bool(aulas) and bool(salas), "Faltam aulas ou salas.")
    for aula in aulas:
        for prop, cls in ((ADS.temTurno, ADS.Turno),
                          (ADS.pertenceAHorario, ADS.Horario)):
            targets = set(graph.objects(aula, prop))
            require(bool(targets), f"{aula}: falta relação explícita {prop}.")
            require(all((target, RDF.type, cls) in graph for target in targets),
                    f"{aula}: destino sem o tipo esperado para {prop}.")
        rooms = set(graph.objects(aula, ADS.ocorreEm))
        require(len(rooms) <= 1, f"{aula}: mais de uma sala explícita.")
        require(rooms <= salas, f"{aula}: ocorreEm aponta para um recurso sem tipo Sala.")

    # Fecha apenas a hierarquia de classes nomeadas e os tipos de Domain/Range.
    # Esta verificação limitada não é um teste de consistência OWL completo.
    types = {}
    named_classes = set(graph.subjects(RDF.type, OWL.Class))

    def add_type(subject, cls):
        types.setdefault(subject, set()).add(cls)
        types[subject].update(parent for parent in graph.transitive_objects(cls, RDFS.subClassOf)
                              if parent in named_classes)

    for cls in named_classes:
        for subject in graph.subjects(RDF.type, cls):
            add_type(subject, cls)
    for prop in graph.subjects(RDF.type, OWL.ObjectProperty):
        domain = graph.value(prop, RDFS.domain)
        range_ = graph.value(prop, RDFS.range)
        for subject, target in graph.subject_objects(prop):
            require(isinstance(subject, URIRef) and isinstance(target, URIRef),
                    f"{prop}: a relação deve ligar indivíduos com IRI.")
            add_type(subject, domain)
            add_type(target, range_)
    for prop in graph.subjects(RDF.type, OWL.DatatypeProperty):
        domain = graph.value(prop, RDFS.domain)
        datatype = graph.value(prop, RDFS.range)
        for subject, value in graph.subject_objects(prop):
            add_type(subject, domain)
            require(isinstance(value, Literal), f"{prop}: objeto não literal.")
            require(value.datatype == datatype or
                    (datatype == XSD.string and value.datatype is None and not value.language),
                    f"{prop}: datatype inesperado em {subject}.")
            require(not isinstance(value.toPython(), Literal), f"{prop}: literal inválido.")
    for first, second in graph.subject_objects(OWL.disjointWith):
        require(not any({first, second} <= classes for classes in types.values()),
                f"Indivíduo com tipos disjuntos: {first}, {second}.")

    results = validate_graph(graph)
    expected = {URIRef(row["id_aula"]): row for row in results if row["resultado"] == "Violação"}
    violations = set(graph.subjects(RDF.type, ADS.ViolacaoCapacidade))
    observed = set()
    for violation in violations:
        aula = graph.value(violation, ADS.violacaoDaAula, any=False)
        require(aula in expected and aula not in observed, "Violação indevida ou duplicada.")
        require(violation not in aulas | salas, "A violação deve ser um indivíduo separado.")
        observed.add(aula)
        row = expected[aula]
        require(graph.value(violation, ADS.violacaoNaSala, any=False) == URIRef(row["id_sala"]),
                "Sala da violação não corresponde aos dados.")
        require(graph.value(violation, ADS.violaRegra, any=False) == RULE,
                "Regra da violação incorreta.")
        for prop, field in ((ADS.inscritosObservados, "inscritos"),
                            (ADS.capacidadeObservada, "capacidade_normal"),
                            (ADS.excesso, "excesso")):
            require(graph.value(violation, prop, any=False) == Literal(row[field], datatype=XSD.integer),
                    f"Valor incorreto na violação: {field}.")
        require(bool(str(graph.value(violation, ADS.descricaoViolacao) or "").strip()),
                "Falta descrição da violação.")
    require(observed == set(expected), "Faltam indivíduos de violação.")
    return {
        "aulas": len(aulas), "salas": len(salas), "triplos": len(graph),
        "sem_sala": sum(not list(graph.objects(aula, ADS.ocorreEm)) for aula in aulas),
        "sem_data": sum(not list(graph.objects(aula, ADS.dataAula)) for aula in aulas),
        "salas_sem_edificio": sum(not list(graph.objects(sala, ADS.localizadaEm)) for sala in salas),
        "resultados": dict(Counter(row["resultado"] for row in results)),
        "violacoes": len(violations),
    }


class ConhecimentoTests(unittest.TestCase):
    """Executar esta etapa antes de importar os CSV completos."""

    def test_modelo_e_tres_exemplos_nao_dependem_de_csv(self):
        with patch("scripts.gerar_ontologia.csv_rows", side_effect=AssertionError("CSV não permitido")):
            knowledge = load_knowledge()
            self.assertFalse(list(knowledge.subjects(RDF.type, ADS.Aula)))
            self.assertFalse(list(knowledge.subjects(RDF.type, ADS.Sala)))
            graph, rows = build_controlled_ontology()
        self.assertTrue(isomorphic(schema_graph(graph), knowledge))
        self.assertEqual(len(rows), 3)
        results = {row["designacao_aula"]: row for row in rows}
        self.assertEqual(results["Aula válida"]["resultado"], "Conforme")
        self.assertEqual(results["Aula com capacidade insuficiente"]["excesso"], 15)
        self.assertEqual(results["Aula sem capacidade conhecida"]["resultado"], "Indeterminado")
        self.assertFalse(list(graph.subjects(RDF.type, ADS.AulaSobrelotada)))
        self.assertEqual(validate_structure(graph)["violacoes"], 1)

    def test_papeis_inversas_e_caracteristicas_justificadas(self):
        graph = load_knowledge()
        self.assertIn((ADS.ResponsavelHorario, RDFS.subClassOf, ADS.Pessoa), graph)
        self.assertIn((ADS.AulaSobrelotada, RDFS.subClassOf, ADS.Aula), graph)
        self.assertIn((ADS.CriterioQualidade, RDF.type, OWL.Class), graph)
        self.assertNotIn((ADS.Professor, OWL.disjointWith, ADS.ResponsavelHorario), graph)
        self.assertNotIn((ADS.UnidadeCurricular, RDF.type, OWL.Class), graph)
        for pair in ((ADS.ocorreEm, ADS.recebeAula), (ADS.temTurno, ADS.temAula),
                     (ADS.leciona, ADS.lecionadaPor), (ADS.afetaAula, ADS.afetadaPorPedido)):
            self.assertIn((pair[0], OWL.inverseOf, pair[1]), graph)
        for prop, inverse in graph.subject_objects(OWL.inverseOf):
            self.assertEqual(graph.value(prop, RDFS.domain), graph.value(inverse, RDFS.range))
            self.assertEqual(graph.value(prop, RDFS.range), graph.value(inverse, RDFS.domain))
        for characteristic in (OWL.TransitiveProperty, OWL.SymmetricProperty,
                               OWL.FunctionalProperty, OWL.InverseFunctionalProperty):
            self.assertFalse(list(graph.subjects(RDF.type, characteristic)))

    def test_regra_swrl_tem_as_variaveis_e_o_comparador_corretos(self):
        graph = load_knowledge()
        body = list(Collection(graph, graph.value(SWRL_RULE, SWRL.body)))
        head = list(Collection(graph, graph.value(SWRL_RULE, SWRL.head)))
        self.assertEqual(len(body), 5)
        self.assertEqual(len(head), 1)
        self.assertIn((body[0], SWRL.classPredicate, ADS.Aula), graph)
        self.assertIn((body[0], SWRL.argument1, ADS["var-a"]), graph)
        for atom, type_, predicate, first, second in (
            (body[1], SWRL.IndividualPropertyAtom, ADS.ocorreEm, "a", "s"),
            (body[2], SWRL.DatavaluedPropertyAtom, ADS.inscritosTurno, "a", "n"),
            (body[3], SWRL.DatavaluedPropertyAtom, ADS.capacidadeNormal, "s", "c"),
        ):
            self.assertIn((atom, RDF.type, type_), graph)
            self.assertEqual(graph.value(atom, SWRL.propertyPredicate), predicate)
            self.assertEqual(graph.value(atom, SWRL.argument1), ADS["var-" + first])
            self.assertEqual(graph.value(atom, SWRL.argument2), ADS["var-" + second])
        self.assertIn((body[4], RDF.type, SWRL.BuiltinAtom), graph)
        self.assertEqual(graph.value(body[4], SWRL.builtin), SWRLB.greaterThan)
        args = list(Collection(graph, graph.value(body[4], SWRL.arguments)))
        self.assertEqual(args, [ADS["var-n"], ADS["var-c"]])
        self.assertIn((head[0], RDF.type, SWRL.ClassAtom), graph)
        self.assertEqual(graph.value(head[0], SWRL.classPredicate), ADS.AulaSobrelotada)
        self.assertEqual(graph.value(head[0], SWRL.argument1), ADS["var-a"])
        for variable in ("a", "s", "n", "c"):
            self.assertIn((ADS["var-" + variable], RDF.type, SWRL.Variable), graph)

    def test_sqwrl_consulta_a_classe_sem_repetir_a_comparacao(self):
        graph = load_knowledge()
        body = list(Collection(graph, graph.value(SQWRL_QUERY, SWRL.body)))
        head = list(Collection(graph, graph.value(SQWRL_QUERY, SWRL.head)))
        self.assertEqual(len(body), 1)
        self.assertEqual(len(head), 1)
        self.assertEqual(graph.value(body[0], SWRL.classPredicate), ADS.AulaSobrelotada)
        self.assertEqual(graph.value(head[0], SWRL.builtin), SQWRL.select)
        args = list(Collection(graph, graph.value(head[0], SWRL.arguments)))
        self.assertEqual(args, [ADS["var-a"]])

    def test_editar_fontes_propaga_axiomas_e_regra_sem_alterar_importador(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            for filename in KNOWLEDGE_FILES:
                shutil.copyfile(KNOWLEDGE_DIR / filename, directory / filename)
            model_path = directory / "modelo.ttl"
            model = model_path.read_text(encoding="utf-8")
            model += "\nads:AulaRevisada a owl:Class ; rdfs:subClassOf ads:Aula .\n"
            model_path.write_text(model, encoding="utf-8")
            rules_path = directory / "regras_consultas.ttl"
            rules = rules_path.read_text(encoding="utf-8")
            rules_path.write_text(rules.replace("ads:AulaSobrelotada", "ads:AulaRevisada"), encoding="utf-8")
            # Nesta prova de propagação, as funções de leitura não recebem dados.
            with patch("scripts.gerar_ontologia.load_rooms", return_value=0), \
                 patch("scripts.gerar_ontologia.load_classes", return_value=0):
                teste, _, _ = build_ontology(None, None, controlled=True, knowledge_dir=directory)
                completo, _, _ = build_ontology(None, None, controlled=False, knowledge_dir=directory)
            for graph in (teste, completo):
                self.assertIn((ADS.AulaRevisada, RDFS.subClassOf, ADS.Aula), graph)
                head = list(Collection(graph, graph.value(SWRL_RULE, SWRL.head)))
                self.assertEqual(graph.value(head[0], SWRL.classPredicate), ADS.AulaRevisada)
            self.assertTrue(isomorphic(schema_graph(teste), schema_graph(completo)))

    def test_importacao_nao_declara_classes_nem_redefine_conhecimento(self):
        graph = load_knowledge()
        before = schema_graph(graph)
        load_classes(graph, ROOT / "data/sample/horarios.csv", limite=1)
        self.assertTrue(isomorphic(before, schema_graph(graph)))
        with self.assertRaisesRegex(ValueError, "não declarada"):
            make(graph, "ClasseInexistente", "exemplo")
        with self.assertRaisesRegex(ValueError, "não declarada"):
            make(Graph(), "Aula", "exemplo")

    def test_comparacao_operacional_e_editavel_fora_do_python(self):
        graph, _ = build_controlled_ontology()
        graph.set((ADS["aula-demo-valida"], ADS.inscritosTurno, Literal(30)))
        query = CAPACITY_QUERY.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "auditoria.rq"
            path.write_text(query.replace("?inscritos > ?capacidade", "?inscritos >= ?capacidade"), encoding="utf-8")
            results = {row["designacao_aula"]: row for row in validate_graph(graph, query_path=path)}
        self.assertEqual(results["Aula válida"]["resultado"], "Violação")
        # A consulta temporária foi alterada só neste teste; a fonte original usa >.
        original = {row["designacao_aula"]: row for row in validate_graph(graph)}
        self.assertEqual(original["Aula válida"]["resultado"], "Conforme")
        self.assertFalse(list(graph.subjects(RDF.type, ADS.AulaSobrelotada)))


class GerarOntologiaTests(unittest.TestCase):
    def write_rows(self, rows):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / "horarios.csv"
        fieldnames = [
            "Curso",
            "Unidade de execução",
            "Turno",
            "Turma",
            "Dia",
            "Início",
            "Fim",
            "Sala da aula",
            "Lotação",
        ]
        with path.open("w", encoding="utf-8-sig", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=fieldnames, delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
        return path

    @staticmethod
    def row(**overrides):
        row = {
            "Curso": "Curso A",
            "Unidade de execução": "Unidade 1",
            "Turno": "T01",
            "Turma": "A1",
            "Dia": "20/10/2026",
            "Início": "09:00:00",
            "Fim": "10:00:00",
            "Sala da aula": "AA1.01",
            "Lotação": "30",
        }
        row.update(overrides)
        return row

    def load(self, rows):
        graph = declare(Graph())
        count = load_classes(graph, self.write_rows(rows))
        return graph, count

    def test_aulas_sao_termos_rdf_e_ligacoes_tem_uri(self):
        graph, count = self.load([self.row()])
        aulas = set(graph.subjects(RDF.type, ADS.Aula))

        self.assertEqual(count, 1)
        self.assertEqual(len(aulas), 1)
        aula = next(iter(aulas))
        self.assertIsInstance(aula, URIRef)
        self.assertTrue(str(graph.value(aula, RDFS.label)).startswith("Aula ("))
        self.assertIsInstance(graph.value(aula, ADS.temTurno), URIRef)
        self.assertIsInstance(graph.value(aula, ADS.pertenceAHorario), URIRef)
        self.assertIsInstance(graph.value(aula, ADS.temTurma), URIRef)
        self.assertIsInstance(graph.value(aula, ADS.ocorreEm), URIRef)
        self.assertTrue(all(isinstance(term, Node) for triple in graph for term in triple))

    def test_identificadores_de_unidades_e_turnos_incluem_contexto(self):
        rows = [
            self.row(**{"Curso": "Curso A"}),
            self.row(**{"Curso": "Curso B"}),
        ]
        graph, _ = self.load(rows)
        turnos = set(graph.subjects(RDF.type, ADS.Turno))
        unidades = set(graph.subjects(RDF.type, ADS.UnidadeExecucao))

        self.assertEqual(len(turnos), 2)
        self.assertEqual(len(unidades), 2)
        self.assertEqual(
            len({graph.value(turno, ADS.eDeUnidade) for turno in turnos}),
            2,
        )
        self.assertEqual(
            len({graph.value(turno, ADS.pertenceACurso) for turno in turnos}),
            2,
        )

    def test_ids_de_aula_independem_da_ordem_e_preservam_duplicados(self):
        first = self.row()
        second = self.row(**{"Lotação": "31"})
        rows = [first, second, first]

        graph, count = self.load(rows)
        reordered_graph, reordered_count = self.load([first, first, second])
        aulas = set(graph.subjects(RDF.type, ADS.Aula))
        reordered_aulas = set(reordered_graph.subjects(RDF.type, ADS.Aula))
        lotacao_to_aula = {
            str(graph.value(aula, ADS.lotacaoReportada)): aula for aula in aulas
        }
        reordered_lotacao_to_aula = {
            str(reordered_graph.value(aula, ADS.lotacaoReportada)): aula
            for aula in reordered_aulas
        }

        self.assertEqual(count, 3)
        self.assertEqual(reordered_count, 3)
        self.assertEqual(len(aulas), 3)
        self.assertEqual(aulas, reordered_aulas)
        self.assertEqual(lotacao_to_aula, reordered_lotacao_to_aula)
        self.assertEqual(set(lotacao_to_aula), {"30", "31"})

    def test_datas_e_horas_usam_datatypes_xsd_corretos(self):
        graph, _ = self.load([self.row()])

        self.assertIn((ADS.dataAula, RDFS.range, XSD.date), graph)
        self.assertIn((ADS.horaInicio, RDFS.range, XSD.time), graph)
        self.assertIn((ADS.horaFim, RDFS.range, XSD.time), graph)
        aula = next(graph.subjects(RDF.type, ADS.Aula))
        self.assertEqual(graph.value(aula, ADS.dataAula).datatype, XSD.date)
        self.assertEqual(graph.value(aula, ADS.horaInicio).datatype, XSD.time)
        self.assertEqual(graph.value(aula, ADS.horaFim).datatype, XSD.time)

    def test_numeros_invalidos_nao_sao_truncados(self):
        for value in ("", "30.5", "NaN", "Infinity", "-1", "texto"):
            with self.subTest(value=value):
                self.assertIsNone(integer(value))
        self.assertEqual(integer("30,0"), 30)
        self.assertEqual(integer("0"), 0)

    def test_registo_sem_turno_aborta_em_vez_de_desaparecer(self):
        with self.assertRaisesRegex(ValueError, "UC/turno ausente"):
            self.load([self.row(**{"Turno": ""})])

    def test_limite_importa_apenas_as_linhas_pedidas(self):
        path = self.write_rows([
            self.row(),
            self.row(**{"Lotação": "31"}),
            self.row(**{"Lotação": "32"}),
        ])
        for limit, expected in ((0, 0), (1, 1), (3, 3), (5, 3), (None, 3)):
            with self.subTest(limit=limit):
                graph = declare(Graph())
                count = load_classes(graph, path, limite=limit)
                self.assertEqual(count, expected)
                self.assertEqual(len(set(graph.subjects(RDF.type, ADS.Aula))), expected)

        # Uma linha fora da amostra não deve sequer ser lida pelo importador.
        with path.open("a", encoding="utf-8", newline="") as csv_file:
            writer = csv.writer(csv_file, delimiter=";")
            writer.writerow(["extra"] * 10)
        for limit in (0, 3):
            with self.subTest(limit=limit, invalid_row=True):
                self.assertEqual(load_classes(declare(Graph()), path, limite=limit), limit)
        with self.assertRaisesRegex(ValueError, "Número de campos inválido"):
            load_classes(declare(Graph()), path)
        with self.assertRaisesRegex(ValueError, "limite não pode ser negativo"):
            load_classes(declare(Graph()), path, limite=-1)


class ModeloOWLTests(unittest.TestCase):
    def test_restricoes_sao_expressoes_owl_anonimas_em_subclassof(self):
        graph = declare(Graph())
        observed = set()
        for cls in (ADS.Aula, ADS.Sala):
            for restriction in graph.objects(cls, RDFS.subClassOf):
                self.assertIsInstance(restriction, BNode)
                self.assertIn((restriction, RDF.type, OWL.Restriction), graph)
                prop = graph.value(restriction, OWL.onProperty)
                for constructor in (OWL.someValuesFrom, OWL.allValuesFrom, OWL.maxQualifiedCardinality):
                    value = graph.value(restriction, constructor)
                    if value is not None:
                        observed.add((cls, prop, constructor, value))
                if graph.value(restriction, OWL.maxQualifiedCardinality) is not None:
                    self.assertEqual(graph.value(restriction, OWL.onClass), ADS.Sala)
        self.assertEqual(observed, {
            (ADS.Aula, ADS.temTurno, OWL.someValuesFrom, ADS.Turno),
            (ADS.Aula, ADS.pertenceAHorario, OWL.someValuesFrom, ADS.Horario),
            (ADS.Aula, ADS.ocorreEm, OWL.allValuesFrom, ADS.Sala),
            (ADS.Aula, ADS.ocorreEm, OWL.maxQualifiedCardinality,
             Literal(1, datatype=XSD.nonNegativeInteger)),
            (ADS.Sala, ADS.localizadaEm, OWL.someValuesFrom, ADS.Edificio),
        })

    def test_hierarquia_disjoint_domain_range_e_violacao_separada(self):
        graph = declare(Graph())
        for triple in (
            (ADS.Professor, RDFS.subClassOf, ADS.Pessoa),
            (ADS.ViolacaoCapacidade, RDFS.subClassOf, ADS.Violacao),
            (ADS.Aula, OWL.disjointWith, ADS.Sala),
            (ADS.Violacao, OWL.disjointWith, ADS.Aula),
            (ADS.Violacao, OWL.disjointWith, ADS.Sala),
            (ADS.ocorreEm, RDFS.domain, ADS.Aula),
            (ADS.ocorreEm, RDFS.range, ADS.Sala),
            (ADS.inscritosObservados, RDFS.domain, ADS.ViolacaoCapacidade),
            (ADS.capacidadeObservada, RDFS.domain, ADS.ViolacaoCapacidade),
            (ADS.inscritosTurno, RDFS.domain, ADS.Aula),
            (ADS.capacidadeNormal, RDFS.domain, ADS.Sala),
        ):
            self.assertIn(triple, graph)

    def test_regeneracao_da_amostra_e_deterministica(self):
        args = (ROOT / "data/sample/horarios.csv", ROOT / "data/sample/salas.csv")
        first, count, _ = build_ontology(*args, limite=10, controlled=True)
        second, second_count, _ = build_ontology(*args, limite=10, controlled=True)
        self.assertEqual((count, second_count), (10, 10))
        self.assertTrue(isomorphic(first, second))
        self.assertEqual(validate_structure(first)["aulas"], 16)


class ExportacoesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.teste = Graph().parse((ROOT / "ontology/ads_teste.owl").as_uri(), format="xml")
        cls.completo = Graph().parse((ROOT / "ontology/ads_completo.owl").as_uri(), format="xml")

    def test_existem_exatamente_dois_owl_autonomos_com_o_mesmo_modelo(self):
        self.assertEqual({p.name for p in ROOT.rglob("*.owl")}, {"ads_teste.owl", "ads_completo.owl"})
        self.assertTrue(isomorphic(schema_graph(self.teste), schema_graph(self.completo)))
        self.assertTrue(isomorphic(schema_graph(self.teste), declare(Graph())))
        for graph in (self.teste, self.completo):
            self.assertFalse(list(graph.objects(None, OWL.imports)))
            self.assertEqual(len(list(graph.subjects(RDF.type, OWL.Ontology))), 1)

    def test_preserva_as_26019_aulas_e_as_lacunas_reais(self):
        summary = validate_structure(self.completo)
        self.assertEqual(summary["aulas"], 26019)
        self.assertEqual(summary["salas"], 132)
        self.assertEqual(summary["sem_sala"], 2254)
        self.assertEqual(summary["sem_data"], 16)
        self.assertEqual(summary["salas_sem_edificio"], 1)
        self.assertFalse(list(self.completo.objects(ADS["sala-0s08"], ADS.localizadaEm)))
        self.assertEqual(summary["resultados"], {"Conforme": 20369, "Violação": 3341, "Indeterminado": 2309})
        self.assertEqual(summary["violacoes"], 3341)
        # Compara a exportação com uma nova importação de todas as linhas,
        # incluindo duplicados e as ligações/propriedades de cada aula.
        imported = declare(Graph())
        count = load_classes(imported, ROOT / "data/sample/horarios.csv")
        aulas = set(imported.subjects(RDF.type, ADS.Aula))
        self.assertEqual(count, len(list(csv_rows(ROOT / "data/sample/horarios.csv"))))
        self.assertEqual(aulas, set(self.completo.subjects(RDF.type, ADS.Aula)))
        ids = "\n".join(sorted(str(aula) for aula in aulas))
        self.assertEqual(hashlib.sha256(ids.encode()).hexdigest(),
                         "10f8913f6e22217c8bbe670dbdf92a9ff687fc14cf3b0612056ad903ed0ffb23")
        for aula in aulas:
            self.assertEqual(set(imported.predicate_objects(aula)), set(self.completo.predicate_objects(aula)))

    def test_so_a_amostra_contem_cenarios_controlados(self):
        summary = validate_structure(self.teste)
        self.assertEqual(summary["aulas"], 106)
        test_aulas = set(self.teste.subjects(RDF.type, ADS.Aula))
        ids = "\n".join(sorted(str(aula) for aula in test_aulas))
        self.assertEqual(hashlib.sha256(ids.encode()).hexdigest(),
                         "bb5b22de3ad6a1ed446b8787fd4afe2a114e593d10e91d09dd3b1df0169ff750")
        full_aulas = set(self.completo.subjects(RDF.type, ADS.Aula))
        demo = {a for a in test_aulas if str(a).startswith(str(ADS) + "aula-demo-")}
        self.assertEqual(len(demo), 6)
        self.assertEqual(len(test_aulas & full_aulas), 100)
        self.assertEqual(test_aulas - demo, test_aulas & full_aulas)
        self.assertFalse(any("demo-" in str(term) for triple in self.completo for term in triple))
        demo_violations = {v for v in self.teste.subjects(RDF.type, ADS.ViolacaoCapacidade)
                           if self.teste.value(v, ADS.violacaoDaAula) in demo}
        self.assertEqual(len(demo_violations), 1)


class ValidarCapacidadeTests(unittest.TestCase):
    def setUp(self):
        self.graph = add_controlled_scenarios(declare(Graph()))

    def results(self):
        return {row["id_aula"].split("#")[-1]: row for row in validate_graph(self.graph)}

    def test_cenarios_conforme_limite_violacao_e_tres_lacunas(self):
        results = self.results()
        for key in ("valida", "limite"):
            self.assertEqual(results[f"aula-demo-{key}"]["resultado"], "Conforme")
            self.assertEqual(results[f"aula-demo-{key}"]["excesso"], 0)
        row = results["aula-demo-sobrelotada"]
        self.assertEqual((row["resultado"], row["inscritos"], row["capacidade_normal"], row["excesso"]),
                         ("Violação", 45, 30, 15))
        for key, reason in (("sem-capacidade", "capacidade normal ausente"),
                            ("sem-inscritos", "inscritos ausente"),
                            ("sem-sala", "sala ausente")):
            with self.subTest(key=key):
                row = results[f"aula-demo-{key}"]
                self.assertEqual(row["resultado"], "Indeterminado")
                self.assertEqual(row["excesso"], "")
                self.assertIn(reason, row["motivo"])

    def test_materializacao_separa_individuos_e_guarda_evidencia(self):
        original_classes = set(self.graph.subjects(RDF.type, ADS.Aula))
        materialize_violations(self.graph)
        violations = set(self.graph.subjects(RDF.type, ADS.ViolacaoCapacidade))
        self.assertEqual(len(violations), 1)
        violation = violations.pop()
        self.assertNotIn(violation, original_classes)
        self.assertNotIn((violation, RDF.type, ADS.Sala), self.graph)
        for prop, value in ((ADS.violacaoDaAula, ADS["aula-demo-sobrelotada"]),
                            (ADS.violacaoNaSala, ADS["sala-demo-sobrelotada"]),
                            (ADS.violaRegra, RULE),
                            (ADS.inscritosObservados, Literal(45)),
                            (ADS.capacidadeObservada, Literal(30)),
                            (ADS.excesso, Literal(15))):
            self.assertIn((violation, prop, value), self.graph)
        self.assertIn("45 inscritos", str(self.graph.value(violation, ADS.descricaoViolacao)))
        self.assertEqual(set(self.graph.subjects(RDF.type, ADS.Aula)), original_classes)

    def test_recalculo_idempotente_remove_violacao_resolvida_ou_indeterminada(self):
        materialize_violations(self.graph)
        triples = set(self.graph)
        materialize_violations(self.graph)
        self.assertEqual(set(self.graph), triples)
        for value in (Literal(20), None):
            with self.subTest(value=value):
                self.graph.set((ADS["aula-demo-sobrelotada"], ADS.inscritosTurno, Literal(45)))
                materialize_violations(self.graph)
                self.graph.remove((ADS["aula-demo-sobrelotada"], ADS.inscritosTurno, None))
                if value is not None:
                    self.graph.add((ADS["aula-demo-sobrelotada"], ADS.inscritosTurno, value))
                materialize_violations(self.graph)
                self.assertFalse(list(self.graph.subjects(RDF.type, ADS.ViolacaoCapacidade)))

    def test_validador_so_le_sem_modificar_ontologia(self):
        triples = set(self.graph)
        validate_graph(self.graph)
        self.assertEqual(triples, set(self.graph))

    def test_valores_invalidos_e_multiplos_sao_indeterminados(self):
        aula = ADS["aula-demo-valida"]
        sala = ADS["sala-demo-valida"]
        for subject, prop in ((aula, ADS.inscritosTurno), (sala, ADS.capacidadeNormal)):
            for value in (Literal("inválido"), Literal("40", datatype=XSD.string),
                          Literal(40.5), Literal(-1), Literal(True), ADS["recurso-nao-literal"]):
                with self.subTest(prop=prop, value=value):
                    self.setUp()
                    self.graph.set((subject, prop, value))
                    self.assertEqual(self.results()["aula-demo-valida"]["resultado"], "Indeterminado")
            self.setUp()
            self.graph.add((subject, prop, Literal(99)))
            row = self.results()["aula-demo-valida"]
            self.assertEqual(row["resultado"], "Indeterminado")
            self.assertIn("múltiplo", row["motivo"])

    def test_salas_multiplas_nao_sao_avaliadas_como_uma_sala_unica(self):
        self.graph.add((ADS["aula-demo-valida"], ADS.ocorreEm, ADS["sala-demo-limite"]))
        row = self.results()["aula-demo-valida"]
        self.assertEqual(row["resultado"], "Indeterminado")
        self.assertIn("sala múltiplo", row["motivo"])

    def test_zero_e_conhecido_e_nao_ausente(self):
        self.graph.set((ADS["aula-demo-valida"], ADS.inscritosTurno, Literal(0)))
        self.graph.set((ADS["sala-demo-valida"], ADS.capacidadeNormal, Literal(0)))
        self.assertEqual(self.results()["aula-demo-valida"]["resultado"], "Conforme")
        self.graph.set((ADS["aula-demo-valida"], ADS.inscritosTurno, Literal(1)))
        row = self.results()["aula-demo-valida"]
        self.assertEqual((row["resultado"], row["excesso"]), ("Violação", 1))

    def test_lotacao_reportada_nao_substitui_capacidade_ausente(self):
        self.graph.add((ADS["aula-demo-sem-capacidade"], ADS.lotacaoReportada, Literal(10)))
        materialize_violations(self.graph)
        self.assertEqual(self.results()["aula-demo-sem-capacidade"]["resultado"], "Indeterminado")
        self.assertFalse(list(self.graph.subjects(ADS.violacaoDaAula, ADS["aula-demo-sem-capacidade"])))

    def test_relatorio_inclui_iris_e_todos_os_estados(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "resultado.csv"
            write_report(validate_graph(self.graph), path)
            with path.open(encoding="utf-8-sig", newline="") as file:
                rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 6)
        self.assertEqual({r["resultado"] for r in rows}, {"Conforme", "Violação", "Indeterminado"})
        violation = next(r for r in rows if r["resultado"] == "Violação")
        self.assertEqual(violation["id_sala"], str(ADS["sala-demo-sobrelotada"]))
        self.assertEqual(violation["excesso"], "15")


if __name__ == "__main__":
    unittest.main()
