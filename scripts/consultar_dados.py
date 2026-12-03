"""Executa consultas SELECT locais com parâmetros RDF, sem editar SPARQL."""
import argparse
import csv
import sys
from pathlib import Path
from rdflib import Graph, Literal, RDF, URIRef, XSD
if __package__:
    from .modelo_ontologia import ROOT, BASE as ADS
else:
    from modelo_ontologia import ROOT, BASE as ADS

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


def run_query(graph, name, bindings=None):
    if name not in NAMES:
        raise ValueError('Consulta desconhecida.')
    bindings = bindings or {}
    if set(bindings)-PARAMETERS[name]:
        raise ValueError('Parâmetro não suportado pela consulta.')
    if name in VERSION_QUERIES:
        if 'versao' not in bindings:
            raise ValueError('Indica a versão explicitamente.')
        if (bindings['versao'], RDF.type, ADS.VersaoHorario) not in graph:
            raise ValueError('A versão indicada não existe no grafo.')
    return graph.query((DIRECTORY/(name+'.rq')).read_text(encoding='utf-8'), initBindings=bindings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('consulta', choices=NAMES)
    parser.add_argument('--ontologia', type=Path, default=ROOT/'ontology/horarios.owl')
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
    graph=Graph().parse(args.ontologia.resolve().as_uri(), format='xml')
    try: result=run_query(graph,args.consulta,bindings)
    except ValueError as exc: parser.error(str(exc))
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
