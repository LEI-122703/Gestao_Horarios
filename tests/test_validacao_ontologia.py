import subprocess
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import gettempdir, TemporaryDirectory
from unittest.mock import patch

from rdflib import BNode, Graph, Literal, OWL, RDF, RDFS, XSD
from rdflib.compare import isomorphic

from scripts.gerar_ontologia import SCENARIOS
from scripts.modelo_ontologia import BASE, MODEL_PATH, ROOT
from tests.support.preparar_validacao_ontologia import OUTPUT_ROOT, SWRL, generate_copy, remove_rules
from scripts.validar_capacidade import validate_graph


def parse(path):
    return Graph().parse(path.as_uri(), format="xml")


class CópiasValidaçãoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = MODEL_PATH.read_bytes()
        temporary = TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        destination = patch("tests.support.preparar_validacao_ontologia.OUTPUT_ROOT", Path(temporary.name))
        destination.start()
        cls.addClassCleanup(destination.stop)
        cls.hermit_path = generate_copy()
        cls.hermit = parse(cls.hermit_path)
        cls.scenarios = parse(generate_copy(swrl_scenarios=True))

    def test_rdf_xml_sem_regras_ou_auxiliares(self):
        self.assertEqual(ET.parse(self.hermit_path).getroot().tag, f"{{{RDF}}}RDF")
        for kind in (SWRL.Imp, SWRL.Variable, SWRL.AtomList, SWRL.BuiltinAtom):
            self.assertFalse(list(self.hermit.subjects(RDF.type, kind)))
        self.assertFalse(any(str(predicate).startswith(str(SWRL)) for predicate in self.hermit.predicates()))

    def test_preserva_todos_os_triplos_fora_das_regras(self):
        # Oráculo independente: no RDF/XML de origem, regras e variáveis
        # estão em descrições de topo e as listas estão aninhadas nas regras.
        source = ET.fromstring(self.original)
        removed = []
        for element in list(source):
            types = {child.get(f"{{{RDF}}}resource") for child in element.findall(f"{{{RDF}}}type")}
            if types.intersection({str(SWRL.Imp), str(SWRL.Variable)}):
                source.remove(element)
                removed.append(element)
        self.assertEqual(len(removed), 6)
        expected = Graph().parse(data=ET.tostring(source), format="xml")
        self.assertTrue(isomorphic(self.hermit, expected))

    def test_preserva_nos_partilhados_e_dependencias(self):
        graph = Graph()
        rule, atom_list, atom, expression, restriction = (BNode() for _ in range(5))
        graph.add((rule, RDF.type, SWRL.Imp))
        graph.add((rule, SWRL.body, atom_list))
        graph.add((atom_list, RDF.first, atom))
        graph.add((atom, SWRL.classPredicate, expression))
        expected = Graph()
        expected.add((BASE.Aula, RDFS.subClassOf, expression))
        expected.add((expression, OWL.complementOf, restriction))
        expected.add((restriction, RDF.type, OWL.Restriction))
        expected.add((restriction, OWL.onProperty, BASE.ocorreEm))
        expected.add((restriction, OWL.someValuesFrom, BASE.Sala))
        graph += expected
        remove_rules(graph)
        self.assertEqual(set(graph), set(expected))

    def test_original_e_regras_intactos(self):
        self.assertEqual(MODEL_PATH.read_bytes(), self.original)
        original = parse(MODEL_PATH)
        self.assertEqual(len(set(original.subjects(RDF.type, SWRL.Imp))), 2)
        # As adições sintéticas só usam IRIs do domínio como sujeitos.
        model = Graph()
        for triple in self.scenarios:
            if "-demo-" not in str(triple[0]):
                model.add(triple)
        self.assertTrue(isomorphic(original, model))

    def test_determinismo_semantico_em_ficheiros_distintos(self):
        second = generate_copy()
        self.assertNotEqual(self.hermit_path, second)
        self.assertTrue(isomorphic(self.hermit, parse(second)))

    def test_destinos_ignorados_no_git_e_fora_de_ontology(self):
        self.assertTrue(OUTPUT_ROOT.is_relative_to(Path(gettempdir())))
        self.assertFalse(OUTPUT_ROOT.is_relative_to(ROOT / "ontology"))
        self.assertFalse(OUTPUT_ROOT.is_relative_to(ROOT / "tmp"))
        # A pasta transitória legada continua ignorada num checkout extraído.
        with TemporaryDirectory() as work:
            checkout = Path(work)
            (checkout / ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
            subprocess.run(["git", "init", "--quiet", "--template="], cwd=checkout, check=True)
            command = ["git", "-c", "core.excludesFile=", "check-ignore", "--quiet", "--"]
            for name in ("validacao-hermit.owl", "cenarios-swrl.owl"):
                path = Path("tmp") / "ads-teste" / name
                subprocess.run([*command, str(path)], cwd=checkout, check=True)

    def test_cenarios_sem_classificacao_previa_e_resultados_operacionais(self):
        self.assertFalse(list(self.scenarios.subjects(RDF.type, BASE.AulaSobrelotada)))
        self.assertFalse(list(self.scenarios.subjects(RDF.type, BASE.ViolacaoCapacidade)))
        for key, _, enrolled, capacity, _ in SCENARIOS:
            lesson = BASE[f"aula-demo-{key}"]
            if enrolled is not None:
                self.assertIn((lesson, BASE.inscritosTurno, Literal(enrolled, datatype=XSD.integer)), self.scenarios)
            room = self.scenarios.value(lesson, BASE.ocorreEm)
            if room is not None and capacity is not None:
                self.assertIn((room, BASE.capacidadeNormal, Literal(capacity, datatype=XSD.integer)), self.scenarios)
        results = {row["id_aula"].split("#")[-1]: row["resultado"] for row in validate_graph(self.scenarios)}
        self.assertEqual(results, {
            "aula-demo-valida": "Conforme",
            "aula-demo-limite": "Conforme",
            "aula-demo-sobrelotada": "Violação",
            "aula-demo-sem-capacidade": "Indeterminado",
            "aula-demo-sem-inscritos": "Indeterminado",
            "aula-demo-sem-sala": "Indeterminado",
        })


if __name__ == "__main__":
    unittest.main()
