"""Reconciliação R02 em leitura; comparação de resultados completos entre motores."""
import argparse
import json
from pathlib import Path
from rdflib import Graph
if __package__:
    from .motor_regras import ADS, ROOT, evaluate, load_snapshot
    from .cliente_fuseki import FusekiClient, FusekiError
else:
    from motor_regras import ADS, ROOT, evaluate, load_snapshot
    from cliente_fuseki import FusekiClient, FusekiError

# blocos, violações 180, blocos indeterminados, aulas não agrupáveis, afetadas, violações 240
EXPECTED = {'s1':(35544,1228,13,46,1809,875),'s2':(30,14,0,0,17,0),
            'indeterminado':(112,37,0,16,43,0)}


def verify(graph, client=None):
    output={}; all_affected=set()
    for scope, expected in EXPECTED.items():
        version=ADS[f'versaohorario-csv-iscte-2022-2023-{scope}-original']
        snapshot=load_snapshot(graph,version)
        rows=evaluate(snapshot,['R02'])['R02']
        blocks=[r for r in rows if r.evidencia['unidade']=='bloco']
        violations=[r for r in blocks if r.estado=='Violação']
        unknown=[r for r in rows if r.evidencia['unidade']=='aula_nao_agrupavel']
        affected={a for r in violations for a in r.aulas}
        all_affected.update(affected)
        alternative=evaluate(snapshot,['R02'],duration_minutes=240)['R02']
        observed=(len(blocks),len(violations),sum(r.estado=='Indeterminado' for r in blocks),len(unknown),len(affected),sum(r.estado=='Violação' for r in alternative))
        if observed!=expected or len(alternative)!=len(rows):
            raise ValueError(f'R02: referência divergente em {scope}: {observed}')
        if {a for r in rows for a in r.aulas}!={a.iri for a in snapshot.aulas}:
            raise ValueError('Cobertura de representações incompleta.')
        if client is not None:
            remote=load_snapshot(client,version)
            if evaluate(remote,['R02'])['R02']!=rows or evaluate(remote,['R02'],duration_minutes=240)['R02']!=alternative:
                raise ValueError(f'Resultados R02 divergentes: {scope}')
        output[scope]={'aulas':len(snapshot.aulas),'blocos':len(blocks),
            'blocos_conformes':sum(r.estado=='Conforme' for r in blocks),
            'blocos_violacao_180':len(violations),'blocos_indeterminados':sum(r.estado=='Indeterminado' for r in blocks),
            'aulas_nao_agrupaveis':len(unknown),'aulas_distintas_em_violacao':len(affected),
            'blocos_violacao_240':sum(r.estado=='Violação' for r in alternative)}
        print(scope+': '+json.dumps(output[scope],ensure_ascii=False),flush=True)
    if len(all_affected)!=1869:
        raise ValueError(f'Aulas afetadas divergentes: {len(all_affected)}')
    print('1279 blocos em violação; 1869 aulas distintas afetadas; referência 4A confirmada.' + (' Equivalência Fuseki/RDFLib confirmada.' if client else ''))
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ontologia',type=Path,default=ROOT/'ontology/horarios.owl')
    parser.add_argument('--fuseki',action='store_true')
    args=parser.parse_args()
    try:
        verify(Graph().parse(args.ontologia,format='xml'),FusekiClient(timeout=240) if args.fuseki else None)
    except (ValueError,OSError,FusekiError) as exc:
        parser.exit(1,f'ERRO: {exc}\n')

if __name__=='__main__': main()
