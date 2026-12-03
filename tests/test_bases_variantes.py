import unittest
from rdflib import Graph, RDF, Literal, XSD
from scripts.bases_variantes import ADS, inspect, plan, BaseInvalida
from scripts.versoes_horarios import ORIGINAL, ARQUIVADA

V,H,Y,S,A,B,O,P=(ADS['6a-test-'+k] for k in ('v','h','y','s','a','b','o','p'))


def fixture(unknown=False):
    g=Graph()
    for node,cls in ((V,'VersaoHorario'),(H,'Horario'),(Y,'AnoLetivo'),(S,'Semestre'),
                     (A,'Aula'),(B,'Aula'),(O,'OcorrenciaAula'),(P,'OcorrenciaAula')):
        g.add((node,RDF.type,ADS[cls]))
    for triple in [(V,ADS.tipoVersao,ORIGINAL),(V,ADS.estadoVersao,ARQUIVADA),
                   (H,ADS.temVersao,V),(V,ADS.identificadorVersao,Literal('original')),
                   (H,ADS.referenteAAnoLetivo,Y),(Y,ADS.codigoAnoLetivo,Literal('2022/2023')),
                   (S,ADS.pertenceAAnoLetivo,Y),(S,ADS.numeroSemestre,Literal(1)),
                   (A,ADS.pertenceAVersao,V),(V,ADS.incluiAulaNaVersao,B),
                   (A,ADS.pertenceAHorario,H),(H,ADS.incluiAula,B),
                   (A,ADS.representaOcorrencia,O),(P,ADS.temRepresentacao,B)]: g.add(triple)
    if unknown:
        g.add((H,RDF.type,ADS.HorarioImportacaoIndeterminada))
    else:
        g.add((H,ADS.referenteASemestre,S))
        for a in (A,B):
            g.add((a,ADS.emSemestre,S)); g.add((a,ADS.dataAula,Literal('2022-10-10',datatype=XSD.date)))
    return g

class Remote:
    def __init__(self,g): self.g=g; self.calls=[]
    def select(self,q): self.calls.append(q); return self.g.query(q)
    def update(self,q): raise AssertionError('Escrita proibida')

class BaseTests(unittest.TestCase):
    def setUp(self): self.g=fixture()
    def test_inspection_no_writes_inverse_and_fingerprint(self):
        before=set(self.g); remote=Remote(self.g)
        local=inspect(self.g,V); other=inspect(remote,V)
        self.assertEqual(local,other); self.assertEqual(local.sha256,other.sha256)
        self.assertEqual(local.resumo()['aulas'],2); self.assertEqual(local.numero_semestre,1)
        self.assertEqual({m.ocorrencia for m in local.membros},{O,P}); self.assertEqual(before,set(self.g))
        self.assertEqual(len(remote.calls),6)
    def test_independent_plans(self):
        base=inspect(self.g,V); a=plan(base,ADS['6a-test-va']); b=plan(base,ADS['6a-test-vb'])
        self.assertEqual(a,plan(base,ADS['6a-test-va']))
        self.assertEqual({x[0] for x in a},{O,P}); self.assertEqual({x[1] for x in a},{A,B})
        self.assertFalse({x[2] for x in a}&({x[2] for x in b}|{A,B}))
        with self.assertRaises(BaseInvalida): plan(base,V)
    def test_unknown_not_eligible(self):
        base=inspect(fixture(True),V)
        self.assertEqual(base.resumo()['sem_data'],2); self.assertFalse(base.elegivel)
        with self.assertRaises(BaseInvalida): plan(base,ADS['6a-test-va'])
    def test_invalid_version_and_injection(self):
        remote=Remote(self.g)
        with self.assertRaises(ValueError): inspect(remote,str(V)+' > }')
        self.assertFalse(remote.calls)
        for state in ('estado-rascunho','estado-em-vigor','estado-proposta'):
            self.g.set((V,ADS.estadoVersao,ADS[state]))
            with self.assertRaises(BaseInvalida): inspect(self.g,V)
    def test_original_unique_and_origin(self):
        self.g.add((V,ADS.derivaDeVersao,ADS.other))
        with self.assertRaises(BaseInvalida): inspect(self.g,V)
        self.g.remove((V,ADS.derivaDeVersao,None)); self.g.add((ADS.other,ADS.versaoDe,H)); self.g.add((ADS.other,ADS.tipoVersao,ORIGINAL))
        with self.assertRaises(BaseInvalida): inspect(self.g,V)
    def test_membership_ambiguous(self):
        for triple in ((A,ADS.pertenceAVersao,ADS.other),(A,ADS.pertenceAHorario,ADS.other),(A,ADS.representaOcorrencia,P)):
            self.g.add(triple)
            with self.assertRaises(BaseInvalida): inspect(self.g,V)
            self.g.remove(triple)
    def test_duplicate_occurrence_and_missing_type(self):
        self.g.remove((P,ADS.temRepresentacao,B)); self.g.add((B,ADS.representaOcorrencia,O))
        with self.assertRaises(BaseInvalida): inspect(self.g,V)
        self.g=fixture(); self.g.remove((P,RDF.type,ADS.OcorrenciaAula))
        with self.assertRaises(BaseInvalida): inspect(self.g,V)
    def test_missing_membership_fields(self):
        self.g.remove((B,RDF.type,ADS.Aula))
        with self.assertRaises(BaseInvalida): inspect(self.g,V)
        self.g=fixture(); self.g.remove((A,ADS.representaOcorrencia,O))
        with self.assertRaises(BaseInvalida): inspect(self.g,V)
    def test_semester_and_date_guard(self):
        for triple in ((S,ADS.pertenceAAnoLetivo,ADS.other),(A,ADS.emSemestre,ADS.other)):
            self.g.add(triple)
            with self.assertRaises(BaseInvalida): inspect(self.g,V)
            self.g.remove(triple)
        self.g.set((A,ADS.dataAula,Literal('2023-03-01',datatype=XSD.date)))
        with self.assertRaises(BaseInvalida): inspect(self.g,V)
    def test_fingerprint_identity_scope_not_quality(self):
        first=inspect(self.g,V).sha256
        self.g.add((A,ADS.ocorreEm,ADS.room)); self.assertEqual(inspect(self.g,V).sha256,first)
        self.g.set((A,ADS.dataAula,Literal('2022-10-11',datatype=XSD.date)))
        self.assertNotEqual(inspect(self.g,V).sha256,first)
    def test_historical_sample(self):
        from scripts.gerar_ontologia import build_ontology, ROOT
        p=ROOT/'data/sample'; g,n,_=build_ontology(p/'horarios.csv',p/'salas.csv',limite=100)
        b=inspect(g,ADS['versaohorario-csv-iscte-2022-2023-s1-original'])
        self.assertEqual(b,inspect(Remote(g),b.versao))
        self.assertEqual(len(b.membros),n); self.assertEqual(n,100)
        self.assertEqual(len(plan(b,ADS['6a-test-nova'])),100)

if __name__=='__main__': unittest.main()
