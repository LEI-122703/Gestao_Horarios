"""Gera cópias RDF/XML locais para validar OWL ou testar SWRL no Protégé."""
import argparse
from pathlib import Path
from tempfile import mkdtemp

from rdflib import BNode, Namespace, RDF

if __package__:
    from .cenario_integrado import add_integrated_scenario
    from .cenarios_pedidos import add_request_scenarios
    from .cenarios_avaliacao import add_assessment_scenarios
    from .gerar_ontologia import add_controlled_scenarios
    from .modelo_ontologia import ROOT, load_model
    from .versoes_horarios import add_version_scenarios
else:
    from cenario_integrado import add_integrated_scenario
    from cenarios_pedidos import add_request_scenarios
    from cenarios_avaliacao import add_assessment_scenarios
    from gerar_ontologia import add_controlled_scenarios
    from modelo_ontologia import ROOT, load_model
    from versoes_horarios import add_version_scenarios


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


def generate_copy(*, swrl_scenarios=False, version_scenarios=False, assessment_scenarios=False,
                  request_scenarios=False, integrated_scenario=False) -> Path:
    graph = load_model()
    if swrl_scenarios:
        add_controlled_scenarios(graph)
        name = "cenarios-swrl.owl"
    else:
        remove_rules(graph)
        name = "validacao-hermit.owl"
        if version_scenarios:
            add_version_scenarios(graph)
            name = "validacao-hermit-versoes.owl"
        elif assessment_scenarios:
            add_assessment_scenarios(graph)
            name = "validacao-hermit-avaliacoes.owl"
        elif request_scenarios:
            add_request_scenarios(graph)
            name = "validacao-hermit-pedidos.owl"
        elif integrated_scenario:
            add_integrated_scenario(graph)
            name = "validacao-hermit-integrado.owl"

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    destination = Path(mkdtemp(prefix="ads-", dir=OUTPUT_ROOT)) / name
    with destination.open("xb") as stream:
        graph.serialize(destination=stream, format="xml", encoding="utf-8")
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument(
        "--cenarios-swrl", action="store_true",
        help="preserva SWRL/SQWRL e acrescenta exemplos sintéticos sem inferências",
    )
    options.add_argument("--cenarios-versoes", action="store_true",
                         help="acrescenta versões fictícias à cópia lógica para o HermiT")
    options.add_argument("--cenarios-avaliacoes", action="store_true",
                         help="acrescenta avaliações fictícias à cópia lógica para o HermiT")
    options.add_argument("--cenarios-pedidos", action="store_true",
                         help="acrescenta o ciclo fictício de pedidos à cópia lógica para o HermiT")
    options.add_argument("--cenario-integrado", action="store_true",
                         help="acrescenta o cenário transversal de versões, capacidade e pedidos")
    args = parser.parse_args()
    print(generate_copy(swrl_scenarios=args.cenarios_swrl, version_scenarios=args.cenarios_versoes,
                        assessment_scenarios=args.cenarios_avaliacoes, request_scenarios=args.cenarios_pedidos,
                        integrated_scenario=args.cenario_integrado))


if __name__ == "__main__":
    main()
