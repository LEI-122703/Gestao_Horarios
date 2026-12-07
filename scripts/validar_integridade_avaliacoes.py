"""Verifica configurações, execuções e resultados explícitos sem alterar o RDF."""
import argparse
from collections import Counter
from datetime import datetime
from functools import lru_cache
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from rdflib import DCTERMS, Graph, Literal, OWL, RDF, RDFS, URIRef, XSD

if __package__:
    from .modelo_ontologia import BASE as ADS, ROOT, RULE, load_model
    from .validar_integridade_versoes import controlled_values, explicit_members, links
else:
    from modelo_ontologia import BASE as ADS, ROOT, RULE, load_model
    from validar_integridade_versoes import controlled_values, explicit_members, links


DURACAO = ADS['regra-duracao-consecutiva']
VIOLACAO = ADS['validacao-violacao']
SEM_DADOS = ADS['metrica-sem-dados']
CONTAGENS = ('elegiveisAvaliacao', 'avaliadosAvaliacao', 'indeterminadosAvaliacao',
             'conformesAvaliacao', 'emViolacaoAvaliacao')
INTEGER_TYPES = {XSD.integer, XSD.nonNegativeInteger, XSD.positiveInteger, XSD.int, XSD.long,
                 XSD.short, XSD.byte, XSD.nonPositiveInteger, XSD.negativeInteger,
                 XSD.unsignedLong, XSD.unsignedInt, XSD.unsignedShort, XSD.unsignedByte}


CAPACITY_TARGETS = {ADS.Aula, ADS.OcorrenciaAula, ADS.Sala, ADS.VersaoHorario}


def is_web_iri(value):
    if not isinstance(value, URIRef) or any(char.isspace() for char in value):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme in {'http', 'https'} and bool(parsed.hostname)
    except ValueError:
        return False


def text(value):
    return (isinstance(value, Literal) and value.datatype in (None, XSD.string)
            and not value.language and bool(str(value).strip()))


def number(value):
    if (not isinstance(value, Literal) or value.ill_typed
            or value.datatype not in INTEGER_TYPES | {XSD.decimal}):
        return None
    data = value.toPython()
    if type(data) not in (int, Decimal) or not Decimal(data).is_finite():
        return None
    return data


class Integrity:
    def __init__(self, graph):
        self.graph = graph
        self.issues = []
        # Grafo estável durante uma validação. Cache por instância, nunca global.
        self._parents = lru_cache(maxsize=256)(self._class_parents)
        self._target_types = lru_cache(maxsize=32768)(self._read_target_types)
        self._lesson_versions = lru_cache(maxsize=32768)(
            lambda lesson: frozenset(self.values(lesson, 'pertenceAVersao', 'incluiAulaNaVersao')))
        self._used_rules = lru_cache(maxsize=128)(
            lambda run: frozenset(self.values(run, 'usaConfiguracaoRegra')))

    def _class_parents(self, cls):
        return frozenset(self.graph.transitive_objects(cls, RDFS.subClassOf))

    def _read_target_types(self, target):
        return frozenset(parent for cls in self.graph.objects(target, RDF.type)
                         if isinstance(cls, URIRef) for parent in self._parents(cls))

    def issue(self, code, node, detail):
        self.issues.append((code, str(node), detail))

    def values(self, node, prop, inverse=None):
        if inverse:
            return links(self.graph, node, ADS[prop], ADS[inverse])
        return set(self.graph.objects(node, ADS[prop]))

    def one(self, node, prop, check, *, optional=False, inverse=None):
        values = self.values(node, prop, inverse)
        if optional and not values:
            return None
        if len(values) == 1:
            value = next(iter(values))
            if check(value):
                return value
        self.issue(prop, node, 'esperava-se um único valor explícito válido')
        return None

    def ref(self, node, prop, members, *, optional=False, inverse=None):
        return self.one(node, prop, lambda value: isinstance(value, URIRef) and value in members,
                        optional=optional, inverse=inverse)

    def numeric(self, node, prop, low=None, high=None, *, integer=False, optional=False):
        def acceptable(term):
            value = number(term)
            return (value is not None and (not integer or type(value) is int)
                    and (low is None or value >= low) and (high is None or value <= high))

        term = self.one(node, prop, acceptable, optional=optional)
        return number(term)

    def unique(self, keys, code):
        counts = Counter(key for _, key in keys)
        for node, key in keys:
            if counts[key] > 1:
                self.issue(code, node, f'chave repetida {key}')

    def check_rules(self, rules, configs, people):
        keys = []
        owners = {}
        revisions = {}
        previous = {}
        active = {}
        natures = controlled_values(self.graph, ADS.NaturezaRestricao)
        for node in sorted(configs):
            rule = self.ref(node, 'configuracaoDaRegra', rules, inverse='temConfiguracaoRegra')
            revision = self.numeric(node, 'revisaoRegra', 1, integer=True)
            if rule is not None and revision is not None:
                keys.append((node, (str(rule), revision)))
            owners[node] = rule
            revisions[node] = revision
            flag = self.one(node, 'regraAtiva', is_boolean)
            active[node] = flag is not None and flag.toPython()
            self.ref(node, 'naturezaRestricao', natures)
            self.ref(node, 'autorConfiguracaoRegra', people, optional=True)
            self.one(node, 'criadaEmConfiguracaoRegra', is_datetime, optional=True)
            self.one(node, 'gravidadeConfiguracaoRegra', text, optional=True)
            previous[node] = self.ref(node, 'revisaoAnteriorRegra', configs, optional=True)
            if rule == DURACAO:
                self.numeric(node, 'duracaoMaximaMinutos', 1, integer=True)
            elif self.values(node, 'duracaoMaximaMinutos'):
                self.issue('duracaoMaximaMinutos', node, 'parâmetro reservado à regra de duração consecutiva')
        self.unique(keys, 'revisao-regra-repetida')
        for node, earlier in previous.items():
            if earlier is not None and (owners[node] is None or owners[node] != owners[earlier]
                                        or revisions[node] is None or revisions[earlier] is None
                                        or revisions[earlier] >= revisions[node]):
                self.issue('revisao-regra-anterior', node, 'a origem deve ser revisão anterior da mesma regra')
        return owners, active

    def check_policies(self, policies, weights, criteria, configs, people):
        keys = []
        positive = {node: set() for node in policies}
        chosen = {node: set() for node in policies}
        for node in sorted(policies):
            identity = self.one(node, 'identificadorConfiguracaoAvaliacao', text)
            revision = self.numeric(node, 'revisaoConfiguracaoAvaliacao', 1, integer=True)
            if identity is not None and revision is not None:
                keys.append((node, (str(identity), revision)))
            self.one(node, 'normalizacaoAvaliacao', text)
            self.one(node, 'politicaIndeterminados', text)
            self.ref(node, 'autorConfiguracaoAvaliacao', people, optional=True)
            if not self.values(node, 'configuracaoQualidadeAplicaRegra') <= configs:
                self.issue('regra-na-configuracao', node, 'existe uma configuração de regra desconhecida')
        self.unique(keys, 'revisao-qualidade-repetida')
        keys = []
        for node in sorted(weights):
            owner = self.ref(node, 'pesoDaConfiguracao', policies, inverse='temPesoCriterio')
            criterion = self.ref(node, 'criterioDoPeso', criteria)
            weight = self.numeric(node, 'valorPeso', 0)
            if owner is not None and criterion is not None:
                keys.append((node, (str(owner), str(criterion))))
                chosen[owner].add(criterion)
                if weight is not None and weight > 0:
                    positive[owner].add(criterion)
        self.unique(keys, 'criterio-repetido')
        for node, members in positive.items():
            if not members:
                self.issue('sem-pesos-positivos', node, 'a soma dos pesos da configuração deve ser positiva')
        return chosen, positive

    def check_executions(self, runs, versions, policies, references, occurrences, owners, active):
        keys = []
        run_versions = {}
        run_policies = {}
        global_values = {}
        for node in sorted(runs):
            identity = self.one(node, 'identificadorExecucao', text)
            if identity is not None:
                keys.append((node, str(identity)))
            run_versions[node] = self.ref(node, 'execucaoDaVersao', versions, inverse='temExecucaoAvaliacao')
            self.ref(node, 'usaRevisaoReferencia', references)
            self.one(node, 'dataExecucao', is_datetime)
            self.one(node, 'versaoMecanismoAvaliacao', text, optional=True)
            complete = self.one(node, 'ambitoElegivelCompleto', is_boolean)
            eligible = self.values(node, 'ocorrenciaElegivel')
            if not eligible <= occurrences:
                self.issue('ocorrencia-elegivel', node, 'o âmbito refere uma ocorrência desconhecida')
            if complete is not None and complete.toPython() and run_versions[node] is not None:
                version = run_versions[node]
                represented = {occurrence for lesson in self.values(version, 'incluiAulaNaVersao', 'pertenceAVersao')
                               for occurrence in self.values(lesson, 'representaOcorrencia', 'temRepresentacao')}
                if not eligible <= represented:
                    self.issue('ocorrencia-fora-da-versao', node, 'o âmbito contém ocorrências de outra versão')
            policy = self.ref(node, 'usaConfiguracaoAvaliacao', policies)
            run_policies[node] = policy
            used = self.values(node, 'usaConfiguracaoRegra')
            if not used <= owners.keys() or any(not active.get(item) for item in used):
                self.issue('regra-na-execucao', node, 'existem configurações desconhecidas ou inativas')
            base_rules = [owners[item] for item in used if owners.get(item) is not None]
            if len(set(base_rules)) != len(base_rules):
                self.issue('revisoes-na-execucao', node, 'uma regra tem mais de uma revisão na mesma execução')
            if policy is not None and used != self.values(policy, 'configuracaoQualidadeAplicaRegra'):
                self.issue('configuracao-da-execucao', node, 'as configurações de regra divergem da política de qualidade')
            global_values[node] = self.numeric(node, 'classificacaoGlobal', 0, 100, optional=True)
        self.unique(keys, 'identificador-execucao-repetido')
        return run_versions, run_policies, global_values

    def check_results(self, runs, owners, lessons, violations, versions):
        keys = []
        violation_keys = []
        states = controlled_values(self.graph, ADS.EstadoValidacao)
        domain_classes = {cls for cls in self.graph.subjects(RDF.type, OWL.Class)
                          if isinstance(cls, URIRef) and str(cls).startswith(str(ADS))}
        for node in sorted(explicit_members(self.graph, ADS.ResultadoValidacao)):
            run = self.ref(node, 'resultadoDaExecucao', runs, inverse='temResultadoValidacao')
            config = self.ref(node, 'resultadoDaConfiguracaoRegra', owners)
            scope = self.one(node, 'identificadorAmbito', text)
            status = self.ref(node, 'estadoResultado', states)
            self.one(node, 'justificacaoResultado', text)
            self.one(node, 'referenciaEvidencia', text, optional=True)
            numbers = [self.numeric(node, prop, optional=True) for prop in
                       ('valorObservadoResultado', 'limiteEsperadoResultado')]
            if any(value is not None for value in numbers) or self.values(node, 'unidadeResultado'):
                self.one(node, 'unidadeResultado', text)
            violation = self.ref(node, 'registaViolacao', violations, inverse='violacaoDoResultado',
                                 optional=status != VIOLACAO)
            if violation is not None:
                violation_keys.append((node, str(violation)))
                if status != VIOLACAO or self.values(violation, 'violaRegra', 'temViolacaoDaRegra') != {owners.get(config)}:
                    self.issue('evidencia-da-violacao', node, 'a violação deve corresponder ao estado e à identidade da regra')
            if run is not None and config is not None:
                if config not in self._used_rules(run):
                    self.issue('regra-do-resultado', node, 'esta revisão não foi utilizada na execução')
                if scope is not None:
                    keys.append((node, (str(run), str(config), str(scope))))
            targets = self.values(node, 'entidadeAvaliada')
            allowed = CAPACITY_TARGETS if owners.get(config) == RULE else domain_classes
            version = runs.get(run)
            for target in sorted(targets):
                self.check_target(node, target, allowed, version, lessons)
            involved = self.values(violation, 'violacaoDaAula', 'temViolacao') if violation is not None else set()
            if version is not None:
                if (targets & versions) - {version} or any(
                    self._lesson_versions(lesson) != {version}
                    for lesson in (targets & lessons) | involved
                ):
                    self.issue('versao-do-resultado', node, 'pelo menos uma entidade pertence a outra versão')
        self.unique(keys, 'resultado-repetido')
        self.unique(violation_keys, 'violacao-reutilizada')

    def check_target(self, result, target, allowed, version, lessons):
        if not isinstance(target, URIRef):
            self.issue('entidade-avaliada', result, 'uma entidade avaliada exige um IRI')
            return
        if not any(self.graph.predicate_objects(target)):
            self.issue('entidade-avaliada-inexistente', result, f'{target} não está descrito no grafo')
            return
        types = self._target_types(target)
        if not types & allowed:
            self.issue('tipo-da-entidade-avaliada', result, f'{target} exige um tipo de domínio compatível com a regra')
        if not str(target).startswith(str(ADS)):
            sources = self.graph.objects(target, DCTERMS.source)
            if not is_web_iri(target) or not any(is_web_iri(source) for source in sources):
                self.issue('proveniencia-da-entidade-avaliada', result,
                           f'{target} exige um IRI HTTP(S) e uma fonte HTTP(S) explícita em dcterms:source')
        if version is not None and ADS.OcorrenciaAula in types:
            representations = self.values(target, 'temRepresentacao', 'representaOcorrencia') & lessons
            if not any(self._lesson_versions(lesson) == {version}
                       for lesson in representations):
                self.issue('versao-do-resultado', result, f'{target} não tem representação na versão da execução')

    def check_quality(self, runs, run_policies, global_values, criteria, versions, chosen, positive):
        keys = []
        scored = {run: set() for run in runs}
        states = controlled_values(self.graph, ADS.EstadoMetrica)
        for node in sorted(explicit_members(self.graph, ADS.AvaliacaoQualidade)):
            run = self.ref(node, 'avaliacaoDaExecucao', runs, inverse='temAvaliacaoDaExecucao')
            version = self.ref(node, 'avaliacaoDaVersao', versions, inverse='temAvaliacao')
            criterion = self.ref(node, 'usaCriterio', criteria, inverse='utilizadoNaAvaliacao')
            state = self.ref(node, 'estadoAvaliacaoQualidade', states)
            unit = self.one(node, 'unidadeAvaliacao', text)
            if (criterion is not None and unit is not None
                    and {str(term) for term in self.values(criterion, 'unidadeMedidaCriterio')} != {str(unit)}):
                self.issue('unidade-da-metrica', node, 'a unidade diverge da definição do critério')
            if run is not None:
                if version != runs[run]:
                    self.issue('versao-da-metrica', node, 'a versão diverge da execução')
                if criterion is not None:
                    keys.append((node, (str(run), str(criterion))))
                    if criterion not in chosen.get(run_policies[run], set()):
                        self.issue('criterio-da-metrica', node, 'critério ausente da configuração da execução')
            partitioned = criterion is not None and bool(self.values(criterion, 'regraRelacionadaCriterio'))
            counts = [self.numeric(node, prop, 0, integer=True, optional=index >= 3 and not partitioned)
                      for index, prop in enumerate(CONTAGENS)]
            eligible, evaluated, unknown, compliant, violated = counts
            coverage = self.numeric(node, 'coberturaAvaliacao', 0, 100, optional=eligible in (0, None))
            score = self.numeric(node, 'pontuacaoNormalizada', 0, 100, optional=True)
            bounds = (0, 100) if unit is not None and str(unit) == '%' else (None, None)
            observed = self.numeric(node, 'valorAvaliacao', *bounds, optional=not evaluated)
            if all(value is not None for value in counts[:3]):
                if eligible != evaluated + unknown:
                    self.issue('contagens-incoerentes', node, 'elegíveis devem coincidir com avaliadas mais indeterminadas')
                if eligible and coverage is not None and abs(Decimal(coverage) - Decimal(100 * evaluated) / eligible) > Decimal('0.00000001'):
                    self.issue('cobertura-incoerente', node, 'a cobertura deve ser 100 × avaliadas / elegíveis')
                if not eligible and self.values(node, 'coberturaAvaliacao'):
                    self.issue('cobertura-sem-elegiveis', node, 'a cobertura sem denominador fica ausente')
            if (compliant is None) != (violated is None) or (compliant is not None and violated is not None
                                                            and evaluated is not None and evaluated != compliant + violated):
                self.issue('contagens-de-conformidade', node, 'avaliadas devem coincidir com conformes mais aulas em violação')
            if evaluated == 0 and (state != SEM_DADOS or self.values(node, 'pontuacaoNormalizada')
                                   or self.values(node, 'valorAvaliacao')):
                self.issue('metrica-sem-dados', node, 'sem dados avaliáveis, o estado deve ser explícito e os valores ficam ausentes')
            if evaluated and state == SEM_DADOS:
                self.issue('estado-da-metrica', node, 'há dados avaliáveis')
            if run is not None and criterion is not None and score is not None and observed is not None and evaluated:
                scored[run].add(criterion)
        for run, value in global_values.items():
            if value is not None and not positive.get(run_policies[run], set()) <= scored[run]:
                self.issue('classificacao-sem-metricas', run, 'faltam métricas calculadas com peso positivo')
        self.unique(keys, 'metrica-repetida')


def is_boolean(value):
    return (isinstance(value, Literal) and value.datatype == XSD.boolean and not value.ill_typed
            and type(value.toPython()) is bool)


def is_datetime(value):
    return (isinstance(value, Literal) and value.datatype == XSD.dateTime and not value.ill_typed
            and isinstance(value.toPython(), datetime))


def validate_evaluations(graph):
    """Valida as estruturas da Fase 1D; as violações históricas legadas ficam válidas."""
    check = Integrity(graph)
    rules = explicit_members(graph, ADS.Regra)
    criteria = explicit_members(graph, ADS.CriterioQualidade)
    configs = explicit_members(graph, ADS.ConfiguracaoRegra)
    people = explicit_members(graph, ADS.Pessoa)
    policies = explicit_members(graph, ADS.ConfiguracaoAvaliacao)
    versions = explicit_members(graph, ADS.VersaoHorario)
    references = explicit_members(graph, ADS.RevisaoDadosReferencia)
    for members, prop in ((rules, 'codigoRegra'), (criteria, 'codigoCriterio'),
                          (references, 'identificadorRevisaoReferencia')):
        keys = []
        for node in sorted(members):
            value = check.one(node, prop, text)
            if value is not None:
                keys.append((node, str(value)))
        check.unique(keys, f'{prop}-repetido')
    for reference in sorted(references):
        check.one(reference, 'referenciaDados', text)
    owners, active = check.check_rules(rules, configs, people)
    chosen, positive = check.check_policies(policies, explicit_members(graph, ADS.PesoCriterio), criteria, configs, people)
    runs, run_policies, global_values = check.check_executions(
        explicit_members(graph, ADS.ExecucaoAvaliacao), versions, policies, references,
        explicit_members(graph, ADS.OcorrenciaAula), owners, active)
    check.check_results(runs, owners, explicit_members(graph, ADS.Aula), explicit_members(graph, ADS.Violacao), versions)
    check.check_quality(runs, run_policies, global_values, criteria, versions, chosen, positive)
    result = sorted(check.issues)
    # Evitar ciclos de referência e libertar grafos grandes imediatamente.
    for cache in (check._parents, check._target_types, check._lesson_versions, check._used_rules):
        cache.cache_clear()
    del check._parents, check._target_types, check._lesson_versions, check._used_rules
    return result


def comparison_reasons(graph, left, right):
    """Verifica o contrato conservador sem calcular classificações ou ordenar versões."""
    check = Integrity(graph)
    reasons = set()
    versions = explicit_members(graph, ADS.VersaoHorario)
    schedules = explicit_members(graph, ADS.Horario) - explicit_members(graph, ADS.HorarioImportacaoIndeterminada)
    policies = explicit_members(graph, ADS.ConfiguracaoAvaliacao)
    references = explicit_members(graph, ADS.RevisaoDadosReferencia)
    semesters = explicit_members(graph, ADS.Semestre)
    executions = explicit_members(graph, ADS.ExecucaoAvaliacao)
    owners = set()
    for run in (left, right):
        if run not in executions:
            reasons.add('execucao-desconhecida')
        version = check.ref(run, 'execucaoDaVersao', versions, inverse='temExecucaoAvaliacao')
        if version is not None:
            owner = check.ref(version, 'versaoDe', schedules, inverse='temVersao')
            if owner is not None and check.ref(owner, 'referenteASemestre', semesters, inverse='temHorario') is not None:
                owners.add(owner)
        check.ref(run, 'usaConfiguracaoAvaliacao', policies)
        check.ref(run, 'usaRevisaoReferencia', references)
        check.one(run, 'versaoMecanismoAvaliacao', text)
    reasons.update(code for code, _, _ in check.issues)
    if len(owners) != 1:
        reasons.add('horario-ou-semestre')
    for prop in ('usaConfiguracaoAvaliacao', 'usaConfiguracaoRegra', 'usaRevisaoReferencia',
                 'versaoMecanismoAvaliacao', 'ocorrenciaElegivel'):
        if check.values(left, prop) != check.values(right, prop):
            reasons.add(prop)
    for run in (left, right):
        flag = check.one(run, 'ambitoElegivelCompleto', is_boolean)
        eligible = check.values(run, 'ocorrenciaElegivel')
        if flag is None or not flag.toPython() or not eligible:
            reasons.add('ambito-elegivel-incompleto')
        policy = check.ref(run, 'usaConfiguracaoAvaliacao', policies)
        positive_criteria = set()
        if policy is not None:
            for weight in check.values(policy, 'temPesoCriterio', 'pesoDaConfiguracao'):
                value = check.numeric(weight, 'valorPeso', 0)
                if value is not None and value > 0:
                    positive_criteria.update(check.values(weight, 'criterioDoPeso'))
        covered = set()
        for item in check.values(run, 'temAvaliacaoDaExecucao', 'avaliacaoDaExecucao'):
            if (check.numeric(item, 'elegiveisAvaliacao', 0, integer=True) == len(eligible)
                    and check.numeric(item, 'avaliadosAvaliacao', 0, integer=True) == len(eligible)
                    and check.numeric(item, 'coberturaAvaliacao', 0, 100, optional=True) == 100
                    and check.numeric(item, 'pontuacaoNormalizada', 0, 100, optional=True) is not None):
                covered.update(check.values(item, 'usaCriterio', 'utilizadoNaAvaliacao'))
        if not positive_criteria or not positive_criteria <= covered:
            reasons.add('cobertura-insuficiente')
    reasons.update(code for code, _, _ in check.issues)
    return sorted(reasons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--ontologia', type=Path, default=ROOT / 'ontology/horarios.owl')
    source.add_argument('--cenarios', action='store_true')
    source.add_argument('--cenarios-invalidos', action='store_true')
    args = parser.parse_args()
    if args.cenarios or args.cenarios_invalidos:
        if __package__:
            from .cenarios_avaliacao import add_assessment_scenarios, corrupt_assessment_scenarios
        else:
            from cenarios_avaliacao import add_assessment_scenarios, corrupt_assessment_scenarios
        graph = load_model()
        nodes = add_assessment_scenarios(graph)
        if args.cenarios_invalidos:
            corrupt_assessment_scenarios(graph, nodes)
    else:
        graph = Graph().parse(args.ontologia.resolve().as_uri(), format='xml')
    issues = validate_evaluations(graph)
    for code, node, detail in issues:
        print(f'{code} | {node} | {detail}')
    print(f'Violações de integridade das avaliações: {len(issues)}')
    return 1 if issues else 0


if __name__ == '__main__':
    raise SystemExit(main())
