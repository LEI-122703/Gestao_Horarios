from datetime import date
from email.message import Message
from io import BytesIO
from pathlib import Path
import re
import secrets
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import urlsplit
from unittest.mock import Mock

from rdflib import Literal, RDF, XSD

from scripts.autenticacao import Contas
from scripts.criterios_qualidade import CRITERIOS
from scripts.permissoes import Perfil
from scripts.preparacao_variantes import Stage
from scripts.publicar_avaliacoes_fuseki import GRAPH_PREFIX
from scripts.servicos_atualizacao import ConflitoAtualizacao, EscritaIncerta
from tests.test_interface_web import A, B, H, V, V2, ADS, RecordingSource, demo_dataset
from web import create_app
from web.calendar import slots
from web.environment import Environment
from web.transport import OperationalStore


class MockHTTP:
    def __init__(self):
        self.calls = []
        self.graph = '<urn:s> <urn:p> <urn:o> .\n'

    def open(self, request, timeout):
        self.calls.append((request.full_url, request.get_method(), request.get_header('Content-type'),
                           request.data if isinstance(request.data, bytes) else None))
        mode = request.get_header('Accept')
        if mode == 'application/n-triples':
            response = BytesIO(self.graph.encode())
        elif mode == 'application/sparql-results+json':
            query = request.data.decode()
            response = BytesIO(b'{"boolean":false}' if query.startswith('ASK')
                               else b'{"head":{"vars":["x"]},"results":{"bindings":[]}}')
        else:
            response = BytesIO()
        response.headers = Message()
        response.headers['Content-Type'] = mode or 'text/plain'
        return response


class TransportTests(unittest.TestCase):
    def test_all_transports_share_only_operational_endpoint(self):
        store = OperationalStore('ads-operacional-teste')
        mock = MockHTTP()
        store.opener = mock
        store.select('SELECT ?x WHERE { VALUES ?x { 1 } }')
        store.ask('ASK { ?s ?p ?o }')
        rows = store.construct_triples('CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }')
        store.update('INSERT DATA { <urn:s> <urn:p> <urn:o> }')
        with TemporaryDirectory() as work:
            path = Path(work) / 'grafo.nt'
            path.write_text(mock.graph, encoding='utf-8')
            name = GRAPH_PREFIX + 'a' * 32
            store.upload(name, path)
            self.assertEqual(store.fingerprint(name)['triplos'], 1)
            preparation = Stage(store)
            preparation.add(rows)
            preparation.clean()
        self.assertTrue(all(urlsplit(url).port == 3031 and
                            urlsplit(url).path.startswith('/ads-operacional-teste/')
                            for url, *_ in mock.calls))
        self.assertEqual(sum(method == 'GET' for _, method, *_ in mock.calls), 2)
        self.assertTrue(any(body and b'DROP GRAPH' in body for *_, body in mock.calls))
        self.assertTrue(any(url.endswith('/query') and expected == 'application/sparql-query'
                            for url, _, expected, _ in mock.calls))
        with self.assertRaises(ValueError):
            OperationalStore('ads')
        with self.assertRaises(ValueError):
            OperationalStore('http://127.0.0.1:3030/ads')

    def test_refuses_seed_when_not_empty(self):
        store = OperationalStore('ads-operacional-teste')
        store.ask = lambda _query: True
        with self.assertRaises(ValueError):
            store.seed_empty(Path('does-not-exist'))


def csrf(html):
    return re.search(r'name="csrf" value="([^"]+)"', html)[1]


class WebOperationalTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        self.password = secrets.token_urlsafe(24)
        self.contas = Contas(folder / 'contas.sqlite3')
        self.admin_id = self.contas.bootstrap('admin_local', self.password)
        admin = self.contas.login('admin_local', self.password)
        self.user_id = self.contas.criar(admin, 'utente', self.password, [Perfil.UTILIZADOR])
        self.contas.criar(admin, 'gestor', self.password, [Perfil.RESPONSAVEL])
        self.contas.criar(admin, 'outro', self.password, [Perfil.UTILIZADOR])
        self.contas.logout(admin)
        self.graph = demo_dataset()
        self.app = create_app({'SECRET_KEY': secrets.token_bytes(32), 'TESTING': True}, contas=self.contas,
                              source=RecordingSource(self.graph), operational=Environment('ads-operacional-teste', folder))
        self.backend = self.app.extensions['ads_operational']
        self.jobs = self.app.extensions['ads_jobs']
        self.sessions = self.app.extensions['ads_sessions']

    def client(self, name='utente'):
        browser = self.app.test_client()
        token = csrf(browser.get('/entrar').get_data(as_text=True))
        login = browser.post('/entrar', data={'csrf': token, 'utilizador': name, 'password': self.password})
        self.assertEqual(login.status_code, 303)
        return browser

    def post(self, client, path, *, nonce=None, page='/horarios?vista=lista', **values):
        token = csrf(client.get(page).get_data(as_text=True))
        return client.post(path, data={'csrf': token, 'nonce': nonce or secrets.token_hex(16), **values})

    def job(self, client, response):
        self.assertEqual(response.status_code, 303)
        ident = response.location.rsplit('/', 1)[-1]
        self.assertTrue(self.jobs.run_one(self.sessions, self.contas, self.backend))
        return ident, client.get(response.location).get_data(as_text=True)

    def test_variant_transition_preparation_is_async_and_preserves_etag(self):
        graph = self.graph.default_graph
        graph.add((V2, ADS.criadaPor, ADS[self.user_id.split('#')[-1]]))
        graph.add((V2, ADS.estadoVersao, ADS['estado-rascunho']))
        client, other = self.client(), self.client('outro')
        self.app.extensions['ads_details'].estado_variante = Mock(side_effect=AssertionError('Captura no GET'))
        self.backend.estado_variante = Mock(return_value={'versao':str(V2), 'autor':self.user_id,
            'estado':'rascunho','aulas':25849,'etag':'a'*64})
        self.backend.submeter_variante = Mock(return_value={'versao':str(V2)})
        page = client.get('/variantes/v2')
        self.assertEqual(page.status_code, 200)
        self.assertIn('Preparar submissão', page.get_data(as_text=True))
        self.backend.estado_variante.assert_not_called()
        denied = self.post(other, '/variantes/v2/preparar')
        self.assertEqual(denied.status_code, 403)
        response = self.post(client, '/variantes/v2/preparar', page='/variantes/v2')
        self.backend.estado_variante.assert_not_called()
        ident, html = self.job(client,response)
        self.assertIn('Submeter proposta',html)
        self.assertIn('value="'+'a'*64+'"',html)
        self.assertEqual(other.get('/tarefas/'+ident).status_code,404)
        self.backend.submeter_variante.assert_not_called()
        submit = self.post(client,'/variantes/v2/submeter',page='/tarefas/'+ident,etag='a'*64)
        self.job(client,submit)
        self.backend.submeter_variante.assert_called_once()
        self.assertEqual(self.backend.submeter_variante.call_args.kwargs,{'etag':'a'*64})

    def test_failed_variant_preparation_does_not_block_mutations(self):
        graph = self.graph.default_graph
        graph.add((V2, ADS.criadaPor, ADS[self.user_id.split('#')[-1]]))
        graph.add((V2, ADS.estadoVersao, ADS['estado-rascunho']))
        client = self.client()
        self.backend.estado_variante = Mock(side_effect=RuntimeError('Falha simulada'))
        response = self.post(client,'/variantes/v2/preparar')
        _, html = self.job(client,response)
        self.assertNotIn('Submeter proposta',html)
        self.assertFalse(self.jobs.blocked())

    def test_calendar_names_and_incomplete_details(self):
        graph = self.graph.default_graph
        for node in (A, B):
            for predicate, value in ((ADS.horaInicio, '09:00:00'), (ADS.horaFim, '10:00:00')):
                graph.set((node, predicate, Literal(value, datatype=XSD.time)))
            graph.set((node, ADS.dataAula, Literal('2022-10-10', datatype=XSD.date)))
        client = self.client()
        page = client.get('/horarios?vista=semana')
        self.assertEqual(page.status_code, 200)
        self.assertIn('10/10/2022', page.get_data(as_text=True))
        self.assertIn('Sobreposição temporal', page.get_data(as_text=True))
        self.assertIn('sem data confirmada', page.get_data(as_text=True))
        self.assertEqual(client.get('/catalogo/ucs?pesquisa=Álgebra').json['items'][0]['name'], 'Álgebra')
        self.assertEqual(client.get('/aulas/v/a').status_code, 200)
        self.assertEqual(client.get('/aulas/v2/a').status_code, 404)

    def test_calendar_detects_truncation(self):
        graph = self.graph.default_graph
        for i in range(201):
            node = ADS[f'semana-teste-{i:03d}']
            graph.add((node, RDF.type, ADS.Aula))
            graph.add((node, ADS.pertenceAVersao, V))
            graph.add((node, ADS.dataAula, Literal('2022-10-10', datatype=XSD.date)))
        client = self.client()
        self.assertIn('Semana incompleta', client.get('/horarios?vista=semana').get_data(as_text=True))

    def test_queue_is_idempotent_and_visible_only_to_owner(self):
        client, other = self.client(), self.client('outro')
        nonce = secrets.token_hex(16)
        calls = []
        self.backend.criar_variante = lambda *args, **kwargs: calls.append(kwargs) or {'versao': str(V2)}
        first = self.post(client, '/variantes/criar', nonce=nonce, origem=str(V), nome='Uma variante')
        repeat = self.post(client, '/variantes/criar', nonce=nonce, origem=str(V), nome='Outra variante')
        self.assertEqual(first.location, repeat.location)
        ident, html = self.job(client, first)
        self.assertIn('Concluída', html)
        self.assertFalse(self.jobs.run_one(self.sessions, self.contas, self.backend))
        self.assertEqual(calls, [{'nome': 'Uma variante'}])
        self.assertEqual(other.get('/tarefas/' + ident).status_code, 404)

    def test_worker_rechecks_revocation_and_uncertain_never_retries(self):
        client = self.client()
        self.backend.criar_variante = lambda *args, **kwargs: self.fail('Execução após revogação')
        response = self.post(client, '/variantes/criar', origem=str(V), nome='Não executar')
        admin = self.contas.login('admin_local', self.password)
        self.contas.atualizar(admin, 'utente', perfis=[Perfil.UTILIZADOR])
        self.jobs.run_one(self.sessions, self.contas, self.backend)
        task = self.jobs.get(self.user_id, response.location.rsplit('/', 1)[-1])
        self.assertEqual((task['status'], task['code']), ('falhou', 403))

        client = self.client()
        def uncertain(*args, **kwargs):
            raise EscritaIncerta('detalhe privado')
        self.backend.criar_variante = uncertain
        response = self.post(client, '/variantes/criar', origem=str(V), nome='Não repetir')
        _, html = self.job(client, response)
        self.assertIn('Resultado não confirmado', html)
        self.assertNotIn('detalhe privado', html)
        self.assertFalse(self.jobs.run_one(self.sessions, self.contas, self.backend))

    def test_stale_edit_and_context_authorization(self):
        client, other = self.client(), self.client('outro')
        graph = self.graph.default_graph
        graph.add((V2, ADS.criadaPor, ADS[self.user_id.split('#')[-1]]))
        graph.add((V2, ADS.estadoVersao, ADS['estado-rascunho']))
        lesson = str(ADS.d).split('#')[-1]
        def conflict(*_args, **_kwargs):
            raise ConflitoAtualizacao('ETag desatualizado.')
        self.backend.atualizar_aula = conflict
        params = dict(modo='aula', inicio='09:00', fim='10:00', etag='a' * 64)
        self.assertEqual(self.post(other, f'/aulas/v2/{lesson}/editar', **params).status_code, 403)
        self.assertEqual(self.post(client, f'/aulas/v2/{lesson}/editar', **params).status_code, 409)
        self.assertEqual(self.post(client, '/aulas/v/a/editar', **params).status_code, 403)

    def test_admin_forms_no_default_academic_permission_and_no_csrf_bypass(self):
        admin = self.client('admin_local')
        self.assertEqual(admin.get('/horarios').status_code, 403)
        self.assertEqual(admin.post('/administracao/contas/criar', data={}).status_code, 400)
        page = '/administracao/contas'
        password = secrets.token_urlsafe(24)
        response = self.post(admin, page + '/criar', page=page, utilizador='nova_conta', password=password,
                             perfis=['utilizador','responsavel_horarios'])
        self.assertEqual(response.status_code, 303)
        self.assertNotIn(password, admin.get(page).get_data(as_text=True))
        self.assertEqual(self.post(admin, page + '/estado', page=page, utilizador='admin_local', estado='inativo').status_code, 409)
        self.assertEqual(self.post(admin, page + '/perfis', page=page, utilizador='nova_conta', perfis=['utilizador']).status_code, 303)
        self.assertEqual(self.post(admin, page + '/repor', page=page, utilizador='nova_conta', password=password).status_code, 303)
        self.assertEqual(self.post(admin, page + '/estado', page=page, utilizador='nova_conta', estado='inativo').status_code, 303)

    def test_history_mode_does_not_mount_write_operations(self):
        app = create_app({'SECRET_KEY': secrets.token_bytes(32), 'WEB_SESSIONS': self.contas.path.parent / 'historico.sqlite3'},
                         contas=self.contas, source=RecordingSource(self.graph))
        self.assertNotIn('ads_operational', app.extensions)
        self.assertEqual({rule.rule for rule in app.url_map.iter_rules() if 'POST' in rule.methods}, {'/entrar','/sair'})

    def test_revision_and_quality_forms_delegate_without_client_calculation(self):
        manager = self.client('gestor')
        self.backend.registar_configuracao = Mock(return_value={'revisao': 1})
        self.backend.registar_politica_qualidade = Mock(return_value={'revisao': 1})
        self.backend.comparar_qualidade = Mock(return_value={'id': 'e'*32})
        self.assertEqual(self.post(manager, '/regras/configurar', R01='obrigatoria', limite='180').status_code, 303)
        config = self.backend.registar_configuracao.call_args.args[1]
        self.assertEqual(config, {'regras': {'R01': 'obrigatoria'}, 'limite_duracao': 180,
                                  'equivalencias': {}, 'mancha': None})
        weights = dict.fromkeys(CRITERIOS, '10')
        self.assertEqual(self.post(manager, '/comparacao/politica', revisao='0', modo='estrita', minimo='100',
                                   **weights).status_code, 303)
        first, second = map(str, (ADS['4f-execucao-ensaio1'], ADS['4f-execucao-ensaio2']))
        request = self.post(manager, '/comparacao/qualidade', revisao='1', execucoes=[first, second])
        _, html = self.job(manager, request)
        self.assertIn('Abrir relatório de qualidade', html)
        self.assertEqual(self.backend.comparar_qualidade.call_args.args[1], [first, second])

    def test_worker_reuses_existing_publication_of_same_version_and_revision(self):
        manager = self.client('gestor')
        execution = str(ADS['4f-execucao-teste'])
        self.backend.avaliacao_reutilizavel = Mock(return_value={'execucao': execution})
        self.backend.avaliar_publicar = Mock(side_effect=AssertionError('Publicação repetida'))
        response = self.post(manager, '/regras/avaliar', versao=str(V), revisao='1')
        _, html = self.job(manager, response)
        self.assertIn('Abrir avaliação', html)
        self.backend.avaliacao_reutilizavel.assert_called_once_with(unittest.mock.ANY, str(V), revisao=1)
        self.backend.avaliar_publicar.assert_not_called()

    def test_request_approval_requires_favorable_analysis_and_fresh_etag(self):
        manager, author = self.client('gestor'), self.client()
        request = str(ADS['pedido-teste'])
        reason = 'Mudança requerida'
        self.backend.consultar_pedido = Mock(return_value={
            'pedido': request, 'autor': self.user_id, 'estado': 'em-analise', 'etag': 'b'*64,
        })
        alternative = {'sala': str(ADS.s), 'disponibilidade': 'Indeterminado',
                       'capacidade': 'Conforme', 'adequacao': 'Conforme'}
        self.backend.analises_pedido = Mock(return_value=[{'alternativas': [alternative]}])
        self.backend.decidir_pedido = Mock(return_value={'pedido': request})
        endpoint = '/pedidos/pedido-teste/aprovar'
        self.assertEqual(self.post(author, endpoint, etag='b'*64, motivo=reason, sala=str(ADS.s)).status_code, 403)
        self.assertEqual(self.post(manager, endpoint, etag='b'*64, motivo=reason, sala=str(ADS.s)).status_code, 409)
        alternative['disponibilidade'] = 'Conforme'
        self.assertEqual(self.post(manager, endpoint, etag='c'*64, motivo=reason, sala=str(ADS.s)).status_code, 409)
        response = self.post(manager, endpoint, etag='b'*64, motivo=reason, sala=str(ADS.s))
        self.assertEqual(response.status_code, 303)
        self.assertTrue(self.jobs.run_one(self.sessions, self.contas, self.backend))
        self.assertEqual(self.backend.decidir_pedido.call_args.kwargs['aprovar'], True)


if __name__ == '__main__':
    unittest.main()
