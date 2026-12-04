"""Verifica o ciclo de pedidos de mudança de sala sobre asserções RDF."""
import argparse
from collections import defaultdict
from pathlib import Path

from rdflib import Graph

if __package__:
    from .modelo_ontologia import BASE as ADS, ROOT, load_model
    from .validar_integridade_avaliacoes import Integrity, is_datetime, text
    from .validar_integridade_versoes import controlled_values, explicit_members
else:
    from modelo_ontologia import BASE as ADS, ROOT, load_model
    from validar_integridade_avaliacoes import Integrity, is_datetime, text
    from validar_integridade_versoes import controlled_values, explicit_members


PENDENTE, ANALISE, APROVADO, REJEITADO, CANCELADO, APLICADO = (
    ADS[f'pedido-{name}'] for name in ('pendente', 'em-analise', 'aprovado', 'rejeitado', 'cancelado', 'aplicado')
)
TRANSITIONS = {None: {PENDENTE}, PENDENTE: {ANALISE, CANCELADO}, ANALISE: {APROVADO, REJEITADO, CANCELADO},
               APROVADO: {APLICADO}}
DECISIONS = {APROVADO: ADS['decisao-pedido-aprovar'], APLICADO: ADS['decisao-pedido-aprovar'],
             REJEITADO: ADS['decisao-pedido-rejeitar'], CANCELADO: ADS['decisao-pedido-cancelar']}
CHECKS = ('disponibilidadeAlternativa', 'capacidadeAlternativa', 'adequacaoAlternativa')
CONFORME = ADS['validacao-conforme']
ROOM_LINK = ('ocorreEm', 'recebeAula')
LESSON_CONTENT = (
    ('pertenceAHorario', 'incluiAula'), ('temTurno', 'temAula'), ('lecionadaPor', 'leciona'),
    *((prop, None) for prop in ('emSemestre', 'temTurma', 'dataAula', 'diaSemana', 'horaInicio',
                                'horaFim', 'inscritosTurno', 'lotacaoReportada',
                                'caracteristicaPedida', 'caracteristicaReal')),
)


def needs_revalidation(graph, request, operational_version):
    """Sinaliza a mudança de base; a aplicação também verifica a disponibilidade atual."""
    return operational_version is None or set(graph.objects(request, ADS.referenteAVersao)) != {operational_version}


class RequestIntegrity(Integrity):
    def __init__(self, graph):
        super().__init__(graph)
        self.people = explicit_members(graph, ADS.Pessoa)
        self.responsibles = explicit_members(graph, ADS.ResponsavelHorario)
        self.rooms = explicit_members(graph, ADS.Sala)
        self.versions = explicit_members(graph, ADS.VersaoHorario)
        self.states = controlled_values(graph, ADS.EstadoMudancaSala)
        self.decisions = controlled_values(graph, ADS.DecisaoMudancaSala)
        self.check_states = controlled_values(graph, ADS.EstadoValidacao)
        self.lessons = explicit_members(graph, ADS.Aula)
        self.occurrences = explicit_members(graph, ADS.OcorrenciaAula)
        self.requests = explicit_members(graph, ADS.PedidoMudancaSala)
        self.analyses = explicit_members(graph, ADS.AnalisePedido)
        self.alternatives = explicit_members(graph, ADS.AlternativaSala)
        self.result_index = defaultdict(set)
        self.event_index = defaultdict(list)
        self.analysis_data = {}
        self.alternatives_by_analysis = defaultdict(dict)

    def instant(self, node, prop, *, optional=False):
        value = self.one(node, prop, lambda term: is_datetime(term) and term.toPython().utcoffset() is not None,
                         optional=optional)
        return value.toPython() if value is not None else None

    def schedules(self, version):
        return self.values(version, 'versaoDe', 'temVersao') if version is not None else set()

    def same_schedule(self, origin, other):
        return len(self.schedules(origin)) == 1 and self.schedules(origin) == self.schedules(other)

    def reaches(self, descendant, ancestor):
        """Aceita só a linha de derivação explícita e unívoca."""
        seen = set()
        while descendant not in seen and descendant in self.versions:
            if descendant == ancestor:
                return True
            seen.add(descendant)
            parents = self.values(descendant, 'derivaDeVersao', 'originaVersao')
            if len(parents) != 1:
                break
            descendant = next(iter(parents))
        return False

    def prepare_history(self):
        for event in sorted(explicit_members(self.graph, ADS.EventoPedido)):
            request = self.ref(event, 'eventoDoPedido', self.requests, inverse='temEventoPedido')
            order = self.numeric(event, 'ordemEventoPedido', 1, integer=True)
            previous = self.ref(event, 'estadoAnteriorEvento', self.states, optional=True)
            new = self.ref(event, 'novoEstadoEvento', self.states)
            who = self.ref(event, 'autorEventoPedido', self.people)
            when = self.instant(event, 'dataEventoPedido')
            self.one(event, 'observacaoEventoPedido', text, optional=True)
            if request is not None and order is not None:
                self.event_index[request].append((order, event, previous, new, who, when))

    def prepare_analyses(self):
        work = explicit_members(self.graph, ADS.ExecucaoAvaliacao)
        references = explicit_members(self.graph, ADS.RevisaoDadosReferencia)
        results = explicit_members(self.graph, ADS.ResultadoValidacao)
        for analysis in sorted(self.analyses):
            request = self.ref(analysis, 'analiseDoPedido', self.requests, inverse='temAnalisePedido')
            self.ref(analysis, 'responsavelAnalisePedido', self.responsibles)
            version = self.ref(analysis, 'versaoAnalisadaPedido', self.versions)
            reference = self.ref(analysis, 'revisaoReferenciaAnalise', references)
            when = self.instant(analysis, 'dataAnalisePedido')
            self.analysis_data[analysis] = (request, version, reference, when)
            if request is not None and version is not None:
                origin = self.ref(request, 'referenteAVersao', self.versions)
                if origin is not None and (not self.same_schedule(origin, version) or not self.reaches(version, origin)):
                    self.issue('versao-da-analise', analysis, 'a análise requer a versão de submissão ou uma sucessora do mesmo horário')
                submitted = self.instant(request, 'dataPedido')
                if submitted is not None and when is not None and when < submitted:
                    self.issue('cronologia-da-analise', analysis, 'a análise antecede a submissão')
            self.check_impact(analysis, version, reference, when, work)
        keys = []
        for alt in sorted(self.alternatives):
            owner = self.ref(alt, 'alternativaDaAnalise', self.analyses, inverse='temAlternativaSala')
            room = self.ref(alt, 'salaAlternativa', self.rooms)
            statuses = tuple(self.ref(alt, prop, self.check_states) for prop in CHECKS)
            if owner is not None and room is not None:
                keys.append((alt, (owner, room)))
                self.alternatives_by_analysis[owner][alt] = (room, statuses)
            for result in self.values(alt, 'resultadoDaAlternativa'):
                if owner is None or room is None:
                    continue
                _, version, reference, _ = self.analysis_data[owner]
                base_run = self.values(owner, 'execucaoImpactoBase')
                variant_run = self.values(owner, 'execucaoImpactoVariante')
                execution = self.ref(result, 'resultadoDaExecucao', work, inverse='temResultadoValidacao')
                recorded_version = self.values(execution, 'execucaoDaVersao', 'temExecucaoAvaliacao') if execution is not None else set()
                if (result not in results or execution is None or room not in self.values(result, 'entidadeAvaliada')
                        or self.values(execution, 'usaRevisaoReferencia') != {reference}
                        or (recorded_version != {version} and execution not in variant_run)
                        or (base_run and execution not in (base_run | variant_run))):
                    self.issue('resultado-da-alternativa', alt, 'a evidência deve pertencer à sala e ao contexto da análise')
                    continue
                configs = self.values(result, 'resultadoDaConfiguracaoRegra')
                rule = {rule for config in configs for rule in self.values(config, 'configuracaoDaRegra', 'temConfiguracaoRegra')}
                for code, expected in zip(('regra-conflito-sala', 'regra-capacidade-normal', 'regra-adequacao-sala'), statuses, strict=True):
                    if ADS[code] in rule and self.values(result, 'estadoResultado') != {expected}:
                        self.issue('estado-da-alternativa', alt, 'o resumo diverge da evidência da regra')
        self.unique(keys, 'sala-repetida-na-analise')
        for analysis in sorted(self.analyses):
            self.ref(analysis, 'alternativaRecomendada', self.alternatives_by_analysis[analysis], optional=True)

    def check_impact(self, analysis, version, reference, when, executions):
        baseline = self.ref(analysis, 'execucaoImpactoBase', executions, optional=True)
        variant = self.ref(analysis, 'execucaoImpactoVariante', executions, optional=True)
        self.ref(analysis, 'estadoImpactoPedido', self.check_states, optional=True)
        if variant is None and baseline is None:
            return
        targets = self.values(variant, 'execucaoDaVersao', 'temExecucaoAvaliacao') if variant is not None else set()
        compatible = (baseline is not None and variant is not None and baseline != variant
                      and self.values(baseline, 'execucaoDaVersao', 'temExecucaoAvaliacao') == {version}
                      and len(targets) == 1 and version not in targets
                      and all(self.same_schedule(version, target) and self.reaches(target, version) for target in targets)
                      and all(self.values(run, 'usaRevisaoReferencia') == {reference} for run in (baseline, variant)))
        if not compatible:
            self.issue('impacto-incompativel', analysis, 'as execuções devem comparar a versão analisada com uma variante derivada, na mesma revisão de dados')
        for run in {baseline, variant} - {None}:
            executed = self.instant(run, 'dataExecucao')
            if executed is not None and when is not None and executed > when:
                self.issue('cronologia-do-impacto', analysis, 'a execução de impacto é posterior à análise')

    def check_history(self, request, state, requester, submitted, decider, decided, applied):
        events = sorted(self.event_index[request])
        if not events or [event[0] for event in events] != list(range(1, len(events) + 1)):
            self.issue('ordem-do-historico', request, 'espera-se uma sequência explícita e consecutiva de eventos')
        if sum(event[3] == APLICADO for event in events) > 1:
            self.issue('aplicacao-repetida', request, 'há mais de um evento de aplicação')
        previous, last_time = None, None
        for order, event, stated, target, who, when in events:
            if stated != previous or target not in TRANSITIONS.get(previous, set()):
                self.issue('transicao-invalida', event, 'a transição não corresponde ao estado anterior ou ao fluxo permitido')
            if order == 1 and (who != requester or when != submitted):
                self.issue('submissao-do-historico', event, 'o evento inicial deve coincidir com a submissão')
            if target in (APROVADO, REJEITADO, CANCELADO) and (who != decider or when != decided):
                self.issue('decisao-do-historico', event, 'o autor e o instante devem coincidir com a decisão registada')
            if target == APLICADO and when != applied:
                self.issue('aplicacao-do-historico', event, 'o instante deve coincidir com a aplicação registada')
            if when is not None and last_time is not None and when < last_time:
                self.issue('cronologia-do-historico', event, 'o evento antecede o anterior')
            previous, last_time = target, when
        if state != previous:
            self.issue('estado-do-historico', request, 'o estado atual diverge do último evento')

    def check_request(self, request):
        identifier = self.one(request, 'identificadorPedido', text)
        state = self.ref(request, 'estadoMudancaSala', self.states)
        requester = self.ref(request, 'solicitadaPor', self.people, inverse='solicitaAlteracao')
        submitted = self.instant(request, 'dataPedido')
        self.one(request, 'motivoPedido', text)
        if self.values(request, 'estadoPedido') or self.values(request, 'decisaoPedido'):
            self.issue('campos-legados', request, 'usar exclusivamente os vocabulários controlados de mudança de sala')
        lesson = self.ref(request, 'afetaAula', self.lessons, inverse='afetadaPorPedido')
        occurrence = self.ref(request, 'ocorrenciaDoPedido', self.occurrences)
        origin = self.ref(request, 'referenteAVersao', self.versions)
        original_room = self.ref(request, 'salaOriginalPedido', self.rooms)
        self.ref(request, 'salaPretendida', self.rooms, optional=True)
        if lesson is not None:
            for prop, inverse, value, code in (
                ('representaOcorrencia', 'temRepresentacao', occurrence, 'ocorrencia-do-pedido'),
                ('pertenceAVersao', 'incluiAulaNaVersao', origin, 'versao-da-aula'),
                ('ocorreEm', 'recebeAula', original_room, 'sala-de-submissao'),
            ):
                if value is not None and self.values(lesson, prop, inverse) != {value}:
                    self.issue(code, request, 'a representação de submissão diverge do valor registado no pedido')
        required_decision = state in DECISIONS
        approval = state in (APROVADO, APLICADO)
        decider = self.ref(request, 'decididoPor', self.people if state == CANCELADO else self.responsibles,
                           inverse='decidePedido', optional=not required_decision)
        decided = self.instant(request, 'dataDecisao', optional=not required_decision)
        decision = self.ref(request, 'decisaoMudancaSala', self.decisions, optional=not required_decision)
        if decision != DECISIONS.get(state) or (not required_decision and (decider is not None or decided is not None)):
            self.issue('decisao-incompativel', request, 'a decisão deve corresponder ao estado atual')
        reason = self.one(request, 'justificacaoDecisao', text, optional=not (approval or state == REJEITADO))
        if reason is not None and not required_decision:
            self.issue('justificacao-sem-decisao', request, 'a justificação da decisão requer uma decisão')
        approved = self.ref(request, 'salaAprovadaPedido', self.rooms, optional=not approval)
        if approved is not None and (not approval or approved == original_room):
            self.issue('sala-aprovada-invalida', request, 'uma aprovação exige mudança para uma sala distinta')
        supporting = self.ref(request, 'analiseDaDecisao', self.analyses, optional=True)
        if supporting is not None:
            owner, _, _, analysed_at = self.analysis_data[supporting]
            if (owner != request or decided is None or analysed_at is None or analysed_at > decided
                    or (approved is not None and approved not in {room for room, _ in self.alternatives_by_analysis[supporting].values()})):
                self.issue('analise-da-decisao', request, 'a decisão requer análise própria, anterior e compatível com a sala aprovada')
        if (state == ANALISE and not any(owner == request for owner, *_ in self.analysis_data.values())):
            self.issue('analise-em-falta', request, 'o estado em análise requer um registo de análise')

        must_apply = state == APLICADO
        base = self.ref(request, 'versaoBaseAplicacao', self.versions, optional=not must_apply)
        version = self.ref(request, 'versaoResultante', self.versions, inverse='resultanteDePedido', optional=not must_apply)
        applied = self.instant(request, 'dataAplicacaoPedido', optional=not must_apply)
        recheck = self.ref(request, 'analiseDaAplicacao', self.analyses, optional=not must_apply)
        if not must_apply and any(item is not None for item in (base, version, applied, recheck)):
            self.issue('aplicacao-incompativel', request, 'os dados da aplicação exigem estado Aplicado')
        dates = [date for date in (submitted, decided, applied) if date is not None]
        if dates != sorted(dates):
            self.issue('cronologia-do-pedido', request, 'a ordem deve ser submissão, decisão e aplicação')
        self.check_history(request, state, requester, submitted, decider, decided, applied)
        if must_apply and None not in (base, version, origin, occurrence, approved, decided, applied, recheck):
            self.check_application(request, origin, base, version, occurrence, approved, decided, applied, recheck)
        return (request, str(identifier)) if identifier is not None else None

    def check_application(self, request, origin, base, version, occurrence, room, decided, applied, recheck):
        self.result_index[version, occurrence].add(request)
        if not self.same_schedule(origin, base) or not self.same_schedule(base, version):
            self.issue('horario-da-aplicacao', request, 'submissão, base e resultado devem pertencer ao mesmo horário')
        if (not self.reaches(base, origin) or version == base
                or self.values(version, 'derivaDeVersao', 'originaVersao') != {base}):
            self.issue('derivacao-da-aplicacao', request, 'o resultado deve derivar diretamente da base, descendente da submissão ou igual a esta')
        if self.values(version, 'tipoVersao') != {ADS['tipo-alteracao-aprovada']}:
            self.issue('tipo-da-versao-resultante', request, 'a versão deve identificar a alteração aprovada')
        owner, analysed, _, when = self.analysis_data[recheck]
        if (owner != request or analysed != base or when is None or not decided <= when <= applied
                or not any(candidate == room and statuses == (CONFORME,) * len(CHECKS)
                           for candidate, statuses in self.alternatives_by_analysis[recheck].values())):
            self.issue('revalidacao-da-aplicacao', request, 'a sala deve ter verificações favoráveis atualizadas na base usada')
        before = self.application_lessons(request, base)
        after = self.application_lessons(request, version)
        for code, difference in (('ocorrencias-acrescentadas', after.keys() - before.keys()),
                                 ('ocorrencias-removidas', before.keys() - after.keys())):
            for identity in sorted(difference):
                self.issue(code, request, f'a aplicação alterou a presença de {identity}')
        for identity in sorted(before.keys() & after.keys()):
            properties = tuple(p for p in LESSON_CONTENT if p[0] not in ('lotacaoReportada','caracteristicaReal')) if identity == occurrence else (*LESSON_CONTENT, ROOM_LINK)
            if identity == occurrence:
                for field in ('lotacaoReportada','caracteristicaReal'):
                    if self.values(after[identity], field):
                        self.issue('evidencia-sala-antiga', request, f'a aplicação não pode transportar {field} da sala anterior')
            for prop, inverse in properties:
                if self.values(before[identity], prop, inverse) != self.values(after[identity], prop, inverse):
                    self.issue('atributo-alterado', request, f'a aplicação alterou {prop} na ocorrência {identity}')
        if occurrence not in before or occurrence not in after:
            self.issue('ocorrencia-da-aplicacao', request, 'a ocorrência do pedido tem de existir na base e no resultado')
            return
        earlier, resulting = before[occurrence], after[occurrence]
        if earlier == resulting or self.values(resulting, 'pertenceAVersao', 'incluiAulaNaVersao') != {version}:
            self.issue('representacao-da-aplicacao', request, 'a representação resultante tem de ser distinta e pertencer à nova versão')
        if self.values(resulting, *ROOM_LINK) != {room}:
            self.issue('sala-resultante', request, 'a representação resultante deve usar a sala aprovada')
        base_room = self.ref(earlier, 'ocorreEm', self.rooms, inverse='recebeAula')
        if base_room is None:
            self.issue('sala-da-base', request, 'a representação de base exige uma única sala conhecida')
        elif base_room == room:
            self.issue('sala-ja-atribuida', request, 'a sala aprovada já está atribuída na versão base')

    def application_lessons(self, request, version):
        """Indexa o conteúdo de uma versão pelo IRI permanente da ocorrência."""
        indexed = {}
        for lesson in sorted(self.values(version, 'incluiAulaNaVersao', 'pertenceAVersao')):
            if lesson not in self.lessons or self.values(lesson, 'pertenceAVersao', 'incluiAulaNaVersao') != {version}:
                self.issue('representacao-da-aplicacao', request, f'{lesson} tem de ser uma aula exclusiva de {version}')
                continue
            identities = self.values(lesson, 'representaOcorrencia', 'temRepresentacao')
            if len(identities) != 1 or not identities <= self.occurrences:
                self.issue('ocorrencia-da-aplicacao', request, f'{lesson} exige uma ocorrência permanente conhecida')
                continue
            identity = next(iter(identities))
            if identity in indexed:
                self.issue('ocorrencia-da-aplicacao', request, f'{identity} tem várias representações em {version}')
                continue
            indexed[identity] = lesson
        return indexed


def validate_requests(graph):
    check = RequestIntegrity(graph)
    check.prepare_history()
    check.prepare_analyses()
    keys = [key for request in sorted(check.requests) if (key := check.check_request(request)) is not None]
    check.unique(keys, 'identificador-pedido-repetido')
    for (version, occurrence), requests in check.result_index.items():
        if len(requests) > 1:
            for request in requests:
                check.issue('efeito-repetido', request, f'a alteração de {occurrence} em {version} foi atribuída a vários pedidos')
    return sorted(set(check.issues))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--ontologia', type=Path, default=ROOT / 'ontology/horarios.owl')
    source.add_argument('--cenarios', action='store_true')
    source.add_argument('--cenarios-invalidos', action='store_true')
    args = parser.parse_args()
    if args.cenarios or args.cenarios_invalidos:
        if __package__:
            from .cenarios_pedidos import add_request_scenarios, corrupt_request_scenarios
        else:
            from cenarios_pedidos import add_request_scenarios, corrupt_request_scenarios
        graph = load_model()
        nodes = add_request_scenarios(graph)
        if args.cenarios_invalidos:
            corrupt_request_scenarios(graph, nodes)
    else:
        graph = Graph().parse(args.ontologia.resolve().as_uri(), format='xml')
    issues = validate_requests(graph)
    for code, node, detail in issues:
        print(f'{code} | {node} | {detail}')
    print(f'Violações de integridade dos pedidos: {len(issues)}')
    return 1 if issues else 0


if __name__ == '__main__':
    raise SystemExit(main())
