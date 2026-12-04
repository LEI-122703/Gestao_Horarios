import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from flask import Flask, g
from rdflib import Literal, URIRef
from werkzeug.exceptions import Conflict

from web import operations
from web.jobs import Jobs
from scripts import avaliacoes_versionadas as a
from scripts.autenticacao import Contas
from tests.support.execucao_auditoria import APPROVED, Campaign, create_zip, end, historical_identity, test_results
from scripts.servicos_autorizados import ServicosAutorizados
from tests.support.auditoria_pedidos import expected_counts, evidence_directory
from tests.test_avaliacoes_versionadas import config, V
from tests.test_duracao_regras import add
from tests.test_publicar_avaliacoes_fuseki import Fake


WRITING_PROCESS = """
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
from flask import Flask, g
from web import operations
from web.jobs import Jobs

directory = Path(sys.argv[1])
database = Jobs(directory / 'tasks.sqlite3')

def write(*args, **kwargs):
    with (directory / 'effect').open('wb') as stream:
        stream.write(b'efeito confirmado na fixture')
        stream.flush()
        os.fsync(stream.fileno())
    os._exit(37)

with Flask(__name__).test_request_context('/'), patch.multiple(
    operations, jobs=lambda: database, session_key=lambda: b'sid',
    service=lambda: SimpleNamespace(atualizar_aula=write)
):
    g.user = SimpleNamespace(pessoa='autor')
    g.auth_token = 'sessao'
    operations.direct({'nonce':'a'*32}, 'atualizar_aula', 'versao', 'aula', etag='0'*64)
"""

WORKER_PROCESS = WRITING_PROCESS[:WRITING_PROCESS.index('with Flask(')] + """
database.enqueue('autor', b'sid', 'b'*32, 'criar_variante', ['versao'], {})
sessions = SimpleNamespace(get_key=lambda key: {'token':'fixture'})
accounts = SimpleNamespace(principal=lambda token: SimpleNamespace(pessoa='autor'))
database.run_one(sessions, accounts, SimpleNamespace(criar_variante=write))
"""


class DirectRecoveryTests(unittest.TestCase):
    def test_process_dies_after_a_write_and_releases_lock(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            child = subprocess.run([sys.executable, '-c', WRITING_PROCESS, tmp], timeout=20)
            self.assertEqual(child.returncode, 37)
            self.assertTrue((root / 'effect').is_file())
            tasks = Jobs(root / 'tasks.sqlite3')
            self.assertTrue(tasks.blocked())
            row, = tasks.recent('autor')
            self.assertEqual(row['status'], 'incerta')
            intent = tasks.get('autor', row['id'])
            self.assertEqual((intent['resource'], intent['target'], intent['precondition']), ('versao','aula','0'*64))
            backend = Mock()
            with Flask(__name__).test_request_context('/'), patch.multiple(
                operations, jobs=lambda: tasks, session_key=lambda: b'sid', service=lambda: backend
            ):
                g.user = SimpleNamespace(pessoa='autor')
                g.auth_token = 'sessao'
                with self.assertRaises(Conflict):
                    operations.direct({'nonce':'b'*32}, 'atualizar_aula', 'versao', 'aula')
                backend.atualizar_aula.assert_not_called()
                tasks.reconcile(row['id'])
                with self.assertRaises(Conflict):
                    operations.direct({'nonce':'a'*32}, 'atualizar_aula', 'versao', 'aula')
                backend.atualizar_aula.assert_not_called()
            self.assertFalse(tasks.blocked())
            self.assertEqual(tasks.get('autor', row['id'])['status'], 'incerta')

    def test_worker_dies_then_second_worker_recovers_without_replay(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            child = subprocess.run([sys.executable, '-c', WORKER_PROCESS, tmp], timeout=20)
            self.assertEqual(child.returncode, 37)
            tasks = Jobs(root / 'tasks.sqlite3')
            self.assertTrue(tasks.blocked())
            self.assertFalse(tasks.run_one(None, None, None))
            self.assertEqual(tasks.recent('autor')[0]['status'], 'incerta')

    def test_definitive_refusal_is_persisted_without_blocking(self):
        with TemporaryDirectory() as tmp:
            tasks = Jobs(Path(tmp) / 'tasks.sqlite3')
            backend = Mock()
            backend.atualizar_aula.side_effect = ValueError('revisão desatualizada')
            with Flask(__name__).test_request_context('/'), patch.multiple(
                operations, jobs=lambda: tasks, session_key=lambda: b'sid', service=lambda: backend
            ):
                g.user = SimpleNamespace(pessoa='autor')
                g.auth_token = 'sessao'
                with self.assertRaises(Conflict):
                    operations.direct({'nonce':'b'*32}, 'atualizar_aula', 'versao', 'aula')
            row, = tasks.recent('autor')
            self.assertEqual(row['status'], 'falhou')
            self.assertIsNone(tasks.get('autor', row['id'])['result'])
            self.assertFalse(tasks.blocked())


class ReuseTests(unittest.TestCase):
    def published(self, directory, catalog=None):
        account = Contas(directory / 'contas.sqlite3')
        password = 'palavra-passe de fixture'
        account.bootstrap('admin', password)
        admin = account.login('admin', password)
        account.criar(admin, 'gestor', password, ['responsavel_horarios'])
        token = account.login('gestor', password)
        source = Fake()
        graph = source.dataset.default_graph
        graph.add((V, a.ADS.tipoVersao, a.ADS['tipo-original-importada']))
        graph.add((V, a.ADS.estadoVersao, a.ADS['estado-arquivada']))
        service = ServicosAutorizados(account, source, avaliacoes_root=directory/'avaliacoes', catalogo=catalog)
        rules = config()
        if catalog:
            rules['regras']['R05'] = 'obrigatoria'
        service.registar_configuracao(token, rules, anterior_sha256=None)
        run = service.avaliar_publicar(token, str(V), revisao=1)
        return service, token, source, run

    def test_compatible_reuse_and_stale_reference(self):
        with TemporaryDirectory() as tmp:
            service, token, source, run = self.published(Path(tmp))
            reuse = lambda: service.avaliacao_reutilizavel(token, str(V), revisao=1)
            self.assertEqual(reuse(), {'execucao':run['execucao']})
            add(source.dataset.default_graph, 'novo', end='14:00:00', turma='Z')
            self.assertIsNone(reuse())
            self.assertEqual(source.uploads, 1)

    def test_confirm_registered_content_even_if_reference_matches(self):
        with TemporaryDirectory() as tmp:
            service, token, source, run = self.published(Path(tmp))
            source.dataset.graph(URIRef(run['grafo'])).add((V, a.ADS.justificacaoResultado, Literal('alteração da fixture')))
            with self.assertRaisesRegex(ValueError, 'Conteúdo .* divergente'):
                service.avaliacao_reutilizavel(token, str(V), revisao=1)
            self.assertEqual(source.uploads, 1)

    def test_changed_room_catalog_invalidates_reuse(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog = root / 'salas.csv'
            catalog.write_bytes((a.m.ROOT/'data/sample/salas.csv').read_bytes())
            service, token, source, _ = self.published(root, catalog)
            catalog.write_bytes(catalog.read_bytes()+b'\n')
            self.assertIsNone(service.avaliacao_reutilizavel(token, str(V), revisao=1))
            self.assertEqual(source.uploads, 1)

    def test_worker_publishes_once_on_stale_reference_and_refuses_corrupt_candidate(self):
        with TemporaryDirectory() as tmp:
            tasks = Jobs(Path(tmp) / 'tarefas.sqlite3')
            backend = Mock()
            backend.avaliacao_reutilizavel.return_value = None
            backend.avaliar_publicar.return_value = {'execucao': 'nova'}
            sessions = Mock()
            sessions.get_key.return_value = {'token': 'sessao'}
            accounts = Mock()
            accounts.principal.return_value = SimpleNamespace(pessoa='gestor')
            first = tasks.enqueue('gestor', b'sid', 'a', 'avaliar_publicar', ['versao'], {'revisao':1})
            self.assertTrue(tasks.run_one(sessions, accounts, backend))
            self.assertEqual(tasks.get('gestor', first)['result'], {'execucao': 'nova'})
            backend.avaliacao_reutilizavel.side_effect = ValueError('Conteúdo da avaliação publicada divergente.')
            second = tasks.enqueue('gestor', b'sid', 'b', 'avaliar_publicar', ['versao'], {'revisao':1})
            self.assertTrue(tasks.run_one(sessions, accounts, backend))
            self.assertEqual(tasks.get('gestor', second)['status'], 'falhou')
            backend.avaliar_publicar.assert_called_once_with('sessao', 'versao', revisao=1)


class CampaignPreparationTests(unittest.TestCase):
    def test_two_scopes_and_non_reuse_of_evidence_directory(self):
        self.assertEqual(expected_counts('s1'), (25849, 77717))
        self.assertEqual(expected_counts('s2'), (33, 26085))
        with self.assertRaises(KeyError):
            expected_counts('indeterminado')
        with TemporaryDirectory() as tmp:
            location = Path(tmp)/'new'
            with evidence_directory(location, 'unused') as result:
                self.assertEqual(result, location)
            self.assertTrue(location.is_dir())
            with self.assertRaises(FileExistsError):
                with evidence_directory(location, 'unused'):
                    self.fail('Não reutilizar dados da prova.')

    def test_historical_process_must_use_exact_storage_and_local_binding(self):
        path = Path('c:/dados históricos/tdb2')
        pid = {'pid': 12, 'address': '127.0.0.1',
               'command': f'java -jar fuseki-server.jar --tdb2 "--loc={path}" /ads'}
        self.assertEqual(historical_identity([pid], path), 12)
        with self.assertRaises(RuntimeError):
            historical_identity([pid], path.parent)
        with self.assertRaises(RuntimeError):
            historical_identity([dict(pid, address='0.0.0.0')], path)

    def test_regression_result_keeps_failures_and_skips(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'stderr.log'
            path.write_text('Ran 10 tests in 4.500s\n\nFAILED (failures=1, errors=2, skipped=1)\n')
            result = test_results(path)
            self.assertEqual((result['executados'], result['aprovados'], result['falhas'],
                              result['erros'], result['ignorados']), (10,6,1,2,1))

    def test_zip_keeps_only_allowed_evidence_and_verifies_bytes(self):
        from zipfile import ZipFile
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'relatorio.md').write_text('prova local')
            (root/'contas.sqlite3').write_bytes(b'privado')
            (root/'key.bin').write_bytes(b'privado')
            (root/'grafo.nt').write_bytes(b'artefacto externo')
            archive = root/'resultado.zip'
            result = create_zip(root, archive, sources=())
            self.assertEqual(result['ficheiros'], 1)
            with ZipFile(archive) as zipped:
                self.assertEqual(zipped.read('evidencias/relatorio.md'), b'prova local')

    def test_interrupted_json_is_reported_without_claiming_integral_approval(self):
        with TemporaryDirectory() as tmp:
            campaign = Campaign(Path(tmp) / 'prova', {}, None, None)
            campaign.data['modo'] = 'integral'
            campaign.plan(('prova',))
            campaign.data['etapas']['prova']['estado'] = APPROVED
            (campaign.root/'resultado.json').write_text('{"interrompido":', encoding='utf-8')
            end(campaign)
            self.assertFalse(campaign.data['aprovacao_integral'])
            self.assertEqual(campaign.data['resultados_incompletos'], ['resultado.json'])
            self.assertTrue((campaign.root/'relatorio.md').is_file())
