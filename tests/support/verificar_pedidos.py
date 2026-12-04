"""Demonstração 8A: exclusivamente dados sintéticos, endpoint 3031."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import secrets
from rdflib import Graph, RDF, URIRef
from scripts.autenticacao import Contas, NaoAutorizado
from scripts.cenarios_pedidos import create_timetable
from scripts.modelo_ontologia import load_model, BASE as ADS
from scripts.servicos_autorizados import ServicosAutorizados
from scripts.servicos_variantes import ordered,triple,equivalent
from .verificar_criacao_variantes import IsolatedClient, TEST_URL, all_rows, require
from scripts.validar_integridade_pedidos import validate_requests
from scripts.validar_integridade_versoes import validate_versions
from scripts.servicos_atualizacao import ConflitoAtualizacao


def seed_fixture():
    g=load_model(); model=set(g); rooms,versions,lessons,o=create_timetable(g)
    return set(g)-model,rooms,versions,lessons,o


def verify(source):
    empty=' { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } '
    if source.ask('ASK { '+empty+' }'): raise ValueError('Dataset de teste não vazio; reiniciar apenas o Fuseki de teste.')
    seed,rooms,versions,lessons,o=seed_fixture()
    source.update('INSERT { '+' '.join(map(triple,ordered(seed)))+' } WHERE { FILTER NOT EXISTS { '+empty+' } }')
    before=all_rows(source); require(equivalent(before,seed),'Carga sintética divergente.')
    with TemporaryDirectory(prefix='ads-8a-') as tmp:
        c=Contas(Path(tmp)/'contas.sqlite3');pw=secrets.token_urlsafe(24)
        c.bootstrap('admin',pw);admin=c.login('admin',pw)
        for name,role in [('a','utilizador'),('b','utilizador'),('gestor','responsavel_horarios')]: c.criar(admin,'demo-'+name,pw,[role])
        a,b,manager=[c.login('demo-'+name,pw) for name in ('a','b','gestor')]
        svc=ServicosAutorizados(c,source)
        x=svc.submeter_pedido(a,str(versions[1]),str(lessons[1]),motivo='Ruído',sala_pretendida=str(rooms[2]))
        y=svc.submeter_pedido(b,str(versions[1]),str(lessons[1]),motivo='Climatização')
        denials=0
        for fn,err in [(lambda:svc.cancelar_pedido(b,x['pedido'],etag=x['etag'],motivo='Não autorizado'),NaoAutorizado),
            (lambda:svc.submeter_pedido(admin,str(versions[1]),str(lessons[1]),motivo='Não autorizado'),NaoAutorizado),
            (lambda:svc.submeter_pedido(a,str(versions[1]),str(lessons[1]),motivo='Duplicado'),ConflitoAtualizacao),
            (lambda:svc.submeter_pedido(a,str(versions[0]),str(lessons[0]),motivo='Original'),ConflitoAtualizacao)]:
            try: fn()
            except err: denials+=1
            else: raise RuntimeError('Operação indevida aceite.')
        z=svc.cancelar_pedido(a,x['pedido'],etag=x['etag'],motivo='Problema resolvido')
        require(z['estado']=='cancelado' and len(z['historico'])==2,'Cancelamento divergente.')
        require(svc.consultar_pedido(manager,y['pedido'])['estado']=='pendente','Pedido pendente alterado.')
        require(len(svc.listar_pedidos(a,meus=True)['itens'])==1,'Filtro de autoria divergente.')
        require(svc.listar_pedidos(manager,limite=1)['tem_seguinte'],'Paginação divergente.')
        after=all_rows(source); subjects={s for s,p,o in before}
        require(equivalent({t for t in after if t[0] in subjects},before),'Horário alterado.')
        g=load_model()
        for t in after: g.add(t)
        issues=validate_requests(g); require(not issues,'Diagnósticos de pedidos: '+str(issues))
        issues=validate_versions(g); require(not issues,'Diagnósticos de versões: '+str(issues))
        return {'dados':'EXCLUSIVAMENTE SINTETICOS','pedidos':2,'pendentes':1,'cancelados':1,'autores_distintos':2,
                'eventos':len(set(g.subjects(RDF.type,ADS.EventoPedido))),'operacoes_recusadas':denials,
                'paginacao':'confirmada','horarios':'preservados','diagnosticos_pedidos':0,'diagnosticos_versoes':0}

if __name__=='__main__':
    print('Destino exclusivo: '+TEST_URL,flush=True)
    try: print(json.dumps(verify(IsolatedClient()),ensure_ascii=False,indent=2))
    except (ValueError,RuntimeError,OSError) as exc: raise SystemExit('ERRO: '+str(exc)+' Não repetir sem inspeção do estado; não apagar /ads.')
