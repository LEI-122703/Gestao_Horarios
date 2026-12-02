"""Gera cópias RDF/XML locais para validar OWL ou testar SWRL no Protégé."""
import argparse
from pathlib import Path
from tempfile import mkdtemp

from rdflib import BNode, Namespace, RDF

if __package__:
    from .gerar_ontologia import add_controlled_scenarios
    from .modelo_ontologia import ROOT, load_model
else:
    from gerar_ontologia import add_controlled_scenarios
    from modelo_ontologia import ROOT, load_model


SWRL = Namespace("http://www.w3.org/2003/11/swrl#")
OUTPUT_ROOT = ROOT / "tmp" / "validacao-ontologia"
RULE_NODE_TYPES = {
    SWRL.AtomList, SWRL.Variable, SWRL.ClassAtom, SWRL.DataRangeAtom,
    SWRL.IndividualPropertyAtom, SWRL.DatavaluedPropertyAtom,
    SWRL.SameIndividualAtom, SWRL.DifferentIndividualsAtom, SWRL.BuiltinAtom,
}


def remove_rules(graph):
    """Retira as regras e os nós auxiliares que só elas utilizam."""
    rules = set(graph.subjects(RDF.type, SWRL.Imp))
    candidates = set(rules)
    pending = list(rules)
    while pending:
        for node in graph.objects(pending.pop()):
            if node in candidates:
                continue
            if isinstance(node, BNode) or RULE_NODE_TYPES.intersection(
                graph.objects(node, RDF.type)
            ):
                candidates.add(node)
                pending.append(node)

    # Uma referência externa mantém o nó auxiliar e as suas dependências.
    # Uma referência ao IRI de uma regra (p. ex. seeAlso) mantém a anotação,
    # mas não a representação da regra referenciada.
    pending = [
        node for node in candidates - rules
        if any(source not in candidates for source in graph.subjects(None, node))
    ]
    shared = set(pending)
    while pending:
        for node in graph.objects(pending.pop()):
            if node in candidates and node not in rules and node not in shared:
                shared.add(node)
                pending.append(node)

    for node in candidates - shared:
        graph.remove((node, None, None))


def generate_copy(*, swrl_scenarios=False) -> Path:
    graph = load_model()
    if swrl_scenarios:
        add_controlled_scenarios(graph)
        name = "cenarios-swrl.owl"
    else:
        remove_rules(graph)
        name = "validacao-hermit.owl"

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    destination = Path(mkdtemp(prefix="ads-", dir=OUTPUT_ROOT)) / name
    with destination.open("xb") as stream:
        graph.serialize(destination=stream, format="xml", encoding="utf-8")
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cenarios-swrl", action="store_true",
        help="preserva SWRL/SQWRL e acrescenta exemplos sintéticos sem inferências",
    )
    args = parser.parse_args()
    print(generate_copy(swrl_scenarios=args.cenarios_swrl))


if __name__ == "__main__":
    main()
