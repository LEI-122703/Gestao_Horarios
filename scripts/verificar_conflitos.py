"""Reconciliação integral R03/R04/R06, em leitura, por versão e motor."""
import argparse
import json
from collections import Counter
from pathlib import Path
from rdflib import Graph
if __package__:
    from .motor_regras import ADS, ROOT, evaluate, load_snapshot, summarize
    from .cliente_fuseki import FusekiClient, FusekiError
else:
    from motor_regras import ADS, ROOT, evaluate, load_snapshot, summarize
    from cliente_fuseki import FusekiClient, FusekiError

RULES=('R03','R04','R06')
# pares, violações, pares indeterminados, afetadas em violação, afetadas em pares,
# aulas não avaliáveis, aulas sem par observado, aulas não aplicáveis.
KEYS=('pares','pares_violacao','pares_indeterminados','aulas_distintas_em_violacao',
      'aulas_distintas_em_pares','aulas_nao_avaliaveis','aulas_sem_par_observado','aulas_nao_aplicaveis')
EXPECTED={
    's1':{'R03':(0,0,0,0,0,1013,23685,1151),'R04':(931,568,363,744,1152,46,24651,0),'R06':(0,0,0,0,0,0,25849,0)},
    's2':{'R03':(0,0,0,0,0,0,8,25),'R04':(0,0,0,0,0,0,33,0),'R06':(0,0,0,0,0,0,33,0)},
    'indeterminado':{'R03':(0,0,0,0,0,16,72,49),'R04':(0,0,0,0,0,16,121,0),'R06':(0,0,0,0,0,16,121,0)},
}

def verify(graph,client=None):
    summary={}
    for scope,expected in EXPECTED.items():
        version=ADS[f'versaohorario-csv-iscte-2022-2023-{scope}-original']
        snapshot=load_snapshot(graph,version)
        results=evaluate(snapshot,RULES)
        report=summarize(snapshot,results)
        for rule,values in expected.items():
            detail=report[rule+'_detalhe']
            if tuple(detail[k] for k in KEYS)!=values:
                raise ValueError(f'{scope}/{rule}: referência divergente: {detail}')
            rows=results[rule]
            pairs=[r for r in rows if r.evidencia['unidade']=='par']
            singles=[r for r in rows if r.evidencia['unidade']=='aula']
            pair_ids={a for r in pairs for a in r.aulas}
            single_ids={a for r in singles for a in r.aulas}
            if (len({r.aulas for r in pairs})!=len(pairs) or len(single_ids)!=len(singles)
                or single_ids & pair_ids or pair_ids|single_ids!={a.iri for a in snapshot.aulas}
                or any(len(r.aulas)!=2 or len(set(r.aulas))!=2 or len(set(r.ocorrencias))!=2
                       or r.evidencia['sobreposicao_segundos']<=0 for r in pairs)):
                raise ValueError(f'{scope}/{rule}: cobertura, identidade ou pares inválidos.')
        pairs=[r for r in results['R04'] if r.evidencia['unidade']=='par']
        groups=Counter((r.evidencia['identidade_turma'],r.estado,bool(r.evidencia.get('cursos_em_comum'))) for r in pairs)
        expected_groups={('mesmo_contexto','Violação',False):568,('mesmo_contexto','Indeterminado',False):11,
                         ('contextos_distintos','Indeterminado',True):350,('contextos_distintos','Indeterminado',False):2} if scope=='s1' else {}
        if groups!=expected_groups:
            raise ValueError(f'{scope}: classificação contextual divergente: {groups}')
        if client is not None:
            remote=load_snapshot(client,version)
            if evaluate(remote,RULES)!=results:
                raise ValueError(f'{scope}: resultados RDFLib/Fuseki divergentes.')
        summary[scope]=report
        print(scope+': '+json.dumps(report,ensure_ascii=False),flush=True)
    print('931 pares R04: 568 violações, 363 indeterminados; R03 e R06 sem pares observados. Referência 4A reconciliada.' + (' Equivalência Fuseki/RDFLib confirmada.' if client else ''))
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ontologia',type=Path,default=ROOT/'ontology/horarios.owl')
    parser.add_argument('--fuseki',action='store_true')
    args=parser.parse_args()
    try:
        verify(Graph().parse(args.ontologia,format='xml'),FusekiClient(timeout=240) if args.fuseki else None)
    except (ValueError,OSError,FusekiError) as exc:
        parser.exit(1,f'ERRO: {exc}\n')

if __name__=='__main__':main()
