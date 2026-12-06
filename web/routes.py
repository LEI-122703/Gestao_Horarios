"""Rotas 9A. A fachada é usada através da lista de métodos de leitura."""
from flask import Blueprint, abort, current_app, g, render_template, request

from scripts.cliente_fuseki import FusekiError
from scripts.modelo_ontologia import BASE as ADS
from scripts.permissoes import Acao, permitido
from . import auth, forms
from .presentation import ROLE_LABELS, label, number, published_summary, room_search, scope_label, values


bp = Blueprint('web', __name__)
PAGE_SIZE = 20
YEAR = '2022/2023'
SCOPE_FIELDS = {'horario': 250, 'versao': 250, 'hp': 6, 'vp': 6}
IRI_FILTERS = ('uc', 'curso', 'turno', 'sala', 'docente')
LESSON_FILTERS = {'pesquisa': 200, 'turma': 200, 'data_de': 10, 'data_ate': 10,
                  **dict.fromkeys(IRI_FILTERS, 250)}
CATALOGUES = dict(zip(IRI_FILTERS, ('ucs', 'cursos', 'turnos', 'salas', 'docentes'), strict=True))
ACADEMIC_NAV = (
    ('Visão geral', 'web.dashboard', 'grid'), ('Horários', 'web.lessons', 'calendar'),
    ('Salas', 'web.rooms', 'room'), ('Docentes', 'web.teachers', 'people'),
)
MANAGEMENT = (
    ('Variantes', 'layers', Acao.PROPOR), ('Regras e violações', 'rules', Acao.CONSULTAR),
    ('Comparação', 'compare', Acao.CONSULTAR), ('Pedidos de sala', 'request', Acao.SUBMETER),
)
OP_LINKS = ('ops.variants', 'ops.rules', 'ops.comparison', 'ops.requests')


def navigation():
    user = getattr(g, 'user', None)
    return {
        'academic_nav': ACADEMIC_NAV if permitido(user, Acao.CONSULTAR) else (),
        'management': [(name, icon, endpoint) for (name, icon, action), endpoint in zip(MANAGEMENT, OP_LINKS, strict=True)
                       if permitido(user, action)],
        'can_admin': permitido(user, Acao.CONTAS),
        'roles': [ROLE_LABELS[role.value] for role in sorted(user.perfis, key=lambda role: role.value)] if user else [],
        'role_labels': ROLE_LABELS, 'label': label, 'scope_label': scope_label, 'number': number,
        'historical_year': YEAR,
    }


def query(kind, criteria=None, *, pagina=1, limite=PAGE_SIZE, total=False, **options):
    criteria = dict(criteria or {})
    if kind == 'salas' and 'pesquisa' in criteria:
        criteria['pesquisa'] = room_search(criteria['pesquisa'])
    return current_app.extensions['ads_reads']['consultar'](
        g.auth_token, kind, filtros=forms.filters(kind, criteria),
        pagina=pagina, limite=limite, total=total, **options,
    )


def selected(items, requested, preferred=None):
    if requested:
        target = forms.identifier(requested)
        match = next((item for item in items if item['id'] == target), None)
        if match is None:
            abort(400)
        return match
    if preferred:
        match = next((item for item in items if preferred(item)), None)
        if match:
            return match
    return items[0] if items else None


def scope(args):
    hp, vp = forms.page(args.get('hp')), forms.page(args.get('vp'))
    schedules = query('horarios', pagina=hp)
    schedule = selected(schedules['itens'], args.get('horario'),
                        lambda item: values(item, 'ano') == [YEAR] and values(item, 'semestre') == ['1'])
    schedules['itens'].sort(key=lambda item: (values(item, 'ano'), values(item, 'semestre') or ['9'], label(item)))
    versions = query('versoes', {'horario': schedule['id']}, pagina=vp, total=True) if schedule else None
    version = selected(versions['itens'], args.get('versao'), lambda item: any(
        field['valor'] == str(ADS['tipo-original-importada']) for field in item['campos']['tipo']
    )) if versions else None
    if version is None and args.get('versao'):
        abort(400)
    params = {}
    if schedule:
        params.update(horario=schedule['id'], hp=hp)
    if version:
        params.update(versao=version['id'], vp=vp)
    return {'schedules': schedules, 'schedule': schedule, 'versions': versions, 'version': version,
            'params': params}


def evaluations(version):
    if version is None:
        return None, False
    try:
        history = current_app.extensions['ads_reads']['historico'](g.auth_token, limite=25, versao=version['id'])
        entries = [dict(published_summary(item), id=item.get('execucao')) for item in history['itens']
                   if item['referencia']['versao'] == version['id'] and item['resumo']['versao'] == version['id']]
        return entries, history['tem_seguinte']
    except (FusekiError, ValueError, KeyError, TypeError, AttributeError):
        return None, False


@bp.get('/')
def index():
    return auth.home() if g.user else auth.sign_in()


@bp.get('/visao-geral')
@auth.require(Acao.CONSULTAR)
def dashboard():
    args = forms.fields(request.args, {**SCOPE_FIELDS, 'avaliacao': 250})
    try:
        catalog = scope(args)
        version = catalog['version']
        counts = current_app.extensions['ads_reads']['metricas'](g.auth_token, version['id'] if version else None)
        operational = current_app.extensions.get('ads_operational')
        requests_total = operational.contar_pedidos(g.auth_token) if operational else None
    except FusekiError:
        return render_template('dashboard/index.html', title='Visão geral', connected=False), 503
    runs, partial = evaluations(version)
    selected_run = forms.identifier(args['avaliacao']) if args.get('avaliacao') else None
    selected_summary = next((run for run in runs or () if selected_run is None or run['id'] == selected_run), None)
    if selected_run and not selected_summary:
        abort(404)
    return render_template('dashboard/index.html', title='Visão geral', catalog=catalog, connected=True,
                           lessons=counts.get('aulas'), room_total=counts['salas'], teacher_total=counts['docentes'],
                           runs=runs, partial=partial, selected_summary=selected_summary, requests_total=requests_total)


@bp.get('/horarios')
@auth.require(Acao.CONSULTAR)
def lessons():
    from .calendar import back_token, catalogue_options, week
    args = forms.fields(request.args, {**SCOPE_FIELDS, **LESSON_FILTERS, 'pagina': 6, 'vista': 6, 'semana': 10})
    catalog = scope(args)
    criteria = {key: args[key].strip() for key in LESSON_FILTERS if args.get(key, '').strip()}
    if not catalog['version']:
        return render_template('horarios/index.html', title='Horários', catalog=catalog, criteria=criteria)
    normalized = {key: forms.identifier(value) if key in IRI_FILTERS else value
                  for key, value in criteria.items()}
    version_id = catalog['version']['id']
    params = {**catalog['params'], **criteria}
    options = catalogue_options(normalized, CATALOGUES)
    view = args.get('vista', 'semana' if current_app.config['OPERACIONAL'] else 'lista')
    if view == 'semana':
        forms.filters('aulas', dict(normalized, versao=version_id))
        window = week(version_id, normalized, params, args.get('semana'))
        return_to = dict(params, vista='semana')
        if window.get('start'):
            return_to['semana'] = window['start'].isoformat()
        return render_template('horarios/week.html', title='Horários', catalog=catalog, criteria=criteria,
                               options=options, params=params, week=window, retorno=back_token(return_to))
    if view != 'lista':
        abort(400)
    data = query('aulas', {'versao': catalog['version']['id'], **normalized},
                 pagina=forms.page(args.get('pagina')), total=True)
    return render_template('horarios/index.html', title='Horários', catalog=catalog, criteria=criteria,
                           data=data, advanced_open=any(key in criteria for key in IRI_FILTERS),
                           params=dict(params, vista='lista'), options=options,
                           retorno=back_token(dict(params, vista='lista', pagina=forms.page(args.get('pagina')))))


def directory(kind, extra=None):
    args = forms.fields(request.args, {'pesquisa': 200, 'pagina': 6, **(extra or {})})
    search = args.get('pesquisa', '').strip()
    criteria = {'pesquisa': search} if search else {}
    data = query(kind, criteria, pagina=forms.page(args.get('pagina')), total=True)
    return args, search, data


@bp.get('/salas')
@auth.require(Acao.CONSULTAR)
def rooms():
    _, search, data = directory('salas')
    return render_template('salas/index.html', title='Salas', data=data, search=search, params={'pesquisa': search})


@bp.get('/docentes')
@auth.require(Acao.CONSULTAR)
def teachers():
    args, search, data = directory('docentes', {'docente': 250, 'atividade': 6})
    teacher, activities, activity_params = None, None, {}
    if args.get('docente'):
        teacher = selected(data['itens'], args['docente'], None)
        activities = query('atividades', {'docente': teacher['id']}, pagina=forms.page(args.get('atividade')), total=True)
        activity_params = {'pesquisa': search, 'pagina': data['pagina'], 'docente': teacher['id']}
    elif 'atividade' in args:
        abort(400)
    return render_template('docentes/index.html', title='Docentes', data=data, search=search, teacher=teacher,
                           activities=activities, activity_params=activity_params, params={'pesquisa': search})


@bp.get('/administracao/contas')
@auth.require(Acao.CONTAS)
def accounts():
    forms.fields(request.args, {})
    return render_template('auth/accounts.html', title='Gestão de contas',
                           accounts=current_app.extensions['ads_reads']['contas'](g.auth_token))
