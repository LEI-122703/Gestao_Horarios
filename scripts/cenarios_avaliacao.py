"""Cenários da Fase 1D, independentes das exportações de produção."""
from decimal import Decimal

from rdflib import Literal, RDF, XSD
from rdflib.term import Identifier

if __package__:
    from .gerar_ontologia import add_controlled_scenarios
    from .modelo_ontologia import BASE as ADS, RULE, make
    from .versoes_horarios import add_version_scenarios
else:
    from gerar_ontologia import add_controlled_scenarios
    from modelo_ontologia import BASE as ADS, RULE, make
    from versoes_horarios import add_version_scenarios


DURATION = ADS['regra-duracao-consecutiva']
ROOM_CONFLICT = ADS['regra-conflito-sala']
OVERLOADED = ADS['criterio-aulas-sobrelotadas']
ROOMLESS = ADS['criterio-aulas-sem-sala']


def fields(graph, subject, **values):
    for prop, value in values.items():
        graph.add((subject, ADS[prop], value if isinstance(value, Identifier) else Literal(value)))
    return subject


def individual(graph, cls, key, **values):
    return fields(graph, make(graph, cls, 'demo-1d-' + key), **values)


def rule_revision(graph, key, rule, revision, **values):
    return individual(graph, 'ConfiguracaoRegra', key, configuracaoDaRegra=rule,
                      revisaoRegra=Literal(revision, datatype=XSD.positiveInteger), regraAtiva=True,
                      naturezaRestricao=ADS['natureza-obrigatoria'], **values)


def policy(graph, key, rule_configs, weights):
    config = individual(graph, 'ConfiguracaoAvaliacao', key, identificadorConfiguracaoAvaliacao=key,
                        revisaoConfiguracaoAvaliacao=Literal(1, datatype=XSD.positiveInteger),
                        normalizacaoAvaliacao='pontuações na escala de 0 a 100',
                        politicaIndeterminados='comparação apenas com cobertura integral')
    for revision in rule_configs:
        fields(graph, config, configuracaoQualidadeAplicaRegra=revision)
    for index, (criterion, weight) in enumerate(zip((OVERLOADED, ROOMLESS), weights, strict=True)):
        individual(graph, 'PesoCriterio', f'{key}-{index}', pesoDaConfiguracao=config,
                   criterioDoPeso=criterion, valorPeso=Decimal(weight))
    return config


def execution(graph, key, version, config, reference, day, *, occurrences=()):
    run = individual(graph, 'ExecucaoAvaliacao', key, execucaoDaVersao=version,
                     identificadorExecucao=key, usaConfiguracaoAvaliacao=config,
                     usaRevisaoReferencia=reference, ambitoElegivelCompleto=bool(occurrences),
                     dataExecucao=Literal(f'2030-10-{day:02d}T12:00:00Z', datatype=XSD.dateTime),
                     versaoMecanismoAvaliacao='cenarios-1d')
    for revision in graph.objects(config, ADS.configuracaoQualidadeAplicaRegra):
        fields(graph, run, usaConfiguracaoRegra=revision)
    for occurrence in occurrences:
        fields(graph, run, ocorrenciaElegivel=occurrence)
    return run


def result(graph, key, run, revision, status, reason, *entities, **values):
    node = individual(graph, 'ResultadoValidacao', key, resultadoDaExecucao=run,
                      resultadoDaConfiguracaoRegra=revision, identificadorAmbito=key,
                      estadoResultado=ADS[f'validacao-{status}'], justificacaoResultado=reason, **values)
    for entity in entities:
        fields(graph, node, entidadeAvaliada=entity)
    return node


def metric(graph, key, run, version, criterion, eligible, evaluated, **values):
    counts = dict(elegiveisAvaliacao=eligible, avaliadosAvaliacao=evaluated,
                  indeterminadosAvaliacao=eligible - evaluated)
    for name in ('conformesAvaliacao', 'emViolacaoAvaliacao'):
        if name in values:
            counts[name] = values.pop(name)
    counts = {name: Literal(value, datatype=XSD.nonNegativeInteger) for name, value in counts.items()}
    if eligible:
        values['coberturaAvaliacao'] = (Decimal(100 * evaluated) / eligible).quantize(Decimal('0.0000000001'))
    return individual(graph, 'AvaliacaoQualidade', key, avaliacaoDaExecucao=run, avaliacaoDaVersao=version,
                      usaCriterio=criterion, unidadeAvaliacao='%',
                      estadoAvaliacaoQualidade=ADS['metrica-calculada' if evaluated else 'metrica-sem-dados'],
                      **counts, **values)


def add_assessment_scenarios(graph):
    add_controlled_scenarios(graph)
    add_version_scenarios(graph)
    capacity_version = ADS['versaohorario-demo-capacidade']
    first = rule_revision(graph, 'duracao-180', DURATION, 1,
                          duracaoMaximaMinutos=Literal(180, datatype=XSD.positiveInteger))
    second = rule_revision(graph, 'duracao-240', DURATION, 2, revisaoAnteriorRegra=first,
                           duracaoMaximaMinutos=Literal(240, datatype=XSD.positiveInteger))
    capacity = rule_revision(graph, 'capacidade', RULE, 1, gravidadeConfiguracaoRegra='Alta (demonstração)')
    conflict = rule_revision(graph, 'conflito', ROOM_CONFLICT, 1)
    initial = policy(graph, 'prioridade-capacidade', (capacity, first, conflict), (3, 1))
    alternative = policy(graph, 'prioridade-atribuicao', (capacity, second, conflict), (1, 3))
    reference_30 = individual(graph, 'RevisaoDadosReferencia', 'ref-30',
                              identificadorRevisaoReferencia='demo-ref-30',
                              referenciaDados='Cenário sintético com capacidade de 30 lugares')
    reference_50 = individual(graph, 'RevisaoDadosReferencia', 'ref-50',
                              identificadorRevisaoReferencia='demo-ref-50',
                              referenciaDados='Cenário sintético revisto com capacidade de 50 lugares')
    run = execution(graph, 'inicial', capacity_version, initial, reference_30, 1)
    later_run = execution(graph, 'posterior', capacity_version, alternative, reference_50, 2)

    for revision, evaluation, threshold in ((first, run, 180), (second, later_run, 240)):
        result(graph, f'duracao-{threshold}', evaluation, revision, 'indeterminado',
               'A demonstração conhece o limite e aguarda a definição de consecutividade.',
               capacity_version, limiteEsperadoResultado=Decimal(threshold), unidadeResultado='min')

    for key, observed, limit, state in (
        ('valida', 20, 30, 'conforme'), ('limite', 30, 30, 'conforme'),
        ('sobrelotada', 45, 30, 'violacao'), ('sem-capacidade', 40, None, 'indeterminado'),
    ):
        aula = ADS[f'aula-demo-{key}']
        evidence = {'valorObservadoResultado': Decimal(observed), 'unidadeResultado': 'estudantes'}
        if limit is not None:
            evidence['limiteEsperadoResultado'] = Decimal(limit)
        room = graph.value(aula, ADS.ocorreEm)
        if state == 'violacao':
            evidence['registaViolacao'] = individual(
                graph, 'ViolacaoCapacidade', 'historica', violaRegra=RULE, violacaoDaAula=aula, violacaoNaSala=room,
                inscritosObservados=45, capacidadeObservada=30, excesso=15,
                descricaoViolacao='45 inscritos excedem a capacidade histórica de 30 lugares.')
        result(graph, f'capacidade-{key}', run, capacity, state,
               'Comparação sintética de inscritos e lugares.' if limit is not None else 'Capacidade indisponível.',
               aula, room, **evidence)

    lesson = ADS['aula-demo-sobrelotada']
    room = graph.value(lesson, ADS.ocorreEm)
    graph.set((room, ADS.capacidadeNormal, Literal(50)))
    result(graph, 'capacidade-posterior', later_run, capacity, 'conforme',
           'A revisão posterior indica 50 lugares para os mesmos 45 inscritos.', lesson, room,
           valorObservadoResultado=Decimal(45), limiteEsperadoResultado=Decimal(50), unidadeResultado='estudantes')

    left, right = (ADS[f'aula-demo-{key}'] for key in ('valida', 'limite'))
    occupied = graph.value(left, ADS.ocorreEm)
    graph.set((right, ADS.ocorreEm, occupied))
    for aula in (left, right):
        fields(graph, aula, dataAula=Literal('2030-10-01', datatype=XSD.date),
               horaInicio=Literal('10:00:00', datatype=XSD.time), horaFim=Literal('12:00:00', datatype=XSD.time))
    overlap = individual(graph, 'Violacao', 'sobreposicao', violaRegra=ROOM_CONFLICT,
                         violacaoDaAula=left, violacaoNaSala=occupied,
                         descricaoViolacao='Duas aulas incompatíveis ocupam a mesma sala das 10h às 12h.')
    fields(graph, overlap, violacaoDaAula=right)
    result(graph, 'sobreposicao', run, conflict, 'violacao', 'Sobreposição declarada no exemplo sintético.',
           left, right, occupied, registaViolacao=overlap)
    result(graph, 'conflito-nao-aplicavel', run, conflict, 'nao-aplicavel',
           'O exemplo declara esta atividade fora do âmbito de ocupação física.', ADS['aula-demo-sem-sala'])

    partial = metric(graph, 'cobertura', run, capacity_version, OVERLOADED, 100, 90,
                     conformesAvaliacao=80, emViolacaoAvaliacao=10,
                     valorAvaliacao=Decimal(10) * 100 / 90, pontuacaoNormalizada=Decimal(80) * 100 / 90)
    no_data = metric(graph, 'sem-dados', later_run, capacity_version, ROOMLESS, 10, 0)
    return {'first': first, 'second': second, 'capacity': capacity, 'run': run, 'later': later_run,
            'initial': initial, 'alternative': alternative, 'reference': reference_30,
            'partial': partial, 'no_data': no_data, 'capacity_version': capacity_version}


def corrupt_assessment_scenarios(graph, nodes):
    """Cria uma cópia deliberadamente inválida para testar diagnósticos concretos."""
    first, second = nodes['first'], nodes['second']
    graph.remove((first, ADS.revisaoRegra, None))
    graph.add((first, ADS.configuracaoDaRegra, RULE))
    graph.set((second, ADS.duracaoMaximaMinutos, Literal(-5)))
    rule_revision(graph, 'repetida', DURATION, 2, duracaoMaximaMinutos=Literal(180))
    for weight in graph.subjects(ADS.pesoDaConfiguracao, nodes['alternative']):
        graph.set((weight, ADS.valorPeso, Literal(Decimal(-1))))
    individual(graph, 'PesoCriterio', 'repetido', pesoDaConfiguracao=nodes['alternative'],
               criterioDoPeso=ROOMLESS, valorPeso=Decimal(0))
    individual(graph, 'PesoCriterio', 'sem-criterio', pesoDaConfiguracao=nodes['alternative'],
               criterioDoPeso=ADS['criterio-inexistente'], valorPeso=Decimal(0))

    original = ADS['resultadovalidacao-demo-1d-capacidade-valida']
    duplicate = make(graph, 'ResultadoValidacao', 'demo-1d-duplicado')
    for predicate, value in list(graph.predicate_objects(original)):
        graph.add((duplicate, predicate, value))
    orphan = ADS['resultadovalidacao-demo-1d-conflito-nao-aplicavel']
    graph.remove((orphan, ADS.resultadoDaExecucao, None))
    duration = ADS['resultadovalidacao-demo-1d-duracao-240']
    graph.set((duration, ADS.resultadoDaExecucao, nodes['run']))
    graph.set((nodes['partial'], ADS.avaliacaoDaVersao, ADS['versaohorario-demo-v001']))
    graph.set((nodes['partial'], ADS.coberturaAvaliacao, Literal(Decimal(101))))
    graph.set((nodes['partial'], ADS.conformesAvaliacao, Literal(60)))
    graph.set((nodes['partial'], ADS.pontuacaoNormalizada, Literal(Decimal(120))))
    graph.set((nodes['no_data'], ADS.indeterminadosAvaliacao, Literal(-1)))
    graph.set((nodes['no_data'], ADS.valorAvaliacao, Literal(Decimal(0))))
    graph.set((nodes['no_data'], ADS.pontuacaoNormalizada, Literal(Decimal(100))))
