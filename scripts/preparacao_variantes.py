"""6F.2: grafos de preparação privados, com publicação RDF condicionada.
Operador exclusivo; nunca aceitar IRIs de preparação vindos do cliente.
Falhas conservam os grafos para diagnóstico, não repetem escritas.
"""
from uuid import uuid4
from pathlib import Path
from tempfile import TemporaryDirectory
from rdflib import URIRef
if __package__:
    from .servicos_atualizacao import term, EscritaIncerta
    from .publicar_avaliacoes_fuseki import Fingerprint
else:
    from servicos_atualizacao import term, EscritaIncerta
    from publicar_avaliacoes_fuseki import Fingerprint

PREFIX='urn:ads:6f:preparacao:'
THRESHOLD=1000
CHUNK_BYTES=1024*1024

def needs_stage(rows): return len(rows)>THRESHOLD

def line(row): return ' '.join(map(term,row))+' .\n'

def check_no_pending(source):
    if source.ask(f'ASK {{ GRAPH ?g {{ ?s ?p ?o }} FILTER(STRSTARTS(STR(?g), "{PREFIX}")) }}'):
        raise EscritaIncerta('Preparação anterior não resolvida; verificar grafos de preparação, não repetir.')

class Stage:
    def __init__(self,source):
        if getattr(source,'allow_update',True) is False: raise ValueError('Backend de leitura.')
        self.source=source; self.graphs=[]
        check_no_pending(source)
    def add(self,rows):
        graph=URIRef(PREFIX+uuid4().hex); g=term(graph)
        if self.source.ask(f'ASK {{ GRAPH {g} {{ ?s ?p ?o }} }}'):
            raise EscritaIncerta('Colisão de grafo de preparação.')
        self.graphs.append(graph)
        fp=Fingerprint()
        for row in rows: fp.triple(*row)
        try:
            with TemporaryDirectory(prefix='ads-stage-') as tmp:
                path=Path(tmp)/'stage.nt'
                with path.open('w',encoding='utf-8',newline='\n') as f:
                    for row in rows: f.write(line(row))
                if callable(getattr(self.source,'stage_upload',None)):
                    self.source.stage_upload(graph,path)
                    actual=self.source.stage_fingerprint(graph)
                else:
                    chunk=[]; size=0
                    with path.open(encoding='utf-8') as f:
                        for text in f:
                            n=len(text.encode('utf-8'))
                            if chunk and size+n>CHUNK_BYTES:
                                self.source.update(f'INSERT DATA {{ GRAPH {g} {{ '+''.join(chunk)+' } }'); chunk=[];size=0
                            chunk.append(text);size+=n
                    if chunk: self.source.update(f'INSERT DATA {{ GRAPH {g} {{ '+''.join(chunk)+' } }')
                    remote=Fingerprint()
                    for r in self.source.select(f'SELECT ?s ?p ?o WHERE {{ GRAPH {g} {{ ?s ?p ?o }} }}'): remote.triple(r.s,r.p,r.o)
                    actual=remote.finish()
                if actual!=fp.finish(): raise ValueError('Impressão de preparação divergente.')
        except Exception as exc:
            raise EscritaIncerta(f'Preparação não confirmada: {graph}; não repetir.') from exc
        return graph
    def clean(self):
        # Só invocado após confirmação de sucesso; nunca limpar em caso incerto.
        for graph in self.graphs:
            self.source.update(f'DROP GRAPH {term(graph)}')
            if self.source.ask(f'ASK {{ GRAPH {term(graph)} {{ ?s ?p ?o }} }}'):
                raise EscritaIncerta(f'Limpeza não confirmada: {graph}')

def guards(pattern,graph):
    expected=f'GRAPH {term(graph)} {{ ?a ?p ?o }}'
    return [f'FILTER NOT EXISTS {{ {{ {pattern} }} MINUS {{ {expected} }} }}',
            f'FILTER NOT EXISTS {{ {{ {expected} }} MINUS {{ {pattern} }} }}']
