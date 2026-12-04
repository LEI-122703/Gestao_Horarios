from unittest import TestCase

from rdflib import Literal, OWL, RDF, RDFS, XSD

from scripts.cenarios_pedidos import add_request_scenarios, corrupt_request_scenarios, moment
from scripts.modelo_ontologia import BASE as ADS, load_model, make
from scripts.validar_integridade_avaliacoes import validate_evaluations
from scripts.validar_integridade_pedidos import (
    ANALISE, APLICADO, APROVADO, CANCELADO, PENDENTE, REJEITADO, needs_revalidation, validate_requests,
)
from scripts.validar_integridade_versoes import validate_versions


class ModeloPedidosTests(TestCase):
    def test_subclasse_e_migracao_sem_colisao_de_propriedades(self):
        graph = load_model()
        self.assertIn((ADS.PedidoMudancaSala, RDFS.subClassOf, ADS.PedidoAlteracao), graph)
        for legacy, current, target in (
            (ADS.estadoPedido, ADS.estadoMudancaSala, ADS.EstadoMudancaSala),
            (ADS.decisaoPedido, ADS.decisaoMudancaSala, ADS.DecisaoMudancaSala),
        ):
            self.assertIn((legacy, RDF.type, OWL.DatatypeProperty), graph)
            self.assertIn((legacy, OWL.deprecated, Literal(True)), graph)
            self.assertNotIn((legacy, RDF.type, OWL.ObjectProperty), graph)
            self.assertIn((current, RDFS.range, target), graph)
            restriction, = (node for node in graph.objects(ADS.PedidoMudancaSala, RDFS.subClassOf)
                            if (node, OWL.onProperty, legacy) in graph)
            self.assertEqual(graph.value(restriction, OWL.maxCardinality).toPython(), 0)
        self.assertFalse(list(graph.subjects(RDF.type, ADS.PedidoMudancaSala)))
        self.assertFalse(list(graph.triples((None, OWL.hasKey, None))))

    def test_dominios_contradominios_inversas_e_cardinalidades(self):
        graph = load_model()
        for cls, prop, target, inverse in (
            (ADS.EventoPedido, ADS.eventoDoPedido, ADS.PedidoMudancaSala, ADS.temEventoPedido),
            (ADS.AnalisePedido, ADS.analiseDoPedido, ADS.PedidoMudancaSala, ADS.temAnalisePedido),
            (ADS.AlternativaSala, ADS.alternativaDaAnalise, ADS.AnalisePedido, ADS.temAlternativaSala),
        ):
            self.assertIn((prop, RDFS.domain, cls), graph)
            self.assertIn((prop, RDFS.range, target), graph)
            self.assertIn((prop, OWL.inverseOf, inverse), graph)
            cardinality, = (node for node in graph.objects(cls, RDFS.subClassOf) if (node, OWL.onProperty, prop) in graph)
            self.assertEqual(graph.value(cardinality, OWL.cardinality).toPython(), 1)


class CenariosPedidosTests(TestCase):
    def setUp(self):
        self.graph = load_model()
        self.nodes = add_request_scenarios(self.graph)

    def set_value(self, key, predicate, value):
        self.graph.set((self.nodes[key], predicate, value))

    def assert_detected(self, *expected):
        before = set(self.graph)
        self.assertLessEqual(set(expected), {code for code, _, _ in validate_requests(self.graph)})
        self.assertEqual(set(self.graph), before)

    def test_oito_cenarios_validos_e_compativeis_com_as_fases_anteriores(self):
        before = set(self.graph)
        self.assertEqual(validate_requests(self.graph), [])
        self.assertEqual(validate_versions(self.graph), [])
        self.assertEqual(validate_evaluations(self.graph), [])
        self.assertEqual(set(self.graph), before)
        expected = dict(zip('abcdefgh', (PENDENTE, ANALISE, APLICADO, REJEITADO, CANCELADO, APROVADO, ANALISE, APLICADO)))
        for key, state in expected.items():
            self.assertIn((self.nodes[key], ADS.estadoMudancaSala, state), self.graph)
            self.assertEqual(str(self.graph.value(self.nodes[key], ADS.identificadorPedido)), f'DEMO-1E-{key.upper()}')

    def test_pedido_pendente_sem_sala_com_solicitante_que_e_pessoa(self):
        request = self.nodes['a']
        self.assertIsNone(self.graph.value(request, ADS.salaPretendida))
        self.assertIn('climatização', str(self.graph.value(request, ADS.motivoPedido)))
        who = self.graph.value(request, ADS.solicitadaPor)
        self.assertIn((who, RDF.type, ADS.Pessoa), self.graph)
        self.assertNotIn((who, RDF.type, ADS.Professor), self.graph)

    def test_analise_e_alternativas_incluem_recomendacao_impacto_e_indeterminacao(self):
        analysis = self.nodes['impact']
        self.assertIsNotNone(self.graph.value(analysis, ADS.revisaoReferenciaAnalise))
        self.assertEqual(set(self.graph.subjects(ADS.alternativaDaAnalise, analysis)),
                         {self.nodes['alt'], ADS['alternativasala-demo-1e-b-c303']})
        self.assertEqual(self.graph.value(analysis, ADS.alternativaRecomendada), self.nodes['alt'])
        self.assertIsNotNone(self.graph.value(self.nodes['alt'], ADS.resultadoDaAlternativa))
        self.assertIn((self.nodes['unknown'], ADS.disponibilidadeAlternativa, ADS['validacao-indeterminado']), self.graph)
        self.assertIsNotNone(self.graph.value(analysis, ADS.execucaoImpactoVariante))

    def test_aplicacao_preserva_origem_identidade_e_atributos(self):
        left, middle, right = self.nodes['lessons']
        self.assertEqual(len({left, middle, right}), 3)
        for lesson, room in zip((left, middle, right), self.nodes['rooms'], strict=True):
            self.assertIn((lesson, ADS.ocorreEm, room), self.graph)
            self.assertIn((lesson, ADS.representaOcorrencia, self.nodes['occurrence']), self.graph)
        for prop in (ADS.dataAula, ADS.horaInicio, ADS.horaFim, ADS.temTurma, ADS.temTurno, ADS.inscritosTurno):
            self.assertEqual(self.graph.value(left, prop, any=False), self.graph.value(middle, prop, any=False))
            self.assertEqual(self.graph.value(middle, prop, any=False), self.graph.value(right, prop, any=False))
        self.assertIn((self.nodes['c'], ADS.decisaoMudancaSala, ADS['decisao-pedido-aprovar']), self.graph)
        self.assertIn((self.nodes['h'], ADS.salaPretendida, self.nodes['rooms'][1]), self.graph)
        self.assertIn((self.nodes['h'], ADS.salaAprovadaPedido, self.nodes['rooms'][2]), self.graph)

    def test_rejeicao_e_cancelamento_preservam_historico_sem_resultado(self):
        for key, target in (('d', REJEITADO), ('e', CANCELADO)):
            request = self.nodes[key]
            events = list(self.graph.subjects(ADS.eventoDoPedido, request))
            last = max(events, key=lambda event: self.graph.value(event, ADS.ordemEventoPedido).toPython())
            self.assertIn((last, ADS.novoEstadoEvento, target), self.graph)
            self.assertIsNone(self.graph.value(request, ADS.versaoResultante))

    def test_desatualizacao_e_base_da_aplicacao(self):
        original, prior, latest = self.nodes['versions']
        self.assertFalse(needs_revalidation(self.graph, self.nodes['f'], original))
        self.assertTrue(needs_revalidation(self.graph, self.nodes['f'], prior))
        self.assertIn((self.nodes['h'], ADS.referenteAVersao, original), self.graph)
        self.assertIn((self.nodes['h'], ADS.versaoBaseAplicacao, prior), self.graph)
        self.assertIn((latest, ADS.derivaDeVersao, prior), self.graph)
        self.assertIn((self.nodes['h-recheck'], ADS.versaoAnalisadaPedido, prior), self.graph)
        self.set_value('h', ADS.analiseDaAplicacao, self.nodes['h-previous'])
        self.assert_detected('revalidacao-da-aplicacao')

    def test_matriz_de_diagnosticos_dos_cenarios_invalidos(self):
        corrupt_request_scenarios(self.graph, self.nodes)
        self.assert_detected('identificadorPedido', 'identificador-pedido-repetido', 'solicitadaPor', 'afetaAula',
                             'referenteAVersao', 'sala-de-submissao', 'estadoMudancaSala', 'transicao-invalida',
                             'estado-do-historico', 'decididoPor', 'salaAprovadaPedido', 'decisaoMudancaSala',
                             'justificacaoDecisao', 'aplicacao-incompativel', 'sala-resultante', 'atributo-alterado',
                             'cronologia-do-pedido', 'aplicacao-repetida', 'impacto-incompativel')

    def test_pedido_exige_ocorrencia_e_origem_coerentes(self):
        wrong = make(self.graph, 'OcorrenciaAula', 'teste-incompatibilidade')
        self.set_value('a', ADS.ocorrenciaDoPedido, wrong)
        self.set_value('a', ADS.referenteAVersao, self.nodes['versions'][1])
        self.assert_detected('ocorrencia-do-pedido', 'versao-da-aula')
        self.graph.remove((self.nodes['a'], ADS.ocorrenciaDoPedido, None))
        self.assert_detected('ocorrenciaDoPedido')

    def test_resultado_exige_nova_versao_derivada_no_mesmo_horario(self):
        self.graph.remove((self.nodes['c'], ADS.versaoResultante, None))
        self.assert_detected('versaoResultante')
        self.set_value('c', ADS.versaoResultante, self.nodes['versions'][1])
        other = make(self.graph, 'Horario', 'outro-semestre')
        term = make(self.graph, 'Semestre', 'outro-semestre')
        self.graph.add((other, ADS.referenteASemestre, term))
        self.graph.remove((None, ADS.temVersao, self.nodes['versions'][1]))
        self.graph.add((other, ADS.temVersao, self.nodes['versions'][1]))
        self.graph.remove((self.nodes['versions'][1], ADS.derivaDeVersao, None))
        self.assert_detected('horario-da-aplicacao', 'derivacao-da-aplicacao')

    def test_ocorrencia_resultante_nao_pode_ser_substituida(self):
        wrong = make(self.graph, 'OcorrenciaAula', 'teste-ocorrencia-diferente')
        self.graph.set((self.nodes['lessons'][2], ADS.representaOcorrencia, wrong))
        self.assert_detected('ocorrencia-da-aplicacao')

    def test_aplicacao_rejeita_sala_indeterminada_ou_revalidacao_anterior_a_decisao(self):
        alt, = self.graph.subjects(ADS.alternativaDaAnalise, self.nodes['h-recheck'])
        self.graph.set((alt, ADS.disponibilidadeAlternativa, ADS['validacao-indeterminado']))
        self.assert_detected('revalidacao-da-aplicacao')
        self.graph.set((alt, ADS.disponibilidadeAlternativa, ADS['validacao-conforme']))
        self.set_value('h-recheck', ADS.dataAnalisePedido, moment(10))
        self.assert_detected('revalidacao-da-aplicacao')
