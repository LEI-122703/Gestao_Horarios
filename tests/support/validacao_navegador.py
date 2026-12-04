"""Cenários Chromium da Fase 10 em datasets descartáveis da campanha."""
import argparse
from collections import defaultdict
from contextlib import contextmanager
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from threading import Thread
from time import perf_counter, sleep
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import WSGIRequestHandler, make_server

from .execucao_auditoria import json_write, peak_memory, require
from scripts.cliente_fuseki import FusekiError
from scripts.criterios_qualidade import CRITERIOS
from scripts.motor_regras import load_catalog
from scripts.permissoes import Perfil
from scripts.servicos_decisao_pedidos import favorable, query_rows, room_pattern
from scripts.servicos_variantes import snapshot
from .auditoria_pedidos import candidate
from web import create_app
from web.__main__ import run_worker
from web.environment import Environment, PARTITIONS, S2, initialize
from web.presentation import short
from web.transport import OperationalStore


class Quiet(WSGIRequestHandler):
    def log(self, *args, **kwargs):
        pass


class MeasuredStore(OperationalStore):
    def __init__(self, dataset):
        super().__init__(dataset)
        self.stats = defaultdict(lambda: {'pedidos': 0, 'bytes': 0, 'maior_bytes': 0, 'segundos': 0})
        self.offline = False

    @contextmanager
    def _send(self, path, *, data=None, method='POST', headers=None):
        require(urlsplit(self._endpoint).port == 3031, 'Transporte web fora do servidor de ensaio.')
        if self.offline:
            raise FusekiError('Indisponibilidade controlada na prova do estado visual.')
        key = method + ' ' + path.split('?')[0]
        stats = self.stats[key]
        size = len(data) if isinstance(data, bytes) else int((headers or {}).get('Content-Length', 0))
        stats['pedidos'] += 1
        stats['bytes'] += size
        stats['maior_bytes'] = max(stats['maior_bytes'], size)
        start = perf_counter()
        try:
            with super()._send(path, data=data, method=method, headers=headers) as response:
                yield response
        finally:
            stats['segundos'] += perf_counter()-start


def check_sizes(page):
    for width in (1440, 820, 390):
        page.set_viewport_size({'width':width, 'height':1000})
        require(page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),
                f'Deslocamento horizontal global ({width}px) em {urlsplit(page.url).path}.')
    page.set_viewport_size({'width':1440, 'height':1000})


class BrowserRun:
    def __init__(self, root, scope, server, accounts, app, password, source, worker, browser):
        self.root, self.scope = root, scope
        self.origin = f'http://127.0.0.1:{server.server_port}'
        self.accounts, self.app, self.password, self.browser = accounts, app, password, browser
        self.source, self.worker = source, worker
        self.service = app.extensions['ads_operational']
        self.jobs = app.extensions['ads_jobs']
        self.errors = []
        self.shots = root / 'capturas' / scope
        self.shots.mkdir(parents=True, exist_ok=False)
        self.result = {'ambito': scope, 'chromium': browser.version, 'verificacoes': [], 'tempo_paginas_s': {},
                       'tempo_tarefas_s': {}, 'resolucoes': [1440, 820, 390]}

    def checked(self, *labels):
        self.result['verificacoes'].extend(labels)
        print('Confirmado no Chromium: ' + '; '.join(labels), flush=True)

    def page(self, name):
        context = self.browser.new_context(viewport={'width':1440, 'height':1000})
        page = context.new_page()
        page.set_default_timeout(10000)
        page.on('pageerror', lambda error: self.errors.append(type(error).__name__))
        page.on('dialog', lambda dialog: dialog.accept())
        self.visit(page, '/entrar', 'login' if name == 'ensaio-autor' else None)
        if name == 'ensaio-autor':
            page.get_by_label('Utilizador', exact=True).fill(name)
            page.get_by_label('Palavra-passe').fill('palavra-passe-invalida-de-ensaio')
            self.click(page, page.get_by_role('button', name='Entrar'), 401)
            expect(page.get_by_text('Utilizador ou palavra-passe inválidos.')).to_be_visible()
            self.checked('Login inválido')
        page.get_by_label('Utilizador', exact=True).fill(name)
        page.get_by_label('Palavra-passe').fill(self.password)
        self.click(page, page.get_by_role('button', name='Entrar'))
        expect(page.locator('.topbar .environment')).to_contain_text('Operacional')
        self.checked('Login válido ' + name)
        return page

    def capture(self, page, label):
        check_sizes(page)
        page.screenshot(path=self.shots / (label+'.png'))

    def visit(self, page, path, capture=None, status=200):
        start = perf_counter()
        response = page.goto(self.origin+path, wait_until='domcontentloaded')
        require(response.status == status, f'HTTP {response.status} em {path}; esperado {status}.')
        if capture:
            self.result['tempo_paginas_s'][capture] = round(perf_counter()-start, 4)
            self.capture(page, capture)
        return response

    @staticmethod
    def click(page, locator, status=200):
        with page.expect_navigation(wait_until='domcontentloaded') as navigation:
            locator.click()
        response = navigation.value
        require(response.status == status, f'HTTP {response.status}; esperado {status}.')
        return response

    def form(self, page, path, inputs, *, nonce=None, csrf=True, status=200):
        # Posts de validação e campos de pickers. A navegação realiza o post e segue o redirecionamento real.
        token = page.locator('input[name=csrf]').first.input_value() if csrf else None
        values = {**inputs, 'nonce': nonce or secrets.token_hex(16)}
        if token is not None:
            values['csrf'] = token
        with page.expect_navigation(wait_until='domcontentloaded') as navigation:
            page.evaluate("""([path, values]) => {
                const form = document.createElement('form');
                form.method = 'post'; form.action = path;
                for (const [name, raw] of Object.entries(values)) {
                    for (const value of (Array.isArray(raw) ? raw : [raw])) {
                        const field = document.createElement('input');
                        field.type = 'hidden'; field.name = name; field.value = value;
                        form.append(field);
                    }
                }
                document.body.append(form); form.submit();
            }""", [path, values])
        response = navigation.value
        require(response.status == status, f'HTTP {response.status} em {path}; esperado {status}.')
        return urlsplit(response.url).path

    def await_task(self, page, token, operation, label=None):
        start = perf_counter()
        ident = urlsplit(page.url).path.rsplit('/',1)[-1]
        actor = self.accounts.principal(token).pessoa
        while True:
            row = self.jobs.get(actor, ident)
            require(row is not None, f'Tarefa {operation} em falta.')
            if row['status'] not in ('pendente','execucao'):
                break
            require(self.worker.poll() is None and perf_counter()-start < 240, 'Trabalhador indisponível.')
            sleep(.25)
        require(row['status'] == 'concluida', f"Tarefa {operation}: {row['status']}. {row['message']}")
        self.result['tempo_tarefas_s'][operation] = round(perf_counter()-start, 4)
        self.visit(page, '/tarefas/'+ident, label)
        expect(page.locator('[data-job-label]')).to_have_text('Concluída')
        self.checked(operation)
        return row['result']

    def read_schedule(self, page):
        self.visit(page, '/visao-geral', 'dashboard')
        self.visit(page, '/horarios?vista=semana', 'calendario')
        self.visit(page, '/horarios?vista=lista', 'horarios')
        rows = page.locator('.lessons tbody tr')
        expect(rows).to_have_count(20)
        initial = rows.all_text_contents()
        self.click(page, page.locator('.lessons nav a').last)
        expect(rows).to_have_count(20 if self.scope == 's1' else 13)
        require(initial != rows.all_text_contents(), 'Paginação devolveu os mesmos resultados.')
        self.click(page, rows.first.get_by_role('link', name='Ver aula'))
        self.capture(page, 'aula')
        self.click(page, page.get_by_role('link', name='Voltar ao horário'))
        expect(rows).to_have_count(20 if self.scope == 's1' else 13)
        page.get_by_label('Pesquisar aulas').fill('sem-resultados-fase-10-abcdef')
        self.click(page, page.get_by_role('button', name='Filtrar'))
        expect(page.get_by_text('Nenhuma aula encontrada')).to_be_visible()
        self.capture(page, 'vazio')
        self.checked('Calendário', 'Versão e semestre carregados', 'Paginação', 'Pesquisa e filtros',
                     'Detalhe e retorno paginado', 'Estado vazio')
        if self.scope == 's1':
            self.visit(page, '/horarios?vista=semana&semana=2022-10-10')
            expect(page.get_by_text(re.compile('Semana incompleta.*200 aulas'))).to_be_visible()
            self.capture(page, 'semana-densa')
            self.checked('Semana densa, limite explícito')

    def run_s2(self, author, peer, manager, admin, ta, tb, tm):
        self.read_schedule(author)
        self.visit(author, '/administracao/contas', status=403)
        self.visit(admin, '/horarios', status=403)
        self.visit(admin, '/administracao/contas', 'administracao')
        admin.locator('#nova-conta').fill('ensaio-extra')
        admin.locator('#nova-password').fill(self.password)
        admin.locator('form[action$="/criar"] input[value="utilizador"]').check()
        self.click(admin, admin.get_by_role('button', name='Criar conta'))
        expect(admin.get_by_role('rowheader', name='ensaio-extra', exact=True)).to_be_visible()
        self.checked('Três perfis', 'Criação de conta pelo administrador', 'Administração recusada ao autor')

        def variant(page, token, name):
            self.visit(page, '/variantes')
            self.form(page, '/variantes/criar', {'origem':str(S2), 'nome':name})
            return self.await_task(page, token, 'Criar '+name)['versao']

        first = variant(author, ta, 'Proposta Alfa')
        second = variant(peer, tb, 'Proposta Beta')
        source = self.source
        svc = self.service
        expected = candidate(snapshot(source, S2), query_rows(source, room_pattern()), load_catalog(svc._avaliacoes.catalog))
        original_path = f"/aulas/{short(S2)}/{short(expected['aula_original'])}"
        self.visit(author, original_path)
        self.form(author, original_path+'/editar', {'modo':'aula','etag':'0'*64,'inicio':'08:55'}, status=403)
        draft = svc.consultar(tb, 'aulas', filtros={'versao':second}, limite=40)['itens']
        target = next(item for item in draft if item['campos']['ocorrencia'][0]['valor'] != expected['ocorrencia']
                      and item['campos']['inicio'] and item['campos']['fim'])
        detail = f"/aulas/{short(second)}/{short(target['id'])}"
        self.visit(peer, detail, 'edicao')
        stale = peer.locator('input[name=etag]').first.input_value()
        peer.locator('#inicio-edicao').fill('08:55:00')
        peer.locator('#fim-edicao').fill('09:35:00')
        self.click(peer, peer.get_by_role('button', name='Guardar alterações'))
        expect(peer.get_by_text('Operação concluída.')).to_be_visible()
        self.form(peer, detail+'/editar', {'modo':'aula','etag':stale,'inicio':'09:05:00','fim':'09:45:00'},
                  status=409)
        self.capture(peer, 'conflito')
        self.visit(author, detail)
        self.form(author, detail+'/editar', {'modo':'aula','etag':'0'*64,'inicio':'09:10'}, status=403)
        self.visit(manager, detail)
        teacher = svc.consultar(tm, 'docentes', limite=1)['itens'][0]['id']
        assign = manager.locator('form').filter(has=manager.get_by_role('button', name='Guardar atribuições'))
        etag = assign.locator('input[name=etag]').input_value()
        self.form(manager, detail+'/editar', {'modo':'docentes', 'etag':etag, 'docentes':[teacher]})
        after = svc.consultar(tm, 'aulas', filtros={'versao':second,'id':target['id']}, limite=1)['itens'][0]
        require([item['valor'] for item in after['campos']['docentes_atribuidos']] == [teacher],
                'Docente atribuído não recuperado por leitura.')
        self.checked('Edição em rascunho', 'Recusa no original e no rascunho de outra conta', 'ETag desatualizado',
                     'Atribuição explícita de docente')
        self.visit(author, '/comparacao')
        self.form(author, '/comparacao/estrutura', {'esquerda':first,'direita':second})
        task_path = urlsplit(author.url).path
        diff = self.await_task(author, ta, 'Comparação estrutural', 'comparacao-estrutural')
        require(diff['alteradas'] == 1 and diff['iguais'] == 32, 'Diferenças estruturais divergentes.')
        self.visit(peer, task_path, status=404)
        self.checked('Isolamento de tarefas por autor')

        for page, token, version in ((author, ta, first), (peer, tb, second)):
            self.visit(page, '/variantes/'+short(version), 'variantes' if version == first else None)
            self.click(page, page.get_by_role('button', name='Submeter proposta'))
            self.await_task(page, token, 'Submeter '+short(version))

        self.visit(manager, '/regras', 'regras')
        config = {'R01':'obrigatoria', 'R02':'obrigatoria', 'R05':'obrigatoria', 'R07':'obrigatoria', 'limite':'180'}
        self.form(manager, '/regras/configurar', config)
        runs = []
        for label, item in (('Alfa', first), ('Beta', second)):
            self.visit(manager, '/regras')
            self.form(manager, '/regras/avaliar', {'versao':item,'revisao':'1'})
            runs.append(self.await_task(manager, tm, 'Avaliar '+label)['execucao'])
        self.visit(manager, '/regras')
        self.form(manager, '/regras/avaliar', {'versao':first,'revisao':'1'})
        require(self.await_task(manager, tm, 'Confirmar avaliação reutilizável')['execucao'] == runs[0],
                'Foi substituída uma avaliação compatível.')
        self.visit(manager, '/avaliacoes/'+short(runs[0]), 'violacoes')
        expect(manager.get_by_role('heading', name='Resultados por regra')).to_be_visible()
        configs = svc.configuracoes(tm)['itens']
        self.visit(manager, '/regras')
        self.form(manager, '/regras/configurar', {**config,'anterior':configs[0]['sha256'],'limite':'240'})
        revisions = svc.configuracoes(tm)['itens']
        require(revisions[0]['sha256'] == configs[0]['sha256'] and
                [row['configuracao']['limite_duracao'] for row in revisions] == [180,240],
                'Alteração de configuração com perda de revisão.')
        self.checked('Configuração de regras e revisões 180/240', 'Publicação de avaliações e apresentação de violações')

        self.visit(manager, '/comparacao')
        self.form(manager, '/comparacao/politica', {'revisao':'0','modo':'intersecao-comum','minimo':'20',
                  **{key: '10' if key == 'aulas-sobrelotadas' else '0' for key in CRITERIOS}})
        self.visit(author, '/comparacao', 'comparacao')
        for label in ('Alfa','Beta'):
            author.get_by_role('checkbox', name=re.compile('Proposta '+label)).check()
        expect(author.get_by_text('2 de 10 selecionadas.')).to_be_visible()
        self.click(author, author.get_by_role('button', name='Comparar qualidade'))
        report_id = self.await_task(author, ta, 'Comparação de qualidade')['id']
        self.visit(author, '/comparacao/relatorios/'+report_id, 'qualidade')
        report = svc.relatorio_qualidade(ta, report_id)['relatorio']
        require(report['comparavel'] and len(report['classificacao']) == 2, 'Relatório de qualidade incompleto.')
        self.result['qualidade'] = {'cobertura': report['criterios']['aulas-sobrelotadas']['cobertura_comum']}

        self.visit(manager, '/variantes/'+short(first))
        fields = manager.locator('form[action$="/publicar"]')
        self.click(manager, fields.get_by_role('button'))
        self.await_task(manager, tm, 'Publicar versão')
        lessons = svc.consultar(ta, 'aulas', filtros={'versao':first}, limite=40)['itens']
        chosen = next(row['id'] for row in lessons if row['campos']['ocorrencia'][0]['valor']==expected['ocorrencia'])
        path = f'/aulas/{short(first)}/{short(chosen)}'
        self.visit(author, path)
        motif = 'Pedido de ensaio <strong>texto literal</strong>'
        inputs = {'versao':first,'aula':chosen,'sala':expected['sala_teste'],'motivo':motif}
        nonce = secrets.token_hex(16)
        self.form(author, '/pedidos/submeter', inputs, csrf=False, status=400)
        self.visit(author, path)
        request = self.form(author, '/pedidos/submeter', inputs, nonce=nonce)
        expect(author.get_by_text(motif, exact=True)).to_be_visible()
        require(author.get_by_text('texto literal', exact=True).count() == 0, 'Marcação não escapada.')
        self.visit(author, path)
        self.form(author, '/pedidos/submeter', inputs, nonce=nonce, status=409)
        self.visit(author, request)
        etag = author.locator('input[name=etag]').first.input_value()
        self.form(author, request+'/analisar', {'etag':etag}, status=403)
        self.visit(manager, request)
        self.click(manager, manager.get_by_role('button',name='Analisar alternativas'))
        pid = self.await_task(manager, tm, 'Analisar alternativas')['pedido']
        self.visit(manager, request, 'analisar-pedido')
        analysis = svc.analises_pedido(tm, pid)[-1]
        require(any(row['sala'] == expected['sala_teste'] and favorable(row) for row in analysis['alternativas']),
                'Alternativa esperada ausente.')
        manager.locator('#sala-aprovar').select_option(value=expected['sala_teste'])
        manager.locator('#motivo-aprovar').fill('Três verificações conformes')
        self.click(manager, manager.get_by_role('button', name='Aprovar sala'))
        self.await_task(manager, tm, 'Aprovar sala')
        self.visit(manager, request)
        self.click(manager, manager.get_by_role('button', name='Aplicar decisão'))
        self.await_task(manager, tm, 'Aplicar decisão')
        self.visit(manager, request, 'pedido-aplicado')
        self.visit(manager, '/tarefas', 'tarefas')
        details = svc.consultar_pedido(ta, pid)
        delta = svc.comparar_variantes(ta, first, details['versao_resultante'], limite=1)
        require(details['estado']=='aplicado' and len(details['historico'])==4 and
                delta['alteradas']==1 and delta['iguais']==32, 'Aplicação do pedido divergente.')
        self.checked('CSRF', 'Escape no motivo do pedido', 'Submissão duplicada', 'Recusa de análise pelo autor',
                     'Submissão, análise, aprovação e aplicação do pedido')
        self.source.offline = True
        try:
            self.visit(manager, '/visao-geral', 'indisponivel', 503)
        finally:
            self.source.offline = False
        self.visit(manager, '/tarefas/identificador-invalido', 'erro', 404)
        # Cria a condição visual por uma intenção fixture, sem mutar RDF.
        actor = self.accounts.principal(tm).pessoa
        with self.jobs.mutation():
            incident = self.jobs.begin_direct(actor, bytes(32), secrets.token_hex(16), 'atualizar_aula', (first,))
        self.visit(manager, '/tarefas/'+incident, 'incerta')
        expect(manager.locator('[data-job-label]')).to_have_text('Resultado não confirmado')
        self.jobs.reconcile(incident)
        self.checked('Estado indisponível (falha de transporte injetada)', 'Identificador inválido',
                     'Estado incerto (intenção fixture) e reconciliação sem repetição')


def launch(args):
    scope, root = args.ambito, args.saida
    directory = root / ('estado-web-'+scope)
    env = Environment(args.dataset, directory)
    seed_start = perf_counter()
    triples = initialize(env, scope)
    seed_time = perf_counter()-seed_start
    source = MeasuredStore(env.dataset)
    app = create_app({'LOGIN_LIMIT':20}, operational=env, source=source)
    accounts = env.contas()
    password = secrets.token_urlsafe(27)
    accounts.bootstrap('ensaio-admin', password)
    admin = accounts.login('ensaio-admin', password)
    for name, role in (('ensaio-autor',Perfil.UTILIZADOR),('ensaio-par',Perfil.UTILIZADOR),
                       ('ensaio-gestor',Perfil.RESPONSAVEL)):
        accounts.criar(admin,name,password,[role])
    accounts.logout(admin)
    server = make_server('127.0.0.1',0,app,request_handler=Quiet,threaded=True)
    thread = Thread(target=server.serve_forever,daemon=True)
    thread.start()
    worker = None
    try:
        with (root / f'interface-{scope}-worker.log').open('wb') as log:
            if scope == 's2':
                worker = subprocess.Popen([sys.executable,'-B','-m','tests.support.validacao_navegador','--worker',
                                           '--dataset',env.dataset,'--saida',str(directory)],
                                           stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                try:
                    case = BrowserRun(root,scope,server,accounts,app,password,source,worker,browser)
                    author = case.page('ensaio-autor')
                    if scope == 's1':
                        case.read_schedule(author)
                    else:
                        names = ('ensaio-autor','ensaio-par','ensaio-gestor')
                        tokens = [accounts.login(name,password) for name in names]
                        case.run_s2(author,case.page(names[1]),case.page(names[2]),case.page('ensaio-admin'),*tokens)
                    case.click(author, author.get_by_role('button',name='Terminar sessão'))
                    expect(author.get_by_role('button', name='Entrar')).to_be_visible()
                    case.checked('Logout')
                    require(not case.errors, f'Erros JS inesperados: {case.errors}')
                    case.result.update(carga_triplos=triples, tempo_carga_s=seed_time,
                                       aulas_originais=PARTITIONS[scope][1], transportes_web=dict(source.stats),
                                       pico_memoria_worker_bytes=peak_memory(worker) if worker else None)
                    evidence = root / ('navegador-'+scope)
                    evidence.mkdir()
                    json_write(evidence/'resultado.json',case.result)
                finally:
                    browser.close()
    except Exception as error:
        # Os diagnósticos de seletores do Chromium podem incluir o valor de um campo.
        raise RuntimeError(str(error).replace(password, '[credencial omitida]')) from None
    finally:
        try:
            if worker and worker.poll() is None:
                (directory/'encerrar-trabalhador').touch()
                # Deixar terminar uma operação já reclamada, sem submeter uma segunda.
                worker.wait(630)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight',action='store_true')
    parser.add_argument('--worker',action='store_true')
    parser.add_argument('--ambito',choices=('s1','s2'))
    parser.add_argument('--dataset')
    parser.add_argument('--saida',type=Path)
    args = parser.parse_args()
    if args.preflight:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.set_content('<title>ADS preflight</title>')
            require(page.title() == 'ADS preflight', 'Chromium não operacional.')
            print('Chromium '+browser.version)
            browser.close()
    elif args.worker:
        env = Environment(args.dataset,args.saida)
        run_worker(create_app(operational=env),env,stop_requested=(env.directory/'encerrar-trabalhador').is_file)
    else:
        require(args.ambito and args.saida and args.dataset in ('ads-operacional-fase10s1','ads-operacional-fase10s2'),
                'É obrigatório um ambiente de navegador dedicado à campanha.')
        launch(args)


if __name__ == '__main__':
    main()
