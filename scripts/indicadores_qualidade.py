"""7B: indicadores derivados de pacotes 4F verificados; exclusivamente leitura.

Uso interno/local, com pacotes imutáveis e operador único. A classificação
entre versões e a política de pesos pertencem às fases seguintes.
"""
import argparse
import gc
from datetime import datetime
import json
import sys
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from rdflib import URIRef, RDF, RDFS, Literal
from . import avaliacoes_versionadas as a, publicar_avaliacoes_fuseki as p
from . import criterios_qualidade as q
from .qualidade_hash import graph_hash, file_hash
from .cliente_fuseki import FusekiClient, FusekiError

m=a.m
ADS=m.ADS


class LeituraPublicacoes(FusekiClient):
    """Mesmo GET de impressão digital da Fase 4, sem método de upload."""
    def __init__(self):
        super().__init__(timeout=600,allow_update=False)
    fingerprint=p.Store.fingerprint


def referencias(snapshot):
    """Impressões por referência observada, não do universo inteiro de salas.

    Inclui referências sem descrição (hash de campos vazios) e exclui
    ligações inversas a representações, que mudam legitimamente por versão.
    """
    fields=(RDF.type,RDFS.label,ADS.capacidadeNormal,ADS.temCaracteristica,
            ADS.eDeUnidade,ADS.pertenceACurso,ADS.turnoLecionadoPor)
    nodes=set()
    for aula in snapshot.aulas:
        for field in ('temTurno','ocorreEm','temTurma','lecionadaPor'):
            for node in aula.terms(ADS[field]):
                if isinstance(node,URIRef):
                    nodes.add(node)
                    for second in m.REF_LINKS.get(field,()):
                        nodes.update(v for v in snapshot.terms(node,ADS[second]) if isinstance(v,URIRef))
    return {str(node):a.digest({str(f):sorted(v.n3() for v in snapshot.terms(node,f)) for f in fields})
            for node in sorted(nodes,key=str)}


def ambito(snapshot):
    """Metadados efetivamente presentes na projeção; sem inferir semestre."""
    return {'horario_versao':sorted(str(v) for v in snapshot.terms(snapshot.versao,ADS.versaoDe)),
            'horarios_aulas':sorted({str(v) for x in snapshot.aulas for v in x.terms(ADS.pertenceAHorario)}),
            'semestres_aulas':sorted({str(v) for x in snapshot.aulas for v in x.terms(ADS.emSemestre)}),
            'aulas_sem_semestre_univoco':sum(len(x.terms(ADS.emSemestre))!=1 or not isinstance(x.terms(ADS.emSemestre)[0],URIRef) for x in snapshot.aulas)}


def resultados_pacote(graph, manifest, config, snapshot):
    """Lê evidências do delta já reproduzido, nunca de um grafo corrente."""
    run=p.run_iri(manifest['execucao'])
    if set(graph.subjects(RDF.type,ADS.ExecucaoAvaliacao))!={run}:
        raise ValueError('Execução do delta divergente.')
    if set(graph.objects(run,ADS.execucaoDaVersao))!={snapshot.versao} or set(graph.objects(run,ADS.ocorrenciaElegivel))!=set(q.identidades(snapshot).values()):
        raise ValueError('Âmbito do delta divergente.')
    active=config['regras']; rows={code:[] for code in active}
    for node in graph.subjects(RDF.type,ADS.ResultadoValidacao):
        if set(graph.objects(node,ADS.resultadoDaExecucao))!={run}:
            raise ValueError('Resultado de outra execução.')
        values=list(graph.objects(node,ADS.referenciaEvidencia))
        if len(values)!=1 or not isinstance(values[0],Literal): raise ValueError('Evidência ambígua.')
        data=json.loads(str(values[0]))
        code=data['regra']; state=data['estado']
        if code not in active or state not in m.STATES: raise ValueError('Regra/estado divergente.')
        if set(graph.objects(node,ADS.resultadoDaConfiguracaoRegra))!={ADS[f'4f-regra-{code}-{manifest["configuracao_sha256"]}']} or set(graph.objects(node,ADS.estadoResultado))!={ADS['validacao-'+a.STATES[state]]}:
            raise ValueError('Configuração ou estado do resultado divergente.')
        aulas=tuple(URIRef(v) for v in data['aulas']); ocorrencias=tuple(URIRef(v) for v in data['ocorrencias'])
        if set(graph.objects(node,ADS.entidadeAvaliada))!=set(aulas): raise ValueError('Entidades avaliadas divergentes.')
        rows[code].append(m.Resultado(code,state,aulas,ocorrencias,data['motivo'],data['evidencia']))
    if m.summarize(snapshot,rows)!=manifest['resumo']:
        raise ValueError('Resumo de resultados divergente.')
    return rows


def serial(value):
    if isinstance(value,Fraction):
        return {'numerador':value.numerator,'denominador':value.denominator,'percentagem':round(float(value),6)}
    if isinstance(value,dict): return {k:serial(v) for k,v in value.items()}
    return value


@dataclass(frozen=True)
class Indicadores:
    proveniencia: object
    metricas: object
    viabilidade: object
    ocorrencias: frozenset
    referencias: object

    def resumo(self):
        def metrics(items):
            return {key:({'estado':'nao-executada','indicadores':None} if value is None else
                         {'estado':'calculada','indicadores':serial(value.resumo())}) for key,value in items.items()}
        return {'proveniencia':dict(self.proveniencia),'ocorrencias':len(self.ocorrencias),
                'referencias_observadas':len(self.referencias),'sha256_referencias_observadas':a.digest(dict(self.referencias)),
                'criterios':metrics(self.metricas),'viabilidade':metrics(self.viabilidade)}


def _reexecutar(dest, manifest, rows, progress):
    """Mesmo contrato 4F de replay, conservando o delta verificado para as métricas.

    O produtor 4F e o motor são deliberadamente intocados: os seus hashes
    constam dos pacotes históricos. A igualdade é de manifesto e de todas as
    linhas NT ordenadas (incluindo multiplicidade), não apenas de contagens.
    """
    run=p.run_iri(manifest['execucao'])
    when=datetime.fromisoformat(manifest['data_execucao'])
    if when.tzinfo is None: raise ValueError('Data de execução sem fuso horário.')
    source=a.parse_exact_nt(dest/'projecao.nt')
    if progress: progress('A reexecutar as regras e a validar o delta RDF.')
    graph,projection,actual=a.build(source,manifest['referencia']['versao'],rows,
        str(run)[len(p.RUN_PREFIX):],catalog_path=dest/'catalogo.csv' if manifest['referencia']['catalogo_sha256'] is not None else None,now=when)
    del projection
    if progress: progress('A comparar o manifesto e todas as linhas RDF da reexecução.')
    if actual!={k:v for k,v in manifest.items() if k!='ficheiros_sha256'} or file_hash(dest/'avaliacao.nt')!=graph_hash(graph):
        raise ValueError('A reexecução diverge do pacote original.')
    if progress: progress('A reconstruir as identidades e referências da projeção histórica.')
    snapshot=m.load_snapshot(source,manifest['referencia']['versao'])
    return snapshot,graph


def calcular(dest, *, client=None, progress=None):
    """Reexecução obrigatória; confirmação de publicação opcional, só leitura.

    Não usa o grafo corrente para reconstruir uma avaliação antiga.
    O chamador deve disponibilizar um pacote local estável, de confiança.
    """
    dest=Path(dest)
    manifest=a.read_json(dest/'manifesto.json')
    if progress: progress('A verificar os hashes e a cadeia de revisões do pacote original.')
    a.verify_package(dest)
    rows=a.validate_history(a.read_json(dest/'revisoes.json'))
    config=rows[-1]['configuracao']
    snapshot,graph=_reexecutar(dest,manifest,rows,progress)
    gc.collect()
    refs=referencias(snapshot)
    if progress: progress('A agregar os resultados verificados por ocorrência.')
    results=resultados_pacote(graph,manifest,config,snapshot)
    # Replay já confirmou todas as linhas NT (incluindo multiplicidade).
    # Reutilizar os termos do delta, em vez de analisar novamente o ficheiro.
    fp=p.fingerprint_graph(graph) if client is not None else None
    del graph; gc.collect()
    by_rule={rule:q.agregar(snapshot,rule,items) for rule,items in results.items()}
    del results
    metrics={key:(q.ausencia_sala(snapshot) if rule is None else by_rule.get(rule)) for key,rule in q.CRITERIOS.items()}
    viability={rule:by_rule.get(rule) for rule in q.VIABILIDADE}
    viability.update({rule:by_rule[rule] for rule,nature in config['regras'].items() if nature=='obrigatoria'})
    if progress and client is not None: progress('A confirmar o registo e a impressão digital RDF local e remota (só leitura).')
    publication=p._verify_registered(client,manifest,rows,fp,progress=progress) if client is not None else None
    a.verify_package(dest)
    if a.read_json(dest/'manifesto.json')!=manifest: raise ValueError('Manifesto alterado durante a leitura.')
    metadata={key:manifest[key] for key in ('execucao','data_execucao','revisao','configuracao_sha256','referencia','mecanismo','motor_sha256','produtor_sha256','modelo_sha256')}
    metadata.update(ambito=ambito(snapshot),regras=dict(config['regras']),reexecucao='equivalente',publicacao=publication)
    return Indicadores(MappingProxyType(metadata),MappingProxyType(metrics),MappingProxyType(viability),
                       frozenset(q.identidades(snapshot).values()),MappingProxyType(refs))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pacote',required=True,type=Path,help='Diretório local do pacote 4F.')
    parser.add_argument('--fuseki',action='store_true',help='Confirmar a publicação no /ads, sem escritas.')
    args=parser.parse_args()
    try:
        print(json.dumps(calcular(args.pacote,client=LeituraPublicacoes() if args.fuseki else None, progress=lambda s:print(s,file=sys.stderr,flush=True)).resumo(),ensure_ascii=False,indent=2))
    except (OSError,ValueError,KeyError,TypeError,FusekiError) as exc:
        parser.exit(1,f'Indicadores recusados: {exc}\n')


if __name__=='__main__': main()
