"""Planeamento de docentes simulados; CLI de aplicação exclusivamente operacional.
Por omissão não escreve. Nunca modifica os horários originais ou o motor.
"""
import argparse
from collections import defaultdict
from datetime import date, time
import hashlib
import json
import sys
from types import MappingProxyType
from pathlib import Path
from rdflib import Graph, RDF, XSD, URIRef
from . import motor_regras as m
from .servicos_atualizacao import digest

ADS = m.ADS
SEED = 20261209
YEAR = '2022/2023'
ORIGINS = {n: ADS[f'versaohorario-csv-iscte-2022-2023-s{n}-original'] for n in (1, 2)}
PREFIX = 'DEMONSTRAÇÃO — Docentes simulados — '


def candidates(source, year, semester):
    """Correspondência confirmada, ano/semestre exatos, não coordenação.
    Rejeita relações ambíguas em vez de escolher o primeiro valor.
    """
    if not isinstance(source, Graph):
        progress('A ler atividades docentes (consultas por predicado)...')
        graph = Graph()
        for t in scan(source, RDF.type, obj=ADS.AtividadeDocente):
            graph.add(t)
        activities = set(graph.subjects(RDF.type, ADS.AtividadeDocente))
        for field in ('docenteDaAtividade','ucReconciliadaAtividade',
                      'estadoCorrespondenciaAtividade','anoLetivoAtividade',
                      'semestreAtividade','indicacaoCoordenacaoAtividade'):
            for t in scan(source, ADS[field]):
                if t[0] in activities: graph.add(t)
        for kind in (ADS.Professor, ADS.UnidadeCurricular):
            for t in scan(source, RDF.type, obj=kind): graph.add(t)
        source = graph
    result = defaultdict(set)
    def single(a, p):
        values = set(source.objects(a, ADS[p]))
        return next(iter(values)) if len(values) == 1 else None
    for a in source.subjects(RDF.type, ADS.AtividadeDocente):
        p, u, s, y, n, c = [single(a, k) for k in ('docenteDaAtividade','ucReconciliadaAtividade',
            'estadoCorrespondenciaAtividade','anoLetivoAtividade','semestreAtividade','indicacaoCoordenacaoAtividade')]
        if (str(s) == 'Confirmada' and str(y) == year and str(n) == str(semester)
                and str(c).casefold() in ('não','nao') and isinstance(p, URIRef) and isinstance(u, URIRef)
                and (p, RDF.type, ADS.Professor) in source and (u, RDF.type, ADS.UnidadeCurricular) in source):
            result[u].add(p)
    return result


def progress(message):
    print('[DEMO] '+message, file=sys.stderr, flush=True)


def scan(source, predicate, *, subject=None, obj=None):
    """One indexed triple pattern, never a join or inverse property path.

    Fixed-predicate scans trade additional bounded HTTP responses for avoiding
    expensive join plans. Scope filtering happens locally; no named graphs or
    writes are involved. A transport failure propagates; no partial report.
    """
    s = subject.n3() if subject is not None else '?s'
    o = obj.n3() if obj is not None else '?o'
    pattern = f'{s} {predicate.n3()} {o} .'
    return source.construct_triples(f'CONSTRUCT {{ {pattern} }} WHERE {{ {pattern} }}')


def add_fields(source, graph, nodes, fields):
    for field in fields:
        progress('A ler '+field+'...')
        for triple in scan(source, ADS[field]):
            if triple[0] in nodes: graph.add(triple)
        if field in m.INVERSES:
            for triple in scan(source, ADS[m.INVERSES[field]]):
                if triple[2] in nodes: graph.add(triple)


def read_snapshot(source, version):
    # Reduced read-only projection for R08/R09. Do not combine independent
    # relations in a UNION/path query: Jena TDB2 can choose a very costly plan.
    version = m.version_iri(version)
    if not isinstance(source, Graph):
        progress('A identificar a versao e as aulas...')
        g = Graph()
        for t in scan(source, RDF.type, subject=version, obj=ADS.VersaoHorario): g.add(t)
        if (version,RDF.type,ADS.VersaoHorario) not in g:
            raise ValueError('Versão original ausente.')
        for t in scan(source, ADS.pertenceAVersao, obj=version): g.add(t)
        for t in scan(source, ADS.incluiAulaNaVersao, subject=version): g.add(t)
        members = m.links(g,version,'incluiAulaNaVersao') | set(g.subjects(ADS.pertenceAVersao,version))
        progress(f'{len(members)} aulas na versao; a recuperar os atributos...')
        add_fields(source,g,members,('representaOcorrencia','temTurno','lecionadaPor',
                                      'dataAula','horaInicio','horaFim'))
        turns = {t for a in members for t in m.links(g,a,'temTurno')}
        add_fields(source,g,turns,('eDeUnidade',))
        teachers = {p for a in members for p in m.links(g,a,'lecionadaPor')}
        if teachers:
            for t in scan(source,RDF.type):
                if t[0] in teachers: g.add(t)
        source=g
    if (version,RDF.type,ADS.VersaoHorario) not in source: raise ValueError('Versão original ausente.')
    members=m.links(source,version,'incluiAulaNaVersao') | set(source.subjects(ADS.pertenceAVersao,version))
    aulas=[]; refs={}; seen=set()
    for a in sorted(members,key=str):
        occ=m.links(source,a,'representaOcorrencia')
        if len(occ)!=1 or next(iter(occ)) in seen: raise ValueError('Identidade de ocorrência inválida.')
        occurrence=next(iter(occ)); seen.add(occurrence)
        vals={str(ADS[k]):tuple(sorted(m.links(source,a,k),key=str)) for k in ('temTurno','lecionadaPor','dataAula','horaInicio','horaFim')}
        for t in vals[str(ADS.temTurno)]:
            if t not in refs: refs[t]={str(ADS.eDeUnidade):tuple(sorted(m.links(source,t,'eDeUnidade'),key=str))}
        for p in vals[str(ADS.lecionadaPor)]: refs[p]={str(RDF.type):tuple(source.objects(p,RDF.type))}
        aulas.append(m.AulaDados(a,occurrence,MappingProxyType(vals)))
    return m.Snapshot(version,tuple(aulas),MappingProxyType(refs))


def group_data(snapshot, eligible):
    groups = defaultdict(list); options = {}; missing = 0
    for a in snapshot.aulas:
        turns = a.terms(ADS.temTurno)
        if len(turns) != 1: missing += 1; continue
        turn = turns[0]
        units = snapshot.terms(turn, ADS.eDeUnidade)
        if len(units) != 1: missing += 1; continue
        teachers = eligible.get(units[0], set())
        if not teachers: missing += 1; continue
        options[turn] = teachers
        day, d = m.temporal(a.terms(ADS.dataAula),'data',XSD.date,date)
        start, s = m.temporal(a.terms(ADS.horaInicio),'início',XSD.time,time)
        end, e = m.temporal(a.terms(ADS.horaFim),'fim',XSD.time,time)
        if d or s or e or end <= start: missing += 1; continue
        groups[turn].append((a.ocorrencia, day, start, end))
    return groups, options, missing


def plan(snapshot, eligible, seed=SEED):
    groups, options, missing = group_data(snapshot, eligible)
    def tie(*args): return hashlib.sha256('|'.join(map(str,(seed,*args))).encode()).hexdigest()
    occupied = defaultdict(list); chosen = {}
    def overlaps(a,b): return a[1] == b[1] and a[2] < b[3] and b[2] < a[3] and a[2:] != b[2:]
    def score(p, turn, excluding=None):
        return sum(overlaps(a,b) for a in groups[turn] for other,b in occupied[p,a[1]] if other != excluding)
    for turn in sorted(groups, key=lambda t:(len(options[t]),-len(groups[t]),tie(t))):
        p = min(options[turn], key=lambda p:(score(p,turn),tie(turn,p)))
        chosen[turn] = p
        for a in groups[turn]: occupied[p,a[1]].append((turn,a))
    # One deliberately worse assignment, on a complete recurring turn. Pick the
    # smallest increase in overlaps; prefer a turn that can be corrected to baseline.
    choices=[]
    for turn,p in chosen.items():
        current = score(p,turn,turn)
        for alt in options[turn] - {p}:
            increase = score(alt,turn,turn) - current
            if increase > 0: choices.append((increase,tie(turn,alt),turn,p,alt))
    bad = dict(chosen); deliberate = None
    if choices:
        increase,_,turn,p,alt = min(choices)
        bad[turn] = alt
        deliberate = {'turno':str(turn),'docente_corrigido':str(p),'docente_com_conflito':str(alt),
                      'aulas_turno':len(groups[turn]),'aumento_pares_previsto':increase,
                      'ocorrencias':[str(a[0]) for a in groups[turn]]}
    def expand(mapping): return {str(a[0]):str(p) for t,p in mapping.items() for a in groups[t]}
    return {'corrigido':expand(chosen),'conflitos':expand(bad),'introducao':deliberate,
            'aulas':len(snapshot.aulas),'atribuidas':sum(map(len,groups.values())),
            'sem_atribuicao':missing,'turnos_elegiveis':len(groups),'seed':seed}


def simulate(snapshot, assignments):
    """Snapshot em memória com a mesma identidade; o original permanece intocado."""
    from types import MappingProxyType
    refs = dict(snapshot.referencias); aulas=[]
    for a in snapshot.aulas:
        fields = dict(a.valores); teacher = assignments.get(str(a.ocorrencia))
        if teacher:
            p=URIRef(teacher); fields[str(ADS.lecionadaPor)] = (p,)
            refs[p]=MappingProxyType({str(RDF.type):(ADS.Professor,)})
        aulas.append(m.AulaDados(a.iri,a.ocorrencia,MappingProxyType(fields)))
    return m.Snapshot(snapshot.versao,tuple(aulas),MappingProxyType(refs))


def demo_window(version):
    # Política deliberadamente simulada, não institucional. Restringe a 08–22.
    return {'versao':str(version),'identificador':'DEMONSTRACAO-SIMULADA-08-22',
            'dias':{str(i):[['08:00:00','22:00:00']] for i in range(1,8)}}


def report(snapshot, planned):
    window=m.load_window(demo_window(snapshot.versao)); out={}
    for label in ('conflitos','corrigido'):
        snap=simulate(snapshot,planned[label]); results=m.evaluate(snap,['R08','R09'],window=window)
        out[label]=m.summarize(snap,results)
        if label == 'conflitos' and planned['introducao']:
            changed=set(planned['introducao']['ocorrencias']); examples=[]
            for r in results['R08']:
                if r.estado=='Violação' and changed.intersection(map(str,r.ocorrencias)):
                    examples.append(r.as_dict())
            out['exemplos_conflito']=examples[:5]
    return {**{k:v for k,v in planned.items() if k not in ('conflitos','corrigido')}, 'resultados':out}


def verify_creation(source, base, rows, assignments):
    """Used by the authenticated variant creation service, before any write."""
    if not isinstance(assignments, dict) or not assignments: raise ValueError('Atribuições simuladas vazias.')
    for a,p,o in rows:
        if p==ADS.lecionadaPor: raise ValueError('O original já contém atribuições; não sobrescrever.')
    eligible=candidates(source,base.codigo_ano,base.numero_semestre)
    snap=read_snapshot(source,base.versao)
    if {(a.iri,a.ocorrencia) for a in snap.aulas}!={(a.aula,a.ocorrencia) for a in base.membros}:
        raise ValueError('População divergente durante planeamento.')
    groups,options,_=group_data(snap,eligible)
    allowed={str(a[0]):options[t] for t,aa in groups.items() for a in aa}
    for occurrence, teacher in assignments.items():
        if not isinstance(occurrence,str) or not isinstance(teacher,str) or URIRef(teacher) not in allowed.get(occurrence,set()):
            raise ValueError('Atribuição simulada sem elegibilidade confirmada.')
    return digest(assignments)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--owl',type=Path,default=m.ROOT/'ontology/horarios.owl')
    parser.add_argument('--dataset', help='Dataset operacional local. Sem este argumento, lê apenas o OWL.')
    parser.add_argument('--semestre',type=int,choices=(1,2),default=1)
    parser.add_argument('--aplicar',action='store_true',help='Cria variantes em rascunho usando o serviço autenticado.')
    parser.add_argument('--confirmar-dataset',help='Confirma explicitamente o nome do dataset que receberá as variantes.')
    parser.add_argument('--utilizador',help='Conta com perfil responsável de horários.')
    parser.add_argument('--rascunho-extra',action='store_true')
    parser.add_argument('--configurar',action='store_true',help='Regista revisões demonstrativas após criar os rascunhos.')
    args=parser.parse_args()
    if (args.configurar or args.rascunho_extra) and not args.aplicar: parser.error('Opção exige --aplicar.')
    if args.aplicar and (not args.dataset or not args.utilizador): parser.error('--aplicar exige --dataset e --utilizador.')
    if args.aplicar and args.semestre != 1: parser.error("Este cenário foi validado apenas para s1.")
    if args.aplicar and args.confirmar_dataset != args.dataset: parser.error('Para escrever, repete o nome exato em --confirmar-dataset.')
    if args.dataset:
        from web.environment import Environment,SCOPES
        env=Environment.local(args.dataset); source=env.source()
        if f's{args.semestre}' not in SCOPES[env.ready(source)]: parser.error('Semestre ausente do dataset.')
    else: source=Graph().parse(args.owl)
    progress('A preparar o horario original...')
    snap=read_snapshot(source,ORIGINS[args.semestre])
    eligible=candidates(source,YEAR,args.semestre)
    progress('A calcular as atribuicoes simuladas...')
    planned=plan(snap,eligible)
    if any(a.terms(ADS.lecionadaPor) for a in snap.aulas): parser.error('A versão original já contém atribuições explícitas; não simular por cima.')
    progress('A avaliar R08 e R09 em memoria...')
    print(json.dumps(report(snap,planned),ensure_ascii=False,indent=2),flush=True)
    if not args.aplicar: return
    if not planned['introducao']: parser.error('Não existe um conflito deliberado corrigível com estes dados.')
    from getpass import getpass
    from .servicos_variantes import Variantes
    from .permissoes import Acao
    from web.jobs import worker_lock
    if not (env.directory/'contas.sqlite3').is_file(): parser.error('Cria primeiro uma conta responsável no dataset demo.')
    contas=env.contas(); token=contas.login(args.utilizador,getpass('Palavra-passe local: '))
    try:
        contas.exigir(token,Acao.CONFIGURAR)
        with worker_lock(env.directory/'operacao.lock'):
            service=Variantes(contas,source)
            labels=[('A — Com conflitos','conflitos'),('B — Após correções','corrigido')]
            if args.rascunho_extra: labels.append(('C — Edição ao vivo','conflitos'))
            for label,key in labels:
                name=PREFIX+label
                if source.ask(f'ASK {{ ?v <{RDF.type}> <{ADS.VersaoHorario}> ; <http://www.w3.org/2000/01/rdf-schema#label> ?label . FILTER(STR(?label)={json.dumps(name,ensure_ascii=False)}) }}'):
                    raise ValueError('Cenário já existente. Consultar a interface; não repetir.')
            created=[]
            for label,key in labels:
                result=service.criar(token,str(snap.versao),nome=PREFIX+label,simulacao=planned[key])
                created.append(result['versao'])
                print(json.dumps(result,ensure_ascii=False),flush=True)
                print('Mancha de demonstração:',json.dumps(demo_window(result['versao']),ensure_ascii=False),flush=True)
            if args.configurar:
                from .servicos_avaliacoes import Avaliacoes
                from .avaliacoes_versionadas import history
                aval= Avaliacoes(contas,source,root=env.directory/'avaliacoes')
                # R08 é viabilidade, não critério ponderado. R01 permite usar a
                # comparação existente, sem prometer melhoria da pontuação.
                configs=[{'regras':{'R01':'obrigatoria','R07':'obrigatoria','R08':'obrigatoria'},
                          'limite_duracao':180,'equivalencias':{},'mancha':None}]
                configs.extend({'regras':{'R08':'obrigatoria','R09':'obrigatoria'},'limite_duracao':180,
                                'equivalencias':{},'mancha':demo_window(v)} for v in created[:2])
                for config in configs:
                    rows=history(aval.root/'configuracoes'); head=rows[-1]['sha256'] if rows else None
                    if rows and rows[-1]['configuracao']==config: result=rows[-1]
                    else: result=aval.registar_configuracao(token,config,anterior_sha256=head)
                    print('Revisão de demonstração:',json.dumps(result,ensure_ascii=False),flush=True)
    finally: contas.logout(token)

if __name__=='__main__': main()
