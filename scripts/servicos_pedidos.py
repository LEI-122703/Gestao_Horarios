"""8A: submissão e cancelamento de pedidos, com histórico RDF atómico.
Apenas versões em vigor; análise e aplicação ficam para 8B. Fonte interna.
"""
from datetime import datetime, timezone, date, time
import re
from uuid import uuid4
from rdflib import RDF, OWL, XSD, Literal, URIRef
from .modelo_ontologia import BASE as ADS
from .bases_variantes import prop
from .servicos_atualizacao import (iri, term, state, exact_guards, unique_iri,
    serialized, digest, ConflitoAtualizacao, EscritaIncerta)
from .servicos_variantes import (actor_triples, compatible_actor, outgoing, equivalent, collision_guard,
    triple, ordered, values)
from .servicos_avaliacoes import bounds
from .permissoes import Acao, Recurso, Perfil
from .autenticacao import NaoAutorizado
from .validar_integridade_pedidos import PENDENTE, CANCELADO, ANALISE, APROVADO, REJEITADO, APLICADO, DECISIONS
from .validar_integridade_avaliacoes import is_datetime, text, number
from .motor_regras import temporal

VIGOR=ADS['estado-em-vigor']
STATES={ADS['pedido-'+x]:x for x in ('pendente','em-analise','aprovado','rejeitado','cancelado','aplicado')}
OPEN=(PENDENTE, ADS['pedido-em-analise'], ADS['pedido-aprovado'])


def require(ok,message):
    if not ok: raise ConflitoAtualizacao(message)


def reason(value):
    if not isinstance(value,str) or not 1<=len(value.strip())<=1000 or len(value)>1000 or any(ord(c)<32 or 127<=ord(c)<=159 or 0xD800<=ord(c)<=0xDFFF for c in value):
        raise ValueError('Motivo obrigatório (1–1000 caracteres, sem controlos).')
    return value.strip()


def pattern(node,name,inverse=None):
    return f'{term(node)} {prop(name,inverse)} ?v'


def typed(node,cls): return f'{term(node)} a {term(ADS[cls])} .'


def scope(source,v,a,preferred):
    ps={'estado':pattern(v,'estadoVersao'),'tipo':pattern(v,'tipoVersao'),
        'horario_versao':pattern(v,'versaoDe','temVersao'),
        'versao':pattern(a,'pertenceAVersao','incluiAulaNaVersao'),
        'horario':pattern(a,'pertenceAHorario','incluiAula'),
        'ocorrencia':pattern(a,'representaOcorrencia','temRepresentacao'),
        'sala':pattern(a,'ocorreEm','recebeAula'),
        'semestre':pattern(a,'emSemestre'), 'data':pattern(a,'dataAula'),
        'inicio':pattern(a,'horaInicio'),'fim':pattern(a,'horaFim')}
    data=state(source,ps)
    require(data['estado']=={VIGOR} and len(data['tipo'])==1 and data['tipo']<={ADS['tipo-variante-proposta'],ADS['tipo-alteracao-aprovada']},'Pedido exige versão em vigor não original.')
    h=unique_iri(data,'horario_versao'); o=unique_iri(data,'ocorrencia'); room=unique_iri(data,'sala')
    require(data['versao']=={v} and data['horario']=={h},'Aula fora da versão indicada.')
    semester=unique_iri(data,'semestre'); ps['semestre_horario']=pattern(h,'referenteASemestre','temHorario')
    data['semestre_horario']=state(source,{'semestre_horario':ps['semestre_horario']})['semestre_horario']
    require(data['semestre_horario']=={semester},'Semestre incoerente.')
    d,de=temporal(tuple(data['data']),'data',XSD.date,date)
    start,se=temporal(tuple(data['inicio']),'início',XSD.time,time); end,ee=temporal(tuple(data['fim']),'fim',XSD.time,time)
    require(not (de or se or ee) and start<end,'Aula exige data e intervalo válido.')
    require(preferred!=room,'A sala pretendida deve ser diferente da atual.')
    checks=exact_guards(ps,data)+[typed(v,'VersaoHorario'),typed(h,'Horario'),typed(a,'Aula'),typed(o,'OcorrenciaAula'),typed(room,'Sala'),typed(semester,'Semestre')]
    if preferred is not None: checks.append(typed(preferred,'Sala'))
    checks += [f'FILTER NOT EXISTS {{ ?other {prop("versaoDe","temVersao")} {term(h)} ; {term(ADS.estadoVersao)} {term(VIGOR)} . FILTER(!sameTerm(?other,{term(v)})) }}',
        f'FILTER NOT EXISTS {{ ?other {prop("pertenceAVersao","incluiAulaNaVersao")} {term(v)} ; {prop("representaOcorrencia","temRepresentacao")} {term(o)} . FILTER(!sameTerm(?other,{term(a)})) }}']
    require(source.ask('ASK { '+' '.join(checks)+' }'),'Versão, sala ou ocorrência incoerente.')
    return o,room,checks


def event_rows(event,request,actor,instant,order,new,previous=None,observation=None):
    rows={(event,RDF.type,ADS.EventoPedido),(event,RDF.type,OWL.NamedIndividual),
          (event,ADS.eventoDoPedido,request),(event,ADS.ordemEventoPedido,Literal(order,datatype=XSD.positiveInteger)),
          (event,ADS.dataEventoPedido,instant),(event,ADS.autorEventoPedido,actor),(event,ADS.novoEstadoEvento,new)}
    if previous is not None: rows.add((event,ADS.estadoAnteriorEvento,previous))
    if observation is not None: rows.add((event,ADS.observacaoEventoPedido,Literal(observation)))
    return rows


def instant(): return Literal(datetime.now(timezone.utc).isoformat(),datatype=XSD.dateTime)


def read_request(source,r):
    """Leitura delimitada a um pedido e eventos; preserva os termos RDF."""
    ps={'eventos':pattern(r,'temEventoPedido','eventoDoPedido'),
        'autor':pattern(r,'solicitadaPor','solicitaAlteracao'),
        'aula':pattern(r,'afetaAula','afetadaPorPedido'),
        'decisor':pattern(r,'decididoPor','decidePedido'),
        'analises':pattern(r,'temAnalisePedido','analiseDoPedido')}
    meta=state(source,ps)
    events=meta['eventos']; require(1<=len(events)<=20 and all(isinstance(e,URIRef) for e in events),'Histórico ausente ou ambíguo.')
    rows=outgoing(source,{r}|events)
    def terms(node,p): return {o for s,k,o in rows if s==node and k==p}
    def one(node,p,optional=False):
        vs=terms(node,p)
        if optional and not vs: return None
        require(len(vs)==1,'Campo ausente ou ambíguo: '+str(p)); return next(iter(vs))
    def link(node,p):
        v=one(node,p); require(isinstance(v,URIRef),'Referência inválida.'); return v
    require(ADS.PedidoMudancaSala in terms(r,RDF.type),'Pedido inexistente.')
    author=link(r,ADS.solicitadaPor); a=link(r,ADS.afetaAula)
    require(meta['autor']=={author} and meta['aula']=={a},'Relações inversas divergentes.')
    status=link(r,ADS.estadoMudancaSala); require(status in STATES,'Estado inválido.')
    o=link(r,ADS.ocorrenciaDoPedido); v=link(r,ADS.referenteAVersao); room=link(r,ADS.salaOriginalPedido)
    preferred=one(r,ADS.salaPretendida,True)
    require(preferred is None or isinstance(preferred,URIRef),'Sala pretendida inválida.')
    ident=one(r,ADS.identificadorPedido); why=one(r,ADS.motivoPedido); submitted=one(r,ADS.dataPedido)
    require(text(ident) and text(why) and is_datetime(submitted) and submitted.toPython().utcoffset() is not None,'Metadados inválidos.')
    history=[]
    for e in events:
        require(ADS.EventoPedido in terms(e,RDF.type) and link(e,ADS.eventoDoPedido)==r,'Evento inválido.')
        ps['evento:'+str(e)]=pattern(e,'eventoDoPedido','temEventoPedido')
        meta['evento:'+str(e)]={r}
        order=one(e,ADS.ordemEventoPedido); when=one(e,ADS.dataEventoPedido)
        require(number(order) is not None and type(order.toPython()) is int and order.toPython()>0 and is_datetime(when) and when.toPython().utcoffset() is not None,'Metadados do evento inválidos.')
        target=link(e,ADS.novoEstadoEvento); prior=one(e,ADS.estadoAnteriorEvento,True); who=link(e,ADS.autorEventoPedido)
        require(target in STATES and (prior is None or prior in STATES),'Estado de evento inválido.')
        history.append((order.toPython(),e,prior,target,who,when))
    history.sort(key=lambda x:x[0]); prev=None; last=None
    from .validar_integridade_pedidos import TRANSITIONS
    for n,(order,e,prior,target,who,when) in enumerate(history,1):
        require(order==n and prior==prev and target in TRANSITIONS.get(prev,set()) and (last is None or when.toPython()>=last.toPython()),'Histórico incoerente.')
        prev=target; last=when
    require(history[0][4]==author and history[0][5].toPython()==submitted.toPython() and prev==status,'Histórico não corresponde ao pedido.')
    analyses=meta['analises']
    expected_analyses={PENDENTE:{0},CANCELADO:{0},ANALISE:{1},APROVADO:{2},REJEITADO:{1},APLICADO:{3}}[status]
    require(len(analyses) in expected_analyses and all(isinstance(a_,URIRef) for a_ in analyses),'Histórico de análises incoerente.')
    if status in (PENDENTE,ANALISE):
        require(not meta['decisor'] and not any(terms(r,ADS[p]) for p in ('dataDecisao','decisaoMudancaSala','justificacaoDecisao','salaAprovadaPedido','analiseDaDecisao','analiseDaAplicacao','versaoBaseAplicacao','versaoResultante','dataAplicacaoPedido','estadoPedido','decisaoPedido')),'Pedido sem decisão contém decisão ou aplicação.')
    if status==CANCELADO:
        decider=link(r,ADS.decididoPor); decided=one(r,ADS.dataDecisao)
        require(decider==author and meta['decisor']=={author} and is_datetime(decided) and decided.toPython().utcoffset() is not None
                and history[-1][4]==author and history[-1][5].toPython()==decided.toPython()
                and one(r,ADS.decisaoMudancaSala)==DECISIONS[CANCELADO], 'Decisão de cancelamento incoerente.')
    if status in (APROVADO, REJEITADO, APLICADO):
        decider=link(r,ADS.decididoPor); decided=one(r,ADS.dataDecisao)
        decision_events=[x for x in history if x[3] in (APROVADO,REJEITADO)]
        require(len(decision_events)==1 and meta['decisor']=={decider} and is_datetime(decided)
                and decision_events[0][4]==decider and decision_events[0][5].toPython()==decided.toPython()
                and one(r,ADS.decisaoMudancaSala)==DECISIONS[status] and text(one(r,ADS.justificacaoDecisao)), 'Decisão incoerente.')
        require(link(r,ADS.analiseDaDecisao) in analyses,'Análise de decisão inválida.')
        if status in (APROVADO,APLICADO): link(r,ADS.salaAprovadaPedido)
        else: require(not terms(r,ADS.salaAprovadaPedido),'Rejeição com sala aprovada.')
    if status==APLICADO:
        applied=one(r,ADS.dataAplicacaoPedido)
        require(is_datetime(applied) and applied.toPython()==history[-1][5].toPython(),'Aplicação incoerente.')
        for p in (ADS.analiseDaAplicacao,ADS.versaoBaseAplicacao,ADS.versaoResultante): link(r,p)
        require(link(r,ADS.analiseDaAplicacao) in analyses and link(r,ADS.analiseDaAplicacao)!=link(r,ADS.analiseDaDecisao),'Revalidação inválida.')
    else:
        require(not any(terms(r,ADS[p]) for p in ('analiseDaAplicacao','versaoBaseAplicacao','versaoResultante','dataAplicacaoPedido')),'Aplicação antes do estado permitido.')
    # Comparação exata dos conjuntos por sujeito; CAS pequeno, independente do tamanho do semestre.
    selection=values(['?s'],[(x,) for x in sorted({r}|events)])
    expected=values(['?s','?p','?o'],ordered(rows))
    guards=exact_guards(ps,meta)+[typed(author,'Pessoa'),typed(a,'Aula'),typed(v,'VersaoHorario'),typed(o,'OcorrenciaAula'),typed(room,'Sala')]
    if preferred is not None: guards.append(typed(preferred,'Sala'))
    guards.extend(typed(a_,'AnalisePedido') for a_ in analyses)
    if status in (APROVADO,REJEITADO,APLICADO): guards.append(typed(decider,'ResponsavelHorario'))
    for x in history:
        if x[3] in (ANALISE,APLICADO): guards.append(typed(x[4],'ResponsavelHorario'))
    links={'origem_aula':pattern(a,'pertenceAVersao','incluiAulaNaVersao'),'identidade_aula':pattern(a,'representaOcorrencia','temRepresentacao'),'sala_aula':pattern(a,'ocorreEm','recebeAula')}
    guards+=exact_guards(links,{'origem_aula':{v},'identidade_aula':{o},'sala_aula':{room}})
    guards += [f'FILTER NOT EXISTS {{ {{ {selection} ?s ?p ?o }} MINUS {{ {expected} }} }}',f'FILTER NOT EXISTS {{ {{ {expected} }} MINUS {{ {selection} ?s ?p ?o }} }}']
    require(source.ask('ASK { '+' '.join(guards)+' }'),'Pedido alterado durante leitura.')
    result={'pedido':str(r),'identificador':str(ident),'autor':str(author),'versao':str(v),'aula':str(a),
            'ocorrencia':str(o),'sala_original':str(room),'sala_pretendida':str(preferred) if preferred else None,
            'motivo':str(why),'data_submissao':str(submitted),'estado':STATES[status],
            'analises_ids':sorted(map(str,analyses)),
            'historico':[{'ordem':n,'evento':str(e),'anterior':STATES.get(old),'estado':STATES[new],'autor':str(who),'data':str(when)} for n,e,old,new,who,when in history],
            'etag':digest({'triplos':sorted(triple(t) for t in rows),'meta':serialized(meta)})}
    if status==CANCELADO:
        result['justificacao_decisao']=str(one(r,ADS.justificacaoDecisao,True) or '')
    for field,p in (('justificacao_decisao',ADS.justificacaoDecisao),('sala_aprovada',ADS.salaAprovadaPedido),
                    ('analise_decisao',ADS.analiseDaDecisao),('analise_aplicacao',ADS.analiseDaAplicacao),
                    ('versao_base_aplicacao',ADS.versaoBaseAplicacao),('versao_resultante',ADS.versaoResultante)):
        val=one(r,p,True)
        if val is not None: result[field]=str(val)
    return result,guards,rows,history


class Pedidos:
    def __init__(self,contas,source): self.contas=contas; self.source=source

    def _write(self,query,r,event,expected):
        try:
            self.source.update(query)
            committed=self.source.ask(f'ASK {{ {term(event)} {term(ADS.eventoDoPedido)} {term(r)} }}')
        except Exception as exc: raise EscritaIncerta(f'Pedido {r}; evento {event}: escrita por confirmar. Não repetir automaticamente.') from exc
        if not committed: raise ConflitoAtualizacao('Pedido não confirmado; consultar antes de repetir.')
        try:
            actual=outgoing(self.source,{s for s,p,o in expected})
            if not equivalent(actual,expected): raise EscritaIncerta('Pedido divergente após escrita.')
            return read_request(self.source,r)[0]
        except Exception as exc: raise EscritaIncerta(f'Pedido {r}; evento {event}: escrita efetuada mas conteúdo por confirmar. Não repetir.') from exc

    def submeter(self,token,versao,aula,*,motivo,sala_pretendida=None):
        principal=self.contas.exigir(token,Acao.SUBMETER); actor=iri(principal.pessoa)
        v,a=iri(versao),iri(aula); why=reason(motivo); preferred=iri(sala_pretendida) if sala_pretendida is not None else None
        if getattr(self.source,'allow_update',True) is False: raise ValueError('Backend de leitura.')
        o,room,checks=scope(self.source,v,a,preferred)
        author=actor_triples(actor); current=outgoing(self.source,{actor})
        # Responsáveis podem futuramente ter um tipo operacional adicional; aceitar só perfil canónico nesta etapa.
        require(not current or compatible_actor(actor,current),'Identidade da conta incompatível.')
        code=uuid4().hex; r=ADS['pedido-mudanca-sala-'+code]; e=ADS['evento-pedido-'+uuid4().hex]; now=instant()
        rows={(r,RDF.type,ADS.PedidoMudancaSala),(r,RDF.type,OWL.NamedIndividual),
              (r,ADS.identificadorPedido,Literal(code)),(r,ADS.solicitadaPor,actor),(r,ADS.afetaAula,a),
              (r,ADS.ocorrenciaDoPedido,o),(r,ADS.referenteAVersao,v),(r,ADS.salaOriginalPedido,room),
              (r,ADS.motivoPedido,Literal(why)),(r,ADS.dataPedido,now),(r,ADS.estadoMudancaSala,PENDENTE)}
        if preferred is not None: rows.add((r,ADS.salaPretendida,preferred))
        rows|=event_rows(e,r,actor,now,1,PENDENTE,observation='Submissão do pedido.')
        checks+=[collision_guard({r,e}|({actor} if not current else set())),
                 f'FILTER NOT EXISTS {{ ?duplicate {term(ADS.identificadorPedido)} ?code . FILTER(STR(?code)={term(Literal(code))}) }}',
                 f'FILTER NOT EXISTS {{ ?duplicate a {term(ADS.PedidoMudancaSala)} ; {prop("solicitadaPor","solicitaAlteracao")} {term(actor)} ; {term(ADS.ocorrenciaDoPedido)} {term(o)} ; {term(ADS.estadoMudancaSala)} ?st . FILTER(?st IN ({",".join(map(term,OPEN))})) }}']
        if current:
            actual=values(['?p','?o'],[(p,o) for s,p,o in ordered(current)])
            checks+=[f'FILTER NOT EXISTS {{ {{ {term(actor)} ?p ?o }} MINUS {{ {actual} }} }}',f'FILTER NOT EXISTS {{ {{ {actual} }} MINUS {{ {term(actor)} ?p ?o }} }}']
        cond=' '.join(checks); require(self.source.ask('ASK { '+cond+' }'),'Pedido duplicado, origem desatualizada ou colisão.')
        if self.contas.exigir(token,Acao.SUBMETER).pessoa!=principal.pessoa: raise NaoAutorizado('Sessão alterada.')
        return self._write('INSERT { '+' '.join(map(triple,ordered(rows|(author if not current else set()))))+' } WHERE { '+cond+' }',r,e,rows)

    def _visible(self,principal,r,*,owner_only=False):
        if not owner_only and Perfil.RESPONSAVEL in principal.perfis: return
        p=pattern(r,'solicitadaPor','solicitaAlteracao')
        if state(self.source,{'autor':p})['autor']!={iri(principal.pessoa)}:
            raise NaoAutorizado('Pedido inexistente ou não autorizado.')

    def obter(self,token,pedido):
        principal=self.contas.exigir(token,Acao.CONSULTAR);r=iri(pedido)
        self._visible(principal,r)
        result=read_request(self.source,r)[0]
        current=self.contas.exigir(token,Acao.CONSULTAR)
        if current!=principal or (Perfil.RESPONSAVEL not in current.perfis and result['autor']!=current.pessoa): raise NaoAutorizado('Sessão alterada ou pedido não autorizado.')
        return result

    def listar(self,token,*,estado=None,meus=False,pagina=1,limite=50):
        principal=self.contas.exigir(token,Acao.CONSULTAR); offset=bounds(pagina,limite)
        if type(meus) is not bool or estado is not None and (not isinstance(estado,str) or estado not in STATES.values()): raise ValueError('Filtro inválido.')
        checks=[f'?r a {term(ADS.PedidoMudancaSala)} . FILTER(isIRI(?r))']
        own=meus or Perfil.RESPONSAVEL not in principal.perfis
        if own: checks.append(f'?r {prop("solicitadaPor","solicitaAlteracao")} {term(iri(principal.pessoa))} .')
        if estado is not None: checks.append(f'?r {term(ADS.estadoMudancaSala)} {term(ADS["pedido-"+estado])} .')
        ids=[r.r for r in self.source.select('SELECT DISTINCT ?r WHERE { '+' '.join(checks)+f' }} ORDER BY ?r LIMIT {limite+1} OFFSET {offset}')]
        # Paginado primeiro; recuperar apenas a página. O detalhe valida o histórico.
        items=[read_request(self.source,r)[0] for r in ids[:limite]]
        if self.contas.exigir(token,Acao.CONSULTAR)!=principal or (own and any(x['autor']!=principal.pessoa for x in items)):
            raise NaoAutorizado('Sessão ou autoria alterada.')
        return {'pagina':pagina,'limite':limite,'tem_seguinte':len(ids)>limite,'itens':items}

    def contar(self, token):
        principal = self.contas.exigir(token, Acao.CONSULTAR)
        restriction = '' if Perfil.RESPONSAVEL in principal.perfis else (
            f'?r {prop("solicitadaPor","solicitaAlteracao")} {term(iri(principal.pessoa))} .'
        )
        query = f'SELECT (COUNT(DISTINCT ?r) AS ?total) WHERE {{ ?r a {term(ADS.PedidoMudancaSala)} . {restriction} }}'
        row, = self.source.select(query)
        if self.contas.exigir(token, Acao.CONSULTAR) != principal:
            raise NaoAutorizado('Sessão ou perfis alterados.')
        return int(row.total)

    def cancelar(self,token,pedido,*,etag,motivo):
        principal=self.contas.exigir(token,Acao.CONSULTAR); r=iri(pedido); why=reason(motivo)
        if not isinstance(etag,str) or not re.fullmatch('[0-9a-f]{64}',etag): raise ValueError('ETag inválido.')
        if getattr(self.source,'allow_update',True) is False: raise ValueError('Backend de leitura.')
        self._visible(principal,r,owner_only=True)
        info,checks,rows,history=read_request(self.source,r); resource=Recurso(info['autor'],info['estado'])
        self.contas.exigir(token,Acao.CANCELAR,resource)
        require(info['etag']==etag,'ETag desatualizado.')
        actor=iri(principal.pessoa); e=ADS['evento-pedido-'+uuid4().hex]; now=instant()
        require(now.toPython()>=history[-1][-1].toPython(),'Relógio anterior à submissão.')
        remove={(r,ADS.estadoMudancaSala,PENDENTE)}
        add={(r,ADS.estadoMudancaSala,CANCELADO),(r,ADS.decididoPor,actor),(r,ADS.dataDecisao,now),
             (r,ADS.decisaoMudancaSala,DECISIONS[CANCELADO]),(r,ADS.justificacaoDecisao,Literal(why))}
        add|=event_rows(e,r,actor,now,len(history)+1,CANCELADO,PENDENTE,why)
        checks.append(collision_guard({e})); cond=' '.join(checks)
        require(self.source.ask('ASK { '+cond+' }'),'Pedido alterado ou colisão.')
        if self.contas.exigir(token,Acao.CANCELAR,resource).pessoa!=principal.pessoa: raise NaoAutorizado('Sessão alterada.')
        return self._write('DELETE { '+' '.join(map(triple,remove))+' } INSERT { '+' '.join(map(triple,ordered(add)))+' } WHERE { '+cond+' }',r,e,(rows-remove)|add)
