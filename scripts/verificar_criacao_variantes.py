"""Demonstração de escrita POSITIVA exclusivamente em Fuseki efémero 3031/ads-test-6b.
Recusa qualquer conteúdo pré-existente. Não usa /ads, TDB2 histórico ou contas reais.
"""
import json
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request
from urllib.error import HTTPError,URLError
from rdflib import RDF,Literal,XSD,Graph
if __package__:
    from .autenticacao import Contas,NaoAutorizado
    from .cliente_fuseki import FusekiClient,FusekiError
    from .servicos_autorizados import ServicosAutorizados
    from .servicos_variantes import ADS,REG,AUD,triple,ordered,equivalent,snapshot
    from .bases_variantes import inspect,plan
    from .modelo_ontologia import load_model
    from .validar_integridade_versoes import validate_versions
else:
    from autenticacao import Contas,NaoAutorizado
    from cliente_fuseki import FusekiClient,FusekiError
    from servicos_autorizados import ServicosAutorizados
    from servicos_variantes import ADS,REG,AUD,triple,ordered,equivalent,snapshot
    from bases_variantes import inspect,plan
    from modelo_ontologia import load_model
    from validar_integridade_versoes import validate_versions

TEST_URL='http://127.0.0.1:3031/ads-test-6b'
V,H,Y,S,ROOM,TURN=(ADS['6b-demo-'+x] for x in ('v','h','y','s','room','turn'))

class IsolatedClient(FusekiClient):
    def __init__(self): super().__init__(allow_update=True)
    def _post(self,path,text,content_type,accept=None):
        if path not in ('/query','/update'): raise ValueError('Endpoint de teste inválido.')
        headers={'Content-Type':content_type}
        if accept: headers['Accept']=accept
        req=Request(TEST_URL+path,data=text.encode('utf-8'),headers=headers,method='POST')
        try:
            with self.opener.open(req,timeout=self.timeout) as response: return response.read()
        except HTTPError as exc:
            exc.close(); raise FusekiError(f'Fuseki de teste HTTP {exc.code}.') from exc
        except (URLError,OSError) as exc: raise FusekiError('Falha no Fuseki de teste 3031; verificar servidor isolado.') from exc


def fixture():
    g=Graph()
    for node,cls in ((V,'VersaoHorario'),(H,'Horario'),(Y,'AnoLetivo'),(S,'Semestre'),(ROOM,'Sala'),(TURN,'Turno')):
        g.add((node,RDF.type,ADS[cls]))
    for t in ((V,ADS.tipoVersao,ADS['tipo-original-importada']),(V,ADS.estadoVersao,ADS['estado-arquivada']),
              (V,ADS.identificadorVersao,Literal('6b-demo-original')),(H,ADS.temVersao,V),
              (H,ADS.referenteAAnoLetivo,Y),(H,ADS.referenteASemestre,S),
              (Y,ADS.codigoAnoLetivo,Literal('2022/2023')),(S,ADS.pertenceAAnoLetivo,Y),
              (S,ADS.numeroSemestre,Literal(1)),(ROOM,ADS.capacidadeNormal,Literal(30))): g.add(t)
    for i in range(3):
        a,o=ADS[f'6b-demo-aula-{i}'],ADS[f'6b-demo-ocorrencia-{i}']
        for t in ((a,RDF.type,ADS.Aula),(o,RDF.type,ADS.OcorrenciaAula),(a,ADS.representaOcorrencia,o),
                  (a,ADS.pertenceAVersao,V),(a,ADS.pertenceAHorario,H),(a,ADS.emSemestre,S),(a,ADS.temTurno,TURN),
                  (a,ADS.dataAula,Literal(f'2022-10-{10+i}',datatype=XSD.date)),(a,ADS.horaInicio,Literal('10:00:00',datatype=XSD.time)),
                  (a,ADS.horaFim,Literal('11:30:00',datatype=XSD.time)),(a,ADS.inscritosTurno,Literal(20+i))): g.add(t)
        if i!=2: g.add((ROOM,ADS.recebeAula,a))
    return set(g)


def all_rows(source): return {(r.s,r.p,r.o) for r in source.select('SELECT ?s ?p ?o WHERE { ?s ?p ?o }')}


def require(ok,message):
    if not ok: raise RuntimeError(message)


def verify(source):
    # Só o cliente isolado é criado na CLI; nunca receber URL do utilizador.
    if source.ask('ASK { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }'):
        raise ValueError('Dataset de teste não vazio; não serão efetuadas escritas. Reinicia apenas o servidor efémero.')
    seed=fixture()
    source.update('INSERT { '+'\n'.join(map(triple,ordered(seed)))+' } WHERE { FILTER NOT EXISTS { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } } }')
    before=all_rows(source); require(equivalent(before,seed),'Dados de teste divergentes.')
    base=inspect(source,V); initial=snapshot(source,V)
    with TemporaryDirectory(prefix='ads-6b-demo-') as tmp:
        c=Contas(Path(tmp)/'demo.sqlite3'); password=secrets.token_urlsafe(24)
        c.bootstrap('demo-admin',password); admin=c.login('demo-admin',password)
        a=c.criar(admin,'demo-a',password,['utilizador']); ta=c.login('demo-a',password)
        b=c.criar(admin,'demo-b',password,['utilizador']); tb=c.login('demo-b',password)
        svc=ServicosAutorizados(c,source)
        try: svc.criar_variante(admin,str(V),nome='Não permitida')
        except NaoAutorizado: pass
        else: raise RuntimeError('Administrador isolado indevidamente autorizado.')
        va=svc.criar_variante(ta,str(V),nome='Variante A — teste'); vb=svc.criar_variante(tb,str(V),nome='Variante B — teste')
        require(va['autor']==a and vb['autor']==b and va['versao']!=vb['versao'],'Autoria divergente.')
        plans=[plan(base,r['versao']) for r in (va,vb)]
        require(not ({x[2] for x in plans[0]} & {x[2] for x in plans[1]}),'Representações coincidentes.')
        for token,r in ((ta,va),(tb,vb)):
            require(svc.consultar(token,'aulas',filtros={'versao':r['versao']},total=True)['total']==3,'Variante incompleta.')
        after=all_rows(source)
        require(before<=after and snapshot(source,V)==initial and inspect(source,V)==base,'Original alterado.')
        require({t for t in after if t[0] in {x[0] for x in before}}==before,'Sujeitos originais alterados.')
        require(len({s for s,p,o in after if p==RDF.type and o==ADS.OcorrenciaAula})==3,'Ocorrências novas indevidas.')
        g=load_model()
        for t in after: g.add(t)
        issues=validate_versions(g); require(not issues,'Diagnósticos de versões: '+str(issues))
        events={r.e for r in source.select(f'SELECT DISTINCT ?e WHERE {{ GRAPH {REG.n3()} {{ ?e a {AUD.Criacao.n3()} }} }}')}
        require(len(events)==2,'Auditoria incompleta.')
        return {'dados':'EXCLUSIVAMENTE SINTETICOS','originais':1,'variantes':2,'autores_distintos':2,
                'ocorrencias_permanentes':3,'representacoes_total':9,'aulas_por_variante':3,'eventos_criacao':2,
                'administrador_isolado':'recusado','original':'preservado','diagnosticos_versoes':0,
                'variantes_detalhe':[va,vb]}

if __name__=='__main__':
    print('Destino exclusivo: '+TEST_URL,flush=True)
    try: print(json.dumps(verify(IsolatedClient()),ensure_ascii=False,indent=2))
    except (ValueError,RuntimeError,OSError) as exc: raise SystemExit('ERRO: '+str(exc)+' Não repetir sem verificar o estado; não apagar /ads.')
