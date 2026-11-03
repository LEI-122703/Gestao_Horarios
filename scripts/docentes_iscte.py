#!/usr/bin/env python3
"""Recolhe atividades letivas do Ciência_Iscte, independentemente das ontologias.
Dependência opcional para recolha: python -m pip install lxml
Executar na raiz: python scripts/docentes_iscte.py --ano 2022/2023
"""
import argparse
import csv
import hashlib
import importlib.util
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

BASE = "https://ciencia.iscte-iul.pt"
AGENT = "ProjetoAcademicoHorarios/1.0"
ROOT = Path(__file__).resolve().parents[1]
FIELDS = ["docente_id", "docente", "ano_letivo", "semestre", "unidade_curricular",
          "codigo_uc_fonte", "cursos_fonte", "coordenador", "url_uc", "url_fonte", "recolhido_em"]

def project_path(value):
    """Os caminhos relativos são sempre relativos à raiz deste projeto."""
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    return path.resolve()

def text(node):
    return " ".join(node.text_content().split())

class Client:
    def __init__(self, cache, delay):
        self.cache = Path(cache)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.delay = max(1.0, delay)
        self.last = 0
        self.robots = RobotFileParser(BASE + '/robots.txt')
        with urlopen(Request(BASE + '/robots.txt', headers={'User-Agent': AGENT}), timeout=30) as r:
            self.robots.parse(r.read().decode('utf-8').splitlines())

    def get(self, url):
        from lxml import html

        if urlparse(url).netloc != urlparse(BASE).netloc:
            raise ValueError('Só são aceites páginas do Ciência_Iscte')
        if not self.robots.can_fetch(AGENT, url):
            raise RuntimeError('robots.txt não permite: ' + url)
        path = self.cache / (hashlib.sha256(url.encode()).hexdigest() + '.html')
        if not path.exists():
            time.sleep(max(0, self.delay - (time.monotonic() - self.last)))
            try:
                with urlopen(Request(url, headers={'User-Agent': AGENT}), timeout=40) as r:
                    if urlparse(r.url).netloc != urlparse(BASE).netloc:
                        raise ValueError('Redirecionamento para outro domínio')
                    data = r.read().decode('utf-8')
                path.write_text(data, encoding='utf-8')
            finally:
                self.last = time.monotonic()
        return html.fromstring(path.read_text(encoding='utf-8'))


def links(doc, prefix):
    result = set()
    for href in doc.xpath('//@href | //@data-href'):
        url = urljoin(BASE, href)
        path = urlparse(url).path.rstrip('/')
        if urlparse(url).netloc == urlparse(BASE).netloc and re.fullmatch(prefix + r'/[^/]+', path):
            if path.rsplit('/', 1)[-1] != 'index':
                result.add(BASE + path)
    return sorted(result)


def parse_teaching(doc, url, year, semester=None):
    names = doc.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," author-name ")]/*[contains(concat(" ",normalize-space(@class)," ")," name ")]')
    if not names:
        raise ValueError('Nome do docente não encontrado; verificar estrutura da página')
    tables = [t for t in doc.xpath('//table') if 'Nome da Unidade Curricular' in text(t) and 'Ano Letivo' in text(t)]
    if not tables:
        raise ValueError('Tabela de atividades letivas ausente; verificar perfil')
    result = []
    for tr in tables[0].xpath('.//tr'):
        cells = tr.xpath('./td')
        if len(cells) != 5:
            continue
        y, sem, uc, courses, coordinator = map(text, cells)
        if y != year or (semester and not sem.startswith(str(semester))):
            continue
        href = cells[2].xpath('.//a/@href')
        uc_url = urljoin(BASE, href[0]) if href else ''
        # O código do URL é apenas evidência auxiliar: pode ser de outra edição.
        code = re.search(r'/courses/([A-Za-z0-9]+)-', uc_url)
        result.append(dict(docente_id=url.split('/authors/')[1].split('/')[0],
                           docente=text(names[0]), ano_letivo=y, semestre=sem,
                           unidade_curricular=uc, codigo_uc_fonte=code.group(1) if code else '',
                           cursos_fonte=courses, coordenador=coordinator,
                           url_uc=uc_url, url_fonte=url,
                           recolhido_em=datetime.now(timezone.utc).isoformat(timespec='seconds')))
    return result



def discover(client, errors):
    """Percorre todas as escolas e departamentos públicos, sem repetir perfis."""
    schools = links(client.get(BASE + "/schools"), "/schools")
    if not schools:
        raise RuntimeError("Nenhuma escola encontrada; verificar estrutura do site.")
    departments = set()
    profiles = set()
    for school in schools:
        print("Escola:", school, flush=True)
        try:
            found = links(client.get(school), "/departments")
            if not found:
                raise ValueError("Nenhum departamento encontrado")
            departments.update(found)
        except Exception as e:
            errors.append((school, str(e)))
            print("  ERRO:", e, flush=True)
    for dep in sorted(departments):
        print("Departamento:", dep, flush=True)
        try:
            found = links(client.get(dep), "/authors")
            if not found:
                raise ValueError("Nenhum perfil encontrado")
            profiles.update(found)
        except Exception as e:
            errors.append((dep, str(e)))
            print("  ERRO:", e, flush=True)
    return sorted(profiles)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ano", default="2022/2023")
    parser.add_argument("--saida", type=project_path,
                        default=ROOT / "data/scraped/docentes_uc_recolha.csv")
    parser.add_argument("--cache", type=project_path,
                        default=ROOT / "data/scraped/.cache_docentes_iscte")
    parser.add_argument("--docente", action="append", help="Teste opcional: URL de perfil; repetível")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[0-9]{4}/[0-9]{4}", args.ano) or int(args.ano[5:]) != int(args.ano[:4]) + 1:
        parser.error("Ano esperado: 2022/2023, por exemplo")
    if importlib.util.find_spec("lxml") is None:
        parser.error("A recolha requer lxml: python -m pip install lxml. A análise do CSV existente não o requer.")
    output = Path(args.saida)
    output.parent.mkdir(parents=True, exist_ok=True)
    errors = []
    client = Client(args.cache, 1.5)
    if args.docente:
        profiles = []
        for u in args.docente:
            p = urlparse(u)
            match = re.fullmatch(r"/authors/([^/]+)(?:/(?:cv|teaching))?/?", p.path)
            if p.netloc != urlparse(BASE).netloc or not match:
                parser.error("URL de docente inválido: " + u)
            profiles.append(BASE + "/authors/" + match.group(1))
        profiles = sorted(set(profiles))
        print("ATENÇÃO: modo de teste, apenas os perfis indicados.", flush=True)
    else:
        profiles = discover(client, errors)
    if not profiles:
        raise RuntimeError("Não foram encontrados perfis; não foi gerado CSV.")
    print(f"Encontrados {len(profiles)} perfis. A recolha pode demorar.", flush=True)
    temp = output.with_suffix(output.suffix + ".part")
    seen, teachers = set(), set()
    count = 0
    interrupted = False
    with temp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, delimiter=";")
        writer.writeheader()
        try:
            for i, profile in enumerate(profiles, 1):
                url = profile + "/teaching"
                print(f"[{i}/{len(profiles)}] {profile}", flush=True)
                for attempt in range(3):
                    try:
                        doc = client.get(url)
                        rows = parse_teaching(doc, url, args.ano)
                        break
                    except Exception as e:
                        if attempt == 2:
                            errors.append((url, str(e)))
                            print("  ERRO:", e, flush=True)
                            rows = []
                        else:
                            time.sleep(2 * (attempt + 1))
                for row in rows:
                    key = tuple(row[k] for k in FIELDS if k != "recolhido_em")
                    if key not in seen:
                        writer.writerow(row)
                        seen.add(key)
                        teachers.add(row["docente_id"])
                        count += 1
                f.flush()
        except KeyboardInterrupt:
            interrupted = True
            print("\nInterrompido. Os dados recolhidos serão guardados.", flush=True)
    if errors or interrupted:
        destination = output.with_name(output.stem + "_parcial" + output.suffix)
    else:
        destination = output
    temp.replace(destination)
    print(f"\nCSV: {destination.resolve()}")
    print(f"Docentes com atividades em {args.ano}: {len(teachers)}; registos: {count}.")
    if errors:
        print(f"ATENÇÃO: recolha parcial; {len(errors)} páginas com erro:")
        for url, error in errors:
            print(f"  {url}: {error}")
    if errors or interrupted:
        print("Volte a executar para completar. As páginas em cache são reutilizadas.")
    print("Cobertura: perfis públicos encontrados nos diretórios atuais de escolas/departamentos.")
    print("Antigos docentes ausentes destes diretórios podem não estar incluídos.")
    if errors or interrupted:
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as e:
        raise SystemExit("Erro: " + str(e))
