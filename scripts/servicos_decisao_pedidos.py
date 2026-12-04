"""8B — análise de sala e aplicação atómica de uma mudança autorizada.
Disponibilidade limitada à ocupação explicitamente registada na versão em vigor.
Catálogo de características é uma dependência de confiança do servidor.
"""
from collections import defaultdict
from datetime import date,time
from pathlib import Path
from types import MappingProxyType
from uuid import uuid4
import re
from rdflib import RDF,RDFS,OWL,XSD,Literal,URIRef,Namespace
import json
from .publicar_avaliacoes_fuseki import Fingerprint
from . import motor_regras as m
from .modelo_ontologia import ROOT
from .servicos_pedidos import (Pedidos,ADS,require,reason,pattern,typed,scope,event_rows,instant,
    read_request,PENDENTE,ANALISE,APROVADO,REJEITADO,APLICADO,VIGOR,DECISIONS)
from .servicos_atualizacao import (iri,term,state,exact_guards,unique_iri,digest,canonical,
    ConflitoAtualizacao,EscritaIncerta)
from .servicos_variantes import (actor_triples,compatible_actor,outgoing,equivalent,collision_guard,
    ordered,triple,values,snapshot,scope_pattern,PROPS,snapshot_guards)
from .bases_variantes import prop
from .versoes_horarios import representation_iri
from .preparacao_variantes import Stage,needs_stage,guards as stage_guards
from .permissoes import Acao,Perfil,Recurso
from .autenticacao import NaoAutorizado

AUD=Namespace('urn:ads:8b:auditoria:'); REG=AUD.registo

def content_hash(rows):
    fp=Fingerprint()
    for row in rows: fp.triple(*row)
    return fp.finish()['sha256_valores_rdf']

APPROVED=ADS['tipo-alteracao-aprovada']; ARCHIVED=ADS['estado-arquivada']
STATUS={'Conforme':ADS['validacao-conforme'],'Violação':ADS['validacao-violacao'],'Indeterminado':ADS['validacao-indeterminado'],'Não aplicável':ADS['validacao-nao-aplicavel']}
CHECKS=('disponibilidade','capacidade','adequacao')


def row_guard(pattern_,rows):
    expected=values(['?a','?p','?o'],ordered(rows))
    return [f'FILTER NOT EXISTS {{ {{ {pattern_} }} MINUS {{ {expected} }} }}',
            f'FILTER NOT EXISTS {{ {{ {expected} }} MINUS {{ {pattern_} }} }}']


def query_rows(source,pat):
    return {(r.a,r.p,r.o) for r in source.select('SELECT DISTINCT ?a ?p ?o WHERE { '+pat+' }')}


def room_pattern():
    # Normalize inverse feature links; all explicitly typed rooms including unused rooms.
    fields=values(['?p'],[(p,) for p in (RDF.type,RDFS.label,ADS.capacidadeNormal,ADS.temCaracteristica)])
    features=values(['?p'],[(p,) for p in (RDF.type,RDFS.label)])
    return ('{ ?a a '+term(ADS.Sala)+' . '+fields+' ?a ?p ?o } UNION '
            '{ ?a a '+term(ADS.Sala)+' . ?o '+term(ADS.caracteristicaDeSala)+' ?a . BIND('+term(ADS.temCaracteristica)+' AS ?p) } UNION '
            '{ ?room a '+term(ADS.Sala)+' ; '+prop('temCaracteristica','caracteristicaDeSala')+' ?a . '+features+' ?a ?p ?o }')


def freeze(by):
    return MappingProxyType({str(p):tuple(sorted(v,key=term)) for p,v in by.items()})


def interval(fields):
    day,d=m.temporal(tuple(fields[ADS.dataAula]),'data',XSD.date,date)
    start,s=m.temporal(tuple(fields[ADS.horaInicio]),'início',XSD.time,time)
    end,e=m.temporal(tuple(fields[ADS.horaFim]),'fim',XSD.time,time)
    return None if d or s or e or start>=end else (day,start,end)


def check_room(lessons,refs,target,room,catalog,slots=None):
    fields=lessons[target]; own=interval(fields)
    require(own is not None,'Intervalo da ocorrência inválido.')
    # A missing room is not a recorded reservation; invalid temporal data on a
    # candidate room is indeterminate unless a known different day excludes it.
    unknown=[]; conflicts=[]
    for a,data in ((a,lessons[a]) for a in (slots.get(room,()) if slots is not None else lessons)):
        if a==target or room not in data[ADS.ocorreEm]: continue
        d,_=m.temporal(tuple(data[ADS.dataAula]),'data',XSD.date,date)
        if d is not None and d!=own[0]: continue
        other=interval(data)
        if other is None or len(data[ADS.ocorreEm])!=1:
            if other is None or other[1]<own[2] and own[1]<other[2]: unknown.append(str(a))
        elif other[0]==own[0] and other[1]<own[2] and own[1]<other[2]: conflicts.append(str(a))
    # Identical intervals also block approval: no presumption of a shared session.
    avail='Violação' if conflicts else 'Indeterminado' if unknown else 'Conforme'
    values_=dict(fields); values_[ADS.ocorreEm]={room}; values_.pop(ADS.caracteristicaReal,None); values_.pop(ADS.lotacaoReportada,None)
    a=m.AulaDados(target,next(iter(fields[ADS.representaOcorrencia])),freeze(values_))
    snap=m.Snapshot(next(iter(fields[ADS.pertenceAVersao])),(a,),refs)
    cap=m.r01(snap,a); suit=m.r05(snap,a,catalog)
    # A request to change a room for an explicitly room-exempt class is not approved.
    return {'sala':str(room),'disponibilidade':avail,'capacidade':cap.estado,'adequacao':suit.estado,
            'conflitos':sorted(conflicts),'incertos':sorted(unknown),'evidencia_capacidade':cap.evidencia,
            'evidencia_adequacao':suit.evidencia,'motivo_adequacao':suit.motivo}


def favorable(item): return all(item[k]=='Conforme' for k in CHECKS)


def active_context(source,info,catalog):
    origin=iri(info['versao']); occ=iri(info['ocorrencia']); oldroom=iri(info['sala_original'])
    h=unique_iri(state(source,{'h':pattern(origin,'versaoDe','temVersao')}),'h')
    active=[r.v for r in source.select(f'SELECT DISTINCT ?v WHERE {{ ?v {prop("versaoDe","temVersao")} {term(h)} ; {term(ADS.estadoVersao)} {term(VIGOR)} }}')]
    require(len(active)==1 and isinstance(active[0],URIRef),'Versão em vigor inexistente ou ambígua.')
    base=active[0]; cursor=base; seen=set(); guards=[]
    while True:
        require(cursor not in seen and len(seen)<100,'Derivação cíclica ou demasiado longa.'); seen.add(cursor)
        ps={'horario':pattern(cursor,'versaoDe','temVersao'),'tipo':pattern(cursor,'tipoVersao'),'estado':pattern(cursor,'estadoVersao'),'origem':pattern(cursor,'derivaDeVersao','originaVersao')}
        meta=state(source,ps)
        require(meta['horario']=={h} and len(meta['tipo'])==1 and meta['tipo']<={ADS['tipo-variante-proposta'],APPROVED} and meta['estado']==({VIGOR} if cursor==base else {ARCHIVED}),'Derivação incompatível.')
        guards+=exact_guards(ps,meta)+[typed(cursor,'VersaoHorario')]
        if cursor==origin: break
        cursor=unique_iri(meta,'origem')
    rows=snapshot(source,base); lessons=defaultdict(lambda:defaultdict(set)); by_occ={}
    for a,p,o in rows: lessons[a][p].add(o)
    for a,d in lessons.items():
        require(ADS.Aula in d[RDF.type] and d[ADS.pertenceAVersao]=={base} and d[ADS.pertenceAHorario]=={h} and len(d[ADS.representaOcorrencia])==1,'Representação inválida.')
        o=next(iter(d[ADS.representaOcorrencia]));require(isinstance(o,URIRef) and o not in by_occ,'Ocorrência ambígua.');by_occ[o]=a
    require(occ in by_occ,'Ocorrência já não existe na versão em vigor.')
    target=by_occ[occ]
    semester=unique_iri(state(source,{'s':pattern(h,'referenteASemestre','temHorario')}),'s')
    require(all(d[ADS.emSemestre]=={semester} for d in lessons.values()),'Semestres divergentes na base.')
    guards+=exact_guards({'s':pattern(h,'referenteASemestre','temHorario')},{'s':{semester}})
    guards.append(f'FILTER NOT EXISTS {{ ?a {prop("pertenceAVersao","incluiAulaNaVersao")} {term(base)} ; {prop("representaOcorrencia","temRepresentacao")} ?occ . FILTER NOT EXISTS {{ ?occ a {term(ADS.OcorrenciaAula)} }} }}')
    require(lessons[target][ADS.ocorreEm]=={oldroom},'Sala original já alterada; submeter novo pedido.')
    # Same occurrence with a changed time can be reassessed, never reuse old checks.
    _,_,scope_guards=scope(source,base,target,None);guards+=scope_guards
    pat=room_pattern(); room_rows=query_rows(source,pat); by=defaultdict(lambda:defaultdict(set))
    for a,p,o in room_rows: by[a][p].add(o)
    rooms=sorted(a for a,d in by.items() if ADS.Sala in d[RDF.type] and isinstance(a,URIRef) and a!=oldroom)
    require(len(rooms)<=500,'Catálogo de salas acima do limite operacional.')
    refs=MappingProxyType({a:freeze(d) for a,d in by.items()})
    slots=defaultdict(list)
    for a,d in lessons.items():
        for room in d[ADS.ocorreEm]: slots[room].append(a)
    results=[check_room(lessons,refs,target,r,catalog,slots) for r in rooms]
    preferred=info['sala_pretendida']
    results.sort(key=lambda x:(not favorable(x),x['sala']!=preferred,x['evidencia_capacidade'].get('capacidade_normal') if x['evidencia_capacidade'].get('capacidade_normal') is not None else float('inf'),x['sala']))
    sha=digest({'versao':str(base),'aulas':content_hash(rows),'salas':content_hash(room_rows),'catalogo':catalog.sha256})
    return base,h,target,by_occ,lessons,rows,room_rows,guards,results,sha


def manager_rows(source,actor):
    current=outgoing(source,{actor}); desired=actor_triples(actor)|{(actor,RDF.type,ADS.ResponsavelHorario)}
    require(not current or compatible_actor(actor,current),'Identidade da conta incompatível.')
    checks=row_guard(f'BIND({term(actor)} AS ?a) ?a ?p ?o',current) if current else [collision_guard({actor})]
    # empty VALUES is avoided on the initial actor creation
    return desired-current,checks


def analysis_rows(r,actor,base,results,sha,now):
    a=ADS['analise-pedido-'+uuid4().hex]; ref=ADS['referencia-pedido-'+uuid4().hex]
    rows={(a,RDF.type,ADS.AnalisePedido),(a,ADS.analiseDoPedido,r),(a,ADS.responsavelAnalisePedido,actor),
          (a,ADS.versaoAnalisadaPedido,base),(a,ADS.revisaoReferenciaAnalise,ref),(a,ADS.dataAnalisePedido,now),
          (ref,RDF.type,ADS.RevisaoDadosReferencia),(ref,ADS.identificadorRevisaoReferencia,Literal(str(ref).split('#')[-1])),
          (ref,ADS.referenciaDados,Literal('sha256:'+sha+'; ocupação atribuída na versão; catálogo explícito'))}
    recommended=None
    for item in results:
        alt=ADS['alternativa-pedido-'+uuid4().hex]
        rows|={(alt,RDF.type,ADS.AlternativaSala),(alt,ADS.alternativaDaAnalise,a),(alt,ADS.salaAlternativa,iri(item['sala'])),
                (alt,RDFS.comment,Literal(canonical(item)))}
        for k in CHECKS: rows.add((alt,ADS[k+'Alternativa'],STATUS[item[k]]))
        if recommended is None and favorable(item): recommended=alt
    if recommended: rows.add((a,ADS.alternativaRecomendada,recommended))
    return a,rows


class DecisaoPedidos(Pedidos):
    def __init__(self,contas,source,catalog=None):
        super().__init__(contas,source);self.catalog_path=Path(catalog) if catalog is not None else ROOT/'data/sample/salas.csv'

    def _manager(self,token):
        p=self.contas.exigir(token,Acao.CONSULTAR)
        if Perfil.RESPONSAVEL not in p.perfis: raise NaoAutorizado('Responsável de horários necessário.')
        return p

    def _operation(self,token,pedido,etag,operation,*,sala=None,motivo=None):
        principal=self._manager(token); r=iri(pedido); actor=iri(principal.pessoa)
        if not isinstance(etag,str) or not re.fullmatch('[0-9a-f]{64}',etag): raise ValueError('ETag inválido.')
        if getattr(self.source,'allow_update',True) is False: raise ValueError('Backend de leitura.')
        chosen=iri(sala) if sala is not None else None
        if operation in ('aprovar','rejeitar'): why=reason(motivo)
        else: why='Análise das alternativas.' if operation=='analisar' else 'Revalidação e aplicação da sala aprovada.'
        info,guards,request_rows,history=read_request(self.source,r); resource=Recurso(info['autor'],info['estado'])
        action=Acao.APLICAR if operation=='aplicar' else Acao.DECIDIR
        self.contas.exigir(token,action,resource); require(info['etag']==etag,'ETag desatualizado.')
        expected={'analisar':'pendente','aprovar':'em-analise','rejeitar':'em-analise','aplicar':'aprovado'}
        require(info['estado']==expected[operation],'Transição inválida.')
        if operation=='rejeitar': return self._reject(token,principal,r,actor,info,guards,request_rows,history,resource,why)
        for analysis_id in info['analises_ids']:
            _,old_checks=self._analysis_bundle(r,iri(analysis_id)); guards+=old_checks
        catalog=m.load_catalog(self.catalog_path)
        base,h,target,by_occ,lessons,rows,room_rows,checks,results,sha=active_context(self.source,info,catalog)
        guards+=checks
        if operation=='aplicar': chosen=iri(info['sala_aprovada'])
        if operation in ('aprovar','aplicar'):
            require(any(x['sala']==str(chosen) and favorable(x) for x in results),'Sala não confirmada em disponibilidade, capacidade e adequação.')
            require(str(chosen)!=info['sala_original'],'Sala original não é uma alternativa.')
        now=instant(); require(now.toPython()>=history[-1][-1].toPython(),'Relógio anterior ao histórico.')
        a,analysis=analysis_rows(r,actor,base,results,sha,now)
        newstatus={'analisar':ANALISE,'aprovar':APROVADO,'rejeitar':REJEITADO,'aplicar':APLICADO}[operation]
        prev=history[-1][3]; e=ADS['evento-pedido-'+uuid4().hex]
        remove={(r,ADS.estadoMudancaSala,prev)}; add={(r,ADS.estadoMudancaSala,newstatus)}
        add|=event_rows(e,r,actor,now,len(history)+1,newstatus,prev,why)
        if operation in ('aprovar','rejeitar'):
            add|={(r,ADS.decididoPor,actor),(r,ADS.dataDecisao,now),(r,ADS.decisaoMudancaSala,DECISIONS[newstatus]),
                  (r,ADS.justificacaoDecisao,Literal(why)),(r,ADS.analiseDaDecisao,a)}
            if chosen is not None: add.add((r,ADS.salaAprovadaPedido,chosen))
        delta=set(); new_version=None
        analysis_proof={'pedido':str(r),'analise':str(a),'evento':str(e),'ator':str(actor),'sha256':content_hash(analysis)}
        audit=f' GRAPH {term(REG)} {{ {term(e)} a {term(AUD.Analise)} ; {term(AUD.dadosAnalise)} {term(Literal(canonical(analysis_proof)))} . }} '
        if operation=='aplicar':
            code='alteracao-'+uuid4().hex; new_version=ADS['versaohorario-'+code]
            delta={(new_version,RDF.type,ADS.VersaoHorario),(new_version,RDF.type,OWL.NamedIndividual),
                   (new_version,ADS.identificadorVersao,Literal(code,datatype=XSD.string)),(new_version,ADS.versaoDe,h),
                   (new_version,ADS.derivaDeVersao,base),(new_version,ADS.tipoVersao,APPROVED),(new_version,ADS.estadoVersao,VIGOR),
                   (new_version,ADS.criadaPor,actor),(new_version,ADS.dataCriacaoVersao,now),(new_version,RDFS.label,Literal('Alteração de sala aprovada',lang='pt'))}
            for occ,old in by_occ.items():
                fresh=representation_iri(occ,new_version); fields=lessons[old]
                delta|={(fresh,RDF.type,ADS.Aula),(fresh,RDF.type,OWL.NamedIndividual),(fresh,ADS.pertenceAVersao,new_version),
                        (fresh,RDFS.label,Literal('Representação '+str(occ).split('#')[-1],lang='pt'))}
                for p in PROPS-{ADS.pertenceAVersao}:
                    vs=fields[p]
                    if old==target and p in (ADS.caracteristicaReal,ADS.lotacaoReportada): vs=set()
                    if old==target and p==ADS.ocorreEm: vs={chosen}
                    delta.update((fresh,p,o) for o in vs)
            remove.add((base,ADS.estadoVersao,VIGOR)); add|={(base,ADS.estadoVersao,ARCHIVED),
                (r,ADS.versaoBaseAplicacao,base),(r,ADS.versaoResultante,new_version),(r,ADS.analiseDaAplicacao,a),(r,ADS.dataAplicacaoPedido,now)}
            proof={'pedido':str(r),'evento':str(e),'versao':str(new_version),'base':str(base),'ator':str(actor),
                   'base_sha256':content_hash(rows),'conteudo_sha256':content_hash({t for t in delta if t[1] in PROPS|{RDF.type} and t[0]!=new_version})}
            audit+=f' GRAPH {term(REG)} {{ {term(e)} a {term(AUD.Aplicacao)} ; {term(AUD.dados)} {term(Literal(canonical(proof)))} . }} '
            guards.append(f'FILTER NOT EXISTS {{ ?other {term(ADS.identificadorVersao)} ?code . FILTER(STR(?code)={term(Literal(code))}) }}')
        person,person_checks=manager_rows(self.source,actor);guards+=person_checks
        guards+=row_guard(room_pattern(),room_rows)
        # The catalog is server-owned; recheck just before conditional write.
        require(m.load_catalog(self.catalog_path)==catalog,'Catálogo alterado durante análise.')
        stage=None; new_graph=None
        if needs_stage(rows) or needs_stage(delta):
            stage=Stage(self.source); guards+=stage_guards(scope_pattern(base),stage.add(rows))
            if delta: new_graph=stage.add(delta)
        else: guards+=snapshot_guards(base,rows)
        new_nodes={s for s,p,o in analysis}|{e}
        if not new_graph: new_nodes|={s for s,p,o in delta}
        guards.append(collision_guard(new_nodes,excluded=stage.graphs if stage else (),subjects_graph=new_graph))
        cond=' '.join(guards);require(self.source.ask('ASK { '+cond+' }'),'Dados alterados durante a análise.')
        require(m.load_catalog(self.catalog_path)==catalog,'Catálogo alterado durante preparação.')
        if self.contas.exigir(token,action,resource)!=principal: raise NaoAutorizado('Sessão alterada.')
        insert=add|analysis|person|(delta if not new_graph else set())
        tail=''
        if new_graph: tail=f' GRAPH {term(new_graph)} {{ ?newS ?newP ?newO }}'; insert_text=' ?newS ?newP ?newO . '
        else: insert_text=''
        q='DELETE { '+' '.join(map(triple,ordered(remove)))+' } INSERT { '+' '.join(map(triple,ordered(insert)))+insert_text+audit+' } WHERE { '
        q+=('{ SELECT ?ready WHERE { '+cond+' BIND(true AS ?ready) } }'+tail if new_graph else cond)+' }'
        committed=False
        try:
            self.source.update(q)
            committed=self.source.ask(f'ASK {{ {term(e)} {term(ADS.eventoDoPedido)} {term(r)} }}')
            if not committed:
                raise ConflitoAtualizacao('Transição não confirmada; consultar antes de repetir.')
            expected_rows=(request_rows-remove)|{t for t in add if t[0] in {r,e}}
            if not equivalent(outgoing(self.source,{s for s,p,o in expected_rows}),expected_rows): raise EscritaIncerta('Pedido divergente após escrita.')
            if not equivalent(outgoing(self.source,{s for s,p,o in analysis}),analysis): raise EscritaIncerta('Análise divergente.')
            if new_version is not None:
                require(self.source.ask(f'ASK {{ {term(base)} {term(ADS.estadoVersao)} {term(ARCHIVED)} . {term(new_version)} {term(ADS.estadoVersao)} {term(VIGOR)} }}'),'Estado resultante divergente.')
                if new_graph:
                    pat='{ SELECT DISTINCT ?a WHERE { GRAPH '+term(new_graph)+' { ?a ?np ?no } } } ?a ?p ?o'
                    require(self.source.ask('ASK { '+' '.join(stage_guards(pat,new_graph))+' }'),'Conteúdo resultante divergente.')
                else: require(equivalent(outgoing(self.source,{s for s,p,o in delta}),delta),'Conteúdo resultante divergente.')
            if audit and not self.source.ask('ASK { '+audit+' }'): raise EscritaIncerta('Auditoria de aplicação ausente.')
            if new_version is not None:
                checks=stage_guards(scope_pattern(base),stage.graphs[0]) if stage else snapshot_guards(base,rows)
                if not self.source.ask('ASK { '+' '.join(checks)+' }'): raise EscritaIncerta('Base alterada após aplicação.')
            if stage: stage.clean()
            result=read_request(self.source,r)[0]
        except ConflitoAtualizacao as exc:
            if not committed: raise
            raise EscritaIncerta(f'Pedido {r}; evento {e}: escrita efetuada mas confirmação divergente. Não repetir.') from exc
        except Exception as exc: raise EscritaIncerta(f'Pedido {r}; evento {e}: escrita por confirmar. Não repetir automaticamente.') from exc
        result['analise']={'iri':str(a),'versao':str(base),'referencia_sha256':sha,'alternativas':results,
                          'recomendada':next((x['sala'] for x in results if favorable(x)),None)}
        return result

    def analisar(self,token,pedido,*,etag): return self._operation(token,pedido,etag,'analisar')
    def decidir(self,token,pedido,*,etag,aprovar,sala=None,motivo):
        if type(aprovar) is not bool or aprovar!=(sala is not None): raise ValueError('A aprovação exige sala; a rejeição não aceita sala.')
        return self._operation(token,pedido,etag,'aprovar' if aprovar else 'rejeitar',sala=sala,motivo=motivo)
    def aplicar(self,token,pedido,*,etag): return self._operation(token,pedido,etag,'aplicar')

    def _analysis_bundle(self,r,a):
        data=outgoing(self.source,{a})
        def single(p):
            terms={o for s,k,o in data if k==p};require(len(terms)==1,'Análise ambígua.');return next(iter(terms))
        require(single(RDF.type)==ADS.AnalisePedido and single(ADS.analiseDoPedido)==r,'Análise incoerente.')
        ref=single(ADS.revisaoReferenciaAnalise); base=single(ADS.versaoAnalisadaPedido); when=single(ADS.dataAnalisePedido)
        actor=single(ADS.responsavelAnalisePedido)
        alternatives={row.a for row in self.source.select(f'SELECT DISTINCT ?a WHERE {{ ?a {prop("alternativaDaAnalise","temAlternativaSala")} {term(a)} }}')}
        require(len(alternatives)<=500,'Alternativas ambíguas.')
        rows=outgoing(self.source,alternatives) if alternatives else set(); by=defaultdict(lambda:defaultdict(set))
        for s,p,o in rows: by[s][p].add(o)
        ref_rows=outgoing(self.source,{ref}); all_data=data|rows|ref_rows
        require((ref,RDF.type,ADS.RevisaoDadosReferencia) in ref_rows,'Referência de análise inválida.')
        proof=[]
        for row in self.source.select(f'SELECT ?e ?d WHERE {{ GRAPH {term(REG)} {{ ?e a {term(AUD.Analise)}; {term(AUD.dadosAnalise)} ?d }} }}'):
            record=json.loads(str(row.d))
            if record.get('analise')==str(a): proof.append((row.e,row.d,record))
        require(len(proof)==1,'Prova de análise ausente ou ambígua.')
        event,literal,record=proof[0]
        require(record=={'pedido':str(r),'analise':str(a),'evento':str(event),'ator':str(actor),'sha256':content_hash(all_data)},'Análise alterada.')
        require(self.source.ask(f'ASK {{ {term(event)} {term(ADS.eventoDoPedido)} {term(r)} ; {term(ADS.autorEventoPedido)} {term(actor)} }}'),'Evento de análise inválido.')
        result=[]; recommended={o for s,p,o in data if p==ADS.alternativaRecomendada}; recommendation=None
        require(len(recommended)<=1 and recommended<=alternatives,'Recomendação inválida.')
        for alt,d in by.items():
            require(d[RDF.type]=={ADS.AlternativaSala} and d[ADS.alternativaDaAnalise]=={a} and len(d[RDFS.comment])==1,'Alternativa inválida.')
            item=json.loads(str(next(iter(d[RDFS.comment]))))
            require(d[ADS.salaAlternativa]=={iri(item['sala'])} and all(d[ADS[k+'Alternativa']]=={STATUS[item[k]]} for k in CHECKS),'Evidências divergentes.')
            if alt in recommended:
                require(favorable(item),'Recomendação sem verificações favoráveis.');recommendation=item['sala']
            result.append(item)
        pat=values(['?a'],[(x,) for x in sorted({a,ref}|alternatives)])+' ?a ?p ?o'
        guards=row_guard(pat,all_data)+exact_guards({'alt':pattern(a,'temAlternativaSala','alternativaDaAnalise')},{'alt':alternatives})
        guards.append(f'GRAPH {term(REG)} {{ {term(event)} a {term(AUD.Analise)}; {term(AUD.dadosAnalise)} {term(literal)} }}')
        return {'iri':str(a),'versao':str(base),'data':str(when),'referencia':str(ref),'alternativas':sorted(result,key=lambda x:x['sala']),'recomendada':recommendation},guards

    def _reject(self,token,principal,r,actor,info,guards,request_rows,history,resource,why):
        # Rejeição não altera o horário; pode encerrar uma análise histórica mesmo
        # se a versão em vigor mudou. A aprovação, ao contrário, exige dados atuais.
        a=iri(info['analises_ids'][0]); detail,checks=self._analysis_bundle(r,a);guards+=checks
        now=instant();require(now.toPython()>=history[-1][-1].toPython(),'Relógio anterior ao histórico.')
        e=ADS['evento-pedido-'+uuid4().hex]; remove={(r,ADS.estadoMudancaSala,ANALISE)}
        add={(r,ADS.estadoMudancaSala,REJEITADO),(r,ADS.decididoPor,actor),(r,ADS.dataDecisao,now),
             (r,ADS.decisaoMudancaSala,DECISIONS[REJEITADO]),(r,ADS.justificacaoDecisao,Literal(why)),(r,ADS.analiseDaDecisao,a)}
        add|=event_rows(e,r,actor,now,len(history)+1,REJEITADO,ANALISE,why)
        person,checks=manager_rows(self.source,actor);guards+=checks+[collision_guard({e})]
        cond=' '.join(guards);require(self.source.ask('ASK { '+cond+' }'),'Pedido ou análise alterados.')
        if self.contas.exigir(token,Acao.DECIDIR,resource)!=principal: raise NaoAutorizado('Sessão alterada.')
        q='DELETE { '+' '.join(map(triple,ordered(remove)))+' } INSERT { '+' '.join(map(triple,ordered(add|person)))+' } WHERE { '+cond+' }'
        result=self._write(q,r,e,(request_rows-remove)|add); result['analise']=detail;return result

    def analises(self,token,pedido):
        principal=self.contas.exigir(token,Acao.CONSULTAR)
        info=self.obter(token,pedido); r=iri(info['pedido'])
        out=[]
        for a in map(iri,info['analises_ids']):
            detail,checks=self._analysis_bundle(r,a)
            require(self.source.ask('ASK { '+' '.join(checks)+' }'),'Análise alterada durante leitura.')
            out.append(detail)
        if self.contas.exigir(token,Acao.CONSULTAR)!=principal or self.obter(token,pedido)['etag']!=info['etag']: raise NaoAutorizado('Sessão ou pedido alterado.')
        return sorted(out,key=lambda x:(x['data'],x['iri']))
