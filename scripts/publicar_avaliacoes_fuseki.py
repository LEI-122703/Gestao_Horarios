"""4F.2: publicar deltas imutáveis e consultar o histórico no Fuseki local."""
import argparse
import gc
import hashlib
import json
import re
import tempfile
from datetime import timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request
from uuid import uuid4

import rdflib
from rdflib import Graph, Literal, Namespace, RDF, URIRef, XSD
from rdflib.plugins.parsers.ntriples import W3CNTriplesParser

if __package__:
    from . import avaliacoes_versionadas as a
    from .cliente_fuseki import FusekiClient, FusekiError, BASE_URL
    from .importar_fuseki import verify as verify_snapshot
else:
    import avaliacoes_versionadas as a
    from cliente_fuseki import FusekiClient, FusekiError, BASE_URL
    from importar_fuseki import verify as verify_snapshot

PUB = Namespace('urn:ads:4f:publicacao:')
REG = PUB.registo
GRAPH_PREFIX = str(PUB) + 'dados:'
RUN_PREFIX = str(a.ADS) + '4f-execucao-'
INTEGER_TYPES = {XSD.integer, XSD.positiveInteger, XSD.nonNegativeInteger, XSD.int, XSD.long,
                 XSD.short, XSD.byte, XSD.nonPositiveInteger, XSD.negativeInteger,
                 XSD.unsignedInt, XSD.unsignedLong, XSD.unsignedShort, XSD.unsignedByte}


def run_iri(value):
    value = str(value)
    if not value.startswith(RUN_PREFIX) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', value[len(RUN_PREFIX):]):
        raise ValueError('IRI de execução inválido.')
    return URIRef(value)


def graph_iri(value):
    value = str(value)
    if not value.startswith(GRAPH_PREFIX) or not re.fullmatch(r'[0-9a-f]{32}',value[len(GRAPH_PREFIX):]):
        raise ValueError('IRI de grafo inválido.')
    return URIRef(value)


def term_key(term):
    if isinstance(term, URIRef): return ['iri', str(term)]
    if not isinstance(term, Literal): raise ValueError('Delta com nó anónimo ou termo inesperado.')
    datatype = term.datatype or (RDF.langString if term.language else XSD.string)
    lexical = str(term)
    # TDB2 pode alterar a forma lexical de literais numéricos inline.
    # Comparar valor dentro do mesmo datatype, não converter entre tipos.
    if datatype in INTEGER_TYPES or datatype == XSD.decimal:
        value = Decimal(lexical)
        if not value.is_finite(): raise ValueError('Número RDF inválido.')
        lexical = format(value, 'f')
        if '.' in lexical: lexical = lexical.rstrip('0').rstrip('.')
        if value == 0: lexical = '0'
    elif datatype == XSD.boolean:
        if lexical not in ('true','false','1','0'): raise ValueError('Booleano RDF inválido.')
        lexical = 'true' if lexical in ('true','1') else 'false'
    elif datatype == XSD.dateTime and term.value is not None:
        value = term.value
        if value.tzinfo is not None: value = value.astimezone(timezone.utc)
        lexical = value.isoformat()
    return ['literal',str(datatype),(term.language or '').lower(),lexical]


class Fingerprint:
    def __init__(self):
        self.hashes=[]
        # IRIs de sujeitos/predicados repetem-se em milhões de triplos.
        # Cache local e limitada; os bytes canónicos e a multiplicidade não mudam.
        self._iri=lru_cache(maxsize=8192)(lambda value: a.canonical(['iri',value]).encode('utf-8'))
    def _encoded(self,term):
        return self._iri(str(term)) if isinstance(term,URIRef) else a.canonical(term_key(term)).encode('utf-8')
    def triple(self,s,p,o):
        raw=b'['+b','.join(self._encoded(t) for t in (s,p,o))+b']'
        self.hashes.append(hashlib.sha256(raw).digest())
    def finish(self):
        self.hashes.sort(); h=hashlib.sha256()
        for item in self.hashes: h.update(item)
        return {'triplos':len(self.hashes),'sha256_valores_rdf':h.hexdigest()}


def fingerprint_graph(graph):
    """Mesmo hash de valores RDF, para um delta já reproduzido e verificado."""
    sink=Fingerprint()
    for row in graph: sink.triple(*row)
    return sink.finish()


def fingerprint(path):
    sink=Fingerprint(); old=rdflib.NORMALIZE_LITERALS
    try:
        rdflib.NORMALIZE_LITERALS=False
        with Path(path).open('r',encoding='utf-8') as stream: W3CNTriplesParser(sink).parse(stream)
    finally: rdflib.NORMALIZE_LITERALS=old
    return sink.finish()


class Store(FusekiClient):
    def __init__(self): super().__init__(timeout=600,allow_update=True)
    def upload(self, graph, path):
        graph=graph_iri(graph)
        # POST acrescenta dados num grafo aleatório reservado a esta tentativa.
        req=Request(BASE_URL+'/data?'+urlencode({'graph':str(graph)}),data=Path(path).read_bytes(),
                    headers={'Content-Type':'application/n-triples'},method='POST')
        try:
            with self.opener.open(req,timeout=self.timeout) as response: response.read()
        except HTTPError as exc:
            exc.close(); raise FusekiError(f'Fuseki HTTP {exc.code} (POST grafo).') from exc
    def fingerprint(self, graph):
        graph=graph_iri(graph)
        req=Request(BASE_URL+'/data?'+urlencode({'graph':str(graph)}),headers={'Accept':'application/n-triples'})
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'remoto.nt'
            try:
                with self.opener.open(req,timeout=self.timeout) as response, path.open('wb') as out:
                    if response.headers.get_content_type() != 'application/n-triples':
                        raise ValueError('GET não devolveu N-Triples.')
                    while chunk:=response.read(1024*1024): out.write(chunk)
            except HTTPError as exc:
                exc.close(); raise FusekiError(f'Fuseki HTTP {exc.code} (GET grafo).') from exc
            return fingerprint(path)


def graphs(client):
    # Enumerar grafos e testar existência, em vez de enumerar todos os triplos.
    return {str(row.g) for row in client.select('SELECT DISTINCT ?g WHERE { GRAPH ?g {} FILTER EXISTS { GRAPH ?g { ?s ?p ?o } } }')}


def revision_node(number): return PUB['revisao-'+str(number)]


def read_registry(client):
    g=Graph()
    for r in client.select(f'SELECT ?s ?p ?o WHERE {{ GRAPH {REG.n3()} {{ ?s ?p ?o }} }}'): g.add(tuple(r))
    entries={}; revisions=[]; recognized=set()
    for run in g.subjects(RDF.type,PUB.Publicacao):
        run=run_iri(run)
        values={}
        for p in (PUB.grafo,PUB.manifesto,PUB.impressao):
            v=list(g.objects(run,p))
            if len(v)!=1: raise ValueError('Registo de publicação incompleto ou ambíguo.')
            values[p]=v[0];recognized.add((run,p,v[0]))
        graph=graph_iri(values[PUB.grafo]); manifest=json.loads(str(values[PUB.manifesto])); fp=json.loads(str(values[PUB.impressao]))
        if manifest['execucao']!=str(run) or fp['triplos']!=manifest['triplos_avaliacao'] or not re.fullmatch(r'[0-9a-f]{64}',fp['sha256_valores_rdf']):
            raise ValueError('Metadados de publicação divergentes.')
        if any(e['grafo']==str(graph) for e in entries.values()): raise ValueError('Grafo reutilizado no registo.')
        recognized.add((run,RDF.type,PUB.Publicacao))
        entries[str(run)]={'grafo':str(graph),'manifesto':manifest,'impressao':fp}
    for node,row in g.subject_objects(PUB.revisao):
        obj=json.loads(str(row))
        if node!=revision_node(obj['revisao']): raise ValueError('Identificador de revisão divergente.')
        recognized.add((node,PUB.revisao,row)); revisions.append(obj)
    revisions=a.validate_history(sorted(revisions,key=lambda x:x['revisao']))
    if set(g)!=recognized: raise ValueError('Triplos inesperados no registo de publicação.')
    for entry in entries.values():
        m=entry['manifesto']; rev=m['revisao']
        if type(rev) is not int or not 1<=rev<=len(revisions) or m['configuracao_sha256']!=revisions[rev-1]['sha256']:
            raise ValueError('Publicação aponta para revisão inexistente ou divergente.')
    if len(revisions)!=max((e['manifesto']['revisao'] for e in entries.values()),default=0): raise ValueError('Revisão sem publicação.')
    return entries,revisions


def check_graphs(client, entries, *, allowed=()):
    present=graphs(client); expected={e['grafo'] for e in entries.values()}
    if expected-present: raise ValueError('Grafo publicado em falta.')
    unknown={g for g in present if g.startswith(GRAPH_PREFIX)}-expected-set(allowed)
    if unknown: raise ValueError('Grafos de publicação não registados; investigar sem apagar: '+', '.join(sorted(unknown)))


def compatible(existing, incoming):
    if existing[:len(incoming)]!=incoming[:len(existing)]: raise ValueError('Histórico incompatível: bifurcação de revisões.')


def package(dest, *, replay=False):
    dest=Path(dest); a.verify_package(dest,replay=replay)
    manifest=a.read_json(dest/'manifesto.json'); run_iri(manifest['execucao'])
    rows=a.validate_history(a.read_json(dest/'revisoes.json'))
    fp=fingerprint(dest/'avaliacao.nt')
    if fp['triplos']!=manifest['triplos_avaliacao'] or manifest['diagnosticos']!=0:
        raise ValueError('Contagem ou diagnósticos do pacote divergentes.')
    return manifest,rows,fp


def register_query(run, graph, manifest, rows, fp):
    # Uma transação SPARQL: o registo fica visível só se não houver o mesmo
    # IRI de execução nem uma revisão conflitante. Não altera grafos existentes.
    triples=[(run,RDF.type,PUB.Publicacao),(run,PUB.grafo,graph),
             (run,PUB.manifesto,Literal(a.canonical(manifest))),(run,PUB.impressao,Literal(a.canonical(fp)))]
    checks=[f'FILTER NOT EXISTS {{ GRAPH {REG.n3()} {{ {run.n3()} ?p0 ?o0 }} }}',
            f'FILTER NOT EXISTS {{ GRAPH {REG.n3()} {{ ?other {PUB.grafo.n3()} {graph.n3()} }} }}',
            f'FILTER EXISTS {{ GRAPH {graph.n3()} {{ {run.n3()} a {a.ADS.ExecucaoAvaliacao.n3()} }} }}']
    for row in rows:
        node=revision_node(row['revisao']); literal=Literal(a.canonical(row))
        triples.append((node,PUB.revisao,literal))
        checks.append(f'FILTER NOT EXISTS {{ GRAPH {REG.n3()} {{ {node.n3()} {PUB.revisao.n3()} ?existing FILTER(!sameTerm(?existing,{literal.n3()})) }} }}')
    body='\n'.join(' '.join(t.n3() for t in triple)+' .' for triple in triples)
    return f'INSERT {{ GRAPH {REG.n3()} {{ {body} }} }} WHERE {{ '+ '\n'.join(checks)+' }'


def publish(client, dest, *, replay=True):
    manifest,rows,fp=package(dest,replay=replay); run=run_iri(manifest['execucao'])
    entries,existing=read_registry(client);check_graphs(client,entries);compatible(existing,rows)
    if str(run) in entries: raise ValueError('Execução já publicada; não sobrescrever. Use verificar.')
    # Confirma a projeção da mesma versão antes da publicação. Um pacote de
    # referência anterior não é silenciosamente associado a dados diferentes.
    projection=a.m.project(client,a.m.version_iri(manifest['referencia']['versao']))
    actual=hashlib.sha256(a.projection_bytes(projection)).hexdigest(); del projection; gc.collect()
    if actual!=manifest['referencia']['projecao_sha256']: raise ValueError('Projeção atual diverge da avaliação; nenhuma escrita.')
    graph=graph_iri(GRAPH_PREFIX+uuid4().hex)
    if str(graph) in graphs(client): raise ValueError('Colisão de grafo; nenhuma escrita.')
    print(f'Grafo reservado: {graph}',flush=True)
    try:
        client.upload(graph,Path(dest)/'avaliacao.nt')
        if client.fingerprint(graph)!=fp: raise ValueError('Conteúdo RDF remoto divergente.')
        client.update(register_query(run,graph,manifest,rows,fp))
        entries,existing=read_registry(client); compatible(existing,rows)
        expected={'grafo':str(graph),'manifesto':manifest,'impressao':fp}
        if entries.get(str(run))!=expected: raise ValueError('Publicação condicional recusada.')
        check_graphs(client,entries)
    except Exception as exc:
        raise ValueError(f'Publicação não confirmada em {graph}: {exc}. Não repetir nem apagar automaticamente; consultar estado.') from exc
    return {'execucao':str(run),'grafo':str(graph),'revisao':manifest['revisao'],**fp,'publicacao':'confirmada'}


def verify(client,dest,*,progress=None):
    if progress: progress('A calcular a impressão digital do ficheiro RDF local.')
    manifest,rows,fp=package(dest)
    return _verify_registered(client,manifest,rows,fp,progress=progress)


def _verify_registered(client,manifest,rows,fp,*,progress=None):
    # Só usado após package() ou replay integral com igualdade de linhas NT.
    if fp['triplos']!=manifest['triplos_avaliacao'] or manifest['diagnosticos']!=0:
        raise ValueError('Contagem ou diagnósticos do pacote divergentes.')
    if progress: progress('A verificar o registo de publicações e os grafos existentes.')
    entries,existing=read_registry(client);compatible(existing,rows);check_graphs(client,entries)
    entry=entries.get(manifest['execucao'])
    if entry is None or entry['manifesto']!=manifest or entry['impressao']!=fp: raise ValueError('Pacote não corresponde ao registo publicado.')
    if progress: progress('A descarregar e verificar integralmente o grafo RDF publicado.')
    if client.fingerprint(entry['grafo'])!=fp: raise ValueError('Conteúdo publicado divergente.')
    return {'execucao':manifest['execucao'],'grafo':entry['grafo'],'revisao':manifest['revisao'],**fp,'verificacao':'equivalente'}


def diagnose(client):
    entries,rows=read_registry(client); present=graphs(client)
    expected={e['grafo'] for e in entries.values()}
    return {'publicados':sorted(expected),'em_falta':sorted(expected-present),
            'nao_registados':sorted(g for g in present-expected if g.startswith(GRAPH_PREFIX)),
            'revisoes':len(rows)}


def listing(client):
    entries,rows=read_registry(client);check_graphs(client,entries)
    return {'revisoes':rows,'execucoes':[{'execucao':r,'grafo':e['grafo'],'revisao':e['manifesto']['revisao'],
        'referencia':e['manifesto']['referencia'],'resumo':e['manifesto']['resumo']} for r,e in sorted(entries.items())]}


def results(client,run):
    run=run_iri(run);entries,_=read_registry(client);check_graphs(client,entries)
    if str(run) not in entries: raise ValueError('Execução não publicada.')
    graph=graph_iri(entries[str(run)]['grafo']); ads=a.ADS
    query=f'''SELECT ?codigo ?estado (COUNT(DISTINCT ?resultado) AS ?n) WHERE {{
      GRAPH {graph.n3()} {{ ?resultado a {ads.ResultadoValidacao.n3()}; {ads.resultadoDaExecucao.n3()} {run.n3()};
      {ads.estadoResultado.n3()} ?estado; {ads.resultadoDaConfiguracaoRegra.n3()} ?config .
      ?config {ads.configuracaoDaRegra.n3()} ?regra . }}
      ?regra {ads.codigoRegra.n3()} ?codigo . }} GROUP BY ?codigo ?estado ORDER BY ?codigo ?estado'''
    found={}
    reverse={str(ads['validacao-'+suffix]):state for state,suffix in a.STATES.items()}
    for row in client.select(query):
        code=str(row.codigo);state=reverse[str(row.estado)]
        if code not in found: found[code]={s:0 for s in a.STATES}
        found[code][state]=int(row.n)
    if found!=entries[str(run)]['manifesto']['resumo']['regras']: raise ValueError('Contagens SPARQL divergem do manifesto.')
    return {'execucao':str(run),'grafo':str(graph),'regras':found}



def violations(client,run,limit=10):
    if type(limit) is not int or not 1<=limit<=1000: raise ValueError('Limite deve estar entre 1 e 1000.')
    run=run_iri(run); entries,_=read_registry(client);check_graphs(client,entries)
    if str(run) not in entries: raise ValueError('Execução não publicada.')
    graph=graph_iri(entries[str(run)]['grafo']); ads=a.ADS
    query=f'''SELECT ?resultado ?violacao ?motivo ?evidencia WHERE {{ GRAPH {graph.n3()} {{
      ?resultado a {ads.ResultadoValidacao.n3()}; {ads.resultadoDaExecucao.n3()} {run.n3()};
      {ads.estadoResultado.n3()} {ads['validacao-violacao'].n3()}; {ads.registaViolacao.n3()} ?violacao;
      {ads.justificacaoResultado.n3()} ?motivo; {ads.referenciaEvidencia.n3()} ?evidencia .
    }} }} ORDER BY ?resultado LIMIT {limit}'''
    return {'execucao':str(run),'violacoes':[{'resultado':str(r.resultado),'violacao':str(r.violacao),
        'motivo':str(r.motivo),'evidencia':json.loads(str(r.evidencia))} for r in client.select(query)]}


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='acao',required=True)
    for name in ('publicar','verificar'): sub.add_parser(name).add_argument('pasta',type=Path)
    sub.add_parser('listar');sub.add_parser('diagnosticar');sub.add_parser('resultados').add_argument('execucao')
    v=sub.add_parser('violacoes');v.add_argument('execucao');v.add_argument('--limite',type=int,default=10)
    args=p.parse_args();client=Store()
    try:
        if args.acao=='publicar':
            verify_snapshot(); result=publish(client,args.pasta);verify_snapshot()
        elif args.acao=='verificar':
            verify_snapshot();result=verify(client,args.pasta)
        elif args.acao=='listar': result=listing(client)
        elif args.acao=='diagnosticar': result=diagnose(client)
        elif args.acao=='resultados': result=results(client,args.execucao)
        else: result=violations(client,args.execucao,args.limite)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,OSError,KeyError,TypeError,FusekiError) as exc: p.exit(1,f'ERRO: {exc}\n')

if __name__=='__main__': main()
