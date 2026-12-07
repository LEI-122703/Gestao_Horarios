"""Adaptadores HTTP para a fachada operacional e para a administração local."""
import json
import re
from datetime import time
from uuid import uuid4

from flask import Blueprint, abort, current_app, g, jsonify, redirect, render_template, request, session, url_for

from scripts.autenticacao import ConflitoConta, NaoAutenticado, NaoAutorizado
from scripts.criterios_qualidade import CRITERIOS
from scripts.permissoes import Acao, Perfil, Recurso, permitido
from scripts.servicos_atualizacao import ConflitoAtualizacao, EscritaIncerta
from scripts.servicos_decisao_pedidos import favorable
from . import auth, forms
from .jobs import OPERATIONS, READ_JOBS, STATES, UNCERTAIN, invalid, uncertain_error
from .presentation import FIELDS, RULE_LABELS, authors, entities, label, lesson_name, short, values, versions_metadata
from .routes import PAGE_SIZE, SCOPE_FIELDS, query, scope

bp = Blueprint('ops', __name__)
HEX = re.compile(r'[a-f0-9]{32}\Z')
DIGEST = re.compile(r'[a-f0-9]{64}\Z')
STATES_PEDIDO = ('pendente', 'em-analise', 'aprovado', 'rejeitado', 'cancelado', 'aplicado')


def controls():
    return {'nonce': lambda: uuid4().hex, 'job_states': STATES, 'job_names': OPERATIONS}


def service():
    return current_app.extensions['ads_operational']


def jobs():
    return current_app.extensions['ads_jobs']


def call(method, *args, **kwargs):
    try:
        return getattr(service(), method)(g.auth_token, *args, **kwargs)
    except ValueError as exc:
        abort(invalid(exc)[0])


def identifier(value):
    return forms.identifier(value or '')


def value(kind, ident, **criteria):
    data = query(kind, {'id': identifier(ident), **criteria}, limite=1)
    if not data['itens']:
        abort(404)
    return data['itens'][0]


def matches(item, field):
    return [entry['valor'] for entry in item['campos'][field]]


def version_resource(item):
    author, state, kind = (matches(item, key) for key in ('autor', 'estado', 'tipo'))
    return Recurso(author[0] if len(author) == 1 else '', state[0].split('#estado-')[-1] if len(state) == 1 else '',
                   kind == [identifier('tipo-original-importada')])


def check(action, resource=None):
    if not permitido(g.user, action, resource):
        abort(403)


def form(limits, *, lists=None):
    raw = request.form.copy()
    extra = {}
    for key, maximum in (lists or {}).items():
        extra[key] = raw.getlist(key)
        if len(extra[key]) > maximum or any(len(value) > 250 for value in extra[key]):
            abort(400)
        raw.poplist(key)
    data = forms.fields(raw, {'csrf': 43, 'nonce': 32, **limits})
    if not HEX.fullmatch(data.get('nonce', '')):
        abort(400)
    return {**data, **extra}


def etag(data, name='etag', *, optional=False):
    raw = data.get(name, '')
    if optional and not raw:
        return None
    if not DIGEST.fullmatch(raw):
        abort(400)
    return raw


def text(data, name):
    result = data.get(name, '').strip()
    if not result:
        abort(400)
    return result


def integer(data, key, *, zero=False):
    result = data.get(key, '')
    if not re.fullmatch(r'\d{1,6}', result) or (not zero and int(result) == 0):
        abort(400)
    return int(result)


def form_json(data, key, default):
    raw = data.get(key, '').strip()
    try:
        return json.loads(raw) if raw else default
    except (ValueError, RecursionError):
        abort(400)


def session_key():
    return auth.store().key(session['sid'])


def direct(data, method, *args, **kwargs):
    registry = jobs()
    try:
        with registry.mutation():
            ident = registry.begin_direct(g.user.pessoa, session_key(), data['nonce'], method, args,
                                          precondition=kwargs.get('etag', kwargs.get('anterior_sha256')))
            if ident is None:
                abort(409)
            try:
                result = getattr(service(), method)(g.auth_token, *args, **kwargs)
                if not isinstance(result, dict) or not result:
                    raise EscritaIncerta('Resposta de operação incompleta.')
            except (NaoAutenticado, NaoAutorizado):
                registry.end_direct(ident, 'falhou', code=403, message='Operação recusada.')
                raise
            except ConflitoAtualizacao:
                registry.end_direct(ident, 'falhou', code=409, message='O recurso mudou ou a operação foi recusada.')
                raise
            except ValueError as exc:
                code, message = invalid(exc)
                if uncertain_error(exc):
                    registry.end_direct(ident, 'incerta', code=409, message=UNCERTAIN)
                    g.incident = ident
                    abort(409)
                registry.end_direct(ident, 'falhou', code=code, message=message)
                abort(code)
            except Exception:
                registry.end_direct(ident, 'incerta', code=409, message=UNCERTAIN)
                g.incident = ident
                raise
            registry.end_direct(ident, 'concluida', result={
                key: result[key] for key in ('pedido', 'versao', 'revisao') if key in result
            })
            return result
    except BlockingIOError:
        abort(409)


def queue(data, method, *args, **kwargs):
    if method not in READ_JOBS and jobs().blocked():
        abort(409)
    ident = jobs().enqueue(g.user.pessoa, session_key(), data['nonce'], method, args, kwargs)
    return redirect(url_for('ops.task', ident=ident), code=303)


def pager(data):
    return dict(data, tem_anterior=data['pagina'] > 1)


def done(endpoint, **kwargs):
    auth.store().set_notice(session['sid'], 'Operação concluída.')
    return redirect(url_for(endpoint, **kwargs), code=303)


@bp.get('/tarefas')
@auth.require(Acao.CONSULTAR)
def tasks():
    jobs().recover()
    return render_template('operations/tasks.html', title='Tarefas', tasks=jobs().recent(g.user.pessoa))


@bp.get('/tarefas/<ident>')
@auth.require(Acao.CONSULTAR)
def task(ident):
    jobs().recover()
    fields = forms.fields(request.args, {'pagina': 6})
    item = jobs().get(g.user.pessoa, ident, page=forms.page(fields.get('pagina'))) if HEX.fullmatch(ident) else None
    if not item:
        abort(404)
    result = item['result']
    if item['operation'] == 'comparar_variantes' and result:
        sides = [result[key] for key in ('esquerda', 'direita')]
        metadata = versions_metadata(sides)
        lessons = entities('aulas', [row['aula_esquerda'] for row in result['diferencas']])
        labels = {}
        iri_fields = {'ocorreEm': 'salas', 'lecionadaPor': 'docentes'}
        for field, kind in iri_fields.items():
            ids = [term[1] for row in result['diferencas'] for name, changes in row['campos'].items()
                   if name == field for terms in changes.values()
                   for term in terms if isinstance(term, list) and term[0] == 'iri']
            labels.update({ident: label(obj) for ident, obj in entities(kind, ids).items()})
    else:
        sides, metadata, lessons, labels = [], {}, {}, {}
    context = None
    resource = item['resource']
    if resource and item['target']:
        context = ('Aula da operação', url_for('calendar.lesson', versao=short(resource), aula=short(item['target'])))
    elif resource and (item['operation'].endswith('_pedido') and item['operation'] != 'submeter_pedido'):
        context = ('Pedido de mudança de sala', url_for('ops.room_request', ident=short(resource)))
    elif resource:
        name = metadata.get(resource, {}).get('name', 'Versão do horário')
        context = (name, url_for('ops.variant', ident=short(resource)))
    transition_actions = []
    if item['operation'] == 'estado_variante' and result and item['status'] == 'concluida':
        resource_state = Recurso(result['autor'], result['estado'], False)
        transition_actions = [key for key, action in (('submeter', Acao.SUBMETER_VARIANTE), ('publicar', Acao.PUBLICAR))
                              if permitido(g.user, action, resource_state)]
    return render_template('operations/task.html', title=OPERATIONS[item['operation']], job=item,
                           transition_actions=transition_actions,
                           sides=sides, result=result, metadata=metadata, lessons=lessons, labels=labels,
                           field_names=FIELDS, resource_context=context)


@bp.get('/tarefas/<ident>/estado')
@auth.require(Acao.CONSULTAR)
def task_status(ident):
    jobs().recover()
    item = jobs().get(g.user.pessoa, ident, results=False) if HEX.fullmatch(ident) else None
    if not item:
        abort(404)
    return jsonify(estado=item['status'], designacao=STATES[item['status']])


@bp.get('/variantes')
@auth.require(Acao.CONSULTAR)
def variants():
    catalog = scope(forms.fields(request.args, SCOPE_FIELDS))
    available = bool(catalog['version'] and matches(catalog['version'], 'tipo') == [identifier('tipo-original-importada')]
                     and catalog['schedule']['campos']['semestre'])
    items = catalog['versions']['itens'] if catalog['versions'] else []
    people = authors([person for item in items for person in matches(item, 'autor')])
    return render_template('operations/variants.html', title='Variantes', catalog=catalog, available=available,
                           people=people)


@bp.get('/variantes/<ident>')
@auth.require(Acao.CONSULTAR)
def variant(ident):
    data = value('versoes', ident)
    resource = version_resource(data)
    actions = [key for key, action in (('submeter', Acao.SUBMETER_VARIANTE), ('publicar', Acao.PUBLICAR))
               if permitido(g.user, action, resource)]
    schedule = matches(data, 'horario')
    return render_template('operations/variant.html', title=label(data), variant=data, ident=ident,
                           actions=actions, schedule=schedule[0] if len(schedule) == 1 else None,
                           people=authors(matches(data, 'autor')))


@bp.post('/variantes/<ident>/preparar')
@auth.require(Acao.CONSULTAR)
def prepare_variant(ident):
    data = form({})
    version = value('versoes', ident)
    resource = version_resource(version)
    if not any(permitido(g.user, action, resource) for action in (Acao.SUBMETER_VARIANTE, Acao.PUBLICAR)):
        abort(403)
    return queue(data, 'estado_variante', version['id'])


@bp.post('/variantes/criar')
@auth.require(Acao.PROPOR)
def create_variant():
    data = form({'origem': 250, 'nome': 120})
    origin = value('versoes', data.get('origem'))
    if not version_resource(origin).historico:
        abort(400)
    return queue(data, 'criar_variante', origin['id'], nome=text(data, 'nome'))


@bp.post('/variantes/<ident>/<action>')
@auth.require(Acao.CONSULTAR)
def transition(ident, action):
    available = {'submeter': (Acao.SUBMETER_VARIANTE, 'submeter_variante'),
                 'publicar': (Acao.PUBLICAR, 'publicar_versao')}
    if action not in available:
        abort(404)
    data = form({'etag': 64})
    version = value('versoes', ident)
    permission, method = available[action]
    check(permission, version_resource(version))
    return queue(data, method, version['id'], etag=etag(data))


@bp.post('/aulas/<versao>/<aula>/editar')
@auth.require(Acao.CONSULTAR)
def edit_lesson(versao, aula):
    data = form({'etag': 64, 'sala': 250, 'inicio': 8, 'fim': 8, 'modo': 12, 'retorno': 1450}, lists={'docentes': 50})
    version = value('versoes', versao)
    mode = data.get('modo')
    if mode == 'docentes':
        check(Acao.ATRIBUIR, version_resource(version))
        if any(data.get(field) for field in ('sala', 'inicio', 'fim')):
            abort(400)
        changes = {'docentes': [identifier(v) for v in data['docentes']]}
    elif mode == 'aula':
        check(Acao.EDITAR, version_resource(version))
        if data['docentes']:
            abort(400)
        changes = {key: data[key] for key in ('inicio', 'fim') if data.get(key)}
        if data.get('sala'):
            changes['sala'] = identifier(data['sala'])
    else:
        abort(400)
    value('aulas', aula, versao=version['id'])
    direct(data, 'atualizar_aula', version['id'], identifier(aula), etag=etag(data), alteracoes=changes)
    return done('calendar.lesson', versao=versao, aula=aula, retorno=data.get('retorno') or None)


def config_page(method, pagina):
    return pager(call(method, pagina=pagina, limite=PAGE_SIZE))


def last_revision(method):
    # São apenas metadados. O serviço impõe a revisão corrente na escrita.
    for index in range(1, 101):
        data = call(method, pagina=index, limite=200)
        if not data['tem_seguinte']:
            return data['itens'][-1] if data['itens'] else None
    abort(503)


@bp.get('/regras')
@auth.require(Acao.CONSULTAR)
def rules():
    args = forms.fields(request.args, {**SCOPE_FIELDS, 'revisoes': 6, 'pagina': 6})
    history = config_page('historico_avaliacoes', forms.page(args.get('pagina')))
    configs = config_page('configuracoes', forms.page(args.get('revisoes')))
    latest = last_revision('configuracoes')
    catalogue = scope({key: args[key] for key in SCOPE_FIELDS if key in args})
    definitions = {code: values(item, 'finalidade')
                   for item in query('regras', limite=20)['itens'] for code in matches(item, 'codigo')}
    publication_names = versions_metadata(row['referencia']['versao'] for row in history['itens'])
    window = latest['configuracao'].get('mancha') if latest else None
    window_version = entities('versoes', [window['versao']]).get(window['versao']) if window else None
    return render_template('operations/rules.html', title='Regras e violações', rules=RULE_LABELS,
                           selected_config=latest, configs=configs, history=history, catalogue=catalogue, definitions=definitions,
                           can_config=permitido(g.user, Acao.CONFIGURAR), can_evaluate=permitido(g.user, Acao.AVALIAR),
                           publication_names=publication_names, window=window, window_version=window_version)


def rule_configuration(data):
    equivalences = {}
    if len(data['caracteristica']) != len(data['equivalentes']):
        abort(400)
    for requirement, alternatives in zip(data['caracteristica'], data['equivalentes'], strict=True):
        requirement = requirement.strip()
        names = [entry.strip() for entry in alternatives.split('|') if entry.strip()]
        if not requirement and not names:
            continue
        if not requirement or not names or requirement in equivalences:
            abort(400)
        equivalences[requirement] = names
    columns = [data[key] for key in ('dia', 'janela_inicio', 'janela_fim')]
    if len({len(column) for column in columns}) != 1:
        abort(400)
    weekdays = {}
    for day, start, end in zip(*columns, strict=True):
        if not start and not end:
            continue
        try:
            start, end = [time.fromisoformat(value).isoformat(timespec='seconds') for value in (start, end)]
        except ValueError:
            abort(400)
        weekdays.setdefault(day, []).append([start, end])
    window = None
    if weekdays:
        window = {'versao': identifier(data.get('mancha_versao')), 'identificador': text(data, 'mancha_nome'),
                  'dias': weekdays}
    return {'regras': {rule: data[rule] for rule in RULE_LABELS if data.get(rule)},
            'limite_duracao': integer(data, 'limite'), 'equivalencias': equivalences, 'mancha': window}


@bp.post('/regras/configurar')
@auth.require(Acao.CONFIGURAR)
def configure_rules():
    data = form({'anterior': 64, 'limite': 6, 'mancha_versao': 250, 'mancha_nome': 150,
                 **dict.fromkeys(RULE_LABELS, 12)},
                lists=dict.fromkeys(('caracteristica','equivalentes','dia','janela_inicio','janela_fim'), 50))
    config = rule_configuration(data)
    direct(data, 'registar_configuracao', config, anterior_sha256=etag(data, 'anterior', optional=True))
    return done('ops.rules')


@bp.post('/regras/avaliar')
@auth.require(Acao.AVALIAR)
def evaluate():
    data = form({'versao': 250, 'revisao': 6})
    item = value('versoes', data.get('versao'))
    revision = integer(data, 'revisao')
    resource = version_resource(item)
    if not (resource.historico or resource.estado in ('proposta', 'em-vigor', 'arquivada')):
        abort(400)
    return queue(data, 'avaliar_publicar', item['id'], revisao=revision)


@bp.get('/avaliacoes/<ident>')
@auth.require(Acao.CONSULTAR)
def assessment(ident):
    args = forms.fields(request.args, {'pagina': 6, 'regra': 3})
    run = identifier(ident)
    result = call('resultados_avaliacao', run)
    rule = args.get('regra') or None
    violations = pager(call('violacoes_avaliacao', run, pagina=forms.page(args.get('pagina')), limite=PAGE_SIZE, regra=rule))
    lessons = entities('aulas', [lesson for row in violations['itens'] for lesson in row['evidencia'].get('aulas', ())])
    return render_template('operations/assessment.html', title='Avaliação publicada', result=result,
                           violations=violations, ident=ident, rules=RULE_LABELS, rule=rule, lessons=lessons)


@bp.get('/comparacao')
@auth.require(Acao.CONSULTAR)
def comparison():
    args = forms.fields(request.args, {'pagina': 6, 'avaliacoes': 6, 'politicas': 6})
    return render_template('operations/comparison.html', title='Comparação',
                           reports=config_page('historico_qualidade', forms.page(args.get('pagina'))),
                           policies=config_page('politicas_qualidade', forms.page(args.get('politicas'))),
                           latest=last_revision('politicas_qualidade'), criteria=CRITERIOS,
                           can_config=permitido(g.user, Acao.CONFIGURAR))


@bp.get('/comparacao/avaliacoes')
@auth.require(Acao.CONSULTAR)
def publication_catalog():
    args = forms.fields(request.args, {'pesquisa': 200, 'pagina': 6})
    page = forms.page(args.get('pagina'))
    data = call('historico_avaliacoes', pagina=page, limite=PAGE_SIZE, pesquisa=args.get('pesquisa', '').strip())
    names = versions_metadata(item['referencia']['versao'] for item in data['itens'])
    results = []
    for item in data['itens']:
        meta = names.get(item['referencia']['versao'], {})
        results.append({'id': item['execucao'], 'revision': item['revisao'], 'name': meta.get('name') or 'Proposta sem designação',
                        'authors': meta.get('authors') or 'Autor sem designação', 'scope': meta.get('scope') or ''})
    return jsonify(items=results, page=page, has_next=data['tem_seguinte'])


@bp.post('/comparacao/estrutura')
@auth.require(Acao.CONSULTAR)
def structural():
    data = form({'esquerda': 250, 'direita': 250, 'pagina': 6})
    left, right = (value('versoes', data.get(key))['id'] for key in ('esquerda', 'direita'))
    return queue(data, 'comparar_variantes', left, right)


@bp.post('/comparacao/qualidade')
@auth.require(Acao.CONSULTAR)
def quality():
    data = form({'revisao': 6}, lists={'execucoes': 10})
    if len(set(data['execucoes'])) != len(data['execucoes']) or len(data['execucoes']) < 2:
        abort(400)
    return queue(data, 'comparar_qualidade', [identifier(x) for x in data['execucoes']],
                 revisao=integer(data, 'revisao'))


@bp.post('/comparacao/politica')
@auth.require(Acao.CONFIGURAR)
def policy():
    data = form({'revisao': 6, 'anterior': 64, 'modo': 20, 'minimo': 3, **dict.fromkeys(CRITERIOS, 3)})
    config = {'pesos': {key: integer(data, key, zero=True) for key in CRITERIOS},
              'modo': data.get('modo'), 'cobertura_minima_percentagem': integer(data, 'minimo')}
    direct(data, 'registar_politica_qualidade', config, revisao_esperada=integer(data, 'revisao', zero=True),
           anterior_sha256=etag(data, 'anterior', optional=True))
    return done('ops.comparison')


@bp.get('/comparacao/relatorios/<ident>')
@auth.require(Acao.CONSULTAR)
def report(ident):
    if not HEX.fullmatch(ident):
        abort(404)
    args = forms.fields(request.args, {'criterio': 80, 'pagina': 6})
    result = call('relatorio_qualidade', ident)['relatorio']
    names = versions_metadata(result['propostas'])
    selected = args.get('criterio')
    if selected and selected not in result['criterios']:
        abort(404)
    page = forms.page(args.get('pagina'))
    excluded = []
    if selected:
        for version, detail in result['criterios'][selected]['por_versao'].items():
            excluded.extend((version, node) for node in detail['ocorrencias_em_violacao_excluidas'])
    offset = (page - 1) * 20
    return render_template('operations/report.html', title='Relatório de qualidade', report=result, names=names,
                           ident=ident, criterion=selected, current_page=page, next_page=offset + 20 < len(excluded),
                           exclusions=excluded[offset:offset+20])


@bp.get('/pedidos')
@auth.require(Acao.CONSULTAR)
def requests():
    args = forms.fields(request.args, {'estado': 10, 'meus': 1, 'pagina': 6})
    status = args.get('estado') or None
    mine = args.get('meus')
    if status is not None and status not in STATES_PEDIDO or mine not in (None, '', '1'):
        abort(400)
    data = pager(call('listar_pedidos', estado=status, meus=mine == '1',
                      pagina=forms.page(args.get('pagina')), limite=PAGE_SIZE))
    items = data['itens']
    lessons = entities('aulas', [item['aula'] for item in items])
    rooms = entities('salas', [item.get(field) for item in items for field in ('sala_original','sala_pretendida','sala_aprovada')])
    people = authors([item['autor'] for item in items])
    return render_template('operations/requests.html', title='Pedidos de sala', data=data, states=STATES_PEDIDO,
                           params={'estado': status or '', 'meus': mine or ''},
                           manager=Perfil.RESPONSAVEL in g.user.perfis, lessons=lessons, room_names=rooms, people=people)


@bp.get('/pedidos/<ident>')
@auth.require(Acao.CONSULTAR)
def room_request(ident):
    args = forms.fields(request.args, {'analise': 6, 'palt': 6})
    info = call('consultar_pedido', identifier(ident))
    analyses = call('analises_pedido', info['pedido'])
    resource = Recurso(info['autor'], info['estado'])
    # Só as alternativas favoráveis da análise disponível mais recente aparecem no formulário.
    alternatives = [alternative for alternative in analyses[-1]['alternativas'] if favorable(alternative)] if analyses else []
    rooms = entities('salas', [
        *(info.get(key) for key in ('sala_original','sala_pretendida','sala_aprovada')),
        *(alt['sala'] for analysis in analyses for alt in analysis['alternativas']),
    ])
    room_names = {key: label(item) for key, item in rooms.items()}
    room_capacities = {key: ' · '.join(values(item, 'capacidade_normal')) for key, item in rooms.items()}
    lesson = entities('aulas', [info['aula']]).get(info['aula'])
    people = authors([info['autor'], *(event['autor'] for event in info['historico'])])
    index = forms.page(args.get('analise')) if args.get('analise') else len(analyses)
    if index > len(analyses):
        abort(404)
    analysis = analyses[index-1] if index else None
    page = forms.page(args.get('palt'))
    rows = []
    if analysis:
        rows = sorted(analysis['alternativas'], key=lambda row: (
            row['sala'] != analysis['recomendada'], not favorable(row), room_names.get(row['sala'], '')))
    window = rows[(page-1)*15:page*15]
    return render_template('operations/request.html', title=lesson_name(lesson) if lesson else 'Pedido de mudança de sala',
                           info=info, ident=ident, analyses=analyses, alternatives=alternatives,
                           room_names=room_names, room_capacities=room_capacities,
                           lesson=lesson, people=people, analysis=analysis, analysis_index=index, rows=window,
                           page=page, has_next=len(rows)>page*15,
                           version_names=versions_metadata([info['versao'], info.get('versao_resultante'),
                                                            *(record['versao'] for record in analyses)]),
                           can_cancel=permitido(g.user, Acao.CANCELAR, resource),
                           can_decide=permitido(g.user, Acao.DECIDIR, resource),
                           can_apply=permitido(g.user, Acao.APLICAR, resource))


@bp.post('/pedidos/submeter')
@auth.require(Acao.SUBMETER)
def submit_request():
    data = form({'versao': 250, 'aula': 250, 'motivo': 1000, 'sala': 250})
    info = direct(data, 'submeter_pedido', identifier(data.get('versao')), identifier(data.get('aula')),
                  motivo=text(data, 'motivo'), sala_pretendida=identifier(data['sala']) if data.get('sala') else None)
    return done('ops.room_request', ident=short(info['pedido']))


@bp.post('/pedidos/<ident>/<action>')
@auth.require(Acao.CONSULTAR)
def request_action(ident, action):
    available = {'cancelar': Acao.CANCELAR, 'analisar': Acao.DECIDIR,
                 'aprovar': Acao.DECIDIR, 'rejeitar': Acao.DECIDIR, 'aplicar': Acao.APLICAR}
    if action not in available:
        abort(404)
    data = form({'etag': 64, 'motivo': 1000, 'sala': 250})
    info = call('consultar_pedido', identifier(ident))
    check(available[action], Recurso(info['autor'], info['estado']))
    expected = etag(data)
    if expected != info['etag']:
        abort(409)
    if action == 'cancelar':
        direct(data, 'cancelar_pedido', info['pedido'], etag=expected, motivo=text(data, 'motivo'))
        return done('ops.room_request', ident=ident)
    if action in ('aprovar', 'rejeitar'):
        approved = action == 'aprovar'
        room = identifier(data.get('sala')) if approved else None
        if approved:
            analyses = call('analises_pedido', info['pedido'])
            if not analyses or not any(x['sala'] == room and favorable(x) for x in analyses[-1]['alternativas']):
                abort(409)
        return queue(data, 'decidir_pedido', info['pedido'], etag=expected, aprovar=approved,
                     sala=room, motivo=text(data, 'motivo'))
    return queue(data, action + '_pedido', info['pedido'], etag=expected)


@bp.post('/administracao/contas/<action>')
@auth.require(Acao.CONTAS)
def manage_accounts(action):
    if action not in ('criar', 'perfis', 'estado', 'repor'):
        abort(404)
    fields = {'utilizador': 64, **({'password': 256} if action in ('criar', 'repor') else {}),
              **({'estado': 7} if action == 'estado' else {})}
    data = form(fields, lists={'perfis': 3} if action in ('criar', 'perfis') else None)
    if not jobs().consume(session_key(), data['nonce']):
        abort(409)
    if action in ('criar', 'perfis') and (not data['perfis'] or set(data['perfis']) - {p.value for p in Perfil}):
        abort(400)
    accounts, name = auth.contas(), text(data, 'utilizador')
    try:
        if action == 'criar':
            accounts.criar(g.auth_token, name, data.get('password', ''), data['perfis'])
        elif action == 'repor':
            accounts.atualizar(g.auth_token, name, password=data.get('password', ''))
        elif action == 'perfis':
            accounts.atualizar(g.auth_token, name, perfis=data['perfis'])
        else:
            if data.get('estado') not in ('ativo', 'inativo'):
                abort(400)
            accounts.atualizar(g.auth_token, name, ativo=data['estado'] == 'ativo')
    except ConflitoConta as exc:
        abort(404 if 'inexistente' in str(exc) else 409)
    except ValueError:
        abort(400)
    return done('web.accounts')
