from unittest import TestCase

from rdflib import DCTERMS, Literal, RDF, URIRef, XSD

from tests.support.cenario_integrado import add_integrated_scenario
from scripts.gerar_ontologia import as_time
from scripts.modelo_ontologia import BASE as ADS, load_model
from scripts.validar_integridade_avaliacoes import validate_evaluations
from scripts.validar_integridade_pedidos import validate_requests


class CenarioIntegradoTests(TestCase):
    def setUp(self):
        self.graph = load_model()
        self.scenario = add_integrated_scenario(self.graph)


class PreservacaoAplicacaoTests(CenarioIntegradoTests):
    def test_compara_com_a_base_efetiva_e_aceita_relacoes_inversas(self):
        original, base, resulting = self.scenario['unaffected']
        self.graph.set((original, ADS.inscritosTurno, Literal(99)))
        for lesson in (base, resulting):
            room = self.graph.value(lesson, ADS.ocorreEm)
            self.graph.remove((lesson, ADS.ocorreEm, room))
            self.graph.add((room, ADS.recebeAula, lesson))
        occurrence = self.graph.value(resulting, ADS.representaOcorrencia)
        version = self.scenario['versions'][2]
        self.graph.remove((resulting, ADS.representaOcorrencia, occurrence))
        self.graph.add((occurrence, ADS.temRepresentacao, resulting))
        self.graph.remove((resulting, ADS.pertenceAVersao, version))
        self.graph.add((version, ADS.incluiAulaNaVersao, resulting))
        self.assertEqual(validate_requests(self.graph), [])

    def test_alteracoes_na_segunda_aula_sao_rejeitadas(self):
        lesson = self.scenario['unaffected'][2]
        for property_, replacement in (
            (ADS.inscritosTurno, Literal(99)),
            (ADS.dataAula, Literal('2030-10-11', datatype=XSD.date)),
            (ADS.horaInicio, Literal('13:00:00', datatype=XSD.time)),
            (ADS.horaFim, Literal('17:00:00', datatype=XSD.time)),
            (ADS.temTurno, ADS['outro-turno']),
            (ADS.temTurma, ADS['outra-turma']),
            (ADS.caracteristicaPedida, Literal('Projetor')),
            (ADS.caracteristicaReal, Literal('Quadro')),
            (ADS.ocorreEm, self.graph.value(self.scenario['lessons'][2], ADS.ocorreEm)),
        ):
            with self.subTest(property=property_):
                initial = list(self.graph.objects(lesson, property_))
                self.graph.set((lesson, property_, replacement))
                self.assertIn('atributo-alterado', {code for code, _, _ in validate_requests(self.graph)})
                self.graph.remove((lesson, property_, None))
                for value in initial:
                    self.graph.add((lesson, property_, value))

    def test_adicao_de_ocorrencia_rejeitada(self):
        extra, occurrence = ADS['aula-extra-audit'], ADS['ocorrencia-extra-audit']
        self.graph.add((extra, RDF.type, ADS.Aula))
        self.graph.add((occurrence, RDF.type, ADS.OcorrenciaAula))
        self.graph.add((extra, ADS.representaOcorrencia, occurrence))
        self.graph.add((self.scenario['versions'][2], ADS.incluiAulaNaVersao, extra))
        self.assertIn('ocorrencias-acrescentadas', {code for code, _, _ in validate_requests(self.graph)})

    def test_remocao_de_ocorrencia_rejeitada(self):
        self.graph.remove((self.scenario['unaffected'][2], None, None))
        self.assertIn('ocorrencias-removidas', {code for code, _, _ in validate_requests(self.graph)})


class EntidadesAvaliadasTests(CenarioIntegradoTests):
    def setUp(self):
        super().setUp()
        self.result = self.scenario['results'][0]

    def check_target(self, target):
        self.graph.add((self.result, ADS.entidadeAvaliada, target))
        try:
            return {code for code, iri, _ in validate_evaluations(self.graph) if iri == str(self.result)}
        finally:
            self.graph.remove((self.result, ADS.entidadeAvaliada, target))

    def test_iri_local_inexistente_rejeitado(self):
        self.assertIn('entidade-avaliada-inexistente', self.check_target(ADS['aula-inexistente-audit']))

    def test_entidade_local_sem_tipo_de_dominio_rejeitada(self):
        untyped = ADS['sem-tipo-audit']
        self.graph.add((untyped, RDF.value, Literal('Existe sem tipo')))
        self.assertIn('tipo-da-entidade-avaliada', self.check_target(untyped))

    def test_tipos_validos_incluem_sala_versao_e_ocorrencia(self):
        self.assertEqual(validate_evaluations(self.graph), [])
        for target in (self.scenario['versions'][0], self.scenario['occurrence']):
            with self.subTest(target=target):
                self.assertEqual(self.check_target(target), set())

    def test_tipo_incompativel_com_capacidade_rejeitado(self):
        person = self.graph.value(self.scenario['request'], ADS.solicitadaPor)
        self.assertIn('tipo-da-entidade-avaliada', self.check_target(person))

    def test_aula_versao_e_ocorrencia_fora_da_execucao_sao_rejeitadas(self):
        outside = ADS['ocorrencia-fora-da-execucao']
        self.graph.add((outside, RDF.type, ADS.OcorrenciaAula))
        for target in (self.scenario['lessons'][1], self.scenario['versions'][1], outside):
            with self.subTest(target=target):
                self.assertIn('versao-do-resultado', self.check_target(target))

    def test_referencia_externa_exige_tipo_e_fonte_no_grafo(self):
        target = URIRef('https://catalogo.example/salas/a101')
        self.graph.add((target, RDF.type, ADS.Sala))
        self.assertIn('proveniencia-da-entidade-avaliada', self.check_target(target))
        invalid_source = URIRef('urn:exemplo:fonte')
        self.graph.add((target, DCTERMS.source, invalid_source))
        self.assertIn('proveniencia-da-entidade-avaliada', self.check_target(target))
        self.graph.remove((target, DCTERMS.source, invalid_source))
        self.graph.add((target, DCTERMS.source, URIRef('https://catalogo.example/revisoes/1')))
        self.assertEqual(self.check_target(target), set())


class ConversaoHorasTests(TestCase):
    def test_fracoes_invalidas_nao_geram_hora_nem_excecao(self):
        for value in ('-0.1', '1', '1.2', 'NaN', 'sNaN', 'Infinity', '-Infinity'):
            with self.subTest(value=value):
                self.assertIsNone(as_time(value))

    def test_limites_de_arredondamento_sem_mudar_de_dia(self):
        for value, expected in (
            ('0', '00:00:00'),
            ('0.00034', '00:00:00'),
            ('0.00035', '00:01:00'),
            ('0.03125', '00:45:00'),
            ('0.5', '12:00:00'),
            ('0.9989', '23:58:00'),
            ('0.9997', '23:59:00'),
            ('0.99999999999999999999', '23:59:00'),
        ):
            with self.subTest(value=value):
                self.assertEqual(as_time(value), expected)

    def test_horas_textuais_validas_e_invalidas(self):
        for value, expected in (
            ('09:03', '09:03:00'), ('23:59:59', '23:59:59'), (' 00:00 ', '00:00:00'),
            ('24:00', None), ('12:60', None), ('12:01:60', None), ('abc', None), ('', None),
        ):
            with self.subTest(value=value):
                self.assertEqual(as_time(value), expected)
