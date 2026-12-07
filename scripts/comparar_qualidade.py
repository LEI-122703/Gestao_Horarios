"""7D: comparação explicável de avaliações publicadas, apenas leitura do RDF.

Operador único, fonte de confiança estável e pacotes locais 4F imutáveis.
A classificação mede qualidade observada; nunca aprova/publica uma versão.
"""
import argparse
import gc
import json
import re
from fractions import Fraction
from rdflib import Graph
from pathlib import Path
import sys
from . import avaliacoes_versionadas as a, indicadores_qualidade as i
from . import criterios_qualidade as q, politicas_qualidade as p
from .bases_variantes import meta, prop, single
from .qualidade_hash import graph_hash
from .servicos_diferencas import root, FrozenComparison
from .servicos_avaliacoes import Avaliacoes
from .autenticacao import NaoAutorizado
from .cliente_fuseki import FusekiError

SCHEMA='ads-qualidade-7d-v1'
MAX_PROPOSTAS=10


class ReadOnly:
    """Capacidade mínima de leitura. Não delega upload/update."""
    def __init__(self, source):
        self._source=source
        if callable(getattr(source,"construct_triples",None)):
            self.construct_triples=source.construct_triples
    def select(self, text): return self._source.select(text)
    def ask(self, text): return self._source.ask(text)
    def fingerprint(self, graph): return self._source.fingerprint(graph)


def _hash_ids(ids): return a.digest(sorted(map(str,ids)))


def _viabilidade(ind):
    details={}
    for code,metric in sorted(ind.viabilidade.items()):
        s=metric.resumo() if metric is not None else None
        details[code]={'natureza':ind.proveniencia['regras'].get(code),
                       'indicadores':i.serial(s) if s is not None else None}
    if any(v['indicadores'] and v['indicadores']['violacoes_distintas'] for v in details.values()):
        state='violacoes-observadas'
    elif any(v['indicadores'] is None or v['indicadores']['indeterminadas'] or v['indicadores']['sem_resultado'] for v in details.values()):
        state='informacao-incompleta'
    else:
        state='sem-violacoes-observadas-nas-regras-verificadas'
    return {'estado':state,'regras':details}


def _metadata_reasons(items):
    reasons=[]
    infos=[x.proveniencia for x in items]
    versions=[x['referencia']['versao'] for x in infos]
    if len(set(versions))!=len(versions): reasons.append('versoes-repetidas')
    if len({x['execucao'] for x in infos})!=len(infos): reasons.append('execucoes-repetidas')
    for key in ('revisao','configuracao_sha256','mecanismo','motor_sha256','produtor_sha256','modelo_sha256','regras','ambito'):
        if any(x[key]!=infos[0][key] for x in infos[1:]): reasons.append('incompatibilidade-'+key)
    if any(x['referencia']['catalogo_sha256']!=infos[0]['referencia']['catalogo_sha256'] for x in infos[1:]):
        reasons.append('catalogos-diferentes')
    if not items[0].ocorrencias or any(x.ocorrencias!=items[0].ocorrencias for x in items[1:]):
        reasons.append('ocorrencias-diferentes')
    for x in infos:
        scope=x['ambito']
        if (len(scope['horario_versao'])!=1 or scope['horario_versao']!=scope['horarios_aulas'] or
                len(scope['semestres_aulas'])!=1 or scope['aulas_sem_semestre_univoco']):
            reasons.append('ambito-semestral-indeterminado'); break
    if any(x['reexecucao']!='equivalente' or not x['publicacao'] or x['publicacao']['verificacao']!='equivalente' for x in infos):
        reasons.append('publicacao-nao-verificada')
    refs={}
    for item in items:
        for node,sha in item.referencias.items():
            if node in refs and refs[node]!=sha:
                reasons.append('referencia-partilhada-divergente:'+node)
            refs[node]=sha
    return sorted(set(reasons)),refs


def _current_projection(source,version):
    # Mesmo WHERE do motor 4F, com transporte N-Triples em vez de JSON SPARQL.
    # Não altera o motor histórico nem os termos RDF usados no hash.
    construct=getattr(source,'construct_triples',None)
    if not callable(construct): return a.m.project(source,version)
    query=a.m.snapshot_query(version).replace('SELECT DISTINCT ?s ?p ?o WHERE {','CONSTRUCT { ?s ?p ?o } WHERE {',1)
    graph=Graph()
    # O transporte operacional exige que o texto comece por CONSTRUCT.
    query=query[query.index('CONSTRUCT'):]
    # Expandir o prefixo do motor antes do envio (o WHERE é fixo e interno).
    query=re.sub(r'\bads:([A-Za-z][A-Za-z0-9_]*)',lambda m:a.ADS[m.group(1)].n3(),query)
    for triple in construct(query): graph.add(triple)
    return graph


def _source_proof(source,items,progress=None):
    """Verify same archived root and frozen versions, then match every package
    projection to the current trusted source. Exclusive references are thereby
    checked too, without requiring identical sets of rooms in both variants.
    No cross-query snapshot isolation: source must remain quiescent.
    """
    roots=[]; proofs={}; reasons=[]
    comparison=FrozenComparison(source)
    for item in items:
        v=a.m.version_iri(item.proveniencia['referencia']['versao']); key=str(v)
        try:
            if progress: progress(f'A confirmar a origem de {key}.')
            parent,h=root(source,v); base=comparison.base(parent)
            if not base.elegivel or h!=base.horario or {m.ocorrencia for m in base.membros}!=item.ocorrencias:
                raise ValueError('Origem ou ocorrências incompatíveis.')
            if item.proveniencia['ambito']['semestres_aulas']!=[str(base.semestre)] or item.proveniencia['ambito']['horario_versao']!=[str(h)]:
                raise ValueError('Âmbito da avaliação diferente da origem.')
            if progress: progress(f'A confirmar o conteúdo submetido de {key}.')
            frozen=Avaliacoes(None,source)._immutable(v,compare_version=comparison.hashes)
            info=meta(source,v,{'autor':prop('criadaPor','criouVersao'),'estado':prop('estadoVersao')})
            author=str(single(info['autor'],'Autor')) if v!=parent else None
            status=str(single(info['estado'],'Estado')).split('#estado-')[-1]
            if progress: progress(f'A verificar a projeção atual de {key}.')
            projection=_current_projection(source,v)
            actual=graph_hash(projection)
            del projection; gc.collect()
            if actual!=item.proveniencia['referencia']['projecao_sha256']:
                raise ValueError('Projeção atual diverge da avaliação.')
            roots.append(str(parent))
            proofs[key]={'origem':str(parent),'horario':str(h),'semestre':str(base.semestre),
                         'ano_letivo':base.codigo_ano,'autor':author,'estado_versao':status,'sha256_identidades_origem':base.sha256,
                         'sha256_projecao_confirmada':actual,'sha256_conteudo_submetido':frozen[1] if frozen else None}
        except (ValueError,NaoAutorizado) as exc:
            reasons.append('versao-incompativel:'+key+':'+str(exc))
    if len(set(roots))>1: reasons.append('origens-diferentes')
    if len({x['sha256_identidades_origem'] for x in proofs.values()})>1: reasons.append('identidades-origem-divergentes')
    return proofs,reasons


def _report(items,policy,proofs,reasons,refs):
    """Internal calculation on verified Indicadores, not a client JSON API."""
    items=sorted(items,key=lambda x:(x.proveniencia['referencia']['versao'],x.proveniencia['execucao']))
    cfg=policy['configuracao']; versions={x.proveniencia['referencia']['versao']:x for x in items}
    records={v:{'proveniencia':dict(x.proveniencia),'viabilidade':_viabilidade(x),
                'indicadores_individuais':x.resumo()['criterios'],
                'sha256_referencias_observadas':a.digest(dict(x.referencias))} for v,x in sorted(versions.items())}
    result={'esquema':SCHEMA,'politica':policy,'comparavel':False,'modo_resultado':'recusada',
            'motivos':sorted(set(reasons)),'avaliacoes':[dict(x.proveniencia) for x in items],'propostas':records,'confirmacao_fonte':proofs,
            'referencias_observadas_uniao':len(refs),'sha256_referencias_observadas_uniao':None if any(r.startswith('referencia-partilhada-divergente:') for r in reasons) else a.digest(refs),
            'criterios':{},'classificacao':[],'decisao_publicacao':'manual-independente'}
    if reasons: return result
    totals={v:Fraction(0) for v in versions}; partial=False
    for key,weight in sorted(cfg['pesos'].items()):
        if not weight: continue
        metrics={v:x.metricas[key] for v,x in versions.items()}
        if any(m is not None and set(m.estados)!=versions[v].ocorrencias for v,m in metrics.items()):
            raise ValueError('Métrica fora da população verificada.')
        c=p.cobertura_comum(key,metrics,cfg)
        partial|=c.parcial
        detail={'peso':weight,'comparavel':c.comparavel,'motivos':list(c.motivos),'elegiveis':len(c.elegiveis),
                'comuns':len(c.comuns),'nao_aplicaveis':len(c.nao_aplicaveis),'excluidas':len(c.excluidas),
                'sha256_ocorrencias_comuns':_hash_ids(c.comuns),'ocorrencias_excluidas':sorted(map(str,c.excluidas)),
                'cobertura_comum':i.serial(c.cobertura),'por_versao':{}}
        for v,d in sorted(c.por_versao.items()):
            detail['por_versao'][v]=i.serial(dict(d))
            detail['por_versao'][v]['ocorrencias_em_violacao_excluidas']=sorted(map(str,metrics[v].conjunto(q.V)&c.excluidas))
            if c.comparavel: totals[v]+=weight*d['pontuacao_comum']
        result['criterios'][key]=detail
        result['motivos'].extend(key+':'+reason for reason in c.motivos)
    if result['motivos']: return result
    scores={v:val/sum(cfg['pesos'].values()) for v,val in totals.items()}
    previous=None; place=0
    for index,(v,score) in enumerate(sorted(scores.items(),key=lambda x:(-x[1],x[0])),1):
        if score!=previous: place=index
        result['classificacao'].append({'posicao':place,'versao':v,'execucao':versions[v].proveniencia['execucao'],
                                        'pontuacao':i.serial(score),'viabilidade':records[v]['viabilidade']['estado']})
        previous=score
    result['comparavel']=True; result['modo_resultado']='parcial' if partial else 'integral'
    return result


def comparar_pacotes(source,pacotes,*,historico,revisao,progress=None):
    """Trusted local paths only. Require a verified publication for every package.
    Returns a refusal report for incompatible evaluations; corrupt packages raise.
    """
    rows=p.validate_history(historico)
    if type(revisao) is not int or not 1<=revisao<=len(rows): raise ValueError('Revisão da política inexistente.')
    paths=[Path(x).resolve() for x in pacotes]
    if not 2<=len(paths)<=MAX_PROPOSTAS or len(set(paths))!=len(paths): raise ValueError('Selecionar 2 a 10 pacotes distintos.')
    reader=ReadOnly(source)
    items=[]
    for index,path in enumerate(paths,1):
        if progress: progress(f'Pacote {index}/{len(paths)}: {path.name}.')
        items.append(i.calcular(path,client=reader,progress=progress))
    items.sort(key=lambda x:(x.proveniencia['referencia']['versao'],x.proveniencia['execucao']))
    reasons,refs=_metadata_reasons(items)
    proofs={}
    if not reasons:
        if progress: progress('A confirmar origem, submissão e projeções atuais na fonte de referência.')
        proofs,failures=_source_proof(reader,items,progress=progress); reasons.extend(failures)
    if progress: progress('A calcular a classificação e a cobertura comum.')
    return _report(items,rows[revisao-1],proofs,reasons,refs)


def guardar_relatorio(path,report):
    """Registo local exclusivo, sem alterações no Fuseki. Hash não é assinatura."""
    if not isinstance(report,dict) or report.get('esquema')!=SCHEMA: raise ValueError('Relatório inválido.')
    path=Path(path); record={'relatorio':report,'sha256':a.digest(report)}
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as out: out.write(a.canonical(record)+'\n')
    return record['sha256']


def ler_relatorio(path):
    value=a.read_json(path)
    if not isinstance(value,dict) or set(value)!={'relatorio','sha256'} or value['sha256']!=a.digest(value['relatorio']) or not isinstance(value['relatorio'],dict) or value['relatorio'].get('esquema')!=SCHEMA:
        raise ValueError('Registo de comparação inválido.')
    return value['relatorio']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pacote',action='append',type=Path,required=True)
    parser.add_argument('--politicas',type=Path,default=p.DEFAULT_ROOT)
    parser.add_argument('--revisao',type=int,required=True)
    parser.add_argument('--saida',type=Path)
    args=parser.parse_args()
    try:
        if args.saida:
            if args.saida.exists(): raise ValueError('Relatório já existe; não sobrescrever.')
            if any(args.saida.resolve().is_relative_to(root.resolve()) for root in [*args.pacote,args.politicas]):
                raise ValueError('O relatório deve ficar fora dos pacotes e do histórico de políticas.')
        report=comparar_pacotes(i.LeituraPublicacoes(),args.pacote,historico=p.history(args.politicas),revisao=args.revisao,progress=lambda s:print(s,file=sys.stderr,flush=True))
        if args.saida: guardar_relatorio(args.saida,report)
        print(json.dumps(report,ensure_ascii=False,indent=2))
    except (OSError,ValueError,TypeError,KeyError,FusekiError) as exc: parser.exit(1,f'Comparação recusada: {exc}\n')


if __name__=='__main__': main()
