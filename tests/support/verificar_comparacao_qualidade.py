"""Demonstração 7D: duas propostas de autores distintos, só no Fuseki isolado."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from secrets import token_urlsafe
from rdflib import Literal, RDF, RDFS, XSD
from scripts import comparar_qualidade as c, politicas_qualidade as policy
from .verificar_avaliacoes_variantes import IsolatedStore, TEST_URL, seed_rows, V, SMALL, ADS
from .verificar_criacao_variantes import all_rows, require, ROOM, TURN, H, S
from scripts.servicos_variantes import ordered,triple,equivalent
from scripts.autenticacao import Contas
from scripts.servicos_autorizados import ServicosAutorizados
from scripts.bases_variantes import inspect,plan
from scripts import publicar_avaliacoes_fuseki as pub

CONFIG={'regras':{'R01':'obrigatoria','R02':'obrigatoria','R07':'obrigatoria'},'limite_duracao':180,'equivalencias':{},'mancha':None}


def demo_seed():
    rows=seed_rows(); uc,course,turma=[ADS['7d-demo-'+x] for x in ('uc','course','turma')]
    rows.update({(uc,RDF.type,ADS.UnidadeCurricular),(course,RDF.type,ADS.Curso),(turma,RDF.type,ADS.Turma),
                 (turma,RDFS.label,Literal('T1',lang='pt')),(TURN,ADS.eDeUnidade,uc),(TURN,ADS.pertenceACurso,course)})
    for j in range(10):
        aula,occ=ADS[f'6b-demo-aula-{j}'],ADS[f'6b-demo-ocorrencia-{j}']
        rows.add((aula,ADS.temTurma,turma))
        if j==2: rows.add((aula,ADS.ocorreEm,ROOM))
        if j<3: continue
        rows.update({(aula,RDF.type,ADS.Aula),(occ,RDF.type,ADS.OcorrenciaAula),(aula,ADS.representaOcorrencia,occ),
                     (aula,ADS.pertenceAVersao,V),(aula,ADS.pertenceAHorario,H),(aula,ADS.emSemestre,S),(aula,ADS.temTurno,TURN),
                     (aula,ADS.dataAula,Literal(f'2022-10-{10+j}',datatype=XSD.date)),(aula,ADS.horaInicio,Literal('10:00:00',datatype=XSD.time)),
                     (aula,ADS.horaFim,Literal('11:30:00',datatype=XSD.time)),(aula,ADS.inscritosTurno,Literal(20))})
        if j!=9: rows.add((aula,ADS.ocorreEm,ROOM))
    return rows


def prepare(source,path):
    if source.ask('ASK { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }'):
        raise ValueError('Dataset de teste não vazio; reiniciar apenas o Fuseki isolado.')
    seed=demo_seed()
    source.update('INSERT { '+'\n'.join(map(triple,ordered(seed)))+' } WHERE { FILTER NOT EXISTS { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } } }')
    before=all_rows(source); require(equivalent(before,seed),'Dados de teste divergentes.')
    accounts=Contas(path/'accounts.sqlite3');pw=token_urlsafe(24)
    accounts.bootstrap('demo-admin',pw);admin=accounts.login('demo-admin',pw)
    authors=[accounts.criar(admin,n,pw,[role]) for n,role in [('demo-a','utilizador'),('demo-b','utilizador'),('demo-manager','responsavel_horarios')]]
    ta,tb,tm=[accounts.login(n,pw) for n in ('demo-a','demo-b','demo-manager')]
    svc=ServicosAutorizados(accounts,source,avaliacoes_root=path/'avaliacoes')
    va=svc.criar_variante(ta,str(V),nome='Variante A')['versao'];vb=svc.criar_variante(tb,str(V),nome='Variante B')['versao']
    ids={str(o):str(a) for o,_,a in plan(inspect(source,V),va)}
    one=ids[str(ADS['6b-demo-ocorrencia-0'])];two=ids[str(ADS['6b-demo-ocorrencia-1'])]
    svc.atualizar_aula(ta,va,one,etag=svc.estado_edicao(ta,va,one)['etag'],alteracoes={'sala':str(SMALL)})
    svc.atualizar_aula(ta,va,two,etag=svc.estado_edicao(ta,va,two)['etag'],alteracoes={'inicio':'10:00:00','fim':'14:00:00'})
    svc.registar_configuracao(tm,CONFIG,anterior_sha256=None)
    for tok,v in ((ta,va),(tb,vb)): svc.submeter_variante(tok,v,etag=svc.estado_variante(tok,v)['etag'])
    runs=[svc.avaliar_publicar(tm,v,revisao=1) for v in (va,vb)]
    packages=[path/'avaliacoes'/'execucoes'/r['execucao'].removeprefix(pub.RUN_PREFIX) for r in runs]
    configs=Path(__file__).resolve().parents[2]/'knowledge/configuracoes'
    for rev,name in enumerate(('estrita','intersecao-comum')):
        policy.register(path/'politicas',c.a.read_json(configs/f'qualidade-demo-{name}.json'),expected_revision=rev)
    return {'versions':(va,vb),'paths':packages,'history':policy.history(path/'politicas'),'authors':authors,'before':before}


def verify(source):
    with TemporaryDirectory(prefix='ads-7d-demo-') as tmp:
        path=Path(tmp); data=prepare(source,path); va,vb=data['versions']; paths=data['paths']; hist=data['history']
        frozen=all_rows(source); entries=pub.read_registry(source)
        strict=c.comparar_pacotes(source,paths,historico=hist,revisao=1)
        partial=c.comparar_pacotes(source,paths,historico=hist,revisao=2)
        require(not strict['comparavel'] and not strict['classificacao'],'Política estrita indevidamente aceite.')
        require(partial['comparavel'] and partial['modo_resultado']=='parcial','Comparação parcial não confirmada: '+str(partial['motivos']))
        ranking=partial['classificacao'];require([r['versao'] for r in ranking]==[vb,va],'Classificação divergente.')
        require([r['pontuacao']['percentagem'] for r in ranking]==[100.0,89.444444],'Pontuações divergentes.')
        require(partial['criterios']['aulas-sobrelotadas']['comuns']==9 and partial['criterios']['aulas-excesso-duracao']['comuns']==10,'Cobertura divergente.')
        sha=c.guardar_relatorio(path/'resultado.json',partial);require(c.ler_relatorio(path/'resultado.json')==partial,'Relatório divergente.')
        require(all_rows(source)==frozen and pub.read_registry(source)==entries,'Comparação modificou RDF.')
        require({t for t in frozen if t[0] in {r[0] for r in data['before']}}==data['before'],'Original alterado.')
        return {'dados':'EXCLUSIVAMENTE SINTETICOS','variantes':2,'autores_distintos':len(set(data['authors'][:2])),
                'ocorrencias':10,'politica_estrita':'recusada','politica_parcial':'aceite',
                'cobertura_comum_R01_percentagem':90,'cobertura_comum_R02_percentagem':100,
                'classificacao':[{'variante':'B' if r['versao']==vb else 'A','posicao':r['posicao'],'pontuacao':r['pontuacao']['percentagem'],'viabilidade':r['viabilidade']} for r in ranking],
                'avaliacoes_publicadas':2,'escritas_durante_comparacao':0,'original':'preservado','relatorio_sha256':sha}


if __name__=='__main__':
    print('Destino exclusivo: '+TEST_URL,flush=True)
    try: print(json.dumps(verify(IsolatedStore()),ensure_ascii=False,indent=2))
    except (ValueError,RuntimeError,OSError) as exc: raise SystemExit('ERRO: '+str(exc)+' Não repetir sem verificar o estado; não apagar /ads.')
