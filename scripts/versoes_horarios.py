"""Identificadores, metadados e cenários controlados de versões."""
import hashlib
import json

from rdflib import Literal, RDF, RDFS, XSD

if __package__:
    from .modelo_ontologia import BASE, make
else:
    from modelo_ontologia import BASE, make


ORIGINAL = BASE["tipo-original-importada"]
PROPOSTA = BASE["tipo-variante-proposta"]
ARQUIVADA = BASE["estado-arquivada"]
EM_VIGOR = BASE["estado-em-vigor"]


def register_version(graph, identifier, label, schedule, kind, state):
    version = make(graph, "VersaoHorario", identifier, label)
    graph.add((schedule, BASE.temVersao, version))
    graph.add((version, BASE.identificadorVersao, Literal(identifier, datatype=XSD.string)))
    graph.add((version, BASE.tipoVersao, kind))
    graph.add((version, BASE.estadoVersao, state))
    return version


def representation_iri(occurrence, version):
    """Calcula o IRI de uma nova representação a partir dos IRIs persistidos."""
    identity = json.dumps([str(occurrence), str(version)], separators=(",", ":"), ensure_ascii=False)
    return BASE["aula-representacao-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()]


def import_partition(graph, source_key, digest, year, semester_number, semester):
    suffix = f"s{semester_number}" if semester is not None else "indeterminado"
    key = f"{source_key}-{suffix}"
    label = f"{semester_number}.º semestre" if semester is not None else "semestre indeterminado"
    schedule = make(graph, "Horario", key, f"Importação ISCTE — {label}")
    version = register_version(graph, f"{key}-original", f"Referência importada — {label}",
                               schedule, ORIGINAL, ARQUIVADA)
    graph.add((version, BASE.sha256Fonte, Literal(digest, datatype=XSD.string)))
    if year is not None:
        graph.add((schedule, BASE.referenteAAnoLetivo, year))
        graph.add((schedule, RDFS.seeAlso, BASE["horario-csv-iscte"]))
        graph.add((version, RDFS.seeAlso, BASE["versaohorario-importacao-csv"]))
    if semester is not None:
        graph.add((schedule, BASE.referenteASemestre, semester))
    else:
        graph.add((schedule, RDF.type, BASE.HorarioImportacaoIndeterminada))
    return schedule, version


def add_version_scenarios(graph):
    """Acrescenta a referência O001 e duas alternativas independentes."""
    year = make(graph, "AnoLetivo", "demo-versoes", "Ano fictício 2030/2031")
    graph.add((year, BASE.codigoAnoLetivo, Literal("2030/2031", datatype=XSD.string)))
    semester = make(graph, "Semestre", "demo-versoes-s1", "Semestre fictício")
    graph.add((semester, BASE.pertenceAAnoLetivo, year))
    graph.add((semester, BASE.numeroSemestre, Literal(1, datatype=XSD.integer)))
    schedule = make(graph, "Horario", "demo-versoes", "Horário fictício")
    graph.add((schedule, BASE.referenteAAnoLetivo, year))
    graph.add((schedule, BASE.referenteASemestre, semester))
    occurrence = make(graph, "OcorrenciaAula", "demo-o001", "O001")
    graph.add((occurrence, BASE.identificadorOcorrencia, Literal("O001", datatype=XSD.string)))
    unit = make(graph, "UnidadeCurricular", "demo-versoes", "UC fictícia")
    turn = make(graph, "Turno", "demo-versoes", "Turno fictício")
    graph.add((turn, BASE.eDeUnidade, unit))
    rooms = {key: make(graph, "Sala", f"demo-{key}", key) for key in ("A101", "B202")}
    original = register_version(graph, "demo-v001", "V001", schedule, ORIGINAL, ARQUIVADA)
    cases = (
        (original, "V001", "A101", "10:00:00", "12:00:00"),
        (register_version(graph, "demo-v002", "V002", schedule, PROPOSTA, BASE["estado-proposta"]),
         "V002", "B202", "10:00:00", "12:00:00"),
        (register_version(graph, "demo-v003", "V003", schedule, PROPOSTA, BASE["estado-proposta"]),
         "V003", "A101", "14:00:00", "16:00:00"),
    )
    for (version, _, _, _, _), author in zip(cases[1:], ("A", "B")):
        person = make(graph, "Pessoa", f"demo-autor-{author}", f"Autor fictício {author}")
        graph.add((version, BASE.criadaPor, person))
        graph.add((version, BASE.derivaDeVersao, original))
    for version, key, room, start, end in cases:
        aula = representation_iri(occurrence, version)
        graph.add((aula, RDF.type, BASE.Aula))
        graph.add((aula, RDFS.label, Literal(f"A001-{key}", lang="pt")))
        for prop, value in (
            (BASE.representaOcorrencia, occurrence), (BASE.pertenceAVersao, version),
            (BASE.pertenceAHorario, schedule), (BASE.emSemestre, semester),
            (BASE.temTurno, turn), (BASE.ocorreEm, rooms[room]),
            (BASE.horaInicio, Literal(start, datatype=XSD.time)),
            (BASE.horaFim, Literal(end, datatype=XSD.time)),
        ):
            graph.add((aula, prop, value))
