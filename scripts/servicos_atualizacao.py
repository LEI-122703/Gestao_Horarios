"""5D: mutações limitadas a rascunhos; CAS SPARQL e auditoria no mesmo UPDATE.
Fonte e Contas são dependências internas. Não expor SPARQL ao cliente.
"""
import hashlib
import json
from datetime import datetime, time, timezone
from uuid import uuid4
import re
from rdflib import URIRef, Literal, RDF, XSD, Namespace
if __package__:
    from .modelo_ontologia import BASE as ADS
    from .motor_regras import version_iri
    from .permissoes import Acao, Perfil, Recurso
    from .autenticacao import NaoAutorizado
else:
    from modelo_ontologia import BASE as ADS
    from motor_regras import version_iri
    from permissoes import Acao, Perfil, Recurso
    from autenticacao import NaoAutorizado

AUD = Namespace('urn:ads:5d:auditoria:')
REG = AUD.registo
DRAFT = ADS['estado-rascunho']
PROPOSAL = ADS['tipo-variante-proposta']

class ConflitoAtualizacao(ValueError): pass
class EscritaIncerta(RuntimeError): pass

def iri(value):
    if not isinstance(value, str): raise ValueError('IRI local inválido.')
    return version_iri(value)

def term(value):
    if isinstance(value, URIRef):
        if not str(value).startswith(('http://','https://','urn:')) or re.search(r'[\x00-\x20<>"{}|^`\\]',str(value)):
            raise ValueError('IRI RDF inválido.')
        return value.n3()
    if not isinstance(value, Literal): raise ValueError('Termo RDF não suportado em rascunho.')
    # SPARQL string escapada; preservar datatype/idioma e lexical.
    s=json.dumps(str(value),ensure_ascii=False)
    if value.language: return s+'@'+value.language
    return s+('^^'+term(value.datatype) if value.datatype else '')

def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def digest(value): return hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()

def clock_literal(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d{2}:\d{2}(?::\d{2})?',value):
        raise ValueError('Hora no formato HH:MM ou HH:MM:SS.')
    return Literal(time.fromisoformat(value).isoformat(),datatype=XSD.time)

def patterns(v,a):
    # Cada padrão tem um único termo variável; manter ambas as direções para CAS.
    def direct(node,prop): return f'{term(node)} {term(prop)} ?v'
    def inverse(node,prop): return f'?v {term(prop)} {term(node)}'
    result={'tipo_versao':direct(v,ADS.tipoVersao),'estado':direct(v,ADS.estadoVersao),
            'autor':direct(v,ADS.criadaPor),'autor_inv':inverse(v,ADS.criouVersao),
            'horario_versao':direct(v,ADS.versaoDe),'horario_versao_inv':inverse(v,ADS.temVersao),
            'versao':direct(a,ADS.pertenceAVersao),'versao_inv':inverse(a,ADS.incluiAulaNaVersao),
            'ocorrencia':direct(a,ADS.representaOcorrencia),'ocorrencia_inv':inverse(a,ADS.temRepresentacao),
            'horario':direct(a,ADS.pertenceAHorario),'horario_inv':inverse(a,ADS.incluiAula),
            'sala':direct(a,ADS.ocorreEm),'sala_inv':inverse(a,ADS.recebeAula),
            'docentes':direct(a,ADS.lecionadaPor),'docentes_inv':inverse(a,ADS.leciona),
            'inicio':direct(a,ADS.horaInicio),'fim':direct(a,ADS.horaFim),
            'data':direct(a,ADS.dataAula),'semestre':direct(a,ADS.emSemestre),
            'caracteristica_real':direct(a,ADS.caracteristicaReal),'lotacao_reportada':direct(a,ADS.lotacaoReportada)}
    return result

def state(source,ps):
    query='SELECT DISTINCT ?k ?v WHERE { '+ ' UNION '.join('{ BIND('+term(Literal(k))+' AS ?k) '+p+' . }' for k,p in ps.items())+' }'
    result={k:set() for k in ps}
    for r in source.select(query):
        k=str(r.k)
        if k not in result: raise ValueError('Resposta inesperada.')
        term(r.v); result[k].add(r.v)
    return result

def serialized(values): return {k:sorted(term(v) for v in vs) for k,vs in values.items()}

def union(values,key): return values[key] | values.get(key+'_inv',set())

def unique_iri(values,key):
    vs=union(values,key)
    if len(vs)!=1 or not isinstance(next(iter(vs)),URIRef): raise ConflitoAtualizacao('Referência ausente ou ambígua: '+key)
    return next(iter(vs))

def resource(values,v):
    # Não confiar no estado ou autor vindos do formulário.
    if values['tipo_versao']!={PROPOSAL} or values['estado']!={DRAFT}:
        raise NaoAutorizado('Apenas variantes em rascunho podem ser editadas.')
    if union(values,'versao')!={v}: raise ConflitoAtualizacao('Aula não pertence exclusivamente à versão indicada.')
    author=unique_iri(values,'autor')
    if unique_iri(values,'horario')!=unique_iri(values,'horario_versao'):
        raise ConflitoAtualizacao('Horário incoerente.')
    unique_iri(values,'ocorrencia')
    return Recurso(str(author),'rascunho')

def type_triple(node,cls): return f'{term(node)} a {term(cls)} .'

def guards(v,a,values):
    # Versão, representação, ocorrência e autor explícitos e válidos.
    clauses=[type_triple(v,ADS.VersaoHorario),type_triple(a,ADS.Aula),
             type_triple(unique_iri(values,'autor'),ADS.Pessoa),
             type_triple(unique_iri(values,'ocorrencia'),ADS.OcorrenciaAula),
             type_triple(unique_iri(values,'horario'),ADS.Horario)]
    # Não permitir editar uma versão que já tem uma avaliação persistida.
    p=f'{{ ?run {term(ADS.execucaoDaVersao)} {term(v)} }} UNION {{ {term(v)} {term(ADS.temExecucaoAvaliacao)} ?run }}'
    clauses += [f'FILTER NOT EXISTS {{ {p} }}',f'FILTER NOT EXISTS {{ GRAPH ?eg {{ {p} }} }}']
    # Não deixar uma violação de capacidade ou outra violação materializada obsoleta.
    clauses += [f'FILTER NOT EXISTS {{ {{ ?vi {term(ADS.violacaoDaAula)} {term(a)} }} UNION {{ {term(a)} {term(ADS.temViolacao)} ?vi }} }}']
    # Uma ocorrência não pode ter outra representação na mesma versão.
    o=unique_iri(values,'ocorrencia')
    clauses.append(f'FILTER NOT EXISTS {{ ?other ({term(ADS.pertenceAVersao)}|^{term(ADS.incluiAulaNaVersao)}) {term(v)} ; ({term(ADS.representaOcorrencia)}|^{term(ADS.temRepresentacao)}) {term(o)} . FILTER(!sameTerm(?other,{term(a)})) }}')
    return clauses

def exact_guards(ps,values):
    checks=[]
    for i,(k,p) in enumerate(ps.items()):
        var=f'?old{i}'; pat=p.replace('?v',var)
        for val in values[k]: checks.append(f'FILTER EXISTS {{ {pat} . FILTER(sameTerm({var},{term(val)})) }}')
        allowed=' || '.join(f'sameTerm({var},{term(x)})' for x in values[k])
        checks.append(f'FILTER NOT EXISTS {{ {pat} .'+(f' FILTER(!({allowed}))' if allowed else '')+' }')
    return checks

def read_state(source,v,a):
    ps=patterns(v,a); values=state(source,ps); r=resource(values,v)
    check=guards(v,a,values)+exact_guards(ps,values)
    if not source.ask('ASK { '+'\n'.join(check)+' }'):
        raise ConflitoAtualizacao('Rascunho incoerente, avaliado ou alterado; não editável.')
    return ps,values,r

class Atualizacoes:
    def __init__(self,contas,source): self.contas=contas; self.source=source

    def estado(self,token,versao,aula):
        self.contas.exigir(token,Acao.CONSULTAR)
        v,a=iri(versao),iri(aula); ps,values,r=read_state(self.source,v,a)
        # A leitura do estado de edição é reservada ao autor ou responsável.
        p=self.contas.principal(token)
        if p.pessoa!=r.autor and Perfil.RESPONSAVEL not in p.perfis: raise NaoAutorizado('Operação não autorizada.')
        return {'versao':str(v),'aula':str(a),'etag':digest(serialized(values)), 'campos':serialized(values)}

    def atualizar(self,token,versao,aula,*,etag,alteracoes):
        principal=self.contas.exigir(token,Acao.CONSULTAR)
        if not isinstance(etag,str) or not re.fullmatch('[0-9a-f]{64}',etag): raise ValueError('Revisão de leitura inválida.')
        if not isinstance(alteracoes,dict) or not alteracoes or set(alteracoes)-{'sala','inicio','fim','docentes'}: raise ValueError('Campos não autorizados.')
        if ('inicio' in alteracoes)!=('fim' in alteracoes): raise ValueError('Indica início e fim conjuntamente.')
        if 'docentes' in alteracoes and set(alteracoes)!={'docentes'}: raise ValueError('Atribuição docente é uma operação separada.')
        action=Acao.ATRIBUIR if 'docentes' in alteracoes else Acao.EDITAR
        if action==Acao.ATRIBUIR and Perfil.RESPONSAVEL not in principal.perfis: raise NaoAutorizado('Operação não autorizada.')
        v,a=iri(versao),iri(aula)
        replacements={}; types=[]
        if 'sala' in alteracoes:
            room=iri(alteracoes['sala']); replacements['sala']={room}; replacements['sala_inv']=set(); types.append(type_triple(room,ADS.Sala))
        if 'inicio' in alteracoes:
            start,end=map(clock_literal,(alteracoes['inicio'],alteracoes['fim']))
            if start.toPython()>=end.toPython(): raise ValueError('O fim deve ser posterior ao início.')
            replacements.update(inicio={start},fim={end})
        if 'docentes' in alteracoes:
            raw=alteracoes['docentes']
            if not isinstance(raw,list) or len(raw)>50: raise ValueError('Lista de docentes inválida.')
            teachers={iri(x) for x in raw}
            if len(teachers)!=len(raw): raise ValueError('Docentes repetidos.')
            types += [type_triple(t,ADS.Professor) for t in sorted(teachers)]
            replacements.update(docentes=teachers,docentes_inv=set())
        ps,values,r=read_state(self.source,v,a)
        self.contas.exigir(token,action,r)
        if digest(serialized(values))!=etag: raise ConflitoAtualizacao('Estado desatualizado; volta a consultar.')
        if 'sala' in replacements:
            if union(values,'sala')==replacements['sala']:
                replacements.pop('sala'); replacements.pop('sala_inv')
            else:
                # Relatos associados à sala antiga não são evidência da nova sala.
                replacements.update(caracteristica_real=set(),lotacao_reportada=set())
        if 'docentes' in replacements and union(values,'docentes')==replacements['docentes']:
            raise ConflitoAtualizacao('Nenhuma alteração efetiva.')
        changed={k:vs for k,vs in replacements.items() if vs!=values[k]}
        if not changed: raise ConflitoAtualizacao('Nenhuma alteração efetiva.')
        after={**values,**changed}
        # Construir DELETE/INSERT apenas dos valores previstos, incluindo as inversas.
        deletes=[]; inserts=[]
        for k,vs in changed.items():
            deletes += [ps[k].replace('?v',term(x))+' .' for x in sorted(values[k]-vs,key=term)]
            inserts += [ps[k].replace('?v',term(x))+' .' for x in sorted(vs-values[k],key=term)]
        event=AUD['evento-'+uuid4().hex]
        payload={'ator':principal.pessoa,'acao':action.value,'versao':str(v),'aula':str(a),
                 'antes':serialized({k:values[k] for k in changed}), 'depois':serialized(changed),
                 'etag_anterior':etag,'etag_novo':digest(serialized(after)), 'instante':datetime.now(timezone.utc).isoformat()}
        audit=f'{term(event)} a {term(AUD.Atualizacao)} ; {term(AUD.dados)} {term(Literal(canonical(payload)))} .'
        conditions=guards(v,a,values)+exact_guards(ps,values)+types+[f'FILTER NOT EXISTS {{ GRAPH {term(REG)} {{ {term(event)} ?p ?o }} }}']
        if not self.source.ask('ASK { '+'\n'.join(conditions)+' }'): raise ConflitoAtualizacao('Referência inválida ou alteração concorrente.')
        # Revalidar sessão e perfil junto à escrita (não é transação distribuída).
        current=self.contas.exigir(token,action,r)
        if current.pessoa!=principal.pessoa: raise NaoAutorizado('Identidade alterada.')
        q='DELETE { '+'\n'.join(deletes)+' } INSERT { '+'\n'.join(inserts)+f' GRAPH {term(REG)} {{ {audit} }} }} WHERE {{ '+'\n'.join(conditions)+' }'
        try:
            self.source.update(q)
            committed=self.source.ask(f'ASK {{ GRAPH {term(REG)} {{ {audit} }} }}')
        except Exception as exc:
            raise EscritaIncerta(f'Escrita por confirmar; não repetir automaticamente. Evento {event}.') from exc
        if not committed: raise ConflitoAtualizacao('Escrita não confirmada; consultar estado antes de nova tentativa.')
        return {'evento':str(event),'etag':payload['etag_novo'],'alteracoes':payload['depois']}
