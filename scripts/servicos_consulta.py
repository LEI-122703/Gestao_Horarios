"""Consultas de leitura para a aplicação (5B). Sem SPARQL arbitrário ou escrita.

A identidade é paginada antes dos detalhes. Autenticação integrada na 5C;
esta CLI é uma ferramenta de manutenção local, não uma API pública.
"""
import argparse
import json
import re
from datetime import date
from rdflib import Graph, URIRef, Literal, RDF, XSD

if __package__:
    from .modelo_ontologia import BASE as ADS, ROOT
    from .cliente_fuseki import FusekiClient, FusekiError
    from .consultar_dados import term_token
    from .motor_regras import version_iri, path
else:
    from modelo_ontologia import BASE as ADS, ROOT
    from cliente_fuseki import FusekiClient, FusekiError
    from consultar_dados import term_token
    from motor_regras import version_iri, path

PREFIX = f'PREFIX ads: <{ADS}>\nPREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\nPREFIX xsd: <{XSD}>\n'
# Paths entirely server-defined. Each field retains all asserted values.
FIELDS = {
    'horarios': ('Horario', {'nome':'rdfs:label', 'ano':'ads:referenteAAnoLetivo/ads:codigoAnoLetivo',
        'semestre':'ads:referenteASemestre/ads:numeroSemestre'}),
    'versoes': ('VersaoHorario', {'nome':'rdfs:label','identificador':'ads:identificadorVersao',
        'horario':path('versaoDe'),'tipo':'ads:tipoVersao','estado':'ads:estadoVersao','autor':'ads:criadaPor'}),
    'aulas': ('Aula', {'nome':'rdfs:label','ocorrencia':path('representaOcorrencia'), 'versao':path('pertenceAVersao'),
        'turno':path('temTurno'),'uc':path('temTurno')+'/'+path('eDeUnidade'),
        'curso':path('temTurno')+'/'+path('pertenceACurso'),'turma':'ads:temTurma','sala':path('ocorreEm'),
        'data':'ads:dataAula','inicio':'ads:horaInicio','fim':'ads:horaFim','inscritos':'ads:inscritosTurno',
        'requisito':'ads:caracteristicaPedida','docentes_atribuidos':path('lecionadaPor')}),
    'salas': ('Sala', {'nome':'rdfs:label','edificio':'ads:localizadaEm','capacidade_normal':'ads:capacidadeNormal',
        'capacidade_exame':'ads:capacidadeExame','caracteristicas':path('temCaracteristica')}),
    'docentes': ('Professor', {'nome':'ads:nomePessoa','identificador':'ads:identificadorPessoa'}),
    'atividades': ('AtividadeDocente', {'docente':'ads:docenteDaAtividade','uc_reconciliada':'ads:ucReconciliadaAtividade',
        'uc_origem':'ads:nomeUCOrigemAtividade','ano':'ads:anoLetivoAtividade','semestre':'ads:semestreAtividade',
        'estado':'ads:estadoCorrespondenciaAtividade','motivo':'ads:motivoCorrespondenciaAtividade',
        'indicacao_coordenacao':'ads:indicacaoCoordenacaoAtividade'}),
}
IRI_FILTERS = {'horario':'versaoDe','uc':None,'curso':None,'turno':'temTurno','sala':'ocorreEm','docente':'lecionadaPor'}
ALLOWED = {'horarios':{'pesquisa'},'versoes':{'horario','pesquisa'},
    'aulas':{'versao','uc','curso','turno','turma','sala','docente','data_de','data_ate','pesquisa'},
    'salas':{'pesquisa'},'docentes':{'pesquisa'},'atividades':{'docente','pesquisa'}}


def local_iri(value):
    if not isinstance(value, str):
        raise ValueError('IRI local inválido.')
    return version_iri(value).n3()


def text(value, *, token=False):
    if not isinstance(value,str) or not value.strip() or len(value)>200 or any(ord(c)<32 or 127<=ord(c)<=159 or 0xD800<=ord(c)<=0xDFFF for c in value):
        raise ValueError('Texto inválido (1 a 200 caracteres, sem controlos).')
    if token and ',' in value:
        raise ValueError('Indica uma única designação de turma.')
    return term_token(Literal(value.strip()))


def date_literal(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):
        raise ValueError('Data no formato AAAA-MM-DD.')
    return term_token(Literal(date.fromisoformat(value).isoformat(),datatype=XSD.date))


def select(source, q):
    return source.query(q) if isinstance(source,Graph) else source.select(q)


def conditions(kind, filters):
    if kind not in FIELDS or set(filters)-ALLOWED[kind]:
        raise ValueError('Consulta ou filtro não suportado.')
    if kind=='aulas' and 'versao' not in filters:
        raise ValueError('Indica a versão explicitamente.')
    cls, fields=FIELDS[kind]
    clauses=[f'?id a ads:{cls} . FILTER(isIRI(?id))']
    for key, value in sorted(filters.items()):
        if key=='pesquisa':
            target = 'ads:nomePessoa' if kind=='docentes' else ('ads:nomeUCOrigemAtividade' if kind=='atividades' else 'rdfs:label')
            clauses.append(f'FILTER EXISTS {{ ?id {target} ?pesq . FILTER(CONTAINS(LCASE(STR(?pesq)), LCASE({text(value)}))) }}')
        elif key=='turma':
            # Exact comma-delimited token, not substring or inferred course identity.
            # Normalize whitespace only at the delimiters and ends.
            needle=text(value,token=True)
            clauses.append(r'FILTER EXISTS { ?id ads:temTurma/rdfs:label ?t . '
                r'BIND(REPLACE(REPLACE(STR(?t), "^\\s+|\\s+$", ""), "\\s*,\\s*", ",") AS ?ts) '
                +f'FILTER(CONTAINS(CONCAT(",",LCASE(?ts),","), CONCAT(",",LCASE({needle}),","))) }}')
        elif key in ('data_de','data_ate'):
            # Same date variable for both boundaries, so a multi-valued date cannot
            # satisfy one boundary using a different value from the other.
            pass
        else:
            term=local_iri(value)
            if key=='versao': pred=path('pertenceAVersao')
            elif key=='docente' and kind=='atividades': pred='ads:docenteDaAtividade'
            elif key=='uc': pred=path('temTurno')+'/'+path('eDeUnidade')
            elif key=='curso': pred=path('temTurno')+'/'+path('pertenceACurso')
            else: pred=path(IRI_FILTERS[key])
            clauses.append(f'?id {pred} {term} .')
            if key=='docente': clauses.append(f'{term} a ads:Professor .')
    bounds=[]
    for key, op in (('data_de','>='),('data_ate','<=')):
        if key in filters: bounds.append(f'?d {op} {date_literal(filters[key])}')
    if bounds:
        if 'data_de' in filters and 'data_ate' in filters and filters['data_de']>filters['data_ate']:
            raise ValueError('Intervalo de datas invertido.')
        clauses.append('FILTER EXISTS { ?id ads:dataAula ?d . FILTER(DATATYPE(?d)=xsd:date && '+' && '.join(bounds)+') }')
    return '\n'.join(clauses)


def describe(source, kind, ids):
    fields=FIELDS[kind][1]
    items={i:{'id':i,'campos':{key:[] for key in fields}} for i in ids}
    if not ids: return []
    # One row per field/value/label, avoiding products of OPTIONAL values.
    values=' '.join(local_iri(i) for i in ids)
    branches=' UNION '.join('{ ?id '+pred+' ?valor . BIND('+text(key)+' AS ?campo) }' for key,pred in fields.items())
    q=PREFIX+'SELECT DISTINCT ?id ?campo ?valor ?rotulo WHERE { VALUES ?id { '+values+' } { '+branches+' } OPTIONAL { ?valor rdfs:label ?rotulo . FILTER(isIRI(?valor)) } }'
    collected={}
    for row in select(source,q):
        ident,key,value=str(row.id),str(row.campo),row.valor
        if ident not in items or key not in fields or not isinstance(value,(Literal,URIRef)):
            raise ValueError('Detalhe RDF inesperado.')
        obj={'valor':str(value),'tipo':'iri' if isinstance(value,URIRef) else 'literal'}
        if isinstance(value,Literal):
            obj['datatype']=str(RDF.langString if value.language else (value.datatype or XSD.string))
            obj['idioma']=value.language
        k=(ident,key,value)
        entry=collected.setdefault(k,{**obj,'rotulos':[]})
        if row.rotulo is not None and str(row.rotulo) not in entry['rotulos']:
            entry['rotulos'].append(str(row.rotulo))
    for (ident,key,_),entry in collected.items():
        entry['rotulos'].sort()
        items[ident]['campos'][key].append(entry)
    for item in items.values():
        for vals in item['campos'].values(): vals.sort(key=lambda v:json.dumps(v,sort_keys=True,ensure_ascii=False))
    return list(items.values())


def consultar(source, kind, *, filtros=None, pagina=1, limite=50, total=False):
    if type(pagina) is not int or not 1<=pagina<=100000 or type(limite) is not int or not 1<=limite<=200 or type(total) is not bool:
        raise ValueError('Página 1–100000; limite 1–200; total booleano.')
    if filtros is not None and not isinstance(filtros,dict): raise ValueError('Filtros inválidos.')
    filters={} if filtros is None else filtros
    where=conditions(kind,filters)
    if kind=='aulas':
        ask=PREFIX+'ASK { '+local_iri(filters['versao'])+' a ads:VersaoHorario }'
        exists=bool(source.query(ask)) if isinstance(source,Graph) else source.ask(ask)
        if not exists: raise ValueError('A versão indicada não existe.')
    q=PREFIX+'SELECT DISTINCT ?id WHERE { '+where+f' }} ORDER BY STR(?id) LIMIT {limite+1} OFFSET {(pagina-1)*limite}'
    ids=[str(row.id) for row in select(source,q)]
    if len(ids)>limite+1 or len(ids)!=len(set(ids)) or ids!=sorted(ids): raise ValueError('Página RDF inválida.')
    result={'consulta':kind,'pagina':pagina,'limite':limite,'tem_anterior':pagina>1,'tem_seguinte':len(ids)>limite,
        'itens':describe(source,kind,ids[:limite])}
    if total:
        rows=list(select(source,PREFIX+'SELECT (COUNT(DISTINCT ?id) AS ?total) WHERE { '+where+' }'))
        if len(rows)!=1: raise ValueError('Contagem inválida.')
        result['total']=int(rows[0].total)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('consulta',choices=FIELDS)
    p.add_argument('--ontologia',type=str,help='OWL local (modo de manutenção; por omissão Fuseki).')
    p.add_argument('--pagina',type=int,default=1); p.add_argument('--limite',type=int,default=50)
    p.add_argument('--total',action='store_true')
    for key in sorted(set.union(*ALLOWED.values())): p.add_argument('--'+key.replace('_','-'))
    a=p.parse_args(); filters={key:getattr(a,key) for key in set.union(*ALLOWED.values()) if getattr(a,key) is not None}
    try:
        source=Graph().parse(a.ontologia,format='xml') if a.ontologia else FusekiClient()
        print(json.dumps(consultar(source,a.consulta,filtros=filters,pagina=a.pagina,limite=a.limite,total=a.total),ensure_ascii=False,indent=2))
    except (ValueError,OSError,FusekiError) as e: p.error(str(e))

if __name__=='__main__': main()
