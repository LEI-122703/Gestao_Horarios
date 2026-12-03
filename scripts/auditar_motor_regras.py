"""Fase 4A: diagnóstico exploratório, sem escrever dados ou classificar violações.

Os pares e blocos são candidatos de análise, não resultados operacionais.
"""
import json
from collections import Counter, defaultdict

if __package__:
    from .gerar_ontologia import csv_rows, as_date, as_time, source_calendar
    from .calendario_letivo import classify_date
    from .modelo_ontologia import ROOT
else:
    from gerar_ontologia import csv_rows, as_date, as_time, source_calendar
    from calendario_letivo import classify_date
    from modelo_ontologia import ROOT

REQ = 'Características da sala pedida para a aula'
ROOM = 'Sala da aula'
NO_ROOM = 'Não necessita de sala'


def tokens(value):
    return frozenset(x.strip() for x in value.split(',') if x.strip())


def seconds(value):
    h, m, s = map(int, value.split(':'))
    return 3600*h + 60*m + s


def overlap_pairs(records):
    """Registos (id, início, fim), intervalos semiabertos; pares únicos."""
    active = []
    for i, start, end in sorted(records, key=lambda x: (x[1], x[2], x[0])):
        active = [(j, e) for j, e in active if e > start]
        for j, _ in active:
            yield tuple(sorted((i, j)))
        active.append((i, end))


def blocks(records):
    """Componentes contíguas; a união evita contar minutos sobrepostos duas vezes."""
    current = []
    left = right = None
    overlap = False
    for i, start, end in sorted(records, key=lambda x: (x[1], x[2], x[0])):
        if current and start > right:
            yield current, right-left, overlap
            current = []
            overlap = False
        if not current:
            left, right = start, end
        else:
            overlap |= start < right
            right = max(right, end)
        current.append(i)
    if current:
        yield current, right-left, overlap


def audit():
    path = ROOT / 'data/sample/horarios.csv'
    rows = list(csv_rows(path))
    catalog = list(csv_rows(ROOT / 'data/sample/salas.csv'))
    rooms = {r['Nome sala']: r for r in catalog}
    if len(rooms) != len(catalog):
        raise ValueError('Catálogo com nomes repetidos: rever antes da auditoria.')
    cols = set(catalog[0]) - set(list(catalog[0])[:5])
    _, calendar = source_calendar(path)
    if calendar is None:
        raise ValueError('Fonte de horários sem calendário reconhecido.')
    counts = Counter(tuple(r.items()) for r in rows)
    # Só para contar candidatos: a importação real conserva cada identidade.
    unique = [dict(key) for key in counts]
    valid = {}
    terms = Counter()
    room_stats = Counter()
    requirements = defaultdict(Counter)
    turma_contexts = defaultdict(set)
    reported_discrepancies = Counter()
    course_tokens = []
    for r in rows:
        term, _ = classify_date(r['Dia'], as_date(r['Dia']), calendar)
        terms[str(term)] += 1
        req, room = r[REQ], r[ROOM]
        if req == NO_ROOM:
            status = 'dispensa_explicita_com_sala' if room else 'dispensa_explicita_sem_sala'
        elif not req:
            status = 'requisito_desconhecido'
        elif not room:
            status = 'sem_sala'
        elif room not in rooms:
            status = 'sala_fora_catalogo'
        elif req not in cols:
            status = 'requisito_sem_coluna_exata'
        else:
            status = 'marca_X' if rooms[room][req].upper() == 'X' else 'sem_marca_X'
        if status == 'sem_marca_X' and req in tokens(r['Características reais da sala']):
            reported_discrepancies[req] += 1
        requirements[req or '(vazio)'][status] += 1
        room_stats[status] += 1
        for t in tokens(r['Turma']):
            turma_contexts[t].add(r['Curso'])
    groups = {k: defaultdict(list) for k in ('sala', 'turno', 'turma_contextual', 'turma_global', 'duracao')}
    for i, r in enumerate(unique):
        course_tokens.append(tokens(r['Curso']))
        d, start, end = as_date(r['Dia']), as_time(r['Início']), as_time(r['Fim'])
        term, _ = classify_date(r['Dia'], d, calendar)
        if not d or not start or not end or start >= end:
            continue
        valid[i] = (d, seconds(start), seconds(end), term)
        base = (term, d)
        entry = (i, seconds(start), seconds(end))
        if r[ROOM]:
            groups['sala'][(*base, r[ROOM])].append(entry)
        groups['turno'][(*base, r['Curso'], r['Unidade de execução'], r['Turno'])].append(entry)
        for t in tokens(r['Turma']):
            groups['turma_contextual'][(*base, r['Curso'], t)].append(entry)
            groups['turma_global'][(*base, t)].append(entry)
            groups['duracao'][(*base, r['Curso'], r['Unidade de execução'], t)].append(entry)
    conflicts = {}
    for kind in ('sala','turno','turma_contextual','turma_global'):
        pairs = set(p for group in groups[kind].values() for p in overlap_pairs(group))
        types = Counter()
        for a,b in pairs:
            x,y = unique[a], unique[b]
            same_interval = valid[a][:3] == valid[b][:3]
            same_turn = x['Turno'] == y['Turno'] and x['Unidade de execução'] == y['Unidade de execução']
            same_room = bool(x[ROOM]) and x[ROOM] == y[ROOM]
            if same_interval and same_turn and same_room:
                status = 'possivel_sessao_partilhada'
            elif kind == 'turma_global' and x['Curso'] != y['Curso']:
                status = 'contextos_diferentes_com_intersecao' if course_tokens[a] & course_tokens[b] else 'contextos_diferentes_sem_intersecao'
            else:
                status = 'outros_pares_sobrepostos'
            types[status] += 1
        by_term = Counter(str(valid[a][3]) for a, _ in pairs)
        conflicts[kind] = {'pares': len(pairs), 'pares_por_semestre': dict(sorted(by_term.items())), 'registos_distintos_afetados': len({i for p in pairs for i in p}), 'tipos': dict(types)}
    duration = Counter()
    affected = set()
    duration_terms = Counter()
    for key, group in groups['duracao'].items():
        for ids, total, overlapping in blocks(group):
            duration['blocos'] += 1
            if len(ids) > 1:
                duration['blocos_multiaula'] += 1
            if total == 180*60:
                duration['blocos_180_min'] += 1
            if total > 180*60:
                duration['blocos_acima_180_min'] += 1
                duration_terms[str(key[0])] += 1
                duration['acima_180_multiaula' if len(ids)>1 else 'acima_180_uma_aula'] += 1
                duration['acima_180_com_sobreposicao' if overlapping else 'acima_180_sem_sobreposicao'] += 1
                affected.update(ids)
    return {'registos': len(rows), 'semestre': dict(terms), 'registos_distintos': len(unique),
            'grupos_duplicados_integrais': sum(n>1 for n in counts.values()),
            'duplicados_adicionais': len(rows)-len(unique),
            'registos_com_varios_cursos': sum(len(tokens(r['Curso']))>1 for r in rows),
            'registos_com_varias_turmas': sum(len(tokens(r['Turma']))>1 for r in rows),
            'turmas_atomicas': len(turma_contexts),
            'turmas_atomicas_em_varios_contextos': sum(len(v)>1 for v in turma_contexts.values()),
            'registos_sem_data': sum(not r['Dia'] for r in rows),
            'registos_sem_turma': sum(not r['Turma'] for r in rows),
            'registos_sem_sala': sum(not r[ROOM] for r in rows),
            'registos_distintos_com_intervalo_e_data_validos': len(valid),
            'duracao_exploratoria_por_contexto_uc_turma_dia': {**duration, 'registos_distintos_acima_180_min': len(affected), 'blocos_acima_180_por_semestre': dict(sorted(duration_terms.items()))},
            'conflitos_exploratorios': conflicts, 'adequacao_exploratoria_catalogo': dict(room_stats),
            'sem_marca_X_mas_reportada_no_horario': dict(reported_discrepancies),
            'requisitos_por_categoria': {k: dict(v) for k,v in sorted(requirements.items())}}


if __name__ == '__main__':
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
