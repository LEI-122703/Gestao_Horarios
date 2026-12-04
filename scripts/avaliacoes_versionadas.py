"""4F.1: configurações locais versionadas e exportação RDF de avaliações, sem UPDATE."""
import argparse
import hashlib
import gc
import json
import re
import rdflib
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from rdflib import BNode, DCTERMS, Graph, Literal, RDF, URIRef, XSD

if __package__:
    from . import motor_regras as m
    from .modelo_ontologia import load_model
    from .validar_integridade_avaliacoes import validate_evaluations
else:
    import motor_regras as m
    from modelo_ontologia import load_model
    from validar_integridade_avaliacoes import validate_evaluations

ADS = m.ADS
MECHANISM = 'motor-regras-4f1'
STATES = dict(zip(m.STATES, ('conforme','violacao','indeterminado','nao-aplicavel')))


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()


def read_json(path):
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj: raise ValueError(f'Chave JSON repetida: {k}')
            obj[k] = v
        return obj
    return json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=unique)


def validate_config(config):
    if not isinstance(config, dict) or set(config) != {'regras','limite_duracao','equivalencias','mancha'}:
        raise ValueError('Estrutura de configuração inválida.')
    rules = config['regras']
    if not isinstance(rules, dict) or not rules or any(k not in m.RULES or v not in ('obrigatoria','preferencial') for k,v in rules.items()):
        raise ValueError('Regras ou naturezas inválidas.')
    m.duration_limit(config['limite_duracao'])
    eq = config['equivalencias']
    if not isinstance(eq, dict) or any(not k.strip() or not isinstance(v,list) or not v or any(not isinstance(x,str) or not x.strip() for x in v) or len(set(v))!=len(v) for k,v in eq.items()):
        raise ValueError('Equivalências inválidas.')
    if eq and 'R05' not in rules: raise ValueError('Equivalências requerem R05 ativa.')
    if config['mancha'] is not None:
        if 'R09' not in rules: raise ValueError('Mancha requer R09 ativa.')
        m.load_window(config['mancha'])
    return config


def history(root):
    root = Path(root)
    files = sorted(root.glob('revisao-*.json'))
    for i,path in enumerate(files,1):
        if path.name != f'revisao-{i:06d}.json': raise ValueError('Histórico com lacuna.')
    return validate_history([read_json(path) for path in files])


def validate_history(entries):
    if not isinstance(entries,list): raise ValueError('Histórico inválido.')
    rows = []
    for i,row in enumerate(entries,1):
        if not isinstance(row,dict) or set(row) != {'revisao','anterior_sha256','configuracao','sha256'}:
            raise ValueError('Histórico com formato inválido.')
        content = {k:v for k,v in row.items() if k != 'sha256'}
        if type(row['revisao']) is not int or row['revisao'] != i or row['anterior_sha256'] != (rows[-1]['sha256'] if rows else None) or row['sha256'] != digest(content):
            raise ValueError('Cadeia de revisões inválida.')
        validate_config(row['configuracao'])
        rows.append(row)
    return rows


def register(root, config):
    validate_config(config)
    root = Path(root); root.mkdir(parents=True,exist_ok=True)
    rows = history(root)
    if rows and rows[-1]['configuracao'] == config:
        raise ValueError('Configuração igual à última revisão; não criar revisão redundante.')
    row = {'revisao':len(rows)+1, 'anterior_sha256':rows[-1]['sha256'] if rows else None,'configuracao':config}
    row['sha256'] = digest(row)
    # Escritor local único. O modo x recusa substituir uma revisão existente.
    with (root/f"revisao-{row['revisao']:06d}.json").open('x',encoding='utf-8') as out:
        out.write(canonical(row)+'\n')
    return row


def fields(g, node, **values):
    for k,v in values.items():
        g.add((node, ADS[k], v if isinstance(v,(URIRef,Literal)) else Literal(v)))
    return node


def individual(g, cls, key, **values):
    node=ADS[key]; g.add((node,RDF.type,ADS[cls])); return fields(g,node,**values)


def positive(n): return Literal(n,datatype=XSD.positiveInteger)


def definitions(model, rows):
    """Cada revisão de política fixa uma revisão explícita de cada regra."""
    delta=Graph(); previous={}; configs={}
    rules={str(model.value(n,ADS.codigoRegra)):n for n in model.subjects(RDF.type,ADS.Regra)}
    if set(rules)!=set(m.RULES): raise ValueError('Catálogo de regras divergente do motor.')
    criteria=sorted(model.subjects(RDF.type,ADS.CriterioQualidade),key=str)
    if not criteria: raise ValueError('Catálogo de critérios ausente.')
    for row in rows:
        rev=row['revisao']; config=row['configuracao']; active=config['regras']; key=row['sha256']
        policy=individual(delta,'ConfiguracaoAvaliacao','4f-politica-'+key,
            identificadorConfiguracaoAvaliacao='ads-4f-validacao',revisaoConfiguracaoAvaliacao=positive(rev),
            normalizacaoAvaliacao='Provisória; sem pontuação nesta fase',politicaIndeterminados='Preservar indeterminações e não aplicabilidade; sem classificação global')
        delta.add((policy,DCTERMS.description,Literal(canonical(row))))
        for criterion in criteria:
            # Exigência estrutural da Fase 1D. Não se calculam métricas nem pontuações.
            individual(delta,'PesoCriterio','4f-peso-'+digest([key,str(criterion)]),pesoDaConfiguracao=policy,criterioDoPeso=criterion,valorPeso=Decimal(1))
        configs={}
        for code, rule in sorted(rules.items()):
            props={'configuracaoDaRegra':rule,'revisaoRegra':positive(rev),'regraAtiva':code in active,
                   'naturezaRestricao':ADS['natureza-'+active.get(code,'obrigatoria')]}
            if code in previous: props['revisaoAnteriorRegra']=previous[code]
            if code=='R02': props['duracaoMaximaMinutos']=positive(config['limite_duracao'])
            node=individual(delta,'ConfiguracaoRegra',f'4f-regra-{code}-{key}',**props)
            if code=='R05': delta.add((node,DCTERMS.description,Literal(canonical(config['equivalencias']))))
            if code=='R09': delta.add((node,DCTERMS.description,Literal(canonical(config['mancha']))))
            configs[code]=node
            if code in active: fields(delta,policy,configuracaoQualidadeAplicaRegra=node)
        previous=configs
    return delta, policy, configs, rules


def projection_bytes(graph):
    if any(isinstance(v,BNode) for triple in graph for v in triple):
        raise ValueError('Projeção com nós anónimos: não é possível assinar o âmbito de forma estável.')
    return b''.join(sorted(graph.serialize(format='nt',encoding='utf-8').splitlines(keepends=True)))


def build(source, version, rows, run_id, *, catalog_path=None, now=None):
    rows=validate_history(rows)
    if not rows: raise ValueError('Nenhuma revisão selecionada.')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}',run_id): raise ValueError('Identificador de execução inválido.')
    config=rows[-1]['configuracao']; active=config['regras']
    if 'R05' in active and catalog_path is None: raise ValueError('R05 ativa requer catálogo explícito.')
    if catalog_path is not None and 'R05' not in active: raise ValueError('Catálogo só é necessário com R05 ativa.')
    catalog=m.load_catalog(catalog_path,config['equivalencias']) if catalog_path is not None else None
    window=m.load_window(config['mancha']) if config['mancha'] is not None else None
    version=m.version_iri(version)
    if window is not None and window.versao!=version: raise ValueError('Mancha de outra versão.')
    projection=m.project(source,version)
    snapshot=m.load_snapshot(projection,version)
    if not snapshot.aulas: raise ValueError('Versão sem aulas; não publicar avaliação vazia.')
    nt=projection_bytes(projection)
    model=load_model(); delta,policy,configs,rules=definitions(model,rows)
    provenance={'versao':str(version),'projecao_sha256':hashlib.sha256(nt).hexdigest(),
        'catalogo_sha256':catalog.sha256 if catalog else None}
    reference_key=digest(provenance)
    reference=individual(delta,'RevisaoDadosReferencia','4f-referencia-'+reference_key,
        identificadorRevisaoReferencia=reference_key,referenciaDados=canonical(provenance))
    stamp=Literal(now or datetime.now(timezone.utc),datatype=XSD.dateTime)
    run=individual(delta,'ExecucaoAvaliacao','4f-execucao-'+run_id,identificadorExecucao='4f-'+run_id,
        execucaoDaVersao=version,usaConfiguracaoAvaliacao=policy,usaRevisaoReferencia=reference,
        dataExecucao=stamp,
        versaoMecanismoAvaliacao=MECHANISM,ambitoElegivelCompleto=True)
    for code in active: fields(delta,run,usaConfiguracaoRegra=configs[code])
    for aula in snapshot.aulas: fields(delta,run,ocorrenciaElegivel=aula.ocorrencia)
    results=m.evaluate(snapshot,sorted(active),duration_minutes=config['limite_duracao'],catalog=catalog,window=window)
    summary=m.summarize(snapshot,results)
    for code, items in results.items():
        scopes=set()
        for r in items:
            data=r.as_dict()
            # O âmbito inclui evidência de agrupamento: duas turmas podem ter o mesmo conjunto de aulas.
            scope=digest({'aulas':sorted(data['aulas']),'evidencia':data['evidencia']})
            if scope in scopes: raise ValueError('Âmbito duplicado na execução.')
            scopes.add(scope)
            key=digest([run_id,code,scope])
            props={'resultadoDaExecucao':run,'resultadoDaConfiguracaoRegra':configs[code],
                'identificadorAmbito':scope,'estadoResultado':ADS['validacao-'+STATES[r.estado]],
                'justificacaoResultado':r.motivo,'referenciaEvidencia':canonical(data)}
            if code=='R02' and 'duracao_segundos' in r.evidencia:
                props.update(valorObservadoResultado=Decimal(str(r.evidencia['duracao_segundos'])),limiteEsperadoResultado=Decimal(config['limite_duracao']*60),unidadeResultado='s')
            if code=='R01' and r.evidencia['inscritos'] is not None and r.evidencia['capacidade_normal'] is not None:
                props.update(valorObservadoResultado=Decimal(r.evidencia['inscritos']),limiteEsperadoResultado=Decimal(r.evidencia['capacidade_normal']),unidadeResultado='estudantes')
            result=individual(delta,'ResultadoValidacao','4f-resultado-'+key,**props)
            for aula in r.aulas: fields(delta,result,entidadeAvaliada=aula)
            if r.estado=='Violação':
                vp={'violaRegra':rules[code],'descricaoViolacao':r.motivo}
                cls='Violacao'
                if code=='R01':
                    cls='ViolacaoCapacidade'; vp.update(violacaoNaSala=URIRef(r.evidencia['sala']),inscritosObservados=r.evidencia['inscritos'],capacidadeObservada=r.evidencia['capacidade_normal'],excesso=r.evidencia['excesso'])
                violation=individual(delta,cls,'4f-violacao-'+key,**vp)
                for aula in r.aulas: fields(delta,violation,violacaoDaAula=aula)
                fields(delta,result,registaViolacao=violation)
    # Validar com o modelo e a projeção da mesma leitura, não reconsultar dados mutáveis.
    for triple in projection: model.add(triple)
    for triple in delta: model.add(triple)
    issues=validate_evaluations(model)
    if issues: raise ValueError(f'{len(issues)} diagnósticos RDF; primeiros: {issues[:5]}')
    manifest={'execucao':str(run),'data_execucao':str(stamp),'revisao':rows[-1]['revisao'],'configuracao_sha256':rows[-1]['sha256'],
              'referencia':provenance,'mecanismo':MECHANISM,'motor_sha256':hashlib.sha256(Path(m.__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
              'produtor_sha256':hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
              'modelo_sha256':hashlib.sha256((m.ROOT/'ontology/modelo.owl').read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
              'triplos_avaliacao':len(delta),'diagnosticos':0,'resumo':summary}
    return delta, nt, manifest


def export(source, version, rows, run_id, root, *, catalog_path=None):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}',run_id): raise ValueError('Identificador de execução inválido.')
    dest=Path(root)/run_id
    if dest.exists(): raise ValueError('Execução já existe; não sobrescrever.')
    delta, nt, manifest=build(source,version,rows,run_id,catalog_path=catalog_path)
    dest.mkdir(parents=True,exist_ok=False)
    (dest/'projecao.nt').write_bytes(nt)
    (dest/'revisoes.json').write_text(canonical(rows)+'\n',encoding='utf-8')
    if catalog_path is not None:
        raw=Path(catalog_path).read_bytes()
        if hashlib.sha256(raw.replace(b'\r\n',b'\n')).hexdigest()!=manifest['referencia']['catalogo_sha256']:
            raise ValueError('Catálogo alterado durante a execução; pacote incompleto, não publicar.')
        (dest/'catalogo.csv').write_bytes(raw)
    delta.serialize(destination=str(dest/'avaliacao.nt'),format='nt',encoding='utf-8')
    manifest['ficheiros_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.iterdir()}
    # O manifesto é escrito por último. Pacotes incompletos não são publicáveis.
    with (dest/'manifesto.json').open('x',encoding='utf-8') as out: out.write(canonical(manifest)+'\n')
    return manifest


def parse_exact_nt(path):
    # RDFLib normaliza por defeito, por exemplo "030"^^xsd:integer para "30".
    # Este produtor local é executado em escritor/leitor único, sem threads.
    previous=rdflib.NORMALIZE_LITERALS
    try:
        rdflib.NORMALIZE_LITERALS=False
        return Graph().parse(path,format='nt')
    finally:
        rdflib.NORMALIZE_LITERALS=previous


def verify_package(dest, *, replay=False):
    """Verifica o pacote local, sem acesso ao servidor nem alteração de ficheiros."""
    dest=Path(dest)
    manifest=read_json(dest/'manifesto.json')
    expected={'projecao.nt','revisoes.json','avaliacao.nt'}
    if manifest['referencia']['catalogo_sha256'] is not None: expected.add('catalogo.csv')
    if set(manifest['ficheiros_sha256'])!=expected or {p.name for p in dest.iterdir()}!=expected|{'manifesto.json'}:
        raise ValueError('Pacote incompleto ou com ficheiros inesperados.')
    for name in expected:
        if hashlib.sha256((dest/name).read_bytes()).hexdigest()!=manifest['ficheiros_sha256'][name]:
            raise ValueError(f'Hash divergente: {name}')
    rows=validate_history(read_json(dest/'revisoes.json'))
    if not rows or rows[-1]['sha256']!=manifest['configuracao_sha256'] or rows[-1]['revisao']!=manifest['revisao']:
        raise ValueError('Revisão divergente do manifesto.')
    if manifest['referencia']['projecao_sha256']!=manifest['ficheiros_sha256']['projecao.nt']:
        raise ValueError('Proveniência da projeção divergente.')
    if 'catalogo.csv' in expected and hashlib.sha256((dest/'catalogo.csv').read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=manifest['referencia']['catalogo_sha256']:
        raise ValueError('Proveniência do catálogo divergente.')
    if replay:
        run=URIRef(manifest['execucao']); prefix=str(ADS)+'4f-execucao-'
        if not str(run).startswith(prefix): raise ValueError('Execução inválida.')
        when=datetime.fromisoformat(manifest['data_execucao'])
        if when.tzinfo is None: raise ValueError('Data de execução sem fuso horário.')
        source=parse_exact_nt(dest/'projecao.nt')
        new,projection,actual=build(source,manifest['referencia']['versao'],rows,str(run)[len(prefix):],
            catalog_path=dest/'catalogo.csv' if 'catalogo.csv' in expected else None,now=when)
        del source,projection
        gc.collect()
        # Delta produzido sem nós anónimos: comparar as linhas NT ordenadas,
        # preservando os termos, sem manter dois grafos RDF grandes em memória.
        new_hash=hashlib.sha256(projection_bytes(new)).hexdigest()
        del new
        gc.collect()
        h=hashlib.sha256()
        with (dest/'avaliacao.nt').open('rb') as stream:
            for line in sorted(stream): h.update(line)
        if actual!={k:v for k,v in manifest.items() if k!='ficheiros_sha256'} or h.hexdigest()!=new_hash:
            raise ValueError('A reexecução diverge do pacote original.')
    return {'execucao':manifest['execucao'],'revisao':manifest['revisao'],'hashes':'confirmados','reexecucao':'equivalente' if replay else 'não solicitada','resumo':manifest['resumo']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--historico',type=Path,default=m.ROOT/'tmp/4f/configuracoes')
    sub=parser.add_subparsers(dest='acao',required=True)
    reg=sub.add_parser('registar'); reg.add_argument('configuracao',type=Path)
    sub.add_parser('listar')
    check=sub.add_parser('verificar'); check.add_argument('pasta',type=Path); check.add_argument('--reexecutar',action='store_true')
    run=sub.add_parser('avaliar'); run.add_argument('--revisao',type=int,required=True);run.add_argument('--id',required=True)
    run.add_argument('--versao',required=True);run.add_argument('--fuseki',action='store_true');run.add_argument('--ontologia',type=Path,default=m.ROOT/'ontology/horarios.owl')
    run.add_argument('--catalogo',type=Path);run.add_argument('--saida',type=Path,default=m.ROOT/'tmp/4f/execucoes')
    args=parser.parse_args()
    try:
        if args.acao=='registar': result=register(args.historico,read_json(args.configuracao))
        elif args.acao=='listar': result=history(args.historico)
        elif args.acao=='verificar': result=verify_package(args.pasta,replay=args.reexecutar)
        else:
            rows=history(args.historico)
            if not 1<=args.revisao<=len(rows): raise ValueError('Revisão inexistente.')
            source=m.FusekiClient() if args.fuseki else Graph().parse(args.ontologia,format='xml')
            result=export(source,args.versao,rows[:args.revisao],args.id,args.saida,catalog_path=args.catalogo)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,OSError,KeyError,TypeError,m.FusekiError) as exc: parser.exit(1,f'ERRO: {exc}\n')

if __name__=='__main__': main()
