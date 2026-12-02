"""Exemplo transversal de identidade, capacidade, variantes e pedidos."""
from decimal import Decimal

from rdflib import Literal, RDF, XSD

if __package__:
    from .cenarios_avaliacao import execution, fields, individual, policy, result, rule_revision
    from .cenarios_pedidos import create_timetable, moment, request_event
    from .modelo_ontologia import BASE as ADS, RULE, make
    from .validar_capacidade import validate_graph
    from .validar_integridade_pedidos import ANALISE, APLICADO, APROVADO, CONFORME, PENDENTE
    from .versoes_horarios import PROPOSTA, representation_iri
else:
    from cenarios_avaliacao import execution, fields, individual, policy, result, rule_revision
    from cenarios_pedidos import create_timetable, moment, request_event
    from modelo_ontologia import BASE as ADS, RULE, make
    from validar_capacidade import validate_graph
    from validar_integridade_pedidos import ANALISE, APLICADO, APROVADO, CONFORME, PENDENTE
    from versoes_horarios import PROPOSTA, representation_iri


def add_integrated_scenario(graph):
    rooms, versions, lessons, occurrence = create_timetable(graph)
    v1, v2, v3 = versions
    a101, b202, c303 = rooms
    graph.set((v2, ADS.tipoVersao, PROPOSTA))
    requester = make(graph, 'Pessoa', 'demo-integrado-proponente')
    responsible = make(graph, 'ResponsavelHorario', 'demo-integrado-responsavel')
    fields(graph, v2, criadaPor=requester)
    graph.set((a101, ADS.capacidadeNormal, Literal(15)))
    untouched = fields(graph, make(graph, 'OcorrenciaAula', 'demo-integrado-o002'), identificadorOcorrencia='O002')
    unaffected = []
    for version, template in zip(versions, lessons, strict=True):
        lesson = representation_iri(untouched, version)
        graph.add((lesson, RDF.type, ADS.Aula))
        fields(graph, lesson, representaOcorrencia=untouched, pertenceAVersao=version,
               ocorreEm=b202, inscritosTurno=10)
        for prop in (ADS.pertenceAHorario, ADS.temTurno, ADS.temTurma, ADS.emSemestre, ADS.dataAula):
            graph.add((lesson, prop, graph.value(template, prop, any=False)))
        fields(graph, lesson, horaInicio=Literal('14:00:00', datatype=XSD.time),
               horaFim=Literal('16:00:00', datatype=XSD.time))
        unaffected.append(lesson)

    reference = individual(graph, 'RevisaoDadosReferencia', 'integrado', identificadorRevisaoReferencia='demo-integrado-ref',
                           referenciaDados='Capacidades e ocupação fictícias para a validação integrada.')
    rule = rule_revision(graph, 'integrado-capacidade', RULE, 1)
    configuration = policy(graph, 'integrada', (rule,), (1, 1))
    rows = {row['id_aula']: row for row in validate_graph(graph)}
    runs, assessments = [], []
    for index, (version, lesson, room) in enumerate(zip(versions, lessons, rooms, strict=True), 1):
        run = execution(graph, f'integrada-v{index}', version, configuration, reference, 1,
                        occurrences=(occurrence, untouched))
        graph.set((run, ADS.dataExecucao, moment(9)))
        row = rows[str(lesson)]
        observed, limit = row['inscritos'], row['capacidade_normal']
        values = {'valorObservadoResultado': Decimal(observed), 'limiteEsperadoResultado': Decimal(limit),
                  'unidadeResultado': 'estudantes'}
        status = {'Conforme': 'conforme', 'Violação': 'violacao'}[row['resultado']]
        if status == 'violacao':
            values['registaViolacao'] = individual(
                graph, 'ViolacaoCapacidade', f'integrada-v{index}', violaRegra=RULE, violacaoDaAula=lesson,
                violacaoNaSala=room, inscritosObservados=observed, capacidadeObservada=limit, excesso=row['excesso'])
        assessment = result(graph, f'integrada-v{index}', run, rule, status,
                            'Resultado da auditoria SPARQL do cenário integrado.', lesson, room, **values)
        runs.append(run)
        assessments.append(assessment)

    request = fields(graph, make(graph, 'PedidoMudancaSala', 'demo-integrado'), identificadorPedido='DEMO-INTEGRADO',
                     solicitadaPor=requester, afetaAula=lessons[0], ocorrenciaDoPedido=occurrence, referenteAVersao=v1,
                     salaOriginalPedido=a101, salaPretendida=b202, motivoPedido='Ruído exterior no cenário fictício.',
                     dataPedido=moment(8), estadoMudancaSala=APLICADO, decididoPor=responsible, dataDecisao=moment(11),
                     decisaoMudancaSala=ADS['decisao-pedido-aprovar'], justificacaoDecisao='C303 satisfaz as verificações.',
                     salaAprovadaPedido=c303, versaoBaseAplicacao=v2, versaoResultante=v3, dataAplicacaoPedido=moment(14))
    for index, (author, when, previous, current) in enumerate((
        (requester, 8, None, PENDENTE), (responsible, 9, PENDENTE, ANALISE),
        (responsible, 11, ANALISE, APROVADO), (responsible, 14, APROVADO, APLICADO),
    ), 1):
        request_event(graph, request, 'integrado', index, author, when, previous, current, 'Cenário integrado.')
    for key, when in (('decisao', 10), ('aplicacao', 13)):
        analysis = fields(graph, make(graph, 'AnalisePedido', f'demo-integrado-{key}'), analiseDoPedido=request,
                          responsavelAnalisePedido=responsible, dataAnalisePedido=moment(when),
                          versaoAnalisadaPedido=v2, revisaoReferenciaAnalise=reference,
                          execucaoImpactoBase=runs[1], execucaoImpactoVariante=runs[2],
                          estadoImpactoPedido=ADS['validacao-indeterminado'])
        alt = fields(graph, make(graph, 'AlternativaSala', f'demo-integrado-{key}-c303'), alternativaDaAnalise=analysis,
                     salaAlternativa=c303, disponibilidadeAlternativa=CONFORME, capacidadeAlternativa=CONFORME,
                     adequacaoAlternativa=CONFORME, resultadoDaAlternativa=assessments[2])
        fields(graph, make(graph, 'AlternativaSala', f'demo-integrado-{key}-a101'), alternativaDaAnalise=analysis,
               salaAlternativa=a101, disponibilidadeAlternativa=ADS['validacao-indeterminado'],
               capacidadeAlternativa=ADS['validacao-violacao'], adequacaoAlternativa=CONFORME)
        fields(graph, analysis, alternativaRecomendada=alt)
        fields(graph, request, **{f'analiseDa{key.capitalize()}': analysis})
    return {'request': request, 'versions': versions, 'lessons': lessons, 'unaffected': unaffected,
            'reference': reference, 'runs': runs, 'results': assessments, 'occurrence': occurrence}
