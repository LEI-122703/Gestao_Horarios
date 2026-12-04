"""6E: publicação de avaliações exclusivamente em Fuseki efémero 3031."""
import json
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request
from urllib.parse import urlencode
from urllib.error import HTTPError
from rdflib import RDF, Literal
if __package__:
    from .verificar_criacao_variantes import IsolatedClient, TEST_URL, fixture, all_rows, require, V
    from .servicos_variantes import ADS, ordered, triple, equivalent, snapshot
    from .servicos_autorizados import ServicosAutorizados
    from .autenticacao import Contas, NaoAutorizado
    from .bases_variantes import inspect, plan
    from .cliente_fuseki import FusekiError
    from . import publicar_avaliacoes_fuseki as p
    from .modelo_ontologia import load_model
else:
    from verificar_criacao_variantes import IsolatedClient, TEST_URL, fixture, all_rows, require, V
    from servicos_variantes import ADS, ordered, triple, equivalent, snapshot
    from servicos_autorizados import ServicosAutorizados
    from autenticacao import Contas, NaoAutorizado
    from bases_variantes import inspect, plan
    from cliente_fuseki import FusekiError
    import publicar_avaliacoes_fuseki as p
    from modelo_ontologia import load_model

SMALL=ADS['6e-demo-room-small']
CONFIG={'regras':{'R01':'obrigatoria','R07':'obrigatoria'},'limite_duracao':180,'equivalencias':{},'mancha':None}

class IsolatedStore(IsolatedClient):
    """Graph Store and SPARQL both hard-wired to the isolated endpoint."""
    def upload(self,graph,path):
        if not self.allow_update: raise FusekiError('Backend de leitura.')
        req=Request(TEST_URL+'/data?'+urlencode({'graph':str(p.graph_iri(graph))}),data=Path(path).read_bytes(),headers={'Content-Type':'application/n-triples'},method='POST')
        try:
            with self.opener.open(req,timeout=self.timeout) as response: response.read()
        except HTTPError as exc:
            exc.close(); raise FusekiError(f'POST teste HTTP {exc.code}') from exc
    def fingerprint(self,graph):
        req=Request(TEST_URL+'/data?'+urlencode({'graph':str(p.graph_iri(graph))}),headers={'Accept':'application/n-triples'})
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'remote.nt'
            try:
                with self.opener.open(req,timeout=self.timeout) as response, path.open('wb') as out:
                    if response.headers.get_content_type()!='application/n-triples': raise ValueError('Resposta não N-Triples.')
                    while chunk:=response.read(1024*1024): out.write(chunk)
            except HTTPError as exc:
                exc.close(); raise FusekiError(f'GET teste HTTP {exc.code}') from exc
            return p.fingerprint(path)


def seed_rows():
    # The publisher queries rule codes in the default graph. Copy only those
    # vocabulary triples, not real timetable records or anonymous OWL axioms.
    return fixture()|{(SMALL,RDF.type,ADS.Sala),(SMALL,ADS.capacidadeNormal,Literal(10))}|set(load_model().triples((None,ADS.codigoRegra,None)))


def verify(source):
    if source.ask('ASK { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }'):
        raise ValueError('Dataset de teste não vazio; reiniciar apenas o servidor efémero.')
    seed=seed_rows()
    source.update('INSERT { '+'\n'.join(map(triple,ordered(seed)))+' } WHERE { FILTER NOT EXISTS { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } } }')
    before=all_rows(source); require(equivalent(before,seed),'Dados de teste divergentes.')
    with TemporaryDirectory(prefix='ads-6e-demo-') as tmp:
        path=Path(tmp); c=Contas(path/'accounts.sqlite3'); pw=secrets.token_urlsafe(24)
        c.bootstrap('demo-admin',pw); admin=c.login('demo-admin',pw)
        for name,role in [('demo-a','utilizador'),('demo-b','utilizador'),('demo-gestor','responsavel_horarios')]: c.criar(admin,name,pw,[role])
        ta,tb,tm=[c.login(name,pw) for name in ('demo-a','demo-b','demo-gestor')]
        svc=ServicosAutorizados(c,source,avaliacoes_root=path/'avaliacoes')
        va=svc.criar_variante(ta,str(V),nome='Variante A — avaliação')['versao']; vb=svc.criar_variante(tb,str(V),nome='Variante B — avaliação')['versao']
        lesson=str(plan(inspect(source,V),va)[0][2])
        svc.atualizar_aula(ta,va,lesson,etag=svc.estado_edicao(ta,va,lesson)['etag'],alteracoes={'sala':str(SMALL)})
        cfg=svc.registar_configuracao(tm,CONFIG,anterior_sha256=None)
        denied=0
        for token in (tm,ta,admin):
            try: svc.avaliar_publicar(token,va,revisao=1)
            except NaoAutorizado: denied+=1
            else: raise RuntimeError('Avaliação indevida aceite.')
        for token,v in ((ta,va),(tb,vb)): svc.submeter_variante(token,v,etag=svc.estado_variante(token,v)['etag'])
        frozen=all_rows(source)
        runs=[svc.avaliar_publicar(tm,v,revisao=1) for v in (va,vb)]
        require(all_rows(source)==frozen,'Avaliação alterou o grafo padrão.')
        result=[svc.resultados_avaliacao(ta,r['execucao'])['regras'] for r in runs]
        require([r['R01']['Violação'] for r in result]==[1,0] and all(r['R07']['Conforme']==3 for r in result),'Resultados divergentes.')
        listing=p.listing(source); entries,_=p.read_registry(source)
        require(len(listing['execucoes'])==2 and listing['revisoes']==[cfg],'Histórico divergente.')
        for v,r in zip((va,vb),runs):
            manifest=entries[r['execucao']]['manifesto']
            require(manifest['referencia']['versao']==v and manifest['configuracao_sha256']==cfg['sha256'],'Referência ou revisão divergente.')
            dest=path/'avaliacoes'/'execucoes'/r['execucao'].removeprefix(p.RUN_PREFIX)
            require(p.verify(source,dest)['verificacao']=='equivalente','Pacote divergente.')
        found=svc.violacoes_avaliacao(tb,runs[0]['execucao'])['itens']
        require(len(found)==1 and found[0]['evidencia']['aulas']==[lesson],'Violação fora da variante.')
        require(not svc.violacoes_avaliacao(tb,runs[1]['execucao'])['itens'],'Violação indevida.')
        after=all_rows(source)
        require({t for t in after if t[0] in {x[0] for x in before}}==before,'Original alterado.')
        return {'dados':'EXCLUSIVAMENTE SINTETICOS','variantes_avaliadas':2,'revisoes':1,'avaliacoes':2,'R01_violacoes':{'A':1,'B':0},'R07_conformes':{'A':3,'B':3},'operacoes_recusadas':denied,'pacotes_verificados':2,'grafo_padrao':'preservado','original':'preservado'}

if __name__=='__main__':
    print('Destino exclusivo: '+TEST_URL,flush=True)
    try: print(json.dumps(verify(IsolatedStore()),ensure_ascii=False,indent=2))
    except (ValueError,RuntimeError,OSError) as exc: raise SystemExit('ERRO: '+str(exc)+' Não repetir sem verificar o estado; não apagar /ads.')
