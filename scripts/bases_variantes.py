"""6A: inspeção de uma base original e plano de identidades, exclusivamente de leitura.

Não cria versões. A impressão digital cobre identidades e âmbito temporal,
não todos os atributos da aula; a cópia e as guardas de escrita são da 6B.
"""
from dataclasses import dataclass
from collections import defaultdict
from datetime import date
from rdflib import Graph, URIRef, Literal, RDF, XSD

if __package__:
    from .modelo_ontologia import BASE as ADS
    from .motor_regras import version_iri
    from .servicos_atualizacao import term, state, digest
    from .versoes_horarios import ORIGINAL, ARQUIVADA, representation_iri
    from .calendario_letivo import load_calendar, classify_date
else:
    from modelo_ontologia import BASE as ADS
    from motor_regras import version_iri
    from servicos_atualizacao import term, state, digest
    from versoes_horarios import ORIGINAL, ARQUIVADA, representation_iri
    from calendario_letivo import load_calendar, classify_date

PREFIX = f'PREFIX ads: <{ADS}>\n'

class BaseInvalida(ValueError):
    pass

class GraphRead:
    def __init__(self, graph): self.graph = graph
    def select(self, query): return self.graph.query(query)


def require(ok, message):
    if not ok: raise BaseInvalida(message)


def single(values, label, cls=URIRef):
    require(len(values)==1 and isinstance(next(iter(values)),cls), f'{label} ausente ou ambíguo.')
    return next(iter(values))


def meta(source, node, fields):
    return state(source, {k: f'{term(node)} {p} ?v' for k,p in fields.items()})


def prop(name, inverse=None):
    p=term(ADS[name])
    return f'({p}|^{term(ADS[inverse])})' if inverse else p


@dataclass(frozen=True)
class Membro:
    aula: URIRef
    ocorrencia: URIRef
    datas: tuple


@dataclass(frozen=True)
class BaseVariante:
    versao: URIRef
    horario: URIRef
    semestre: URIRef | None
    ano: URIRef
    numero_semestre: int | None
    codigo_ano: str
    membros: tuple[Membro,...]

    @property
    def elegivel(self): return self.semestre is not None

    @property
    def sha256(self):
        return digest({'versao':str(self.versao),'horario':str(self.horario),'ano':str(self.ano),
                       'codigo_ano':self.codigo_ano,'semestre':str(self.semestre) if self.semestre else None,
                       'numero_semestre':self.numero_semestre,
                       'membros':[[str(m.aula),str(m.ocorrencia),[term(x) for x in m.datas]] for m in self.membros]})

    def resumo(self):
        return {'versao':str(self.versao),'horario':str(self.horario), 'ano_letivo':self.codigo_ano,
                'semestre':self.numero_semestre,'aulas':len(self.membros),'ocorrencias':len(self.membros),
                'sem_data':sum(not m.datas for m in self.membros),'elegivel_para_variante':self.elegivel,
                'sha256_identidades_ambito':self.sha256}


def inspect(source, versao):
    """Exige original arquivado, único no horário, identidade e âmbito coerentes.

    O âmbito indeterminado é inspecionável, mas não elegível para variantes.
    Não valida sala, horas ou qualidade: os dados incompletos são preservados.
    Pressupõe ausência de escritas concorrentes durante a leitura.
    """
    v=version_iri(versao)
    local=source if isinstance(source,Graph) else None
    if local is not None: source=GraphRead(local)
    m=meta(source,v,{'tipo':term(RDF.type),'kind':prop('tipoVersao'),'estado':prop('estadoVersao'),
                     'horario':prop('versaoDe','temVersao'),'origem':prop('derivaDeVersao','originaVersao'),
                     'codigo':prop('identificadorVersao')})
    require(ADS.VersaoHorario in m['tipo'] and m['kind']=={ORIGINAL} and m['estado']=={ARQUIVADA} and not m['origem'],
            'A base inicial deve ser um original importado arquivado, sem origem.')
    code=single(m['codigo'],'Identificador da versão',Literal)
    require(code.datatype in (None,XSD.string) and not code.language and bool(str(code).strip()),'Identificador inválido.')
    h=single(m['horario'],'Horário')
    hm=meta(source,h,{'tipo':term(RDF.type),'semestre':prop('referenteASemestre','temHorario'),
                      'ano':prop('referenteAAnoLetivo','temHorarioNoAno')})
    require(ADS.Horario in hm['tipo'] or ADS.HorarioImportacaoIndeterminada in hm['tipo'],'Horário sem tipo explícito.')
    year=single(hm['ano'],'Ano letivo')
    ym=meta(source,year,{'tipo':term(RDF.type),'codigo':prop('codigoAnoLetivo')})
    require(ADS.AnoLetivo in ym['tipo'],'Ano letivo sem tipo explícito.')
    year_code=single(ym['codigo'],'Código do ano',Literal)
    require(year_code.datatype in (None,XSD.string) and not year_code.language and bool(str(year_code).strip()),'Código do ano inválido.')
    if ADS.HorarioImportacaoIndeterminada in hm['tipo']:
        require(not hm['semestre'],'Âmbito indeterminado não pode declarar semestre.')
        semester=number=None
    else:
        semester=single(hm['semestre'],'Semestre')
        sm=meta(source,semester,{'tipo':term(RDF.type),'ano':prop('pertenceAAnoLetivo','temSemestre'),'numero':prop('numeroSemestre')})
        require(ADS.Semestre in sm['tipo'] and sm['ano']=={year},'Semestre incompatível com o ano.')
        n=single(sm['numero'],'Número do semestre',Literal)
        require(n.datatype==XSD.integer and type(n.toPython()) is int and n.toPython() in (1,2),'Número de semestre inválido.')
        number=n.toPython()
    originals={r.v for r in source.select(f'SELECT DISTINCT ?v WHERE {{ ?v {prop("versaoDe","temVersao")} {term(h)} ; {prop("tipoVersao")} {term(ORIGINAL)} . }}')}
    require(originals=={v},'O horário deve ter exatamente um original.')
    # Uma consulta para todos os membros, sem produtos cartesianos entre campos.
    fields={'tipo':term(RDF.type),'versao':prop('pertenceAVersao','incluiAulaNaVersao'),
            'horario':prop('pertenceAHorario','incluiAula'),'ocorrencia':prop('representaOcorrencia','temRepresentacao'),
            'semestre':prop('emSemestre'),'data':prop('dataAula')}
    member='?a '+fields['versao']+' '+term(v)+' . '
    branches=['{ '+member+'BIND("membro" AS ?k) BIND("presente" AS ?v) }']
    branches += ['{ '+member+'?a '+p+' ?v . BIND('+term(Literal(k))+' AS ?k) }' for k,p in fields.items()]
    branches += ['{ '+member+'?a '+fields['ocorrencia']+' ?v . ?v a '+term(ADS.OcorrenciaAula)+' . BIND("ocorrencia_tipificada" AS ?k) }']
    q='SELECT DISTINCT ?a ?k ?v WHERE { '+' UNION '.join(branches)+' }'
    records=defaultdict(lambda:defaultdict(set))
    if local is not None:
        # RDFLib: traversia por índices, equivalente aos caminhos SPARQL.
        def linked(node, forward, inverse=None):
            values=set(local.objects(node,forward))
            if inverse is not None: values.update(local.subjects(inverse,node))
            return values
        members=linked(v,ADS.incluiAulaNaVersao,ADS.pertenceAVersao)
        for a in members:
            require(isinstance(a,URIRef),'Membro sem IRI.')
            r=records[a]
            r['membro']={Literal('presente')}
            r['tipo']=linked(a,RDF.type)
            r['versao']=linked(a,ADS.pertenceAVersao,ADS.incluiAulaNaVersao)
            r['horario']=linked(a,ADS.pertenceAHorario,ADS.incluiAula)
            r['ocorrencia']=linked(a,ADS.representaOcorrencia,ADS.temRepresentacao)
            r['semestre']=linked(a,ADS.emSemestre)
            r['data']=linked(a,ADS.dataAula)
            r['ocorrencia_tipificada']={o for o in r['ocorrencia'] if (o,RDF.type,ADS.OcorrenciaAula) in local}
    else:
        for r in source.select(q):
            require(isinstance(r.a,URIRef),'Membro sem IRI.')
            records[r.a][str(r.k)].add(r.v)
    require(bool(records),'Base sem aulas.')
    calendar=load_calendar()
    seen=set(); members=[]
    for a, fields in sorted(records.items()):
        require({str(x) for x in fields['membro']}=={'presente'} and ADS.Aula in fields['tipo'],f'Membro sem tipo Aula: {a}')
        require(fields['versao']=={v} and fields['horario']=={h},f'Pertença incoerente: {a}')
        occurrence=single(fields['ocorrencia'],f'Ocorrência de {a}')
        require(fields['ocorrencia_tipificada']=={occurrence} and occurrence not in seen,f'Ocorrência inválida ou repetida: {a}')
        require(fields['semestre']==({semester} if semester else set()),f'Semestre incoerente: {a}')
        dates=tuple(sorted(fields['data'],key=term))
        if semester and str(year_code)==calendar['ano_letivo']:
            d=single(fields['data'],f'Data de {a}',Literal)
            require(d.datatype==XSD.date and type(d.toPython()) is date and not d.ill_typed
                    and classify_date(str(d),str(d),calendar)[0]==number,f'Data fora do semestre histórico: {a}')
        seen.add(occurrence); members.append(Membro(a,occurrence,dates))
    return BaseVariante(v,h,semester,year,number,str(year_code),tuple(members))


def plan(base, destino):
    """Mapa determinístico ocorrência -> nova representação; ainda sem escrita.

    A 6B deverá reservar o identificador, verificar colisões no dataset e copiar
    atributos com validação completa, na mesma operação de criação.
    """
    target=version_iri(destino)
    require(isinstance(base,BaseVariante) and base.elegivel,'A base não tem semestre determinado.')
    require(target!=base.versao,'O destino deve ser diferente da origem.')
    mapping=tuple((m.ocorrencia, m.aula, representation_iri(m.ocorrencia,target)) for m in base.membros)
    new={x[2] for x in mapping}; old={m.aula for m in base.membros}
    require(len(new)==len(mapping) and not new & old,'Colisão de identidades no plano.')
    return mapping
