import re
import secrets
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from rdflib import Dataset, Literal, RDF, RDFS, XSD

from scripts.autenticacao import Contas, TTL
from scripts.cliente_fuseki import FusekiError
from scripts.modelo_ontologia import BASE as ADS
from scripts.permissoes import Perfil
from tests.test_servicos_consulta import A, B, H, Q, S, V, V2, fixture
from web import create_app


PASSWORD = secrets.token_urlsafe(24)


def demo_dataset():
    dataset = Dataset()
    graph = dataset.default_graph
    for triple in fixture():
        graph.add(triple)
    graph.add((H, ADS.referenteAAnoLetivo, ADS.ano_web))
    graph.add((ADS.ano_web, ADS.codigoAnoLetivo, Literal('2022/2023')))
    graph.add((H, ADS.referenteASemestre, ADS.sem_web))
    graph.add((ADS.sem_web, ADS.numeroSemestre, Literal(1)))
    graph.add((V, ADS.tipoVersao, ADS['tipo-original-importada']))
    graph.add((V, ADS.estadoVersao, ADS['estado-arquivada']))
    graph.add((ADS['estado-arquivada'], RDFS.label, Literal('Arquivada')))
    graph.add((A, ADS.horaInicio, Literal('09:30:00', datatype=XSD.time)))
    graph.add((A, ADS.horaFim, Literal('11:00:00', datatype=XSD.time)))
    graph.add((A, ADS.inscritosTurno, Literal(0)))
    graph.add((B, ADS.inscritosTurno, Literal(16)))
    graph.add((S, ADS.capacidadeExame, Literal(25)))
    graph.add((S, ADS.temCaracteristica, ADS.projetor))
    graph.add((ADS.projetor, RDFS.label, Literal('Projetor')))
    return dataset


class RecordingSource:
    def __init__(self, dataset):
        self.dataset = dataset
        self.calls = []
        self.offline = False

    def select(self, text):
        self.calls.append(text)
        if self.offline:
            raise FusekiError('DETALHE INTERNO')
        return self.dataset.query(text)

    def ask(self, text):
        return bool(self.select(text))

    def update(self, _query):
        raise AssertionError('O navegador tentou escrever no RDF')

    def upload(self, *_args):
        raise AssertionError('O navegador tentou publicar no RDF')


class InterfaceWebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        initial = TemporaryDirectory()
        cls.addClassCleanup(initial.cleanup)
        accounts = Contas(Path(initial.name) / 'seed.sqlite3')
        accounts.bootstrap('admin_local', PASSWORD)
        admin = accounts.login('admin_local', PASSWORD)
        for username, roles in (
            ('consulta', [Perfil.UTILIZADOR]), ('gestor', [Perfil.RESPONSAVEL]),
            ('mista', [Perfil.ADMIN, Perfil.UTILIZADOR]),
        ):
            accounts.criar(admin, username, PASSWORD, roles)
        accounts.logout(admin)
        cls.seed = accounts.path.read_bytes()

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.now = 1800000000
        database = root / 'contas.sqlite3'
        database.write_bytes(self.seed)
        self.contas = Contas(database, clock=lambda: self.now)
        self.source = RecordingSource(demo_dataset())
        self.app = create_app({'TESTING': True, 'SECRET_KEY': secrets.token_bytes(32),
                               'WEB_SESSIONS': root / 'web.sqlite3', 'DEMONSTRACAO': True,
                               'LOGIN_LIMIT': 3}, contas=self.contas, source=self.source)
        self.client = self.app.test_client()

    @staticmethod
    def csrf(response):
        return re.search(r'name="csrf" value="([^"]+)"', response.get_data(as_text=True))[1]

    def login(self, user='consulta', password=PASSWORD, *, client=None, url='/entrar', **extra):
        client = client or self.client
        csrf = self.csrf(client.get('/entrar'))
        return client.post(url, data={'csrf': csrf, 'utilizador': user, 'password': password, **extra})

    def test_require_login_and_ignore_open_redirect(self):
        for url in ('/visao-geral', '/horarios', '/salas', '/docentes', '/administracao/contas'):
            response = self.client.get(url)
            self.assertEqual((response.status_code, response.location), (303, '/entrar'))
        response = self.login(url='/entrar?next=//externo.example')
        self.assertEqual((response.status_code, response.location), (303, '/visao-geral'))

    def test_profiles_and_union_from_backend(self):
        for name, landing, academic, admin in (
            ('consulta', '/visao-geral', True, False), ('gestor', '/visao-geral', True, False),
            ('admin_local', '/administracao/contas', False, True),
            ('mista', '/visao-geral', True, True),
        ):
            with self.subTest(profile=name):
                client = self.app.test_client()
                self.now += self.app.config['LOGIN_WINDOW']
                self.assertEqual(self.login(name, client=client).location, landing)
                self.assertEqual(client.get('/salas').status_code, 200 if academic else 403)
                account_page = client.get('/administracao/contas')
                self.assertEqual(account_page.status_code, 200 if admin else 403)
                markup = client.get(landing).get_data(as_text=True)
                self.assertEqual('title="Modo de leitura">Leitura</span>' in markup, academic)
                self.assertEqual('href="/administracao/contas"' in markup, admin)

    def test_csrf_required_for_login_and_logout(self):
        token = self.csrf(self.client.get('/entrar'))
        self.assertEqual(self.client.post('/entrar').status_code, 400)
        self.assertEqual(self.client.post('/entrar', data={'csrf': 'x' * 43}).status_code, 400)
        self.assertEqual(self.client.post('/entrar', data={'csrf': token, 'utilizador': 'consulta',
                                                          'password': PASSWORD}).status_code, 303)
        self.assertEqual(self.client.get('/sair').status_code, 405)
        self.assertEqual(self.client.post('/sair', data={'csrf': token}).status_code, 400)
        self.assertEqual(self.client.get('/salas').status_code, 200)
        new_csrf = self.csrf(self.client.get('/salas'))
        with self.client.session_transaction() as browser:
            record = self.app.extensions['ads_sessions'].get(browser['sid'])
        self.assertEqual(self.client.post('/sair', data={'csrf': new_csrf}).location, '/entrar')
        with self.assertRaises(PermissionError):
            self.contas.principal(record['token'])

    def test_session_rotation_token_hidden_and_secure_cookie(self):
        self.client.get('/entrar')
        with self.client.session_transaction() as browser:
            before = browser['sid']
        response = self.login()
        with self.client.session_transaction() as browser:
            self.assertEqual(set(browser), {'sid'})
            after = browser['sid']
        store = self.app.extensions['ads_sessions']
        self.assertNotEqual(before, after)
        self.assertIsNone(store.get(before))
        token = store.get(after)['token']
        self.assertNotIn(token, response.headers['Set-Cookie'])
        self.assertNotIn(token, self.client.get('/visao-geral').get_data(as_text=True))
        self.assertIn('HttpOnly', response.headers['Set-Cookie'])
        self.assertIn('SameSite=Lax', response.headers['Set-Cookie'])
        https = self.app.test_client().get('/entrar', base_url='https://localhost')
        self.assertIn('Secure', https.headers['Set-Cookie'])

    def test_expiration_and_revocation(self):
        self.login()
        self.now += TTL
        self.assertEqual(self.client.get('/docentes').location, '/entrar')
        self.login()
        admin = self.contas.login('admin_local', PASSWORD)
        self.contas.atualizar(admin, 'consulta', ativo=False)
        self.assertEqual(self.client.get('/salas').location, '/entrar')

    def test_form_manipulation_and_http_limits(self):
        self.assertEqual(self.login(perfil='administrador').status_code, 400)
        self.assertEqual(self.login(identidade='admin_local').status_code, 400)
        self.assertEqual(self.login(next='/foo').status_code, 400)
        self.assertEqual(self.login(password='x' * 300).status_code, 400)
        self.assertEqual(self.login().status_code, 303)
        for url in ('/salas?pagina=0', '/salas?pesquisa=a&pesquisa=b', '/salas?fuseki=http://foo',
                    '/horarios?versao=urn:fora', '/docentes?ficheiro=../../data', '/horarios?sparql=SELECT',
                    '/horarios?data_de=2030-01-02&data_ate=2030-01-01'):
            self.assertEqual(self.client.get(url).status_code, 400, url)
        self.assertEqual(self.client.get('/salas?pesquisa=' + 'x'*3000).status_code, 414)

    def test_rate_limit_uses_client_and_window(self):
        for _ in range(3):
            self.assertEqual(self.login(password='incorreta').status_code, 401)
        limited = self.login(user='gestor')
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited.headers['Retry-After'], '300')
        self.now += 300
        self.assertEqual(self.login().status_code, 303)

    def test_dashboard_scoped_counts_and_no_full_lesson_query(self):
        self.login()
        response = self.client.get('/visao-geral')
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertIn('Representações da versão selecionada', body)
        self.assertEqual(re.findall(r'metric-value">([^<]+)', body), ['3', '1', '2', '2'])
        self.assertIn('Sem avaliações publicadas', body)
        self.assertIn('Demonstração sintética', body)
        self.assertFalse(any('ads:Aula' in text and 'ORDER BY' in text and 'LIMIT 2' not in text
                             for text in self.source.calls))
        second = self.client.get('/visao-geral', query_string={'horario': str(H), 'versao': str(V2)})
        self.assertEqual(re.findall(r'metric-value">([^<]+)', second.get_data(as_text=True))[0], '1')

    def test_dashboard_shows_only_compatible_published_summaries(self):
        self.login()
        runs = [
            {'revisao': number, 'referencia': {'versao': str(version)},
             'resumo': {'versao': str(version), 'regras': {'R02': {'Conforme': 4001}},
                        'R02_detalhe': {'unidade_resultados': 'bloco por turma'}}}
            for number, version in ((7, V), (99, V2))
        ]
        self.app.extensions['ads_reads']['historico'] = lambda _token, **kwargs: {
            'itens': runs, 'tem_seguinte': True,
        }
        markup = self.client.get('/visao-geral').get_data(as_text=True)
        self.assertIn('Revisão 7', markup)
        self.assertNotIn('Revisão 99', markup)
        self.assertIn('Duração consecutiva da mesma UC', markup)
        self.assertIn('4\u00a0001', markup)
        self.assertIn('bloco por turma', markup)
        self.assertIn('primeira página do histórico', markup)

    def test_queries_pagination_and_multiple_missing_and_escaped_values(self):
        graph = self.source.dataset.default_graph
        graph.add((S, RDFS.label, Literal('<script>alert(1)</script>')))
        for i in range(30):
            node = ADS[f'sala-web-{i:02}']
            graph.add((node, RDF.type, ADS.Sala))
            graph.add((node, RDFS.label, Literal(f'Sala Demo {i:02}')))
        original = set(graph)
        self.login()
        lesson = self.client.get('/horarios?pesquisa=Álgebra').get_data(as_text=True)
        self.assertIn('>0</li>', lesson)
        self.assertIn('>30</li>', lesson)
        self.assertIn('Sem dados', lesson)
        self.assertIn('09:30', lesson)
        self.assertIn('Arquivada', lesson)
        rooms = self.client.get('/salas').get_data(as_text=True)
        self.assertIn('Seguinte', rooms)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', rooms)
        self.assertNotIn('<script>alert(1)</script>', rooms)
        self.assertIn('Sala Demo 29', self.client.get('/salas?pagina=2').get_data(as_text=True))
        self.assertIn('Nenhuma sala encontrada', self.client.get('/salas?pesquisa=ZZZ').get_data(as_text=True))
        teachers = self.client.get('/docentes', query_string={'docente': str(Q)}).get_data(as_text=True)
        self.assertIn('UC reconciliada', teachers)
        self.assertIn('Ver aulas atribuídas', teachers)
        self.assertIn('Nenhuma aula encontrada', self.client.get('/horarios', query_string={'docente': str(Q)}).get_data(as_text=True))
        self.assertEqual(set(graph), original)
        self.assertEqual({rule.rule for rule in self.app.url_map.iter_rules() if 'POST' in rule.methods}, {'/entrar', '/sair'})

    def test_fuseki_error_and_missing_route_hide_details(self):
        self.login()
        self.source.offline = True
        for url in ('/visao-geral', '/horarios', '/docentes', '/salas'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 503)
            self.assertNotIn('DETALHE INTERNO', response.get_data(as_text=True))
        self.assertEqual(self.client.get('/nao-existe').status_code, 404)

    def test_fault_page_does_not_expose_exception(self):
        self.login()
        def faulty(*_args, **_kwargs):
            raise RuntimeError('DETALHE INTERNO')
        self.app.extensions['ads_reads']['consultar'] = faulty
        response = self.client.get('/salas')
        self.assertEqual(response.status_code, 500)
        self.assertNotIn('DETALHE INTERNO', response.get_data(as_text=True))
        self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])


if __name__ == '__main__':
    unittest.main()
