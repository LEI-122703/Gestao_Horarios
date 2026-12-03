"""Demonstração exclusivamente sintética de R08 e R09, sem Fuseki ou ficheiros."""
import json
from rdflib import Graph,Literal,RDF,XSD
if __package__:
    from .motor_regras import ADS,load_snapshot,evaluate,summarize,load_window
else:
    from motor_regras import ADS,load_snapshot,evaluate,summarize,load_window


def demo():
    g=Graph(); version=ADS['demo-4e-versao']; g.add((version,RDF.type,ADS.VersaoHorario))
    for key,start,end,teacher in [('A','10:00:00','11:30:00','P1'),('B','11:00:00','12:30:00','P1'),('C','19:30:00','20:30:00','P2')]:
        a,o,p=(ADS['demo-4e-'+x] for x in ('aula-'+key,'ocorrencia-'+key,'professor-'+teacher))
        for s,prop,v in ((a,RDF.type,ADS.Aula),(o,RDF.type,ADS.OcorrenciaAula),(p,RDF.type,ADS.Professor),
                         (a,ADS.pertenceAVersao,version),(a,ADS.representaOcorrencia,o),(a,ADS.lecionadaPor,p),
                         (a,ADS.dataAula,Literal('2022-10-10',datatype=XSD.date)),(a,ADS.horaInicio,Literal(start,datatype=XSD.time)),(a,ADS.horaFim,Literal(end,datatype=XSD.time))):
            g.add((s,prop,v))
    window=load_window({'versao':str(version),'identificador':'DEMONSTRACAO-SEM-VALOR-INSTITUCIONAL','dias':{'1':[['08:00:00','18:00:00']]}})
    snapshot=load_snapshot(g,version); results=evaluate(snapshot,['R08','R09'],window=window)
    return {'dados':'EXCLUSIVAMENTE SINTÉTICOS','resumo':summarize(snapshot,results),'resultados':{rule:[r.as_dict() for r in rows] for rule,rows in results.items()}}

if __name__=='__main__': print(json.dumps(demo(),ensure_ascii=False,indent=2))
