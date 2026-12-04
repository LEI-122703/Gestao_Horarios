"""Interface local de consulta dos horários."""
from pathlib import Path
import os
import secrets
from sqlite3 import Error as SQLiteError

from flask import Flask, render_template, request
from flask.sessions import SecureCookieSessionInterface
from werkzeug.exceptions import HTTPException

from scripts.autenticacao import Contas, DEFAULT_DB, NaoAutenticado, NaoAutorizado
from scripts.cliente_fuseki import FusekiClient, FusekiError
from scripts.servicos_autorizados import ServicosAutorizados
from . import auth, routes
from . import calendar, operations
from .jobs import Jobs
from .presentation import data_hora, lesson_name, short, values
from .transport import OperationalStore
from .environment import SCOPE_LABELS


class ReadSource:
    """Compatibiliza RDFLib e Fuseki, expondo apenas os métodos de consulta."""

    def __init__(self, source):
        self._query = getattr(source, 'query', None)
        if self._query is None:
            self.select = source.select
            self.ask = source.ask

    def select(self, query):
        return self._query(query)

    def ask(self, query):
        return bool(self._query(query))


class LocalCookie(SecureCookieSessionInterface):
    def get_cookie_secure(self, app):
        return request.is_secure or super().get_cookie_secure(app)


def _secret(path):
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(secrets.token_bytes(32))
    key = path.read_bytes()
    if len(key) != 32:
        raise RuntimeError('A chave local da interface é inválida.')
    return key


def create_app(config=None, *, contas=None, source=None, operational=None):
    directory = operational.directory if operational else DEFAULT_DB.parent
    app = Flask(__name__, instance_path=str(directory.resolve()))
    app.config.from_mapping(
        MAX_CONTENT_LENGTH=4096, MAX_FORM_MEMORY_SIZE=4096, MAX_FORM_PARTS=8,
        SESSION_COOKIE_NAME='ads_web', SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax', TRUSTED_HOSTS=['127.0.0.1', 'localhost'],
        DEMONSTRACAO=False, LOGIN_LIMIT=8, LOGIN_WINDOW=300,
        WEB_SESSIONS=Path(app.instance_path) / 'web.sqlite3',
    )
    app.config.update(config or {})
    app.config['OPERACIONAL'] = bool(operational)
    if operational:
        app.config.update(SESSION_COOKIE_NAME='ads_web_operacional_' + operational.dataset,
                          WEB_SESSIONS=directory / 'web.sqlite3', ENVIRONMENT_LABEL=operational.dataset,
                          MAX_CONTENT_LENGTH=16384, MAX_FORM_MEMORY_SIZE=16384)
        if source is None:
            source = operational.source()
        if not app.testing:
            expected = 'http://127.0.0.1:3031/' + operational.dataset
            if not isinstance(source, OperationalStore) or source._endpoint != expected:
                raise ValueError('Transporte operacional inválido.')
            app.config['LOADED_SCOPE'] = SCOPE_LABELS[operational.ready(source)]
    if not app.secret_key:
        Path(app.instance_path).mkdir(parents=True, exist_ok=True)
        app.secret_key = _secret(Path(app.instance_path) / 'web.key')
    if contas is None:
        contas = operational.contas() if operational else Contas()
    if source is None:
        source = FusekiClient(timeout=5, allow_update=False)
    data_directory = directory if operational else directory / 'historico'
    services = ServicosAutorizados(contas, source if operational else ReadSource(source),
                                   avaliacoes_root=data_directory / 'avaliacoes',
                                   politicas_root=data_directory / 'politicas')
    app.extensions['ads_reads'] = {
        'consultar': services.consultar, 'historico': services.historico_avaliacoes,
        'contas': contas.listar,
        'primeira_data': services.primeira_data,
        'metricas': services.metricas_catalogo,
    }
    if operational:
        app.extensions['ads_operational'] = services
        app.extensions['ads_jobs'] = Jobs(directory / 'tarefas.sqlite3')
        app.register_blueprint(operations.bp)
    app.extensions['ads_details'] = ServicosAutorizados(
        contas, ReadSource(source), avaliacoes_root=directory / 'avaliacoes'
    ) if operational else services
    app.extensions['ads_auth'] = contas
    app.extensions['ads_sessions'] = auth.WebSessions(app.config['WEB_SESSIONS'], contas.clock)
    app.session_interface = LocalCookie()
    app.register_blueprint(auth.bp)
    app.register_blueprint(routes.bp)
    app.register_blueprint(calendar.bp)
    app.add_template_filter(values)
    app.add_template_filter(short)
    app.add_template_filter(lesson_name)
    app.add_template_filter(data_hora)
    app.context_processor(routes.navigation)
    app.context_processor(operations.controls)
    app.before_request(auth.load)
    app.before_request(auth.verify_post)

    @app.after_request
    def headers(response):
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        if request.endpoint != 'static':
            response.headers['Cache-Control'] = 'no-store'
        return response

    messages = {
        400: ('Pedido inválido', 'Verifique os dados introduzidos e tente novamente.'),
        403: ('Acesso reservado', 'A conta atual não tem permissão para abrir esta página.'),
        404: ('Página não encontrada', 'O endereço indicado não está disponível.'),
        405: ('Método não permitido', 'Utilize os controlos da aplicação para esta operação.'),
        409: ('Conflito ou operação por confirmar', 'Consulte o estado e o histórico antes de qualquer nova tentativa.'),
        413: ('Pedido demasiado grande', 'Reduza o tamanho dos dados enviados.'),
        414: ('Endereço demasiado longo', 'Reduza o tamanho dos filtros.'),
        500: ('Ocorreu um erro', 'Não foi possível concluir o pedido.'),
        503: ('Serviço temporariamente indisponível', 'Volte a tentar dentro de instantes.'),
    }

    @app.errorhandler(HTTPException)
    def http_error(error):
        response = error.get_response()
        response.set_data(error_view(error.code)[0])
        return response

    def error_view(code):
        title, detail = messages.get(code, ('Ocorreu um erro', 'Não foi possível concluir o pedido.'))
        return render_template('errors/status.html', code=code, title=title, detail=detail), code

    @app.errorhandler(NaoAutenticado)
    def unauthenticated(_error):
        return auth.sign_in()

    @app.errorhandler(NaoAutorizado)
    def forbidden(_error):
        return error_view(403)

    @app.errorhandler(FusekiError)
    @app.errorhandler(SQLiteError)
    def unavailable(_error):
        return error_view(503)

    from scripts.servicos_atualizacao import ConflitoAtualizacao, EscritaIncerta
    from scripts.servicos_avaliacoes import AuditoriaIncerta

    @app.errorhandler(ConflitoAtualizacao)
    @app.errorhandler(EscritaIncerta)
    @app.errorhandler(AuditoriaIncerta)
    def conflict(_error):
        return error_view(409)

    @app.errorhandler(Exception)
    def server_error(error):
        # Os detalhes de exceções podem conter dados de contas ou do RDF.
        app.logger.error('Erro interno em %s (%s)', request.endpoint, type(error).__name__)
        return error_view(500)

    return app
