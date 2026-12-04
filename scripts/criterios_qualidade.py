"""7A: contrato de métricas por ocorrência. Sem persistência nem ranking."""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType
from rdflib import URIRef
from . import motor_regras as m

# Identificadores do catálogo OWL, não novas regras.
CRITERIOS = MappingProxyType({
    'aulas-sobrelotadas': 'R01', 'aulas-excesso-duracao': 'R02',
    'aulas-conflito-sala': 'R03', 'aulas-conflito-turma': 'R04',
    'aulas-salas-inadequadas': 'R05', 'aulas-conflito-turno': 'R06',
    'aulas-sem-sala': None, 'aulas-fora-mancha': 'R09',
})
VIABILIDADE = ('R07', 'R08')
C,V,I,N = m.STATES
SEM_RESULTADO = 'Sem resultado'

@dataclass(frozen=True)
class Metrica:
    criterio: str
    estados: object  # IRI de ocorrência -> estado; mapa imutável
    resultados: int
    violacoes_registadas: int

    def conjunto(self, estado):
        return frozenset(o for o, s in self.estados.items() if s == estado)

    def resumo(self):
        counts=Counter(self.estados.values())
        c,v,i,n,f = (counts[s] for s in (C,V,I,N,SEM_RESULTADO))
        elegiveis = c+v+i+f
        avaliadas = c+v
        taxa = Fraction(100*v, avaliadas) if avaliadas else None
        cobertura = Fraction(100*avaliadas,elegiveis) if elegiveis else None
        return {'total':len(self.estados),'elegiveis':elegiveis,'avaliadas':avaliadas,
                'conformes':c,'violacoes_distintas':v,'indeterminadas':i,
                'nao_aplicaveis':n,'sem_resultado':f,'resultados':self.resultados,
                'violacoes_registadas':self.violacoes_registadas,
                'taxa_incumprimento':taxa,'cobertura':cobertura,
                'pontuacao':100-taxa if taxa is not None else None}


def identidades(snapshot):
    pairs = {a.iri:a.ocorrencia for a in snapshot.aulas}
    if (len(pairs)!=len(snapshot.aulas) or len(set(pairs.values()))!=len(pairs)
            or any(not isinstance(x,URIRef) for p in pairs.items() for x in p)):
        raise ValueError('Identidades de representações/ocorrências inválidas ou duplicadas.')
    return pairs


def agregar(snapshot, regra, resultados):
    """Agrega resultados validados do motor; não substitui verificação de pacote."""
    if regra not in m.RULES:
        raise ValueError('Regra desconhecida.')
    pairs = identidades(snapshot)
    observed = {o:set() for o in pairs.values()}
    count=violations=0
    for r in resultados:
        if r.regra!=regra or r.estado not in m.STATES:
            raise ValueError('Resultado de regra/estado incompatível.')
        if (not r.aulas or len(r.aulas)!=len(r.ocorrencias)
                or len(set(r.aulas))!=len(r.aulas)
                or any(a not in pairs or pairs[a]!=o for a,o in zip(r.aulas,r.ocorrencias))):
            raise ValueError('Resultado fora do âmbito ou identidade incoerente.')
        count+=1
        violations+=r.estado==V
        for o in r.ocorrencias:
            observed[o].add(r.estado)
    states={}
    for o, ss in observed.items():
        if N in ss and len(ss)>1:
            raise ValueError('Aplicabilidade contraditória na ocorrência.')
        states[o]=next((s for s in (V,I,C,N) if s in ss), SEM_RESULTADO)
    criterion=next((k for k,v in CRITERIOS.items() if v==regra),regra)
    return Metrica(criterion,MappingProxyType(states),count,violations)


def ausencia_sala(snapshot):
    """A projeção atual não distingue ausência confirmada de dado ausente.

    Não inventa violações a partir da ausência de um triplo RDF.
    """
    identidades(snapshot)
    states={}
    for a in snapshot.aulas:
        req=m.text_value(a.terms(m.ADS.caracteristicaPedida))
        room,issue=m.typed_ref(a.terms(m.ADS.ocorreEm),snapshot,m.ADS.Sala,'sala')
        states[a.ocorrencia]=N if req=='Não necessita de sala' else C if req is not None and not issue else I
    return Metrica('aulas-sem-sala',MappingProxyType(states),len(states),0)


def diferencas_cobertura(left,right):
    """Guardas de cobertura apenas. Metadados e política serão verificados em 7D.

    Política estrita inicial: mesma população aplicável, integralmente avaliada.
    """
    reasons=[]
    if left.criterio!=right.criterio: reasons.append('criterio-diferente')
    if set(left.estados)!=set(right.estados): reasons.append('ocorrencias-diferentes')
    if left.conjunto(N)!=right.conjunto(N): reasons.append('aplicabilidade-diferente')
    for side,metric in [('esquerda',left),('direita',right)]:
        summary=metric.resumo()
        if not summary['elegiveis']: reasons.append(side+'-sem-elegiveis')
        elif summary['cobertura']!=100: reasons.append(side+'-cobertura-incompleta')
    return tuple(reasons)
