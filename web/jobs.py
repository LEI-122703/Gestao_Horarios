"""Fila persistente. O trabalhador vive num processo distinto do servidor HTTP."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

from scripts.autenticacao import NaoAutenticado, NaoAutorizado
from scripts.cliente_fuseki import FusekiError
from scripts.permissoes import Acao
from scripts.servicos_atualizacao import ConflitoAtualizacao, EscritaIncerta
from scripts.servicos_avaliacoes import AuditoriaIncerta


OPERATIONS = {
    'estado_variante': 'Preparar transição de variante',
    'criar_variante': 'Criar variante', 'submeter_variante': 'Submeter variante',
    'publicar_versao': 'Publicar versão', 'avaliar_publicar': 'Publicar avaliação',
    'comparar_variantes': 'Comparar estrutura', 'comparar_qualidade': 'Comparar qualidade',
    'analisar_pedido': 'Analisar pedido', 'decidir_pedido': 'Decidir pedido',
    'aplicar_pedido': 'Aplicar pedido',
    'atualizar_aula': 'Editar aula', 'registar_configuracao': 'Registar regras',
    'registar_politica_qualidade': 'Registar política',
    'submeter_pedido': 'Submeter pedido', 'cancelar_pedido': 'Cancelar pedido',
}
DIRECT = {'atualizar_aula', 'registar_configuracao', 'registar_politica_qualidade', 'submeter_pedido', 'cancelar_pedido'}
REQUIRED_RESULT = {'criar_variante': 'versao', 'submeter_variante': 'versao', 'publicar_versao': 'versao',
                   'avaliar_publicar': 'execucao', 'comparar_qualidade': 'id',
                   'analisar_pedido': 'pedido', 'decidir_pedido': 'pedido', 'aplicar_pedido': 'pedido'}
READ_JOBS = {'comparar_variantes', 'comparar_qualidade', 'estado_variante'}
STATES = {
    'pendente': 'Pendente', 'execucao': 'Em execução', 'concluida': 'Concluída',
    'falhou': 'Falhou', 'incerta': 'Resultado não confirmado',
}
UNCERTAIN = 'Consulte o estado e o histórico antes de qualquer nova tentativa.'


def uncertain_error(error):
    return 'publicação não confirmada em ' in str(error).casefold()


def invalid(error):
    detail = str(error).casefold()
    if any(fragment in detail for fragment in ('inexistente', 'não existe', 'não publicada')):
        return 404, 'O recurso pedido não está disponível.'
    if any(fragment in detail for fragment in ('desatualizad', 'concorrent', 'duplicad', 'reconcilia', 'não confirmad')):
        return 409, 'O estado mudou ou a operação foi recusada. Consulte o estado atual.'
    return 400, 'Os dados ou o estado do recurso são incompatíveis com a operação.'


class Jobs:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(mode=0o600, exist_ok=True)
        with self.db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, actor TEXT NOT NULL, sid BLOB NOT NULL,
                    nonce TEXT NOT NULL, operation TEXT NOT NULL, payload TEXT NOT NULL,
                    status TEXT NOT NULL, result TEXT, message TEXT, code INTEGER,
                    created INTEGER NOT NULL, UNIQUE(sid, nonce)
                );
                CREATE TABLE IF NOT EXISTS used_forms (
                    sid BLOB NOT NULL, nonce TEXT NOT NULL, created INTEGER NOT NULL,
                    PRIMARY KEY(sid, nonce)
                );
                CREATE TABLE IF NOT EXISTS job_details (
                    id TEXT PRIMARY KEY REFERENCES jobs(id), resource TEXT, reconciled INTEGER
                );
                CREATE TABLE IF NOT EXISTS direct_intents (
                    id TEXT PRIMARY KEY REFERENCES jobs(id), target TEXT, precondition TEXT
                );
                CREATE TABLE IF NOT EXISTS structural_rows (
                    id TEXT NOT NULL REFERENCES jobs(id), position INTEGER NOT NULL,
                    content TEXT NOT NULL, PRIMARY KEY(id, position)
                );
            ''')

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def consume(self, sid, nonce):
        now = int(time.time())
        with self.db() as db:
            db.execute('DELETE FROM used_forms WHERE created<=?', (now - 86400,))
            return bool(db.execute('INSERT OR IGNORE INTO used_forms VALUES (?,?,?)',
                                   (sid, nonce, now)).rowcount)

    def enqueue(self, actor, sid, nonce, operation, args, kwargs):
        if operation not in OPERATIONS:
            raise ValueError('Operação inválida.')
        ident = uuid4().hex
        payload = json.dumps([args, kwargs], ensure_ascii=False)
        with self.db() as db:
            db.execute('INSERT OR IGNORE INTO jobs (id,actor,sid,nonce,operation,payload,status,created) '
                       "VALUES (?,?,?,?,?,?,'pendente',?)",
                       (ident, actor, sid, nonce, operation, payload, int(time.time())))
            actual = db.execute('SELECT id FROM jobs WHERE sid=? AND nonce=?', (sid, nonce)).fetchone()['id']
            if actual == ident:
                resource = args[0] if args and isinstance(args[0], str) else None
                db.execute('INSERT INTO job_details (id,resource) VALUES (?,?)', (ident, resource))
            return actual

    def get(self, actor, ident, *, page=1, results=True):
        with self.db() as db:
            row = db.execute('SELECT j.id,operation,status,result,message,code,created,resource,reconciled,'
                             'i.target,i.precondition FROM jobs j LEFT JOIN job_details d ON j.id=d.id '
                             'LEFT JOIN direct_intents i ON j.id=i.id WHERE actor=? AND j.id=?',
                             (actor, ident)).fetchone()
            if not row:
                return None
            data = {**dict(row), 'result': json.loads(row['result']) if results and row['result'] else None}
            result = data['result']
            if result and result.get('captura'):
                limit = 20
                offset = (page - 1) * limit
                rows = db.execute('SELECT content FROM structural_rows WHERE id=? AND position>=? ORDER BY position LIMIT ?',
                                  (ident, offset, limit + 1)).fetchall()
                result.update(pagina=page, tem_seguinte=len(rows) > limit,
                              diferencas=[json.loads(entry['content']) for entry in rows[:limit]])
            return data

    def recent(self, actor):
        with self.db() as db:
            return db.execute('SELECT j.id,operation,status,created,resource FROM jobs j LEFT JOIN job_details d ON j.id=d.id '
                              'WHERE actor=? ORDER BY j.rowid DESC LIMIT 20',
                              (actor,)).fetchall()

    @staticmethod
    def _blocked(db):
        return db.execute("SELECT j.id FROM jobs j LEFT JOIN job_details d ON j.id=d.id WHERE "
                          "status='incerta' AND reconciled IS NULL AND operation NOT IN ("
                          + ",".join("?" for _ in READ_JOBS) + ") LIMIT 1",
                          tuple(sorted(READ_JOBS))).fetchone() is not None

    def blocked(self):
        self.recover()
        with self.db() as db:
            return self._blocked(db)

    def reconcile(self, ident):
        with self.mutation(), self.db() as db:
            self._recover(db)
            row = db.execute("SELECT id FROM jobs WHERE id=? AND status='incerta'", (ident,)).fetchone()
            if row is None:
                raise ValueError('Tarefa incerta inexistente.')
            db.execute('INSERT INTO job_details (id,reconciled) VALUES (?,?) ON CONFLICT(id) DO UPDATE '
                       'SET reconciled=excluded.reconciled', (ident, int(time.time())))

    def begin_direct(self, actor, sid, nonce, operation, args, *, precondition=None):
        """Chamado sob o bloqueio de mutações, antes de invocar o serviço."""
        if operation not in DIRECT:
            raise ValueError('Operação imediata inválida.')
        ident = uuid4().hex
        resource = args[0] if args and isinstance(args[0], str) else None
        target = args[1] if operation in ('atualizar_aula', 'submeter_pedido') and len(args) > 1 else None
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            self._recover(db)
            if self._blocked(db) or db.execute(
                'SELECT 1 FROM used_forms WHERE sid=? AND nonce=?', (sid, nonce)
            ).fetchone():
                return None
            inserted = db.execute(
                'INSERT OR IGNORE INTO jobs (id,actor,sid,nonce,operation,payload,status,created) '
                "VALUES (?,?,?,?,?,'[]','execucao',?)", (ident, actor, sid, nonce, operation, int(time.time()))
            )
            if not inserted.rowcount:
                return None
            db.execute('INSERT INTO job_details (id,resource) VALUES (?,?)', (ident, resource))
            db.execute('INSERT INTO direct_intents VALUES (?,?,?)', (ident, target, precondition))
        return ident

    def end_direct(self, ident, status, *, code=None, message=None, result=None):
        with self.db() as db:
            db.execute("UPDATE jobs SET status=?, code=?, message=?, result=? WHERE id=? AND status='execucao'",
                       (status, code, message, json.dumps(result, ensure_ascii=False), ident))

    def mutation(self):
        return worker_lock(self.path.with_suffix('.mutation.lock'))

    @staticmethod
    def _recover(db):
        # A aquisição do bloqueio garante que execuções anteriores já não o detêm.
        db.execute("UPDATE jobs SET status='incerta', message=?, code=409, payload='[]' WHERE status='execucao'",
                   (UNCERTAIN,))

    def recover(self):
        try:
            with self.mutation(), self.db() as db:
                self._recover(db)
        except BlockingIOError:
            return False
        return True

    def run_one(self, sessions, contas, service):
        try:
            with self.mutation():
                return self._work(sessions, contas, service)
        except BlockingIOError:
            return False

    def _work(self, sessions, contas, service):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            self._recover(db)
            job = db.execute("SELECT * FROM jobs WHERE status='pendente' ORDER BY rowid LIMIT 1").fetchone()
            if not job:
                return False
            blocked = self._blocked(db)
            db.execute("UPDATE jobs SET status='execucao' WHERE id=?", (job['id'],))
        result, message, code, status = None, None, None, 'concluida'
        try:
            if job['operation'] not in READ_JOBS and blocked:
                raise ConflitoAtualizacao('Escritas suspensas até à reconciliação.')
            record = sessions.get_key(job['sid'])
            if not record or contas.principal(record['token']).pessoa != job['actor']:
                raise NaoAutenticado('Sessão revogada.')
            args, kwargs = json.loads(job['payload'])
            operation, token = job['operation'], record['token']
            output = None
            if operation == 'avaliar_publicar':
                contas.exigir(token, Acao.AVALIAR)
                output = service.avaliacao_reutilizavel(token, *args, **kwargs)
            if output is None:
                if operation == 'comparar_variantes':
                    output = service.capturar_comparacao(token, *args)
                else:
                    output = getattr(service, operation)(token, *args, **kwargs)
            if not isinstance(output, dict) or (operation in REQUIRED_RESULT and
                                                (not isinstance(output.get(REQUIRED_RESULT[operation]), str)
                                                 or not output[REQUIRED_RESULT[operation]].strip())):
                raise EscritaIncerta('Resposta de operação incompleta.')
            if operation == 'comparar_variantes' and (
                not isinstance(output.get('diferencas'), list) or len(output['diferencas']) != output.get('alteradas')
                or not all(output.get(key) for key in ('sha256_esquerda','sha256_direita','esquerda','direita','horario'))
            ):
                raise EscritaIncerta('Comparação sem prova de conteúdo completa.')
            if operation == 'estado_variante' and (output.get('versao') != args[0]
                    or not isinstance(output.get('etag'), str) or len(output['etag']) != 64
                    or output.get('estado') not in ('rascunho','proposta','em-vigor','arquivada')):
                raise ValueError('Captura de variante incompleta.')
            result = output if operation in ('comparar_variantes', 'estado_variante') else {
                key: output[key] for key in ('id', 'versao', 'execucao', 'pedido') if key in output
            }
        except (EscritaIncerta, AuditoriaIncerta):
            status, code, message = 'incerta', 409, UNCERTAIN
        except (NaoAutenticado, NaoAutorizado):
            status, code, message = 'falhou', 403, 'A sessão expirou ou deixou de autorizar a operação.'
        except ConflitoAtualizacao:
            status, code, message = 'falhou', 409, 'O recurso mudou. Consulte o estado atual antes de voltar a decidir.'
        except ValueError as exc:
            if uncertain_error(exc):
                status, code, message = 'incerta', 409, UNCERTAIN
            else:
                status = 'falhou'
                code, message = invalid(exc)
        except FusekiError:
            status, code, message = 'incerta', 503, 'Ligação indisponível. ' + UNCERTAIN
        except Exception:
            status, code, message = 'incerta', 500, UNCERTAIN
        with self.db() as db:
            if status == 'concluida' and job['operation'] == 'comparar_variantes':
                differences = result.pop('diferencas')
                db.executemany('INSERT INTO structural_rows VALUES (?,?,?)',
                               ((job['id'], i, json.dumps(row, ensure_ascii=False))
                                for i, row in enumerate(differences)))
                result['captura'] = int(time.time())
            db.execute('UPDATE jobs SET status=?, result=?, message=?, code=?, payload=? WHERE id=?',
                       (status, json.dumps(result, ensure_ascii=False), message, code, '[]', job['id']))
        return True


@contextmanager
def worker_lock(path):
    """Um bloqueio do SO por ambiente é libertado também após uma interrupção."""
    with Path(path).open('a+b') as stream:
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (11, 13, 36):
                raise
            raise BlockingIOError('Outra operação está em execução.') from exc
        yield
