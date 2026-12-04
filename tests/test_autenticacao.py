import hashlib
from pathlib import Path
import tempfile
import unittest
from scripts.autenticacao import Contas, ConflitoConta, NaoAutenticado, NaoAutorizado, TTL, ITERATIONS
from scripts.permissoes import Acao, Perfil
from scripts.servicos_autorizados import ServicosAutorizados
from tests.test_servicos_consulta import fixture, Remote, V

PW='synthetic only password 1'
PW2='synthetic only password 2'

class AuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.now=100000
        self.path=Path(self.tmp.name)/'contas.sqlite3'
        self.c=Contas(self.path,clock=lambda:self.now)
        self.admin_id=self.c.bootstrap('admin',PW)
        self.admin=self.c.login('admin',PW)
    def create(self,name='user',roles=(Perfil.UTILIZADOR,)):
        return self.c.criar(self.admin,name,PW,roles)
    def login(self,name='user'):
        return self.c.login(name,PW)
    def test_bootstrap_one_time_and_admin_only(self):
        with self.assertRaises(ConflitoConta): self.c.bootstrap('other',PW)
        self.assertEqual(self.c.principal(self.admin).perfis,{Perfil.ADMIN})
        with self.assertRaises(NaoAutorizado): self.c.exigir(self.admin,Acao.CONSULTAR)
    def test_hash_salt_and_session_storage(self):
        self.create(); t=self.login()
        with self.c.db() as c:
            rows=list(c.execute('SELECT * FROM contas'))
            self.assertEqual(len({r['salt'] for r in rows}),2)
            self.assertEqual(len({r['derivado'] for r in rows}),2)
            self.assertTrue(all(r['iteracoes']==ITERATIONS==600000 for r in rows))
            self.assertTrue(all(len(r['salt'])==16 and len(r['derivado'])==32 for r in rows))
            self.assertIn(hashlib.sha256(t.encode()).digest(),[r[0] for r in c.execute('SELECT digest FROM sessoes')])
        self.assertNotIn(PW.encode(),self.path.read_bytes()); self.assertNotIn(t.encode(),self.path.read_bytes())
    def test_credentials_generic_and_injection(self):
        self.create()
        for name,pw in [('unknown',PW),('user',PW2),("user' OR 1=1",PW)]:
            with self.assertRaisesRegex(NaoAutenticado,'Credenciais inválidas'): self.c.login(name,pw)
    def test_inputs(self):
        for name,pw,roles in [('ab',PW,['utilizador']),('user','short',['utilizador']),('user',PW,['root']),('user',PW,[])]:
            with self.assertRaises(ValueError): self.c.criar(self.admin,name,pw,roles)
        self.create()
        with self.assertRaises(ConflitoConta): self.create()
    def test_persistence_and_expiry(self):
        person=self.create(); token=self.login(); other=Contas(self.path,clock=lambda:self.now)
        self.assertEqual(other.principal(token).pessoa,person)
        self.now+=TTL-1; self.assertEqual(other.principal(token).pessoa,person)
        self.now+=1
        with self.assertRaises(NaoAutenticado): other.principal(token)
    def test_logout_only_session(self):
        self.create(); a=self.login(); b=self.login(); self.c.logout(a)
        with self.assertRaises(NaoAutenticado): self.c.principal(a)
        self.assertEqual(self.c.principal(b).perfis,{Perfil.UTILIZADOR})
    def test_admin_required_and_no_secrets_in_list(self):
        self.create(); t=self.login()
        with self.assertRaises(NaoAutorizado): self.c.criar(t,'new',PW,['administrador'])
        with self.assertRaises(NaoAutorizado): self.c.listar(t)
        with self.assertRaises(NaoAutorizado): self.c.atualizar(t,'user',perfis=['administrador'])
        self.assertEqual(set(self.c.listar(self.admin)[0]),{'utilizador','pessoa','ativo','perfis'})
    def test_profile_update_revokes(self):
        person=self.create(); t=self.login(); self.c.atualizar(self.admin,'user',perfis=['responsavel_horarios'])
        with self.assertRaises(NaoAutenticado): self.c.principal(t)
        p=self.c.exigir(self.login(),Acao.CONFIGURAR); self.assertEqual(p.pessoa,person)
    def test_inactive_and_reactivation(self):
        person=self.create(); t=self.login(); self.c.atualizar(self.admin,'user',ativo=False)
        with self.assertRaises(NaoAutenticado): self.c.principal(t)
        with self.assertRaises(NaoAutenticado): self.login()
        self.c.atualizar(self.admin,'user',ativo=True)
        self.assertEqual(self.c.principal(self.login()).pessoa,person)
        with self.assertRaises(NaoAutenticado): self.c.principal(t)
    def test_password_reset_revokes(self):
        self.create(); t=self.login(); self.c.atualizar(self.admin,'user',password=PW2)
        with self.assertRaises(NaoAutenticado): self.c.principal(t)
        with self.assertRaises(NaoAutenticado): self.login()
        self.assertEqual(self.c.principal(self.c.login('user',PW2)).perfis,{Perfil.UTILIZADOR})
    def test_last_admin_atomic(self):
        with self.assertRaises(ConflitoConta): self.c.atualizar(self.admin,'admin',ativo=False)
        with self.assertRaises(ConflitoConta): self.c.atualizar(self.admin,'admin',perfis=['utilizador'])
        self.assertEqual(self.c.principal(self.admin).perfis,{Perfil.ADMIN})
        self.create('second',(Perfil.ADMIN,Perfil.UTILIZADOR)); t=self.login('second')
        self.c.atualizar(self.admin,'admin',ativo=False)
        self.assertEqual(self.c.exigir(t,Acao.CONSULTAR).perfis,{Perfil.ADMIN,Perfil.UTILIZADOR})
    def test_authorized_query_and_denial_before_source(self):
        self.create(); t=self.login(); g=fixture(); source=Remote(g); svc=ServicosAutorizados(self.c,source)
        for token,error in [(None,NaoAutenticado),('fake',NaoAutenticado),(self.admin,NaoAutorizado)]:
            with self.assertRaises(error): svc.consultar(token,'aulas',filtros={'versao':str(V)})
        self.assertEqual(source.calls,[])
        before=set(g); r=svc.consultar(t,'aulas',filtros={'versao':str(V)},limite=2,total=True)
        self.assertEqual(r['total'],3); self.assertEqual(len(r['itens']),2); self.assertEqual(set(g),before)
        self.c.logout(t); count=len(source.calls)
        with self.assertRaises(NaoAutenticado): svc.consultar(t,'salas')
        self.assertEqual(len(source.calls),count)
    def test_forged_principal_or_roles(self):
        self.create(); t=self.login(); svc=ServicosAutorizados(self.c,Remote(fixture()))
        with self.assertRaises(NaoAutenticado): svc.consultar(self.c.principal(t),'salas')
        with self.assertRaises(TypeError): svc.consultar(t,'salas',perfis=['administrador'])
    def test_audit_no_secrets(self):
        self.create(); t=self.login(); self.c.logout(t)
        with self.assertRaises(NaoAutenticado): self.login('unknown')
        with self.c.db() as c:
            rows=[dict(r) for r in c.execute('SELECT * FROM auditoria')]
        self.assertIn('criar_conta',[r['acao'] for r in rows]); self.assertIn('recusado',[r['resultado'] for r in rows]); self.assertNotIn(PW,str(rows)); self.assertNotIn(t,str(rows))

if __name__=='__main__': unittest.main()
