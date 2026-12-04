"""Contas e sessões locais. Apenas o servidor instancia este serviço.

Identidades de autoria novas, não associadas automaticamente a docentes reais.
Não expor o bootstrap ou a base SQLite pela interface web.
"""
import argparse
from contextlib import contextmanager, closing
from datetime import datetime, timezone
import getpass
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sqlite3
import time
import uuid
import warnings

if __package__:
    from .modelo_ontologia import ROOT, BASE
    from .permissoes import Acao, Perfil, Principal, permitido
else:
    from modelo_ontologia import ROOT, BASE
    from permissoes import Acao, Perfil, Principal, permitido

DEFAULT_DB = ROOT / 'instance' / 'contas.sqlite3'
ITERATIONS = 600_000
TTL = 8 * 60 * 60
USERNAME = re.compile(r'[a-z0-9][a-z0-9._-]{2,63}\Z')
TOKEN = re.compile(r'[A-Za-z0-9_-]{43}\Z')

class NaoAutenticado(PermissionError): pass
class NaoAutorizado(PermissionError): pass
class ConflitoConta(ValueError): pass

SCHEMA = '''
CREATE TABLE IF NOT EXISTS contas (
  utilizador TEXT PRIMARY KEY, pessoa TEXT NOT NULL UNIQUE,
  salt BLOB NOT NULL, derivado BLOB NOT NULL, iteracoes INTEGER NOT NULL,
  ativo INTEGER NOT NULL CHECK(ativo IN (0,1))
);
CREATE TABLE IF NOT EXISTS perfis (
  utilizador TEXT NOT NULL REFERENCES contas(utilizador), perfil TEXT NOT NULL
    CHECK(perfil IN ('utilizador','responsavel_horarios','administrador')),
  PRIMARY KEY(utilizador,perfil)
);
CREATE TABLE IF NOT EXISTS sessoes (
  digest BLOB PRIMARY KEY, utilizador TEXT NOT NULL REFERENCES contas(utilizador),
  expira INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessoes_utilizador ON sessoes(utilizador);
CREATE TABLE IF NOT EXISTS auditoria (
  id INTEGER PRIMARY KEY, instante TEXT NOT NULL, ator TEXT, acao TEXT NOT NULL,
  recurso TEXT, resultado TEXT NOT NULL
);
'''

def nome_conta(value):
    if not isinstance(value, str) or not USERNAME.fullmatch(value):
        raise ValueError('Utilizador: 3–64 caracteres minúsculos ASCII, números, ponto, hífen ou underscore.')
    return value


def password_bytes(value, *, new=False):
    if not isinstance(value,str) or not 1<=len(value)<=256 or (new and len(value)<15):
        raise ValueError('Palavra-passe: 15–256 caracteres para novas contas.')
    try: return value.encode('utf-8')
    except UnicodeError: raise ValueError('Palavra-passe inválida.') from None


def roles(values):
    if not isinstance(values,(list,tuple,set,frozenset)) or not values:
        raise ValueError('Indica pelo menos um perfil válido.')
    try: return frozenset(Perfil(x) for x in values)
    except (TypeError,ValueError): raise ValueError('Perfil inválido.') from None


def derive(password, salt, iterations):
    return hashlib.pbkdf2_hmac('sha256', password, salt, iterations)


def digest_token(token):
    if not isinstance(token,str) or not TOKEN.fullmatch(token):
        raise NaoAutenticado('Sessão inválida ou expirada.')
    return hashlib.sha256(token.encode('ascii')).digest()


class Contas:
    def __init__(self, path=DEFAULT_DB, *, clock=time.time):
        self.path=Path(path)
        self.clock=clock
        self.path.parent.mkdir(parents=True,exist_ok=True)
        # Restrictive mode for a new file on POSIX. On Windows protect instance/ by ACL.
        try: self.path.touch(mode=0o600,exist_ok=False)
        except FileExistsError: pass
        with self.db() as c: c.executescript(SCHEMA)

    @contextmanager
    def db(self, *, write=False):
        with closing(sqlite3.connect(self.path,timeout=10)) as c:
            c.row_factory=sqlite3.Row
            c.execute('PRAGMA foreign_keys=ON')
            with c:
                c.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                yield c

    def audit(self,c,ator,acao,recurso,resultado='ok'):
        c.execute('INSERT INTO auditoria(instante,ator,acao,recurso,resultado) VALUES (?,?,?,?,?)',
                  (datetime.fromtimestamp(self.clock(),timezone.utc).isoformat(),ator,acao,recurso,resultado))

    def _principal(self,c,token):
        row=c.execute('SELECT c.* FROM contas c JOIN sessoes s USING(utilizador) WHERE s.digest=? AND s.expira>? AND c.ativo=1',
                      (digest_token(token),int(self.clock()))).fetchone()
        if row is None: raise NaoAutenticado('Sessão inválida ou expirada.')
        r=frozenset(Perfil(p[0]) for p in c.execute('SELECT perfil FROM perfis WHERE utilizador=?',(row['utilizador'],)))
        if not r: raise NaoAutenticado('Sessão inválida ou expirada.')
        return Principal(row['pessoa'],r)

    def principal(self,token):
        with self.db() as c: return self._principal(c,token)

    def exigir(self,token,acao,recurso=None):
        p=self.principal(token)
        if not permitido(p,acao,recurso): raise NaoAutorizado('Operação não autorizada.')
        return p

    def _admin(self,c,token):
        p=self._principal(c,token)
        if not permitido(p,Acao.CONTAS): raise NaoAutorizado('Operação não autorizada.')
        return p

    def _insert(self,c,username,password,perfis):
        salt=secrets.token_bytes(16)
        key=derive(password_bytes(password,new=True),salt,ITERATIONS)
        pessoa=str(BASE['conta-pessoa-'+uuid.uuid4().hex])
        if c.execute('SELECT 1 FROM contas WHERE utilizador=?',(username,)).fetchone():
            raise ConflitoConta('Conta já existente.')
        c.execute('INSERT INTO contas VALUES (?,?,?,?,?,1)',(username,pessoa,salt,key,ITERATIONS))
        c.executemany('INSERT INTO perfis VALUES (?,?)',[(username,p.value) for p in sorted(perfis,key=lambda p:p.value)])
        return pessoa

    def bootstrap(self,username,password):
        """Exclusivamente operador local; só se não existir nenhuma conta."""
        username=nome_conta(username)
        with self.db(write=True) as c:
            if c.execute('SELECT 1 FROM contas LIMIT 1').fetchone(): raise ConflitoConta('Bootstrap já realizado.')
            pessoa=self._insert(c,username,password,{Perfil.ADMIN})
            self.audit(c,pessoa,'bootstrap',pessoa)
            return pessoa

    def criar(self,token,username,password,perfis):
        with self.db(write=True) as c:
            p=self._admin(c,token)
            pessoa=self._insert(c,nome_conta(username),password,roles(perfis))
            self.audit(c,p.pessoa,'criar_conta',pessoa)
            return pessoa

    def login(self,username,password):
        # Same public error for missing/inactive/incorrect, dummy work for missing account.
        try: username=nome_conta(username); raw=password_bytes(password)
        except ValueError: raise NaoAutenticado('Credenciais inválidas.') from None
        with self.db(write=True) as c:
            row=c.execute('SELECT * FROM contas WHERE utilizador=?',(username,)).fetchone()
            salt=row['salt'] if row else bytes(16)
            iterations=row['iteracoes'] if row else ITERATIONS
            expected=row['derivado'] if row else bytes(32)
            valid=hmac.compare_digest(derive(raw,salt,iterations),expected)
            if row is not None and row['ativo']==1 and valid:
                token=secrets.token_urlsafe(32)
                now=int(self.clock())
                c.execute('DELETE FROM sessoes WHERE expira<=?',(now,))
                c.execute('INSERT INTO sessoes VALUES (?,?,?)',(digest_token(token),username,now+TTL))
                self.audit(c,row['pessoa'],'login',None)
                return token
            self.audit(c,None,'login',None,'recusado')
        raise NaoAutenticado('Credenciais inválidas.')

    def logout(self,token):
        with self.db(write=True) as c:
            d=digest_token(token)
            row=c.execute('SELECT c.pessoa FROM contas c JOIN sessoes s USING(utilizador) WHERE s.digest=?',(d,)).fetchone()
            c.execute('DELETE FROM sessoes WHERE digest=?',(d,))
            if row: self.audit(c,row['pessoa'],'logout',None)

    def listar(self,token):
        with self.db() as c:
            self._admin(c,token)
            return [{'utilizador':r['utilizador'],'pessoa':r['pessoa'],'ativo':bool(r['ativo']),
                     'perfis':[p[0] for p in c.execute('SELECT perfil FROM perfis WHERE utilizador=? ORDER BY perfil',(r['utilizador'],))]}
                    for r in c.execute('SELECT utilizador,pessoa,ativo FROM contas ORDER BY utilizador')]

    def designacoes(self, token, pessoas):
        """Resolve só as identidades que uma página autorizada já contém."""
        pessoas = tuple(dict.fromkeys(pessoas))
        if len(pessoas) > 200:
            raise ValueError('Pedido de designações demasiado extenso.')
        with self.db() as c:
            principal = self._principal(c, token)
            if not permitido(principal, Acao.CONSULTAR):
                raise NaoAutorizado('Operação não autorizada.')
            if not pessoas:
                return {}
            marks = ','.join('?' for _ in pessoas)
            return dict(c.execute(f'SELECT pessoa, utilizador FROM contas WHERE pessoa IN ({marks})', pessoas))

    def atualizar(self,token,username,*,perfis=None,ativo=None,password=None):
        with self.db(write=True) as c:
            p=self._admin(c,token); username=nome_conta(username)
            row=c.execute('SELECT * FROM contas WHERE utilizador=?',(username,)).fetchone()
            if row is None: raise ConflitoConta('Conta inexistente.')
            if ativo is not None and type(ativo) is not bool: raise ValueError('Estado inválido.')
            if all(x is None for x in (perfis,ativo,password)): raise ValueError('Nenhuma alteração indicada.')
            if perfis is not None:
                new=roles(perfis)
                c.execute('DELETE FROM perfis WHERE utilizador=?',(username,))
                c.executemany('INSERT INTO perfis VALUES (?,?)',[(username,r.value) for r in sorted(new,key=lambda r:r.value)])
            if ativo is not None: c.execute('UPDATE contas SET ativo=? WHERE utilizador=?',(int(ativo),username))
            if password is not None:
                salt=secrets.token_bytes(16); key=derive(password_bytes(password,new=True),salt,ITERATIONS)
                c.execute('UPDATE contas SET salt=?,derivado=?,iteracoes=? WHERE utilizador=?',(salt,key,ITERATIONS,username))
            if not c.execute("SELECT 1 FROM contas JOIN perfis USING(utilizador) WHERE ativo=1 AND perfil='administrador' LIMIT 1").fetchone():
                raise ConflitoConta('Não é possível remover o último administrador ativo.')
            c.execute('DELETE FROM sessoes WHERE utilizador=?',(username,))
            self.audit(c,p.pessoa,'atualizar_conta',row['pessoa'])


def prompt_password(confirm=False):
    # Fail closed if getpass would fall back to echoed input.
    with warnings.catch_warnings():
        warnings.simplefilter('error',getpass.GetPassWarning)
        value=getpass.getpass('Palavra-passe: ')
        if confirm and value!=getpass.getpass('Confirmar palavra-passe: '):
            raise ValueError('As palavras-passe não coincidem.')
    return value


def main():
    p=argparse.ArgumentParser(description='Gestão local de contas; nunca aceita passwords na linha de comandos.')
    sub=p.add_subparsers(dest='acao',required=True)
    b=sub.add_parser('bootstrap'); b.add_argument('utilizador')
    a=sub.add_parser('criar'); a.add_argument('admin'); a.add_argument('utilizador'); a.add_argument('--perfil',choices=[x.value for x in Perfil],action='append',required=True)
    a=sub.add_parser('listar'); a.add_argument('admin')
    a=sub.add_parser('atualizar'); a.add_argument('admin'); a.add_argument('utilizador'); a.add_argument('--perfil',choices=[x.value for x in Perfil],action='append'); a.add_argument('--estado',choices=['ativo','inativo']); a.add_argument('--repor-password',action='store_true')
    args=p.parse_args()
    try:
        store=Contas()
        if args.acao=='bootstrap':
            print(json.dumps({'pessoa':store.bootstrap(args.utilizador,prompt_password(True))},ensure_ascii=False)); return
        token=store.login(args.admin,prompt_password())
        try:
            store.exigir(token,Acao.CONTAS)
            if args.acao=='listar': print(json.dumps(store.listar(token),ensure_ascii=False,indent=2))
            elif args.acao=='criar': print(json.dumps({'pessoa':store.criar(token,args.utilizador,prompt_password(True),args.perfil)},ensure_ascii=False))
            else:
                store.atualizar(token,args.utilizador,perfis=args.perfil,ativo=None if args.estado is None else args.estado=='ativo',password=prompt_password(True) if args.repor_password else None)
                print('Conta atualizada; sessões anteriores revogadas.')
        finally: store.logout(token)
    except (ValueError,PermissionError,sqlite3.Error,OSError,EOFError,getpass.GetPassWarning) as e:
        p.exit(1,f'ERRO: {e}\n' if not isinstance(e,sqlite3.Error) else 'ERRO: armazenamento de contas indisponível.\n')

if __name__=='__main__': main()
