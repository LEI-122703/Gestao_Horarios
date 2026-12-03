"""6A: leitura dos três originais; nenhum pedido de escrita."""
import json
if __package__:
    from .bases_variantes import inspect, plan, ADS, BaseInvalida
    from .cliente_fuseki import FusekiClient, FusekiError
else:
    from bases_variantes import inspect, plan, ADS, BaseInvalida
    from cliente_fuseki import FusekiClient, FusekiError


def verify(source):
    report={}; seen=set()
    for suffix,count,semester,missing in [('s1',25849,1,0),('s2',33,2,0),('indeterminado',137,None,16)]:
        base=inspect(source,str(ADS[f'versaohorario-csv-iscte-2022-2023-{suffix}-original']))
        summary=base.resumo()
        if (len(base.membros)!=count or base.numero_semestre!=semester or base.codigo_ano!='2022/2023'
                or summary['sem_data']!=missing or base.elegivel!=(semester is not None)):
            raise BaseInvalida('Referência histórica divergente: '+suffix)
        occ={m.ocorrencia for m in base.membros}
        if seen & occ: raise BaseInvalida('Ocorrência histórica presente em vários âmbitos.')
        seen.update(occ)
        if base.elegivel:
            a=plan(base,str(ADS['6a-plano-nao-publicado-A-'+suffix])); b=plan(base,str(ADS['6a-plano-nao-publicado-B-'+suffix]))
            if {r[2] for r in a}&{r[2] for r in b}: raise BaseInvalida('Planos de identidades colidem.')
            summary['representacoes_planeadas_por_variante']=len(a)
        report[suffix]=summary
    report['ocorrencias_distintas']=len(seen)
    return report

if __name__=='__main__':
    try:
        print(json.dumps(verify(FusekiClient()),ensure_ascii=False,indent=2))
        print('Bases originais inspecionadas; dois âmbitos elegíveis; nenhuma escrita.')
    except (ValueError,FusekiError,OSError) as exc:
        raise SystemExit('ERRO: '+str(exc))
