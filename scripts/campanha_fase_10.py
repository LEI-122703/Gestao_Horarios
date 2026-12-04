"""Campanha sequencial, sem escrita na referência histórica e sem repetição de mutações."""
import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import traceback
from urllib.request import build_opener, ProxyHandler
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from web.jobs import worker_lock


ROOT = Path(__file__).resolve().parents[1]
BASE = 'e99cf14d5afaa4047721ad4d1b920a7d351760c2'
MAIN = '9ee75f97363fb914b7aacf0d19c1a69260701c33'
APPROVED = 'Aprovada'
NEW = 'Pendente'
ACTIVE = 'Em execução'
FAILED = 'Falhou'
BLOCKED = 'Bloqueada por dependência'
SKIPPED = 'Não executada'
UNCERTAIN = 'Resultado não confirmado'
GIB = 1024 ** 3
SOURCE_FILES = (
    'README.md', 'docs/arquitetura/campanha_fase_10.md',
    'scripts/executar_fase_10.ps1', 'scripts/campanha_fase_10.py', 'scripts/fase_10_verificacoes.py',
    'scripts/fase_10_navegador.py', 'scripts/servicos_avaliacoes.py', 'scripts/servicos_autorizados.py',
    'scripts/verificar_fase_7.py', 'scripts/verificar_fase_8.py',
    'tests/test_fase_10.py', 'tests/test_interface_operacional.py', 'web/__main__.py', 'web/jobs.py', 'web/operations.py',
    'web/templates/operations/task.html',
)
PROTECTED = ('scripts/motor_regras.py', 'scripts/avaliacoes_versionadas.py',
             'scripts/publicar_avaliacoes_fuseki.py', 'scripts/calendario_letivo.py', 'requirements.txt')
OPEN = build_opener(ProxyHandler({}))


def now():
    return datetime.now(timezone.utc).isoformat()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def json_write(path, data):
    pending = path.with_suffix(path.suffix + '.new')
    with pending.open('w', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    pending.replace(path)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, stdin=subprocess.DEVNULL,
                                   encoding='utf-8', env=dict(os.environ, GIT_OPTIONAL_LOCKS='0')).strip()


def git_state():
    return {
        'branch': git('branch', '--show-current'), 'commit': git('rev-parse', 'HEAD'),
        'origin_goncalo': git('rev-parse', 'refs/remotes/origin/goncalo'),
        'main': git('rev-parse', 'refs/heads/main'), 'origin_main': git('rev-parse', 'refs/remotes/origin/main'),
        'alteracoes': git('status', '--porcelain=v1', '--untracked-files=all').splitlines(),
    }


def protected():
    files = [ROOT / name for name in PROTECTED]
    for folder in ('data', 'ontology', 'knowledge'):
        files.extend(path for path in (ROOT / folder).rglob('*') if path.is_file())
    return {path.relative_to(ROOT).as_posix(): digest(path) for path in sorted(files)}


def identity(port):
    """Obtém o PID do socket e o comando do mesmo PID, sem imprimir linhas de outros processos."""
    ps = (
        "$ErrorActionPreference='Stop'; "
        f"$adsL=@(Get-NetTCPConnection -State Listen | Where-Object LocalPort -eq {int(port)}); "
        "foreach ($adsS in $adsL) { "
        "$adsP=Get-CimInstance Win32_Process -Filter ('ProcessId='+$adsS.OwningProcess); "
        "[pscustomobject]@{pid=$adsS.OwningProcess; address=$adsS.LocalAddress; command=$adsP.CommandLine} "
        "} "
    )
    script = "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); @(& {" + ps + "}) | ConvertTo-Json -Compress"
    output = subprocess.check_output(['powershell.exe', '-NoLogo', '-NoProfile', '-NonInteractive',
                                      '-Command', script], encoding='utf-8', timeout=20,
                                     stdin=subprocess.DEVNULL).strip()
    value = json.loads(output) if output else []
    return value if isinstance(value, list) else [value]


def historical_identity(listeners, location):
    if not listeners:
        return None
    require(len(listeners) == 1, 'Mais de um listener em 3030.')
    listener = listeners[0]
    command = listener.get('command') or ''
    match = re.search(r'(?:^|\s)(?:"--loc=([^"]+)"|--loc="([^"]+)"|--loc=([^"\s]+))(?=\s|$)', command, re.I)
    same = bool(match and Path(next(group for group in match.groups() if group)).resolve() == location.resolve())
    require(listener['address'] == '127.0.0.1' and same
            and 'fuseki' in command.casefold() and re.search(r'(?:^|\s)/ads(?:\s|$)', command)
            and re.search(r'(?:^|\s)--tdb2(?:\s|$)', command),
            'Identidade do listener histórico em 3030 não confirmada.')
    return listener['pid']


def peak_memory(process):
    if sys.platform != 'win32':
        return None

    class Counters(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('faults', wintypes.DWORD)] + [
            (field, ctypes.c_size_t) for field in ('peak', 'current', 'quota_peak_paged', 'quota_paged',
                                                  'quota_peak_nonpaged', 'quota_nonpaged',
                                                  'pagefile', 'peak_pagefile')
        ]

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    get_memory = ctypes.WinDLL('psapi', use_last_error=True).GetProcessMemoryInfo
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    get_memory.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    handle = kernel.OpenProcess(0x0400 | 0x0010, False, process.pid)
    if not handle:
        return None
    try:
        record = Counters()
        record.size = ctypes.sizeof(record)
        return record.peak if get_memory(handle, ctypes.byref(record), record.size) else None
    finally:
        kernel.CloseHandle(handle)


def chromium_environment():
    env = os.environ.copy()
    if importlib.util.find_spec('playwright') is None:
        configured = env.get('ADS_FASE10_PLAYWRIGHT')
        candidates = ([Path(configured)] if configured else sorted(
            (Path.home() / 'Documents' / 'Codex').glob('*/que/work/fase9a/browser-tools'), reverse=True
        ))
        package = next((path for path in candidates if (path / 'playwright' / '__init__.py').is_file()), None)
        require(package is not None, 'Playwright indisponível. Configure ADS_FASE10_PLAYWRIGHT antes da campanha.')
        env['PYTHONPATH'] = str(package) + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    if not env.get('PLAYWRIGHT_BROWSERS_PATH'):
        browsers = Path.home() / 'AppData' / 'Local' / 'ms-playwright'
        if browsers.is_dir():
            env['PLAYWRIGHT_BROWSERS_PATH'] = str(browsers)
    env['PYTHONUTF8'] = '1'
    env['PYTHONUNBUFFERED'] = '1'
    env['GIT_TERMINAL_PROMPT'] = '0'
    return env


def java_environment():
    home = Path(os.environ.get('USERPROFILE', str(Path.home())))
    installation = home / 'Tools/apache-jena-fuseki-6.3.0/fuseki-server.jar'
    historical = home / 'Tools/ADS-Fuseki/tdb2'
    configured = os.environ.get('ADS_FASE10_JAVA')
    java = configured or shutil.which('java')
    if not java:
        bundled = sorted(home.glob('.jdks/openjdk-*/bin/java.exe'), reverse=True)
        java = str(bundled[0]) if bundled else None
    require(java and installation.is_file(), 'Java ou Fuseki 6.3.0 não encontrado.')
    runtime = subprocess.check_output([java, '-XshowSettings:properties', '-version'], stderr=subprocess.STDOUT,
                                      stdin=subprocess.DEVNULL, encoding='utf-8', timeout=20).strip()
    match = re.search(r'version "(\d+)', runtime)
    require(match and int(match.group(1)) >= 21, 'Fuseki requer um Java compatível (21 ou posterior).')
    jdk = re.search(r'^\s*java\.home\s*=\s*(.+)$', runtime, re.M)
    executable = Path(jdk[1].strip()) / 'bin/java.exe' if jdk else None
    require(executable and executable.is_file(), 'Executável real da JVM não confirmado.')
    return str(executable), installation, historical, match.group(0) + '"'


def get(url):
    with OPEN.open(url, timeout=3) as response:
        return response.read()


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class Campaign:
    def __init__(self, directory, env, java, jar):
        self.root, self.env, self.java, self.jar = directory, env, java, jar
        directory.mkdir(parents=True, exist_ok=False)
        self.data = {'execucao': directory.name, 'iniciada': now(), 'etapas': {},
                     'servidores': [], 'versao_python': sys.version}
        self.started = time.monotonic()
        self.save()

    def save(self):
        json_write(self.root / 'manifesto.json', self.data)

    def plan(self, names):
        self.data['etapas'].update({name: {'estado': NEW} for name in names})
        self.save()

    def stage(self, name, function, *, depends=(), mutates=False):
        entry = self.data['etapas'][name]
        missing = [key for key in depends if self.data['etapas'][key]['estado'] != APPROVED]
        if missing:
            entry.update(estado=BLOCKED, dependencias=missing)
            self.save()
            return
        start = time.monotonic()
        entry.update(estado=ACTIVE, inicio=now())
        self.save()
        print(f'{name}: {ACTIVE}', flush=True)
        try:
            details = function()
            entry.update(details or {})
            entry['estado'] = APPROVED
        except Exception as error:
            log = self.root / (name + '.erro.log')
            log.write_text(traceback.format_exc(), encoding='utf-8')
            entry.update(estado=UNCERTAIN if mutates and entry.get('processo_iniciado') else FAILED,
                         erro=str(error), log_erro=log.name)
        finally:
            if entry['estado'] == ACTIVE:
                entry['estado'] = UNCERTAIN if mutates else SKIPPED
            entry.update(fim=now(), segundos=round(time.monotonic()-start, 3))
            self.save()
            print(f"{name}: {entry['estado']} ({entry['segundos']} s)", flush=True)

    def command(self, name, args):
        entry = self.data['etapas'][name]
        stdout, stderr = (self.root / (name + suffix) for suffix in ('.stdout.log', '.stderr.log'))
        entry.update(stdout=stdout.name, stderr=stderr.name, argumentos=list(map(str, args)))
        with stdout.open('wb') as out, stderr.open('wb') as err:
            process = subprocess.Popen([sys.executable, '-B', *map(str, args)], cwd=ROOT, env=self.env,
                                       stdin=subprocess.DEVNULL, stdout=out, stderr=err)
            entry.update(processo_iniciado=True, pid=process.pid)
            self.save()
            peak = 0
            try:
                while process.poll() is None:
                    peak = max(peak, peak_memory(process) or 0)
                    try:
                        process.wait(1)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(15)
                entry.update(codigo_saida=process.returncode, pico_memoria_processo_bytes=peak or None)
                if name == 'regressao':
                    entry['testes'] = test_results(stderr)
                self.save()
        require(process.returncode == 0, f'Processo terminou com código {process.returncode}.')
        if name == 'regressao':
            expected = self.data['etapas']['preflight']['testes_descobertos']
            summary = entry['testes']
            require(summary['executados'] == expected and summary['aprovados'] == expected,
                    'Os testes executados e aprovados não equivalem ao inventário.')
        if name == 'requisito-2-regras':
            rows = [json.loads(line) for line in stdout.read_text(encoding='utf-8').splitlines() if line.startswith('{')]
            require({row['ambito'] for row in rows} == {'s1', 's2', 'indeterminado'},
                    'Os resultados estruturados das nove regras não abrangem os três âmbitos.')
            result_path = self.root / 'regras' / 'resultado.json'
            result = json.loads(result_path.read_text(encoding='utf-8'))
            json_write(result_path, dict(result, resultados_por_ambito=rows))

    @contextmanager
    def server(self, name, dataset, location, *, port=3031, existing=False, reopen=False, write=True):
        info = {'nome': name, 'dataset': dataset, 'porta': port, 'tdb2': str(location), 'inicio': now()}
        listeners = identity(port)
        historical = historical_identity(listeners, location) if existing else None
        if historical:
            info.update(pid=historical, iniciado_pela_campanha=False)
            self.data['servidores'].append(info)
            self.save()
            yield
            return
        require(not listeners, f'Porta {port} ocupa PID(s) {[row["pid"] for row in listeners]}.')
        if existing:
            require(location.is_dir() and any(location.glob('Data-*')), 'Armazenamento histórico não encontrado.')
        elif reopen:
            require(location.is_dir() and any(server.get('encerrado') and server['tdb2'] == str(location)
                                              for server in self.data['servidores']),
                    'A reabertura requer o TDB2 de um servidor encerrado por esta execução.')
        else:
            location.mkdir(parents=True, exist_ok=False)
        base = self.root / 'fuseki' / (name + '-run')
        base.mkdir(parents=True, exist_ok=False)
        env = dict(self.env, FUSEKI_BASE=str(base))
        args = [self.java, '-Xmx2g', '-jar', str(self.jar), '--localhost', f'--port={port}',
                '--tdb2', f'--loc={location}']
        if write:
            args.append('--update')
        args.append('/' + dataset)
        out_path, err_path = (self.root / (name + suffix) for suffix in ('-fuseki.stdout.log', '-fuseki.stderr.log'))
        with out_path.open('wb') as out, err_path.open('wb') as err:
            process = subprocess.Popen(args, cwd=self.jar.parent, env=env, stdin=subprocess.DEVNULL, stdout=out,
                                       stderr=err, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            info.update(pid=process.pid, iniciado_pela_campanha=True, stdout=out_path.name, stderr=err_path.name)
            self.data['servidores'].append(info)
            self.save()
            try:
                deadline = time.monotonic()+120
                while time.monotonic() < deadline:
                    require(process.poll() is None, f'Fuseki {name} terminou antes da prontidão.')
                    try:
                        get(f'http://127.0.0.1:{port}/$/ping')
                        break
                    except OSError:
                        time.sleep(.5)
                else:
                    raise RuntimeError(f'Fuseki {name} indisponível após 120 s.')
                require({row['pid'] for row in identity(port)} == {process.pid}, 'PID do Fuseki não confirmado.')
                # O ping global não garante que o dataset abriu.
                get(f'http://127.0.0.1:{port}/{dataset}/query?query=ASK%20%7B%7D')
                info['pronto'] = now()
                self.save()
                yield
            finally:
                info['pico_memoria_processo_bytes'] = peak_memory(process)
                if process.poll() is None:
                    process.terminate()
                    process.wait(20)
                info.update(codigo_saida=process.returncode, encerrado=now())
                self.save()


def test_results(stderr):
    content = stderr.read_text(encoding='utf-8', errors='replace')
    match = re.search(r'^Ran (\d+) tests? in ([\d.]+)s', content, re.M)
    summary = re.search(r'^(?:OK|FAILED)(?: \(([^\r\n]+)\))?\s*\Z', content, re.M)
    counts = {key.strip(): value for key, value in re.findall(r'([a-z ]+)=(\d+)', summary[1] or '')} if summary else {}
    counters = {label: int(counts.get(label, 0)) for label in ('failures', 'errors', 'skipped',
                                                               'expected failures', 'unexpected successes')}
    executed = int(match[1]) if match else None
    return {'executados': executed, 'aprovados': executed-sum(counters.values()) if executed is not None and summary else None,
            'segundos_unittest': float(match[2]) if match else None,
            'falhas': counters['failures'], 'erros': counters['errors'], 'ignorados': counters['skipped'],
            'falhas_esperadas': counters['expected failures'], 'sucessos_inesperados': counters['unexpected successes'],
            'avisos_deprecacao': len(re.findall(r'DeprecationWarning:', content))}


def preflight(run, historical, java_version):
    from tempfile import NamedTemporaryFile
    from .fase_10_verificacoes import inventory

    checks = git_state()
    run.data.update(git_inicial=checks, java=java_version, fuseki_jar=str(run.jar),
                    caminho_historico=str(historical),
                    ambiente={'sistema': platform.platform(), 'cpus_logicos': os.cpu_count(),
                              'python': sys.executable,
                              'pacotes': {name: importlib.metadata.version(name) for name in ('rdflib','Flask')}})
    run.save()
    require((checks['branch'], checks['commit'], checks['origin_goncalo'], checks['main'], checks['origin_main'])
            == ('goncalo', BASE, BASE, MAIN, MAIN), 'Branch, base, main ou referência remota local divergente.')
    inventory_data = inventory()
    json_write(run.root / 'inventario-testes.json', inventory_data)
    stats = {'testes_descobertos': len(inventory_data['testes']),
             'testes_base': inventory_data['testes_base'], 'disco_livre_bytes': shutil.disk_usage(ROOT).free}
    run.data['etapas']['preflight'].update(stats)
    run.save()
    require(stats['disco_livre_bytes'] >= 15 * GIB, 'Espaço insuficiente. São necessários pelo menos 15 GiB livres.')
    require((ROOT / 'ontology/horarios.owl').is_file(), 'Exportação ontology/horarios.owl em falta.')
    libraries = subprocess.run([sys.executable, '-m', 'pip', 'check'], cwd=ROOT, stdin=subprocess.DEVNULL,
                               capture_output=True, encoding='utf-8', timeout=60, env=run.env)
    (run.root / 'dependencias.log').write_text(libraries.stdout + libraries.stderr, encoding='utf-8')
    require(libraries.returncode == 0, 'Dependências do Python inconsistentes.')
    history_pid = historical_identity(identity(3030), historical)
    if history_pid:
        get('http://127.0.0.1:3030/ads/query?query=ASK%20%7B%7D')
    else:
        require(historical.is_dir() and any(historical.glob('Data-*')), 'Armazenamento histórico não encontrado.')
    other = identity(3031)
    run.data['estado_portas_preflight'] = {'3030_pid': history_pid, '3031_pids': [p['pid'] for p in other]}
    run.save()
    run.command('preflight', ['-m', 'scripts.fase_10_navegador', '--preflight'])
    require(not other, f"Porta 3031 ocupada por {[p['pid'] for p in other]}. Termine apenas a instância identificada antes do arranque.")
    require(not identity(3031), 'A porta 3031 deixou de estar livre durante o preflight.')
    require(not (ROOT.parent / 'ADS_Fase_10_Resultados.zip').exists(), 'Já existe um ZIP de resultados no destino.')
    with NamedTemporaryFile(prefix='.fase10-preflight-', dir=ROOT.parent):
        pass
    return stats


def tracked_artifacts(run):
    paths = []
    for path in run.root.rglob('*'):
        if path.is_file() and (path.suffix == '.nt' or 'tdb2' in path.relative_to(run.root).parts):
            entry = {'caminho': path.relative_to(run.root).as_posix(), 'bytes': path.stat().st_size}
            try:
                entry['sha256'] = digest(path)
            except OSError as error:
                entry['erro_leitura'] = type(error).__name__
            paths.append(entry)
    return paths


def end(run, archive=None):
    for entry in run.data['etapas'].values():
        if entry['estado'] == NEW:
            entry['estado'] = SKIPPED
    run.data.update(fim=now(), total_segundos=round(time.monotonic()-run.started, 3))
    run.data['artefactos_locais'] = tracked_artifacts(run)
    results, broken = {}, []
    for path in sorted(run.root.rglob('resultado.json')):
        relative = path.relative_to(run.root).as_posix()
        try:
            results[relative] = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            broken.append(relative)
    run.data.update(resultados=results, resultados_incompletos=broken)
    run.data['aprovacao_integral'] = (run.data.get('modo') == 'integral' and bool(run.data['etapas'])
                                     and not (broken or run.data.get('erro_servidores')
                                              or run.data.get('erro_preparacao') or run.data.get('interrompida'))
                                     and all(e['estado'] == APPROVED for e in run.data['etapas'].values()))
    report = run.root / 'relatorio.md'
    lines = ['# ADS — Fase 10', '', f"Execução `{run.data['execucao']}`.",
             f"Modo **{run.data['modo']}**. Duração total {run.data['total_segundos']} s.",
             'Aprovação integral confirmada.' if run.data['aprovacao_integral'] else 'Aprovação integral por confirmar.',
             '', '## Etapas', '']
    for field in ('erro_preparacao', 'erro_servidores'):
        if run.data.get(field):
            lines.extend([f"- {run.data[field]}", ''])
    if run.data.get('interrompida'):
        lines.extend(['- Execução interrompida. Inspecione as etapas incertas e os dados de ensaio.', ''])
    if broken:
        lines.extend(['- Resultados JSON incompletos: ' + ', '.join(broken), ''])
    for name, entry in run.data['etapas'].items():
        prefix = f"- **{name}** — {entry['estado']}"
        if 'segundos' in entry:
            prefix += f" · {entry['segundos']} s"
        if 'codigo_saida' in entry:
            prefix += f" · saída {entry['codigo_saida']}"
        lines.append(prefix)
        if entry.get('erro'):
            lines.append(f"  - {entry['erro']}")
        if 'dependencias' in entry:
            lines.append('  - Dependências: ' + ', '.join(entry['dependencias']))
        if 'testes' in entry:
            tests = entry['testes']
            lines.append(f"  - {tests['executados']} executados, {tests['aprovados']} aprovados, "
                         f"{tests['falhas']} falhas, {tests['erros']} erros, {tests['ignorados']} ignorados.")
        if entry.get('pico_memoria_processo_bytes'):
            lines.append(f"  - Pico de memória do processo: {entry['pico_memoria_processo_bytes']/1024**2:.1f} MiB.")
    lines.extend(['', '## Resultados dos requisitos',
                  '', 'As medições registam condições locais. A classificação de qualidade e a viabilidade são distintas.',
                  'Atribuições não observadas do R08 e mancha não documentada do R09 são indeterminadas.',
                  'A disponibilidade para o pedido refere-se aos dados registados.'],
                 )
    for path, result in run.data['resultados'].items():
        lines.extend(['', f'### {path}', '', '```json',
                      json.dumps(result, ensure_ascii=False, indent=2), '```'])
    lines.extend(['', '## Evidências e entrega', '',
                  '- Consulte os logs das etapas, incluindo avisos, e o manifesto para os hashes e caminhos locais.',
                  '- A Fase 8C mediu 324,093 s para a auditoria de salas em s2. Esta execução mede o cenário s1 separadamente.',
                  '- A demonstração web da Fase 9C mediu 41,38 s e teve passos diferentes dos deste cenário Chromium.',
                  '- Revise qualquer etapa falhada ou incerta antes de usar os resultados na entrega. Preserve os TDB2 de ensaio.'])
    report.write_text('\n'.join(lines)+'\n', encoding='utf-8')
    if archive:
        run.data['zip_destino'] = str(archive)
    run.save()
    json_write(run.root / 'relatorio.json', run.data)
    if archive:
        return create_zip(run.root, archive, sources=SOURCE_FILES if run.data['modo'] == 'integral' else ())
    return None


def create_zip(directory, archive, *, sources):
    def evidence(path):
        relative = path.relative_to(directory)
        return (path.is_file() and
                (len(relative.parts) == 1 and path.suffix in ('.md', '.json', '.log')
                 or path.name == 'resultado.json'
                 or (relative.parts[0] == 'capturas' and path.suffix == '.png')))

    entries = [(path, 'evidencias/' + path.relative_to(directory).as_posix())
               for path in sorted(directory.rglob('*')) if evidence(path)]
    entries.extend((ROOT / name, 'codigo/' + name) for name in sources)
    temp = archive.with_name('.' + archive.name + '-' + uuid4().hex)
    try:
        with ZipFile(temp, 'x', compression=ZIP_DEFLATED) as zipped:
            for path, name in entries:
                zipped.write(path, name)
        with ZipFile(temp, 'r') as zipped:
            require(zipped.testzip() is None and len(zipped.namelist()) == len(set(zipped.namelist())) == len(entries),
                    'ZIP não íntegro.')
            for path, name in entries:
                with zipped.open(name) as packaged:
                    require(hashlib.file_digest(packaged, 'sha256').hexdigest() == digest(path),
                            f'Membro ZIP divergente: {name}')
        require(not archive.exists(), f'Já existe um ZIP em {archive}; preserve-o antes de repetir a campanha.')
        temp.rename(archive)
    finally:
        if temp.exists():
            temp.unlink()
    return {'caminho': str(archive), 'ficheiros': len(entries), 'bytes': archive.stat().st_size, 'sha256': digest(archive)}


def full(run, historical, java_version):
    from .fase_10_verificacoes import audit_comparison, file_integrity

    run.plan(('preflight', 'integridade-inicial', 'regressao', 'requisito-2-regras', 'requisito-2-servicos',
              'requisito-5-s1', 'requisito-7-s1', 'persistencia-tdb2', 'interface-s2', 'interface-s1',
              'integridade-final'))
    archive = ROOT.parent / 'ADS_Fase_10_Resultados.zip'
    run.stage('preflight', lambda: preflight(run, historical, java_version))
    if run.data['etapas']['preflight']['estado'] != APPROVED:
        return end(run)
    require(not archive.exists(), f'O ZIP de destino já existe: {archive}')
    original = protected()
    json_write(run.root / 'protegidos-inicial.json', original)
    baseline = run.root / 'historico-inicial'
    result7 = run.root / 'pedido-s1'
    test_store = run.root / 'fuseki' / 'pedido-s1' / 'tdb2'

    def check(name, *args):
        run.command(name, ['-m', 'scripts.fase_10_verificacoes', name, *args])

    def rdf(name, label, dataset, location, command, *, reopen=False):
        with run.server(label, dataset, location, reopen=reopen, write=not reopen):
            run.command(name, command)

    def comparison():
        evidence = run.root / 'comparacao-s1'
        rdf('requisito-5-s1', 'comparacao-s1', 'ads-test-6b',
            run.root / 'fuseki' / 'comparacao-s1' / 'tdb2',
            ['-m', 'scripts.verificar_fase_7', '--ambito', 's1', '--evidencias', evidence])
        audit_comparison(evidence / 'resultado.json')

    def finish_integrity():
        # Os ficheiros e referências Git são verificados também quando o RDF falha.
        local = file_integrity(run.root, original, protected(), run.data['git_inicial'], git_state())
        check('integridade-final', run.root / 'historico-final', baseline)
        require(local, 'Ficheiros protegidos ou estado Git divergentes.')

    initial = ('integridade-inicial',)
    try:
        with run.server('historico', 'ads', historical, port=3030, existing=True, write=False):
            try:
                run.stage('integridade-inicial', lambda: check('integridade-inicial', baseline))
                run.stage('regressao', lambda: run.command(
                    'regressao', ['-m', 'unittest', 'discover', '-s', 'tests', '-v', '--durations', 30]))
                run.stage('requisito-2-regras', lambda: check('requisito-2-regras', run.root / 'regras'), depends=initial)
                run.stage('requisito-2-servicos', lambda: check('requisito-2-servicos', run.root / 'consulta'), depends=initial)
                run.stage('requisito-5-s1', comparison, depends=initial, mutates=True)
                run.stage('requisito-7-s1', lambda: rdf('requisito-7-s1', 'pedido-s1', 'ads-test-6b', test_store,
                          ['-m', 'scripts.verificar_fase_8', '--ambito', 's1', '--evidencias', result7]),
                          depends=initial, mutates=True)
                run.stage('persistencia-tdb2', lambda: rdf('persistencia-tdb2', 'pedido-reaberto', 'ads-test-6b', test_store,
                          ['-m', 'scripts.fase_10_verificacoes', 'persistencia-tdb2',
                           run.root / 'persistencia', result7], reopen=True), depends=('requisito-7-s1',))
                for scope in ('s2', 's1'):
                    name = 'interface-' + scope
                    dataset = 'ads-operacional-fase10' + scope
                    run.stage(name, lambda: rdf(name, name, dataset, run.root / 'fuseki' / name / 'tdb2',
                              ['-m', 'scripts.fase_10_navegador', '--ambito', scope, '--dataset', dataset,
                               '--saida', run.root]), depends=initial, mutates=True)
            finally:
                run.stage('integridade-final', finish_integrity)
    except Exception as error:
        run.data['erro_servidores'] = str(error)
        (run.root / 'orquestracao.erro.log').write_text(traceback.format_exc(), encoding='utf-8')
        if run.data['etapas']['integridade-final']['estado'] == NEW:
            run.stage('integridade-final', finish_integrity)
        if run.data['etapas']['regressao']['estado'] == NEW:
            run.stage('regressao', lambda: run.command(
                'regressao', ['-m', 'unittest', 'discover', '-s', 'tests', '-v', '--durations', 30]))
    except KeyboardInterrupt:
        run.data['interrompida'] = True
    return end(run, archive)


def rehearsal(run):
    """Prova curta do próprio orquestrador, com portas e TDB2 descartáveis independentes."""
    from urllib.parse import urlencode
    from urllib.request import Request

    run.plan(('servidor-a', 'falha-controlada', 'dependente', 'servidor-b', 'reinicio-a'))
    port = free_port()
    endpoint = f'http://127.0.0.1:{port}/ads-ensaio'
    marker = '<urn:ads:fase10:ensaio:s> <urn:ads:fase10:ensaio:p> <urn:ads:fase10:ensaio:o>'
    query = endpoint + '/query?' + urlencode({'query': 'ASK { ' + marker + ' }'})

    def marker_present():
        with OPEN.open(Request(query, headers={'Accept':'application/sparql-results+json'}), timeout=5) as response:
            return json.load(response)['boolean']

    for label in ('servidor-a', 'servidor-b'):
        if label == 'servidor-b':
            run.stage('falha-controlada', lambda: run.command(
                'falha-controlada', ['-c', "import sys; print('stdout prova'); print('stderr prova', file=sys.stderr); sys.exit(7)"]))
            run.stage('dependente', lambda: (_ for _ in ()).throw(AssertionError('dependência ignorada')),
                      depends=('falha-controlada',))
        def verify_server():
            with run.server(label, 'ads-ensaio', run.root / 'fuseki' / label / 'tdb2', port=port):
                run.command(label, ['-c', "from urllib.request import urlopen; " +
                                    f"print(urlopen('http://127.0.0.1:{port}/$/ping',timeout=5).read().decode())"])
                require(not marker_present(), 'Um TDB2 novo já contém a marca de outro ensaio.')
                if label == 'servidor-a':
                    request = Request(endpoint+'/update', data=('INSERT DATA { '+marker+' }').encode(),
                                      headers={'Content-Type':'application/sparql-update'})
                    with OPEN.open(request, timeout=5) as response:
                        response.read()
                    require(marker_present(), 'Escrita controlada não confirmada.')
        run.stage(label, verify_server)

    def restart():
        with run.server('reinicio-a', 'ads-ensaio', run.root/'fuseki'/'servidor-a'/'tdb2',
                        port=port, reopen=True, write=False):
            require(marker_present(), 'A marca não persistiu ao reabrir o TDB2.')
        return {'marca_confirmada_apos_reabrir': True}

    run.stage('reinicio-a', restart, depends=('servidor-a',))
    states = {name: entry['estado'] for name, entry in run.data['etapas'].items()}
    require(states == {'servidor-a': APPROVED, 'falha-controlada': FAILED, 'dependente': BLOCKED,
                       'servidor-b': APPROVED, 'reinicio-a': APPROVED},
            f'Resultado imprevisto do ensaio: {states}')
    entry = run.data['etapas']['falha-controlada']
    require(entry['codigo_saida'] == 7 and 'stdout prova' in (run.root / entry['stdout']).read_text()
            and 'stderr prova' in (run.root / entry['stderr']).read_text(), 'Logs ou código de saída em falta.')
    require(not identity(port), 'Servidor de ensaio ainda ativo.')
    return end(run, run.root / 'Ensaio_Fase_10.zip')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--preflight', action='store_true')
    mode.add_argument('--ensaio', action='store_true')
    args = parser.parse_args()
    base = ROOT / 'tmp/fase-10'
    base.mkdir(parents=True, exist_ok=True)
    label = ('preflight' if args.preflight else 'ensaio' if args.ensaio else 'integral')
    with worker_lock(base / 'campanha.lock'):
        run = Campaign(base / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + label + '-' + uuid4().hex[:8]),
                       dict(os.environ, PYTHONUTF8='1', PYTHONUNBUFFERED='1'), None, None)
        run.data['modo'] = label
        try:
            print(f'Evidências: {run.root}', flush=True)
            java, run.jar, historical, java_version = java_environment()
            run.java = java
            if not args.ensaio:
                run.env = chromium_environment()
            if args.preflight:
                run.plan(('preflight',))
                run.stage('preflight', lambda: preflight(run, historical, java_version))
                end(run)
                return 0 if run.data['etapas']['preflight']['estado'] == APPROVED else 1
            zipped = rehearsal(run) if args.ensaio else full(run, historical, java_version)
            if zipped:
                json_write(run.root / 'zip.json', zipped)
                print(json.dumps(zipped, ensure_ascii=False), flush=True)
            return 0 if args.ensaio or run.data['aprovacao_integral'] else 1
        except KeyboardInterrupt:
            run.data['interrompida'] = True
            end(run)
            return 130
        except Exception as error:
            run.data['erro_preparacao'] = str(error)
            (run.root / 'orquestracao.erro.log').write_text(traceback.format_exc(), encoding='utf-8')
            end(run)
            print(f'Falha: {error}', file=sys.stderr)
            return 1


if __name__ == '__main__':
    sys.exit(main())
