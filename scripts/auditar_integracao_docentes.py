"""Auditoria de leitura da Fase 2A: correspondências e cobertura temporal.

Não importa indivíduos, não realiza scraping e não altera as fontes.
"""
import json
from collections import Counter, defaultdict

if __package__:
    from .analisar_docentes import FIELDS, ROOT, CONFIRMED, analyse, read_csv
    from .gerar_ontologia import csv_rows, as_date, as_time, source_calendar
    from .calendario_letivo import classify_date
    from .modelo_ontologia import stable_id
else:
    from analisar_docentes import FIELDS, ROOT, CONFIRMED, analyse, read_csv
    from gerar_ontologia import csv_rows, as_date, as_time, source_calendar
    from calendario_letivo import classify_date
    from modelo_ontologia import stable_id


def audit():
    horarios = ROOT / 'data/sample/horarios.csv'
    docentes = ROOT / 'data/scraped/docentes_uc_parcial.csv'
    salas = ROOT / 'data/sample/salas.csv'
    teachers = read_csv(docentes, FIELDS)
    timetable = read_csv(horarios, ('Curso', 'Unidade de execução', 'Turno', 'Dia'))
    results, coverage, stats = analyse(teachers, timetable)
    confirmed = [row for row in results if row['estado_correspondencia'] == CONFIRMED]
    candidates = defaultdict(set)
    pairs = set()
    associations = set()
    coords = set()
    for row in confirmed:
        context = (row['curso_horarios'], row['uc_horarios'])
        term = int(row['semestre'][0])
        pair = (row['docente_id'], *context)
        association = (*pair, row['ano_letivo'], term)
        pairs.add(pair)
        associations.add(association)
        candidates[context, term].add(row['docente_id'])
        if row['coordenador'].strip().casefold() == 'sim':
            coords.add(association)
    _, calendar = source_calendar(horarios)
    if calendar is None:
        raise ValueError('Fonte de horários sem calendário reconhecido; não é possível reproduzir a auditoria histórica.')
    rows = list(csv_rows(horarios))
    contexts = defaultdict(set)
    terms = defaultdict(set)
    counts = Counter()
    covered = Counter()
    for row in rows:
        context = (row['Curso'], row['Unidade de execução'])
        term, _ = classify_date(row['Dia'], as_date(row['Dia']), calendar)
        contexts[term].add(context)
        terms[context].add(term)
        counts[term] += 1
        if candidates.get((context, term)):
            covered[term] += 1
    table = []
    for term in (1, 2, None):
        table.append({'semestre': term, 'aulas': counts[term], 'contextos': len(contexts[term]),
                      'aulas_com_candidato': covered[term],
                      'contextos_com_candidato': sum(bool(candidates.get((context, term))) for context in contexts[term])})
    contexts_all = set(terms)
    confirmed_contexts = {(r['curso_horarios'], r['uc_horarios']) for r in confirmed}
    if not confirmed_contexts <= contexts_all:
        raise ValueError('Contexto confirmado sem correspondência exata no leitor do importador.')
    if len({stable_id(*key) for key in contexts_all}) != len(contexts_all):
        raise ValueError('Colisão de identificadores de contextos curriculares.')
    teachers_confirmed = {r['docente_id'] for r in confirmed}
    by_term = {str(term): dict(Counter(r['estado_correspondencia'] for r in results if int(r['semestre'][0]) == term)) for term in (1, 2)}
    same_term = sum(int(r['semestre'][0]) in terms[(r['curso_horarios'], r['uc_horarios'])] for r in confirmed)
    turma_courses = defaultdict(set)
    for row in rows:
        if row['Turma']:
            turma_courses[row['Turma']].add(row['Curso'])
    missing_fields = ('Turma', 'Dia', 'Início', 'Fim', 'Sala da aula', 'Inscritos no turno',
                      'Características da sala pedida para a aula', 'Características reais da sala')
    time_pairs = [(as_time(row['Início']), as_time(row['Fim'])) for row in rows]
    return {
        'registos_docentes': len(teachers), 'docentes': stats['docentes'],
        'docentes_com_correspondencia': len(teachers_confirmed),
        'docentes_sem_correspondencia': stats['docentes'] - len(teachers_confirmed),
        'correspondencias': stats['resultados'], 'motivos': stats['motivos'],
        'correspondencias_por_semestre_da_fonte': by_term,
        'pares_docente_contexto': len(pairs), 'associacoes_temporais_distintas': len(associations),
        'indicacoes_coordenacao_confirmadas_no_contexto': len(coords),
        'correspondencias_com_aulas_no_mesmo_periodo': same_term,
        'correspondencias_sem_aulas_no_mesmo_periodo': len(confirmed) - same_term,
        'contextos_confirmados': stats['ucs_confirmadas'], 'contextos_total': stats['ucs_horarios'],
        'contextos_so_candidatos_ambiguos': stats['ucs_com_candidatos'] - stats['ucs_confirmadas'],
        'contextos_sem_candidato': stats['ucs_horarios'] - stats['ucs_com_candidatos'],
        'cobertura_temporal': table,
        'contextos_s1_com_um_candidato': sum(len(candidates.get((c, 1), ())) == 1 for c in contexts[1]),
        'qualidade_docentes': {k: stats[k] for k in ('duplicados_integrais', 'repeticoes_associacao', 'nomes_com_varios_ids', 'perfis_incoerentes', 'grupos_varios_coordenadores', 'ausentes_com_marcadores')},
        'qualidade_horarios': {'turnos_distintos_por_contexto': len({(r['Curso'],r['Unidade de execução'],r['Turno']) for r in rows}),
                              'registos_duplicados_adicionais': len(rows)-len({tuple(r.items()) for r in rows}),
                              'turmas_em_varios_contextos_de_curso': sum(len(v)>1 for v in turma_courses.values()),
                              'campos_vazios': {f: sum(not r[f] for r in rows) for f in missing_fields},
                              'intervalos_sem_horas_validas': sum(not a or not b for a,b in time_pairs),
                              'intervalos_nao_positivos': sum(bool(a and b and b<=a) for a,b in time_pairs),
                              'salas_catalogo': len(list(csv_rows(salas)))},
    }


if __name__ == '__main__':
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
