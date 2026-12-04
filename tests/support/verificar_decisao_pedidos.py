"""8B: cenário completo fictício; apenas endpoint isolado da porta 3031."""
import argparse,json,secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from rdflib import RDF,RDFS,Literal,URIRef
from .verificar_pedidos import seed_fixture
from .verificar_criacao_variantes import IsolatedClient,TEST_URL,all_rows,require
from scripts.servicos_autorizados import ServicosAutorizados
from scripts.autenticacao import Contas,NaoAutorizado
from scripts.servicos_decisao_pedidos import ADS,APPROVED,ARCHIVED,VIGOR,ConflitoAtualizacao,actor_triples
from scripts.servicos_variantes import triple,ordered,equivalent
from scripts.publicar_avaliacoes_fuseki import term_key
from scripts.servicos_atualizacao import canonical
from scripts.modelo_ontologia import load_model
from scripts.validar_integridade_pedidos import validate_requests
from scripts.validar_integridade_versoes import validate_versions


def fixture(path):
    seed,rooms,vs,lessons,o=seed_fixture()
    feature=ADS['8b-demo-feature']; seed|={(feature,RDF.type,ADS.CaracteristicaSala),(feature,RDFS.label,Literal('Projetor'))}
    for i,room in enumerate(rooms):
        seed|={(room,RDFS.label,Literal('8B-'+str(i))),(room,ADS.temCaracteristica,feature)}
    # The source fixtures already give labels; replace them to avoid ambiguous names.
    seed={t for t in seed if not(t[0] in rooms and t[1]==RDFS.label and not str(t[2]).startswith('8B-'))}
    for lesson in lessons: seed.add((lesson,ADS.caracteristicaPedida,Literal('Projetor')))
    seed|={(lessons[1],ADS.caracteristicaReal,Literal('Projetor')),(lessons[1],ADS.lotacaoReportada,Literal(30))}
    # The old room evidence exists only in the active representation; it must not be copied.
    path.write_text('Edifício;Nome sala;Capacidade Normal;Capacidade Exame;Nº características;Projetor\n'+''.join(f'Teste;8B-{i};30;30;1;X\n' for i in range(3)),encoding='utf-8')
    return seed,rooms,vs,lessons,o


def preservation(before,after,active,person,*,exact=True):
    """Only the archive transition and manager role addition are permitted."""
    subjects={s for s,p,o in before}
    expected=(before-{(active,ADS.estadoVersao,VIGOR)})|{(active,ADS.estadoVersao,ARCHIVED),(person,RDF.type,ADS.ResponsavelHorario)}
    observed={t for t in after if t[0] in subjects}
    def key(t): return canonical([term_key(x) for x in t])
    from collections import Counter
    if exact:
        missing=expected-observed; extra=observed-expected
        return {'equivalente':not missing and not extra,'modo':'leitura-antes-e-depois',
                'ausentes':len(missing),'inesperados':len(extra),
                'amostra_ausentes':list(map(key,ordered(missing)[:10])),
                'amostra_inesperados':list(map(key,ordered(extra)[:10]))}
    e=Counter(map(key,expected)); o=Counter(map(key,observed)); missing=e-o; extra=o-e
    return {'equivalente':not missing and not extra,'modo':'reconstrucao-fixture-equivalencia-rdf',
            'ausentes':sum(missing.values()),'inesperados':sum(extra.values()),
            'diferencas_representacao_bruta':len(expected-observed)+len(observed-expected),
            'amostra_ausentes':list(sorted(missing))[:10],'amostra_inesperados':list(sorted(extra))[:10]}


def inspect_existing(source):
    """Read only: reconstruct the deterministic synthetic fixture, no new accounts."""
    with TemporaryDirectory(prefix='ads-8b-inspecao-') as tmp:
        seed,rooms,vs,lessons,o=fixture(Path(tmp)/'catalogo.csv')
    after=all_rows(source); g=load_model()
    for t in after: g.add(t)
    authors=[set(g.objects(v,ADS.criadaPor)) for v in vs[1:]]
    require(len(authors[0])==1 and authors[0]==authors[1],'Autor sintético original ausente ou ambíguo.')
    person=next(iter(authors[0])); require(isinstance(person,URIRef) and str(person).startswith(str(ADS)+'conta-pessoa-'),'Autor sintético inválido.')
    seed|=actor_triples(person)|{(vs[1],ADS.criadaPor,person),(vs[2],ADS.criadaPor,person)}
    report=preservation(seed,after,vs[1],person,exact=False)
    requests=set(g.subjects(RDF.type,ADS.PedidoMudancaSala)); applied={r for r in requests if g.value(r,ADS.estadoMudancaSala)==ADS['pedido-aplicado']}
    rejected={r for r in requests if g.value(r,ADS.estadoMudancaSala)==ADS['pedido-rejeitado']}
    active=set(g.subjects(ADS.estadoVersao,VIGOR)); result=set(g.objects(next(iter(applied)),ADS.versaoResultante)) if len(applied)==1 else set()
    new_lessons={a for v in result for a in g.subjects(ADS.pertenceAVersao,v)}
    room_ok=(len(new_lessons)==1 and all(g.value(a,ADS.ocorreEm)==rooms[2] and g.value(a,ADS.representaOcorrencia)==o and not list(g.objects(a,ADS.caracteristicaReal)) and not list(g.objects(a,ADS.lotacaoReportada)) for a in new_lessons))
    pd=validate_requests(g); vd=validate_versions(g)
    proof=False; proof_error=None
    if len(result)==1:
        from scripts.servicos_avaliacoes import Avaliacoes
        try: proof=Avaliacoes(None,source)._immutable(next(iter(result))) is not None
        except (ValueError,RuntimeError,OSError,NaoAutorizado) as exc: proof_error=str(exc)
    counts={'pedidos':len(requests),'aplicados':len(applied),'rejeitados':len(rejected),'analises':len(set(g.subjects(RDF.type,ADS.AnalisePedido))),
            'eventos':len(set(g.subjects(RDF.type,ADS.EventoPedido))),'versoes_em_vigor':len(active),'ocorrencias_permanentes':len(set(g.subjects(RDF.type,ADS.OcorrenciaAula))),'representacoes_total':len(set(g.subjects(RDF.type,ADS.Aula)))}
    ok=report['equivalente'] and not pd and not vd and tuple(counts.values())==(2,1,1,4,7,1,1,4) and active==result and room_ok and proof
    return {'dados':'EXCLUSIVAMENTE SINTETICOS','verificacao':'somente leitura','preservacao':report,'contagens':counts,
            'sala_e_evidencia':room_ok,'prova_aplicacao':proof,'erro_prova':proof_error,'diagnosticos_pedidos':pd,'diagnosticos_versoes':vd,'estado_confirmado':ok}


def verify(source):
    empty='{ ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } }'
    if source.ask('ASK { '+empty+' }'): raise ValueError('Dataset de teste não vazio; reiniciar apenas o Fuseki de teste.')
    with TemporaryDirectory(prefix='ads-8b-') as tmp:
        tmp=Path(tmp);catalog=tmp/'catalogo.csv';seed,rooms,vs,lessons,o=fixture(catalog)
        c=Contas(tmp/'contas.sqlite3');pw=secrets.token_urlsafe(24);c.bootstrap('admin',pw);admin=c.login('admin',pw)
        for name,role in [('a','utilizador'),('b','utilizador'),('gestor','responsavel_horarios')]:c.criar(admin,'demo-'+name,pw,[role])
        a,b,manager=[c.login('demo-'+name,pw) for name in ('a','b','gestor')]
        person=URIRef(c.principal(manager).pessoa); seed|=actor_triples(person)|{(vs[1],ADS.criadaPor,person),(vs[2],ADS.criadaPor,person)}
        source.update('INSERT { '+' '.join(map(triple,ordered(seed)))+' } WHERE { FILTER NOT EXISTS { '+empty+' } }')
        before=all_rows(source); require(equivalent(before,seed),'Carga divergente.')
        svc=ServicosAutorizados(c,source,catalogo=catalog)
        r=svc.submeter_pedido(a,str(vs[1]),str(lessons[1]),motivo='Ruído',sala_pretendida=str(rooms[2]))
        other=svc.submeter_pedido(b,str(vs[1]),str(lessons[1]),motivo='Climatização')
        denials=0
        for token in (a,admin):
            try:svc.analisar_pedido(token,r['pedido'],etag=r['etag'])
            except NaoAutorizado:denials+=1
            else:raise RuntimeError('Análise indevida aceite.')
        r=svc.analisar_pedido(manager,r['pedido'],etag=r['etag']); require(r['analise']['recomendada']==str(rooms[2]),'Recomendação divergente.')
        other=svc.analisar_pedido(manager,other['pedido'],etag=other['etag'])
        other=svc.decidir_pedido(manager,other['pedido'],etag=other['etag'],aprovar=False,motivo='Pedido alternativo rejeitado no cenário.')
        r=svc.decidir_pedido(manager,r['pedido'],etag=r['etag'],aprovar=True,sala=str(rooms[2]),motivo='Três verificações conformes.')
        r=svc.aplicar_pedido(manager,r['pedido'],etag=r['etag']); require(r['estado']=='aplicado','Aplicação divergente.')
        require(len(svc.analises_pedido(a,r['pedido']))==3,'Histórico de análises incompleto.')
        after=all_rows(source);g=load_model()
        for t in after:g.add(t)
        require(not validate_requests(g),'Diagnósticos pedidos: '+str(validate_requests(g)))
        require(not validate_versions(g),'Diagnósticos versões: '+str(validate_versions(g)))
        preserved=preservation(before,after,vs[1],person)
        require(preserved['equivalente'],'Dados originais alterados: '+json.dumps(preserved,ensure_ascii=False))
        v=URIRef(r['versao_resultante']); lesson=next(g.subjects(ADS.pertenceAVersao,v))
        require(g.value(lesson,ADS.ocorreEm)==rooms[2] and not list(g.objects(lesson,ADS.caracteristicaReal)) and not list(g.objects(lesson,ADS.lotacaoReportada)),'Sala/evidência divergente.')
        require(svc._avaliacoes._immutable(v) is not None,'Prova de aplicação não reconhecida.')
        requests=set(g.subjects(RDF.type,ADS.PedidoMudancaSala)); analyses=set(g.subjects(RDF.type,ADS.AnalisePedido)); events=set(g.subjects(RDF.type,ADS.EventoPedido))
        summary={'dados':'EXCLUSIVAMENTE SINTETICOS','pedidos':len(requests),'aplicados':sum(g.value(x,ADS.estadoMudancaSala)==ADS['pedido-aplicado'] for x in requests),
                 'rejeitados':sum(g.value(x,ADS.estadoMudancaSala)==ADS['pedido-rejeitado'] for x in requests),'analises':len(analyses),'eventos':len(events),
                 'versoes_em_vigor':len(set(g.subjects(ADS.estadoVersao,VIGOR))),'ocorrencias_permanentes':len(set(g.subjects(RDF.type,ADS.OcorrenciaAula))),
                 'representacoes_total':len(set(g.subjects(RDF.type,ADS.Aula))),'operacoes_recusadas':denials,
                 'evidencia_sala_antiga':'removida apenas da nova representação','originais':'preservados','diagnosticos_pedidos':0,'diagnosticos_versoes':0}
        require(tuple(summary[k] for k in ('pedidos','aplicados','rejeitados','analises','eventos','versoes_em_vigor','ocorrencias_permanentes','representacoes_total','operacoes_recusadas'))==(2,1,1,4,7,1,1,4,2),'Contagens da demonstração divergentes.')
        return summary


if __name__=='__main__':
    print('Destino exclusivo: '+TEST_URL,flush=True)
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--inspecionar',action='store_true',help='Inspecionar a demonstração existente sem escritas.'); args=parser.parse_args()
    try:
        client=IsolatedClient()
        if args.inspecionar:
            client.allow_update=False
            report=inspect_existing(client); print(json.dumps(report,ensure_ascii=False,indent=2,default=str))
            if not report['estado_confirmado']: raise SystemExit(1)
        else: print(json.dumps(verify(client),ensure_ascii=False,indent=2))
    except (ValueError,RuntimeError,OSError) as exc: raise SystemExit('ERRO: '+str(exc)+' Inspecionar estado; não repetir automaticamente nem apagar /ads.')
