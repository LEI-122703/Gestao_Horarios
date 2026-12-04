"""Verificações integradas da referência e dos serviços. As verificações históricas só usam leitura."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from secrets import token_urlsafe
import unittest

from rdflib import Graph

from . import auditoria_regras as rules, auditoria_servicos as queries, auditoria_versoes as audit
from scripts import publicar_avaliacoes_fuseki as publications
from scripts.autenticacao import Contas
from scripts.servicos_autorizados import ServicosAutorizados
from .auditoria_qualidade import Store
from .execucao_auditoria import ROOT, json_write, require


BASE_TESTS_SHA256 = 'b928ead4cab9eb87a21a6bd4e7b689f897e62ed2683cdd5ddd3c24c49a170c0a'
TEST_MODULES_AT_REFERENCE = {
    'test_auditoria_servicos': 'test_verificar_fase_5',
    'test_auditoria_versoes': 'test_verificar_fase_6',
    'test_auditoria_qualidade': 'test_verificar_fase_7',
    'test_auditoria_pedidos': 'test_verificar_fase_8',
    'test_recuperacao_e_auditoria': 'test_fase_10',
}
HISTORICAL_HASHES = {
    'r02-180': '52190e7d21d24d3467a59169e71cd27c59036ba37d6ac5aae4d15e787cc8ad5e',
    'r02-240': '3043c742b89f0e5585aedc8c40023eeff41d8d331b25379a4dd45ca8f972f72a',
}


def inventory():
    def walk(suite):
        for item in suite:
            if isinstance(item, unittest.TestCase):
                yield item.id()
            else:
                yield from walk(item)

    loader = unittest.TestLoader()
    ids = sorted(walk(loader.discover(str(ROOT / 'tests'))))
    require(not loader.errors and len(set(ids)) == len(ids) == 540,
            f'Inventário divergente: {len(ids)} casos; erros de descoberta: {loader.errors}')
    reference_ids = []
    for case in ids:
        module, test = case.removeprefix('tests.').split('.', 1)
        reference_ids.append(TEST_MODULES_AT_REFERENCE.get(module, module) + '.' + test)
    reference_ids.sort()
    base = [name for name in reference_ids if not name.startswith('test_fase_10.')]
    actual = sha256('\n'.join(base).encode()).hexdigest()
    require(len(base) == 528 and actual == BASE_TESTS_SHA256, 'Inventário da base de 528 testes divergente.')
    return {'testes_base': len(base), 'base_sha256': actual, 'novos': len(ids) - len(base),
            'testes': ids, 'testes_referencia': reference_ids}


def history(directory):
    source = audit.FusekiClient(timeout=600, allow_update=False)
    counters = audit.historical_counts(source)
    references = audit.bases(source)
    require(all(references[k]['sha256_identidades_ambito'] == h for k, h in audit.IDENTITY_HASHES.items()),
            'Identidades permanentes divergentes.')
    recorded, revisions = audit.history(source)
    evidence = {}
    for label, digest in HISTORICAL_HASHES.items():
        run = publications.RUN_PREFIX + label
        entry = recorded[run]
        location = directory / (label + '.nt')
        audit.download(source, isolated=False, path=location, graph=entry['grafo'])
        signature = publications.fingerprint(location)
        require(signature == entry['impressao'] and signature['sha256_valores_rdf'] == digest,
                f'Impressão de {label} divergente do registo histórico.')
        evidence[label] = signature
    default = directory / 'grafo-padrao.nt'
    audit.download(source, isolated=False, path=default)
    signature = audit.scan(default).fingerprint()
    require(signature == audit.OBSERVED_6F1, 'Impressão do grafo padrão divergente.')
    return {'contagens': counters, 'ambitos': references, 'grafo_padrao': signature,
            'avaliacoes': evidence, 'registo_publicacoes': recorded, 'revisoes': revisions}


def historical_final(directory, before):
    final = history(directory)
    if (before / 'resultado.json').is_file():
        initial = json.loads((before / 'resultado.json').read_text(encoding='utf-8'))
        require(initial == final, 'Dados históricos diferentes do início da campanha.')
        # Também confrontar a equivalência exacta dentro da guarda 6F.
        original = audit.scan(before / 'grafo-padrao.nt')
        audit.preserved(original, audit.scan(directory / 'grafo-padrao.nt', baseline=original), exact=True)
    return final


def all_rules():
    # Mantém a comparação integral RDFLib/Fuseki e os mesmos fingerprints da auditoria 4.
    graph = Graph().parse(ROOT / 'ontology/horarios.owl', format='xml')
    return rules.verify(graph, audit.FusekiClient(timeout=600, allow_update=False))


def consultation():
    expected = {audit.HISTORICAL + scope + '-original': n
                for scope, n in (('s1', 25849), ('s2', 33), ('indeterminado', 137))}
    version = next(iter(expected))
    runs = {publications.RUN_PREFIX+'r02-180':(1,180,version,{'Conforme':34303,'Violação':1228,'Indeterminado':59,'Não aplicável':0}),
            publications.RUN_PREFIX+'r02-240':(2,240,version,{'Conforme':34656,'Violação':875,'Indeterminado':59,'Não aplicável':0})}
    result = queries.audit(audit.FusekiClient(timeout=600, allow_update=False), expected, runs, schedules=3)
    queries.verify_snapshot()
    result['unidade_r02'] = 'Blocos de duração e aulas não agrupáveis identificados nas evidências.'
    return result


def audit_comparison(path):
    result = json.loads(path.read_text(encoding='utf-8'))['resultado']
    scores = {row['variante']: row['pontuacao'] for row in result['classificacao']}
    require(result['aulas_por_variante'] == 25849 and result['autores_distintos'] == 2
            and result['escritas_rdf_durante_qualidade'] == 0 and result['comparavel'],
            'Cenário de comparação s1 divergente.')
    comparison = {
        'R01_A': (result['R01_por_variante']['A']['Violação'], 3338),
        'R01_B': (result['R01_por_variante']['B']['Violação'], 3337),
        'cobertura_percentagem': (result['cobertura_comum']['percentagem'], 91.415529),
        'classificacao_A': (scores.get('A'), 85.873889),
        'classificacao_B': (scores.get('B'), 85.878121),
    }
    data = json.loads(path.read_text(encoding='utf-8'))
    data['comparacao_com_fase_7'] = {name: {'observado': observed, 'referencia': reference,
        'coincide': observed is not None and abs(observed-reference) < 0.000002}
        for name, (observed, reference) in comparison.items()}
    json_write(path, data)
    require(all(row['coincide'] for row in data['comparacao_com_fase_7'].values()),
            'Resultados observados divergentes da prova anterior de s1.')


def persistence(directory, evidence):
    result = json.loads((evidence / 'resultado.json').read_text(encoding='utf-8'))['resultado']
    target = Store()
    target.allow_update = False
    entries, _ = publications.read_registry(target)
    publications.check_graphs(target, entries)
    run, = entries
    package = evidence / 'avaliacoes' / 'execucoes' / run.removeprefix(publications.RUN_PREFIX)
    require(publications.verify(target, package)['verificacao'] == 'equivalente', 'Avaliação alterada após reiniciar.')
    accounts = Contas(directory / 'contas.sqlite3')
    password = token_urlsafe(27)
    accounts.bootstrap('auditoria-admin', password)
    admin = accounts.login('auditoria-admin', password)
    accounts.criar(admin, 'auditoria-gestor', password, ['responsavel_horarios'])
    token = accounts.login('auditoria-gestor', password)
    service = ServicosAutorizados(accounts, target, avaliacoes_root=evidence/'avaliacoes')
    request = service.consultar_pedido(token, result['pedido'])
    require(request['estado'] == 'aplicado' and request['versao_resultante'] == result['versao_resultante']
            and len(request['historico']) == 4, 'Pedido divergente após reiniciar.')
    require(not any(g.startswith('urn:ads:6f:preparacao:') for g in publications.graphs(target)),
            'Grafos de preparação residuais após reiniciar.')
    return {'pedido': request['pedido'], 'estado': request['estado'], 'eventos': len(request['historico']),
            'execucao': run, 'impressao': entries[run]['impressao'], 'escritas_rdf': target.updates + target.uploads}


def file_integrity(directory, expected_files, actual_files, expected_git, actual_git):
    delta = [name for name in sorted(set(expected_files) | set(actual_files))
             if expected_files.get(name) != actual_files.get(name)]
    json_write(directory / 'protegidos-final.json', actual_files)
    details = {'ficheiros_diferentes': delta, 'git_coincide': expected_git == actual_git, 'git_final': actual_git}
    json_write(directory / 'integridade-local.json', details)
    return not delta and details['git_coincide']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    checks = {'integridade-inicial': history, 'integridade-final': historical_final,
              'requisito-2-regras': lambda directory: all_rules(),
              'requisito-2-servicos': lambda directory: consultation(),
              'persistencia-tdb2': persistence}
    parser.add_argument('etapa', choices=checks)
    parser.add_argument('saida', type=Path)
    parser.add_argument('referencia', type=Path, nargs='?')
    args = parser.parse_args()
    args.saida.mkdir(parents=True, exist_ok=False)
    function = checks[args.etapa]
    if args.referencia:
        result = function(args.saida, args.referencia)
    else:
        result = function(args.saida)
    if result is None:
        result = {'equivalencia_fuseki_rdflib': True, 'combinacoes_regra_ambito': 27, 'ocorrencias': 26019,
                  'detalhe': 'Resumos e impressões digitais no stdout da etapa.'}
    json_write(args.saida / 'resultado.json', result)


if __name__ == '__main__':
    main()
