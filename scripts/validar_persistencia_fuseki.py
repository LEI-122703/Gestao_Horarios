"""Validação local Fase 3D: preparar, reiniciar manualmente, confirmar e limpar."""
import argparse
from collections import Counter
from pathlib import Path
import re
import sys
from uuid import uuid4
from rdflib import Graph, Literal, URIRef, BNode, XSD
if __package__:
    from .cliente_fuseki import FusekiClient, FusekiError
    from .consultar_dados import run_query, run_remote, ADS
    from .importar_fuseki import verify as verify_snapshot
    from .verificar_consultas_fuseki import EXPECTED, SCOPES, verify as verify_queries
else:
    from cliente_fuseki import FusekiClient, FusekiError
    from consultar_dados import run_query, run_remote, ADS
    from importar_fuseki import verify as verify_snapshot
    from verificar_consultas_fuseki import EXPECTED, SCOPES, verify as verify_queries

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / 'tmp/fase-3d-token.txt'
SOURCE = ROOT / 'ontology/horarios.owl'
NS = 'urn:ads:teste:fase-3d:'
PREFIX = 'PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n'


def marker(token, status='atualizado'):
    if not re.fullmatch(r'[0-9a-f]{32}', token):
        raise ValueError('Token de teste inválido.')
    g = '<' + NS + token + '>'
    s = '<' + NS + token + ':registo>'
    triples = (f'{s} <{NS}estado> "{status}" .\n'
               f'{s} <{NS}data> "2022-09-02"^^xsd:date .\n'
               f'{s} <{NS}inicio> "19:30:00"^^xsd:time .\n'
               f'{s} <{NS}fim> "21:30:00"^^xsd:time .')
    return g, s, triples


def named_graphs(client):
    return {str(r.g) for r in client.select('SELECT DISTINCT ?g WHERE { GRAPH ?g { ?s ?p ?o } }')}


def check_marker(client, token, status='atualizado'):
    g, s, triples = marker(token, status)
    rows = list(client.select(f'SELECT (COUNT(*) AS ?n) WHERE {{ GRAPH {g} {{ ?s ?p ?o }} }}'))
    if len(rows) != 1 or int(rows[0].n) != 4 or not client.ask(PREFIX + f'ASK {{ GRAPH {g} {{ {triples} }} }}'):
        raise ValueError('Grafo de teste divergente; nenhuma limpeza automática.')
    pattern = f'{s} <{NS}data> ?d ; <{NS}inicio> ?i ; <{NS}fim> ?f .'
    # A ordenação direta de xsd:date/time não é uniforme entre motores.
    # Testar também a forma portável xsd:dateTime, para estes dados sem fuso.
    direct = PREFIX + f'''SELECT ?dateOK ?timeOK ?reverse WHERE {{ GRAPH {g} {{
      {pattern}
      BIND(?d >= "2022-09-01"^^xsd:date && ?d < "2022-09-03"^^xsd:date AS ?dateOK)
      BIND(?i < ?f AS ?timeOK)
      BIND(?i >= ?f AS ?reverse)
    }} }}'''
    row = list(client.select(direct))[0]
    print(f'Comparação direta: date={row.dateOK}; time={row.timeOK}; inversa={row.reverse}')
    if row.dateOK is not None and row.dateOK.toPython() is not True:
        raise ValueError('Comparação direta de datas incorreta.')
    if row.timeOK is not None and row.timeOK.toPython() is not True:
        raise ValueError('Comparação direta de horas incorreta.')
    if row.reverse is not None and row.reverse.toPython() is not False:
        raise ValueError('Comparação direta inversa incorreta.')
    temporal = PREFIX + f'''ASK {{ GRAPH {g} {{
      {pattern}
      BIND(xsd:dateTime(CONCAT(STR(?d), "T", STR(?i))) AS ?start)
      BIND(xsd:dateTime(CONCAT(STR(?d), "T", STR(?f))) AS ?end)
      FILTER(datatype(?d)=xsd:date && datatype(?i)=xsd:time && datatype(?f)=xsd:time &&
      ?start >= "2022-09-02T00:00:00"^^xsd:dateTime && ?start < ?end &&
      ?end > "2022-09-02T20:00:00"^^xsd:dateTime && !(?start >= ?end))
    }} }}'''
    if not client.ask(temporal):
        raise ValueError('Comparação temporal portável xsd:dateTime falhou.')


def prepare(client, state=STATE):
    if state.exists():
        raise ValueError('Já existe um teste registado. Não repetir a preparação; verificar o estado.')
    verify_snapshot()
    if named_graphs(client):
        raise ValueError('Existem grafos nomeados com dados; não iniciar o ensaio de referência.')
    token = uuid4().hex
    g, s, triples = marker(token, 'inicial')
    state.parent.mkdir(parents=True, exist_ok=True)
    # Registar antes de escrever; conservar em caso de falha/timeout.
    with state.open('x', encoding='ascii') as handle:
        handle.write(token + '\n')
    client.update(PREFIX + f'INSERT DATA {{ GRAPH {g} {{ {triples} }} }}')
    check_marker(client, token, 'inicial')
    client.update(f'''DELETE {{ GRAPH {g} {{ {s} <{NS}estado> "inicial" }} }}
        INSERT {{ GRAPH {g} {{ {s} <{NS}estado> "atualizado" }} }}
        WHERE {{ GRAPH {g} {{ {s} <{NS}estado> "inicial" }} }}''')
    check_marker(client, token)
    verify_snapshot()
    print('INSERT e UPDATE confirmados; quatro triplos no grafo de teste.')
    print('Agora parar e reiniciar o Fuseki manualmente, sem apagar a pasta TDB2.')


def term_key(term):
    if term is None:
        return ('unbound',)
    if isinstance(term, URIRef):
        return ('iri', str(term))
    if isinstance(term, BNode):
        raise ValueError('Resultado com nó anónimo; comparação por identificador não suportada.')
    if isinstance(term, Literal):
        datatype = term.datatype or (None if term.language else XSD.string)
        # RDF 1.1: literal simples e xsd:string equivalentes. Para tipos
        # temporais e inteiros usar a forma normalizada do mesmo datatype.
        if datatype in (XSD.date, XSD.time, XSD.dateTime, XSD.integer) and term.value is not None:
            term = Literal(str(term), datatype=datatype, normalize=True)
        return ('literal', str(term), str(datatype or ''), (term.language or '').lower())
    raise ValueError('Termo RDF inesperado.')


def result_key(result):
    return tuple(str(v) for v in result.vars), Counter(tuple(term_key(v) for v in row) for row in result)


def compare_results(local, remote, name):
    lv, lr = result_key(local)
    rv, rr = result_key(remote)
    if lv != rv or lr != rr:
        raise ValueError(f'{name}: resultados divergentes (linhas só local: {sum((lr-rr).values())}; só Fuseki: {sum((rr-lr).values())}).')
    return sum(lr.values())


def compare_all(client, source=SOURCE):
    graph = Graph().parse(source.resolve().as_uri(), format='xml')
    if len(graph) != 636365:
        raise ValueError('OWL local não corresponde à exportação de referência.')
    verified = 0
    for name in EXPECTED:
        n = compare_results(run_query(graph, name), run_remote(client, name), name)
        print(f'{name}: {n} linhas equivalentes', flush=True)
        verified += 1
    for version_id in SCOPES:
        bindings = {'versao': ADS['versaohorario-' + version_id]}
        for name in ('aulas_por_versao','sobrelotacao_por_versao','capacidade_indeterminada_por_versao'):
            n = compare_results(run_query(graph, name, bindings), run_remote(client, name, bindings), name + '/' + version_id)
            print(f'{name}/{version_id}: {n} linhas equivalentes', flush=True)
            verified += 1
    return verified


def confirm(client, state=STATE, source=SOURCE):
    token = state.read_text(encoding='ascii').strip()
    g, _, triples = marker(token)
    verify_snapshot()
    if named_graphs(client) != {g[1:-1]}:
        raise ValueError('Grafos nomeados inesperados; nenhuma limpeza automática.')
    check_marker(client, token)
    print('Marcador persistente e comparações temporais confirmados.')
    verify_queries(client)
    n = compare_all(client, source)
    print(f'{n} conjuntos de resultados equivalentes (nove consultas, três âmbitos).')
    # Revalidar imediatamente antes de apagar; só eliminar os quatro triplos próprios.
    check_marker(client, token)
    client.update(PREFIX + f'DELETE DATA {{ GRAPH {g} {{ {triples} }} }}')
    if named_graphs(client):
        raise ValueError('Restam dados em grafos nomeados; verificar antes de prosseguir.')
    verify_snapshot()
    state.unlink()
    print('Grafo de teste limpo; 636365 triplos do grafo padrão confirmados.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--preparar', action='store_true')
    modes.add_argument('--confirmar', action='store_true')
    args = parser.parse_args()
    try:
        client = FusekiClient(timeout=180, allow_update=True)
        prepare(client) if args.preparar else confirm(client)
    except (ValueError, OSError, FusekiError) as exc:
        print(f'ERRO: {exc}', file=sys.stderr)
        print('Não repetir escritas automaticamente. Conservar o token e verificar o estado do servidor.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
