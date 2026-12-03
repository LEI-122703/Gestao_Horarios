"""Carregamento inicial, exclusivamente local, do snapshot RDF da Fase 2."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import URLError
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:3030/ads'
PREFIX = 'PREFIX ads: <https://example.org/ads/iscte#>\n'
EXPECTED = {'triplos': 636365, 'aulas': 26019, 'ocorrencias': 26019,
            'professores': 467, 'atividades': 2421, 'horarios': 3,
            'versoes': 3, 'violacoes_capacidade': 3341}
CLASSES = {'aulas': 'Aula', 'ocorrencias': 'OcorrenciaAula', 'professores': 'Professor',
           'atividades': 'AtividadeDocente', 'versoes': 'VersaoHorario',
           'violacoes_capacidade': 'ViolacaoCapacidade'}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http(path, data, content_type, accept=None):
    headers = {'Content-Type': content_type}
    if accept:
        headers['Accept'] = accept
    request = Request(BASE + path, data=data, headers=headers, method='POST')
    # Sem proxy nem redirecionamentos: os dados ficam neste computador.
    with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=600) as response:
        return response.status, response.read()


def query(sparql):
    _, body = http('/query', urlencode({'query': sparql}).encode('utf-8'),
                   'application/x-www-form-urlencoded', 'application/sparql-results+json')
    return json.loads(body)


def count(pattern):
    result = query(PREFIX + 'SELECT (COUNT(*) AS ?n) WHERE { ' + pattern + ' }')
    return int(result['results']['bindings'][0]['n']['value'])


def snapshot():
    result = {'triplos': count('?s ?p ?o .')}
    for key, cls in CLASSES.items():
        result[key] = count('?s a ads:' + cls + ' .')
    # Inclui o âmbito indeterminado mesmo que só tenha a tipagem especializada.
    result['horarios'] = count('{ SELECT DISTINCT ?s WHERE { VALUES ?tipo { ads:Horario ads:HorarioImportacaoIndeterminada } ?s a ?tipo } }')
    return result


def verify():
    result = snapshot()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result != EXPECTED:
        differences = {k: {'esperado': v, 'obtido': result[k]} for k, v in EXPECTED.items() if result[k] != v}
        raise ValueError(f'Totais divergentes: {differences}. Não repetir a importação automaticamente.')
    print('Totais de referência confirmados.')
    return result


def load(path):
    # A fase pressupõe um único operador local; não há garantia de exclusão
    # entre a consulta de vazio e o POST se outro cliente escrever entretanto.
    if count('?s ?p ?o .') or count('GRAPH ?g { ?s ?p ?o }'):
        raise ValueError('Dataset contém dados. Importação recusada; nenhum pedido de escrita enviado. Use --verificar.')
    data = path.read_bytes()
    if not data:
        raise ValueError('Ficheiro RDF vazio.')
    # Pré-validação local do snapshot (inclui nós anónimos e tipos RDF).
    from rdflib import Graph, Namespace, RDF
    ads = Namespace('https://example.org/ads/iscte#')
    graph = Graph().parse(data=data, format='xml')
    local = {'triplos': len(graph)}
    for key, cls in CLASSES.items():
        local[key] = len(set(graph.subjects(RDF.type, ads[cls])))
    local['horarios'] = len(set(graph.subjects(RDF.type, ads.Horario)) | set(graph.subjects(RDF.type, ads.HorarioImportacaoIndeterminada)))
    if local != EXPECTED:
        raise ValueError(f'Snapshot local não corresponde à referência da Fase 2: {local}. Nenhuma escrita enviada.')
    del graph
    print(f'Fonte: {path.name} | {len(data)} bytes | SHA-256: {hashlib.sha256(data).hexdigest()}', flush=True)
    print('A carregar o grafo inicial via HTTP POST...', flush=True)
    # POST acrescenta triplos; nunca usa PUT, DROP ou CLEAR.
    status, _ = http('/data?default', data, 'application/rdf+xml')
    print(f'Carregamento HTTP: {status}', flush=True)
    return verify()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ontologia', type=Path, default=ROOT / 'ontology/horarios.owl')
    parser.add_argument('--verificar', action='store_true', help='apenas consulta; não escreve')
    args = parser.parse_args()
    try:
        verify() if args.verificar else load(args.ontologia)
    except (OSError, ValueError, KeyError, URLError) as exc:
        print(f'ERRO: {exc}')
        print('Se uma escrita já tiver sido enviada, confirme o estado com --verificar antes de qualquer nova tentativa.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
