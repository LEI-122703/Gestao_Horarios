"""Designações visuais das salas sem alteração dos valores RDF."""
import unittest
from copy import deepcopy
from unittest.mock import Mock

from flask import Flask, g
from scripts.modelo_ontologia import BASE as ADS, slug
from web.presentation import label, room_label, room_search, values
from web.routes import query


class ApresentacaoSalasTests(unittest.TestCase):
    def test_designacoes_e_identidade(self):
        for floor in (1, 2):
            for room in (2, 3, 4, 5, 6, 7, 8, 10):
                original = f'{floor},00E+{room:02d}'
                expected = f'{floor}E{room:02d}'
                ident = str(ADS['sala-' + slug(original)])
                item = {'id': ident, 'campos': {'nome': [
                    {'valor': original, 'tipo': 'literal', 'rotulos': []}]}}
                lesson = {'id': str(ADS['aula-teste']), 'campos': {'sala': [
                    {'valor': ident, 'tipo': 'iri', 'rotulos': [original]}]}}
                before = deepcopy((item, lesson))
                with self.subTest(original=original):
                    self.assertEqual(label(item), expected)
                    self.assertEqual(values(lesson, 'sala'), [expected])
                    self.assertEqual(room_search(expected.lower()), original)
                    self.assertEqual(room_search(original), original)
                    self.assertEqual((item, lesson), before)

    def test_designacao_incerta_e_outros_valores(self):
        self.assertEqual(room_label('0,00E+00'), '0E07 (por confirmar)')
        for original in ('C5.02', '0E07.1', '1,00E+09', 'Auditório 1'):
            self.assertEqual(room_label(original), original)
        other = {'id': str(ADS['uc-teste']), 'campos': {'nome': [
            {'valor': '1,00E+02', 'tipo': 'literal', 'rotulos': []}]}}
        self.assertEqual(label(other), '1,00E+02')

    def test_pesquisa_apenas_no_catalogo_de_salas(self):
        app = Flask(__name__)
        consult = Mock(return_value={})
        app.extensions['ads_reads'] = {'consultar': consult}
        with app.app_context():
            g.auth_token = 'teste'
            criteria = {'pesquisa': '1e02'}
            query('salas', criteria)
            self.assertEqual(consult.call_args.kwargs['filtros'], {'pesquisa': '1,00E+02'})
            self.assertEqual(criteria, {'pesquisa': '1e02'})
            query('ucs', criteria)
            self.assertEqual(consult.call_args.kwargs['filtros'], criteria)
