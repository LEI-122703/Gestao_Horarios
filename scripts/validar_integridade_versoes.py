"""Verifica asserções de versões e representações sem modificar o grafo."""
import argparse
from collections import defaultdict
from pathlib import Path

from rdflib import Graph, Literal, OWL, RDF, RDFS, URIRef, XSD

if __package__:
    from .calendario_letivo import classify_date, load_calendar
    from .modelo_ontologia import BASE as ADS, ROOT, load_model
    from .versoes_horarios import EM_VIGOR, ORIGINAL, PROPOSTA, add_version_scenarios
else:
    from calendario_letivo import classify_date, load_calendar
    from modelo_ontologia import BASE as ADS, ROOT, load_model
    from versoes_horarios import EM_VIGOR, ORIGINAL, PROPOSTA, add_version_scenarios


def links(graph, subject, forward, inverse):
    return set(graph.objects(subject, forward)) | set(graph.subjects(inverse, subject))


def explicit_members(graph, cls):
    """Inclui as instâncias explicitamente tipadas nas subclasses nomeadas."""
    return {
        node for child in graph.transitive_subjects(RDFS.subClassOf, cls)
        if isinstance(child, URIRef) for node in graph.subjects(RDF.type, child)
    }


def controlled_values(graph, cls):
    return {
        value for expression in graph.objects(cls, OWL.equivalentClass)
        for enumeration in graph.objects(expression, OWL.oneOf)
        for value in graph.items(enumeration)
    }


def cycle_edges(parents):
    closed = set()
    for version in sorted(parents):
        if version in closed:
            continue
        active = {version}
        stack = [(version, iter(sorted(parents[version])))]
        while stack:
            child, edges = stack[-1]
            parent = next(edges, None)
            if parent is None:
                active.remove(child)
                closed.add(child)
                stack.pop()
            elif parent in active:
                if child != parent:
                    yield child, parent
            elif parent in parents and parent not in closed:
                active.add(parent)
                stack.append((parent, iter(sorted(parents[parent]))))


def validate_versions(graph):
    """Devolve violações (código, recurso, detalhe) em ordem estável."""
    issues = []
    schedules = explicit_members(graph, ADS.Horario)
    unknown = explicit_members(graph, ADS.HorarioImportacaoIndeterminada)
    versions = explicit_members(graph, ADS.VersaoHorario)
    occurrences = explicit_members(graph, ADS.OcorrenciaAula)
    semesters = explicit_members(graph, ADS.Semestre)
    people = explicit_members(graph, ADS.Pessoa)
    states = controlled_values(graph, ADS.EstadoVersao)
    kinds = controlled_values(graph, ADS.TipoVersao)
    term_by_schedule = {}
    version_schedule = {}
    parents = {}
    originals = defaultdict(set)
    active = defaultdict(set)
    identifiers = defaultdict(set)
    representations = defaultdict(set)

    def issue(code, node, detail):
        issues.append((code, str(node), detail))

    def one(values, allowed, code, node, subject):
        if len(values) != 1 or not values <= allowed:
            issue(code, node, f"esperava-se um único {subject} explícito válido")
            return None
        value = next(iter(values))
        if not isinstance(value, URIRef):
            issue(code, node, f"{subject} exige um IRI")
            return None
        return value

    for schedule in sorted(schedules):
        terms = links(graph, schedule, ADS.referenteASemestre, ADS.temHorario)
        if schedule in unknown and terms:
            issue("ambito-indeterminado-com-semestre", schedule, "o âmbito indeterminado exige semestre ausente")
        if len(terms) > 1 or not terms <= semesters:
            issue("semestre-do-horario", schedule, "o horário exige no máximo um semestre válido")
        elif terms:
            term_by_schedule[schedule] = next(iter(terms))

    for version in sorted(versions):
        schedule = one(links(graph, version, ADS.versaoDe, ADS.temVersao), schedules,
                       "versao-horario", version, "horário")
        version_schedule[version] = schedule
        state = one(set(graph.objects(version, ADS.estadoVersao)), states, "estado-versao", version, "estado")
        kind = one(set(graph.objects(version, ADS.tipoVersao)), kinds, "tipo-versao", version, "tipo")
        if schedule is not None and kind == ORIGINAL:
            originals[schedule].add(version)
        if schedule is not None and state == EM_VIGOR:
            active[schedule].add(version)

        authors = links(graph, version, ADS.criadaPor, ADS.criouVersao)
        if (len(authors) > 1 or not authors <= people or
                any(not isinstance(node, URIRef) for node in authors) or (kind == PROPOSTA and not authors)):
            issue("autor-versao", version, "autor deve ser Pessoa e é obrigatório numa proposta de utilizador")
        codes = set(graph.objects(version, ADS.identificadorVersao))
        if len(codes) != 1 or any(
            not isinstance(code, Literal) or code.datatype not in (None, XSD.string)
            or code.language or not str(code).strip() for code in codes
        ):
            issue("identificador-versao", version, "é necessário um único identificador textual")
        else:
            identifiers[str(next(iter(codes)))].add(version)

        origins = links(graph, version, ADS.derivaDeVersao, ADS.originaVersao)
        parents[version] = origins
        if (len(origins) > 1 or not origins <= versions or
                (kind == ORIGINAL and origins) or (kind not in (None, ORIGINAL) and not origins)):
            issue("origem-versao", version, "uma variante exige uma origem válida e o original não deriva de outra versão")

    for version, origins in parents.items():
        for origin in sorted(origins):
            if origin == version:
                issue("autoderivacao", version, "uma versão não pode ser a sua própria origem")
            elif (version_schedule[version] is not None and version_schedule.get(origin) is not None
                  and version_schedule[version] != version_schedule[origin]):
                issue("derivacao-entre-horarios", version, f"a origem {origin} pertence a outro horário")
    for version, origin in cycle_edges(parents):
        issue("ciclo-derivacao", version, f"a ligação à origem {origin} fecha um ciclo")

    for schedule in sorted(schedules):
        if len(originals[schedule]) != 1:
            issue("original-unica", schedule, f"versões originais encontradas: {len(originals[schedule])}")
        if len(active[schedule]) > 1:
            issue("em-vigor-unica", schedule, f"versões em vigor: {len(active[schedule])}")
    for code, members in identifiers.items():
        if len(members) > 1:
            issue("identificador-repetido", code, ", ".join(sorted(map(str, members))))

    calendar = load_calendar()
    allowed_terms = {item["numero"] for item in calendar["semestres"]}
    historical_years = {
        node for node, code in graph.subject_objects(ADS.codigoAnoLetivo) if str(code) == calendar["ano_letivo"]
    }
    historical_terms = {}
    for term in sorted(set(term_by_schedule.values())):
        years = links(graph, term, ADS.pertenceAAnoLetivo, ADS.temSemestre)
        if years & historical_years:
            numbers = set(graph.objects(term, ADS.numeroSemestre))
            if len(numbers) != 1 or any(
                not isinstance(number, Literal) or number.datatype != XSD.integer
                or number.toPython() not in allowed_terms for number in numbers
            ):
                issue("numero-semestre", term, "número incompatível com o calendário histórico")
            else:
                historical_terms[term] = next(iter(numbers)).toPython()
    for aula in sorted(explicit_members(graph, ADS.Aula)):
        version = one(links(graph, aula, ADS.pertenceAVersao, ADS.incluiAulaNaVersao), versions,
                      "aula-versao", aula, "versão")
        occurrence = one(links(graph, aula, ADS.representaOcorrencia, ADS.temRepresentacao), occurrences,
                         "aula-ocorrencia", aula, "ocorrência")
        schedule = one(links(graph, aula, ADS.pertenceAHorario, ADS.incluiAula), schedules,
                       "aula-horario", aula, "horário")
        if version is not None and occurrence is not None:
            representations[version, occurrence].add(aula)
        if version is None or version_schedule[version] is None:
            continue
        owner = version_schedule[version]
        if schedule is not None and schedule != owner:
            issue("aula-horario-incoerente", aula, f"a versão {version} pertence a {owner}")
        term = term_by_schedule.get(owner)
        stated = set(graph.objects(aula, ADS.emSemestre))
        if stated != ({term} if term is not None else set()):
            issue("aula-semestre-incoerente", aula, f"semestre incompatível com o horário {owner}")
        if term in historical_terms:
            dates = set(graph.objects(aula, ADS.dataAula))
            if len(dates) != 1 or any(not isinstance(value, Literal) or value.datatype != XSD.date
                                      or value.ill_typed for value in dates):
                issue("data-semestre-historico", aula, "o semestre histórico exige uma única data de aula válida")
            elif any(classify_date(str(value), str(value), calendar)[0] != historical_terms[term] for value in dates):
                issue("data-fora-do-semestre", aula, f"data fora do período de aulas de {term}")

    for (version, occurrence), lessons in representations.items():
        if len(lessons) > 1:
            issue("representacao-repetida", version,
                  f"{occurrence}: " + ", ".join(sorted(map(str, lessons))))
    return sorted(issues)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--ontologia", type=Path, default=ROOT / "ontology/horarios.owl")
    source.add_argument("--cenarios", action="store_true", help="valida as três versões fictícias")
    args = parser.parse_args()
    if args.cenarios:
        graph = load_model()
        add_version_scenarios(graph)
    else:
        graph = Graph().parse(args.ontologia, format="xml")
    issues = validate_versions(graph)
    for code, subject, detail in issues:
        print(f"{code} | {subject} | {detail}")
    print(f"Violações de integridade: {len(issues)}")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
