"""Testes das primitivas exploratórias e reconciliação do diagnóstico 4A."""
import unittest
from tests.support.auditar_motor_regras import audit, blocks, overlap_pairs, tokens


class RuleAuditTests(unittest.TestCase):
    def test_tokens(self):
        self.assertEqual(tokens(' A, B, A, '), {'A', 'B'})
        self.assertEqual(tokens(''), set())

    def test_half_open_and_nested(self):
        rows = [(1, 0, 60), (2, 60, 120), (3, 10, 20), (4, 15, 50)]
        self.assertEqual(set(overlap_pairs(rows)), {(1, 3), (1, 4), (3, 4)})

    def test_contiguous_blocks_and_gaps(self):
        rows = [(1, 0, 60), (2, 60, 120), (3, 130, 180)]
        self.assertEqual(list(blocks(rows)), [([1, 2], 120, False), ([3], 50, False)])
        self.assertEqual(list(blocks([(1, 0, 120), (2, 60, 180)])), [([1, 2], 180, True)])

    def test_historical_reconciliation(self):
        result = audit()
        self.assertEqual(result['registos'], 26019)
        self.assertEqual(result['duplicados_adicionais'], 3)
        self.assertEqual(sum(result['adequacao_exploratoria_catalogo'].values()), 26019)
        self.assertEqual(result['duracao_exploratoria_por_contexto_uc_turma_dia']['blocos_acima_180_min'], 1279)
        self.assertEqual(result['conflitos_exploratorios']['sala']['pares'], 0)
        self.assertEqual(result['conflitos_exploratorios']['turma_contextual']['pares'], 579)


if __name__ == '__main__':
    unittest.main()
