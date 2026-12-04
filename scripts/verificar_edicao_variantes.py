"""6C: demonstração isolada de edição e diferenças; exige dataset efémero vazio."""
import json, secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from rdflib import RDF, Literal
if __package__:
    from .verificar_criacao_variantes import IsolatedClient, TEST_URL, fixture, all_rows, require, V, ROOM
    from .servicos_variantes import ADS, snapshot, ordered, triple, equivalent
    from .servicos_atualizacao import REG, AUD, ConflitoAtualizacao
    from .autenticacao import Contas, NaoAutorizado
    from .servicos_autorizados import ServicosAutorizados
    from .bases_variantes import inspect,plan
    from .modelo_ontologia import load_model
    from .validar_integridade_versoes import validate_versions
else:
    from verificar_criacao_variantes import IsolatedClient, TEST_URL, fixture, all_rows, require, V, ROOM
    from servicos_variantes import ADS, snapshot, ordered, triple, equivalent
    from servicos_atualizacao import REG, AUD, ConflitoAtualizacao
    from autenticacao import Contas, NaoAutorizado
    from servicos_autorizados import ServicosAutorizados
    from bases_variantes import inspect,plan
    from modelo_ontologia import load_model
    from validar_integridade_versoes import validate_versions

ROOM2=ADS['6c-demo-room']; TEACHER=ADS['6c-demo-teacher']

def verify(source):
    if source.ask('ASK { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }'):
        raise ValueError('Dataset de teste não vazio; reiniciar apenas o servidor efémero.')
    seed=fixture()|{(ROOM2,RDF.type,ADS.Sala),(ROOM2,ADS.capacidadeNormal,Literal(40)),(TEACHER,RDF.type,ADS.Professor)}
    source.update('INSERT { '+'\n'.join(map(triple,ordered(seed)))+' } WHERE { FILTER NOT EXISTS { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } } }')
    before=all_rows(source); require(equivalent(before,seed),'Dados de teste divergentes.')
    base=inspect(source,V); initial=snapshot(source,V)
    with TemporaryDirectory(prefix='ads-6c-demo-') as tmp:
        c=Contas(Path(tmp)/'demo.sqlite3'); pw=secrets.token_urlsafe(24)
        c.bootstrap('demo-admin',pw); admin=c.login('demo-admin',pw)
        for name,role in [('demo-a','utilizador'),('demo-b','utilizador'),('demo-gestor','responsavel_horarios')]: c.criar(admin,name,pw,[role])
        ta,tb,tm=[c.login(name,pw) for name in ('demo-a','demo-b','demo-gestor')]
        svc=ServicosAutorizados(c,source)
        va=svc.criar_variante(ta,str(V),nome='Variante A — edição')['versao']; vb=svc.criar_variante(tb,str(V),nome='Variante B — edição')['versao']
        pa={str(o):str(a) for o,_,a in plan(base,va)}; pb={str(o):str(a) for o,_,a in plan(base,vb)}
        o1,o2,_=sorted(pa); a,b=pa[o1],pb[o2]
        require(svc.comparar_variantes(ta,va,vb)['alteradas']==0,'Variantes iniciais diferentes.')
        etag=svc.estado_edicao(ta,va,a)['etag']; original_b=snapshot(source,ADS[vb.split('#')[-1]])
        denied=0
        for token,change in ((tb,{'sala':str(ROOM2)}),(ta,{'docentes':[str(TEACHER)]})):
            try: svc.atualizar_aula(token,va,a,etag=etag,alteracoes=change)
            except NaoAutorizado: denied+=1
            else: raise RuntimeError('Alteração não autorizada.')
        svc.atualizar_aula(ta,va,a,etag=etag,alteracoes={'sala':str(ROOM2)})
        require(snapshot(source,ADS[vb.split('#')[-1]])==original_b,'Edição afetou outra variante.')
        try: svc.atualizar_aula(ta,va,a,etag=etag,alteracoes={'inicio':'14:00','fim':'15:30'})
        except ConflitoAtualizacao: stale=1
        else: raise RuntimeError('ETag desatualizado aceite.')
        svc.atualizar_aula(tb,vb,b,etag=svc.estado_edicao(tb,vb,b)['etag'],alteracoes={'inicio':'14:00','fim':'15:30'})
        svc.atualizar_aula(tm,va,a,etag=svc.estado_edicao(tm,va,a)['etag'],alteracoes={'docentes':[str(TEACHER)]})
        diff=svc.comparar_variantes(ta,va,vb,limite=1); next_page=svc.comparar_variantes(ta,va,vb,pagina=2,limite=1)
        require(diff['alteradas']==2 and diff['iguais']==1 and diff['tem_seguinte'] and not next_page['tem_seguinte'] and diff['diferencas'][0]['ocorrencia']!=next_page['diferencas'][0]['ocorrencia'],'Diferenças ou paginação divergentes.')
        require(diff['por_campo']=={'horaFim':1,'horaInicio':1,'lecionadaPor':1,'ocorreEm':1},'Campos divergentes.')
        require(svc.comparar_variantes(ta,str(V),va)['alteradas']==1 and svc.comparar_variantes(tb,str(V),vb)['alteradas']==1,'Diferenças da origem divergentes.')
        after=all_rows(source); require({t for t in after if t[0] in {x[0] for x in before}}==before and snapshot(source,V)==initial and inspect(source,V)==base,'Original alterado.')
        events={r.e for r in source.select(f'SELECT DISTINCT ?e WHERE {{ GRAPH {REG.n3()} {{ ?e a {AUD.Atualizacao.n3()} }} }}')}
        require(len(events)==3,'Auditoria incompleta.')
        g=load_model()
        for t in after: g.add(t)
        issues=validate_versions(g); require(not issues,'Diagnósticos de versões: '+str(issues))
        return {'dados':'EXCLUSIVAMENTE SINTETICOS','variantes':2,'ocorrencias':3,'alteradas':2,'iguais':1,
                'por_campo':diff['por_campo'],'operacoes_recusadas':denied,'etag_desatualizado_recusado':stale,
                'eventos_atualizacao':len(events),'original':'preservado','diagnosticos_versoes':0,'paginacao':'confirmada'}

if __name__=='__main__':
    print('Destino exclusivo: '+TEST_URL,flush=True)
    try: print(json.dumps(verify(IsolatedClient()),ensure_ascii=False,indent=2))
    except (ValueError,RuntimeError,OSError) as exc: raise SystemExit('ERRO: '+str(exc)+' Não repetir sem verificar o estado; não apagar /ads.')
