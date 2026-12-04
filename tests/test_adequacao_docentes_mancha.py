"""R05/R08/R09: cenários isolados e políticas explícitas."""
import tempfile,unittest
from pathlib import Path
from rdflib import Graph,Literal,RDF,RDFS,XSD
from scripts.motor_regras import ADS,load_snapshot,evaluate,load_catalog,load_window,summarize
from tests.test_conflitos_regras import add,V

class RemainingRulesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'salas.csv'
        self.path.write_text('Edifício;Nome sala;Capacidade Normal;Capacidade Exame;Nº características;A;B\nE;S;20;10;1;X;\n',encoding='utf-8')
        self.catalog=load_catalog(self.path)
    def room(self,req='A',**kw):
        g=Graph();a=add(g,'1',**kw);g.add((a,ADS.caracteristicaPedida,Literal(req)))
        g.add((ADS.S,RDFS.label,Literal('S')));g.add((ADS.S,ADS.temCaracteristica,ADS.fa));g.add((ADS.fa,RDF.type,ADS.CaracteristicaSala));g.add((ADS.fa,RDFS.label,Literal('A')))
        return g,a
    def r05(self,g,catalog=True): return evaluate(load_snapshot(g,V),['R05'],catalog=self.catalog if catalog is True else catalog)['R05'][0]
    def test_exact_and_absent(self):
        g,a=self.room();self.assertEqual(self.r05(g).estado,'Conforme');g.set((a,ADS.caracteristicaPedida,Literal('B')));self.assertEqual(self.r05(g).estado,'Violação')
        self.assertEqual(self.r05(g,None).estado,'Indeterminado')
    def test_reported_conflict(self):
        g,a=self.room('B');g.add((a,ADS.caracteristicaReal,Literal('B, outra')));self.assertEqual(self.r05(g).evidencia['codigo'],'evidencia_contraditoria')
    def test_dispensa_and_missing(self):
        for room in (None,'S'):
            g,a=self.room('Não necessita de sala',room=room);self.assertEqual(self.r05(g).estado,'Não aplicável')
        g,a=self.room(room=None);self.assertEqual(self.r05(g).estado,'Indeterminado')
        g,a=self.room();g.remove((a,ADS.caracteristicaPedida,None));self.assertEqual(self.r05(g).estado,'Indeterminado')
    def test_mapping_explicit(self):
        g,a=self.room('AB');self.assertEqual(self.r05(g).evidencia['codigo'],'sem_mapeamento')
        self.assertEqual(self.r05(g,load_catalog(self.path,{'AB':['A','B']})).estado,'Conforme')
        for mapping in ({'AB':['C']},{'A':['B']},{'AB':[]},['A']):
            with self.assertRaises(ValueError):load_catalog(self.path,mapping)
    def test_catalog_mismatch(self):
        g,a=self.room();g.remove((ADS.S,ADS.temCaracteristica,None));self.assertEqual(self.r05(g).evidencia['codigo'],'catalogo_divergente')
        g,a=self.room();g.set((ADS.S,RDFS.label,Literal('fora')));self.assertEqual(self.r05(g).evidencia['codigo'],'sala_fora_catalogo')
    def test_invalid_catalog(self):
        self.path.write_text(self.path.read_text().replace(';X;',';?;'),encoding='utf-8')
        with self.assertRaises(ValueError):load_catalog(self.path)
    def teacher(self,g,a,p=ADS.p,inverse=False):
        g.add((p,RDF.type,ADS.Professor));g.add((p,ADS.leciona,a) if inverse else (a,ADS.lecionadaPor,p))
    def r08(self,g):return evaluate(load_snapshot(g,V),['R08'])['R08']
    def test_direct_teachers_overlap_dedup(self):
        g=Graph();a=add(g,'1');b=add(g,'2','11:00:00','12:00:00');
        for p in (ADS.p,ADS.q):self.teacher(g,a,p);self.teacher(g,b,p,True)
        rows=self.r08(g);self.assertEqual(len(rows),1);self.assertEqual(rows[0].estado,'Violação');self.assertEqual(len(rows[0].evidencia['recursos']),2)
    def test_missing_and_turn_not_assignment(self):
        g=Graph();a=add(g,'1');b=add(g,'2','11:00:00','12:00:00');self.teacher(g,a);g.add((ADS.turn2,ADS.turnoLecionadoPor,ADS.p));g.add((ADS.p,ADS.associadoAUnidade,ADS.U2))
        self.assertEqual({r.estado for r in self.r08(g)},{'Indeterminado'})
    def test_adjacent_scope_and_shared(self):
        g=Graph();a=add(g,'1');b=add(g,'2','11:30:00','12:00:00');c=add(g,'3',version=ADS.v2)
        for i in (a,b,c):self.teacher(g,i)
        self.assertEqual([r.estado for r in self.r08(g)],['Conforme']*2)
        g.set((b,ADS.horaInicio,Literal('10:00:00',datatype=XSD.time)));g.set((b,ADS.horaFim,Literal('11:30:00',datatype=XSD.time)));self.assertEqual(self.r08(g)[0].estado,'Indeterminado')
    def test_partial_assignment_preserves_conflict(self):
        g=Graph();a=add(g,'1');b=add(g,'2','11:00:00','12:00:00');self.teacher(g,a);self.teacher(g,b);g.add((b,ADS.lecionadaPor,ADS.invalid))
        r=self.r08(g);self.assertEqual(len(r),1);self.assertEqual(r[0].estado,'Violação');self.assertEqual(r[0].evidencia['atribuicoes_incompletas'],[str(b)])
    def window(self,days,version=V):return load_window({'versao':str(version),'identificador':'sintetica','dias':days})
    def test_window_boundaries_and_breaks(self):
        g=Graph();a=add(g,'1');s=load_snapshot(g,V)
        def state(days):return evaluate(s,['R09'],window=self.window(days))['R09'][0].estado
        self.assertEqual(state({'1':[['10:00:00','11:30:00']]}),'Conforme')
        self.assertEqual(state({'1':[['10:00:00','11:00:00'],['11:00:00','11:30:00']]}),'Conforme')
        self.assertEqual(state({'1':[['10:00:00','10:30:00'],['11:00:00','11:30:00']]}),'Violação')
        self.assertEqual(state({'1':[]}),'Violação');self.assertEqual(state({}),'Indeterminado')
    def test_window_missing_scope_invalid(self):
        g=Graph();a=add(g,'1');s=load_snapshot(g,V)
        self.assertEqual(evaluate(s,['R09'])['R09'][0].estado,'Indeterminado')
        self.assertEqual(evaluate(s,['R09'],window=self.window({'1':[]},ADS.v2))['R09'][0].estado,'Indeterminado')
        for days in ({'0':[]},{'1':[['11:00:00','10:00:00']]},{'1':[['10:00:00','12:00:00'],['11:00:00','13:00:00']]}):
            with self.assertRaises(ValueError):self.window(days)
    def test_remote_no_writes(self):
        g,a=self.room();b=add(g,'2','11:00:00','12:00:00');self.teacher(g,a);self.teacher(g,b, inverse=True);before=set(g)
        class Remote:
            def select(self,q):return g.query(q)
        kwargs={'catalog':self.catalog,'window':self.window({'1':[['09:00:00','12:00:00']]})}
        local=load_snapshot(g,V);remote=load_snapshot(Remote(),V)
        self.assertEqual(evaluate(local,**kwargs),evaluate(remote,**kwargs));self.assertEqual(set(g),before)
        self.assertEqual(len(summarize(local,evaluate(local,**kwargs))['regras']),9)
    def test_isolated_demo(self):
        from tests.support.cenarios_regras import demo
        report=demo();counts=report['resumo']['regras']
        self.assertEqual(counts['R08'],{'Conforme':1,'Violação':1,'Indeterminado':0,'Não aplicável':0})
        self.assertEqual(counts['R09'],{'Conforme':2,'Violação':1,'Indeterminado':0,'Não aplicável':0})
        self.assertEqual(report['resumo']['R08_detalhe']['aulas_distintas_em_violacao'],2)
