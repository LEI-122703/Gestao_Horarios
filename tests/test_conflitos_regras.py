"""Conflitos por recurso, identidade, cobertura e isolamento."""
import unittest
from rdflib import Graph, Literal, RDF, RDFS, XSD
from scripts.motor_regras import ADS, evaluate, load_snapshot, summarize

V=ADS.v

def add(g,key,start='10:00:00',end='11:30:00',day='2022-10-10',room='S',turma='T1',uc=None,course='C1',turn=None,version=V,dispensa=False):
    a,o,t,u,c=(ADS[x] for x in ('a'+key,'o'+key,turn or 'turn'+key,uc or 'U'+key,course))
    for node,cls in ((version,ADS.VersaoHorario),(a,ADS.Aula),(o,ADS.OcorrenciaAula),(t,ADS.Turno),(u,ADS.UnidadeCurricular),(c,ADS.Curso)):
        g.add((node,RDF.type,cls))
    for s,p,v in ((a,ADS.pertenceAVersao,version),(a,ADS.representaOcorrencia,o),(a,ADS.temTurno,t),(t,ADS.eDeUnidade,u),(t,ADS.pertenceACurso,c)):
        g.add((s,p,v))
    if turma is not None:
        n=ADS['turma'+key];g.add((n,RDF.type,ADS.Turma));g.add((n,RDFS.label,Literal(turma)));g.add((a,ADS.temTurma,n))
    if room is not None:
        g.add((ADS[room],RDF.type,ADS.Sala));g.add((a,ADS.ocorreEm,ADS[room]))
    if dispensa:g.add((a,ADS.caracteristicaPedida,Literal('Não necessita de sala')))
    for p,value,typ in ((ADS.dataAula,day,XSD.date),(ADS.horaInicio,start,XSD.time),(ADS.horaFim,end,XSD.time)):
        if value is not None:g.add((a,p,Literal(value,datatype=typ)))
    return a

def run(g,rule):return evaluate(load_snapshot(g,V),[rule])[rule]
def pairs(rows):return [r for r in rows if r.evidencia['unidade']=='par']

class ConflictTests(unittest.TestCase):
    def test_adjacent_no_overlap(self):
        g=Graph();add(g,'1',turn='turn',uc='U');add(g,'2','11:30:00','13:00:00',turn='turn',uc='U')
        for rule in ('R03','R04','R06'):
            self.assertEqual([r.estado for r in run(g,rule)],['Conforme']*2)
    def test_nested_and_multiple_pairs(self):
        g=Graph();a=add(g,'1',end='14:00:00');b=add(g,'2','11:00:00','12:00:00');c=add(g,'3','12:00:00','13:00:00')
        for rule in ('R03','R04'):
            p=pairs(run(g,rule));self.assertEqual({frozenset(r.aulas) for r in p},{frozenset((a,b)),frozenset((a,c))});self.assertTrue(all(r.estado=='Violação' and r.evidencia['sobreposicao_segundos']==3600 for r in p))
    def test_identical_and_same_uc(self):
        g=Graph();add(g,'1',turn='turn',uc='U');add(g,'2',turn='turn',uc='U')
        for rule in ('R03','R04','R06'):
            p=pairs(run(g,rule));self.assertEqual(len(p),1);self.assertEqual(p[0].estado,'Indeterminado');self.assertEqual(len(p[0].ocorrencias),2)
    def test_crosslisted_possible_shared_session(self):
        g=Graph();add(g,'1');add(g,'2')
        self.assertEqual(pairs(run(g,'R04'))[0].estado,'Indeterminado')
        g.set((ADS.a2,ADS.ocorreEm,ADS.other));g.add((ADS.other,RDF.type,ADS.Sala))
        self.assertEqual(pairs(run(g,'R04'))[0].estado,'Violação')
    def test_turn_context_and_version(self):
        g=Graph();add(g,'1',turn='turn',uc='U');add(g,'2','11:00:00','12:00:00',turn='turn',uc='U');add(g,'3',turn='other',uc='U');add(g,'4',turn='turn',uc='U',day='2022-10-11');add(g,'5',turn='turn',uc='U',version=ADS.v2)
        p=pairs(run(g,'R06'));self.assertEqual(len(p),1);self.assertEqual(p[0].estado,'Violação');self.assertEqual(p[0].evidencia['sobreposicao_segundos'],1800)
    def test_room_scope_and_dispensa(self):
        g=Graph();add(g,'1',room=None,dispensa=True);add(g,'2',room=None);add(g,'3',dispensa=True);add(g,'4','11:00:00','12:00:00');add(g,'5',room='S2')
        r=run(g,'R03');self.assertEqual(len(pairs(r)),1);self.assertEqual(pairs(r)[0].estado,'Violação');self.assertEqual({x.aulas[0]:x.estado for x in r if x.evidencia['unidade']=='aula'},{ADS.a1:'Não aplicável',ADS.a2:'Indeterminado',ADS.a5:'Conforme'})
    def test_multiturma_pair_dedup(self):
        g=Graph();add(g,'1',turma='T1,T2,T2');add(g,'2','11:00:00','12:00:00',turma='T2, T1,T3')
        p=pairs(run(g,'R04'));self.assertEqual(len(p),1);self.assertEqual(p[0].estado,'Violação');self.assertEqual(p[0].evidencia['recursos'],['T1','T2'])
    def test_cross_context_never_confirmed(self):
        g=Graph();add(g,'1',course='C1');add(g,'2','11:00:00','12:00:00',course='C2');g.add((ADS.C1,RDFS.label,Literal('A,B')));g.add((ADS.C2,RDFS.label,Literal('B,C')))
        p=pairs(run(g,'R04'));self.assertEqual(len(p),1);self.assertEqual(p[0].estado,'Indeterminado');self.assertEqual(p[0].evidencia['cursos_em_comum'],['B'])
        g.set((ADS.C2,RDFS.label,Literal('D')));self.assertEqual(pairs(run(g,'R04'))[0].evidencia['cursos_em_comum'],[])
    def test_missing_and_multiple(self):
        for rule,prop in (('R03',ADS.ocorreEm),('R04',ADS.temTurma),('R06',ADS.temTurno)):
            g=Graph();a=add(g,'1');g.add((a,prop,ADS.other));self.assertEqual(run(g,rule)[0].estado,'Indeterminado')
            g.remove((a,prop,None));self.assertEqual(run(g,rule)[0].estado,'Indeterminado')
        for fields in ({'day':None},{'end':'09:00:00'},{'start':None}):
            g=Graph();add(g,'1',**fields)
            for rule in ('R03','R04','R06'):self.assertEqual(run(g,rule)[0].estado,'Indeterminado')
    def test_unknown_uc_candidate_preserved(self):
        g=Graph();add(g,'1');add(g,'2','11:00:00','12:00:00');g.remove((ADS.U1,RDF.type,None))
        p=pairs(run(g,'R04'));self.assertEqual(len(p),1);self.assertEqual(p[0].estado,'Indeterminado')
    def test_remote_and_coverage(self):
        g=Graph();add(g,'1');add(g,'2','11:00:00','12:00:00');add(g,'3',turma=None);before=set(g)
        class Remote:
            def select(self,q):return g.query(q)
        s=load_snapshot(g,V);r=evaluate(s,['R03','R04','R06']);self.assertEqual(r,evaluate(load_snapshot(Remote(),V),['R03','R04','R06']));self.assertEqual(before,set(g))
        d=summarize(s,r)['R04_detalhe'];self.assertEqual(d['pares_violacao'],1);self.assertEqual(d['aulas_distintas_em_violacao'],2);self.assertEqual(d['aulas_nao_avaliaveis'],1)
        for rows in r.values():self.assertEqual({a for row in rows for a in row.aulas},{a.iri for a in s.aulas})
