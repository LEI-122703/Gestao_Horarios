import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from permissoes import Acao as A, Perfil as P, Principal, Recurso, permitido

class PermissionTests(unittest.TestCase):
    def setUp(self):
        self.user = Principal('p1', frozenset({P.UTILIZADOR}))
        self.manager = Principal('p2', frozenset({P.RESPONSAVEL}))
        self.admin = Principal('p3', frozenset({P.ADMIN}))
    def test_default_deny(self):
        for p in (None, Principal('p1', frozenset()), Principal('p1', frozenset({P.UTILIZADOR}), False), Principal('p1', frozenset({'utilizador'}))):
            for a in A: self.assertFalse(permitido(p,a))
        self.assertFalse(permitido(self.user,'consultar'))
    def test_common_actions(self):
        for p in (self.user,self.manager):
            for a in (A.CONSULTAR,A.PROPOR,A.SUBMETER): self.assertTrue(permitido(p,a))
        self.assertFalse(permitido(self.admin,A.CONSULTAR))
    def test_role_separation(self):
        for a in (A.CONFIGURAR,A.AVALIAR):
            self.assertTrue(permitido(self.manager,a))
            self.assertFalse(permitido(self.user,a))
            self.assertFalse(permitido(self.admin,a))
        self.assertTrue(permitido(self.admin,A.CONTAS))
        self.assertFalse(permitido(self.manager,A.CONTAS))
    def test_combined_roles(self):
        p=Principal('p3',frozenset({P.ADMIN,P.RESPONSAVEL}))
        self.assertTrue(permitido(p,A.CONTAS)); self.assertTrue(permitido(p,A.CONFIGURAR))
    def test_edit_owner_and_state(self):
        self.assertTrue(permitido(self.user,A.EDITAR,Recurso('p1','rascunho')))
        for r in (None,Recurso('p2','rascunho'),Recurso('p1','publicado'),Recurso('p1','rascunho',True)):
            self.assertFalse(permitido(self.user,A.EDITAR,r))
        self.assertFalse(permitido(self.manager,A.EDITAR,Recurso('p1','rascunho')))
    def test_cancel_owner_pending(self):
        self.assertTrue(permitido(self.user,A.CANCELAR,Recurso('p1','pendente')))
        self.assertFalse(permitido(self.user,A.CANCELAR,Recurso('p2','pendente')))
        self.assertFalse(permitido(self.user,A.CANCELAR,Recurso('p1','aprovado')))
    def test_decision_and_application(self):
        self.assertTrue(permitido(self.manager,A.DECIDIR,Recurso('p1','em-analise')))
        self.assertFalse(permitido(self.user,A.DECIDIR,Recurso('p1','em-analise')))
        for a,estado in ((A.DECIDIR,'pendente'),(A.APLICAR,'aprovado'),(A.PUBLICAR,'proposta'),(A.ATRIBUIR,'rascunho')):
            r=Recurso('p1',estado)
            self.assertTrue(permitido(self.manager,a,r))
            self.assertFalse(permitido(self.user,a,r))
            self.assertFalse(permitido(self.manager,a,Recurso('p1',estado,True)))
            self.assertFalse(permitido(self.manager,a,Recurso('p1','desconhecido')))
            self.assertFalse(permitido(self.manager,a))

if __name__ == '__main__': unittest.main()
