"""Auditoria de dados por consulta SPARQL; não executa inferência SWRL/SQWRL."""
import argparse
import csv
from pathlib import Path

from rdflib import Graph, Literal, OWL, RDF, RDFS, URIRef, XSD

if __package__:
    from .modelo_ontologia import BASE as ADS, CAPACITY_QUERY, ROOT, RULE, stable_id
else:
    from modelo_ontologia import BASE as ADS, CAPACITY_QUERY, ROOT, RULE, stable_id

FIELDS = [
    "id_aula",
    "designacao_aula",
    "unidade_execucao",
    "turno",
    "id_sala",
    "sala",
    "inscritos",
    "capacidade_normal",
    "excesso",
    "resultado",
    "motivo",
]


def label(graph, term):
    if term is None:
        return ""
    value = graph.value(term, RDFS.label)
    if value is not None:
        return str(value)
    return str(term)


def single_value(graph, subject, predicate):
    """Só usa o dado quando existe exatamente um valor para a propriedade."""
    values = list(graph.objects(subject, predicate))
    if not values:
        return None, "ausente"
    if len(values) > 1:
        return None, "múltiplo"
    return values[0], ""


def integer_value(value):
    if not isinstance(value, Literal):
        return None
    converted = value.toPython()
    if not isinstance(converted, int):
        return None
    # Em Python, bool é um subtipo de int, mas True/False não são quantidades.
    if isinstance(converted, bool):
        return None
    if converted < 0:
        return None
    return converted


def relation_label(graph, subject, predicate):
    value, reason = single_value(graph, subject, predicate)
    if reason:
        return "", None, reason
    return label(graph, value), value, ""


def validate_graph(graph, query_path=None):
    """Executa a consulta declarativa e identifica dados insuficientes/ambíguos.

    A condição numérica e o excesso pertencem ao ficheiro .rq. Este código
    não classifica aulas como AulaSobrelotada nem substitui um motor SWRL.
    """
    if query_path is None:
        query_path = CAPACITY_QUERY
    query = Path(query_path).read_text(encoding="utf-8")
    evaluations = {}
    for evaluation in graph.query(query):
        evaluations[evaluation.aula] = evaluation
    results = []
    # set evita repetições; sorted mantém a mesma ordem no relatório.
    aulas = sorted(set(graph.subjects(RDF.type, ADS.Aula)), key=str)
    for aula in aulas:
        row = {
            "id_aula": str(aula),
            "designacao_aula": label(graph, aula),
            "unidade_execucao": "",
            "turno": "",
            "id_sala": "",
            "sala": "",
            "inscritos": "",
            "capacidade_normal": "",
            "excesso": "",
            "resultado": "Indeterminado",
            "motivo": "",
        }
        motivos = []

        turno_label, turno, turno_reason = relation_label(
            graph, aula, ADS.temTurno
        )
        if not turno_reason:
            row["turno"] = turno_label
            unidade_label, unidade, unidade_reason = relation_label(
                graph, turno, ADS.eDeUnidade
            )
            if not unidade_reason:
                row["unidade_execucao"] = unidade_label

        sala_label, sala, sala_reason = relation_label(
            graph, aula, ADS.ocorreEm
        )
        if sala_reason:
            motivos.append(f"sala {sala_reason}")
        else:
            row["sala"] = sala_label
            row["id_sala"] = str(sala)
            if (sala, RDF.type, ADS.Sala) not in graph:
                motivos.append("sala sem tipo Sala explícito")

        inscritos_literal, inscritos_reason = single_value(
            graph, aula, ADS.inscritosTurno
        )
        inscritos = integer_value(inscritos_literal)
        if inscritos is None:
            motivos.append(
                "inscritos "
                + (inscritos_reason or "não é um inteiro não negativo válido")
            )
        else:
            row["inscritos"] = inscritos

        capacidade = None
        if not sala_reason:
            capacidade_literal, capacidade_reason = single_value(
                graph, sala, ADS.capacidadeNormal
            )
            capacidade = integer_value(capacidade_literal)
            if capacidade is None:
                motivos.append(
                    "capacidade normal "
                    + (capacidade_reason or "não é um inteiro não negativo válido")
                )
            else:
                row["capacidade_normal"] = capacidade

        if not motivos:
            evaluation = evaluations.get(aula)
            if evaluation is None:
                motivos.append("consulta operacional sem resultado para os dados disponíveis")
            else:
                row["resultado"] = str(evaluation.resultado)
                row["excesso"] = int(evaluation.excesso)
        row["motivo"] = "; ".join(motivos)
        results.append(row)
    return results


def materialize_violations(graph):
    """Recalcula os resultados e materializa apenas violações confirmadas.

    É idempotente; substitui a auditoria corrente e preserva evidências de execuções.
    Não modifica as aulas nem as suas relações e não executa um reasoner.
    """
    historical = (set(graph.subjects(ADS.violacaoDoResultado, None))
                  | set(graph.objects(None, ADS.registaViolacao)))
    for violation in list(graph.subjects(ADS.violaRegra, RULE)):
        if (violation, RDF.type, ADS.ViolacaoCapacidade) in graph and violation not in historical:
            graph.remove((violation, None, None))
    if (RULE, RDF.type, ADS.Regra) not in graph:
        raise ValueError("A descrição declarativa da regra não foi carregada.")
    results = validate_graph(graph)
    for row in results:
        if row["resultado"] != "Violação":
            continue
        aula = URIRef(row["id_aula"])
        sala = URIRef(row["id_sala"])
        violation = ADS["violacaocapacidade-" + stable_id(aula, RULE)]
        if violation in historical:
            continue
        graph.add((violation, RDF.type, OWL.NamedIndividual))
        graph.add((violation, RDF.type, ADS.ViolacaoCapacidade))
        graph.add((violation, RDFS.label, Literal(
            f"Violação de capacidade: {row['designacao_aula']}", lang="pt",
        )))
        graph.add((violation, ADS.violacaoDaAula, aula))
        graph.add((violation, ADS.violacaoNaSala, sala))
        graph.add((violation, ADS.violaRegra, RULE))
        for predicate, field in ((ADS.inscritosObservados, "inscritos"),
                                 (ADS.capacidadeObservada, "capacidade_normal"),
                                 (ADS.excesso, "excesso")):
            graph.add((violation, predicate, Literal(row[field], datatype=XSD.integer)))
        description = (
            f"{row['designacao_aula']} na sala {row['sala']}: "
            f"{row['inscritos']} inscritos excedem a capacidade normal de "
            f"{row['capacidade_normal']} em {row['excesso']}. "
            "Resultado da auditoria SPARQL executada em Python; não é inferência SWRL."
        )
        graph.add((violation, ADS.descricaoViolacao, Literal(description, datatype=XSD.string)))
    return results


def write_report(results, destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ontologia",
        type=Path,
        default=ROOT / "ontology" / "horarios.owl",
        help="Ficheiro RDF/OWL com os dados importados",
    )
    parser.add_argument(
        "--saida",
        type=Path,
        default=ROOT / "reports/generated/violacoes_capacidade.csv",
        help="CSV de resultado (inclui aulas conformes e indeterminadas)",
    )
    args = parser.parse_args()

    graph = Graph().parse(args.ontologia.resolve().as_uri(), format="xml")
    results = validate_graph(graph)
    write_report(results, args.saida)

    counts = {status: 0 for status in ("Conforme", "Violação", "Indeterminado")}
    for row in results:
        counts[row["resultado"]] += 1
    print(
        f"Aulas: {len(results)} | Conforme: {counts['Conforme']} | "
        f"Violação: {counts['Violação']} | "
        f"Indeterminado: {counts['Indeterminado']}"
    )
    print(f"Relatório: {args.saida}")


if __name__ == "__main__":
    main()
