"""Demonstração de ciclo de vida exclusivamente em Fuseki efémero 3031."""
import json,secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from rdflib import RDF
if __package__:
    from .verificar_criacao_variantes import TEST_URL,IsolatedClient,fixture,V,all_rows,require
    from .servicos_variantes import ADS,triple,ordered,equivalent,snapshot
    from .servicos_ciclo_versoes import AUD,REG,PROPOSTA,VIGOR,ARQUIVADA
    from .servicos_atualizacao import iri,ConflitoAtualizacao
    from .autenticacao import Contas,NaoAutorizado
    from .servicos_autorizados import ServicosAutorizados
    from .modelo_ontologia import load_model
    from .validar_integridade_versoes import validate_versions
else:
    from verificar_criacao_variantes import TEST_URL,IsolatedClient,fixture,V,all_rows,require
    from servicos_variantes import ADS,triple,ordered,equivalent,snapshot
    from servicos_ciclo_versoes import AUD,REG,PROPOSTA,VIGOR,ARQUIVADA
    from servicos_atualizacao import iri,ConflitoAtualizacao
    from autenticacao import Contas,NaoAutorizado
    from servicos_autorizados import ServicosAutorizados
    from modelo_ontologia import load_model
    from validar_integridade_versoes import validate_versions

def verify(source):
    if source.ask('ASK { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }'):
        raise ValueError('Dataset de teste não vazio; reiniciar apenas o servidor efémero.')
    seed=fixture()
    source.update('INSERT { '+'\n'.join(map(triple,ordered(seed)))+' } WHERE { FILTER NOT EXISTS { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } } }')
    before=all_rows(source); require(equivalent(before,seed),'Dados de teste divergentes.')
    with TemporaryDirectory(prefix='ads-6d-demo-') as tmp:
        c=Contas(Path(tmp)/'demo.sqlite3'); pw=secrets.token_urlsafe(24)
        c.bootstrap('demo-admin',pw); admin=c.login('demo-admin',pw)
        for name,role in [('demo-a','utilizador'),('demo-b','utilizador'),('demo-gestor','responsavel_horarios')]: c.criar(admin,name,pw,[role])
        ta,tb,tm=[c.login(name,pw) for name in ('demo-a','demo-b','demo-gestor')]
        svc=ServicosAutorizados(c,source)
        va=svc.criar_variante(ta,str(V),nome='Variante A — ciclo')['versao']; vb=svc.criar_variante(tb,str(V),nome='Variante B — ciclo')['versao']
        initial={v:snapshot(source,iri(v)) for v in (str(V),va,vb)}
        etag=svc.estado_variante(ta,va)['etag']; denied=0
        for f in (lambda:svc.submeter_variante(tb,va,etag=etag),lambda:svc.publicar_versao(tm,va,etag=etag),lambda:svc.publicar_versao(ta,va,etag=etag),lambda:svc.publicar_versao(admin,va,etag=etag)):
            try: f()
            except NaoAutorizado: denied+=1
            else: raise RuntimeError('Operação indevida aceite.')
        svc.submeter_variante(ta,va,etag=etag)
        svc.submeter_variante(tb,vb,etag=svc.estado_variante(tb,vb)['etag'])
        a=svc.estado_variante(tm,va); b=svc.estado_variante(tm,vb)
        svc.publicar_versao(tm,va,etag=a['etag'])
        try: svc.publicar_versao(tm,vb,etag=b['etag'])
        except ConflitoAtualizacao: stale=1
        else: raise RuntimeError('ETag desatualizado aceite.')
        svc.publicar_versao(tm,vb,etag=svc.estado_variante(tm,vb)['etag'])
        after=all_rows(source)
        require({t for t in after if t[0] in {x[0] for x in before}}==before,'Original alterado.')
        require(all(snapshot(source,iri(v))==rows for v,rows in initial.items()),'Aulas alteradas.')
        require(svc.estado_variante(tm,va)['estado']=='arquivada' and svc.estado_variante(tm,vb)['estado']=='em-vigor','Estados divergentes.')
        require({s for s,p,o in after if p==ADS.estadoVersao and o==VIGOR}=={iri(vb)},'Versão em vigor não única.')
        events={r.e for r in source.select(f'SELECT DISTINCT ?e WHERE {{ GRAPH {REG.n3()} {{ ?e a {AUD.Transicao.n3()} }} }}')}
        require(len(events)==4,'Auditoria incompleta.')
        g=load_model()
        for t in after:g.add(t)
        issues=validate_versions(g); require(not issues,'Diagnósticos de versões: '+str(issues))
        return {'dados':'EXCLUSIVAMENTE SINTETICOS','variantes':2,'submissoes':2,'publicacoes':2,'versoes_em_vigor':1,'variantes_arquivadas':1,'operacoes_recusadas':denied,'etag_desatualizado_recusado':stale,'eventos_transicao':len(events),'aulas':'preservadas','original':'preservado','diagnosticos_versoes':0}

if __name__=='__main__':
    print('Destino exclusivo: '+TEST_URL,flush=True)
    try: print(json.dumps(verify(IsolatedClient()),ensure_ascii=False,indent=2))
    except (ValueError,RuntimeError,OSError) as exc: raise SystemExit('ERRO: '+str(exc)+' Não repetir sem verificar o estado; não apagar /ads.')
