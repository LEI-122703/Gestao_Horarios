"""Regressões de apresentação, sem escrita em bases de dados."""
from pathlib import Path
import unittest
from jinja2 import Environment, FileSystemLoader, select_autoescape


ROOT = Path(__file__).resolve().parents[1]
KEY = 'aulas-salas-inadequadas'
OTHER = 'aulas-excesso-duracao'


def environment():
    env = Environment(loader=FileSystemLoader(ROOT / 'web/templates'),
                      autoescape=select_autoescape(['html']))
    # Valores de apresentação simulados; os templates são os reais da aplicação.
    env.filters.update(short=lambda v: v, data_hora=lambda v: v,
                       lesson_name=lambda v: v['nome'],
                       values=lambda v, field: v.get('campos', {}).get(field, []))
    env.globals.update(url_for=lambda endpoint, **kw: '/' + endpoint,
                       number=str, nonce=lambda: 'nonce',
                       label=lambda item: item['nome'], scope_label=lambda item: item['nome'],
                       g={'user': True, 'csrf': 'csrf'}, request={'endpoint': 'web.dashboard'},
                       config={'OPERACIONAL': True, 'LOADED_SCOPE': 'Três âmbitos'},
                       academic_nav=[('Visão geral', 'web.dashboard', 'calendar')],
                       management=[], roles=['Responsável de horários'])
    return env


def quality_context():
    return dict(ident='report', criterion=None, names={'A': {'name':'Proposta A'}, 'B': {'name':'Proposta B'}},
                report={'politica': {'revisao':1, 'configuracao': {'pesos': {KEY:49,OTHER:0}}},
                        'modo_resultado':'parcial', 'motivos':[],
                        'classificacao': [{'posicao':1, 'versao':'B', 'pontuacao':{'percentagem':75.123456},
                                           'viabilidade':'violacoes-observadas'},
                                          {'posicao':2, 'versao':'A', 'pontuacao':{'percentagem':50},
                                           'viabilidade':'informacao-incompleta'}],
                        'criterios': {KEY:{'peso':49, 'elegiveis':8, 'comuns':4, 'excluidas':4,
                                            'cobertura_comum':{'percentagem':50}, 'por_versao':{}}}})


def request_context(recommended='AA3.40'):
    rows = [{'sala':'1E02'}, {'sala':'AA3.40'}]
    return dict(title='Pedido de sala', info={'pedido':'p', 'estado':'em-analise', 'etag':'original',
                    'versao':'B', 'aula':'aula', 'historico':[], 'motivo':'Motivo', 'autor':'u',
                    'data_submissao':'06/12/2026'}, ident='p', people={}, room_names={}, room_capacities={},
                lesson=None, analysis=None, analyses=[{'recomendada':'1E02'}, {'recomendada':recommended}],
                alternatives=rows, can_decide=True, can_apply=False, can_cancel=False)


class ApresentacaoInterfaceTests(unittest.TestCase):
    def setUp(self):
        self.env = environment()

    def test_quality_labels_rounding_and_original_meter(self):
        context = quality_context()
        html = self.env.get_template('operations/report.html').render(**context)
        self.assertIn('75,12%', html)
        self.assertIn('value="75.123456"', html)
        self.assertIn('Violações observadas', html)
        self.assertIn('Informação incompleta', html)
        self.assertIn('Aulas em salas inadequadas', html)
        self.assertIn('Aulas com duração excessiva', html)
        self.assertIn('50,00% de cobertura comum', html)
        self.assertNotIn('violacoes-observadas', html)
        self.assertEqual(context['report']['classificacao'][0]['pontuacao']['percentagem'],75.123456)

    def test_approval_default_uses_latest_recommendation(self):
        html = self.env.get_template('operations/request.html').render(**request_context())
        self.assertIn('<option value="AA3.40" selected>', html)
        self.assertIn('<option value="1E02">', html)
        self.assertIn('name="etag" value="original"', html)

    def test_approval_without_favorable_recommendation_requires_choice(self):
        html = self.env.get_template('operations/request.html').render(**request_context('outra'))
        self.assertIn('<option value="" selected disabled>', html)
        self.assertNotIn('<option value="1E02" selected>', html)
        self.assertNotIn('<option value="AA3.40" selected>', html)

    def test_all_templates_compile(self):
        for path in (ROOT / 'web/templates').rglob('*.html'):
            with self.subTest(template=path.name):
                self.env.get_template(path.relative_to(ROOT / 'web/templates').as_posix())


if __name__ == '__main__':
    unittest.main()
