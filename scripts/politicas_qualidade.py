"""7C: políticas locais versionadas e cobertura comum (sem ranking nem Fuseki)."""
import argparse
import json
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from rdflib import URIRef
from . import criterios_qualidade as q
from .avaliacoes_versionadas import canonical, digest, read_json

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = ROOT / 'tmp/7c/politicas'
MODOS = ('estrita', 'intersecao-comum')
ESTADOS = (q.C, q.V, q.I, q.N, q.SEM_RESULTADO)


def validate_config(config):
    if not isinstance(config, dict) or set(config) != {'pesos', 'modo', 'cobertura_minima_percentagem'}:
        raise ValueError('Estrutura da política de qualidade inválida.')
    weights = config['pesos']
    if not isinstance(weights, dict) or set(weights) != set(q.CRITERIOS):
        raise ValueError('É necessário explicitar o peso dos oito critérios.')
    if any(type(w) is not int or not 0 <= w <= 100 for w in weights.values()) or not sum(weights.values()):
        raise ValueError('Pesos inteiros de 0 a 100; soma positiva.')
    mode, threshold = config['modo'], config['cobertura_minima_percentagem']
    if mode not in MODOS or type(threshold) is not int or not 1 <= threshold <= 100:
        raise ValueError('Modo ou cobertura mínima inválidos.')
    if mode == 'estrita' and threshold != 100:
        raise ValueError('A política estrita exige cobertura de 100%.')
    return {'pesos': dict(weights), 'modo': mode, 'cobertura_minima_percentagem': threshold}


def validate_history(entries):
    if not isinstance(entries, list):
        raise ValueError('Histórico inválido.')
    rows = []
    for i, row in enumerate(entries, 1):
        if not isinstance(row, dict) or set(row) != {'revisao', 'anterior_sha256', 'configuracao', 'sha256'}:
            raise ValueError('Formato de revisão inválido.')
        config = validate_config(row['configuracao'])
        content = {'revisao': i, 'anterior_sha256': rows[-1]['sha256'] if rows else None, 'configuracao': config}
        if (type(row['revisao']) is not int or row['revisao'] != i
                or row['anterior_sha256'] != content['anterior_sha256'] or row['sha256'] != digest(content)):
            raise ValueError('Cadeia de revisões inválida.')
        if rows and rows[-1]['configuracao'] == config:
            raise ValueError('Revisão consecutiva redundante.')
        rows.append(dict(content, sha256=row['sha256']))
    return rows


def history(root=DEFAULT_ROOT):
    paths = sorted(Path(root).glob('revisao-*.json'))
    if any(p.name != f'revisao-{i:06d}.json' for i, p in enumerate(paths, 1)):
        raise ValueError('Lacuna no histórico de políticas.')
    return validate_history([read_json(p) for p in paths])


def register(root, config, *, expected_revision):
    config = validate_config(config)
    if type(expected_revision) is not int or expected_revision < 0:
        raise ValueError('Revisão esperada inválida.')
    root = Path(root)
    rows = history(root)
    if len(rows) != expected_revision:
        raise ValueError('Histórico alterado: revisão esperada desatualizada.')
    if rows and rows[-1]['configuracao'] == config:
        raise ValueError('Política igual à última revisão.')
    row = {'revisao': len(rows)+1, 'anterior_sha256': rows[-1]['sha256'] if rows else None, 'configuracao': config}
    row['sha256'] = digest(row)
    root.mkdir(parents=True, exist_ok=True)
    # Escritor local controlado, sem substituir revisões existentes.
    with (root / f"revisao-{row['revisao']:06d}.json").open('x', encoding='utf-8') as out:
        out.write(canonical(row)+'\n')
    return row


@dataclass(frozen=True)
class CoberturaComum:
    criterio: str
    motivos: tuple
    elegiveis: frozenset
    comuns: frozenset
    excluidas: frozenset
    nao_aplicaveis: frozenset
    cobertura: Fraction | None
    parcial: bool
    por_versao: object

    @property
    def comparavel(self):
        return not self.motivos


def cobertura_comum(criterio, metricas, config):
    """Interseção n-ária de ocorrências C/V; não decide ranking ou proveniência.

    metricas: mapa identificador de versão -> Metrica (ou None se inativa).
    Nenhum critério de peso positivo é descartado automaticamente.
    """
    config = validate_config(config)
    if criterio not in q.CRITERIOS or config['pesos'][criterio] == 0:
        raise ValueError('Critério não selecionado pela política.')
    if not hasattr(metricas, 'items') or len(metricas) < 2 or any(not isinstance(k, str) or not k.strip() for k in metricas):
        raise ValueError('São necessárias pelo menos duas versões distintas.')
    reasons = []
    states = {}
    for version, metric in metricas.items():
        if metric is None:
            reasons.append(f'{version}:criterio-nao-executado')
            continue
        if not isinstance(metric, q.Metrica) or metric.criterio != criterio:
            raise ValueError('Métrica de critério incompatível.')
        if any(not isinstance(o, URIRef) or s not in ESTADOS for o, s in metric.estados.items()):
            raise ValueError('Identidades ou estados inválidos na métrica.')
        states[version] = metric.estados
    empty = frozenset()
    if reasons:
        return CoberturaComum(criterio,tuple(reasons),empty,empty,empty,empty,None,False,MappingProxyType({}))
    populations = [frozenset(s) for s in states.values()]
    nonapp = [frozenset(o for o, state in s.items() if state == q.N) for s in states.values()]
    if any(p != populations[0] for p in populations): reasons.append('ocorrencias-diferentes')
    if any(n != nonapp[0] for n in nonapp): reasons.append('aplicabilidade-diferente')
    if reasons:
        return CoberturaComum(criterio,tuple(reasons),empty,empty,empty,empty,None,False,MappingProxyType({}))
    eligible = populations[0] - nonapp[0]
    evaluated = {v: frozenset(o for o,s in rows.items() if s in (q.C,q.V)) for v,rows in states.items()}
    common = frozenset.intersection(*evaluated.values())
    excluded = eligible-common
    coverage = Fraction(100*len(common),len(eligible)) if eligible else None
    if not eligible: reasons.append('sem-elegiveis')
    elif not common: reasons.append('sem-avaliacao-comum')
    if coverage is not None and coverage < config['cobertura_minima_percentagem']:
        reasons.append('cobertura-comum-insuficiente')
    # Estrita implica 100%; a parcial usa o mesmo denominador em todas as versões.
    details = {}
    for version, rows in states.items():
        violations = frozenset(o for o,s in rows.items() if s == q.V)
        details[version] = MappingProxyType({
            'avaliadas': len(evaluated[version]),
            'cobertura_individual': Fraction(100*len(evaluated[version]),len(eligible)) if eligible else None,
            'violacoes_comuns': len(violations & common),
            'violacoes_excluidas': len(violations & excluded),
            'conformes_excluidas': sum(rows[o] == q.C for o in excluded),
            'indeterminadas_excluidas': sum(rows[o] == q.I for o in excluded),
            'sem_resultado_excluidas': sum(rows[o] == q.SEM_RESULTADO for o in excluded),
            'pontuacao_comum': Fraction(100*(len(common)-len(violations & common)),len(common)) if common and not reasons else None,
        })
    return CoberturaComum(criterio,tuple(reasons),eligible,common,excluded,nonapp[0],coverage,bool(excluded),MappingProxyType(details))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raiz', type=Path, default=DEFAULT_ROOT, help='Diretório local de confiança (não expor na web).')
    sub = parser.add_subparsers(dest='acao', required=True)
    sub.add_parser('listar')
    reg = sub.add_parser('registar')
    reg.add_argument('--config', type=Path, required=True)
    reg.add_argument('--revisao-esperada', type=int, required=True)
    args = parser.parse_args()
    try:
        value = history(args.raiz) if args.acao == 'listar' else register(args.raiz, read_json(args.config), expected_revision=args.revisao_esperada)
        print(json.dumps(value, ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(1, f'Política recusada: {exc}\n')


if __name__ == '__main__':
    main()
