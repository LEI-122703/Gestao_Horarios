"""Reconciliação de leitura da Fase 4B sobre o snapshot histórico."""
import argparse
import json
from pathlib import Path
from rdflib import Graph
if __package__:
    from .motor_regras import ADS, ROOT, load_snapshot, evaluate, summarize
    from .cliente_fuseki import FusekiClient, FusekiError
    from .validar_capacidade import validate_graph
else:
    from motor_regras import ADS, ROOT, load_snapshot, evaluate, summarize
    from cliente_fuseki import FusekiClient, FusekiError
    from validar_capacidade import validate_graph

# (aulas, capacidade conforme, violação, indeterminado, intervalo indeterminado)
EXPECTED = {'s1': (25849,20292,3338,2219,0), 's2': (33,8,0,25,0),
            'indeterminado': (137,69,3,65,16)}


def verify(graph, client=None):
    previous = {row['id_aula']: row for row in validate_graph(graph)}
    seen = set()
    summary = {}
    for scope, (n, c, v, i, t) in EXPECTED.items():
        version = ADS[f'versaohorario-csv-iscte-2022-2023-{scope}-original']
        snapshot = load_snapshot(graph, version)
        results = evaluate(snapshot, ('R01', 'R07'))
        counts = summarize(snapshot, results)
        expected = {'R01': {'Conforme':c,'Violação':v,'Indeterminado':i,'Não aplicável':0},
                    'R07': {'Conforme':n-t,'Violação':0,'Indeterminado':t,'Não aplicável':0}}
        if counts['aulas'] != n or counts['regras'] != expected:
            raise ValueError(f'Contagens divergentes em {scope}: {counts}')
        for r in results['R01']:
            aula = str(r.aulas[0])
            if aula in seen or aula not in previous:
                raise ValueError(f'Aula inesperada ou repetida: {aula}')
            seen.add(aula)
            row = previous[aula]
            if row['resultado'] != r.estado:
                raise ValueError(f'R01 diverge da auditoria anterior: {aula}')
            for field in ('inscritos','capacidade_normal','excesso'):
                if row[field] != '' and row[field] != r.evidencia.get(field):
                    raise ValueError(f'R01: evidência {field} divergente em {aula}')
        if client is not None:
            remote = load_snapshot(client, version)
            if evaluate(remote, ('R01', 'R07')) != results:
                raise ValueError(f'Resultados Fuseki/RDFLib divergentes: {scope}')
        summary[scope] = counts
        print(f'{scope}: {n} aulas; R01 e R07 confirmadas' + (' nos dois motores.' if client is not None else ' em RDFLib.'), flush=True)
    if seen != set(previous):
        raise ValueError('Conjunto de aulas divergente da auditoria anterior.')
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ontologia',type=Path,default=ROOT/'ontology/horarios.owl')
    parser.add_argument('--fuseki',action='store_true',help='Compara também todos os resultados com o servidor local.')
    args=parser.parse_args()
    try:
        graph=Graph().parse(args.ontologia,format='xml')
        print(json.dumps(verify(graph,FusekiClient(timeout=240) if args.fuseki else None),ensure_ascii=False,indent=2))
        print('R01: equivalência com a auditoria anterior nas 26019 aulas; R07: referência confirmada.')
    except (ValueError,OSError,FusekiError) as exc:
        parser.exit(1,f'ERRO: {exc}\n')

if __name__=='__main__': main()
