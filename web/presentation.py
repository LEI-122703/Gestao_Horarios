"""Formatação de valores RDF sem os tornar HTML."""
from datetime import date, datetime, timezone
import re
from flask import current_app, g
from scripts.modelo_ontologia import BASE as ADS

ROLE_LABELS = {
    'utilizador': 'Utilizador',
    'responsavel_horarios': 'Responsável de horários',
    'administrador': 'Administrador',
}
RULE_LABELS = {
    'R01': 'Capacidade normal', 'R02': 'Duração consecutiva da mesma UC',
    'R03': 'Conflitos de salas', 'R04': 'Conflitos de turmas', 'R05': 'Adequação da sala',
    'R06': 'Conflitos de turnos', 'R07': 'Validade dos intervalos horários',
    'R08': 'Conflitos de docentes', 'R09': 'Mancha horária',
}
STATUSES = ('Conforme', 'Violação', 'Indeterminado', 'Não aplicável')
STATES = {'estado-rascunho': 'Rascunho', 'estado-proposta': 'Proposta',
          'estado-em-vigor': 'Em vigor', 'estado-arquivada': 'Arquivada',
          'tipo-original-importada': 'Original importada', 'tipo-variante-proposta': 'Variante proposta',
          'tipo-alteracao-aprovada': 'Alteração resultante de pedido'}
FIELDS = {'horaInicio':'Hora de início', 'horaFim':'Hora de fim', 'ocorreEm':'Sala', 'temTurma':'Turma',
          'caracteristicaReal':'Características registadas', 'lotacaoReportada':'Lotação reportada',
          'lecionadaPor':'Docentes atribuídos', 'dataAula':'Data', 'inscritosTurno':'Inscritos'}
WEEKDAYS = ('Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo')


def number(value):
    return f'{value:,}'.replace(',', '\u00a0') if type(value) is int and value >= 0 else '—'


def short(value):
    return str(value).removeprefix(str(ADS))


def data_hora(value):
    try:
        if type(value) is int:
            return datetime.fromtimestamp(value, timezone.utc).strftime('%d/%m/%Y · %H:%M UTC')
        return datetime.fromisoformat(value).strftime('%d/%m/%Y · %H:%M %Z').strip()
    except (ValueError, TypeError):
        return value


# Designações de apresentação; os rótulos e IRIs RDF permanecem intactos.
ROOM_LABELS = {
    f'{floor},00E+{room:02d}': f'{floor}E{room:02d}'
    for floor in (1, 2)
    for room in (2, 3, 4, 5, 6, 7, 8, 10)
}
ROOM_SEARCH = {label.casefold(): original for original, label in ROOM_LABELS.items()}


def room_label(value):
    if value == '0,00E+00':
        return '0E07 (por confirmar)'
    return ROOM_LABELS.get(value, value)


def room_search(value):
    return ROOM_SEARCH.get(value.strip().casefold(), value)


def values(item, field):
    visible = []
    is_room = field == 'sala' or (
        field == 'nome' and str(item.get('id', '')).startswith(str(ADS) + 'sala-')
    )
    for entry in item['campos'].get(field, []):
        if entry['rotulos']:
            visible.extend(room_label(v) if is_room else v for v in entry['rotulos'])
            continue
        value = entry['valor']
        if entry['tipo'] == 'iri':
            value = STATES.get(short(value), 'Recurso sem designação')
        elif field == 'data':
            try:
                value = date.fromisoformat(value).strftime('%d/%m/%Y')
            except ValueError:
                pass
        elif field in ('inicio', 'fim') and len(value) == 8 and value.endswith(':00'):
            value = value[:5]
        visible.append(room_label(value) if is_room else value)
    return visible


def label(item):
    return ' · '.join(values(item, 'nome') or values(item, 'identificador')) or 'Sem designação'


def lesson_name(item):
    names = [name for entry in item['campos'].get('uc', ()) for name in entry['rotulos']]
    if names:
        return ' · '.join(dict.fromkeys(names))
    name = ' · '.join(values(item, 'nome'))
    return name if name and not re.search(r'[a-f0-9]{32,}', name, re.I) else 'Aula sem designação curricular'


def entities(kind, ids):
    if not ids:
        return {}
    cache = g.setdefault('display_entities', {})
    ids = {ident for ident in ids if ident and str(ident).startswith(str(ADS))}
    missing = sorted(ident for ident in ids if (kind, ident) not in cache)
    services = current_app.extensions['ads_details']
    for pos in range(0, len(missing), 200):
        batch = missing[pos:pos + 200]
        found = {item['id']: item for item in services.detalhes(g.auth_token, kind, batch)}
        cache.update({(kind, ident): found.get(ident) for ident in batch})
    return {ident: cache[kind, ident] for ident in ids if cache[kind, ident] is not None}


def authors(ids):
    unique = sorted(set(ids) - {None, ''})
    account_store = current_app.extensions['ads_auth']
    return {ident: name for pos in range(0, len(unique), 200)
            for ident, name in account_store.designacoes(g.auth_token, unique[pos:pos + 200]).items()}


def versions_metadata(ids):
    versions = entities('versoes', ids)
    schedules = entities('horarios', [value['valor'] for item in versions.values() for value in item['campos']['horario']])
    people = authors([value['valor'] for item in versions.values() for value in item['campos']['autor']])
    return {ident: {'name': label(item),
                    'authors': ' · '.join(people.get(value['valor']) or ' · '.join(value['rotulos'])
                                          or 'Autor sem designação' for value in item['campos']['autor']),
                    'scope': ' · '.join(scope_label(schedules[value['valor']]) for value in item['campos']['horario']
                                        if value['valor'] in schedules)}
            for ident, item in versions.items()}


def scope_label(item):
    year, semesters = values(item, 'ano'), values(item, 'semestre')
    academic = (' / '.join(semesters) + '.º semestre') if semesters else 'Semestre indeterminado'
    return ' · '.join([*year, academic])


def published_summary(run):
    summary = run['resumo']
    rules = []
    for code, result in sorted(summary.get('regras', {}).items()):
        counts = {status: result.get(status) for status in STATUSES}
        detail = summary.get(f'{code}_detalhe', {})
        rules.append({'title': RULE_LABELS.get(code, code), 'counts': counts,
                      'unit': detail.get('unidade_resultados')})
    return {'revisao': run['revisao'], 'rules': rules}
