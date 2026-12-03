"""Reconciliação R05/R08/R09 com a fonte histórica, sem escritas."""
import argparse,json
from collections import Counter
from pathlib import Path
from rdflib import Graph
if __package__:
    from .motor_regras import ADS,ROOT,load_snapshot,evaluate,summarize,load_catalog
    from .cliente_fuseki import FusekiClient,FusekiError
else:
    from motor_regras import ADS,ROOT,load_snapshot,evaluate,summarize,load_catalog
    from cliente_fuseki import FusekiClient,FusekiError
RULES=('R05','R08','R09')
EXPECTED={'marca_X':20131,'sem_marca_X':590,'evidencia_contraditoria':6,'sem_mapeamento':2953,'sem_sala_ou_invalida':1013,'sala_fora_catalogo':55,'dispensa':1255,'requisito_desconhecido':16}
def verify(graph,client=None):
    catalog=load_catalog(ROOT/'data/sample/salas.csv')
    totals=Counter(); summary={}
    for scope,n in [('s1',25849),('s2',33),('indeterminado',137)]:
        version=ADS[f'versaohorario-csv-iscte-2022-2023-{scope}-original']
        snapshot=load_snapshot(graph,version)
        results=evaluate(snapshot,RULES,catalog=catalog)
        report=summarize(snapshot,results)
        if len(snapshot.aulas)!=n: raise ValueError(f'{scope}: dimensão divergente.')
        for rule in RULES:
            rows=results[rule]
            if len(rows)!=n or {r.aulas for r in rows}!={(a.iri,) for a in snapshot.aulas}: raise ValueError(f'{scope}/{rule}: cobertura divergente.')
            if rule!='R05' and any(r.estado!='Indeterminado' for r in rows): raise ValueError(f'{scope}/{rule}: esperado histórico sem política/atribuições.')
        totals.update(report['R05_detalhe']); summary[scope]=report
        print(scope+': '+json.dumps(report,ensure_ascii=False),flush=True)
        if client is not None and evaluate(load_snapshot(client,version),RULES,catalog=catalog)!=results:
            raise ValueError(f'{scope}: resultados RDFLib/Fuseki divergentes.')
    print('R05: '+json.dumps(dict(totals),ensure_ascii=False,sort_keys=True),flush=True)
    if totals!=EXPECTED: raise ValueError(f'Referência R05 divergente: {totals}')
    print('R05 reconciliada; R08 e R09 indeterminadas nas 26019 aulas históricas.'+(' Equivalência Fuseki/RDFLib confirmada.' if client else ''))
    return summary
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--ontologia',type=Path,default=ROOT/'ontology/horarios.owl');p.add_argument('--fuseki',action='store_true');args=p.parse_args()
    try: verify(Graph().parse(args.ontologia,format='xml'),FusekiClient(timeout=240) if args.fuseki else None)
    except (ValueError,OSError,FusekiError) as exc: p.exit(1,f'ERRO: {exc}\n')
if __name__=='__main__':main()
