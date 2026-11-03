"""Analisa os CSV locais de docentes e horários."""
import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

if __package__:
    from .docentes_iscte import FIELDS, ROOT, project_path
else:
    from docentes_iscte import FIELDS, ROOT, project_path

CONFIRMED = "Confirmada"
AMBIGUOUS = "Ambígua"
NOT_FOUND = "Não encontrada"
TURN_CODE = re.compile(r"^([A-Za-z]*[0-9]{3,6})(TP|PL|OT|TC|T|P|S)[0-9]+(?:[_ -].*)?$", re.I)
REPORT_FIELDS = ["linha_docentes"] + FIELDS + [
    "estado_correspondencia", "motivo", "codigo_comparacao", "codigo_url",
    "origem_codigo", "curso_horarios", "uc_horarios", "anos_horarios_inferidos",
    "numero_candidatos", "candidatos", "avisos_dados",
]


def missing(value):
    return str(value or "").strip().casefold() in ("", "-", "--", "n/d", "n/a")


def normalize_name(value):
    """Normaliza escrita, preservando palavras, números e distinções I/II."""
    if missing(value):
        return ""
    result = ""
    for character in unicodedata.normalize("NFKD", str(value)).casefold():
        if not unicodedata.combining(character):
            result += character if character.isalnum() else " "
    return " ".join(result.split())


def normalize_code(value):
    value = str(value or "").strip().casefold()
    if missing(value) or not re.fullmatch(r"[a-z0-9_]+", value):
        return ""
    # Só códigos inteiramente numéricos perdem zeros à esquerda.
    return str(int(value)) if value.isdigit() else value


def raw_url_code(value):
    try:
        parsed = urlparse(str(value).strip())
        if parsed.scheme != "https" or parsed.netloc not in (
                "fenix-mais.iscte-iul.pt", "fenix.iscte-iul.pt"):
            return ""
        # Os ficheiros incluem tanto codigo-instancia como codigo-0-instancia.
        match = re.fullmatch(r"/courses/([A-Za-z0-9_]+)(?:-[0-9]+)+/?", parsed.path)
        return match[1] if match else ""
    except ValueError:
        return ""


def url_code(value):
    return normalize_code(raw_url_code(value))


def source_codes(row):
    field = normalize_code(row["codigo_uc_fonte"])
    link = url_code(row["url_uc"])
    warnings = []
    if not missing(row["codigo_uc_fonte"]) and not field:
        warnings.append("codigo_fonte_invalido")
    if not missing(row["url_uc"]) and not link:
        warnings.append("url_uc_nao_reconhecido")
    if field and link and field != link:
        warnings.append("codigo_campo_url_divergente")
    origin = "campo+URL" if field and link else "campo" if field else "URL" if link else "ausente"
    return field or link, link, origin, warnings


def valid_year(value):
    value = str(value).strip()
    return bool(re.fullmatch(r"[0-9]{4}/[0-9]{4}", value)) and int(value[5:]) == int(value[:4]) + 1


def parse_date(value):
    for pattern in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            pass
    return None


def inferred_year(date):
    # Hipótese explícita de comparação: setembro a agosto, não calendário oficial.
    start = date.year if date.month >= 9 else date.year - 1
    return f"{start}/{start + 1}"


def read_csv(path, required):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=";")
        absent = set(required) - set(reader.fieldnames or [])
        if absent:
            raise ValueError(f"Colunas ausentes em {path}: {', '.join(sorted(absent))}")
        rows = []
        for line, row in enumerate(reader, 2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Número de campos inválido em {path}, linha {line}")
            row["_linha"] = line
            rows.append(row)
    return rows


def build_index(rows):
    targets = {}
    by_code, by_name = defaultdict(set), defaultdict(set)
    for row in rows:
        course, name = row["Curso"].strip(), row["Unidade de execução"].strip()
        if not name:
            raise ValueError(f"UC ausente nos horários, linha {row.get('_linha', '?')}")
        key = (course, name)
        if key not in targets:
            targets[key] = dict(curso=course, uc=name, codigos=set(), anos=set(),
                                aulas=0, primeira_linha=row.get("_linha", ""), turnos_sem_codigo=set())
        target = targets[key]
        target["aulas"] += 1
        match = TURN_CODE.fullmatch(row["Turno"].strip())
        if match:
            code = normalize_code(match[1])
            target["codigos"].add(code)
            by_code[code].add(key)
        else:
            target["turnos_sem_codigo"].add(row["Turno"])
        date = parse_date(row["Dia"].strip())
        if date:
            target["anos"].add(inferred_year(date))
        by_name[normalize_name(name)].add(key)
    return targets, by_code, by_name


def profile_valid(row):
    try:
        parsed = urlparse(row["url_fonte"].strip())
        match = re.fullmatch(r"/authors/([^/]+)/(?:teaching|cv)/?", parsed.path)
        return (parsed.scheme == "https" and parsed.netloc == "ciencia.iscte-iul.pt"
                and bool(match) and unquote(match[1]) == row["docente_id"].strip())
    except ValueError:
        return False


def quality(rows):
    names_by_id, ids_by_name = defaultdict(set), defaultdict(set)
    code_names, raw_code_names, name_codes = defaultdict(set), defaultdict(set), defaultdict(set)
    associations, coordinators = defaultdict(list), defaultdict(set)
    exact, content = Counter(), Counter()
    dates, invalid_times, naive_times, equivalent_code_formats = [], 0, 0, 0
    for row in rows:
        exact[tuple(row[field] for field in FIELDS)] += 1
        content[tuple(row[field] for field in FIELDS if field != "recolhido_em")] += 1
        if not missing(row["docente_id"]):
            names_by_id[row["docente_id"]].add(normalize_name(row["docente"]))
            if not missing(row["docente"]):
                ids_by_name[normalize_name(row["docente"])].add(row["docente_id"])
        code, link_code, _, _ = source_codes(row)
        if link_code and normalize_code(row["codigo_uc_fonte"]) == link_code:
            if row["codigo_uc_fonte"].strip() != raw_url_code(row["url_uc"]):
                equivalent_code_formats += 1
        name = normalize_name(row["unidade_curricular"])
        if code:
            code_names[code].add(name)
            raw_code_names[code].add(row["unidade_curricular"])
            name_codes[name].add(code)
        key = (row["docente_id"], row["ano_letivo"], row["semestre"], name, code)
        associations[key].append(row)
        if normalize_name(row["coordenador"]) == "sim":
            coordinators[(name, code, row["ano_letivo"], row["semestre"])].add(row["docente_id"])
        try:
            time = datetime.fromisoformat(row["recolhido_em"])
            if time.tzinfo is None:
                naive_times += 1
            else:
                dates.append(time.astimezone(timezone.utc))
        except ValueError:
            invalid_times += 1
    return {
        "linhas": len(rows), "docentes": len(names_by_id),
        "nomes_uc": len({row["unidade_curricular"] for row in rows}),
        "duplicados_integrais": sum(count - 1 for count in exact.values()),
        "duplicados_sem_timestamp": sum(count - 1 for count in content.values()),
        "repeticoes_associacao": sum(len(group) - 1 for group in associations.values()),
        "vazios": {field: sum(not row[field].strip() for row in rows) for field in FIELDS},
        "ausentes_com_marcadores": {field: sum(missing(row[field]) for row in rows) for field in FIELDS},
        "anos": dict(sorted(Counter(row["ano_letivo"] for row in rows).items())),
        "semestres": dict(sorted(Counter(row["semestre"] for row in rows).items())),
        "anos_invalidos": sum(not valid_year(row["ano_letivo"]) for row in rows),
        "semestres_invalidos": sum(not re.fullmatch(r"[12][º°]?", row["semestre"].strip()) for row in rows),
        "perfis_incoerentes": sum(not profile_valid(row) for row in rows),
        "ids_com_varios_nomes": sum(len(names) > 1 for names in names_by_id.values()),
        "nomes_com_varios_ids": sum(len(ids) > 1 for ids in ids_by_name.values()),
        "codigos_com_varios_nomes": {code: sorted(raw_code_names[code]) for code, names in sorted(code_names.items()) if len(names) > 1},
        "nomes_uc_com_varios_codigos": sum(len(codes) > 1 for codes in name_codes.values()),
        "avisos_codigo": dict(Counter(issue for row in rows for issue in source_codes(row)[3])),
        "codigos_disponiveis_so_url": sum(not normalize_code(row["codigo_uc_fonte"]) and bool(url_code(row["url_uc"])) for row in rows),
        "codigos_equivalentes_formato_distinto": equivalent_code_formats,
        "coordenacao_invalida": sum(normalize_name(row["coordenador"]) not in ("sim", "nao") for row in rows),
        "coordenacao_contraditoria": sum(len({normalize_name(row["coordenador"]) for row in group}) > 1 for group in associations.values()),
        "grupos_varios_coordenadores": sum(len(ids) > 1 for ids in coordinators.values()),
        "timestamps_invalidos": invalid_times, "timestamps_sem_fuso": naive_times,
        "recolha_inicio": min(dates).isoformat() if dates else "",
        "recolha_fim": max(dates).isoformat() if dates else "",
    }


def match_row(row, targets, by_code, by_name, conflicting_codes=()):
    code, link_code, origin, warnings = source_codes(row)
    code_keys = set(by_code.get(code, ()))
    name_keys = set(by_name.get(normalize_name(row["unidade_curricular"]), ()))
    candidates = code_keys | name_keys | set(by_code.get(link_code, ()))
    status, reason, selected = NOT_FOUND, "Código e nome sem candidato nos horários", None
    if candidates:
        status = AMBIGUOUS
        if warnings:
            reason = "; ".join(warnings)
        elif code in conflicting_codes:
            reason = "Código associado a vários nomes na recolha"
        elif len(code_keys) == 1 and len(code_keys & name_keys) == 1:
            key = next(iter(code_keys))
            target = targets[key]
            if target["codigos"] != {code}:
                reason = "Contexto dos horários contém vários códigos"
            elif not valid_year(row["ano_letivo"]):
                reason = "Ano letivo da recolha inválido"
            elif target["anos"] != {row["ano_letivo"].strip()}:
                reason = "Ano dos horários ausente ou incompatível"
            elif missing(target["curso"]):
                reason = "Contexto de curso ausente nos horários"
            else:
                status, reason, selected = CONFIRMED, "Código e nome concordantes num único contexto e ano compatível", key
                candidates = {key}
        elif len(code_keys) > 1:
            reason = "Código corresponde a vários contextos nos horários"
        elif code_keys and not (code_keys & name_keys):
            reason = "Código encontrado, mas nome não concordante"
        elif name_keys:
            reason = "Só o nome concorda; código correspondente ausente ou diferente"
        else:
            reason = "Evidência insuficiente para resolver a UC"
    result = {field: row[field] for field in FIELDS}
    result.update(linha_docentes=row.get("_linha", ""), estado_correspondencia=status,
                  motivo=reason, codigo_comparacao=code, codigo_url=link_code,
                  origem_codigo=origin, curso_horarios=selected[0] if selected else "",
                  uc_horarios=selected[1] if selected else "",
                  anos_horarios_inferidos=json.dumps(sorted({year for key in candidates for year in targets[key]["anos"]})),
                  numero_candidatos=len(candidates),
                  candidatos=json.dumps([dict(curso=key[0], uc=key[1], codigos=sorted(targets[key]["codigos"]),
                                               anos=sorted(targets[key]["anos"]), aulas=targets[key]["aulas"],
                                               primeira_linha=targets[key]["primeira_linha"])
                                         for key in sorted(candidates)], ensure_ascii=False),
                  avisos_dados="; ".join(warnings + ([] if profile_valid(row) else ["perfil_docente_incoerente"])))
    return result


def analyse(teachers, timetable):
    stats = quality(teachers)
    targets, by_code, by_name = build_index(timetable)
    results = [match_row(row, targets, by_code, by_name, stats["codigos_com_varios_nomes"]) for row in teachers]
    confirmed, pending, links = defaultdict(set), Counter(), Counter()
    for row in results:
        if row["estado_correspondencia"] == CONFIRMED:
            key = (row["curso_horarios"], row["uc_horarios"])
            if profile_valid(row) and not missing(row["docente_id"]):
                confirmed[key].add(row["docente_id"])
            links[key] += 1
        else:
            for candidate in json.loads(row["candidatos"]):
                pending[(candidate["curso"], candidate["uc"])] += 1
    coverage = []
    for key, target in sorted(targets.items()):
        ids = confirmed.get(key, set())
        coverage.append(dict(curso=key[0], unidade_curricular=key[1],
                             codigos_turnos="; ".join(sorted(target["codigos"])),
                             anos_inferidos="; ".join(sorted(target["anos"])), aulas=target["aulas"],
                             docentes_id_coerente=len(ids), registos_confirmados=links[key],
                             registos_candidatos=pending[key],
                             cobertura="Confirmada nos CSV" if links[key] else "Só candidatos" if pending[key] else "Sem correspondência"))
    stats.update(resultados=dict(Counter(row["estado_correspondencia"] for row in results)),
                 motivos=dict(Counter(row["motivo"] for row in results)),
                 ucs_horarios=len(targets), ucs_confirmadas=len(links),
                 ucs_com_candidatos=sum(bool(links[key]) or bool(pending[key]) for key in targets),
                 ucs_sem_codigo=sum(not target["codigos"] for target in targets.values()),
                 codigos_turnos_com_varios_alvos=sum(len(keys) > 1 for keys in by_code.values()),
                 aulas=len(timetable), datas_vazias=sum(not row["Dia"].strip() for row in timetable),
                 datas_invalidas=sum(bool(row["Dia"].strip()) and parse_date(row["Dia"].strip()) is None for row in timetable))
    dates = [parse_date(row["Dia"].strip()) for row in timetable]
    dates = [date for date in dates if date is not None]
    stats["datas_inicio"] = min(dates).isoformat() if dates else ""
    stats["datas_fim"] = max(dates).isoformat() if dates else ""
    return results, coverage, stats


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def create_report(teachers_path, timetable_path, output_dir):
    teachers = read_csv(teachers_path, FIELDS)
    timetable = read_csv(timetable_path, ("Curso", "Unidade de execução", "Turno", "Dia"))
    results, coverage, stats = analyse(teachers, timetable)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    generated_dir = output_dir / "generated"
    generated_dir.mkdir(parents=True, exist_ok=True)
    write_csv(generated_dir / "correspondencias_docentes_uc.csv", REPORT_FIELDS, results)
    fields = ["curso", "unidade_curricular", "codigos_turnos", "anos_inferidos", "aulas",
              "docentes_id_coerente", "registos_confirmados", "registos_candidatos", "cobertura"]
    write_csv(generated_dir / "cobertura_docentes_uc.csv", fields, coverage)
    lines = ["# Docentes: qualidade e correspondência de UCs", "",
             "Análise exclusivamente local. Não houve recolha na Internet nem escrita de OWL.", "",
             "## Fontes e unidade de contagem", ""]
    for path in (Path(teachers_path), Path(timetable_path)):
        try:
            name = path.resolve().relative_to(ROOT)
        except ValueError:
            name = path
        lines.append(f"- `{name.as_posix()}` — SHA-256 `{hashlib.sha256(path.read_bytes()).hexdigest()}`.")
    lines += ["", f"São {stats['linhas']} registos de atividades de {stats['docentes']} identificadores de docentes, "
              f"com {stats['nomes_uc']} designações de UC. Uma linha não é uma pessoa nem uma UC distinta.",
              f"Os horários têm {stats['aulas']} aulas e {stats['ucs_horarios']} contextos curso/UC.", "",
              "## Resultados da correspondência", ""]
    for state in (CONFIRMED, AMBIGUOUS, NOT_FOUND):
        lines.append(f"- {state}: {stats['resultados'].get(state, 0)} registos.")
    lines += [f"- UCs dos horários com correspondência confirmada: {stats['ucs_confirmadas']}/{stats['ucs_horarios']}.",
              f"- UCs com pelo menos um candidato: {stats['ucs_com_candidatos']}/{stats['ucs_horarios']}.",
              f"- UCs com apenas candidatos ambíguos: {stats['ucs_com_candidatos'] - stats['ucs_confirmadas']}.",
              f"- UCs sem qualquer candidato: {stats['ucs_horarios'] - stats['ucs_com_candidatos']}.", "",
              "Confirmada significa concordância determinística nos CSV: código e nome, um único contexto "
              "e ano compatível. Não confirma um código oficial, equivalência OWL ou lecionação de turnos/aulas.", "",
              "Não encontrada significa ausência de candidato neste CSV de horários, não inexistência "
              "da UC nem prova de erro da recolha.", "",
              "O código dos horários é derivado apenas de turnos com prefixo numérico ou alfanumérico com "
              "dígitos e sufixo reconhecido (TP/PL/OT/TC/T/P/S). Siglas livres não são convertidas em códigos. "
              "Só códigos totalmente numéricos perdem zeros à esquerda. Prefixos como L/M são preservados.", "",
              "O campo de código é confrontado com o URL Fénix. O próprio script de origem avisa que esse URL "
              "pode apontar para outra edição. Não há fuzzy matching, expansão de siglas de curso ou escolha "
              "do primeiro candidato. Apenas o nome ou apenas o código deixam o caso ambíguo.", "",
              "## Qualidade da recolha", "",
              f"- Duplicados integrais: {stats['duplicados_integrais']}; ignorando só o timestamp: {stats['duplicados_sem_timestamp']}.",
              f"- Repetições da chave docente/ano/semestre/nome/código: {stats['repeticoes_associacao']} (não eliminadas).",
              f"- Perfis incoerentes com docente_id: {stats['perfis_incoerentes']}.",
              f"- IDs com vários nomes normalizados: {stats['ids_com_varios_nomes']}; nomes normalizados com vários IDs: {stats['nomes_com_varios_ids']}.",
              f"- Código vazio no campo: {stats['vazios']['codigo_uc_fonte']}; recuperável apenas do URL: {stats['codigos_disponiveis_so_url']}.",
              f"- URL de UC vazio: {stats['vazios']['url_uc']}.",
              f"- Códigos campo/URL divergentes: {stats['avisos_codigo'].get('codigo_campo_url_divergente', 0)}; "
              f"formatos diferentes mas equivalentes após normalização: {stats['codigos_equivalentes_formato_distinto']}.",
              f"- Designações normalizadas de UC associadas a vários códigos: {stats['nomes_uc_com_varios_codigos']}.",
              f"- Cursos ausentes, incluindo marcadores como --: {stats['ausentes_com_marcadores']['cursos_fonte']}.",
              f"- Anos inválidos: {stats['anos_invalidos']}; semestres inválidos: {stats['semestres_invalidos']}.",
              f"- Coordenação inválida: {stats['coordenacao_invalida']}; contraditória na mesma associação: {stats['coordenacao_contraditoria']}.",
              f"- Grupos UC/ano/semestre com vários coordenadores indicados: {stats['grupos_varios_coordenadores']} (não prova erro ou exclusividade).",
              f"- Timestamps inválidos: {stats['timestamps_invalidos']}; sem fuso: {stats['timestamps_sem_fuso']}.",
              f"- Intervalo de recolha: {stats['recolha_inicio']} a {stats['recolha_fim']}.", "",
              "Campos literalmente vazios: " + json.dumps(stats["vazios"], ensure_ascii=False) + ".", "",
              "Avisos de código/URL: " + json.dumps(stats["avisos_codigo"], ensure_ascii=False) + ".", "",
              "Códigos associados a vários nomes: " + json.dumps(stats["codigos_com_varios_nomes"], ensure_ascii=False) + ".", "",
              "## Ano, semestre e cobertura", "",
              "Anos da recolha: " + json.dumps(stats["anos"], ensure_ascii=False) + ".",
              "Semestres da recolha: " + json.dumps(stats["semestres"], ensure_ascii=False) + ".", "",
              f"As datas dos horários vão de {stats['datas_inicio']} a {stats['datas_fim']}; "
              f"há {stats['datas_vazias']} datas vazias e {stats['datas_invalidas']} datas inválidas.",
              "O ano dos horários é inferido por contexto a partir das datas, assumindo setembro–agosto. "
              "Não é um calendário académico oficial. O CSV não identifica explicitamente o semestre, "
              "pelo que a correspondência da UC não valida a oferta semestral nem a afetação do docente.", "",
              f"Há {stats['ucs_sem_codigo']} UCs dos horários sem código extraível e "
              f"{stats['codigos_turnos_com_varios_alvos']} códigos derivados associados a vários contextos.", "",
              "O ficheiro fornecido está identificado como parcial. Não inclui o universo esperado de "
              "docentes, o total de perfis visitados ou o log dos erros. A cobertura global de docentes "
              "é indeterminada. Os diretórios atuais também podem omitir docentes de 2022/2023.", "",
              "## Rever resultados", "",
              "[Correspondências por registo](generated/correspondencias_docentes_uc.csv) conserva todas as linhas originais e acrescenta estado, "
              "motivo, códigos comparados e candidatos. Campos de alvo ficam vazios nas ambiguidades. "
              "[Cobertura por UC](generated/cobertura_docentes_uc.csv) tem uma linha por contexto dos horários e conta docentes "
              "distintos, evitando confundir atividades repetidas com pessoas adicionais.", ""]
    for reason, count in sorted(stats["motivos"].items()):
        lines.append(f"- {reason}: {count} registos.")
    lines += ["", "## Integração futura na ontologia", "",
              "1. Rever os códigos derivados e obter uma reconciliação aprovada com identificadores "
              "oficiais de UC, contexto de curso e oferta/ano. Não usar owl:sameAs por semelhança de nomes.",
              "2. Identificar pessoas pelo perfil/identificador de origem, nunca apenas pelo nome; "
              "confirmar a estabilidade desse identificador e conservar URL, timestamp e CSV original.",
              "3. Só depois validar associadoAUnidade e coordenaUnidade. O indicador Sim exige confirmação "
              "da oferta e período; Não não constitui uma negação OWL universal.",
              "4. Não concluir lecionaTurno ou leciona: este CSV não identifica turnos ou ocorrências de aula. "
              "Antes de importar relações de 2022/2023, decidir como preservar a sua validade temporal "
              "no modelo, sem as apresentar como atribuições atuais.",
              "5. Manter casos ambíguos, não encontrados e valores ausentes fora da integração automática. "
              "Nenhum docente foi importado nesta fase.", ""]
    (output_dir / "docentes_qualidade_correspondencias.md").write_text("\n".join(lines), encoding="utf-8")
    return stats


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docentes", type=project_path, default=ROOT / "data/scraped/docentes_uc_parcial.csv")
    parser.add_argument("--horarios", type=project_path, default=ROOT / "data/sample/horarios.csv")
    parser.add_argument("--saida", type=project_path, default=ROOT / "reports",
                        help="Pasta dos Markdown; os CSV ficam na sua subpasta generated")
    args = parser.parse_args(argv)
    stats = create_report(args.docentes, args.horarios, args.saida)
    print(f"Registos: {stats['linhas']}; docentes distintos: {stats['docentes']}")
    print(f"Correspondencias: {stats['resultados']}")
    print(f"UCs dos horarios confirmadas: {stats['ucs_confirmadas']}/{stats['ucs_horarios']}")


if __name__ == "__main__":
    main()
