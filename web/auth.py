"""Sessão web e formulários. A identidade e a revogação pertencem a Contas."""
from contextlib import contextmanager, closing
from functools import wraps
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
import re
import secrets
import sqlite3

from flask import Blueprint, abort, current_app, g, redirect, render_template, request, session, url_for

from scripts.autenticacao import NaoAutenticado, TTL
from scripts.permissoes import Acao, permitido
from .forms import fields

bp = Blueprint('auth', __name__)
SID = re.compile(r'[A-Za-z0-9_-]{43}\Z')
ANONYMOUS_TTL = 20 * 60


class WebSessions:
    def __init__(self, path, clock):
        self.path = Path(path)
        self.clock = clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(mode=0o600, exist_ok=True)
        with self.db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS web_sessions (
                    sid BLOB PRIMARY KEY, csrf TEXT NOT NULL, token TEXT, expires INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS web_expires ON web_sessions(expires);
                CREATE TABLE IF NOT EXISTS login_attempts (
                    client TEXT PRIMARY KEY, attempts INTEGER NOT NULL, expires INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS web_notices (
                    sid BLOB PRIMARY KEY, message TEXT NOT NULL
                );
            ''')

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def now(self):
        return int(self.clock())

    @staticmethod
    def key(sid):
        return sha256(sid.encode('ascii')).digest()

    def get(self, sid):
        if not isinstance(sid, str) or not SID.fullmatch(sid):
            return None
        return self.get_key(self.key(sid))

    def get_key(self, digest):
        with self.db() as db:
            return db.execute('SELECT csrf, token FROM web_sessions WHERE sid=? AND expires>?',
                              (digest, self.now())).fetchone()

    def rotate(self, previous, token=None):
        sid, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        now = self.now()
        with self.db() as db:
            db.execute('DELETE FROM web_sessions WHERE expires<=?', (now,))
            db.execute('DELETE FROM web_notices WHERE sid NOT IN (SELECT sid FROM web_sessions)')
            if isinstance(previous, str) and SID.fullmatch(previous):
                db.execute('DELETE FROM web_sessions WHERE sid=?', (self.key(previous),))
            db.execute('INSERT INTO web_sessions VALUES (?, ?, ?, ?)',
                       (self.key(sid), csrf, token, now + (TTL if token else ANONYMOUS_TTL)))
        return sid, csrf

    def set_notice(self, sid, message):
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO web_notices VALUES (?,?)', (self.key(sid), message))

    def take_notice(self, sid):
        with self.db() as db:
            row = db.execute('DELETE FROM web_notices WHERE sid=? RETURNING message', (self.key(sid),)).fetchone()
            return row['message'] if row else None

    def remove(self, sid):
        if isinstance(sid, str) and SID.fullmatch(sid):
            with self.db() as db:
                db.execute('DELETE FROM web_sessions WHERE sid=?', (self.key(sid),))

    def admit_login(self, client, limit, window):
        now = self.now()
        with self.db() as db:
            db.execute('DELETE FROM login_attempts WHERE expires<=?', (now,))
            row = db.execute('SELECT attempts, expires FROM login_attempts WHERE client=?', (client,)).fetchone()
            if row and row['attempts'] >= limit:
                return row['expires'] - now
            db.execute('INSERT INTO login_attempts VALUES (?, 1, ?) '
                       'ON CONFLICT(client) DO UPDATE SET attempts=attempts+1', (client, now + window))
        return 0


def store():
    return current_app.extensions['ads_sessions']


def contas():
    return current_app.extensions['ads_auth']


def clear():
    store().remove(session.get('sid'))
    session.clear()
    g.user = g.auth_token = g.csrf = None


def load():
    g.user = g.auth_token = g.csrf = g.notice = None
    if request.endpoint in (None, 'static'):
        return
    record = store().get(session.get('sid'))
    if record is None:
        if session:
            session.clear()
        return
    g.csrf, g.auth_token = record['csrf'], record['token']
    if g.auth_token:
        try:
            g.user = contas().principal(g.auth_token)
        except NaoAutenticado:
            clear()
        else:
            if request.method == 'GET' and current_app.config['OPERACIONAL']:
                g.notice = store().take_notice(session['sid'])


def verify_post():
    if len(request.query_string) > 2048:
        abort(414)
    if request.method != 'POST' or request.url_rule is None:
        return
    tokens = request.form.getlist('csrf')
    if not g.csrf or len(tokens) != 1 or not SID.fullmatch(tokens[0]) or not compare_digest(tokens[0], g.csrf):
        abort(400)


def require(action):
    def decorate(view):
        @wraps(view)
        def guarded(*args, **kwargs):
            if g.user is None:
                return sign_in()
            contas().exigir(g.auth_token, action)
            return view(*args, **kwargs)
        return guarded
    return decorate


def sign_in():
    clear()
    return redirect(url_for('auth.login'), code=303)


def home():
    endpoint = 'web.dashboard' if permitido(g.user, Acao.CONSULTAR) else 'web.accounts'
    return redirect(url_for(endpoint), code=303)


@bp.route('/entrar', methods=('GET', 'POST'))
def login():
    if g.user:
        return home()
    if request.method == 'GET':
        if g.csrf is None:
            sid, g.csrf = store().rotate(session.get('sid'))
            session.clear()
            session['sid'] = sid
        return render_template('auth/login.html', title='Iniciar sessão')

    credentials = fields(request.form, {'csrf': 43, 'utilizador': 64, 'password': 256})
    retry = store().admit_login(request.remote_addr or 'local',
                                current_app.config['LOGIN_LIMIT'], current_app.config['LOGIN_WINDOW'])
    if retry:
        return render_template('auth/login.html', title='Iniciar sessão',
                               error='Demasiadas tentativas. Aguarde alguns minutos.'), 429, {'Retry-After': str(retry)}
    try:
        token = contas().login(credentials.get('utilizador', ''), credentials.get('password', ''))
    except NaoAutenticado:
        return render_template('auth/login.html', title='Iniciar sessão',
                               error='Utilizador ou palavra-passe inválidos.'), 401
    try:
        principal = contas().principal(token)
        sid, _ = store().rotate(session.get('sid'), token)
    except Exception:
        contas().logout(token)
        raise
    session.clear()
    session['sid'] = sid
    g.user = principal
    return home()


@bp.post('/sair')
def logout():
    fields(request.form, {'csrf': 43})
    if g.auth_token:
        contas().logout(g.auth_token)
    return sign_in()
