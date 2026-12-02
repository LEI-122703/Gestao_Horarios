"""Cenários fictícios dos pedidos. A importação de produção não usa este módulo."""
from rdflib import Literal, RDF, RDFS, XSD

if __package__:
    from .cenarios_avaliacao import execution, fields, individual, policy, result, rule_revision, ROOM_CONFLICT
    from .modelo_ontologia import BASE as ADS, make
    from .versoes_horarios import ARQUIVADA, EM_VIGOR, ORIGINAL, register_version, representation_iri
    from .validar_integridade_pedidos import ANALISE, APLICADO, APROVADO, CANCELADO, DECISIONS, PENDENTE, REJEITADO
else:
    from cenarios_avaliacao import execution, fields, individual, policy, result, rule_revision, ROOM_CONFLICT
    from modelo_ontologia import BASE as ADS, make
    from versoes_horarios import ARQUIVADA, EM_VIGOR, ORIGINAL, register_version, representation_iri
    from validar_integridade_pedidos import ANALISE, APLICADO, APROVADO, CANCELADO, DECISIONS, PENDENTE, REJEITADO


def moment(hour):
    return Literal(f'2030-10-01T{hour:02d}:00:00Z', datatype=XSD.dateTime)


def person(graph, cls, label):
    return make(graph, cls, 'demo-1e-' + label)


def request_event(graph, request, key, order, author, when, previous, current, observation):
    event = make(graph, 'EventoPedido', f'demo-1e-{key}-{order}')
    fields(graph, event, eventoDoPedido=request, ordemEventoPedido=Literal(order, datatype=XSD.positiveInteger),
           dataEventoPedido=moment(when), autorEventoPedido=author, novoEstadoEvento=current)
    if previous is not None:
        fields(graph, event, estadoAnteriorEvento=previous)
    graph.add((event, ADS['observacaoEventoPedido'], Literal(observation)))
    return event


def create_timetable(graph):
    key = 'demo-1e'
    year = fields(graph, make(graph, 'AnoLetivo', key), codigoAnoLetivo='2030/2031')
    term = fields(graph, make(graph, 'Semestre', key), pertenceAAnoLetivo=year, numeroSemestre=1)
    schedule = fields(graph, make(graph, 'Horario', key), referenteAAnoLetivo=year, referenteASemestre=term)
    occurrence = fields(graph, make(graph, 'OcorrenciaAula', key, 'O001'), identificadorOcorrencia='O001')
    unit = make(graph, 'UnidadeCurricular', key)
    turn = fields(graph, make(graph, 'Turno', key), eDeUnidade=unit)
    group = make(graph, 'Turma', key)
    building = make(graph, 'Edificio', key)
    rooms = [fields(graph, make(graph, 'Sala', f'{key}-{code}', code), localizadaEm=building, capacidadeNormal=30)
             for code in ('A101', 'B202', 'C303')]
    versions, lessons = [], []
    for index, room in enumerate(rooms, start=1):
        kind = ORIGINAL if index == 1 else ADS['tipo-alteracao-aprovada']
        version = register_version(graph, f'{key}-v00{index}', f'V00{index}', schedule,
                                   kind, EM_VIGOR if index == 2 else ARQUIVADA)
        if versions:
            fields(graph, version, derivaDeVersao=versions[-1])
        lesson = representation_iri(occurrence, version)
        graph.add((lesson, RDF.type, ADS.Aula))
        fields(graph, lesson, representaOcorrencia=occurrence, pertenceAVersao=version,
               pertenceAHorario=schedule, ocorreEm=room, temTurno=turn, temTurma=group, emSemestre=term,
               dataAula=Literal('2030-10-10', datatype=XSD.date), horaInicio=Literal('10:00:00', datatype=XSD.time),
               horaFim=Literal('12:00:00', datatype=XSD.time), inscritosTurno=20)
        versions.append(version)
        lessons.append(lesson)
    return rooms, versions, lessons, occurrence


def add_request_scenarios(graph):
    rooms, versions, lessons, occurrence = create_timetable(graph)
    original, prior, latest = versions
    a101, b202, c303 = rooms
    requester = person(graph, 'Pessoa', 'solicitante')
    responsible = person(graph, 'ResponsavelHorario', 'responsavel')
    reference = individual(graph, 'RevisaoDadosReferencia', 'pedidos', identificadorRevisaoReferencia='demo-pedidos',
                           referenciaDados='Revisão fictícia de ocupação e equipamentos')
    nodes = {'versions': versions, 'lessons': lessons, 'rooms': rooms, 'occurrence': occurrence}

    def request(key, state, reason, **extra):
        node = make(graph, 'PedidoMudancaSala', f'demo-1e-{key}')
        fields(graph, node, identificadorPedido=f'DEMO-1E-{key.upper()}', solicitadaPor=requester,
               afetaAula=lessons[0], ocorrenciaDoPedido=occurrence, referenteAVersao=original,
               salaOriginalPedido=a101, motivoPedido=reason, dataPedido=moment(8), estadoMudancaSala=state, **extra)
        request_event(graph, node, key, 1, requester, 8, None, PENDENTE, 'Submissão do pedido.')
        if state not in (PENDENTE, CANCELADO):
            request_event(graph, node, key, 2, responsible, 9, PENDENTE, ANALISE, 'Início da análise.')
        if state in DECISIONS:
            cancelled = state == CANCELADO
            terminal = APROVADO if state == APLICADO else state
            decider = requester if cancelled else responsible
            fields(graph, node, decididoPor=decider, dataDecisao=moment(11), decisaoMudancaSala=DECISIONS[state],
                   justificacaoDecisao='Fundamentação registada para o cenário fictício.')
            request_event(graph, node, key, 2 if cancelled else 3, decider, 11,
                          PENDENTE if cancelled else ANALISE, terminal, 'Decisão registada.')
        if state == APLICADO:
            fields(graph, node, dataAplicacaoPedido=moment(14))
            nodes[f'{key}-applied-event'] = request_event(graph, node, key, 4, responsible, 14,
                                                         APROVADO, APLICADO, 'Sala aplicada em nova versão.')
        nodes[key] = node
        return node

    def analysis(key, owner, version, hour):
        node = fields(graph, make(graph, 'AnalisePedido', f'demo-1e-{key}'), analiseDoPedido=owner,
                      versaoAnalisadaPedido=version, responsavelAnalisePedido=responsible,
                      revisaoReferenciaAnalise=reference, dataAnalisePedido=moment(hour))
        graph.add((node, RDFS.comment, Literal('Registo sintético de análise no contexto indicado.', lang='pt')))
        return node

    def alternative(key, owner, room, availability='conforme', capacity='conforme', suitability='conforme'):
        node = fields(graph, make(graph, 'AlternativaSala', f'demo-1e-{key}'), alternativaDaAnalise=owner,
                      salaAlternativa=room, disponibilidadeAlternativa=ADS[f'validacao-{availability}'],
                      capacidadeAlternativa=ADS[f'validacao-{capacity}'], adequacaoAlternativa=ADS[f'validacao-{suitability}'])
        graph.add((node, RDFS.comment, Literal('Verificações declaradas para o cenário sintético.', lang='pt')))
        return node

    request('a', PENDENTE, 'Problema de climatização.')
    b = request('b', ANALISE, 'Ruído exterior.', salaPretendida=b202)
    b_analysis = analysis('b', b, original, 10)
    b_alt = alternative('b-b202', b_analysis, b202)
    alternative('b-c303', b_analysis, c303, suitability='indeterminado')
    fields(graph, b_analysis, alternativaRecomendada=b_alt, estadoImpactoPedido=ADS['validacao-indeterminado'])
    revision = rule_revision(graph, 'pedidos-conflito', ROOM_CONFLICT, 1)
    config = policy(graph, 'pedidos', (revision,), (1, 1))
    baseline_run = execution(graph, 'pedidos-base', original, config, reference, 1, occurrences=(occurrence,))
    variant_run = execution(graph, 'pedidos-variante', prior, config, reference, 1, occurrences=(occurrence,))
    for run in (baseline_run, variant_run):
        graph.set((run, ADS.dataExecucao, moment(9)))
    fields(graph, b_analysis, execucaoImpactoBase=baseline_run, execucaoImpactoVariante=variant_run)
    evidence = result(graph, 'pedido-b-disponivel', baseline_run, revision, 'conforme',
                      'O cenário declara ocupação completa e ausência de conflito no intervalo.', b202)
    fields(graph, b_alt, resultadoDaAlternativa=evidence)
    nodes['impact'] = b_analysis
    nodes['alt'] = b_alt

    c = request('c', APLICADO, 'Equipamento inadequado.', salaAprovadaPedido=b202,
                versaoBaseAplicacao=original, versaoResultante=prior)
    c_decision = analysis('c-decisao', c, original, 10)
    alternative('c-decisao', c_decision, b202)
    c_apply = analysis('c-aplicar', c, original, 13)
    alternative('c-aplicar', c_apply, b202)
    fields(graph, c, analiseDaDecisao=c_decision, analiseDaAplicacao=c_apply)

    d = request('d', REJEITADO, 'Acessibilidade.', salaPretendida=b202)
    d_analysis = analysis('d', d, original, 10)
    alternative('d', d_analysis, b202, availability='violacao')
    fields(graph, d, analiseDaDecisao=d_analysis)
    request('e', CANCELADO, 'Obras entretanto concluídas.')

    f = request('f', APROVADO, 'Ruído exterior.', salaAprovadaPedido=c303)
    f_analysis = analysis('f', f, original, 10)
    alternative('f', f_analysis, c303)
    fields(graph, f, analiseDaDecisao=f_analysis)

    g = request('g', ANALISE, 'Capacidade insuficiente.')
    g_analysis = analysis('g', g, original, 10)
    nodes['unknown'] = alternative('g', g_analysis, c303, availability='indeterminado')

    h = request('h', APLICADO, 'Problema de climatização.', salaPretendida=b202, salaAprovadaPedido=c303,
                versaoBaseAplicacao=prior, versaoResultante=latest)
    h_previous = analysis('h-historica', h, original, 10)
    alternative('h-historica', h_previous, c303)
    h_apply = analysis('h-revalidacao', h, prior, 13)
    alternative('h-revalidacao', h_apply, c303)
    fields(graph, h, analiseDaDecisao=h_previous, analiseDaAplicacao=h_apply)
    nodes['h-recheck'] = h_apply
    nodes['h-previous'] = h_previous
    return nodes


def corrupt_request_scenarios(graph, nodes):
    graph.remove((nodes['g'], ADS.identificadorPedido, None))
    graph.set((nodes['b'], ADS.identificadorPedido, graph.value(nodes['a'], ADS.identificadorPedido)))
    graph.remove((nodes['a'], ADS.solicitadaPor, None))
    graph.remove((nodes['b'], ADS.afetaAula, None))
    graph.add((nodes['b'], ADS.referenteAVersao, nodes['versions'][1]))
    graph.set((nodes['a'], ADS.salaOriginalPedido, nodes['rooms'][1]))
    graph.set((nodes['e'], ADS.estadoMudancaSala, ADS['pedido-desconhecido']))
    graph.remove((nodes['f'], ADS.decididoPor, None))
    graph.remove((nodes['f'], ADS.salaAprovadaPedido, None))
    graph.remove((nodes['c'], ADS.decisaoMudancaSala, None))
    graph.remove((nodes['d'], ADS.justificacaoDecisao, None))
    graph.add((nodes['d'], ADS.versaoResultante, nodes['versions'][1]))
    graph.set((nodes['d'], ADS.dataDecisao, moment(7)))
    graph.set((nodes['c'], ADS.dataAplicacaoPedido, moment(10)))
    graph.set((nodes['c-applied-event'], ADS.estadoAnteriorEvento, REJEITADO))
    graph.set((nodes['lessons'][1], ADS.ocorreEm, nodes['rooms'][2]))
    graph.set((nodes['lessons'][1], ADS.horaFim, Literal('13:00:00', datatype=XSD.time)))
    graph.set((nodes['h'], ADS.analiseDaAplicacao, nodes['h-previous']))
    graph.set((nodes['impact'], ADS.execucaoImpactoVariante, graph.value(nodes['impact'], ADS.execucaoImpactoBase)))
    author = graph.value(nodes['h-applied-event'], ADS.autorEventoPedido)
    request_event(graph, nodes['h'], 'h-duplicado', 5, author, 14, APLICADO, APLICADO, 'Duplicação deliberada.')
