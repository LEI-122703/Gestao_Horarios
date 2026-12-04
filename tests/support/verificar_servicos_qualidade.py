"""Demonstração 7E exclusivamente no dataset de teste vazio."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from secrets import token_urlsafe
from .verificar_comparacao_qualidade import prepare, IsolatedStore, TEST_URL, all_rows, require, pub
from scripts.autenticacao import Contas, NaoAutorizado
from scripts.servicos_autorizados import ServicosAutorizados


def verify(source):
    with TemporaryDirectory(prefix='ads-7e-') as tmp:
        path=Path(tmp);data=prepare(source,path)
        accounts=Contas(path/'quality.sqlite3');pw=token_urlsafe(24)
        accounts.bootstrap('quality-admin',pw);admin=accounts.login('quality-admin',pw)
        for name,role in [('quality-user','utilizador'),('quality-manager','responsavel_horarios')]: accounts.criar(admin,name,pw,[role])
        user=accounts.login('quality-user',pw);manager=accounts.login('quality-manager',pw)
        svc=ServicosAutorizados(accounts,source,avaliacoes_root=path/'avaliacoes',politicas_root=path/'pol-auth')
        frozen=all_rows(source);entries=pub.read_registry(source)
        denied=0
        for fn in (lambda:svc.politicas_qualidade(admin),lambda:svc.registar_politica_qualidade(user,data['history'][0]['configuracao'],revisao_esperada=0,anterior_sha256=None)):
            try:fn()
            except NaoAutorizado:denied+=1
            else:raise AssertionError('Autorização indevida.')
        head=None
        for row in data['history']:
            saved=svc.registar_politica_qualidade(manager,row['configuracao'],revisao_esperada=row['revisao']-1,anterior_sha256=head);head=saved['sha256']
        ids=[pub.RUN_PREFIX+x.name for x in data['paths']]
        metrics=svc.indicadores_qualidade(user,ids[0]);require(metrics['ocorrencias']==10,'Indicadores divergentes.')
        strict=svc.comparar_qualidade(user,ids,revisao=1);partial=svc.comparar_qualidade(manager,ids,revisao=2)
        require(not strict['relatorio']['comparavel'] and partial['relatorio']['comparavel'],'Políticas divergentes.')
        reopened=ServicosAutorizados(Contas(path/'quality.sqlite3'),source,avaliacoes_root=path/'avaliacoes',politicas_root=path/'pol-auth')
        require(reopened.relatorio_qualidade(user,partial['id'])==partial,'Relatório não persistido.')
        require(len(reopened.historico_qualidade(user)['itens'])==2,'Histórico divergente.')
        require(all_rows(source)==frozen and pub.read_registry(source)==entries,'RDF alterado.')
        return {'dados':'EXCLUSIVAMENTE SINTETICOS','politicas':2,'avaliacoes':2,'ocorrencias':10,'operacoes_recusadas':denied,'relatorios_persistidos':2,'politica_estrita':'recusada','politica_parcial':'aceite','pontuacoes':[r['pontuacao']['percentagem'] for r in partial['relatorio']['classificacao']],'reabertura_sqlite':'confirmada','escritas_rdf_durante_qualidade':0}

if __name__=='__main__':
    print('Destino exclusivo: '+TEST_URL,flush=True)
    try: print(json.dumps(verify(IsolatedStore()),ensure_ascii=False,indent=2))
    except (ValueError,RuntimeError,OSError) as exc: raise SystemExit('ERRO: '+str(exc)+' Não repetir sem verificar o estado; não apagar /ads.')
