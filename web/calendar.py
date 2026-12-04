"""Consultas e apresentação do horário semanal sem carregar a versão inteira."""
from datetime import date, time, timedelta
from math import ceil

from itsdangerous import BadData, URLSafeSerializer

from flask import Blueprint, abort, current_app, g, jsonify, render_template, request

from scripts.permissoes import Acao, Recurso, permitido
from scripts.servicos_atualizacao import ConflitoAtualizacao
from scripts.autenticacao import NaoAutorizado
from . import auth, forms
from .presentation import entities, label, lesson_name, values
from .routes import PAGE_SIZE, query

bp = Blueprint('calendar', __name__)
KINDS = {'ucs', 'cursos', 'turnos', 'turmas', 'salas', 'docentes', 'versoes'}
WEEKDAYS = ('Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo')


def one(kind, ident, **criteria):
    rows = query(kind, {'id': forms.identifier(ident), **criteria}, limite=1)['itens']
    if not rows:
        abort(404)
    return rows[0]


def as_date(raw):
    try:
        return date.fromisoformat(raw)
    except (ValueError, TypeError):
        return None


def instant(raw):
    try:
        value = time.fromisoformat(raw)
        if value.tzinfo is None:
            return value.hour * 3600 + value.minute * 60 + value.second + value.microsecond / 1_000_000
    except (ValueError, TypeError):
        pass
    return None


def back_token(params):
    return URLSafeSerializer(current_app.secret_key, salt='ads-navegacao-horarios').dumps(params)


def back_params(token):
    if not token:
        return {}
    try:
        data = URLSafeSerializer(current_app.secret_key, salt='ads-navegacao-horarios').loads(token)
    except BadData:
        abort(400)
    if not isinstance(data, dict):
        abort(400)
    return data


def slots(rows, start):
    days = [{'date': start + timedelta(days=index), 'title': title, 'items': [], 'lanes': 1}
            for index, title in enumerate(WEEKDAYS)]
    unknown = []
    for row in rows:
        dates, starts, ends = (row['campos'][field] for field in ('data', 'inicio', 'fim'))
        if len(dates) == len(starts) == len(ends) == 1:
            day = as_date(dates[0]['valor'])
            begin, end = instant(starts[0]['valor']), instant(ends[0]['valor'])
            if day and begin is not None and end is not None and begin < end and 0 <= (day - start).days < 7:
                days[(day - start).days]['items'].append({'row': row, 'begin': begin, 'end': end})
                continue
        unknown.append(row)
    for day in days:
        lanes = []
        day['items'].sort(key=lambda block: (block['begin'], block['end'], block['row']['id']))
        for item in day['items']:
            active = [other for other in lanes if other['end'] > item['begin']]
            if active:
                item['overlap'] = True
                for other in active:
                    other['overlap'] = True
            lane = next((idx for idx, other in enumerate(lanes) if other['end'] <= item['begin']), len(lanes))
            item['lane'] = lane
            if lane == len(lanes):
                lanes.append(item)
            else:
                lanes[lane] = item
        day['lanes'] = max(1, len(lanes))
    return days, unknown


def week(version, normalized, params, chosen):
    if chosen:
        today = as_date(chosen)
        if today is None or today.year < 1901 or today.year > 9998:
            abort(400)
    else:
        loader = current_app.extensions['ads_reads']['primeira_data']
        today = as_date(loader(g.auth_token, version, filtros=normalized))
    context = {**params, 'vista': 'semana'}
    base = {**normalized, 'versao': version}
    without_date = None
    if not (base.keys() & {'data_de', 'data_ate'}):
        without_date = current_app.extensions['ads_details'].contar_aulas(g.auth_token, {**base, 'sem_data': '1'})
    if today is None:
        return dict(context=context, without_date=without_date, days=None)
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    low, high = max(base.get('data_de', monday.isoformat()), monday.isoformat()), min(
        base.get('data_ate', sunday.isoformat()), sunday.isoformat())
    result = query('aulas', {**base, 'data_de': low, 'data_ate': high}, limite=200, detalhes_limiar=100) if low <= high else {
        'itens': [], 'tem_seguinte': False, 'detalhes_omitidos': False,
    }
    dense = result['detalhes_omitidos']
    days, unknown = slots(result['itens'], monday)
    minutes = [(item['begin'], item['end']) for day in days for item in day['items']]
    earliest = int(min((start for start, _ in minutes), default=8 * 3600) // 3600)
    latest = ceil(max((end for _, end in minutes), default=17 * 3600) / 3600)
    return dict(days=days, unknown=unknown, without_date=without_date, partial=result['tem_seguinte'],
                start=monday, end=sunday, previous=monday - timedelta(days=7), following=monday + timedelta(days=7),
                context=context, dense=dense, hours=list(range(earliest, latest + 1)))


@bp.get('/catalogo/<kind>')
@auth.require(Acao.CONSULTAR)
def catalog(kind):
    if kind not in KINDS:
        abort(404)
    args = forms.fields(request.args, {'pesquisa': 200, 'pagina': 6, **({'curso': 250} if kind=='turmas' else {})})
    search = args.get('pesquisa', '').strip()
    criteria = {'pesquisa': search} if search else {}
    if args.get('curso'):
        criteria['curso'] = forms.identifier(args['curso'])
    result = query(kind, criteria,
                   pagina=forms.page(args.get('pagina')), limite=PAGE_SIZE)
    if kind == 'turmas':
        names = {name.strip() for item in result['itens'] for raw in values(item, 'nome')
                 for name in raw.split(',') if name.strip() and search.casefold() in name.casefold()}
        return jsonify(items=[{'name': name} for name in sorted(names)], next_page=result['tem_seguinte'])
    return jsonify(items=[{'id': item['id'], 'name': label(item)} for item in result['itens']],
                   next_page=result['tem_seguinte'])


def catalogue_options(criteria, mapping):
    return {key: (one(kind, criteria[key]) if criteria.get(key) else None)
            for key, kind in mapping.items()}


@bp.get('/aulas/<versao>/<aula>')
@auth.require(Acao.CONSULTAR)
def lesson(versao, aula):
    args = forms.fields(request.args, {'avaliacoes': 1, 'retorno': 1450, 'janela': 6,
                                      'execucao': 250, 'pviolacoes': 6})
    back = back_params(args.get('retorno'))
    version_id = forms.identifier(versao)
    version = one('versoes', versao)
    item = one('aulas', aula, versao=version_id)
    if len(item['campos']['versao']) != 1:
        abort(409)
    services = current_app.extensions['ads_details']
    schedule_ids = [entry['valor'] for entry in version['campos']['horario']]
    schedule = one('horarios', schedule_ids[0]) if len(schedule_ids) == 1 else None
    rooms = list(entities('salas', [room['valor'] for room in item['campos']['sala'] if room['tipo'] == 'iri']).values())
    states = version['campos']['estado']
    state = states[0]['valor'].split('#estado-')[-1] if len(states) == 1 else None
    authors = version['campos']['autor']
    owner = authors[0]['valor'] if len(authors) == 1 else ''
    resource = Recurso(owner, state)
    editable = current_app.config['OPERACIONAL'] and permitido(g.user, Acao.EDITAR, resource)
    assignable = current_app.config['OPERACIONAL'] and permitido(g.user, Acao.ATRIBUIR, resource)
    editing = None
    if editable or assignable:
        try:
            editing = services.estado_edicao(g.auth_token, version_id, item['id'])
        except (ConflitoAtualizacao, NaoAutorizado):
            pass
    # A página compara apenas avaliações da mesma versão e não presume conclusão.
    history = selection = violations = None
    if args.get('avaliacoes') == '1':
        history = services.historico_avaliacoes(g.auth_token, limite=20, versao=version_id,
                                               pagina=forms.page(args.get('janela')))
        execution = forms.identifier(args['execucao']) if args.get('execucao') else None
        selection = next((run for run in history['itens'] if execution is None or run['execucao'] == execution), None)
        if execution and selection is None:
            abort(404)
        if selection:
            violations = services.violacoes_avaliacao(g.auth_token, selection['execucao'], aula=item['id'],
                                                      limite=20, pagina=forms.page(args.get('pviolacoes')))
    return render_template('horarios/detail.html', title=lesson_name(item), lesson=item, version=version,
                           schedule=schedule, rooms=rooms, editing=editing, editable=editable,
                           assignable=assignable, history=history, selection=selection, violations=violations,
                           back=back, retorno=args.get('retorno', ''),
                           requestable=current_app.config['OPERACIONAL'] and state == 'em-vigor'
                           and len(rooms) == 1 and permitido(g.user, Acao.SUBMETER),
                           version_slug=versao, lesson_slug=aula)
