"""Importação local de evidências docentes; não deduz atribuições letivas."""
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from rdflib import Literal, RDF, RDFS, OWL, XSD

if __package__:
    from .analisar_docentes import FIELDS, CONFIRMED, analyse, read_csv, profile_valid, valid_year, missing, normalize_name
    from .modelo_ontologia import BASE as ADS, make, stable_id
else:
    from analisar_docentes import FIELDS, CONFIRMED, analyse, read_csv, profile_valid, valid_year, missing, normalize_name
    from modelo_ontologia import BASE as ADS, make, stable_id

SOURCE = 'https://ciencia.iscte-iul.pt'


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(value):
    return hashlib.sha256(encoded(value).encode('utf-8')).hexdigest()


def professor_iri(source_id):
    return ADS['professor-' + digest([SOURCE, source_id])]


def activity_id(row, ordinal):
    return digest([SOURCE, {field: row[field] for field in FIELDS}, ordinal])


def import_teachers(graph, docentes, horarios):
    """Importa num grafo com horários completos; reimportação idempotente.

    Todos os registos ficam explícitos; só os confirmados ligam à UC local.
    Alterações de reconciliação exigem revisão explícita, não sobrescrita.
    """
    teachers = read_csv(docentes, FIELDS)
    timetable = read_csv(horarios, ('Curso', 'Unidade de execução', 'Turno', 'Dia'))
    results, _, stats = analyse(teachers, timetable)
    source_hash = hashlib.sha256(Path(docentes).read_bytes()).hexdigest()
    names = defaultdict(set)
    plan = []
    repeats = Counter()
    for row in results:
        sid = row['docente_id'].strip()
        if missing(sid) or missing(row['docente']) or not profile_valid(row):
            raise ValueError(f"Identidade da fonte inválida na linha {row['linha_docentes']}")
        if not valid_year(row['ano_letivo']) or row['semestre'].strip() not in ('1','1º','1°','2','2º','2°'):
            raise ValueError(f"Período inválido na linha {row['linha_docentes']}")
        when = datetime.fromisoformat(row['recolhido_em'])
        if when.utcoffset() is None or normalize_name(row['coordenador']) not in ('sim','nao'):
            raise ValueError(f"Proveniência ou coordenação inválida na linha {row['linha_docentes']}")
        names[sid].add(row['docente'].strip())
        raw = {field: row[field] for field in FIELDS}
        key = encoded(raw)
        repeats[key] += 1
        aid = activity_id(row, repeats[key])
        target = None
        if row['estado_correspondencia'] == CONFIRMED:
            target = ADS['unidadeexecucao-' + stable_id(row['curso_horarios'], row['uc_horarios'])]
            if (target, RDF.type, ADS.UnidadeCurricular) not in graph:
                raise ValueError(f"UC reconciliada ausente no grafo: {target}")
        values = {
            'identificadorAtividade': aid, 'anoLetivoAtividade': row['ano_letivo'].strip(),
            'nomeUCOrigemAtividade': row['unidade_curricular'],
            'indicacaoCoordenacaoAtividade': row['coordenador'], 'urlPerfilAtividade': row['url_fonte'],
            'estadoCorrespondenciaAtividade': row['estado_correspondencia'],
            'motivoCorrespondenciaAtividade': row['motivo'], 'candidatosAtividade': row['candidatos'],
            'registoOrigemAtividade': encoded(raw),
        }
        for prop, field in [('codigoUCOrigemAtividade','codigo_uc_fonte'), ('cursosOrigemAtividade','cursos_fonte'), ('urlUCOrigemAtividade','url_uc')]:
            if not missing(row[field]):
                values[prop] = row[field]
        literals = {ADS[k]: Literal(v, datatype=XSD.string) for k,v in values.items()}
        literals[ADS.semestreAtividade] = Literal(int(row['semestre'].strip()[0]), datatype=XSD.integer)
        literals[ADS.recolhidoEmAtividade] = Literal(when, datatype=XSD.dateTime)
        activity = ADS['atividadedocente-' + aid]
        if (activity, RDF.type, ADS.AtividadeDocente) in graph:
            expected = {**literals, ADS.docenteDaAtividade: professor_iri(sid)}
            if target is not None:
                expected[ADS.ucReconciliadaAtividade] = target
            if any(set(graph.objects(activity,p)) != {v} for p,v in expected.items()) or (target is None and list(graph.objects(activity, ADS.ucReconciliadaAtividade))):
                raise ValueError('Reconciliação existente divergente; revisão explícita necessária.')
        plan.append((sid, aid, literals, target))
    if any(len({normalize_name(name) for name in values}) != 1 for values in names.values()):
        raise ValueError('Um identificador possui nomes divergentes; é necessária revisão.')
    for sid, values in sorted(names.items()):
        teacher = professor_iri(sid)
        name = sorted(values)[0]
        graph.add((teacher, RDF.type, ADS.Professor))
        graph.add((teacher, RDF.type, OWL.NamedIndividual))
        graph.add((teacher, ADS.identificadorPessoa, Literal(sid, datatype=XSD.string)))
        if not list(graph.objects(teacher, ADS.nomePessoa)):
            graph.add((teacher, ADS.nomePessoa, Literal(name, datatype=XSD.string)))
            graph.add((teacher, RDFS.label, Literal(name, lang='pt')))
    for sid, aid, literals, target in plan:
        activity = make(graph, 'AtividadeDocente', aid)
        graph.add((activity, ADS.docenteDaAtividade, professor_iri(sid)))
        if target is not None:
            graph.add((activity, ADS.ucReconciliadaAtividade, target))
        for prop, value in literals.items():
            graph.add((activity, prop, value))
        graph.add((activity, ADS.sha256FonteAtividade, Literal(source_hash, datatype=XSD.string)))
    return {'docentes': len(names), 'atividades': len(plan), 'correspondencias': stats['resultados']}
