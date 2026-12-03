"""Auditoria conjunta das nove regras sobre a referência histórica (só leitura)."""
import argparse
import hashlib
import json
from pathlib import Path
from rdflib import Graph
if __package__:
    from .motor_regras import ADS, ROOT, STATES, evaluate, load_catalog, load_snapshot, summarize
    from .cliente_fuseki import FusekiClient, FusekiError
else:
    from motor_regras import ADS, ROOT, STATES, evaluate, load_catalog, load_snapshot, summarize
    from cliente_fuseki import FusekiClient, FusekiError

# Ordem R01 a R09; estados: Conforme, Violação, Indeterminado, Não aplicável.
EXPECTED = {
    's1': (25849, [(20292,3338,2219,0),(34303,1228,59,0),(23685,0,1013,1151),
                  (24651,568,409,0),(20091,584,3993,1181),(25849,0,0,0),
                  (25849,0,0,0),(0,0,25849,0),(0,0,25849,0)]),
    's2': (33, [(8,0,25,0),(16,14,0,0),(8,0,0,25),(33,0,0,0),(2,2,4,25),
                (33,0,0,0),(33,0,0,0),(0,0,33,0),(0,0,33,0)]),
    'indeterminado': (137, [(69,3,65,0),(75,37,16,0),(72,0,16,49),(121,0,16,0),
                           (38,4,46,49),(121,0,16,0),(121,0,16,0),(0,0,137,0),(0,0,137,0)])
}


def audit_version(source, scope, catalog):
    n, expected = EXPECTED[scope]
    version = ADS[f'versaohorario-csv-iscte-2022-2023-{scope}-original']
    snapshot = load_snapshot(source, version)
    results = evaluate(snapshot, catalog=catalog)
    summary = summarize(snapshot, results)
    counts = {f'R{i:02}': dict(zip(STATES, values)) for i, values in enumerate(expected, 1)}
    if len(snapshot.aulas) != n or summary['regras'] != counts:
        raise ValueError(f'{scope}: contagens divergentes: {summary}')
    identities = {a.iri: a.ocorrencia for a in snapshot.aulas}
    fingerprints = {}
    for rule, rows in results.items():
        covered, hashes = set(), []
        for row in rows:
            if row.regra != rule or not row.aulas or len(row.aulas) != len(set(row.aulas)):
                raise ValueError(f'{scope}/{rule}: resultado inválido.')
            if any(a not in identities for a in row.aulas) or set(identities[a] for a in row.aulas) != set(row.ocorrencias):
                raise ValueError(f'{scope}/{rule}: identidade ou versão divergente.')
            covered.update(row.aulas)
            payload = json.dumps(row.as_dict(), ensure_ascii=False, sort_keys=True,
                                 separators=(',', ':'), allow_nan=False).encode('utf-8')
            hashes.append(hashlib.sha256(payload).digest())
        if covered != set(identities):
            raise ValueError(f'{scope}/{rule}: cobertura incompleta.')
        if len(hashes) != len(set(hashes)):
            raise ValueError(f'{scope}/{rule}: resultado integral duplicado.')
        fingerprints[rule] = hashlib.sha256(b''.join(sorted(hashes))).hexdigest()
    return summary, fingerprints, set(identities), set(identities.values())


def verify(graph, client=None):
    if len(graph) != 636365:
        raise ValueError('Dimensão do grafo histórico local divergente.')
    catalog = load_catalog(ROOT/'data/sample/salas.csv')
    all_aulas, all_occ = set(), set()
    for scope in EXPECTED:
        local = audit_version(graph, scope, catalog)
        if all_aulas & local[2] or all_occ & local[3]:
            raise ValueError('Identidades históricas repetidas entre âmbitos.')
        all_aulas.update(local[2]); all_occ.update(local[3])
        if client is not None and audit_version(client, scope, catalog) != local:
            raise ValueError(f'{scope}: divergência RDFLib/Fuseki.')
        print(json.dumps({'ambito': scope, 'resumo': local[0], 'sha256_resultados': local[1]},
                         ensure_ascii=False), flush=True)
        print(f'{scope}: nove regras, cobertura e identidades confirmadas' +
              ('; equivalência Fuseki/RDFLib.' if client is not None else ' em RDFLib.'), flush=True)
    if len(all_aulas) != 26019 or len(all_occ) != 26019:
        raise ValueError('Total de identidades divergente.')
    print('27 combinações regra/âmbito; 26019 aulas e ocorrências distintas; auditoria conjunta confirmada.', flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ontologia', type=Path, default=ROOT/'ontology/horarios.owl')
    p.add_argument('--fuseki', action='store_true')
    args = p.parse_args()
    try:
        verify(Graph().parse(args.ontologia, format='xml'), FusekiClient(timeout=240) if args.fuseki else None)
    except (ValueError, OSError, FusekiError) as exc:
        p.exit(1, f'ERRO: {exc}\n')


if __name__ == '__main__':
    main()
