from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from rdflib import Graph, Literal, OWL, RDF, RDFS, XSD

from scripts.cenarios_avaliacao import (
    DURATION, OVERLOADED, ROOMLESS, add_assessment_scenarios, corrupt_assessment_scenarios,
    execution, metric,
)
from scripts.modelo_ontologia import BASE as ADS, RULE, load_model, stable_id
from tests.support.preparar_validacao_ontologia import SWRL, generate_copy
from scripts.validar_capacidade import materialize_violations
from scripts.validar_integridade_avaliacoes import comparison_reasons, validate_evaluations


class ModeloRegrasQualidadeTests(TestCase):
    def setUp(self):
        self.graph = load_model()

    def test_dominios_contradominios_e_inversas(self):
        for prop, domain, range_, inverse in (
            ('configuracaoDaRegra', 'ConfiguracaoRegra', 'Regra', 'temConfiguracaoRegra'),
            ('execucaoDaVersao', 'ExecucaoAvaliacao', 'VersaoHorario', 'temExecucaoAvaliacao'),
            ('resultadoDaExecucao', 'ResultadoValidacao', 'ExecucaoAvaliacao', 'temResultadoValidacao'),
            ('registaViolacao', 'ResultadoValidacao', 'Violacao', 'violacaoDoResultado'),
            ('pesoDaConfiguracao', 'PesoCriterio', 'ConfiguracaoAvaliacao', 'temPesoCriterio'),
            ('avaliacaoDaExecucao', 'AvaliacaoQualidade', 'ExecucaoAvaliacao', 'temAvaliacaoDaExecucao'),
        ):
            with self.subTest(property=prop):
                self.assertIn((ADS[prop], RDFS.domain, ADS[domain]), self.graph)
                self.assertIn((ADS[prop], RDFS.range, ADS[range_]), self.graph)
                self.assertIn((ADS[prop], OWL.inverseOf, ADS[inverse]), self.graph)
        self.assertIn((ADS.duracaoMaximaMinutos, RDFS.range, XSD.positiveInteger), self.graph)
        self.assertIn((ADS.valorPeso, RDFS.range, XSD.decimal), self.graph)

    def test_cardinalidades_nao_impedem_violacoes_multiaula_ou_metricas_sem_dados(self):
        def restrictions(cls, prop):
            return {node for node in self.graph.objects(cls, RDFS.subClassOf)
                    if (node, OWL.onProperty, prop) in self.graph}

        for cls, prop in ((ADS.ConfiguracaoRegra, ADS.configuracaoDaRegra),
                          (ADS.ExecucaoAvaliacao, ADS.execucaoDaVersao),
                          (ADS.ResultadoValidacao, ADS.estadoResultado),
                          (ADS.AvaliacaoQualidade, ADS.avaliacaoDaExecucao)):
            node, = restrictions(cls, prop)
            self.assertEqual(self.graph.value(node, OWL.cardinality).toPython(), 1)
        self.assertFalse(restrictions(ADS.Violacao, ADS.violacaoDaAula))
        node, = restrictions(ADS.AvaliacaoQualidade, ADS.valorAvaliacao)
        self.assertEqual(self.graph.value(node, OWL.maxCardinality).toPython(), 1)
        self.assertFalse(list(self.graph.triples((None, OWL.hasKey, None))))
        self.assertFalse(list(self.graph.subjects(RDF.type, OWL.InverseFunctionalProperty)))

    def test_catalogo_preserva_capacidade_e_distingue_estatutos(self):
        catalogue = {str(code): rule for rule, code in self.graph.subject_objects(ADS.codigoRegra)}
        self.assertEqual(set(catalogue), {f'R{i:02d}' for i in range(1, 10)})
        self.assertEqual(catalogue['R01'], RULE)
        self.assertEqual(catalogue['R02'], DURATION)
        self.assertIn('enunciado', str(self.graph.value(DURATION, ADS.fonteRegra)))
        self.assertIn('Dependente', str(self.graph.value(catalogue['R08'], ADS.estatutoRegra)))
        self.assertFalse(list(self.graph.objects(DURATION, ADS.mecanismoRegra)))
        self.assertEqual(len(set(self.graph.subjects(RDF.type, ADS.CriterioQualidade))), 8)
        self.assertEqual(set(self.graph.objects(OVERLOADED, ADS.regraRelacionadaCriterio)), {RULE})
        self.assertFalse(list(self.graph.objects(ROOMLESS, ADS.regraRelacionadaCriterio)))
        self.assertEqual(len(set(self.graph.subjects(RDF.type, SWRL.Imp))), 2)

    def test_copia_logica_de_avaliacoes_e_isolada_do_modelo(self):
        with TemporaryDirectory() as work, patch('tests.support.preparar_validacao_ontologia.OUTPUT_ROOT', Path(work)):
            view = Graph().parse(generate_copy(assessment_scenarios=True), format='xml')
        self.assertFalse(list(view.subjects(RDF.type, SWRL.Imp)))
        self.assertTrue(list(view.subjects(RDF.type, ADS.ExecucaoAvaliacao)))
        self.assertFalse(list(self.graph.subjects(RDF.type, ADS.ExecucaoAvaliacao)))
        self.assertEqual(validate_evaluations(view), [])


class CenariosRegrasQualidadeTests(TestCase):
    def setUp(self):
        self.graph = load_model()
        self.nodes = add_assessment_scenarios(self.graph)

    def test_cenarios_validos_e_validador_sem_efeitos_laterais(self):
        before = set(self.graph)
        self.assertEqual(validate_evaluations(self.graph), [])
        self.assertEqual(set(self.graph), before)

    def test_revisoes_preservam_parametros_e_resultado_historico(self):
        for key, threshold, run in (('first', 180, 'run'), ('second', 240, 'later')):
            revision = self.nodes[key]
            self.assertIn((revision, ADS.configuracaoDaRegra, DURATION), self.graph)
            self.assertEqual(self.graph.value(revision, ADS.duracaoMaximaMinutos).toPython(), threshold)
            result = ADS[f'resultadovalidacao-demo-1d-duracao-{threshold}']
            self.assertIn((result, ADS.resultadoDaConfiguracaoRegra, revision), self.graph)
            self.assertIn((result, ADS.resultadoDaExecucao, self.nodes[run]), self.graph)
        self.assertIn((self.nodes['second'], ADS.revisaoAnteriorRegra, self.nodes['first']), self.graph)

    def test_estados_explicitos_e_violacao_com_varias_aulas(self):
        for key, status in (('capacidade-valida', 'conforme'), ('capacidade-limite', 'conforme'),
                            ('capacidade-sobrelotada', 'violacao'), ('capacidade-sem-capacidade', 'indeterminado'),
                            ('conflito-nao-aplicavel', 'nao-aplicavel')):
            with self.subTest(key=key):
                self.assertIn((ADS[f'resultadovalidacao-demo-1d-{key}'], ADS.estadoResultado,
                               ADS[f'validacao-{status}']), self.graph)
        overlap = ADS['violacao-demo-1d-sobreposicao']
        self.assertEqual(set(self.graph.objects(overlap, ADS.violacaoDaAula)),
                         {ADS['aula-demo-valida'], ADS['aula-demo-limite']})

    def test_reavaliacao_preserva_limite_original_e_idempotencia_da_auditoria(self):
        original = ADS['violacaocapacidade-demo-1d-historica']
        room = self.graph.value(original, ADS.violacaoNaSala)
        self.assertEqual(self.graph.value(room, ADS.capacidadeNormal).toPython(), 50)
        self.assertEqual(self.graph.value(original, ADS.capacidadeObservada).toPython(), 30)
        lesson = ADS['aula-demo-sobrelotada']
        legacy = ADS['violacaocapacidade-' + stable_id(lesson, RULE)]
        historical = set(self.graph.predicate_objects(original))
        self.graph.set((room, ADS.capacidadeNormal, Literal(40)))
        materialize_violations(self.graph)
        self.assertEqual(self.graph.value(legacy, ADS.capacidadeObservada).toPython(), 40)
        self.graph.set((room, ADS.capacidadeNormal, Literal(50)))
        materialize_violations(self.graph)
        self.assertFalse(list(self.graph.predicate_objects(legacy)))
        self.assertEqual(set(self.graph.predicate_objects(original)), historical)
        self.assertEqual(validate_evaluations(self.graph), [])

    def test_pesos_sao_da_configuracao_e_criterios_sao_comuns(self):
        for key, expected in (('initial', (3, 1)), ('alternative', (1, 3))):
            weights = {self.graph.value(node, ADS.criterioDoPeso): self.graph.value(node, ADS.valorPeso).toPython()
                       for node in self.graph.subjects(ADS.pesoDaConfiguracao, self.nodes[key])}
            self.assertEqual(weights, dict(zip((OVERLOADED, ROOMLESS), expected, strict=True)))
        self.assertFalse(list(self.graph.objects(OVERLOADED, ADS.valorPeso)))

    def test_cobertura_denominador_e_metrica_indisponivel(self):
        partial = self.nodes['partial']
        counts = {name: self.graph.value(partial, ADS[name]).toPython() for name in (
            'elegiveisAvaliacao', 'avaliadosAvaliacao', 'conformesAvaliacao',
            'emViolacaoAvaliacao', 'indeterminadosAvaliacao', 'coberturaAvaliacao')}
        self.assertEqual(tuple(counts.values()), (100, 90, 80, 10, 10, 90))
        self.assertEqual(self.graph.value(partial, ADS.pontuacaoNormalizada).toPython(), Decimal(8000) / 90)
        unknown = self.nodes['no_data']
        self.assertIn((unknown, ADS.estadoAvaliacaoQualidade, ADS['metrica-sem-dados']), self.graph)
        for prop in (ADS.valorAvaliacao, ADS.pontuacaoNormalizada):
            self.assertFalse(list(self.graph.objects(unknown, prop)))

    def test_rejeita_configuracoes_resultados_e_metricas_invalidos(self):
        corrupt_assessment_scenarios(self.graph, self.nodes)
        before = set(self.graph)
        issues = {code for code, _, _ in validate_evaluations(self.graph)}
        self.assertLessEqual({
            'revisaoRegra', 'configuracaoDaRegra', 'revisao-regra-repetida', 'duracaoMaximaMinutos',
            'valorPeso', 'criterio-repetido', 'criterioDoPeso', 'sem-pesos-positivos', 'resultadoDaExecucao',
            'versao-da-metrica', 'regra-do-resultado', 'resultado-repetido', 'coberturaAvaliacao',
            'indeterminadosAvaliacao', 'contagens-de-conformidade', 'pontuacaoNormalizada', 'metrica-sem-dados',
        }, issues)
        self.assertEqual(set(self.graph), before)

    def test_detecta_aula_de_outra_versao_e_aceita_apenas_a_inversa_da_execucao(self):
        result = ADS['resultadovalidacao-demo-1d-capacidade-valida']
        self.graph.remove((result, ADS.resultadoDaExecucao, self.nodes['run']))
        self.graph.add((self.nodes['run'], ADS.temResultadoValidacao, result))
        self.assertEqual(validate_evaluations(self.graph), [])
        lesson = next(self.graph.subjects(ADS.pertenceAVersao, ADS['versaohorario-demo-v001']))
        self.graph.add((result, ADS.entidadeAvaliada, lesson))
        self.assertEqual({code for code, _, _ in validate_evaluations(self.graph)}, {'versao-do-resultado'})

    def test_comparabilidade_exige_ambito_revisoes_politica_e_cobertura_comuns(self):
        occurrence, = self.graph.subjects(ADS.identificadorOcorrencia, Literal('O001', datatype=XSD.string))
        runs = []
        for index, key in enumerate(('v001', 'v002')):
            version = ADS[f'versaohorario-demo-{key}']
            run = execution(self.graph, key, version, self.nodes['initial'], self.nodes['reference'],
                            index + 10, occurrences=(occurrence,))
            metric(self.graph, f'{key}-capacity', run, version, OVERLOADED, 1, 1, conformesAvaliacao=1,
                   emViolacaoAvaliacao=0, valorAvaliacao=Decimal(0), pontuacaoNormalizada=Decimal(100))
            score = metric(self.graph, f'{key}-room', run, version, ROOMLESS, 1, 1,
                           valorAvaliacao=Decimal(0), pontuacaoNormalizada=Decimal(100))
            runs.append(run)
        self.assertEqual(validate_evaluations(self.graph), [])
        self.assertEqual(comparison_reasons(self.graph, *runs), [])
        self.graph.set((score, ADS.coberturaAvaliacao, Literal(Decimal(90))))
        self.assertIn('cobertura-insuficiente', comparison_reasons(self.graph, *runs))
        self.assertLessEqual({'usaConfiguracaoAvaliacao', 'usaRevisaoReferencia', 'ambito-elegivel-incompleto',
                              'horario-ou-semestre', 'cobertura-insuficiente'},
                             set(comparison_reasons(self.graph, self.nodes['run'], self.nodes['later'])))
