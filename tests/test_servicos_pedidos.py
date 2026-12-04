import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
from rdflib import RDF, URIRef, Literal, XSD
from scripts.autenticacao import Contas,NaoAutenticado,NaoAutorizado
from scripts.servicos_pedidos import Pedidos,ADS,ConflitoAtualizacao,EscritaIncerta,PENDENTE,CANCELADO,VIGOR
from tests.support.verificar_pedidos import seed_fixture,verify
from scripts.servicos_autorizados import ServicosAutorizados
from scripts.modelo_ontologia import load_model
from scripts.validar_integridade_pedidos import validate_requests
from tests.test_servicos_atualizacao import Store

class RequestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory();cls.addClassCleanup(tmp.cleanup)
        cls.c=Contas(Path(tmp.name)/'contas.sqlite3'); cls.pw='Synthetic-only-8a-password'
        cls.c.bootstrap('admin',cls.pw);cls.admin=cls.c.login('admin',cls.pw)
        cls.tokens=[]
        for name,role in [('alice','utilizador'),('bob','utilizador'),('manager','responsavel_horarios')]:
            cls.c.criar(cls.admin,name,cls.pw,[role]);cls.tokens.append(cls.c.login(name,cls.pw))
        cls.a,cls.b,cls.m=cls.tokens
    def setUp(self):
        self.s=Store();self.g=self.s.ds.default_graph;seed,self.rooms,self.vs,self.lessons,self.o=seed_fixture()
        for t in seed:self.g.add(t)
        self.seed=set(self.g);self.svc=Pedidos(self.c,self.s)
    def submit(self,token=None,**kw):
        return self.svc.submeter(token or self.a,str(self.vs[1]),str(self.lessons[1]),motivo=kw.pop('motivo','Ruído'),**kw)
    def cancel(self,r,token=None,etag=None):
        return self.svc.cancelar(token or self.a,r['pedido'],etag=etag or r['etag'],motivo='Resolvido')
    def check_integrity(self):
        g=load_model()
        for t in self.g:g.add(t)
        self.assertEqual(validate_requests(g),[])
        self.assertEqual({t for t in self.g if t[0] in {x[0] for x in self.seed}},self.seed)
    def test_submit_cancel(self):
        r=self.submit(sala_pretendida=str(self.rooms[2]));self.assertEqual(r['estado'],'pendente');self.assertEqual(r['sala_original'],str(self.rooms[1]));self.assertEqual(r['ocorrencia'],str(self.o));self.assertEqual(len(r['historico']),1)
        z=self.cancel(r);self.assertEqual(z['estado'],'cancelado');self.assertEqual(len(z['historico']),2);self.assertNotEqual(r['etag'],z['etag']);self.check_integrity();self.assertEqual(self.s.calls.count('update'),2)
    def test_duplicate_and_resubmit(self):
        r=self.submit();
        with self.assertRaises(ConflitoAtualizacao):self.submit()
        self.submit(self.b); self.cancel(r);self.submit();self.check_integrity()
    def test_denial_before_query(self):
        for t,err in ((None,NaoAutenticado),(self.admin,NaoAutorizado)):
            with self.assertRaises(err):self.svc.submeter(t,str(self.vs[1]),str(self.lessons[1]),motivo='x')
        self.assertEqual(self.s.calls,[])
    def test_invalid_inputs(self):
        for why in ('','x\n','x'*1001):
            with self.assertRaises(ValueError):self.submit(motivo=why)
        with self.assertRaises(ValueError):self.submit(sala_pretendida=str(self.rooms[2])+'> }')
        self.assertEqual(self.s.calls,[])
    def test_scope_and_preferred(self):
        for v,a in [(self.vs[0],self.lessons[0]),(self.vs[1],self.lessons[0])]:
            with self.assertRaises(ConflitoAtualizacao):self.svc.submeter(self.a,str(v),str(a),motivo='x')
        for room in (self.rooms[1],ADS.inexistente):
            with self.assertRaises(ConflitoAtualizacao):self.submit(sala_pretendida=str(room))
        self.assertNotIn('update',self.s.calls)
    def test_ambiguous_room_active_identity(self):
        a=self.lessons[1]; self.g.add((a,ADS.ocorreEm,self.rooms[2]))
        with self.assertRaises(ConflitoAtualizacao):self.submit()
        self.g.remove((a,ADS.ocorreEm,self.rooms[2]));self.g.set((self.vs[2],ADS.estadoVersao,VIGOR))
        with self.assertRaises(ConflitoAtualizacao):self.submit()
        self.assertNotIn('update',self.s.calls)
    def test_invalid_time_or_semester(self):
        a=self.lessons[1];old=self.g.value(a,ADS.horaFim);self.g.set((a,ADS.horaFim,Literal('08:00:00',datatype=XSD.time)))
        with self.assertRaises(ConflitoAtualizacao):self.submit()
        self.g.set((a,ADS.horaFim,old));self.g.set((a,ADS.emSemestre,ADS.inexistente))
        with self.assertRaises(ConflitoAtualizacao):self.submit()
        self.assertNotIn('update',self.s.calls)
    def test_cancel_after_version_replaced(self):
        r=self.submit();self.g.set((self.vs[1],ADS.estadoVersao,ADS['estado-arquivada']));self.g.set((self.vs[2],ADS.estadoVersao,VIGOR))
        self.assertEqual(self.cancel(r)['estado'],'cancelado')
    def test_concurrent_duplicate(self):
        # Simula a submissão por outra sessão do mesmo autor antes da escrita.
        first=Store()
        for t in self.seed:first.ds.default_graph.add(t)
        other=Pedidos(self.c,first).submeter(self.a,str(self.vs[1]),str(self.lessons[1]),motivo='Primeiro')
        def add():
            for t in first.ds.default_graph:self.g.add(t)
        self.s.before_update=add
        with self.assertRaises(ConflitoAtualizacao):self.submit()
        self.assertEqual({str(x) for x in self.g.subjects(RDF.type,ADS.PedidoMudancaSala)},{other['pedido']})
    def test_cancel_other_and_stale(self):
        r=self.submit()
        for t in (self.b,self.m):
            with self.assertRaises(NaoAutorizado):self.cancel(r,t)
        with self.assertRaises(ConflitoAtualizacao):self.cancel(r,etag='0'*64)
        self.cancel(r)
        with self.assertRaises(NaoAutorizado):self.cancel(r)
        self.assertEqual(self.s.calls.count('update'),2)
    def test_concurrent_origin(self):
        self.s.before_update=lambda:self.g.set((self.vs[1],ADS.estadoVersao,ADS['estado-arquivada']))
        with self.assertRaises(ConflitoAtualizacao):self.submit()
        self.assertFalse(list(self.g.subjects(RDF.type,ADS.PedidoMudancaSala)))
    def test_concurrent_request(self):
        r=self.submit();node=URIRef(r['pedido']);self.s.before_update=lambda:self.g.set((node,ADS.motivoPedido,Literal('alterado')))
        with self.assertRaises(ConflitoAtualizacao):self.cancel(r)
        self.assertEqual(self.g.value(node,ADS.estadoMudancaSala),PENDENTE)
        self.assertEqual(len(set(self.g.subjects(RDF.type,ADS.EventoPedido))),1)
    def test_failure_no_retry(self):
        self.s.fail=True
        with self.assertRaises(EscritaIncerta):self.submit()
        self.assertEqual(self.s.calls.count('update'),1);self.assertEqual(set(self.g),self.seed)
    def test_post_commit_failure(self):
        ask=self.s.ask
        def fail(q):
            if 'update' in self.s.calls: raise OSError('synthetic read failure')
            return ask(q)
        self.s.ask=fail
        with self.assertRaises(EscritaIncerta):self.submit()
        self.assertEqual(self.s.calls.count('update'),1)
        self.assertEqual(len(set(self.g.subjects(RDF.type,ADS.PedidoMudancaSala))),1)
    def test_collision_named_graph(self):
        code='a'*32;node=ADS['pedido-mudanca-sala-'+code]
        self.s.ds.graph(ADS.extra).add((ADS.existing,ADS.link,node))
        with patch('scripts.servicos_pedidos.uuid4',return_value=SimpleNamespace(hex=code)):
            with self.assertRaises(ConflitoAtualizacao):self.submit()
        self.assertNotIn('update',self.s.calls)
    def test_inverse_room(self):
        a=self.lessons[1];r=self.rooms[1];self.g.remove((a,ADS.ocorreEm,r));self.g.add((r,ADS.recebeAula,a))
        result=self.submit();self.assertEqual(result['sala_original'],str(r));self.assertEqual(self.cancel(result)['estado'],'cancelado')
    def test_event_tamper(self):
        r=self.submit();e=URIRef(r['historico'][0]['evento']);self.g.set((e,ADS.novoEstadoEvento,CANCELADO))
        with self.assertRaises(ConflitoAtualizacao):self.cancel(r)
        self.assertEqual(self.s.calls.count('update'),1)
    def test_session_recheck(self):
        t=self.c.login('alice',self.pw);ask=self.s.ask
        def revoke(q):
            r=ask(q);self.c.logout(t);return r
        self.s.ask=revoke
        with self.assertRaises(NaoAutenticado):self.submit(t)
        self.assertNotIn('update',self.s.calls)
    def test_list_filters_facade(self):
        svc=ServicosAutorizados(self.c,self.s);r=svc.submeter_pedido(self.a,str(self.vs[1]),str(self.lessons[1]),motivo='x')
        self.submit(self.b);svc.cancelar_pedido(self.a,r['pedido'],etag=r['etag'],motivo='resolvido')
        self.assertEqual(svc.consultar_pedido(self.m,r['pedido'])['estado'],'cancelado')
        with self.assertRaises(NaoAutorizado):svc.consultar_pedido(self.b,r['pedido'])
        self.assertEqual(len(svc.listar_pedidos(self.a)['itens']),1)
        self.assertEqual(len(svc.listar_pedidos(self.m)['itens']),2)
        self.assertTrue(svc.listar_pedidos(self.m,limite=1)['tem_seguinte']);self.assertEqual(len(svc.listar_pedidos(self.a,meus=True)['itens']),1);self.assertEqual(len(svc.listar_pedidos(self.m,estado='pendente')['itens']),1)
        with self.assertRaises(ValueError):svc.listar_pedidos(self.a,limite=201)
    def test_demo_and_nonempty_guard(self):
        s=Store();r=verify(s);self.assertEqual(r['diagnosticos_pedidos'],0);self.assertEqual(r['eventos'],3)
        n=s.calls.count('update')
        with self.assertRaises(ValueError):verify(s)
        self.assertEqual(s.calls.count('update'),n)
