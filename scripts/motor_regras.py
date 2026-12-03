"""Motor de regras (4E): avaliação em memória de uma versão, sem escritas RDF."""
import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, time
from pathlib import Path
from types import MappingProxyType
from rdflib import Graph, Literal, RDF, RDFS, URIRef, XSD

if __package__:
    from .modelo_ontologia import BASE as ADS, ROOT
    from .cliente_fuseki import FusekiClient, FusekiError
    from .validar_capacidade import integer_value
else:
    from modelo_ontologia import BASE as ADS, ROOT
    from cliente_fuseki import FusekiClient, FusekiError
    from validar_capacidade import integer_value

STATES = ('Conforme', 'Violação', 'Indeterminado', 'Não aplicável')
INVERSES = {
    'pertenceAVersao': 'incluiAulaNaVersao', 'representaOcorrencia': 'temRepresentacao',
    'temTurno': 'temAula', 'ocorreEm': 'recebeAula', 'eDeUnidade': 'temTurnoDaUnidade',
    'pertenceACurso': 'temTurnoDoCurso', 'temCaracteristica': 'caracteristicaDeSala',
    'lecionadaPor': 'leciona', 'turnoLecionadoPor': 'lecionaTurno',
    'versaoDe': 'temVersao', 'pertenceAHorario': 'incluiAula',
}
FIELDS = ('incluiAulaNaVersao', 'pertenceAVersao', 'representaOcorrencia', 'temTurno', 'ocorreEm',
          'temTurma', 'emSemestre', 'pertenceAHorario', 'dataAula', 'horaInicio',
          'horaFim', 'inscritosTurno', 'caracteristicaPedida', 'caracteristicaReal',
          'lecionadaPor', 'eDeUnidade', 'pertenceACurso', 'turnoLecionadoPor',
          'temCaracteristica', 'capacidadeNormal', 'versaoDe', 'identificadorVersao')
PROPS = (RDF.type, RDFS.label, *(ADS[p] for p in FIELDS))
AULA_LINKS = ('temTurno', 'ocorreEm', 'temTurma', 'representaOcorrencia', 'lecionadaPor', 'emSemestre', 'pertenceAHorario')
REF_LINKS = {'temTurno': ('eDeUnidade', 'pertenceACurso', 'turnoLecionadoPor'), 'ocorreEm': ('temCaracteristica',)}


def version_iri(identifier):
    value = str(identifier)
    if not value.startswith(str(ADS)) or not re.fullmatch(r'[A-Za-z0-9._~-]+', value[len(str(ADS)):]):
        raise ValueError('Indica um IRI local válido de VersaoHorario.')
    return URIRef(value)


def links(graph, node, field):
    values = set(graph.objects(node, ADS[field]))
    if field in INVERSES:
        values.update(graph.subjects(ADS[INVERSES[field]], node))
    return values


def path(field):
    return f'(ads:{field}|^ads:{INVERSES[field]})' if field in INVERSES else f'ads:{field}'


def snapshot_query(version):
    version = version_iri(version)
    inverse_rows = ' '.join(f'(ads:{p} ads:{i})' for p, i in INVERSES.items())
    fields = ' '.join(p.n3() for p in PROPS)
    paths = [path(f) for f in AULA_LINKS]
    paths += [path(f) + '/' + path(p) for f, ps in REF_LINKS.items() for p in ps]
    walk = '|'.join(paths)
    return f'''PREFIX ads: <{ADS}>
SELECT DISTINCT ?s ?p ?o WHERE {{
  {{ SELECT DISTINCT ?s WHERE {{
    {{ BIND({version.n3()} AS ?s) }} UNION {{
      {version.n3()} (ads:incluiAulaNaVersao|^ads:pertenceAVersao) ?a .
      ?a ({walk})? ?s .
    }}
  }} }}
  FILTER(!isLiteral(?s))
  {{ {{ VALUES ?p {{ {fields} }} ?s ?p ?o . }} UNION {{
     VALUES (?p ?inv) {{ {inverse_rows} }} ?o ?inv ?s .
  }} }}
}}'''


def project(source, version):
    """Projeção de leitura: uma SELECT no Fuseki, travessia equivalente no RDFLib.

    Normaliza inversas; não é uma cópia integral nem um snapshot persistente.
    O grafo local não deve ser modificado durante a leitura.
    """
    graph = Graph()
    if not isinstance(source, Graph):
        for row in source.select(snapshot_query(version)):
            graph.add((row.s, row.p, row.o))
        return graph
    aulas = set(source.subjects(ADS.pertenceAVersao, version)) | set(source.objects(version, ADS.incluiAulaNaVersao))
    nodes = {version} | aulas
    for aula in aulas:
        for field in AULA_LINKS:
            refs = links(source, aula, field)
            nodes.update(refs)
            for ref in refs:
                for second in REF_LINKS.get(field, ()):
                    nodes.update(links(source, ref, second))
    for node in nodes:
        # Relações inválidas com literais são preservadas na origem, mas não
        # tratadas como sujeitos RDF.
        if isinstance(node, Literal):
            continue
        for p in PROPS:
            for value in source.objects(node, p):
                graph.add((node, p, value))
        for p, inv in INVERSES.items():
            for value in source.subjects(ADS[inv], node):
                graph.add((node, ADS[p], value))
    return graph


@dataclass(frozen=True)
class AulaDados:
    iri: URIRef
    ocorrencia: URIRef
    valores: object

    def terms(self, field):
        return self.valores.get(str(field), ())


@dataclass(frozen=True)
class Snapshot:
    versao: URIRef
    aulas: tuple
    referencias: object

    def terms(self, node, field):
        return self.referencias.get(node, {}).get(str(field), ())


def freeze_fields(graph, node):
    props = {str(p): tuple(sorted(set(graph.objects(node, p)), key=lambda v: v.n3()))
             for p in set(graph.predicates(node, None))}
    return MappingProxyType(props)


def load_snapshot(source, version):
    version = version_iri(version)
    graph = project(source, version)
    if (version, RDF.type, ADS.VersaoHorario) not in graph:
        raise ValueError('Versão inexistente ou sem tipo VersaoHorario explícito.')
    aulas = []
    seen = set()
    members = set(graph.subjects(ADS.pertenceAVersao, version)) | set(graph.objects(version, ADS.incluiAulaNaVersao))
    for aula in sorted(members, key=str):
        if not isinstance(aula, URIRef) or (aula, RDF.type, ADS.Aula) not in graph:
            raise ValueError(f'Representação sem IRI/tipo Aula válido: {aula}')
        if set(graph.objects(aula, ADS.pertenceAVersao)) != {version}:
            raise ValueError(f'Representação associada a várias versões: {aula}')
        occ = set(graph.objects(aula, ADS.representaOcorrencia))
        if len(occ) != 1:
            raise ValueError(f'Ocorrência ausente ou ambígua: {aula}')
        occurrence = next(iter(occ))
        if (not isinstance(occurrence, URIRef) or
                (occurrence, RDF.type, ADS.OcorrenciaAula) not in graph or occurrence in seen):
            raise ValueError(f'Ocorrência inválida ou duplicada: {aula}')
        seen.add(occurrence)
        aulas.append(AulaDados(aula, occurrence, freeze_fields(graph, aula)))
    aula_ids = {a.iri for a in aulas}
    references = MappingProxyType({node: freeze_fields(graph, node)
                                    for node in set(graph.subjects()) if node not in aula_ids})
    return Snapshot(version, tuple(aulas), references)


def one(values, field):
    if len(values) != 1:
        return None, f'{field}: ' + ('ausente' if not values else 'múltiplo')
    return values[0], None


def temporal(values, field, datatype, kind):
    term, issue = one(values, field)
    if issue:
        return None, issue
    if not isinstance(term, Literal) or term.datatype != datatype or term.ill_typed is True:
        return None, f'{field}: tipo inválido'
    value = term.toPython()
    # Política intradiária local sem fusos horários; não converter implicitamente.
    if type(value) is not kind or (kind is time and value.tzinfo is not None):
        return None, f'{field}: valor inválido ou com fuso horário'
    if kind is time and not re.fullmatch(r'[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?', str(term)):
        return None, f'{field}: hora local inválida'
    if kind is date and str(term) != value.isoformat():
        return None, f'{field}: data local inválida'
    return value, None


@dataclass(frozen=True)
class Resultado:
    regra: str
    estado: str
    aulas: tuple
    ocorrencias: tuple
    motivo: str
    evidencia: dict

    def as_dict(self):
        return {'regra': self.regra, 'estado': self.estado,
                'aulas': [str(a) for a in self.aulas],
                'ocorrencias': [str(o) for o in self.ocorrencias],
                'motivo': self.motivo, 'evidencia': self.evidencia}


def result(rule, aula, status, reason, **evidence):
    return Resultado(rule, status, (aula.iri,), (aula.ocorrencia,), reason, evidence)


def nonnegative_integer(term):
    if isinstance(term, Literal) and term.ill_typed is True:
        return None
    return integer_value(term)


def r01(snapshot, aula):
    room, room_issue = one(aula.terms(ADS.ocorreEm), 'sala')
    enrolled, enrolled_issue = one(aula.terms(ADS.inscritosTurno), 'inscritos')
    enrolled = nonnegative_integer(enrolled)
    errors = [x for x in (room_issue, enrolled_issue) if x]
    if not enrolled_issue and enrolled is None:
        errors.append('inscritos: inteiro não negativo inválido')
    capacity = None
    if not room_issue:
        if not isinstance(room, URIRef) or ADS.Sala not in snapshot.terms(room, RDF.type):
            errors.append('sala: tipo/IRI inválido')
        term, issue = one(snapshot.terms(room, ADS.capacidadeNormal), 'capacidade normal')
        capacity = nonnegative_integer(term)
        if issue or capacity is None:
            errors.append(issue or 'capacidade normal: inteiro não negativo inválido')
    evidence = {'sala': str(room) if room is not None else None,
                'inscritos': enrolled, 'capacidade_normal': capacity}
    if errors:
        return result('R01', aula, 'Indeterminado', '; '.join(errors), **evidence)
    excess = max(0, enrolled - capacity)
    return result('R01', aula, 'Violação' if excess else 'Conforme',
                  'Inscritos superiores à capacidade normal' if excess else 'Capacidade suficiente',
                  **evidence, excesso=excess)


def r07(snapshot, aula):
    day, d = temporal(aula.terms(ADS.dataAula), 'data', XSD.date, date)
    start, s = temporal(aula.terms(ADS.horaInicio), 'início', XSD.time, time)
    end, e = temporal(aula.terms(ADS.horaFim), 'fim', XSD.time, time)
    evidence = {'data': day.isoformat() if day else None,
                'inicio': start.isoformat() if start else None,
                'fim': end.isoformat() if end else None}
    if not s and not e and end <= start:
        return result('R07', aula, 'Violação', 'Fim igual ou anterior ao início' + (f'; {d}' if d else ''), **evidence)
    errors = [x for x in (d, s, e) if x]
    if errors:
        return result('R07', aula, 'Indeterminado', '; '.join(errors), **evidence)
    return result('R07', aula, 'Conforme', 'Data e intervalo intradiário válidos', **evidence)


def duration_limit(value):
    if type(value) is not int or value <= 0:
        raise ValueError('O limite R02 deve ser um inteiro positivo de minutos.')
    return value


def time_us(value):
    return ((value.hour * 60 + value.minute) * 60 + value.second) * 1_000_000 + value.microsecond


def typed_ref(values, snapshot, cls, field):
    term, issue = one(values, field)
    if issue:
        return None, issue
    if not isinstance(term, URIRef) or cls not in snapshot.terms(term, RDF.type):
        return None, f'{field}: tipo/IRI inválido'
    return term, None


def r02(snapshot, limit_minutes=180):
    """Um resultado por bloco contextual/turma/dia e por aula não agrupável.

    Os estados dos blocos dizem respeito aos intervalos observados, não à
    completude do horário. Sobreposição implica identidade por confirmar.
    """
    limit = duration_limit(limit_minutes)
    groups = defaultdict(list)
    unknown = []
    for aula in snapshot.aulas:
        day, d = temporal(aula.terms(ADS.dataAula), 'data', XSD.date, date)
        start, s = temporal(aula.terms(ADS.horaInicio), 'início', XSD.time, time)
        end, e = temporal(aula.terms(ADS.horaFim), 'fim', XSD.time, time)
        turn, t = typed_ref(aula.terms(ADS.temTurno), snapshot, ADS.Turno, 'turno')
        uc, u = typed_ref(snapshot.terms(turn, ADS.eDeUnidade), snapshot, ADS.UnidadeCurricular, 'UC')
        course, c = typed_ref(snapshot.terms(turn, ADS.pertenceACurso), snapshot, ADS.Curso, 'contexto de curso')
        turma, g = typed_ref(aula.terms(ADS.temTurma), snapshot, ADS.Turma, 'turma')
        label, l = one(snapshot.terms(turma, RDFS.label), 'rótulo da turma')
        tokens = sorted({x.strip() for x in str(label).split(',') if x.strip()}) if isinstance(label, Literal) and label.datatype in (None, XSD.string, RDF.langString) else []
        if not tokens and not l:
            l = 'rótulo da turma inválido ou vazio'
        errors = [x for x in (d,s,e,t,u,c,g,l) if x]
        if start is not None and end is not None and end <= start:
            errors.append('intervalo não positivo (ver R07)')
        if errors:
            unknown.append(result('R02', aula, 'Indeterminado', '; '.join(errors),
                                  unidade='aula_nao_agrupavel', limite_minutos=limit))
            continue
        for token in tokens:
            groups[(day.isoformat(), str(course), str(uc), token)].append((time_us(start),time_us(end),aula))
    results = []
    def emit(key, items, left, right, overlapping):
        day, course, uc, turma = key
        duration = right-left
        status = 'Indeterminado' if overlapping else ('Violação' if duration > limit*60*1_000_000 else 'Conforme')
        reason = ('Intervalos sobrepostos: identidade das sessões por confirmar' if overlapping else
                  'Duração consecutiva superior ao limite' if status == 'Violação' else 'Duração consecutiva observada dentro do limite')
        members = sorted((item[2] for item in items),key=lambda a:str(a.iri))
        evidence = {'unidade':'bloco', 'data':day,'contexto_curso':course,'uc':uc,'turma':turma,
                    'inicio_microssegundos':left,'fim_microssegundos':right,
                    'duracao_segundos':duration/1_000_000,'limite_minutos':limit,
                    'excesso_segundos':max(0,duration-limit*60*1_000_000)/1_000_000 if not overlapping else None,
                    'sobreposicao':overlapping}
        results.append(Resultado('R02',status,tuple(a.iri for a in members),tuple(a.ocorrencia for a in members),reason,evidence))
    for key, entries in sorted(groups.items()):
        items = []
        left = right = None
        overlapping = False
        for start,end,aula in sorted(entries,key=lambda x:(x[0],x[1],str(x[2].iri))):
            if items and start > right:
                emit(key,items,left,right,overlapping)
                items=[]
            if not items:
                left,right,overlapping=start,end,False
            else:
                overlapping |= start < right
                right=max(right,end)
            items.append((start,end,aula))
        if items:
            emit(key,items,left,right,overlapping)
    return tuple(results + unknown)


def text_value(terms):
    if len(terms) != 1:
        return None
    term = terms[0]
    if not isinstance(term, Literal) or term.ill_typed is True or term.datatype not in (None, XSD.string, RDF.langString):
        return None
    return str(term).strip() or None


def conflicts(snapshot, rule):
    """Pares únicos por regra; aulas sem par têm resultado próprio de cobertura.

    A identidade de sessões partilhadas não está demonstrada na fonte histórica.
    Intervalos idênticos na mesma sala/turno, ou a mesma UC contextual em R04,
    são tratados conservadoramente; não se fundem ocorrências.
    """
    if rule not in ('R03', 'R04', 'R06'):
        raise ValueError('Regra de conflitos inválida.')
    groups = defaultdict(list)
    eligible, standalone, metadata = {}, [], {}
    for aula in snapshot.aulas:
        rooms = aula.terms(ADS.ocorreEm)
        if rule == 'R03' and not rooms and text_value(aula.terms(ADS.caracteristicaPedida)) == 'Não necessita de sala':
            standalone.append(result(rule, aula, 'Não aplicável', 'Dispensa explícita e sem sala atribuída', unidade='aula'))
            continue
        day, d = temporal(aula.terms(ADS.dataAula), 'data', XSD.date, date)
        start, s = temporal(aula.terms(ADS.horaInicio), 'início', XSD.time, time)
        end, e = temporal(aula.terms(ADS.horaFim), 'fim', XSD.time, time)
        errors = [x for x in (d,s,e) if x]
        if start is not None and end is not None and end <= start:
            errors.append('intervalo não positivo (ver R07)')
        keys = []
        if rule == 'R03':
            ref, issue = typed_ref(rooms, snapshot, ADS.Sala, 'sala')
            if issue: errors.append(issue)
            else: keys = [str(ref)]
        elif rule == 'R06':
            ref, issue = typed_ref(aula.terms(ADS.temTurno), snapshot, ADS.Turno, 'turno')
            if issue: errors.append(issue)
            else: keys = [str(ref)]
        else:
            turn, t = typed_ref(aula.terms(ADS.temTurno), snapshot, ADS.Turno, 'turno')
            course, c = typed_ref(snapshot.terms(turn, ADS.pertenceACurso), snapshot, ADS.Curso, 'contexto de curso')
            turma, g = typed_ref(aula.terms(ADS.temTurma), snapshot, ADS.Turma, 'turma')
            uc, u = typed_ref(snapshot.terms(turn, ADS.eDeUnidade), snapshot, ADS.UnidadeCurricular, 'UC')
            label = text_value(snapshot.terms(turma, RDFS.label))
            keys = sorted({x.strip() for x in (label or '').split(',') if x.strip()})
            errors.extend(x for x in (t,c,g) if x)
            if not keys: errors.append('rótulo da turma ausente, múltiplo ou inválido')
            # UC is not required for detecting candidate pairs; absence makes
            # classification conservative, not a reason to discard a candidate.
            metadata[aula.iri] = (course, uc, text_value(snapshot.terms(course, RDFS.label)))
        if errors:
            standalone.append(result(rule, aula, 'Indeterminado', '; '.join(errors), unidade='aula'))
            continue
        eligible[aula.iri] = aula
        for key in keys:
            groups[(day.isoformat(), key)].append((time_us(start), time_us(end), aula.iri))
    pairs = {}
    for (day,key), entries in sorted(groups.items()):
        active = []
        for start,end,iri in sorted(entries,key=lambda x:(x[0],x[1],str(x[2]))):
            active = [x for x in active if x[1] > start]
            for left,right,other in active:
                if iri == other: continue
                pair = tuple(sorted((iri,other),key=str))
                if pair not in pairs:
                    pairs[pair] = {'data':day,'recursos':[], 'inicio_sobreposicao_us':max(start,left),
                                   'fim_sobreposicao_us':min(end,right),
                                   'intervalos_identicos':start == left and end == right}
                pairs[pair]['recursos'].append(key)
            active.append((start,end,iri))
    results = []
    involved = set()
    for pair, ev in sorted(pairs.items(),key=lambda x:tuple(map(str,x[0]))):
        involved.update(pair)
        ev['unidade']='par'
        ev['sobreposicao_segundos']=(ev['fim_sobreposicao_us']-ev['inicio_sobreposicao_us'])/1_000_000
        ev['recursos']=sorted(set(ev['recursos']))
        status, reason = 'Violação', 'Intervalos incompatíveis sobrepostos no mesmo recurso'
        if rule == 'R04':
            (c1,u1,l1),(c2,u2,l2)=(metadata[i] for i in pair)
            ev['contextos_curso']=[str(c1),str(c2)]
            ev['ucs']=[str(u) if u is not None else None for u in (u1,u2)]
            tokens=lambda label: {x.strip() for x in (label or '').split(',') if x.strip()}
            if c1 != c2:
                ev['identidade_turma']='contextos_distintos'
                ev['cursos_em_comum']=sorted(tokens(l1)&tokens(l2)) if l1 and l2 else None
                status,reason='Indeterminado','Identidade transversal da turma não confirmada'
            else:
                ev['identidade_turma']='mesmo_contexto'
                rooms = [typed_ref(eligible[i].terms(ADS.ocorreEm), snapshot, ADS.Sala, 'sala')[0] for i in pair]
                shared_room_slot = ev['intervalos_identicos'] and rooms[0] is not None and rooms[0] == rooms[1]
                if u1 is None or u2 is None or u1 == u2 or shared_room_slot:
                    status,reason='Indeterminado','Possível sessão partilhada ou UC por confirmar'
        elif ev['intervalos_identicos']:
            status,reason='Indeterminado','Intervalos idênticos: possível sessão partilhada ou duplicada'
        members=tuple(eligible[i] for i in pair)
        results.append(Resultado(rule,status,pair,tuple(a.ocorrencia for a in members),reason,ev))
    for iri,aula in sorted(eligible.items(),key=lambda x:str(x[0])):
        if iri not in involved:
            standalone.append(result(rule,aula,'Conforme','Sem sobreposição nos recursos observáveis',unidade='aula'))
    return tuple(results + standalone)


def r03(snapshot): return conflicts(snapshot, 'R03')
def r04(snapshot): return conflicts(snapshot, 'R04')
def r06(snapshot): return conflicts(snapshot, 'R06')


@dataclass(frozen=True)
class Catalogo:
    sha256: str
    colunas: frozenset
    salas: object
    equivalencias: object


def load_catalog(path, equivalencias=None):
    """Referência explícita de mundo fechado: apenas células X/vazias do CSV."""
    import csv, hashlib, io
    raw = Path(path).read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')), delimiter=';')
    fields = reader.fieldnames or []
    basic = ['Edifício','Nome sala','Capacidade Normal','Capacidade Exame','Nº características']
    if fields[:5] != basic or len(fields) != len(set(fields)) or len(fields) <= 5:
        raise ValueError('Cabeçalho do catálogo inválido.')
    columns = frozenset(fields[5:]); rooms = {}
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError('Linha incompleta do catálogo.')
        name = row['Nome sala'].strip()
        if not name or name in rooms or any(row[c].strip() not in ('','X') for c in columns):
            raise ValueError('Sala repetida/vazia ou marca de característica inválida.')
        rooms[name] = frozenset(c for c in columns if row[c].strip() == 'X')
    if not rooms: raise ValueError('Catálogo vazio.')
    if equivalencias is not None and not isinstance(equivalencias,dict): raise ValueError('Equivalências devem ser objeto JSON.')
    mapping = {}
    for req, choices in (equivalencias or {}).items():
        if not isinstance(req,str) or not req.strip() or req in columns or req == 'Não necessita de sala' or not isinstance(choices,list) or not choices or any(not isinstance(c,str) or c not in columns for c in choices) or len(set(choices)) != len(choices):
            raise ValueError('Equivalência de características inválida.')
        mapping[req] = tuple(sorted(choices))
    return Catalogo(hashlib.sha256(raw.replace(b'\r\n',b'\n')).hexdigest(), columns, MappingProxyType(rooms), MappingProxyType(mapping))


def r05(snapshot, aula, catalog=None):
    req = text_value(aula.terms(ADS.caracteristicaPedida))
    room, issue = typed_ref(aula.terms(ADS.ocorreEm),snapshot,ADS.Sala,'sala')
    ev = {'requisito':req,'sala':str(room) if room else None,'catalogo_sha256_canonico':catalog.sha256 if catalog else None}
    def out(state, reason, **extra): return result('R05',aula,state,reason,**ev,**extra)
    if req == 'Não necessita de sala': return out('Não aplicável','Dispensa explícita de sala',codigo='dispensa')
    if req is None: return out('Indeterminado','Requisito desconhecido ou ambíguo',codigo='requisito_desconhecido')
    if issue: return out('Indeterminado',issue,codigo='sem_sala_ou_invalida')
    if catalog is None: return out('Indeterminado','Catálogo de referência não selecionado',codigo='sem_catalogo')
    name = text_value(snapshot.terms(room,RDFS.label))
    if name not in catalog.salas: return out('Indeterminado','Sala ausente ou ambígua no catálogo',codigo='sala_fora_catalogo')
    choices = (req,) if req in catalog.colunas else catalog.equivalencias.get(req,())
    if not choices: return out('Indeterminado','Requisito sem correspondência explícita',codigo='sem_mapeamento')
    features = catalog.salas[name]
    actual = []
    for ref in snapshot.terms(room,ADS.temCaracteristica):
        label = text_value(snapshot.terms(ref,RDFS.label))
        if not isinstance(ref,URIRef) or ADS.CaracteristicaSala not in snapshot.terms(ref,RDF.type) or not label:
            return out('Indeterminado','Característica RDF inválida',codigo='catalogo_divergente')
        actual.append(label)
    if set(actual) != features or len(actual) != len(set(actual)):
        return out('Indeterminado','Características RDF não coincidem com o catálogo selecionado',codigo='catalogo_divergente')
    reported_terms = aula.terms(ADS.caracteristicaReal)
    reported = text_value(reported_terms)
    evidence = {'alternativas':list(choices),'marcadas':sorted(set(choices)&features),'reportadas':sorted(set(choices)&{x.strip() for x in (reported or '').split(',')})}
    if evidence['marcadas']: return out('Conforme','Característica confirmada no catálogo',codigo='marca_X',**evidence)
    if evidence['reportadas'] or (reported_terms and reported is None):
        return out('Indeterminado','Evidência histórica contraditória ou ambígua',codigo='evidencia_contraditoria',**evidence)
    return out('Violação','Nenhuma alternativa marcada na revisão explícita do catálogo',codigo='sem_marca_X',**evidence)


def r08(snapshot):
    """Só atribuições explícitas à representação da aula; turnos globais não bastam."""
    groups=defaultdict(list); known={}; standalone=[]; pairs={}; involved=set()
    for aula in snapshot.aulas:
        teachers=aula.terms(ADS.lecionadaPor)
        valid=tuple(sorted((p for p in teachers if isinstance(p,URIRef) and ADS.Professor in snapshot.terms(p,RDF.type)),key=str))
        day,d=temporal(aula.terms(ADS.dataAula),'data',XSD.date,date)
        start,s=temporal(aula.terms(ADS.horaInicio),'início',XSD.time,time)
        end,e=temporal(aula.terms(ADS.horaFim),'fim',XSD.time,time)
        errors=[x for x in (d,s,e) if x]
        if start is not None and end is not None and end<=start: errors.append('intervalo não positivo')
        if not valid or len(valid)!=len(teachers): errors.append('atribuição letiva direta ausente ou inválida')
        if errors:
            standalone.append(result('R08',aula,'Indeterminado','; '.join(errors),unidade='aula',docentes_confirmados=list(map(str,valid))))
            # Atribuições válidas ainda podem demonstrar conflito quando outra referência é inválida.
            if not valid or d or s or e or end<=start: continue
        known[aula.iri]=aula
        for teacher in valid: groups[(day.isoformat(),str(teacher))].append((time_us(start),time_us(end),aula.iri))
    incomplete={r.aulas[0] for r in standalone}
    for (day,teacher),entries in sorted(groups.items()):
        active=[]
        for start,end,iri in sorted(entries):
            active=[x for x in active if x[1]>start]
            for left,right,other in active:
                pair=tuple(sorted((iri,other),key=str)); ev=pairs.setdefault(pair,{'unidade':'par','data':day,'recursos':[], 'sobreposicao_segundos':(min(end,right)-max(start,left))/1e6,'intervalos_identicos':start==left and end==right})
                ev['recursos'].append(teacher)
            active.append((start,end,iri))
    rows=[]
    for pair,ev in sorted(pairs.items()):
        involved.update(pair); ev['recursos']=sorted(set(ev['recursos']))
        shared=ev['intervalos_identicos']
        rows.append(Resultado('R08','Indeterminado' if shared else 'Violação',pair,tuple(known[i].ocorrencia for i in pair),'Possível sessão partilhada' if shared else 'Docente atribuído a intervalos incompatíveis',ev))
    # Uma aula com par já é representada pelo par; não esconder cobertura incompleta.
    for row in rows: row.evidencia['atribuicoes_incompletas']=sorted(str(i) for i in row.aulas if i in incomplete)
    standalone=[r for r in standalone if r.aulas[0] not in involved]
    for iri,aula in sorted(known.items()):
        if iri not in involved and iri not in incomplete:
            standalone.append(result('R08',aula,'Indeterminado' if incomplete else 'Conforme','Cobertura incompleta da versão' if incomplete else 'Sem conflito entre atribuições explícitas observadas',unidade='aula'))
    return tuple(rows+standalone)


@dataclass(frozen=True)
class Mancha:
    versao: URIRef
    janelas: object
    identificador: str


def load_window(data):
    if not isinstance(data,dict) or set(data)!= {'versao','identificador','dias'} or not isinstance(data['identificador'],str) or not data['identificador'].strip() or not isinstance(data['dias'],dict):
        raise ValueError('Política de mancha inválida.')
    days={}
    for key,windows in data['dias'].items():
        if key not in tuple(str(i) for i in range(1,8)) or not isinstance(windows,list): raise ValueError('Dia ISO inválido.')
        parsed=[]
        for window in windows:
            if not isinstance(window,list) or len(window)!=2 or any(not isinstance(v,str) or not re.fullmatch(r'[0-9]{2}:[0-9]{2}:[0-9]{2}',v) for v in window): raise ValueError('Janela inválida; usar HH:MM:SS.')
            start,end=map(time.fromisoformat,window)
            if start>=end: raise ValueError('Janela não positiva.')
            parsed.append((start,end))
        parsed.sort()
        if any(b[0]<a[1] for a,b in zip(parsed,parsed[1:])): raise ValueError('Janelas sobrepostas.')
        # Janelas adjacentes são uma única janela contínua.
        merged=[]
        for start,end in parsed:
            if merged and merged[-1][1]==start: merged[-1]=(merged[-1][0],end)
            else: merged.append((start,end))
        days[int(key)]=tuple(merged)
    return Mancha(version_iri(data['versao']),MappingProxyType(days),data['identificador'])


def r09(snapshot,aula,window=None):
    day,d=temporal(aula.terms(ADS.dataAula),'data',XSD.date,date)
    start,s=temporal(aula.terms(ADS.horaInicio),'início',XSD.time,time)
    end,e=temporal(aula.terms(ADS.horaFim),'fim',XSD.time,time)
    ev={'politica':window.identificador if window else None,'data':day.isoformat() if day else None,'inicio':start.isoformat() if start else None,'fim':end.isoformat() if end else None}
    if window is None or window.versao!=snapshot.versao: return result('R09',aula,'Indeterminado','Sem política aplicável à versão',**ev)
    if d or s or e or end<=start: return result('R09',aula,'Indeterminado','Data ou intervalo inválido (ver R07)',**ev)
    windows=window.janelas.get(day.isoweekday())
    if windows is None: return result('R09',aula,'Indeterminado','Dia sem política definida',**ev)
    ok=any(left<=start and end<=right for left,right in windows)
    return result('R09',aula,'Conforme' if ok else 'Violação','Intervalo contido na janela' if ok else 'Intervalo fora das janelas permitidas',**ev,janelas=[[a.isoformat(),b.isoformat()] for a,b in windows])


RULES = MappingProxyType({'R01': r01, 'R07': r07, 'R02': r02, 'R03': r03, 'R04': r04, 'R06': r06, 'R05': r05, 'R08': r08, 'R09': r09})


def evaluate(snapshot, rules=None, *, duration_minutes=180, catalog=None, window=None):
    rules = tuple(RULES if rules is None else rules)
    duration_limit(duration_minutes)
    if not rules or len(set(rules)) != len(rules) or any(r not in RULES for r in rules):
        raise ValueError('Seleção de regras inválida.')
    return {rule: (r02(snapshot, duration_minutes) if rule == 'R02' else
                   RULES[rule](snapshot) if rule in ('R03','R04','R06','R08') else
                   tuple(r05(snapshot,aula,catalog) for aula in snapshot.aulas) if rule == 'R05' else
                   tuple(r09(snapshot,aula,window) for aula in snapshot.aulas) if rule == 'R09' else
                   tuple(RULES[rule](snapshot, aula) for aula in snapshot.aulas)) for rule in rules}


def summarize(snapshot, results):
    counts = {rule: Counter(r.estado for r in rows) for rule, rows in results.items()}
    summary = {'versao': str(snapshot.versao), 'aulas': len(snapshot.aulas), 'regras': {
        rule: {state: counter[state] for state in STATES} for rule, counter in counts.items()}}
    if 'R02' in results:
        blocks = [r for r in results['R02'] if r.evidencia['unidade'] == 'bloco']
        ungrouped = [r for r in results['R02'] if r.evidencia['unidade'] == 'aula_nao_agrupavel']
        summary['R02_detalhe'] = {
            'unidade_resultados': 'bloco por turma ou aula não agrupável',
            'blocos': len(blocks), 'aulas_nao_agrupaveis': len(ungrouped),
            'blocos_indeterminados': sum(r.estado == 'Indeterminado' for r in blocks),
            'aulas_distintas_em_violacao': len({a for r in blocks if r.estado == 'Violação' for a in r.aulas}),
        }
    for rule in ('R03','R04','R06','R08'):
        if rule not in results: continue
        pairs = [r for r in results[rule] if r.evidencia['unidade']=='par']
        singles = [r for r in results[rule] if r.evidencia['unidade']=='aula']
        summary[rule+'_detalhe'] = {
            'unidade_resultados':'par candidato ou aula sem par',
            'pares':len(pairs),
            'pares_violacao':sum(r.estado=='Violação' for r in pairs),
            'pares_indeterminados':sum(r.estado=='Indeterminado' for r in pairs),
            'aulas_distintas_em_violacao':len({a for r in pairs if r.estado=='Violação' for a in r.aulas}),
            'aulas_distintas_em_pares':len({a for r in pairs for a in r.aulas}),
            'aulas_nao_avaliaveis':sum(r.estado=='Indeterminado' for r in singles),
            'aulas_sem_par_observado':sum(r.estado=='Conforme' for r in singles),
            'aulas_nao_aplicaveis':sum(r.estado=='Não aplicável' for r in singles),
        }
    if 'R05' in results:
        summary['R05_detalhe'] = dict(sorted(Counter(r.evidencia['codigo'] for r in results['R05']).items()))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--versao', required=True, help='IRI explícito de VersaoHorario')
    parser.add_argument('--fuseki', action='store_true')
    parser.add_argument('--ontologia', type=Path, default=ROOT / 'ontology/horarios.owl')
    parser.add_argument('--limite-duracao', type=int, default=180, help='Limite R02 em minutos inteiros positivos.')
    parser.add_argument('--catalogo',type=Path,help='CSV completo de referência para R05.')
    parser.add_argument('--equivalencias',type=Path,help='JSON de alternativas explícitas por requisito R05.')
    parser.add_argument('--mancha',type=Path,help='JSON de política explícita para R09.')
    parser.add_argument('--regra', action='append', choices=tuple(RULES))
    parser.add_argument('--saida', type=Path, help='Novo ficheiro JSON com todos os resultados (não sobrescreve).')
    args = parser.parse_args()
    try:
        source = FusekiClient() if args.fuseki else Graph().parse(args.ontologia, format='xml')
        snapshot = load_snapshot(source, args.versao)
        if args.equivalencias and not args.catalogo: raise ValueError('Equivalências requerem catálogo.')
        mapping=json.loads(args.equivalencias.read_text(encoding='utf-8-sig')) if args.equivalencias else None
        catalog=load_catalog(args.catalogo,mapping) if args.catalogo else None
        window=load_window(json.loads(args.mancha.read_text(encoding='utf-8-sig'))) if args.mancha else None
        results = evaluate(snapshot, args.regra or tuple(RULES), duration_minutes=args.limite_duracao,catalog=catalog,window=window)
        summary = summarize(snapshot, results)
        if args.saida:
            args.saida.parent.mkdir(parents=True, exist_ok=True)
            with args.saida.open('x', encoding='utf-8') as out:
                json.dump({'resumo': summary, 'resultados': {k: [r.as_dict() for r in v] for k,v in results.items()}}, out, ensure_ascii=False, indent=2)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    except (ValueError, OSError, FusekiError) as exc:
        parser.exit(1, f'ERRO: {exc}\n')


if __name__ == '__main__':
    main()
