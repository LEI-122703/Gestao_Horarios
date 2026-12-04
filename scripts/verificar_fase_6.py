"""6F: auditar referência e testar variantes numa cópia exclusiva de 3031.

A origem 3030 é só leitura; nunca se publica no dataset histórico. O destino
3031 tem de estar vazio e sob controlo exclusivo do operador. Sem retries,
DROP ou CLEAR. Um erro de escrita exige inspeção/reinício do teste isolado.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
from io import TextIOWrapper
import json
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.request import Request
from urllib.parse import urlencode
from rdflib import BNode, Graph, RDF, URIRef
from rdflib.compare import to_isomorphic
from rdflib.plugins.parsers.ntriples import W3CNTriplesParser
import rdflib

if __package__:
    from .cliente_fuseki import FusekiClient, BASE_URL
    from .verificar_avaliacoes_variantes import IsolatedStore, TEST_URL, CONFIG
    from .verificar_bases_variantes import verify as bases
    from .importar_fuseki import EXPECTED
    from .bases_variantes import ADS, inspect, plan
    from .servicos_variantes import canonical, REG as CREATE_REG, AUD as CREATE_AUD
    from .servicos_autorizados import ServicosAutorizados
    from .autenticacao import Contas, NaoAutorizado
    from .servicos_atualizacao import term
    from . import publicar_avaliacoes_fuseki as pub
else:
    from cliente_fuseki import FusekiClient, BASE_URL
    from verificar_avaliacoes_variantes import IsolatedStore, TEST_URL, CONFIG
    from verificar_bases_variantes import verify as bases
    from importar_fuseki import EXPECTED
    from bases_variantes import ADS, inspect, plan
    from servicos_variantes import canonical, REG as CREATE_REG, AUD as CREATE_AUD
    from servicos_autorizados import ServicosAutorizados
    from autenticacao import Contas, NaoAutorizado
    from servicos_atualizacao import term
    import publicar_avaliacoes_fuseki as pub

MAX_REQUEST_BYTES = 32 * 1024 * 1024  # limite conservador da auditoria, não limite oficial de Jena
HISTORICAL = str(ADS)+'versaohorario-csv-iscte-2022-2023-'
IDENTITY_HASHES = {
    's1':'a0c98702097f50100144c72acd5dba92fb3c2220ae5e683050de83b5d8a9106f',
    's2':'734fea868a4b07c1eeab1b3d5db5788d84d09a10ca9d40562ccc9f89bfe334e9',
    'indeterminado':'dc47d98c7f1fd259ef0364a59beb663fd432a64af85527fb601a028e6e8fc6b1',
}
RUNS = {pub.RUN_PREFIX+'r02-180':1228, pub.RUN_PREFIX+'r02-240':875}
# Referência observada no Fuseki Windows, na execução 6F.1 comunicada pelo operador.
OBSERVED_6F1 = {'triplos':636365,
    'sha256_sem_nos_anonimos':'18822144ca490ecc5b5e214b650a5752ee93323789d3c6207532e1577bf01871',
    'triplos_com_nos_anonimos':786,
    'digest_anonimos':'44277853407189524610084243661321424183991730209392895169666691117969882321011802'}


def require(ok, message):
    if not ok: raise ValueError(message)


def log(message): print(message, flush=True)


@dataclass
class Scan:
    ground: Counter
    anonymous: Graph
    unexpected: int
    count: int

    def fingerprint(self):
        h=hashlib.sha256()
        for key,n in sorted(self.ground.items()):
            h.update(key); h.update(n.to_bytes(8,'big'))
        b=to_isomorphic(self.anonymous).graph_digest()
        return {'triplos':self.count,'sha256_sem_nos_anonimos':h.hexdigest(),
                'triplos_com_nos_anonimos':len(self.anonymous),'digest_anonimos':str(b)}


def scan(path, *, baseline=None, allowed=()):
    """Comparar multiconjuntos de valores RDF; nós anónimos por isomorfismo.
    Os novos triplos têm de ter sujeito explicitamente permitido.
    """
    allowed={str(x) for x in allowed}
    data=Scan(Counter(),Graph(),0,0)
    class Sink:
        def triple(self,s,p,o):
            data.count+=1
            if any(isinstance(t,BNode) for t in (s,p,o)):
                data.anonymous.add((s,p,o)); return
            key=hashlib.sha256(canonical([pub.term_key(t) for t in (s,p,o)]).encode('utf-8')).digest()
            data.ground[key]+=1
            if baseline is not None and data.ground[key]>baseline.ground[key] and str(s) not in allowed:
                data.unexpected+=1
    old=rdflib.NORMALIZE_LITERALS
    try:
        rdflib.NORMALIZE_LITERALS=False
        with Path(path).open('r',encoding='utf-8') as f: W3CNTriplesParser(Sink()).parse(f)
    finally: rdflib.NORMALIZE_LITERALS=old
    return data


def preserved(before,after,*,exact=False):
    require(not (before.ground-after.ground),'Triplos originais removidos ou alterados.')
    require(len(before.anonymous)==len(after.anonymous) and to_isomorphic(before.anonymous)==to_isomorphic(after.anonymous),
            'Subgrafo com nós anónimos alterado.')
    require(not after.unexpected,'Novos triplos em sujeitos não autorizados.')
    if exact: require(before.ground==after.ground and before.count==after.count,'Grafo não é uma cópia equivalente.')


def download(client, *, isolated, path, graph=None):
    # Só GET; o endpoint não é recebido da linha de comandos.
    url=TEST_URL if isolated else BASE_URL
    suffix='default' if graph is None else urlencode({'graph':str(pub.graph_iri(graph))})
    req=Request(url+'/data?'+suffix,headers={'Accept':'application/n-triples'},method='GET')
    with client.opener.open(req,timeout=client.timeout) as response, Path(path).open('xb') as f:
        require(response.headers.get_content_type()=='application/n-triples','Graph Store não devolveu N-Triples.')
        while chunk:=response.read(1024*1024): f.write(chunk)


class ScaleStore(IsolatedStore):
    def __init__(self):
        super().__init__(); self.timeout=600; self.max_query=0; self.max_update=0
    def _post(self,path,text,content_type,accept=None):
        size=len(text.encode('utf-8'))
        if size>MAX_REQUEST_BYTES: raise ValueError(f'Pedido isolado de {size} bytes excede a guarda de auditoria; otimizar antes de repetir.')
        if path=='/query': self.max_query=max(self.max_query,size)
        elif path=='/update': self.max_update=max(self.max_update,size)
        if size>1024*1024: log(f'Pedido {path} isolado: {size/1024/1024:.1f} MiB')
        return super()._post(path,text,content_type,accept)
    def construct_triples(self,query):
        data=query.encode('utf-8'); size=len(data)
        require(size<=MAX_REQUEST_BYTES and query.startswith('CONSTRUCT '),'CONSTRUCT inválido ou demasiado grande.')
        self.max_query=max(self.max_query,size)
        req=Request(TEST_URL+'/query',data=data,method='POST',headers={
            'Content-Type':'application/sparql-query','Accept':'application/n-triples'})
        class Sink:
            def __init__(self):self.rows=set()
            def triple(self,s,p,o):self.rows.add((s,p,o))
        sink=Sink();old=rdflib.NORMALIZE_LITERALS
        try:
            rdflib.NORMALIZE_LITERALS=False
            with self.opener.open(req,timeout=self.timeout) as response:
                require(response.headers.get_content_type()=='application/n-triples','CONSTRUCT não devolveu N-Triples.')
                W3CNTriplesParser(sink).parse(TextIOWrapper(response,encoding='utf-8'))
        finally: rdflib.NORMALIZE_LITERALS=old
        return sink.rows
    def stage_upload(self,graph,path):
        require(self.allow_update,'Backend de leitura.')
        from re import fullmatch
        require(fullmatch(r'urn:ads:6f:preparacao:[0-9a-f]{32}',str(graph)) is not None,'Grafo de preparação inválido.')
        n=Path(path).stat().st_size
        self.max_stage=max(getattr(self,'max_stage',0),n)
        log(f'Preparação Graph Store: {n/1024/1024:.1f} MiB')
        # Enviar N-Triples em fluxo, sem parser SPARQL nem cópia gigante em memória.
        with Path(path).open('rb') as body:
            req=Request(TEST_URL+'/data?'+urlencode({'graph':str(graph)}),data=body,method='POST',
                        headers={'Content-Type':'application/n-triples','Content-Length':str(n)})
            with self.opener.open(req,timeout=self.timeout) as response: response.read()
    def stage_fingerprint(self,graph):
        from re import fullmatch
        require(fullmatch(r'urn:ads:6f:preparacao:[0-9a-f]{32}',str(graph)) is not None,'Grafo de preparação inválido.')
        req=Request(TEST_URL+'/data?'+urlencode({'graph':str(graph)}),headers={'Accept':'application/n-triples'})
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'stage.nt'
            with self.opener.open(req,timeout=self.timeout) as response,path.open('wb') as out:
                require(response.headers.get_content_type()=='application/n-triples','Resposta não N-Triples.')
                while chunk:=response.read(1024*1024): out.write(chunk)
            return pub.fingerprint(path)
    def seed(self,path):
        require(not self.ask('ASK { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }'),
                'Dataset 3031 não vazio; não serão enviadas escritas.')
        req=Request(TEST_URL+'/data?default',data=Path(path).read_bytes(),method='POST',
                    headers={'Content-Type':'application/n-triples'})
        with self.opener.open(req,timeout=self.timeout) as response: response.read()


def count(source,pattern):
    return int(next(iter(source.select('SELECT (COUNT(*) AS ?n) WHERE { '+pattern+' }'))).n)


def history(source):
    entries,revisions=pub.read_registry(source); pub.check_graphs(source,entries)
    require(set(entries)==set(RUNS) and len(revisions)==2,'Histórico 4F divergente.')
    require(pub.graphs(source)=={str(pub.REG)}|{e['grafo'] for e in entries.values()},'Grafos históricos inesperados.')
    for run,n in RUNS.items():
        require(pub.results(source,run)['regras']['R02']['Violação']==n,'Violação histórica divergente.')
    return entries,revisions


def historical_counts(source):
    values={'triplos':count(source,'?s ?p ?o')}
    for key,cls in {'aulas':'Aula','ocorrencias':'OcorrenciaAula','professores':'Professor','atividades':'AtividadeDocente',
                    'versoes':'VersaoHorario','violacoes_capacidade':'ViolacaoCapacidade'}.items():
        values[key]=count(source,f'?s a {term(ADS[cls])}')
    values['horarios']=count(source,'{ SELECT DISTINCT ?s WHERE { VALUES ?c { '+term(ADS.Horario)+' '+term(ADS.HorarioImportacaoIndeterminada)+' } ?s a ?c } }')
    require(values==EXPECTED,'Contagens históricas divergentes: '+str(values))
    return values


def workflow(source,original,*,expected,root,cycle=False):
    """Uma variante completa; usa os serviços de produção, não atalhos RDF."""
    base=inspect(source,original); require(len(base.membros)==expected,'Dimensão de origem divergente.')
    accounts=Contas(root/'contas.sqlite3'); pw=secrets.token_urlsafe(24)
    accounts.bootstrap('audit-admin',pw); admin=accounts.login('audit-admin',pw)
    accounts.criar(admin,'audit-author',pw,['utilizador']); accounts.criar(admin,'audit-manager',pw,['responsavel_horarios'])
    author,manager=[accounts.login(n,pw) for n in ('audit-author','audit-manager')]
    svc=ServicosAutorizados(accounts,source,avaliacoes_root=root/'avaliacoes')
    timings={}; t=perf_counter(); log(f'Criar variante completa: {expected} aulas')
    r=svc.criar_variante(author,original,nome='AUDITORIA 6F — variante isolada')
    v=r['versao']; timings['criacao_s']=round(perf_counter()-t,3); log(f'Criação confirmada: {v}; {timings["criacao_s"]} s')
    mapping=plan(base,v); allowed={v,r['autor']}|{str(a) for _,_,a in mapping}
    require(r['aulas']==expected and svc.consultar(author,'aulas',filtros={'versao':v},limite=1,total=True)['total']==expected,'Cópia incompleta.')
    t=perf_counter(); d=svc.comparar_variantes(author,original,v)
    require(d['alteradas']==0 and d['iguais']==expected,'Cópia inicial difere da origem.')
    timings['comparacao_inicial_s']=round(perf_counter()-t,3)
    a=str(mapping[0][2]); state=svc.estado_edicao(author,v,a)
    # Escolher valores seguramente distintos dos atuais, mesmo que estejam em falta.
    change={'inicio':'00:01:00','fim':'00:02:00'}
    if any('00:01:00' in s for s in state['campos']['inicio']) or any('00:02:00' in s for s in state['campos']['fim']):
        change={'inicio':'00:03:00','fim':'00:04:00'}
    t=perf_counter(); svc.atualizar_aula(author,v,a,etag=state['etag'],alteracoes=change)
    d=svc.comparar_variantes(author,original,v,limite=1)
    require(d['alteradas']==1 and d['iguais']==expected-1 and d['por_campo']=={'horaFim':1,'horaInicio':1},'Diferenças depois da edição divergentes.')
    require(d['diferencas'][0]['aula_direita']==a,'Ocorrência alterada divergente.')
    timings['edicao_e_comparacao_s']=round(perf_counter()-t,3)
    require(count(source,f'GRAPH {term(CREATE_REG)} {{ ?e a {term(CREATE_AUD.Criacao)} }}')==1,'Evento de criação em falta.')
    result={'versao':v,'autor':r['autor'],'aulas':expected,'ocorrencias_alteradas':1,'ocorrencias_iguais':expected-1,'tempos':timings}
    if cycle:
        log('Submeter e avaliar a variante isolada (R01 e R07).')
        t=perf_counter(); svc.submeter_variante(author,v,etag=svc.estado_variante(author,v)['etag'])
        cfg=svc.registar_configuracao(manager,CONFIG,anterior_sha256=None)
        run=svc.avaliar_publicar(manager,v,revisao=1)
        results=svc.resultados_avaliacao(author,run['execucao'])['regras']
        require(set(results)=={'R01','R07'} and all(sum(x.values())==expected for x in results.values()),'Cobertura de avaliação divergente.')
        entries,revs=pub.read_registry(source); pub.check_graphs(source,entries)
        require(len(entries)==1 and revs==[cfg],'Histórico da variante divergente.')
        dest=root/'avaliacoes'/'execucoes'/run['execucao'].removeprefix(pub.RUN_PREFIX)
        require(pub.verify(source,dest)['verificacao']=='equivalente','Pacote da variante divergente.')
        svc.publicar_versao(manager,v,etag=svc.estado_variante(manager,v)['etag'])
        result['estado']=svc.estado_variante(manager,v)['estado']; require(result['estado']=='em-vigor','Publicação divergente.')
        result['avaliacao']=results; timings['ciclo_e_avaliacao_s']=round(perf_counter()-t,3)
    return result,allowed


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ambito',choices=('s1','s2'),default='s2',help='s1: 25849 aulas; s2: 33 aulas')
    parser.add_argument('--ciclo',action='store_true',help='inclui submissão, avaliação R01/R07 e entrada em vigor; mais pesado')
    args=parser.parse_args()
    source=FusekiClient(timeout=600); target=ScaleStore()
    log('Origem SÓ LEITURA: '+BASE_URL+' | destino exclusivo: '+TEST_URL)
    require(not target.ask('ASK { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }'),'Dataset de teste não vazio; nenhuma escrita.')
    with TemporaryDirectory(prefix='ads-6f-') as tmp:
        root=Path(tmp); start=perf_counter()
        log('A confirmar contagens e identidades históricas (3030).')
        historical_counts(source); refs=bases(source)
        require(all(refs[k]['sha256_identidades_ambito']==h for k,h in IDENTITY_HASHES.items()),'Identidades históricas divergentes de 6A.')
        registry=history(source)
        log('A verificar as impressões digitais das duas avaliações 4F.')
        for i,entry in enumerate(registry[0].values()):
            f=root/f'publicacao-{i}.nt'; download(source,isolated=False,path=f,graph=entry['grafo'])
            require(pub.fingerprint(f)==entry['impressao'],'Impressão de publicação histórica divergente.'); f.unlink()
        log('A exportar e calcular a impressão digital do grafo padrão original.')
        f=root/'original.nt'; download(source,isolated=False,path=f); original=scan(f)
        require(original.count==EXPECTED['triplos'],'Exportação histórica incompleta.')
        reference_fp=original.fingerprint()
        require(reference_fp==OBSERVED_6F1,'Referência histórica diverge da observação 6F.1; investigar sem escrever.')
        log('Referência histórica e duas avaliações verificadas; a carregar cópia isolada.')
        target.seed(f); log('A verificar a equivalência integral da cópia.')
        copy=root/'copia.nt'; download(target,isolated=True,path=copy)
        preserved(original,scan(copy,baseline=original),exact=True); copy.unlink()
        expected=25849 if args.ambito=='s1' else 33
        result,allowed=workflow(target,HISTORICAL+args.ambito+'-original',expected=expected,root=root,cycle=args.ciclo)
        after=root/'copia-final.nt'; download(target,isolated=True,path=after)
        final=scan(after,baseline=original,allowed=allowed); preserved(original,final)
        require(count(target,f'?s a {term(ADS.Aula)}')==EXPECTED['aulas']+expected,'Número de representações divergente.')
        require(count(target,f'?s a {term(ADS.OcorrenciaAula)}')==EXPECTED['ocorrencias'],'Ocorrências indevidamente duplicadas.')
        require(count(target,f'?s a {term(ADS.VersaoHorario)}')==4,'Número de versões divergente.')
        require(not any(g.startswith('urn:ads:6f:preparacao:') for g in pub.graphs(target)), 'Preparação residual.')
        log('Cópia final verificada; a confirmar a origem histórica.')
        historical_counts(source); require(history(source)==registry,'Registo histórico alterado.')
        for i,entry in enumerate(registry[0].values()):
            f=root/f'publicacao-final-{i}.nt'; download(source,isolated=False,path=f,graph=entry['grafo'])
            require(pub.fingerprint(f)==entry['impressao'],'Conteúdo de publicação histórica alterado.'); f.unlink()
        end=root/'original-final.nt'; download(source,isolated=False,path=end)
        preserved(original,scan(end,baseline=original),exact=True)
        print(json.dumps({'ambito':args.ambito,'dados':'copia temporaria dos dados historicos; contas sinteticas',
                          'original':reference_fp,'triplos_copia_final':final.count,
                          'ocorrencias_permanentes':26019,'representacoes_total':26019+expected,
                          'historico_avaliacoes':'preservado','originais':'preservados','resultado':result,
                          'maior_query_bytes':target.max_query,'maior_update_bytes':target.max_update,
                          'maior_preparacao_nt_bytes':getattr(target,'max_stage',0),
                          'tempo_total_s':round(perf_counter()-start,3)},ensure_ascii=False,indent=2),flush=True)
        log(f'Fase 6F: {args.ambito} e preservação verificados na cópia isolada; nenhuma escrita em /ads.')

if __name__=='__main__':
    try: main()
    except (ValueError,RuntimeError,OSError) as exc:
        raise SystemExit('ERRO: '+str(exc)+' Não repetir escrita; conservar /ads, verificar apenas 3031.')
