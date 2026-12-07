"""7E: fronteira autenticada de qualidade; RDF só leitura.
Políticas locais e relatórios SQLite, sob controlo do servidor.
"""
from pathlib import Path
import re
from time import perf_counter
from uuid import uuid4
from . import comparar_qualidade as c, indicadores_qualidade as i, politicas_qualidade as p
from . import avaliacoes_versionadas as a, publicar_avaliacoes_fuseki as pub
from .permissoes import Acao, permitido
from .autenticacao import NaoAutorizado
from .servicos_avaliacoes import LOCK, bounds, page, AuditoriaIncerta

REPORT_ID = re.compile(r'[0-9a-f]{32}\Z')
TABLE = 'qualidade_relatorios'
DDL = '''CREATE TABLE IF NOT EXISTS qualidade_relatorios (
 id TEXT PRIMARY KEY, autor TEXT NOT NULL, sha256 TEXT NOT NULL,
 revisao INTEGER NOT NULL, comparavel INTEGER NOT NULL CHECK(comparavel IN (0,1)),
 relatorio TEXT NOT NULL
)'''

class Qualidade:
    def __init__(self, contas, source, *, avaliacoes_root=None, politicas_root=None):
        self.contas=contas
        self.source=c.ReadOnly(source)
        self.packages=(Path(avaliacoes_root) if avaliacoes_root is not None else a.m.ROOT/'tmp/4f')/'execucoes'
        self.policies=Path(politicas_root) if politicas_root is not None else p.DEFAULT_ROOT

    def _actor(self, token, action, actor=None):
        current=self.contas.exigir(token,action).pessoa
        if actor is not None and current!=actor: raise NaoAutorizado('Sessão alterada.')
        return current

    def _inside(self, db, token, action, actor):
        principal=self.contas._principal(db,token)
        if principal.pessoa!=actor or not permitido(principal,action): raise NaoAutorizado('Sessão alterada ou operação não autorizada.')

    def _paths(self, ids):
        # Only exact published execution IRIs; never accept caller paths.
        entries,_=pub.read_registry(self.source);pub.check_graphs(self.source,entries)
        paths=[]
        root=self.packages.resolve()
        for run in ids:
            if run not in entries: raise ValueError('Execução não publicada.')
            path=root/run.removeprefix(pub.RUN_PREFIX)
            if path.resolve()!=path or not path.is_dir(): raise ValueError('Pacote local indisponível ou caminho inválido.')
            for name in ('manifesto.json','revisoes.json','projecao.nt','avaliacao.nt'):
                file=path/name
                if file.resolve()!=file or not file.is_file(): raise ValueError('Pacote local incompleto ou caminho inválido.')
            if a.read_json(path/'manifesto.json')!=entries[run]['manifesto']:
                raise ValueError('Manifesto local não corresponde à publicação selecionada.')
            paths.append(path)
        return paths

    @staticmethod
    def _run(value):
        if not isinstance(value,str): raise ValueError('Identificador de execução inválido.')
        return str(pub.run_iri(value))

    def politicas(self, token, *, pagina=1, limite=50):
        actor=self._actor(token,Acao.CONSULTAR);bounds(pagina,limite)
        with LOCK:
            result=page(p.history(self.policies),pagina,limite)
            self._actor(token,Acao.CONSULTAR,actor)
            return result

    def registar_politica(self, token, config, *, revisao_esperada, anterior_sha256):
        actor=self._actor(token,Acao.CONFIGURAR)
        config=p.validate_config(config)
        if type(revisao_esperada) is not int or revisao_esperada<0: raise ValueError('Revisão esperada inválida.')
        with LOCK:
            rows=p.history(self.policies)
            head=rows[-1]['sha256'] if rows else None
            if len(rows)!=revisao_esperada or anterior_sha256!=head: raise ValueError('Política desatualizada; consultar histórico.')
            with self.contas.db(write=True) as db:
                self._inside(db,token,Acao.CONFIGURAR,actor)
                self.contas.audit(db,actor,'configurar_qualidade',str(revisao_esperada+1),'iniciado')
            row=p.register(self.policies,config,expected_revision=revisao_esperada)
            try:
                with self.contas.db(write=True) as db:
                    self.contas.audit(db,actor,'configurar_qualidade',row['sha256'],'ok')
            except Exception as exc:
                raise AuditoriaIncerta('Política registada; auditoria final não confirmada. Consultar histórico, não repetir.') from exc
            return row

    def indicadores(self, token, execucao):
        actor=self._actor(token,Acao.CONSULTAR);run=self._run(execucao)
        with LOCK:
            path=self._paths([run])[0]
            result=i.calcular(path,client=self.source).resumo()
            if result['proveniencia']['execucao']!=run: raise ValueError('Execução divergente.')
            self._actor(token,Acao.CONSULTAR,actor)
            return result

    def comparar(self, token, execucoes, *, revisao):
        actor=self._actor(token,Acao.CONSULTAR)
        if not isinstance(execucoes,(list,tuple)) or not 2<=len(execucoes)<=c.MAX_PROPOSTAS: raise ValueError('Selecionar 2 a 10 execuções.')
        ids=[self._run(x) for x in execucoes]
        if len(set(ids))!=len(ids) or type(revisao) is not int or revisao<1: raise ValueError('Execuções repetidas ou revisão inválida.')
        with LOCK:
            rows=p.history(self.policies)
            if revisao>len(rows): raise ValueError('Revisão da política inexistente.')
            paths=self._paths(ids)
            start=perf_counter()
            def progress(message):
                # O trabalhador é um processo independente; não expor no HTTP.
                print(f'[QUALIDADE +{perf_counter()-start:.1f}s] {message}',flush=True)
            report=c.comparar_pacotes(self.source,paths,historico=rows,revisao=revisao,progress=progress)
            progress('A verificar a autorização e a persistir o relatório.')
            if sorted(x['execucao'] for x in report['avaliacoes'])!=sorted(ids): raise ValueError('Execuções divergentes.')
            if p.history(self.policies)[:revisao]!=rows[:revisao]: raise ValueError('Política alterada durante a comparação.')
            # Authorisation, report and audit commit in a single SQLite transaction.
            ident=uuid4().hex;sha=a.digest(report);raw=a.canonical(report)
            with self.contas.db(write=True) as db:
                self._inside(db,token,Acao.CONSULTAR,actor)
                db.execute(DDL)
                db.execute('INSERT INTO qualidade_relatorios VALUES (?,?,?,?,?,?)',(ident,actor,sha,revisao,int(report['comparavel']),raw))
                self.contas.audit(db,actor,'comparar_qualidade',ident+':'+sha,'ok' if report['comparavel'] else 'recusada')
            return {'id':ident,'autor':actor,'sha256':sha,'relatorio':report}

    @staticmethod
    def _exists(db):
        return db.execute('SELECT 1 FROM sqlite_master WHERE type=? AND name=?',('table',TABLE)).fetchone() is not None

    def historico(self, token, *, pagina=1, limite=50):
        actor=self._actor(token,Acao.CONSULTAR);offset=bounds(pagina,limite)
        with self.contas.db() as db:
            self._inside(db,token,Acao.CONSULTAR,actor)
            rows=db.execute('SELECT id,autor,sha256,revisao,comparavel FROM qualidade_relatorios ORDER BY rowid DESC LIMIT ? OFFSET ?',(limite+1,offset)).fetchall() if self._exists(db) else []
            return {'pagina':pagina,'limite':limite,'tem_seguinte':len(rows)>limite,'itens':[dict(r,comparavel=bool(r['comparavel'])) for r in rows[:limite]]}

    def relatorio(self, token, ident):
        actor=self._actor(token,Acao.CONSULTAR)
        if not isinstance(ident,str) or not REPORT_ID.fullmatch(ident): raise ValueError('Identificador de relatório inválido.')
        with self.contas.db() as db:
            self._inside(db,token,Acao.CONSULTAR,actor)
            row=db.execute('SELECT * FROM qualidade_relatorios WHERE id=?',(ident,)).fetchone() if self._exists(db) else None
            if row is None: raise ValueError('Relatório inexistente.')
            import json
            report=json.loads(row['relatorio'])
            if (not isinstance(report,dict) or report.get('esquema')!=c.SCHEMA or a.digest(report)!=row['sha256'] or report['politica']['revisao']!=row['revisao'] or int(report['comparavel'])!=row['comparavel']): raise ValueError('Relatório adulterado.')
            audit=db.execute('SELECT ator,resultado FROM auditoria WHERE acao=? AND recurso=?',('comparar_qualidade',ident+':'+row['sha256'])).fetchall()
            if len(audit)!=1 or tuple(audit[0])!=(row['autor'],'ok' if row['comparavel'] else 'recusada'): raise ValueError('Auditoria do relatório divergente.')
            return {'id':ident,'autor':row['autor'],'sha256':row['sha256'],'relatorio':report}
