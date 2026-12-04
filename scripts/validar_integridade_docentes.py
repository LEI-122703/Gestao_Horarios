"""Reconciliação de uma exportação histórica com os CSV locais (sem rede)."""
import argparse
import hashlib
from pathlib import Path
from rdflib import Graph, Literal, OWL, RDF, XSD

if __package__:
    from .modelo_ontologia import BASE as ADS, ROOT, load_model, slug, stable_id
    from .importar_docentes import import_teachers
    from .analisar_docentes import build_index, read_csv
else:
    from modelo_ontologia import BASE as ADS, ROOT, load_model, slug, stable_id
    from importar_docentes import import_teachers
    from analisar_docentes import build_index, read_csv

TEACHERS = ROOT / 'data/scraped/docentes_uc_parcial.csv'
TIMETABLE = ROOT / 'data/sample/horarios.csv'
FORBIDDEN = (ADS.associadoAUnidade, ADS.temProfessorAssociado, ADS.coordenaUnidade,
             ADS.coordenadaPor, ADS.leciona, ADS.lecionadaPor, ADS.lecionaTurno,
             ADS.turnoLecionadoPor)


def validate_teachers(graph, docentes=TEACHERS, horarios=TIMETABLE):
    """Valida o snapshot de importação, não futuros dados manuais/simulados.

    Recalcula o contrato a partir das fontes, sem confiar no estado ou JSON
    declarado no grafo. Não modifica o grafo recebido. Exige exportação completa.
    """
    issues = []
    def issue(code, node, detail):
        issues.append((code, str(node), str(detail)))

    expected = load_model()
    for unit in graph.subjects(RDF.type, ADS.UnidadeCurricular):
        expected.add((unit, RDF.type, ADS.UnidadeCurricular))
    try:
        import_teachers(expected, docentes, horarios)
        raw = Path(docentes).read_bytes()
        lf = raw.replace(b'\r\n', b'\n')
        hashes = {Literal(hashlib.sha256(data).hexdigest(), datatype=XSD.string)
                  for data in (raw, lf, lf.replace(b'\n', b'\r\n'))}
        contexts, _, _ = build_index(read_csv(horarios, ('Curso', 'Unidade de execução', 'Turno', 'Dia')))
        reconciled = set(expected.objects(None, ADS.ucReconciliadaAtividade))
        for course, unit in contexts:
            target = ADS['unidadeexecucao-'+stable_id(course, unit)]
            if target in reconciled and course:
                course_iri = ADS['curso-'+slug(course)]
                if (course_iri, RDF.type, ADS.Curso) not in graph or (course_iri, ADS.temUnidadeExecucao, target) not in graph:
                    issue('contexto-curricular-incoerente', target, course_iri)
    except (ValueError, KeyError, OSError) as exc:
        issue('fonte-ou-contexto-invalido', 'importacao', exc)
        return issues

    for cls, id_prop, code in ((ADS.Professor, ADS.identificadorPessoa, 'docente'),
                               (ADS.AtividadeDocente, ADS.identificadorAtividade, 'atividade')):
        wanted = set(expected.subjects(RDF.type, cls))
        actual = set(graph.subjects(RDF.type, cls))
        for node in wanted - actual:
            issue(code+'-ausente', node, 'registo esperado da fonte')
        for node in actual - wanted:
            issue(code+'-inesperado', node, 'não pertence ao snapshot de origem')
        identifiers = {}
        for node in actual:
            values = set(graph.objects(node, id_prop))
            if len(values) != 1 or not all(isinstance(v, Literal) and str(v).strip() for v in values):
                issue('identificador-invalido', node, id_prop)
            else:
                value = str(next(iter(values)))
                if value in identifiers:
                    issue('identificador-duplicado', node, value)
                identifiers[value] = node
        for node in wanted & actual:
            if cls == ADS.Professor:
                properties = (ADS.identificadorPessoa, ADS.nomePessoa)
            else:
                properties = {p for p in expected.predicates(node) if str(p).startswith(str(ADS))}
                properties |= {ADS.codigoUCOrigemAtividade, ADS.cursosOrigemAtividade,
                               ADS.urlUCOrigemAtividade, ADS.ucReconciliadaAtividade}
            for prop in properties:
                got = set(graph.objects(node, prop))
                required = set(expected.objects(node, prop))
                if prop == ADS.sha256FonteAtividade:
                    # Uma reimportação LF/CRLF pode conservar ambos os hashes.
                    if not required <= got or not got <= hashes:
                        issue('proveniencia-invalida', node, prop)
                elif got != required:
                    issue('evidencia-divergente', node, prop)
    for teacher, activity in graph.subject_objects(ADS.temAtividadeDocente):
        if (activity, RDF.type, ADS.AtividadeDocente) not in graph or (activity, ADS.docenteDaAtividade, teacher) not in expected:
            issue('inversa-incoerente', activity, teacher)
    for activity, teacher in graph.subject_objects(ADS.docenteDaAtividade):
        if (activity, RDF.type, ADS.AtividadeDocente) not in graph or (teacher, RDF.type, ADS.Professor) not in graph:
            issue('docente-ou-atividade-invalido', activity, teacher)
    for activity, unit in graph.subject_objects(ADS.ucReconciliadaAtividade):
        if (activity, RDF.type, ADS.AtividadeDocente) not in graph or (unit, RDF.type, ADS.UnidadeCurricular) not in graph:
            issue('contexto-invalido', activity, unit)
    for prop in FORBIDDEN:
        for subject, target in graph.subject_objects(prop):
            issue('atribuicao-sem-suporte-no-snapshot', subject, f'{prop} -> {target}')
    people = set(graph.subjects(RDF.type, ADS.Professor)) | set(graph.subjects(RDF.type, ADS.AtividadeDocente))
    for subject, target in graph.subject_objects(OWL.sameAs):
        if subject in people or target in people:
            issue('fusao-sem-suporte-no-snapshot', subject, target)
    return sorted(set(issues))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ontologia', type=Path, default=ROOT/'ontology/horarios.owl')
    parser.add_argument('--docentes', type=Path, default=TEACHERS)
    parser.add_argument('--horarios', type=Path, default=TIMETABLE)
    args = parser.parse_args()
    graph = Graph().parse(args.ontologia.resolve().as_uri(), format='xml')
    issues = validate_teachers(graph, args.docentes, args.horarios)
    print(f'Docentes: {len(set(graph.subjects(RDF.type, ADS.Professor)))} | Atividades: {len(set(graph.subjects(RDF.type, ADS.AtividadeDocente)))} | Diagnósticos: {len(issues)}')
    for issue in issues:
        print(' | '.join(issue))
    raise SystemExit(bool(issues))


if __name__ == '__main__':
    main()
