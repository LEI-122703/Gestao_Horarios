"""Auditoria integrada de pedidos sobre s1 ou s2, só escrita em 3031.
A cópia do grafo padrão é integral; contas, pedido e decisão são de teste.
Não publica alterações no dataset original nem usa as contas do utilizador.
"""
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from secrets import token_urlsafe
from time import perf_counter
import argparse
import json
from rdflib import Graph, RDF, URIRef
from . import auditoria_versoes as audit
from scripts import publicar_avaliacoes_fuseki as pub, motor_regras as m
from .auditoria_qualidade import Store, guard_empty, check_history
from scripts.bases_variantes import ADS, inspect, plan
from scripts.servicos_atualizacao import term
from scripts.servicos_variantes import snapshot, outgoing, equivalent
from scripts.servicos_decisao_pedidos import room_pattern, query_rows, freeze, interval, check_room, favorable, VIGOR, ARCHIVED
from scripts.servicos_autorizados import ServicosAutorizados
from scripts.autenticacao import Contas, NaoAutorizado
from scripts.validar_integridade_pedidos import validate_requests
from scripts.validar_integridade_versoes import validate_versions

CATALOG = Path(__file__).resolve().parents[2]/'data/sample/salas.csv'
CONFIG={'regras':{r:'obrigatoria' for r in ('R01','R05','R07')},'limite_duracao':180,'equivalencias':{},'mancha':None}
require=audit.require
log=audit.log
SCOPES = {'s1': 25849, 's2': 33}
PERMANENT = 26019


def expected_counts(scope):
    lessons = SCOPES[scope]
    return lessons, PERMANENT + 2 * lessons


@contextmanager
def evidence_directory(directory, prefix):
    if directory is None:
        with TemporaryDirectory(prefix=prefix) as temporary:
            yield Path(temporary)
    else:
        directory.mkdir(parents=True, exist_ok=False)
        yield directory


def candidate(rows, room_rows, catalog, *, with_legacy_evidence=False):
    """Escolha determinística, apenas com as três verificações confirmadas.
    O pedido real será novamente analisado e revalidado pelos serviços.
    """
    lessons=defaultdict(lambda:defaultdict(set)); by=defaultdict(lambda:defaultdict(set))
    for a,p,o in rows: lessons[a][p].add(o)
    for a,p,o in room_rows: by[a][p].add(o)
    rooms=sorted(a for a,d in by.items() if isinstance(a,URIRef) and ADS.Sala in d[RDF.type])
    refs={a:freeze(d) for a,d in by.items()}; slots=defaultdict(list)
    for a,d in lessons.items():
        for room in d[ADS.ocorreEm]: slots[room].append(a)
    for a,d in sorted(lessons.items()):
        if interval(d) is None or len(d[ADS.ocorreEm])!=1 or len(d[ADS.representaOcorrencia])!=1: continue
        if with_legacy_evidence and not (d[ADS.caracteristicaReal] and d[ADS.lotacaoReportada]):
            continue
        old=next(iter(d[ADS.ocorreEm]))
        if old not in rooms: continue
        for room in rooms:
            if room==old: continue
            item=check_room(lessons,refs,a,room,catalog,slots)
            if favorable(item):
                return {'aula_original':str(a),'ocorrencia':str(next(iter(d[ADS.representaOcorrencia]))),'sala_original':str(old),'sala_teste':str(room),
                        'capacidade':item['evidencia_capacidade'],'adequacao':item['evidencia_adequacao']}
    raise ValueError('Nenhuma alternativa confirmada nas três verificações; não criar variantes.')


def allowed_request_subjects(source, request):
    """Apenas entidades ligadas ao pedido verificado, não prefixos genéricos."""
    r=URIRef(request); nodes={r}; counts={}
    for label,cls,prop in [('eventos','EventoPedido','eventoDoPedido'),('analises','AnalisePedido','analiseDoPedido')]:
        found={x.n for x in source.select(f'SELECT DISTINCT ?n WHERE {{ ?n a {term(ADS[cls])}; {term(ADS[prop])} {term(r)} }}')}
        require(all(isinstance(x,URIRef) for x in found),'Identidade inesperada.'); nodes|=found;counts[label]=len(found)
        if label=='analises':
            for a in found:
                refs={x.n for x in source.select(f'SELECT DISTINCT ?n WHERE {{ {term(a)} {term(ADS.revisaoReferenciaAnalise)} ?n . ?n a {term(ADS.RevisaoDadosReferencia)} }}')}
                alts={x.n for x in source.select(f'SELECT DISTINCT ?n WHERE {{ ?n a {term(ADS.AlternativaSala)}; {term(ADS.alternativaDaAnalise)} {term(a)} }}')}
                require(len(refs)==1 and 0<len(alts)<=500 and all(isinstance(x,URIRef) for x in refs|alts),'Análise incompleta.')
                nodes|=refs|alts
                counts['alternativas']=counts.get('alternativas',0)+len(alts)
    require(counts['eventos']==4 and counts['analises']==3,'Histórico do pedido divergente.')
    return nodes,counts


def workflow(source,original,*,expected,root,catalog_path=CATALOG,with_legacy_evidence=False):
    require(not pub.graphs(source),'Cópia com grafos nomeados inesperados.')
    base=inspect(source,original);require(base.elegivel and len(base.membros)==expected,'Âmbito divergente.')
    catalog=m.load_catalog(catalog_path)
    edit=candidate(snapshot(source,base.versao),query_rows(source,room_pattern()),catalog,
                   with_legacy_evidence=with_legacy_evidence)
    accounts=Contas(root/'contas.sqlite3');pw=token_urlsafe(24)
    accounts.bootstrap('audit-admin',pw);admin=accounts.login('audit-admin',pw)
    for name,role in [('audit-author','utilizador'),('audit-manager','responsavel_horarios')]:accounts.criar(admin,name,pw,[role])
    author,manager=[accounts.login(n,pw) for n in ('audit-author','audit-manager')]
    options={'avaliacoes_root':root/'avaliacoes','catalogo':catalog_path};svc=ServicosAutorizados(accounts,source,**options)
    timings={}; t=perf_counter();log(f'Criar e colocar em vigor variante de {expected} aulas.')
    created=svc.criar_variante(author,original,nome='AUDITORIA 8C — base em vigor');v=created['versao']
    mapping=plan(base,v); a=next(str(a) for o,_,a in mapping if str(o)==edit['ocorrencia'])
    svc.submeter_variante(author,v,etag=svc.estado_variante(author,v)['etag'])
    svc.publicar_versao(manager,v,etag=svc.estado_variante(manager,v)['etag'])
    initial=svc.comparar_variantes(author,original,v,limite=1);require(initial['alteradas']==0 and initial['iguais']==expected,'Cópia inicial divergente.')
    prior_nodes={URIRef(v),URIRef(created['autor'])}|{a for _,_,a in mapping}
    before=outgoing(source,prior_nodes);timings['preparar_base_s']=round(perf_counter()-t,3)
    t=perf_counter();log('Submeter, analisar, aprovar e aplicar pedido.')
    r=svc.submeter_pedido(author,v,a,motivo='Mudança experimental para auditoria 8C',sala_pretendida=edit['sala_teste'])
    request=r['pedido'];denials=0
    try:svc.analisar_pedido(author,request,etag=r['etag'])
    except NaoAutorizado:denials+=1
    else:raise ValueError('Análise indevida aceite.')
    r=svc.analisar_pedido(manager,request,etag=r['etag']);require(r['analise']['recomendada']==edit['sala_teste'],'Recomendação divergente.')
    r=svc.decidir_pedido(manager,request,etag=r['etag'],aprovar=True,sala=edit['sala_teste'],motivo='Três verificações conformes.')
    r=svc.aplicar_pedido(manager,request,etag=r['etag']);require(r['estado']=='aplicado' and r['versao_base_aplicacao']==v,'Aplicação divergente.')
    result=r['versao_resultante'];result_node=URIRef(result)
    require(source.ask(f'ASK {{ {term(URIRef(v))} {term(ADS.estadoVersao)} {term(ARCHIVED)} . {term(result_node)} {term(ADS.estadoVersao)} {term(VIGOR)} }}'),'Transição divergente.')
    require(equivalent(outgoing(source,prior_nodes),(before-{(URIRef(v),ADS.estadoVersao,VIGOR)})|{(URIRef(v),ADS.estadoVersao,ARCHIVED)}),'Base em vigor anterior alterada fora do estado.')
    diff=svc.comparar_variantes(author,v,result,limite=1)
    require(diff['alteradas']==1 and diff['iguais']==expected-1,'Aplicação alterou outras ocorrências.')
    change=diff['diferencas'][0];require(change['ocorrencia']==edit['ocorrencia'] and 'ocorreEm' in change['campos'] and set(change['campos'])<={'ocorreEm','caracteristicaReal','lotacaoReportada'},'Atributos alterados divergentes.')
    require(change['campos']['ocorreEm']['direita']==[['iri',edit['sala_teste']]],'Sala resultante divergente.')
    if with_legacy_evidence:
        require({'caracteristicaReal','lotacaoReportada'}<=set(change['campos']), 'Prova esperada da remoção incompleta.')
    require(all(not change['campos'][k]['direita'] for k in ('caracteristicaReal','lotacaoReportada') if k in change['campos']),'Evidência antiga conservada.')
    require(len(svc.analises_pedido(author,request))==3,'Histórico de análises divergente.')
    nodes,counts=allowed_request_subjects(source,request)
    require(svc._avaliacoes._immutable(result_node) is not None,'Prova de aplicação não reconhecida.')
    try:svc.aplicar_pedido(manager,request,etag=r['etag'])
    except NaoAutorizado:denials+=1
    else:raise ValueError('Aplicação duplicada aceite.')
    timings['pedido_e_aplicacao_s']=round(perf_counter()-t,3)
    t=perf_counter();log('Avaliar versão resultante (R01, R05 e R07).')
    cfg=svc.registar_configuracao(manager,CONFIG,anterior_sha256=None)
    run=svc.avaliar_publicar(manager,result,revisao=1)
    results=svc.resultados_avaliacao(author,run['execucao'])['regras']
    require(set(results)==set(CONFIG['regras']) and all(sum(x.values())==expected for x in results.values()),'População da avaliação divergente.')
    require(results['R07']['Conforme']==expected,'Intervalos divergentes.')
    snap=m.load_snapshot(source,result_node)
    target=next(a for a in snap.aulas if str(a.ocorrencia)==edit['ocorrencia'])
    require(m.r01(snap,target).estado=='Conforme' and m.r05(snap,target,catalog).estado=='Conforme','Capacidade ou adequação divergente após aplicação.')
    entries,revs=pub.read_registry(source);pub.check_graphs(source,entries)
    require(set(entries)=={run['execucao']} and revs==[cfg],'Histórico da avaliação divergente.')
    package=root/'avaliacoes'/'execucoes'/run['execucao'].removeprefix(pub.RUN_PREFIX)
    require(pub.verify(source,package)['verificacao']=='equivalente','Publicação divergente.')
    require(not any(g.startswith('urn:ads:6f:preparacao:') for g in pub.graphs(source)),'Grafos temporários residuais.')
    reopened=ServicosAutorizados(Contas(accounts.path),source,**options)
    require(reopened.consultar_pedido(author,request)['estado']=='aplicado','Pedido não recuperado.')
    timings['avaliacao_s']=round(perf_counter()-t,3)
    allowed=prior_nodes|nodes|{result_node,URIRef(accounts.principal(manager).pessoa)}|{a for _,_,a in plan(base,result)}
    return {'aulas_por_versao':expected,'pedido':request,'estado':'aplicado','versao_base':v,'versao_resultante':result,
            'alteracao':edit,'ocorrencias_alteradas':1,'ocorrencias_iguais':expected-1,'campos_alterados':sorted(change['campos']),
            'operacoes_recusadas':denials,'prova_aplicacao':True,'avaliacao':results,'avaliacoes_publicadas':1,'tempos':timings,**counts},allowed


def validate_final(graph):
    pd=validate_requests(graph);vd=validate_versions(graph)
    require(not pd,'Diagnósticos de pedidos: '+str(pd[:10]));require(not vd,'Diagnósticos de versões: '+str(vd[:10]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ambito', choices=SCOPES, default='s2')
    parser.add_argument('--evidencias', type=Path)
    args = parser.parse_args()
    expected, total = expected_counts(args.ambito)
    source=audit.FusekiClient(timeout=600);target=Store()
    log('Origem SÓ LEITURA: '+audit.BASE_URL+' | destino exclusivo: '+audit.TEST_URL);guard_empty(target)
    with evidence_directory(args.evidencias, 'ads-8c-') as root:
        start=perf_counter();log('Verificar referência e histórico 4F.')
        audit.historical_counts(source);refs=audit.bases(source)
        require(all(refs[k]['sha256_identidades_ambito']==h for k,h in audit.IDENTITY_HASHES.items()),'Identidades históricas divergentes.')
        registry=audit.history(source);check_history(source,root,registry,'historico-inicial')
        path=root/'original.nt';audit.download(source,isolated=False,path=path);baseline=audit.scan(path)
        require(baseline.fingerprint()==audit.OBSERVED_6F1,'Impressão histórica divergente.')
        log('Carregar cópia isolada e verificar equivalência.');target.seed(path)
        copy=root/'copia.nt';audit.download(target,isolated=True,path=copy);audit.preserved(baseline,audit.scan(copy,baseline=baseline),exact=True)
        if args.evidencias is None:
            copy.unlink()
        result,allowed=workflow(target,audit.HISTORICAL+args.ambito+'-original',expected=expected,root=root,
                                with_legacy_evidence=args.ambito=='s1')
        if args.ambito == 's1':
            require(target.stages > 0 and target.max_stage > 0, 'Preparação escalável não observada em s1.')
        log('Validar integridade e preservação do grafo final.');final_path=root/'final.nt';audit.download(target,isolated=True,path=final_path)
        final=audit.scan(final_path,baseline=baseline,allowed=allowed);audit.preserved(baseline,final)
        require(audit.count(target,f'?s a {term(ADS.Aula)}')==total,'Representações divergentes.')
        require(audit.count(target,f'?s a {term(ADS.OcorrenciaAula)}')==PERMANENT,'Ocorrências divergentes.')
        require(audit.count(target,f'?s a {term(ADS.VersaoHorario)}')==5,'Versões divergentes.')
        require(audit.count(target,f'?s a {term(ADS.PedidoMudancaSala)}')==1,'Pedidos divergentes.')
        validate_final(Graph().parse(final_path,format='nt'))
        log('Confirmar novamente origem 3030 e publicações históricas.');audit.historical_counts(source);check_history(source,root,registry,'historico-final')
        end=root/'original-final.nt';audit.download(source,isolated=False,path=end);audit.preserved(baseline,audit.scan(end,baseline=baseline),exact=True)
        report={'ambito':args.ambito,'dados':'copia dos dados historicos; contas e pedido sinteticos','original':baseline.fingerprint(),
                          'triplos_copia_final':final.count,'ocorrencias_permanentes':PERMANENT,'representacoes_total':total,'versoes':5,
                          'historico_avaliacoes':'preservado','originais':'preservados','diagnosticos_pedidos':0,'diagnosticos_versoes':0,
                          'resultado':result,'tempo_total_s':round(perf_counter()-start,3),
                          'maior_query_bytes':target.max_query,'maior_update_bytes':target.max_update,
                          'maior_preparacao_nt_bytes':getattr(target,'max_stage',0),'grafos_de_preparacao':target.stages}
        if args.evidencias is not None:
            (root/'resultado.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
        log('Pedido aplicado na cópia isolada; nenhuma escrita em /ads.')

if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,OSError) as exc:raise SystemExit('ERRO: '+str(exc)+' Inspecionar 3031; não repetir automaticamente nem apagar /ads.')
