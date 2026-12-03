import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from rdflib import Dataset, Literal, RDF, XSD
from scripts.autenticacao import Contas,NaoAutorizado,NaoAutenticado
from scripts.servicos_atualizacao import ADS,AUD,REG,Atualizacoes,ConflitoAtualizacao,EscritaIncerta,DRAFT,PROPOSAL
from scripts.servicos_autorizados import ServicosAutorizados

V,H,A,O,S,S2,P,Q=(ADS['5d-demo-'+x] for x in ('v','h','a','o','s','s2','p','q'))
class Store:
    def __init__(self): self.ds=Dataset(); self.calls=[]; self.before_update=None; self.fail=False
    def select(self,q): self.calls.append('select'); return self.ds.query(q)
    def ask(self,q): self.calls.append('ask'); return bool(self.ds.query(q))
    def update(self,q):
        self.calls.append('update')
        if self.before_update: self.before_update()
        if self.fail: raise OSError('synthetic failure')
        self.ds.update(q)

class UpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory(); cls.addClassCleanup(cls.tmp.cleanup)
        cls.c=Contas(Path(cls.tmp.name)/'accounts.sqlite3'); pw='Synthetic-only-5d-password'
        cls.c.bootstrap('admin',pw); cls.admin=cls.c.login('admin',pw)
        cls.owner=cls.c.criar(cls.admin,'owner',pw,['utilizador']); cls.t=cls.c.login('owner',pw)
        cls.c.criar(cls.admin,'other',pw,['utilizador']); cls.other=cls.c.login('other',pw)
        cls.c.criar(cls.admin,'manager',pw,['responsavel_horarios']); cls.manager=cls.c.login('manager',pw)
    def setUp(self):
        self.s=Store(); self.g=self.s.ds.default_graph; self.author=ADS[str(self.owner).split('#')[-1]]
        for n,c in [(V,ADS.VersaoHorario),(H,ADS.Horario),(A,ADS.Aula),(O,ADS.OcorrenciaAula),(S,ADS.Sala),(S2,ADS.Sala),(P,ADS.Professor),(Q,ADS.Professor),(self.author,ADS.Pessoa)]: self.g.add((n,RDF.type,c))
        for t in [(V,ADS.tipoVersao,PROPOSAL),(V,ADS.estadoVersao,DRAFT),(self.author,ADS.criouVersao,V),(H,ADS.temVersao,V),(V,ADS.incluiAulaNaVersao,A),(A,ADS.representaOcorrencia,O),(H,ADS.incluiAula,A),(S,ADS.recebeAula,A),(A,ADS.ocorreEm,S),(A,ADS.horaInicio,Literal('10:00:00',datatype=XSD.time)),(A,ADS.horaFim,Literal('11:30:00',datatype=XSD.time)),(A,ADS.dataAula,Literal('2022-10-10',datatype=XSD.date)),(A,ADS.caracteristicaReal,Literal('Sala antiga')),(A,ADS.lotacaoReportada,Literal(20)),(P,ADS.leciona,A),(A,ADS.lecionadaPor,P)]: self.g.add(t)
        self.svc=Atualizacoes(self.c,self.s)
    def etag(self,t=None): return self.svc.estado(t or self.t,str(V),str(A))['etag']
    def update(self,changes,token=None,etag=None): return self.svc.atualizar(token or self.t,str(V),str(A),etag=etag or self.etag(token),alteracoes=changes)
    def audit(self): return list(self.s.ds.graph(REG).objects(None,AUD.dados))
    def test_room_inverse_and_old_evidence(self):
        before=set(self.g); result=self.update({'sala':str(S2)})
        self.assertIn((A,ADS.ocorreEm,S2),self.g); self.assertNotIn((S,ADS.recebeAula,A),self.g)
        self.assertFalse(list(self.g.objects(A,ADS.caracteristicaReal))); self.assertFalse(list(self.g.objects(A,ADS.lotacaoReportada)))
        self.assertEqual(len(before-set(self.g)),4); self.assertEqual(len(set(self.g)-before),1)
        self.assertEqual(result['etag'],self.etag()); self.assertEqual(len(self.audit()),1)
        payload=json.loads(str(self.audit()[0])); self.assertEqual(payload['ator'],str(self.author)); self.assertEqual(payload['etag_novo'],result['etag'])
    def test_interval_preserves_date_and_occurrence(self):
        self.update({'inicio':'14:00','fim':'15:30'}); self.assertEqual(str(self.g.value(A,ADS.horaInicio)),'14:00:00')
        self.assertEqual(str(self.g.value(A,ADS.dataAula)),'2022-10-10'); self.assertEqual(self.g.value(A,ADS.representaOcorrencia),O)
    def test_teacher_assignment_and_removal(self):
        self.update({'docentes':[str(P),str(Q)]},self.manager)
        self.assertEqual(set(self.g.objects(A,ADS.lecionadaPor)),{P,Q}); self.assertNotIn((P,ADS.leciona,A),self.g)
        self.update({'docentes':[]},self.manager); self.assertFalse(list(self.g.objects(A,ADS.lecionadaPor))); self.assertEqual(len(self.audit()),2)
    def test_denial_before_source(self):
        for token,err,change in [(None,NaoAutenticado,{'sala':str(S2)}),(self.admin,NaoAutorizado,{'sala':str(S2)}),(self.t,NaoAutorizado,{'docentes':[str(Q)]})]:
            with self.assertRaises(err): self.svc.atualizar(token,str(V),str(A),etag='0'*64,alteracoes=change)
        self.assertEqual(self.s.calls,[])
    def test_ownership(self):
        etag=self.etag(); before=set(self.g)
        for t in (self.other,self.manager):
            with self.assertRaises(NaoAutorizado): self.update({'sala':str(S2)},t,etag)
        self.assertEqual(before,set(self.g)); self.assertNotIn('update',self.s.calls)
    def test_historical_and_published(self):
        for st in ('estado-arquivada','estado-em-vigor','estado-proposta'):
            self.g.set((V,ADS.estadoVersao,ADS[st])); before=set(self.g)
            with self.assertRaises(NaoAutorizado): self.update({'sala':str(S2)},etag='0'*64)
            self.assertEqual(before,set(self.g))
        self.g.set((V,ADS.estadoVersao,DRAFT)); self.g.set((V,ADS.tipoVersao,ADS['tipo-original-importada']))
        with self.assertRaises(NaoAutorizado): self.update({'sala':str(S2)},etag='0'*64)
        self.assertNotIn('update',self.s.calls)
    def test_invalid_inputs(self):
        etag=self.etag()
        for change in ({'data':'2022-10-11'},{'inicio':'12:00'},{'inicio':'12:00','fim':'11:00'},{'sala':str(S)+' > }'},{'docentes':[str(P),str(P)]}):
            with self.assertRaises(ValueError): self.update(change,self.manager if 'docentes' in change else self.t,etag)
        for change,t in [({'sala':str(P)},self.t),({'docentes':[str(S)]},self.manager)]:
            with self.assertRaises(ConflitoAtualizacao): self.update(change,t,etag)
        self.assertNotIn('update',self.s.calls)
    def test_stale_and_concurrent_state(self):
        etag=self.etag(); self.update({'sala':str(S2)},etag=etag)
        with self.assertRaises(ConflitoAtualizacao): self.update({'inicio':'12:00','fim':'13:00'},etag=etag)
        etag=self.etag(); self.s.before_update=lambda:self.g.set((V,ADS.estadoVersao,ADS['estado-proposta']))
        with self.assertRaises(ConflitoAtualizacao): self.update({'inicio':'12:00','fim':'13:00'},etag=etag)
        self.assertEqual(len(self.audit()),1); self.assertEqual(str(self.g.value(A,ADS.horaInicio)),'10:00:00')
    def test_evaluated_or_materialized_violation(self):
        for graph in (self.g,self.s.ds.graph(ADS['5d-demo-eval'])):
            triple=(ADS['5d-demo-run'],ADS.execucaoDaVersao,V); graph.add(triple)
            with self.assertRaises(ConflitoAtualizacao): self.etag()
            graph.remove(triple)
        self.g.add((ADS['5d-demo-violation'],ADS.violacaoDaAula,A))
        with self.assertRaises(ConflitoAtualizacao): self.etag()
    def test_ambiguous_identity(self):
        self.g.add((A,ADS.pertenceAVersao,ADS['5d-demo-v-other']))
        with self.assertRaises(ConflitoAtualizacao): self.etag()
        self.g.remove((A,ADS.pertenceAVersao,None)); self.g.add((ADS['5d-demo-a-other'],ADS.pertenceAVersao,V)); self.g.add((ADS['5d-demo-a-other'],ADS.representaOcorrencia,O))
        with self.assertRaises(ConflitoAtualizacao): self.etag()
    def test_noop_and_failure(self):
        with self.assertRaises(ConflitoAtualizacao): self.update({'sala':str(S)})
        self.s.fail=True; before=set(self.g)
        with self.assertRaises(EscritaIncerta): self.update({'sala':str(S2)})
        self.assertEqual(self.s.calls.count('update'),1); self.assertEqual(before,set(self.g)); self.assertEqual(self.audit(),[])
    def test_concurrent_mutable_value(self):
        etag=self.etag(); self.s.before_update=lambda:self.g.set((A,ADS.horaInicio,Literal('09:00:00',datatype=XSD.time)))
        with self.assertRaises(ConflitoAtualizacao): self.update({'sala':str(S2)},etag=etag)
        self.assertEqual(self.g.value(A,ADS.ocorreEm),S); self.assertEqual(self.audit(),[])
    def test_inverse_only_room(self):
        self.g.remove((A,ADS.ocorreEm,S)); self.update({'sala':str(S2)})
        self.assertEqual(self.g.value(A,ADS.ocorreEm),S2); self.assertNotIn((S,ADS.recebeAula,A),self.g)
    def test_audit_failure_after_commit_is_uncertain(self):
        original=self.s.ask
        def ask(q):
            if self.s.calls.count('update') and str(REG) in q: raise OSError('synthetic read failure')
            return original(q)
        self.s.ask=ask
        with self.assertRaises(EscritaIncerta): self.update({'sala':str(S2)})
        self.assertEqual(self.s.calls.count('update'),1); self.assertEqual(len(self.audit()),1); self.assertEqual(self.g.value(A,ADS.ocorreEm),S2)
    def test_facade(self):
        svc=ServicosAutorizados(self.c,self.s)
        etag=svc.estado_edicao(self.t,str(V),str(A))['etag']
        svc.atualizar_aula(self.t,str(V),str(A),etag=etag,alteracoes={'sala':str(S2)})
        self.assertEqual(self.g.value(A,ADS.ocorreEm),S2)

if __name__=='__main__': unittest.main()
