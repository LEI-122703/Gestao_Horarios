from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from rdflib import Graph, Literal, RDF, XSD
from rdflib.compare import isomorphic

from tests.support.cenario_integrado import add_integrated_scenario
from scripts.cenarios_avaliacao import add_assessment_scenarios
from scripts.cenarios_pedidos import add_request_scenarios
from scripts.modelo_ontologia import BASE as ADS, RULE, load_model, stable_id
from tests.support.preparar_validacao_ontologia import SWRL, generate_copy
from scripts.validar_capacidade import materialize_violations
from scripts.validar_integridade_avaliacoes import validate_evaluations
from scripts.validar_integridade_pedidos import validate_requests
from scripts.validar_integridade_versoes import validate_versions
from scripts.versoes_horarios import PROPOSTA, add_version_scenarios


class AuditoriaIntegradaTests(TestCase):
    def test_tres_requisitos_e_preservacao_de_outra_ocorrencia(self):
        graph = load_model()
        scenario = add_integrated_scenario(graph)
        original, variant, resulting = scenario['versions']
        request = scenario['request']
        for validator in (validate_versions, validate_evaluations, validate_requests):
            with self.subTest(validator=validator.__name__):
                self.assertEqual(validator(graph), [])
        self.assertIn((variant, ADS.tipoVersao, PROPOSTA), graph)
        self.assertIsNotNone(graph.value(variant, ADS.criadaPor))
        self.assertIn((request, ADS.referenteAVersao, original), graph)
        self.assertIn((request, ADS.versaoBaseAplicacao, variant), graph)
        self.assertIn((request, ADS.versaoResultante, resulting), graph)
        self.assertIn((resulting, ADS.derivaDeVersao, variant), graph)
        self.assertEqual(len(set(scenario['lessons'])), 3)
        self.assertTrue(all((lesson, ADS.representaOcorrencia, scenario['occurrence']) in graph
                            for lesson in scenario['lessons']))
        lesson = scenario['lessons'][-1]
        self.assertEqual(graph.value(lesson, ADS.ocorreEm), graph.value(request, ADS.salaAprovadaPedido))
        for index, (version, run, result) in enumerate(zip(scenario['versions'], scenario['runs'], scenario['results'], strict=True)):
            self.assertIn((run, ADS.execucaoDaVersao, version), graph)
            self.assertIn((run, ADS.usaRevisaoReferencia, scenario['reference']), graph)
            self.assertIn((result, ADS.resultadoDaExecucao, run), graph)
            self.assertEqual(graph.value(result, ADS.limiteEsperadoResultado).toPython(), (15, 30, 30)[index])
            self.assertEqual(graph.value(result, ADS.estadoResultado), ADS['validacao-violacao' if index == 0 else 'validacao-conforme'])
        unaffected = [{(prop, value) for prop, value in graph.predicate_objects(lesson) if prop != ADS.pertenceAVersao}
                      for lesson in scenario['unaffected']]
        self.assertEqual(unaffected[0], unaffected[1])
        self.assertEqual(unaffected[1], unaffected[2])

    def test_copia_integrada_e_repetivel_sem_regras_ou_escrita_no_modelo(self):
        with TemporaryDirectory() as work, patch('tests.support.preparar_validacao_ontologia.OUTPUT_ROOT', Path(work)):
            first = Graph().parse(generate_copy(integrated_scenario=True), format='xml')
            second = Graph().parse(generate_copy(integrated_scenario=True), format='xml')
        self.assertTrue(isomorphic(first, second))
        self.assertFalse(list(first.subjects(RDF.type, SWRL.Imp)))
        original = load_model()
        self.assertEqual(len(list(original.subjects(RDF.type, SWRL.Imp))), 2)
        self.assertFalse(list(original.subjects(RDF.type, ADS.PedidoMudancaSala)))

    def test_semestre_historico_exige_uma_unica_data_tipificada(self):
        graph = load_model()
        add_version_scenarios(graph)
        graph.set((ADS['anoletivo-demo-versoes'], ADS.codigoAnoLetivo, Literal('2022/2023', datatype=XSD.string)))
        sample = next(graph.subjects(RDF.type, ADS.Aula))
        valid = Literal('2022-10-10', datatype=XSD.date)
        for values in ((), (Literal('2022-10-10'),), (valid, Literal('2022-10-11', datatype=XSD.date))):
            with self.subTest(values=values):
                graph.remove((sample, ADS.dataAula, None))
                for value in values:
                    graph.add((sample, ADS.dataAula, value))
                self.assertIn('data-semestre-historico', {code for code, iri, _ in validate_versions(graph) if iri == str(sample)})
        graph.set((sample, ADS.dataAula, valid))
        self.assertNotIn('data-semestre-historico', {code for code, iri, _ in validate_versions(graph) if iri == str(sample)})

    def test_ligacoes_diretas_e_inversas_conflituantes_sao_rejeitadas(self):
        graph = load_model()
        scenario = add_integrated_scenario(graph)
        first, second, _ = scenario['versions']
        graph.add((second, ADS.incluiAulaNaVersao, scenario['lessons'][0]))
        self.assertIn('aula-versao', {code for code, _, _ in validate_versions(graph)})
        graph.add((scenario['runs'][1], ADS.temResultadoValidacao, scenario['results'][0]))
        self.assertIn('resultadoDaExecucao', {code for code, _, _ in validate_evaluations(graph)})
        graph.add((first, ADS.resultanteDePedido, scenario['request']))
        self.assertIn('versaoResultante', {code for code, _, _ in validate_requests(graph)})

    def test_percentagem_observada_fora_da_escala(self):
        graph = load_model()
        nodes = add_assessment_scenarios(graph)
        for value in (Decimal('-0.01'), Decimal('100.01')):
            with self.subTest(value=value):
                graph.set((nodes['partial'], ADS.valorAvaliacao, Literal(value)))
                self.assertIn('valorAvaliacao', {code for code, _, _ in validate_evaluations(graph)})

    def test_aplicacao_exige_sala_da_base_conhecida_e_univoca(self):
        graph = load_model()
        nodes = add_request_scenarios(graph)
        lesson = nodes['lessons'][1]
        graph.add((nodes['rooms'][0], ADS.recebeAula, lesson))
        self.assertIn('sala-da-base', {code for code, _, _ in validate_requests(graph)})
        graph.remove((nodes['rooms'][0], ADS.recebeAula, lesson))
        graph.remove((lesson, ADS.ocorreEm, None))
        self.assertIn('sala-da-base', {code for code, _, _ in validate_requests(graph)})

    def test_auditoria_corrente_nao_reescreve_mesmo_iri_historico(self):
        graph = load_model()
        scenario = add_integrated_scenario(graph)
        lesson, result = scenario['lessons'][0], scenario['results'][0]
        historical = graph.value(result, ADS.registaViolacao)
        legacy_iri = ADS['violacaocapacidade-' + stable_id(lesson, RULE)]
        for predicate, value in list(graph.predicate_objects(historical)):
            graph.add((legacy_iri, predicate, value))
        graph.remove((historical, None, None))
        graph.remove((result, ADS.registaViolacao, historical))
        graph.add((legacy_iri, ADS.violacaoDoResultado, result))
        room = graph.value(lesson, ADS.ocorreEm)
        graph.set((room, ADS.capacidadeNormal, Literal(16)))
        before = set(graph.predicate_objects(legacy_iri))
        rows = {row['id_aula']: row for row in materialize_violations(graph)}
        self.assertEqual(rows[str(lesson)]['capacidade_normal'], 16)
        self.assertEqual(graph.value(legacy_iri, ADS.capacidadeObservada).toPython(), 15)
        self.assertEqual(set(graph.predicate_objects(legacy_iri)), before)
