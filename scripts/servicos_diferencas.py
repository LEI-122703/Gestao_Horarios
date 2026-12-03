"""6C: diferenças estruturais autenticadas por ocorrência (sem classificação).
Leitura de versões do mesmo original semestral; não altera o RDF.
"""
from collections import defaultdict
import json
from rdflib import RDF, URIRef
if __package__:
    from .bases_variantes import inspect, prop, meta, single, require, BaseInvalida, plan
    from .servicos_variantes import ADS, PROPS, snapshot
    from .servicos_atualizacao import iri, term, canonical, digest, PROPOSAL
    from .publicar_avaliacoes_fuseki import term_key
    from .permissoes import Acao
else:
    from bases_variantes import inspect, prop, meta, single, require, BaseInvalida, plan
    from servicos_variantes import ADS, PROPS, snapshot
    from servicos_atualizacao import iri, term, canonical, digest, PROPOSAL
    from publicar_avaliacoes_fuseki import term_key
    from permissoes import Acao

ORIGINAL=ADS['tipo-original-importada']
STATES={ADS['estado-'+x] for x in ('rascunho','proposta','em-vigor','arquivada')}
FIELDS=sorted(PROPS-{ADS.pertenceAVersao,ADS.representaOcorrencia},key=str)
MUTABLE={ADS[x] for x in ('ocorreEm','horaInicio','horaFim','lecionadaPor','caracteristicaReal','lotacaoReportada')}

def root(source,v):
    m=meta(source,v,{'tipo':term(RDF.type),'kind':prop('tipoVersao'),'estado':prop('estadoVersao'),
                     'horario':prop('versaoDe','temVersao'),'origem':prop('derivaDeVersao','originaVersao'),
                     'autor':prop('criadaPor','criouVersao')})
    require(ADS.VersaoHorario in m['tipo'],'Versão inexistente ou sem tipo.')
    h=single(m['horario'],'Horário')
    st=single(m['estado'],'Estado'); require(st in STATES,'Estado inválido.')
    if m['kind']=={ORIGINAL}:
        require(not m['origem'] and st==ADS['estado-arquivada'],'Original incoerente.')
        return v,h
    require(m['kind']=={PROPOSAL},'Tipo de variante não suportado.')
    parent=single(m['origem'],'Origem'); require(parent!=v,'Autoderivação.')
    author=single(m['autor'],'Autor')
    require(source.ask(f'ASK {{ {term(author)} a {term(ADS.Pessoa)} }}'),'Autor sem tipo Pessoa.')
    return parent,h


def value_set(terms):
    # Normalização por valor RDF, preservando datatype, idioma e multiplicidade distinta.
    return [json.loads(k) for k in sorted({canonical(term_key(t)) for t in terms})]


def project(source,v,base,*,rows=None):
    by=defaultdict(lambda:defaultdict(set))
    for a,p,o in (snapshot(source,v) if rows is None else rows): by[a][p].add(o)
    expected={m.aula:m.ocorrencia for m in base.membros} if v==base.versao else {a:o for o,_,a in plan(base,v)}
    require(set(by)==set(expected),'Conjunto de representações incompatível com o original.')
    result={}
    for a,o in expected.items():
        d=by[a]
        require(ADS.Aula in d[RDF.type] and d[ADS.pertenceAVersao]=={v} and d[ADS.representaOcorrencia]=={o}
                and d[ADS.pertenceAHorario]=={base.horario} and d[ADS.emSemestre]=={base.semestre},'Identidade ou âmbito incoerente.')
        result[str(o)]={'aula':str(a),'campos':{str(p).split('#')[-1]:value_set(d[p]) for p in FIELDS}}
    return result


def compare(source, left, right, *, pagina=1, limite=50):
    if type(pagina) is not int or pagina<1 or type(limite) is not int or not 1<=limite<=200:
        raise ValueError('Paginação inválida.')
    a,b=iri(left),iri(right); require(a!=b,'Seleciona duas versões diferentes.')
    ar,ah=root(source,a); br,bh=root(source,b)
    require(ar==br and ah==bh,'Versões de origens ou horários diferentes.')
    base=inspect(source,ar); require(base.elegivel and base.horario==ah,'Âmbito semestral incompatível.')
    original=project(source,ar,base)
    one=original if a==ar else project(source,a,base)
    two=original if b==ar else project(source,b,base)
    immutable={str(p).split('#')[-1] for p in set(FIELDS)-MUTABLE}
    for side in (one,two):
        for occurrence,record in side.items():
            require(all(record['campos'][k]==original[occurrence]['campos'][k] for k in immutable),
                    'Atributo não editável divergente da origem: '+occurrence)
    changes=[]; counts=defaultdict(int)
    for o in sorted(original):
        l,r=one[o],two[o]
        fields={k:{'esquerda':l['campos'][k],'direita':r['campos'][k]} for k in l['campos'] if l['campos'][k]!=r['campos'][k]}
        if fields:
            for k in fields: counts[k]+=1
            changes.append({'ocorrencia':o,'aula_esquerda':l['aula'],'aula_direita':r['aula'],'campos':fields})
    offset=(pagina-1)*limite
    return {'esquerda':str(a),'direita':str(b),'origem':str(ar),'horario':str(ah),
            'semestre':base.numero_semestre,'ano_letivo':base.codigo_ano,'ocorrencias':len(original),
            'alteradas':len(changes),'iguais':len(original)-len(changes),'por_campo':dict(sorted(counts.items())),
            'sha256_esquerda':digest(one),'sha256_direita':digest(two),'pagina':pagina,'limite':limite,
            'tem_seguinte':offset+limite<len(changes),'diferencas':changes[offset:offset+limite]}

class Diferencas:
    def __init__(self,contas,source): self.contas=contas; self.source=source
    def comparar(self,token,esquerda,direita,*,pagina=1,limite=50):
        self.contas.exigir(token,Acao.CONSULTAR)
        return compare(self.source,esquerda,direita,pagina=pagina,limite=limite)
