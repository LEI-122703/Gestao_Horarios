"""Infraestrutura de auditoria para ensaios isolados e recolha de evidências."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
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



from scripts.modelo_ontologia import ROOT


APPROVED = 'Aprovada'
NEW = 'Pendente'
ACTIVE = 'Em execução'
FAILED = 'Falhou'
BLOCKED = 'Bloqueada por dependência'
SKIPPED = 'Não executada'
UNCERTAIN = 'Resultado não confirmado'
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
    configured = env.get('ADS_FASE10_PLAYWRIGHT')
    if configured:
        package = Path(configured).expanduser().resolve()
        require((package / 'playwright' / '__init__.py').is_file(),
                'ADS_FASE10_PLAYWRIGHT deve indicar o diretório que contém o pacote playwright.')
        env['PYTHONPATH'] = str(package) + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    else:
        require(importlib.util.find_spec('playwright') is not None,
                'Instale o Playwright no ambiente .venv ou configure ADS_FASE10_PLAYWRIGHT.')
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


def end(run, archive=None, *, sources=()):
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
    lines = ['# ADS — Relatório de auditoria', '', f"Execução `{run.data['execucao']}`.",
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
                  '- Revise qualquer etapa falhada ou incerta antes de usar os resultados na entrega. Preserve os TDB2 de ensaio.'])
    report.write_text('\n'.join(lines)+'\n', encoding='utf-8')
    if archive:
        run.data['zip_destino'] = str(archive)
    run.save()
    json_write(run.root / 'relatorio.json', run.data)
    if archive:
        return create_zip(run.root, archive, sources=sources)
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
