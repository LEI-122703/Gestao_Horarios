import re
import secrets
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from rdflib import Graph, Literal, RDF, RDFS, XSD

from scripts.autenticacao import Contas, NaoAutorizado
from scripts.avaliacoes_versionadas import validate_config
from scripts.modelo_ontologia import BASE as ADS
from scripts.permissoes import Perfil
from scripts.servicos_consulta import primeira_data
from tests.test_interface_web import A, V, RecordingSource, demo_dataset
from web import create_app
from web.calendar import instant, slots
from web.environment import PARTITIONS, S2, SCOPES, Environment, initialize, scope_marker, subset
from web.jobs import Jobs
from web.operations import rule_configuration
from web.presentation import lesson_name


class ScopeTests(unittest.TestCase):
    def graph(self, partitions):
        graph = Graph()
        for key, (version, _) in partitions.items():
            schedule, lesson, identity = (ADS[f'{name}-{key}'] for name in ('horario','aula','ocorrencia'))
            for triple in [(version,RDF.type,ADS.VersaoHorario),(version,ADS.tipoVersao,ADS['tipo-original-importada']),
                           (version,ADS.estadoVersao,ADS['estado-arquivada']),(version,ADS.versaoDe,schedule),
                           (schedule,RDF.type,ADS.Horario),(lesson,RDF.type,ADS.Aula),
                           (lesson,ADS.pertenceAVersao,version),(lesson,ADS.pertenceAHorario,schedule),
                           (lesson,ADS.representaOcorrencia,identity),(identity,RDF.type,ADS.OcorrenciaAula)]:
                graph.add(triple)
        graph.add((ADS.sala,RDF.type,ADS.Sala))
        graph.add((ADS.pedido,RDF.type,ADS.PedidoMudancaSala))
        graph.add((ADS.avaliacao,RDF.type,ADS.ExecucaoAvaliacao))
        return graph

    def test_scopes_and_reference_integrity(self):
        partitions = {key: (version,1) for key,(version,_) in PARTITIONS.items()}
        with patch('web.environment.PARTITIONS',partitions):
            for scope, keys in SCOPES.items():
                with self.subTest(scope=scope):
                    graph = subset(self.graph(partitions),scope)
                    self.assertEqual(len(set(graph.subjects(RDF.type,ADS.OcorrenciaAula))), len(keys))
                    self.assertIn((ADS.sala,RDF.type,ADS.Sala),graph)
                    self.assertFalse(list(graph.subjects(RDF.type, ADS.ExecucaoAvaliacao)))
                    self.assertFalse(list(graph.subjects(RDF.type, ADS.PedidoMudancaSala)))
            graph = self.graph(partitions)
            graph.set((ADS['aula-s1'],ADS.representaOcorrencia,ADS['ocorrencia-s2']))
            with self.assertRaises(ValueError):
                subset(graph,'completo')

    def test_legacy_marker_and_all_current_markers(self):
        env = Environment('ads-operacional-teste', Path('instance'))
        for marker, expected in [(S2,'s2'), *((scope_marker(scope),scope) for scope in SCOPES)]:
            with self.subTest(marker=marker):
                source = Mock()
                source.select.return_value = [SimpleNamespace(ambito=marker)]
                source.ask.return_value = True
                self.assertEqual(env.ready(source),expected)
        source.select.return_value = [SimpleNamespace(ambito=S2), SimpleNamespace(ambito=scope_marker('completo'))]
        with self.assertRaises(ValueError):
            env.ready(source)

    def test_seed_refuses_existing_data_before_parsing(self):
        with TemporaryDirectory() as work, patch.object(Environment, 'source') as source, patch('web.environment.Graph') as graph:
            source.return_value.ask.return_value = True
            with self.assertRaises(ValueError):
                initialize(Environment('ads-operacional-teste',Path(work)),'completo')
            graph.assert_not_called()
            source.return_value.seed_empty.assert_not_called()


class WorkerTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.jobs = Jobs(Path(temp.name)/'tarefas.sqlite3')
        self.sessions = Mock()
        self.sessions.get_key.return_value = {'token':'fixture'}
        self.contas = Mock()
        self.contas.principal.return_value = SimpleNamespace(pessoa='ator')
        self.service = Mock()

    def enqueue(self, method='criar_variante'):
        return self.jobs.enqueue('ator',b'sessao',secrets.token_hex(16),method,['origem','lado'],{})

    def run_job(self):
        return self.jobs.run_one(self.sessions,self.contas,self.service)

    def test_process_lock_cannot_claim_a_task_during_a_web_write(self):
        command = '''
import sys
from web.jobs import worker_lock
with worker_lock(sys.argv[1]):
    print('aberto',flush=True)
    sys.stdin.readline()
'''
        ident = self.enqueue()
        self.service.criar_variante.return_value = {'versao':'variante'}
        filename = str(self.jobs.path.with_suffix('.mutation.lock'))
        with subprocess.Popen([sys.executable,'-c',command,filename],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,text=True) as worker:
            self.assertEqual(worker.stdout.readline().strip(),'aberto')
            try:
                self.assertFalse(self.run_job())
                self.assertEqual(self.jobs.get('ator',ident)['status'],'pendente')
            finally:
                worker.communicate('\n',timeout=10)
        self.assertTrue(self.run_job())
        self.assertEqual(self.jobs.get('ator',ident)['status'],'concluida')

    def test_structural_snapshot_paginates_without_recomputing_or_leaking(self):
        ident = self.enqueue('comparar_variantes')
        result = {'esquerda':'origem','direita':'lado','horario':'H','alteradas':23,'iguais':10,
                  'sha256_esquerda':'a'*64,'sha256_direita':'b'*64,'diferencas': [{'indice':i} for i in range(23)]}
        self.service.capturar_comparacao.return_value = result
        self.assertTrue(self.run_job())
        first = self.jobs.get('ator',ident,page=1)['result']
        second = self.jobs.get('ator',ident,page=2)['result']
        self.assertEqual([row['indice'] for row in first['diferencas']], list(range(20)))
        self.assertEqual([row['indice'] for row in second['diferencas']], [20,21,22])
        self.assertEqual(first['sha256_direita'],second['sha256_direita'])
        self.assertIsNone(self.jobs.get('outro',ident))
        self.service.capturar_comparacao.assert_called_once()

    def test_uncertain_publication_and_recovery_require_reconciliation(self):
        ident = self.enqueue()
        self.service.criar_variante.return_value = {}
        self.assertTrue(self.run_job())
        self.assertEqual(self.jobs.get('ator',ident)['status'],'incerta')
        self.assertTrue(self.jobs.blocked())
        self.jobs.reconcile(ident)
        self.assertFalse(self.jobs.blocked())
        other = self.enqueue()
        with self.jobs.db() as db:
            db.execute("UPDATE jobs SET status='execucao' WHERE id=?",(other,))
        self.jobs.recover()
        self.assertTrue(self.jobs.blocked())
        self.assertFalse(self.run_job())
        self.service.criar_variante.assert_called_once()


class CalendarTests(unittest.TestCase):
    def test_subminute_and_fractional_overlap(self):
        from datetime import date
        self.assertEqual(instant('09:00:00.500'),32400.5)
        self.assertIsNone(instant('09:00:00+01:00'))
        row = lambda ident, start, end: {'id':ident,'campos':{
            k:[{'valor':v}] for k,v in [('data','2022-10-10'),('inicio',start),('fim',end)]}}
        days, unknown = slots([row('um','09:00:00','09:00:20'),
                               row('dois','09:00:10','09:00:25'),row('tres','09:00:25','09:00:26')],
                              date(2022,10,10))
        self.assertEqual([bool(x.get('overlap')) for x in days[0]['items']],[True,True,False])
        self.assertEqual(unknown,[])

    def test_first_date_binding_respects_filter_on_multivalued_lesson(self):
        graph = demo_dataset().default_graph
        graph.add((A,ADS.dataAula,Literal('2022-10-20',datatype=XSD.date)))
        self.assertEqual(primeira_data(graph,str(V),filtros={'data_de':'2022-10-19'}),'2022-10-20')

    def test_uc_title_replaces_generated_label_and_safe_fallback(self):
        fake = 'Representação ocorrência-' + 'e'*64
        item = {'campos':{'nome':[{'valor':fake,'rotulos':[],'tipo':'literal'}],
                          'uc':[{'valor':str(ADS.uc),'rotulos':['Álgebra'],'tipo':'iri'}]}}
        self.assertEqual(lesson_name(item),'Álgebra')
        item['campos']['uc'] = []
        self.assertNotIn(fake,lesson_name(item))


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        work = Path(temp.name)
        self.accounts = Contas(work/'contas.sqlite3')
        self.password = secrets.token_urlsafe(24)
        self.admin_id = self.accounts.bootstrap('administracao',self.password)
        admin = self.accounts.login('administracao',self.password)
        self.admin = admin
        self.person = self.accounts.criar(admin,'gestao',self.password,[Perfil.RESPONSAVEL])
        self.dataset = demo_dataset()
        self.app = create_app({'TESTING':True,'SECRET_KEY':secrets.token_bytes(32)},contas=self.accounts,
                              source=RecordingSource(self.dataset),operational=Environment('ads-operacional-teste',work))

    def login(self):
        client = self.app.test_client()
        token = re.search(r'name="csrf" value="([^"]+)"',client.get('/entrar').get_data(as_text=True))[1]
        self.assertEqual(client.post('/entrar',data={'csrf':token,'utilizador':'gestao','password':self.password}).status_code,303)
        return client

    def test_booking_navigation_keeps_scope_filter_date_and_view(self):
        graph = self.dataset.default_graph
        graph.set((A,RDFS.label,Literal('Representação '+'a'*64)))
        client = self.login()
        markup = client.get('/horarios?vista=semana&semana=2022-10-10&turma=A1').get_data(as_text=True)
        url = re.search(r'href="(/aulas/v/a\?retorno=[^"]+)"',markup)[1]
        detail = client.get(url).get_data(as_text=True)
        self.assertIn('<h1>Álgebra</h1>',detail)
        back = re.search(r'href="(/horarios\?[^"]+)">Voltar ao horário',detail)[1]
        fragment = urlsplit(back.replace('&amp;','&')).query
        for condition in ('turma=A1','vista=semana','semana=2022-10-10'):
            self.assertIn(condition,fragment)
        self.assertEqual(client.get('/aulas/v/a?retorno=alterado').status_code,400)

    def test_limited_author_lookup_does_not_expose_admin(self):
        token = self.accounts.login('gestao',self.password)
        self.assertEqual(self.accounts.designacoes(token,[self.person]),{self.person:'gestao'})
        with self.assertRaises(NaoAutorizado):
            self.accounts.designacoes(self.admin,[self.person])

    def test_structured_rule_editor_preserves_backend_contract(self):
        client = self.login()
        self.assertEqual(client.get('/regras').status_code,200)
        data = {'R05':'obrigatoria', 'R09':'preferencial', 'limite':'180', 'caracteristica':['Ecrã'],
                'equivalentes':['Projetor | Painel'], 'dia':['2'], 'janela_inicio':['09:00'],
                'janela_fim':['11:00:30'],'mancha_versao':str(V),'mancha_nome':'Ensaio'}
        with self.app.test_request_context():
            result = rule_configuration(data)
        self.assertEqual(result['equivalencias'],{'Ecrã':['Projetor','Painel']})
        self.assertEqual(result['mancha']['dias'],{'2':[['09:00:00','11:00:30']]})
        self.assertEqual(validate_config(result),result)

    def test_publication_pages_search_and_resource_metadata(self):
        client = self.login()
        service = self.app.extensions['ads_operational']
        ids = [str(ADS[f'4f-execucao-dummy{i}']) for i in (1,2)]
        service.historico_avaliacoes = Mock(side_effect=lambda token, **kw: {
            'itens':[{'execucao':ids[kw['pagina']-1],'referencia':{'versao':str(V)},'revisao':1}],
            'tem_seguinte':kw['pagina']==1})
        first = client.get('/comparacao/avaliacoes?pesquisa=Original&pagina=1').json
        second = client.get('/comparacao/avaliacoes?pesquisa=Original&pagina=2').json
        self.assertEqual([first['items'][0]['id'],second['items'][0]['id']],ids)
        self.assertEqual(first['items'][0]['name'],'Original')
        self.assertTrue(first['has_next'])
        self.assertEqual(service.historico_avaliacoes.call_args.kwargs['pesquisa'],'Original')
