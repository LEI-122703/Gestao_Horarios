"""Executa consultas SELECT locais com parâmetros RDF, sem editar SPARQL."""
import argparse
import csv
import sys
import re
import json
from pathlib import Path
from rdflib import Graph, Literal, RDF, URIRef, XSD
if __package__:
    from .modelo_ontologia import ROOT, BASE as ADS
    from .cliente_fuseki import FusekiClient, FusekiError
else:
    from modelo_ontologia import ROOT, BASE as ADS
    from cliente_fuseki import FusekiClient, FusekiError

DIRECTORY = ROOT/'knowledge/consultas'
NAMES = ('docentes', 'ucs_por_docente', 'docentes_por_uc', 'coordenacao_docentes',
         'proveniencia_docentes', 'cobertura_docentes', 'aulas_por_versao',
         'sobrelotacao_por_versao', 'capacidade_indeterminada_por_versao')
VERSION_QUERIES = NAMES[-3:]
PARAMETERS = {
    'docentes': {'docente'}, 'ucs_por_docente': {'docente','uc','ano','semestre','curso'},
    'docentes_por_uc': {'docente','uc','ano','semestre','curso'},
    'coordenacao_docentes': {'docente','uc','ano','semestre'},
    'proveniencia_docentes': {'docente','ano','semestre','estado'},
    'cobertura_docentes': {'uc','curso'},
    **{name: {'versao'} for name in VERSION_QUERIES},
}


def validate_bindings(name, bindings):
    if name not in NAMES:
        raise ValueError('Consulta desconhecida.')
    if set(bindings)-PARAMETERS[name]:
        raise ValueError('Parâmetro não suportado pela consulta.')
    if name in VERSION_QUERIES and 'versao' not in bindings:
        raise ValueError('Indica a versão explicitamente.')
    for key, value in bindings.items():
        if key in {'docente','uc','curso','versao'}:
            if not isinstance(value, URIRef):
                raise ValueError('Parâmetro deve ser um IRI.')
            iri_token(value)
        elif key == 'semestre':
            if not isinstance(value, Literal) or value.datatype != XSD.integer or str(value) not in ('1','2'):
                raise ValueError('Semestre deve ser 1 ou 2.')
        elif not isinstance(value, Literal) or value.datatype not in (None, XSD.string) or value.language:
            raise ValueError('Parâmetro deve ser texto.')


def iri_token(value):
    text = str(value)
    if not text.startswith(('http://','https://','urn:')) or re.search(r'[\x00-\x20<>"{}|^`\\]', text):
        raise ValueError('IRI inválido.')
    return '<' + text + '>'


def term_token(value):
    if isinstance(value, URIRef):
        return iri_token(value)
    # Só literais previamente validados: string ou integer.
    # Escapa aspas, barras e controlos; não interpola texto SPARQL livre.
    return json.dumps(str(value), ensure_ascii=False) + ('^^'+iri_token(value.datatype) if value.datatype else '')


def query_text(name, bindings):
    validate_bindings(name, bindings)
    text = (DIRECTORY/(name+'.rq')).read_text(encoding='utf-8')
    if not bindings:
        return text
    keys = sorted(bindings)
    clause = ' VALUES ('+' '.join('?'+key for key in keys)+') { ('+' '.join(term_token(bindings[key]) for key in keys)+') }\n'
    # Contrato das nove consultas versionadas: um WHERE externo explícito.
    # Inserção antes dos padrões, não após GROUP BY/HAVING.
    match = re.search(r'\bWHERE\s*\{', text, flags=re.IGNORECASE)
    if not match:
        raise ValueError('Consulta sem WHERE explícito.')
    return text[:match.end()]+'\n'+clause+text[match.end():]


def run_query(graph, name, bindings=None):
    bindings = bindings or {}
    validate_bindings(name, bindings)
    if name in VERSION_QUERIES and (bindings['versao'], RDF.type, ADS.VersaoHorario) not in graph:
        raise ValueError('A versão indicada não existe no grafo.')
    return graph.query((DIRECTORY/(name+'.rq')).read_text(encoding='utf-8'), initBindings=bindings)


def run_remote(client, name, bindings=None):
    bindings = bindings or {}
    text = query_text(name, bindings)
    if name in VERSION_QUERIES:
        if not client.ask('ASK { '+iri_token(bindings['versao'])+' a '+iri_token(ADS.VersaoHorario)+' }'):
            raise ValueError('A versão indicada não existe no grafo.')
    return client.select(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('consulta', choices=NAMES)
    parser.add_argument('--ontologia', type=Path, default=None)
    parser.add_argument('--fuseki', action='store_true', help='Consulta o servidor local, sem carregar o OWL.')
    for name in ('docente','uc','curso','versao','ano','estado'):
        parser.add_argument('--'+name)
    parser.add_argument('--semestre', type=int, choices=(1,2))
    parser.add_argument('--limite', type=int, default=10, help='Linhas apresentadas; 0 para todas.')
    parser.add_argument('--saida', type=Path, help='CSV integral, opcional.')
    args=parser.parse_args()
    if args.limite < 0: parser.error('Limite não negativo.')
    bindings={}
    for name in ('docente','uc','curso','versao','ano','semestre','estado'):
        value=getattr(args,name)
        if value is not None:
            if name in ('docente','uc','curso','versao'):
                if not value.startswith(('https://','http://','urn:')): parser.error('Indica um IRI completo.')
                bindings[name]=URIRef(value)
            else: bindings[name]=Literal(value,datatype=XSD.integer if name=='semestre' else XSD.string)
    if args.fuseki and args.ontologia is not None:
        parser.error('--fuseki e --ontologia são mutuamente exclusivos.')
    try:
        if args.fuseki:
            result=run_remote(FusekiClient(),args.consulta,bindings)
        else:
            graph=Graph().parse((args.ontologia or ROOT/'ontology/horarios.owl').resolve().as_uri(), format='xml')
            result=run_query(graph,args.consulta,bindings)
    except (ValueError, OSError, FusekiError) as exc: parser.error(str(exc))
    header=[str(v) for v in result.vars]
    rows=[['' if v is None else str(v) for v in row] for row in result]
    if args.saida:
        args.saida.parent.mkdir(parents=True,exist_ok=True)
        with args.saida.open('w',encoding='utf-8-sig',newline='') as handle:
            writer=csv.writer(handle); writer.writerow(header); writer.writerows(rows)
    writer=csv.writer(sys.stdout,lineterminator='\n'); writer.writerow(header)
    writer.writerows(rows[:args.limite] if args.limite else rows)
    print(f'Linhas: {len(rows)}')


if __name__=='__main__': main()
