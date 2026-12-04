"""6D: submissão pelo autor e entrada em vigor pelo responsável, com CAS RDF.
Não escolhe automaticamente a melhor proposta nem altera as aulas.
"""
from datetime import datetime, timezone
from uuid import uuid4
import re
from rdflib import RDF, Literal, Namespace
if __package__:
    from .bases_variantes import inspect, prop, require, BaseInvalida
    from .servicos_diferencas import root, project, FIELDS, MUTABLE, STATES
    from .servicos_variantes import ADS, snapshot, snapshot_guards, meta_patterns, collision_guard, ordered
    from .servicos_atualizacao import iri, term, state, exact_guards, serialized, digest, canonical, DRAFT, PROPOSAL, ConflitoAtualizacao, EscritaIncerta
    from .permissoes import Acao, Perfil, Recurso
    from .autenticacao import NaoAutorizado
else:
    from bases_variantes import inspect, prop, require, BaseInvalida
    from servicos_diferencas import root, project, FIELDS, MUTABLE, STATES
    from servicos_variantes import ADS, snapshot, snapshot_guards, meta_patterns, collision_guard, ordered
    from servicos_atualizacao import iri, term, state, exact_guards, serialized, digest, canonical, DRAFT, PROPOSAL, ConflitoAtualizacao, EscritaIncerta
    from permissoes import Acao, Perfil, Recurso
    from autenticacao import NaoAutorizado

if __package__:
    from .preparacao_variantes import Stage, needs_stage, guards as stage_guards
    from .servicos_variantes import scope_pattern
else:
    from preparacao_variantes import Stage, needs_stage, guards as stage_guards
    from servicos_variantes import scope_pattern

AUD=Namespace('urn:ads:6d:auditoria:'); REG=AUD.registo
PROPOSTA=ADS['estado-proposta']; VIGOR=ADS['estado-em-vigor']; ARQUIVADA=ADS['estado-arquivada']
ORIGINAL=ADS['tipo-original-importada']

def version_patterns(v):
    return {k:f'{term(v)} {p} ?v' for k,p in {
        'tipo':term(RDF.type),'kind':prop('tipoVersao'),'estado':prop('estadoVersao'),
        'horario':prop('versaoDe','temVersao'),'origem':prop('derivaDeVersao','originaVersao'),
        'autor':prop('criadaPor','criouVersao'),'codigo':prop('identificadorVersao')}.items()}

def capture(source,v):
    r,h=root(source,v)
    require(r!=v,'Original protegido.')
    base=inspect(source,r); require(base.elegivel and base.horario==h,'Origem incompatível.')
    ps={'membros':f'{term(h)} {prop("temVersao","versaoDe")} ?v'}
    members=state(source,ps)['membros']
    require(v in members and r in members,'Versão fora do horário.')
    for i,node in enumerate(sorted(members,key=str)):
        ps.update({f'{i}:{k}':p for k,p in version_patterns(node).items()})
    ps.update({'base:'+k:p for k,p in meta_patterns(base).items()})
    vals=state(source,ps); require(vals['membros']==members,'Membros alterados durante leitura.')
    active=[]; target=None
    for i,node in enumerate(sorted(members,key=str)):
        m={k:vals[f'{i}:{k}'] for k in version_patterns(node)}
        require(ADS.VersaoHorario in m['tipo'] and m['horario']=={h} and len(m['estado'])==1 and m['estado']<=STATES,'Metadados de versão incoerentes.')
        if node==r:
            require(m['kind']=={ORIGINAL} and m['estado']=={ARQUIVADA} and not m['origem'],'Original incoerente.')
        else:
            if m['kind']=={ADS['tipo-alteracao-aprovada']}:
                require(m['estado']<={VIGOR,ARQUIVADA} and root(source,node)==(r,h),'Alteração aprovada incompatível.')
            else:
                require(m['kind']=={PROPOSAL} and m['origem']=={r},'Variante incompatível.')
            require(len(m['autor'])==1,'Autor ambíguo.')
            author=next(iter(m['autor']))
            require(source.ask(f'ASK {{ {term(author)} a {term(ADS.Pessoa)} }}'),'Autor inválido.')
        if m['estado']=={VIGOR}: active.append(node)
        if node==v: target=m
    require(len(active)<=1,'Mais de uma versão em vigor.')
    require(target is not None and target['kind']=={PROPOSAL},'Só propostas de utilizador usam este ciclo.')
    rows=snapshot(source,v); original=snapshot(source,r)
    a=project(source,v,base,rows=rows); b=project(source,r,base,rows=original)
    require(rows==snapshot(source,v) and original==snapshot(source,r),'Projeção alterada durante leitura.')
    immutable={str(p).split('#')[-1] for p in set(FIELDS)-MUTABLE}
    require(all(all(x['campos'][k]==b[o]['campos'][k] for k in immutable) for o,x in a.items()),'Atributos imutáveis divergentes.')
    large=needs_stage(rows) or needs_stage(original)
    guards=exact_guards(ps,vals)
    if not large: guards+=snapshot_guards(v,rows)+snapshot_guards(r,original)
    elif state(source,ps)!=vals: raise ConflitoAtualizacao("Metadados alterados durante leitura.")
    if not source.ask('ASK { '+'\n'.join(guards)+' }'): raise ConflitoAtualizacao('Versões alteradas durante leitura.')
    actor=next(iter(target['autor'])); st=next(iter(target['estado']))
    data={'versao':str(v),'origem':str(r),'horario':str(h),'autor':str(actor),'estado':str(st).split('estado-')[-1],
          'em_vigor':str(active[0]) if active else None,'aulas':len(a),'sha256_conteudo':digest(a)}
    data['etag']=digest({'meta':serialized(vals),'conteudo':data['sha256_conteudo'],'original':digest(b)})
    return data,guards,active,rows,original

class CicloVersoes:
    def __init__(self,contas,source): self.contas=contas; self.source=source
    def estado(self,token,versao):
        self.contas.exigir(token,Acao.CONSULTAR)
        return capture(self.source,iri(versao))[0]
    def submeter(self,token,versao,*,etag): return self._transition(token,versao,etag,False)
    def publicar(self,token,versao,*,etag): return self._transition(token,versao,etag,True)
    def _transition(self,token,versao,etag,publish):
        p=self.contas.exigir(token,Acao.CONSULTAR)
        if publish and Perfil.RESPONSAVEL not in p.perfis: raise NaoAutorizado('Responsável necessário.')
        if not isinstance(etag,str) or not re.fullmatch('[0-9a-f]{64}',etag): raise ValueError('ETag inválido.')
        if getattr(self.source,'allow_update',True) is False: raise ValueError('Backend de leitura.')
        v=iri(versao); data,guards,active,rows,original=capture(self.source,v)
        action=Acao.PUBLICAR if publish else Acao.SUBMETER_VARIANTE
        resource=Recurso(data['autor'],data['estado'])
        self.contas.exigir(token,action,resource)
        if data['etag']!=etag: raise ConflitoAtualizacao('ETag desatualizado.')
        old,new=(PROPOSTA,VIGOR) if publish else (DRAFT,PROPOSTA)
        replaced=active[0] if publish and active else None
        if replaced==v: raise ConflitoAtualizacao('Versão já em vigor.')
        if replaced is not None and self.source.ask(f'ASK {{ {term(replaced)} {term(ADS.tipoVersao)} {term(ADS["tipo-alteracao-aprovada"])} }}'):
            raise ConflitoAtualizacao('Publicação de proposta sobre alteração aprovada exige reconciliação explícita; não anular pedidos aplicados.')
        changes=[(v,old,new)]+([(replaced,VIGOR,ARQUIVADA)] if replaced else [])
        event=AUD['evento-'+uuid4().hex]
        payload={'ator':p.pessoa,'acao':action.value,'versao':str(v),'horario':data['horario'],
                 'anterior_em_vigor':str(replaced) if replaced else None,'estado_anterior':data['estado'],
                 'estado_novo':str(new).split('estado-')[-1],'etag_anterior':etag,'sha256_conteudo':data['sha256_conteudo'],
                 'instante':datetime.now(timezone.utc).isoformat()}
        audit=f'{term(event)} a {term(AUD.Transicao)} ; {term(AUD.dados)} {term(Literal(canonical(payload)))} .'
        stage=None
        if needs_stage(rows) or needs_stage(original):
            stage=Stage(self.source)
            guards+=stage_guards(scope_pattern(v),stage.add(rows))
            guards+=stage_guards(scope_pattern(iri(data['origem'])),stage.add(original))
        guards.append(collision_guard({event}))
        if self.contas.exigir(token,action,resource).pessoa!=p.pessoa: raise NaoAutorizado('Identidade alterada.')
        def triples(index): return ' '.join(f'{term(n)} {term(ADS.estadoVersao)} {term(x[index])} .' for x in changes for n in [x[0]])
        q='DELETE { '+triples(1)+' } INSERT { '+triples(2)+f' GRAPH {term(REG)} {{ {audit} }} }} WHERE {{ '+'\n'.join(guards)+' }'
        try:
            self.source.update(q)
            if not self.source.ask(f'ASK {{ GRAPH {term(REG)} {{ {audit} }} }}'):
                raise ConflitoAtualizacao('Transição não confirmada; consultar antes de repetir.')
            after=self.source.select('SELECT ?v ?s WHERE { VALUES ?v { '+' '.join(term(x[0]) for x in changes)+' } ?v '+term(ADS.estadoVersao)+' ?s }')
            if {(r.v,r.s) for r in after}!={(x[0],x[2]) for x in changes}: raise EscritaIncerta('Estado posterior divergente.')
            if stage:
                checks=stage_guards(scope_pattern(v),stage.graphs[0])+stage_guards(scope_pattern(iri(data['origem'])),stage.graphs[1])
                if not self.source.ask('ASK { '+' '.join(checks)+' }'): raise EscritaIncerta('Conteúdo posterior divergente.')
            elif snapshot(self.source,v)!=rows or snapshot(self.source,iri(data['origem']))!=original: raise EscritaIncerta('Conteúdo posterior divergente.')
            if stage: stage.clean()
        except ConflitoAtualizacao: raise
        except Exception as exc: raise EscritaIncerta('Resultado de transição incerto; não repetir automaticamente.') from exc
        return {**payload,'evento':str(event)}
