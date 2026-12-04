"""7F: duas propostas completas, apenas na cópia TDB2 isolada 3031.

O dataset histórico 3030 é exclusivamente de leitura. Uma edição deliberada
serve para validar o critério R01, não constitui uma proposta institucional.
"""
import argparse
from collections import defaultdict
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from secrets import token_urlsafe
import json
from rdflib import Graph, RDF, URIRef
from . import auditoria_versoes as audit
from scripts import motor_regras as m, criterios_qualidade as q
from scripts import publicar_avaliacoes_fuseki as pub
from scripts.bases_variantes import inspect, plan, ADS
from scripts.servicos_atualizacao import term
from scripts.servicos_autorizados import ServicosAutorizados
from scripts.autenticacao import Contas, NaoAutorizado
from scripts.servicos_ciclo_versoes import PROPOSTA

CONFIG={'regras':{'R01':'obrigatoria','R07':'obrigatoria'},'limite_duracao':180,'equivalencias':{},'mancha':None}
CRITERION='aulas-sobrelotadas'
EMPTY='ASK { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }'
require=audit.require
log=audit.log

class Store(audit.ScaleStore):
    """Fixed isolated endpoint; record attempted writes, including Graph Store."""
    def __init__(self):
        super().__init__();self.updates=0;self.uploads=0;self.stages=0
    def update(self,query):
        self.updates+=1;return super().update(query)
    def upload(self,graph,path):
        self.uploads+=1;return super().upload(graph,path)
    def stage_upload(self,graph,path):
        self.stages+=1;return super().stage_upload(graph,path)


def policy():
    return {'pesos':{key:int(key==CRITERION) for key in q.CRITERIOS},'modo':'intersecao-comum','cobertura_minima_percentagem':90}


def select_edit(source,original):
    """Select a capacity-known room and class; never invent a room or capacity.

    Prefer repairing one recorded capacity violation, otherwise create one
    deliberate violation. R01 alone is affected; other suitability is not claimed.
    """
    rooms=defaultdict(set)
    for r in (source.query if isinstance(source,Graph) else source.select)(f'SELECT DISTINCT ?room ?capacity WHERE {{ ?room a {term(ADS.Sala)} ; {term(ADS.capacidadeNormal)} ?capacity }}'):
        if isinstance(r.room,URIRef): rooms[r.room].add(r.capacity)
    candidates=[]
    for room,values in rooms.items():
        try: m.version_iri(room)
        except ValueError: continue
        if len(values)==1:
            capacity=m.nonnegative_integer(next(iter(values)))
            if capacity is not None: candidates.append((capacity,str(room)))
    candidates.sort()
    require(bool(candidates),'Nenhuma sala com capacidade inequívoca.')
    snapshot=m.load_snapshot(source,original)
    results=[m.r01(snapshot,a) for a in snapshot.aulas]
    baseline={s:sum(r.estado==s for r in results) for s in m.STATES}
    for state,options,edit_label in ((q.V,reversed(candidates),'B'),(q.C,iter(candidates),'A')):
        cap,room=next(options)
        for r in results:
            n=r.evidencia['inscritos']
            if r.estado==state and room!=r.evidencia['sala'] and ((cap>=n) if state==q.V else (cap<n)):
                return {'ocorrencia':str(r.ocorrencias[0]),'sala_original':r.evidencia['sala'],'sala_teste':room,
                        'capacidade_original':r.evidencia['capacidade_normal'],'capacidade_teste':cap,'inscritos':n,
                        'variante_editada':edit_label,'baseline':baseline}
    raise ValueError('Nenhuma alteração de capacidade discriminante possível; não criar variantes.')


def expected_violations(edit):
    n=edit['baseline'][q.V]
    return {'A':n+int(edit['variante_editada']=='A'),'B':n-int(edit['variante_editada']=='B')}


def writes(source):
    return (source.updates,source.uploads,getattr(source,'stages',0))


def workflow(source,original,*,expected,root):
    """Production facade; caller owns a verified isolated copy, not /ads."""
    require(not pub.graphs(source),'Cópia com grafos nomeados inesperados.')
    base=inspect(source,original);require(base.elegivel and len(base.membros)==expected,'Âmbito divergente.')
    log('Selecionar alteração controlada de capacidade R01.')
    edit=select_edit(source,original); baseline=edit['baseline']; predicted=expected_violations(edit)
    require(sum(baseline.values())==expected,'População R01 divergente.')
    accounts=Contas(root/'contas.sqlite3');pw=token_urlsafe(24)
    accounts.bootstrap('audit-admin',pw);admin=accounts.login('audit-admin',pw)
    for name,role in [('audit-a','utilizador'),('audit-b','utilizador'),('audit-manager','responsavel_horarios')]:
        accounts.criar(admin,name,pw,[role])
    ta,tb,tm=[accounts.login(n,pw) for n in ('audit-a','audit-b','audit-manager')]
    options={'avaliacoes_root':root/'avaliacoes','politicas_root':root/'politicas'}
    svc=ServicosAutorizados(accounts,source,**options);timings={};versions={};allowed=set()
    for label,token in (('A',ta),('B',tb)):
        t=perf_counter();log(f'Criar proposta {label}: {expected} aulas')
        result=svc.criar_variante(token,original,nome=f'AUDITORIA 7F — proposta {label}')
        v=result['versao'];versions[label]=result
        mapping=plan(base,v);allowed.update({v,result['autor']}|{str(a) for _,_,a in mapping})
        require(result['aulas']==expected,'Dimensão de variante divergente.')
        timings['criacao_'+label+'_s']=round(perf_counter()-t,3)
        if label==edit['variante_editada']:
            aula=next(str(a) for o,_,a in mapping if str(o)==edit['ocorrencia'])
            svc.atualizar_aula(token,v,aula,etag=svc.estado_edicao(token,v,aula)['etag'],alteracoes={'sala':edit['sala_teste']})
        diff=svc.comparar_variantes(token,original,v,limite=1)
        require(diff['alteradas']==int(label==edit['variante_editada']) and diff['iguais']==expected-int(label==edit['variante_editada']),'Diferenças divergentes.')
        if label==edit['variante_editada']:
            require(diff['diferencas'][0]['aula_direita']==aula,'Ocorrência alterada divergente.')
        log(f'Submeter proposta {label}.');t=perf_counter()
        svc.submeter_variante(token,v,etag=svc.estado_variante(token,v)['etag'])
        timings['submissao_'+label+'_s']=round(perf_counter()-t,3)
    require(versions['A']['autor']!=versions['B']['autor'],'Autores não distintos.')
    cfg=svc.registar_configuracao(tm,CONFIG,anterior_sha256=None)
    runs={};counts={}
    for label in ('A','B'):
        t=perf_counter();log(f'Avaliar e publicar proposta {label} (R01/R07).')
        v=versions[label]['versao'];run=svc.avaliar_publicar(tm,v,revisao=1);runs[label]=run['execucao']
        rs=svc.resultados_avaliacao(ta,run['execucao'])['regras'];counts[label]=rs['R01']
        require(rs['R01'][q.V]==predicted[label] and rs['R01'][q.I]==baseline[q.I] and sum(rs['R01'].values())==expected,'R01 não corresponde à alteração prevista.')
        require(rs['R07'][q.C]==expected,'R07 divergente.')
        timings['avaliacao_'+label+'_s']=round(perf_counter()-t,3)
    entries,revisions=pub.read_registry(source);pub.check_graphs(source,entries)
    require(set(entries)==set(runs.values()) and revisions==[cfg],'Publicações divergentes.')
    require(not any(g.startswith('urn:ads:6f:preparacao:') for g in pub.graphs(source)),'Grafos de preparação residuais.')
    before=writes(source);graph_names=pub.graphs(source)
    # The report uses only the capacity criterion; no claim of overall feasibility.
    pol=svc.registar_politica_qualidade(tm,policy(),revisao_esperada=0,anterior_sha256=None)
    try: svc.comparar_qualidade(admin,list(runs.values()),revisao=1)
    except NaoAutorizado: pass
    else: raise ValueError('Administrador isolado indevidamente autorizado.')
    log('Comparar as duas avaliações publicadas, exclusivamente em leitura RDF.');t=perf_counter()
    report=svc.comparar_qualidade(ta,list(runs.values()),revisao=1);timings['comparacao_qualidade_s']=round(perf_counter()-t,3)
    r=report['relatorio'];evaluated=expected-baseline[q.I]-baseline[q.N]
    comparable=100*evaluated>=90*expected and evaluated>0
    require(r['comparavel']==comparable,'Decisão de cobertura divergente: '+str(r['motivos']))
    detail=r['criterios'][CRITERION]
    require(detail['comuns']==evaluated and detail['elegiveis']==expected,'Interseção comum divergente.')
    ranking=[]
    if comparable:
        require([x['versao'] for x in r['classificacao']]==[versions[l]['versao'] for l in ('B','A')],'Classificação divergente.')
        for label,row in zip(('B','A'),r['classificacao']):
            require(abs(row['pontuacao']['percentagem']-(100-100*predicted[label]/evaluated))<0.000001,'Pontuação divergente.')
            ranking.append({'variante':label,'posicao':row['posicao'],'pontuacao':row['pontuacao']['percentagem'],'viabilidade':row['viabilidade']})
    else: require(not r['classificacao'],'Classificação indevida com cobertura insuficiente.')
    reopened=ServicosAutorizados(Contas(accounts.path),source,**options)
    require(reopened.relatorio_qualidade(tb,report['id'])==report and len(reopened.historico_qualidade(ta)['itens'])==1,'Relatório não recuperado.')
    require(writes(source)==before and pub.graphs(source)==graph_names and pub.read_registry(source)==(entries,revisions),'Escrita RDF indevida durante qualidade.')
    for entry in entries.values():
        require(source.fingerprint(pub.graph_iri(entry['grafo']))==entry['impressao'],'Conteúdo de avaliação alterado durante a comparação.')
    for label in ('A','B'):
        require(source.ask(f'ASK {{ {term(URIRef(versions[label]["versao"]))} {term(ADS.estadoVersao)} {term(PROPOSTA)} }}'),'Classificação alterou o estado da proposta.')
    return {'variantes':2,'autores_distintos':2,'aulas_por_variante':expected,'alteracao_controlada':edit,
            'R01_por_variante':counts,'politica_sha256':pol['sha256'],'cobertura_comum':detail['cobertura_comum'],
            'comparavel':comparable,'motivos':r['motivos'],'classificacao':ranking,'avaliacoes_publicadas':2,
            'relatorios_persistidos':1,'relatorio_sha256':report['sha256'],'escritas_rdf_durante_qualidade':0,
            'estados':'proposta (sem publicacao automatica)','tempos':timings},allowed


def guard_empty(target):
    require(not target.ask(EMPTY),'Dataset de teste não vazio; nenhuma escrita.')


def check_history(source,root,registry,tag):
    require(audit.history(source)==registry,'Histórico 4F alterado.')
    for idx,entry in enumerate(registry[0].values()):
        p=root/f'{tag}-{idx}.nt';audit.download(source,isolated=False,path=p,graph=entry['grafo'])
        require(pub.fingerprint(p)==entry['impressao'],'Avaliação histórica alterada.');p.unlink()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ambito',choices=('s1','s2'),default='s1')
    parser.add_argument('--evidencias',type=Path)
    args=parser.parse_args();source=audit.FusekiClient(timeout=600);target=Store()
    log('Origem SÓ LEITURA: '+audit.BASE_URL+' | destino exclusivo: '+audit.TEST_URL);guard_empty(target)
    if args.evidencias:
        args.evidencias.mkdir(parents=True, exist_ok=False)
    with (nullcontext(args.evidencias) if args.evidencias else TemporaryDirectory(prefix='ads-7f-')) as tmp:
        root=Path(tmp);start=perf_counter();log('Verificar referência e histórico 4F.')
        audit.historical_counts(source);refs=audit.bases(source)
        require(all(refs[k]['sha256_identidades_ambito']==h for k,h in audit.IDENTITY_HASHES.items()),'Identidades históricas divergentes.')
        registry=audit.history(source);check_history(source,root,registry,'historico-inicial')
        path=root/'original.nt';audit.download(source,isolated=False,path=path);baseline=audit.scan(path)
        require(baseline.fingerprint()==audit.OBSERVED_6F1,'Impressão histórica divergente.')
        log('Carregar e verificar cópia isolada.');target.seed(path)
        copy=root/'copia.nt';audit.download(target,isolated=True,path=copy);audit.preserved(baseline,audit.scan(copy,baseline=baseline),exact=True)
        if args.evidencias is None:
            copy.unlink()
        expected=25849 if args.ambito=='s1' else 33
        result,allowed=workflow(target,audit.HISTORICAL+args.ambito+'-original',expected=expected,root=root)
        log('Verificar originais e representações na cópia final.')
        final_path=root/'final.nt';audit.download(target,isolated=True,path=final_path)
        final=audit.scan(final_path,baseline=baseline,allowed=allowed);audit.preserved(baseline,final)
        require(audit.count(target,f'?s a {term(ADS.Aula)}')==26019+2*expected,'Representações divergentes.')
        require(audit.count(target,f'?s a {term(ADS.OcorrenciaAula)}')==26019,'Ocorrências divergentes.')
        require(audit.count(target,f'?s a {term(ADS.VersaoHorario)}')==5,'Versões divergentes.')
        log('Verificar novamente origem 3030 e publicações históricas.')
        audit.historical_counts(source);check_history(source,root,registry,'historico-final')
        end=root/'original-final.nt';audit.download(source,isolated=False,path=end);audit.preserved(baseline,audit.scan(end,baseline=baseline),exact=True)
        report={'ambito':args.ambito,'dados':'copia dos dados historicos; contas e alteracao sinteticas',
                         'original':baseline.fingerprint(),'triplos_copia_final':final.count,'ocorrencias_permanentes':26019,
                         'representacoes_total':26019+2*expected,'historico_avaliacoes':'preservado','originais':'preservados',
                         'resultado':result,'tempo_total_s':round(perf_counter()-start,3),'maior_query_bytes':target.max_query,
                         'maior_update_bytes':target.max_update,'maior_preparacao_nt_bytes':getattr(target,'max_stage',0)}
        if args.evidencias:
            (root/'resultado.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
        log('Fase 7F: comparação auditada na cópia isolada; nenhuma escrita em /ads.')

if __name__=='__main__':
    try: main()
    except (ValueError,RuntimeError,OSError) as exc: raise SystemExit('ERRO: '+str(exc)+' Não repetir escrita; conservar /ads e verificar apenas 3031.')
