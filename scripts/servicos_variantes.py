"""6B: criação autenticada de uma variante completa, em uma escrita condicionada.
Operador local; a auditoria de referência completa precederá escritas em /ads real.
"""
from collections import defaultdict
from datetime import datetime, timezone
from uuid import uuid4
from rdflib import URIRef, Literal, RDF, RDFS, XSD, OWL, Namespace
if __package__:
    from .bases_variantes import inspect, plan, prop, ADS, BaseInvalida
    from .servicos_atualizacao import term, state, exact_guards, digest, canonical, EscritaIncerta, ConflitoAtualizacao, DRAFT, PROPOSAL, iri
    from .permissoes import Acao
    from .autenticacao import NaoAutorizado
    from .motor_regras import INVERSES
    from .publicar_avaliacoes_fuseki import term_key
else:
    from bases_variantes import inspect, plan, prop, ADS, BaseInvalida
    from servicos_atualizacao import term, state, exact_guards, digest, canonical, EscritaIncerta, ConflitoAtualizacao, DRAFT, PROPOSAL, iri
    from permissoes import Acao
    from autenticacao import NaoAutorizado
    from motor_regras import INVERSES
    from publicar_avaliacoes_fuseki import term_key

if __package__:
    from .preparacao_variantes import Stage, needs_stage, guards as stage_guards
else:
    from preparacao_variantes import Stage, needs_stage, guards as stage_guards

AUD = Namespace('urn:ads:6b:auditoria:')
REG = AUD.registo
# Não copiar classificações, violações, resultados ou ligações a pedidos.
FIELDS = ('pertenceAVersao','pertenceAHorario','representaOcorrencia','emSemestre',
          'temTurno','temTurma','ocorreEm','lecionadaPor','dataAula','horaInicio','horaFim',
          'inscritosTurno','lotacaoReportada','diaSemana','caracteristicaPedida','caracteristicaReal')
PROPS = {ADS[x] for x in FIELDS}


def values(names, rows):
    return 'VALUES ('+' '.join(names)+') { '+ ' '.join('('+' '.join(term(x) for x in row)+')' for row in rows)+' }'


def triple(t): return ' '.join(map(term,t))+' .'


def ordered(rows): return sorted(rows,key=lambda row:tuple(map(term,row)))


def scope_pattern(v):
    direct=values(['?p'],[(p,) for p in sorted(PROPS|{RDF.type})])
    inverse=values(['?p','?inv'],[(ADS[f],ADS[INVERSES[f]]) for f in FIELDS if f in INVERSES])
    return f'?a {prop("pertenceAVersao","incluiAulaNaVersao")} {term(v)} . {{ {{ {direct} ?a ?p ?o . }} UNION {{ {inverse} ?o ?inv ?a . }} }}'


def snapshot(source,v):
    result=set()
    pattern=scope_pattern(v)
    if callable(getattr(source,'construct_triples',None)):
        stream=source.construct_triples('CONSTRUCT { ?a ?p ?o } WHERE { '+pattern+' }')
    else:
        stream=((r.a,r.p,r.o) for r in source.select('SELECT DISTINCT ?a ?p ?o WHERE { '+pattern+' }'))
    for row in stream:
        row=tuple(row)
        if len(row)!=3: raise BaseInvalida('Triplo inesperado.')
        if not isinstance(row[0],URIRef) or row[1] not in PROPS|{RDF.type}: raise BaseInvalida('Projeção inesperada.')
        for item in row: term(item)
        result.add(row)
    return result


def snapshot_guards(v,rows):
    # Dois anti-joins de conjuntos RDF, não comparações por contagem.
    pattern=scope_pattern(v); expected=values(['?a','?p','?o'],ordered(rows))
    return [f'FILTER NOT EXISTS {{ {{ {pattern} }} MINUS {{ {expected} }} }}',
            f'FILTER NOT EXISTS {{ {{ {expected} }} MINUS {{ {pattern} }} }}']


def meta_patterns(base):
    v,h,y,s=base.versao,base.horario,base.ano,base.semestre
    fields=[(v,'tipo',str(term(RDF.type))),(v,'kind',prop('tipoVersao')),(v,'state',prop('estadoVersao')),
            (v,'schedule',prop('versaoDe','temVersao')),(v,'origin',prop('derivaDeVersao','originaVersao')),
            (v,'code',prop('identificadorVersao')),(h,'htype',term(RDF.type)),(h,'year',prop('referenteAAnoLetivo','temHorarioNoAno')),
            (h,'semester',prop('referenteASemestre','temHorario')),(y,'ytype',term(RDF.type)),(y,'ycode',prop('codigoAnoLetivo')),
            (s,'stype',term(RDF.type)),(s,'syear',prop('pertenceAAnoLetivo','temSemestre')),(s,'number',prop('numeroSemestre'))]
    return {k:f'{term(n)} {p} ?v' for n,k,p in fields}


def collision_guard(nodes, *, excluded=(), subjects_graph=None):
    rows=values(['?collision'],[(n,) for n in sorted(nodes)])
    if subjects_graph is not None:
        rows='{ { '+rows+' } UNION { SELECT DISTINCT ?collision WHERE { GRAPH '+term(subjects_graph)+' { ?collision ?sp ?so } } } }'
    positions='{ ?collision ?cp ?co } UNION { ?cs ?collision ?co } UNION { ?cs ?cp ?collision }'
    exclude='FILTER(?cg NOT IN ('+','.join(map(term,excluded))+'))' if excluded else ''
    return f'FILTER NOT EXISTS {{ {rows} {{ {{ {positions} }} UNION {{ GRAPH ?cg {{ {positions} }} {exclude} }} UNION {{ GRAPH ?collision {{ ?cs ?cp ?co }} }} }} }}'


def equivalent(a,b):
    # Jena pode canonizar xsd:string e valores inline. Reusar contrato 4F.2.
    def keys(rows): return sorted(canonical([term_key(t) for t in row]) for row in rows)
    return keys(a)==keys(b)


def actor_triples(actor):
    return {(actor,RDF.type,ADS.Pessoa),(actor,RDF.type,OWL.NamedIndividual),
            (actor,ADS.identificadorPessoa,Literal(str(actor).split('#')[-1],datatype=XSD.string))}


def compatible_actor(actor, rows):
    expected=actor_triples(actor)
    return equivalent(rows,expected) or equivalent(rows,expected|{(actor,RDF.type,ADS.ResponsavelHorario)})


def create_rows(base,mapping,rows,target,actor,label,code,instant):
    by=defaultdict(lambda:defaultdict(set))
    for a,p,o in rows: by[a][p].add(o)
    if set(by)!={m.aula for m in base.membros}: raise BaseInvalida('Membros alterados durante leitura.')
    new={(target,RDF.type,ADS.VersaoHorario),(target,RDF.type,OWL.NamedIndividual),
         (target,RDFS.label,Literal(label,lang='pt')),(target,ADS.identificadorVersao,Literal(code,datatype=XSD.string)),
         (target,ADS.tipoVersao,PROPOSAL),(target,ADS.estadoVersao,DRAFT),(target,ADS.versaoDe,base.horario),
         (target,ADS.derivaDeVersao,base.versao),(target,ADS.criadaPor,actor),
         (target,ADS.dataCriacaoVersao,Literal(instant,datatype=XSD.dateTime))}
    dates={m.aula:set(m.datas) for m in base.membros}
    for occurrence,old,a in mapping:
        data=by[old]
        if (ADS.Aula not in data[RDF.type] or data[ADS.pertenceAVersao]!={base.versao}
                or data[ADS.pertenceAHorario]!={base.horario} or data[ADS.representaOcorrencia]!={occurrence}
                or data[ADS.emSemestre]!={base.semestre} or data[ADS.dataAula]!=dates[old]):
            raise BaseInvalida('Identidade ou âmbito divergente durante leitura.')
        new.update({(a,RDF.type,ADS.Aula),(a,RDF.type,OWL.NamedIndividual),
                    (a,ADS.pertenceAVersao,target),(a,RDFS.label,Literal('Representação '+str(occurrence).split('#')[-1],lang='pt'))})
        for p in PROPS-{ADS.pertenceAVersao}:
            new.update((a,p,o) for o in data[p])
    return new


def outgoing(source,nodes):
    rows=values(['?a'],[(n,) for n in sorted(nodes)])
    return {(r.a,r.p,r.o) for r in source.select('SELECT DISTINCT ?a ?p ?o WHERE { '+rows+' ?a ?p ?o . }')}


class Variantes:
    def __init__(self,contas,source): self.contas=contas; self.source=source

    def criar(self,token,origem,*,nome,simulacao=None):
        principal=self.contas.exigir(token,Acao.PROPOR)
        if simulacao is not None:
            self.contas.exigir(token,Acao.CONFIGURAR)
            from .criar_cenario_demonstracao import PREFIX, verify_creation
            if not isinstance(nome,str) or not nome.startswith(PREFIX):
                raise ValueError('Identificar explicitamente os dados simulados.')
        if not isinstance(nome,str) or not 1<=len(nome.strip())<=120 or any(ord(c)<32 or 127<=ord(c)<=159 or 0xD800<=ord(c)<=0xDFFF for c in nome):
            raise ValueError('Nome da variante inválido.')
        if getattr(self.source,'allow_update',True) is False: raise ValueError('Backend de leitura.')
        actor=iri(principal.pessoa)
        if not str(actor).startswith(str(ADS)+'conta-pessoa-'): raise NaoAutorizado('Identidade de conta inválida.')
        v=iri(origem); base=inspect(self.source,v)
        if not base.elegivel: raise BaseInvalida('Âmbito indeterminado.')
        ps=meta_patterns(base); meta=state(self.source,ps)
        # Reinspecionar: não combinar metadados novos com âmbito antigo.
        if inspect(self.source,v)!=base: raise BaseInvalida('Base alterada durante leitura.')
        rows=snapshot(self.source,v)
        code='variante-'+uuid4().hex; target=ADS['versaohorario-'+code]
        mapping=plan(base,target); nodes={target}|{a for _,_,a in mapping}
        event=AUD['evento-'+uuid4().hex]; instant=datetime.now(timezone.utc).isoformat()
        new=create_rows(base,mapping,rows,target,actor,nome.strip(),code,instant)
        demo_guard=None
        if simulacao is not None:
            simulation_hash=verify_creation(self.source,base,rows,simulacao)
            demo_guard=f'FILTER NOT EXISTS {{ ?demo a {term(ADS.VersaoHorario)} ; {term(RDFS.label)} ?dl . FILTER(STR(?dl)={term(Literal(nome.strip()))}) }}'
            if not self.source.ask('ASK { '+demo_guard+' }'):
                raise ValueError('Cenário demonstrativo já existente.')
            for occurrence,old,a in mapping:
                teacher=simulacao.get(str(occurrence))
                if teacher is not None: new.add((a,ADS.lecionadaPor,iri(teacher)))
        author=actor_triples(actor); current=outgoing(self.source,{actor})
        if current and not compatible_actor(actor,current): raise BaseInvalida('IRI de autor já utilizado com dados incompatíveis.')
        stage=None
        if needs_stage(rows):
            stage=Stage(self.source)
            origin_graph=stage.add(rows)
            new_graph=stage.add(new|(author if not current else set()))
            guards=exact_guards(ps,meta)+stage_guards(scope_pattern(v),origin_graph)
        else:
            guards=exact_guards(ps,meta)+snapshot_guards(v,rows)
        guards += [f'FILTER NOT EXISTS {{ ?other {prop("versaoDe","temVersao")} {term(base.horario)} ; {term(ADS.tipoVersao)} {term(ADS["tipo-original-importada"])} . FILTER(!sameTerm(?other,{term(v)})) }}',
                   f'FILTER NOT EXISTS {{ ?other {term(ADS.identificadorVersao)} ?code . FILTER(STR(?code)={term(Literal(code))}) }}',collision_guard({event} if stage else nodes|{event}|({actor} if not current else set()),excluded=stage.graphs if stage else (),subjects_graph=new_graph if stage else None)]
        if demo_guard: guards.append(demo_guard)
        if current:
            author_ps={'pessoa':f'{term(actor)} {term(RDF.type)} ?v','id':f'{term(actor)} {term(ADS.identificadorPessoa)} ?v'}
            guards+=exact_guards(author_ps,{'pessoa':{o for s,p,o in current if p==RDF.type},'id':{o for s,p,o in current if p==ADS.identificadorPessoa}})
            guards.append(f'FILTER NOT EXISTS {{ {term(actor)} ?ap ?ao . FILTER(?ap NOT IN ({term(RDF.type)},{term(ADS.identificadorPessoa)})) }}')
        payload={'ator':str(actor),'acao':Acao.PROPOR.value,'origem':str(v),'versao':str(target),
                 'instante':instant,'aulas':len(mapping),'sha256_base':base.sha256,
                 'sha256_campos_origem':digest([list(map(term,t)) for t in ordered(rows)]),
                 'sha256_criacao':digest([list(map(term,t)) for t in ordered(new)])}
        if simulacao is not None:
            payload.update(simulacao_docentes=True,atribuicoes_simuladas=len(simulacao),sha256_atribuicoes=simulation_hash)
        audit=f'{term(event)} a {term(AUD.Criacao)} ; {term(AUD.dados)} {term(Literal(canonical(payload)))} .'
        conditions='\n'.join(guards)
        if not self.source.ask('ASK { '+conditions+' }'): raise ConflitoAtualizacao('Base alterada ou colisão de identidades.')
        if self.contas.exigir(token,Acao.PROPOR).pessoa!=principal.pessoa: raise NaoAutorizado('Identidade alterada.')
        if simulacao is not None:
            self.contas.exigir(token,Acao.CONFIGURAR)
        # Sem DELETE; só sujeitos novos e autor validado. Evento na mesma transação.
        if stage:
            # A subconsulta materializa uma única autorização antes de ler o delta.
            q=f'INSERT {{ ?newS ?newP ?newO . GRAPH {term(REG)} {{ {audit} }} }} WHERE {{ {{ SELECT ?ready WHERE {{ '+conditions+' BIND(true AS ?ready) } } '+f' GRAPH {term(new_graph)} {{ ?newS ?newP ?newO }} }}'
        else:
            q='INSERT { '+'\n'.join(map(triple,ordered(new|(author if not current else set()))))+f' GRAPH {term(REG)} {{ {audit} }} }} WHERE {{ '+conditions+' }'
        try:
            self.source.update(q)
            committed=self.source.ask(f'ASK {{ GRAPH {term(REG)} {{ {audit} }} }}')
            if not committed: raise ConflitoAtualizacao('Criação não confirmada; consultar antes de tentar novamente.')
            if stage:
                actual='{ SELECT DISTINCT ?a WHERE { GRAPH '+term(new_graph)+' { ?a ?np ?no } } } ?a ?p ?o . '
                checks=stage_guards(actual,new_graph)+stage_guards(scope_pattern(v),origin_graph)
                if not self.source.ask('ASK { '+' '.join(checks)+' }'): raise EscritaIncerta('Conteúdo divergente após criação.')
            elif not equivalent(outgoing(self.source,nodes),new) or snapshot(self.source,v)!=rows:
                raise EscritaIncerta('Conteúdo divergente após criação.')
            if not equivalent(outgoing(self.source,{actor}),current or author): raise EscritaIncerta('Autor divergente após criação.')
            if inspect(self.source,v)!=base: raise EscritaIncerta('Base divergente após criação.')
            if stage: stage.clean()
        except ConflitoAtualizacao: raise
        except Exception as exc:
            raise EscritaIncerta(f'Criação por confirmar: {target}; evento {event}. Não repetir automaticamente.') from exc
        return {'versao':str(target),'origem':str(v),'autor':str(actor),'estado':'rascunho','aulas':len(mapping),
                'evento':str(event),'sha256_criacao':payload['sha256_criacao']}
