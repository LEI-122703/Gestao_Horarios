"""Verificação de leitura das nove consultas no snapshot de referência da Fase 2."""
import sys
import json
from rdflib import URIRef, Literal, XSD
if __package__:
    from .cliente_fuseki import FusekiClient, FusekiError
    from .consultar_dados import run_remote
else:
    from cliente_fuseki import FusekiClient, FusekiError
    from consultar_dados import run_remote

EXPECTED = {'docentes':467,'ucs_por_docente':712,'docentes_por_uc':712,'coordenacao_docentes':445,'proveniencia_docentes':2421,'cobertura_docentes':759}
SCOPES = {'csv-iscte-2022-2023-s1-original':(25849,3338,2219), 'csv-iscte-2022-2023-s2-original':(33,0,25), 'csv-iscte-2022-2023-indeterminado-original':(137,3,65)}


def verify(client):
    totals = {}
    for name, expected in EXPECTED.items():
        rows = list(run_remote(client,name))
        totals[name] = len(rows)
        if len(rows) != expected:
            raise ValueError(f'{name}: esperado {expected}, obtido {len(rows)}.')
        if name == 'cobertura_docentes' and sum(int(r.totalDocentes)>0 for r in rows) != 417:
            raise ValueError('Cobertura curricular divergente.')
    for status,expected in [('Confirmada',712),('Ambígua',425),('Não encontrada',1284)]:
        rows = list(run_remote(client,'proveniencia_docentes',{'estado':Literal(status,datatype=XSD.string)}))
        if len(rows)!=expected or any(str(r.estado)!=status for r in rows):
            raise ValueError('Filtro de estado divergente: '+status)
    versions = list(client.select('PREFIX ads: <https://example.org/ads/iscte#> SELECT ?v ?id WHERE { ?v a ads:VersaoHorario; ads:identificadorVersao ?id }'))
    if len(versions)!=3 or {str(r.id) for r in versions}!=set(SCOPES):
        raise ValueError('Versões divergentes da referência.')
    totals['versoes'] = {}
    for row in versions:
        counts = []
        for name in ('aulas_por_versao','sobrelotacao_por_versao','capacidade_indeterminada_por_versao'):
            rows = list(run_remote(client,name,{'versao':row.v}))
            if any(r.versao!=row.v for r in rows):
                raise ValueError('Consulta devolveu outra versão.')
            counts.append(len(rows))
        if tuple(counts)!=SCOPES[str(row.id)]:
            raise ValueError(f'{row.id}: {counts} != {SCOPES[str(row.id)]}')
        totals['versoes'][str(row.id)] = dict(zip(('aulas','sobrelotadas','indeterminadas'),counts))
    return totals

if __name__=='__main__':
    try:
        print(json.dumps(verify(FusekiClient()),ensure_ascii=False,indent=2))
        print('Nove consultas e filtros de referência confirmados.')
    except (ValueError,FusekiError) as exc:
        print(f'ERRO: {exc}',file=sys.stderr)
        sys.exit(1)
