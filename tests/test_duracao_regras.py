"""R02: blocos, identidade contextual, limites e lacunas."""
import unittest
from rdflib import Graph, Literal, RDF, RDFS, XSD
from scripts.motor_regras import ADS, evaluate, load_snapshot, summarize

V=ADS.v

def add(g, key, start='10:00:00', end='11:30:00', turma='T1', uc='U1', course='C1', day='2022-10-10', turn=None, version=V):
    a,o,t,u,c=(ADS[x] for x in ('a'+key,'o'+key,turn or 'turn'+key,uc,course))
    for node,cls in ((version,ADS.VersaoHorario),(a,ADS.Aula),(o,ADS.OcorrenciaAula),(t,ADS.Turno),(u,ADS.UnidadeCurricular),(c,ADS.Curso)):
        g.add((node,RDF.type,cls))
    for s,p,v in ((a,ADS.pertenceAVersao,version),(a,ADS.representaOcorrencia,o),(a,ADS.temTurno,t),(t,ADS.eDeUnidade,u),(t,ADS.pertenceACurso,c)):
        g.add((s,p,v))
    if turma is not None:
        n=ADS['turma'+key];g.add((n,RDF.type,ADS.Turma));g.add((n,RDFS.label,Literal(turma,lang='pt')));g.add((a,ADS.temTurma,n))
    for p,value,typ in ((ADS.dataAula,day,XSD.date),(ADS.horaInicio,start,XSD.time),(ADS.horaFim,end,XSD.time)):
        if value is not None:g.add((a,p,Literal(value,datatype=typ)))
    return a

def run(g,limit=180,version=V):return evaluate(load_snapshot(g,version),['R02'],duration_minutes=limit)['R02']

class DurationTests(unittest.TestCase):
    def test_limit_and_revision(self):
        g=Graph();add(g,'1',end='12:00:00');add(g,'2','12:00:00','14:00:00')
        rows=run(g);self.assertEqual(len(rows),1);self.assertEqual(rows[0].estado,'Violação');self.assertEqual(rows[0].evidencia['excesso_segundos'],3600)
        self.assertEqual(len(rows[0].aulas),2);self.assertEqual(run(g,240)[0].estado,'Conforme');self.assertEqual(run(g),rows)
    def test_exact_limit_and_seconds(self):
        g=Graph();add(g,'1');a=add(g,'2','11:30:00','13:00:00');self.assertEqual(run(g)[0].estado,'Conforme')
        g.set((a,ADS.horaFim,Literal('13:00:00.000001',datatype=XSD.time)));self.assertEqual(run(g)[0].estado,'Violação')
    def test_single_long_class(self):
        g=Graph();add(g,'1',end='13:00:01');self.assertEqual(run(g)[0].estado,'Violação')
    def test_gap(self):
        g=Graph();add(g,'1',end='12:00:00');add(g,'2','12:00:01','14:00:01');self.assertEqual([r.estado for r in run(g)],['Conforme']*2)
    def test_context_date_and_version(self):
        for fields in ({'uc':'U2'},{'course':'C2'},{'day':'2022-10-11'},{'turma':'T2'},{'version':ADS.v2}):
            with self.subTest(fields=fields):
                g=Graph();add(g,'1',end='12:00:00');add(g,'2','12:00:00','14:00:00',**fields)
                self.assertTrue(all(r.estado=='Conforme' for r in run(g)));self.assertEqual(len(run(g)),1 if 'version' in fields else 2)
    def test_multiturma_and_no_double_count(self):
        g=Graph();a=add(g,'1',end='12:00:00',turma=' T1, T2, T2 ');b=add(g,'2','12:00:00','14:00:00',turma='T2,T3')
        rows=run(g);self.assertEqual(len(rows),3);viol=[r for r in rows if r.estado=='Violação'];self.assertEqual(len(viol),1);self.assertEqual(set(viol[0].aulas),{a,b});self.assertEqual(viol[0].evidencia['turma'],'T2')
        snap=load_snapshot(g,V);summary=summarize(snap,evaluate(snap,['R02']));self.assertEqual(summary['R02_detalhe']['aulas_distintas_em_violacao'],2);self.assertEqual(summary['R02_detalhe']['blocos'],3)
    def test_overlap_and_duplicates_preserved(self):
        for start,end in [('10:00:00','12:00:00'),('11:00:00','14:00:00'),('10:30:00','11:00:00')]:
            g=Graph();add(g,'1',end='12:00:00');add(g,'2',start,end);r=run(g)[0];self.assertEqual(r.estado,'Indeterminado');self.assertEqual(len(r.ocorrencias),2);self.assertEqual(r.evidencia['duracao_segundos'],14400 if end=='14:00:00' else 7200)
    def test_missing_and_invalid(self):
        for fields in ({'turma':None},{'day':None},{'start':None},{'end':'09:00:00'},{'turma':' , '}):
            g=Graph();add(g,'1',**fields);r=run(g)[0];self.assertEqual(r.estado,'Indeterminado');self.assertEqual(r.evidencia['unidade'],'aula_nao_agrupavel')
        g=Graph();a=add(g,'1');g.remove((ADS.U1,RDF.type,None));self.assertEqual(run(g)[0].estado,'Indeterminado')
    def test_invalid_limit(self):
        g=Graph();add(g,'1')
        for v in (0,-1,True,180.5,'180'):
            with self.assertRaises(ValueError):run(g,v)
    def test_projection_and_no_writes(self):
        g=Graph();add(g,'1',end='12:00:00');add(g,'2','12:00:00','14:00:00');before=set(g)
        class Remote:
            def select(self,q):return g.query(q)
        self.assertEqual(evaluate(load_snapshot(Remote(),V),['R02']),evaluate(load_snapshot(g,V),['R02']));self.assertEqual(before,set(g))
