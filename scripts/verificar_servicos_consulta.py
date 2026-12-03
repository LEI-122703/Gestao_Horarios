"""Verificação de leitura 5B sobre o snapshot histórico existente no Fuseki."""
import json
if __package__:
    from .servicos_consulta import consultar, ADS
    from .cliente_fuseki import FusekiClient, FusekiError
else:
    from servicos_consulta import consultar, ADS
    from cliente_fuseki import FusekiClient, FusekiError


def verify(source):
    def page(kind, filters=None, **kw):
        return consultar(source,kind,filtros=filters,**kw)
    def ids(p): return [r['id'] for r in p['itens']]
    def check(ok, label):
        if not ok: raise ValueError('Referência divergente: '+label)
    report={}
    for kind, expected in (('horarios',3),('versoes',3),('docentes',467),('atividades',2421)):
        p=page(kind,limite=2,total=True)
        check(p['total']==expected,kind); report[kind]=p['total']
    report['aulas']={}
    for suffix,expected in (('s1',25849),('s2',33),('indeterminado',137)):
        v=str(ADS[f'versaohorario-csv-iscte-2022-2023-{suffix}-original'])
        p=page('aulas',{'versao':v},limite=3,total=True)
        check(p['total']==expected,suffix); report['aulas'][suffix]=p['total']
    v=str(ADS['versaohorario-csv-iscte-2022-2023-s1-original'])
    f={'versao':v}
    a=page('aulas',f,limite=3); b=page('aulas',f,pagina=2,limite=3); c=page('aulas',f,limite=6)
    check(ids(a)+ids(b)==ids(c) and not set(ids(a))&set(ids(b)) and a['tem_seguinte'],'paginação')
    for extra,expected,label in (({'turma':'MEA1'},98,'turma MEA1'),({'data_de':'2022-12-02','data_ate':'2022-12-02'},389,'data 2022-12-02')):
        p=page('aulas',{**f,**extra},limite=2,total=True)
        check(p['total']==expected,label); report[label]=p['total']
    teacher=page('docentes',limite=1)['itens'][0]['id']
    p=page('aulas',{**f,'docente':teacher},limite=1,total=True)
    check(p['total']==0,'atribuição docente histórica'); report['aulas_atribuidas_docente_amostra']=0
    rooms=page('salas',limite=2,total=True)
    check(rooms['total']>=131,'salas'); report['salas']=rooms['total']
    report['paginacao']='confirmada'; return report

if __name__=='__main__':
    try:
        print(json.dumps(verify(FusekiClient()),ensure_ascii=False,indent=2))
        print('Consultas paginadas e filtros históricos confirmados; sem escritas.')
    except (ValueError,FusekiError,OSError) as exc:
        raise SystemExit('ERRO: '+str(exc))
