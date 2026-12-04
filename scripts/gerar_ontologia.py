"""Lê modelo.owl e gera apenas horarios.owl com os indivíduos dos CSV do ISCTE."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from itertools import islice
from pathlib import Path

from rdflib import Literal, XSD

# Os testes importam este módulo; a linha de comandos executa-o diretamente.
if __package__:
    from .calendario_letivo import add_calendar, classify_date, load_calendar
    from .modelo_ontologia import BASE, ROOT, load_model, make, slug, stable_id
    from .validar_capacidade import materialize_violations, write_report
    from .versoes_horarios import ARQUIVADA, ORIGINAL, import_partition, register_version
else:
    from calendario_letivo import add_calendar, classify_date, load_calendar
    from modelo_ontologia import BASE, ROOT, load_model, make, slug, stable_id
    from validar_capacidade import materialize_violations, write_report
    from versoes_horarios import ARQUIVADA, ORIGINAL, import_partition, register_version


def text(value):
    """Retira espaços nas extremidades e trata um valor ausente como texto vazio."""
    return str(value or "").strip()


def integer(value):
    """Aceita inteiros não negativos, incluindo texto como '30,0'."""
    try:
        number = Decimal(text(value).replace(",", "."))
    except InvalidOperation:
        return None

    # Decimal permite verificar o valor antes de o converter para int.
    # Converter diretamente 30.5 com int iria truncar o número para 30.
    if not number.is_finite():
        return None
    if number < 0:
        return None
    if number != number.to_integral_value():
        return None
    return int(number)


def fix_mojibake(value):
    """Tenta reparar cabeçalhos UTF-8 que tenham sido lidos como Latin-1."""
    if "Ã" in value or "Â" in value:
        try:
            return value.encode("latin-1").decode("utf-8")
        except (UnicodeError, ValueError):
            return value
    return value


def csv_rows(path):
    """Lê CSV UTF-8, com ou sem BOM, separado por ;, vírgula ou tabulação."""
    with open(path, newline="", encoding="utf-8-sig") as csv_file:
        sample = csv_file.read(8192)
        csv_file.seek(0)

        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
            delimiter = dialect.delimiter
        except csv.Error:
            # Se a deteção falhar, compara os separadores da primeira linha.
            lines = sample.splitlines()
            first_line = ""
            if lines:
                first_line = lines[0]

            delimiter = ","
            if first_line.count(";") > first_line.count(","):
                delimiter = ";"

        reader = csv.DictReader(csv_file, delimiter=delimiter)
        if not reader.fieldnames or len(reader.fieldnames) < 2:
            raise ValueError(
                f"Não foram reconhecidas colunas em {path}. Confirma o separador CSV."
            )

        # start=2 inclui o cabeçalho na numeração das linhas do ficheiro.
        for line_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(
                    f"Número de campos inválido em {path}, linha {line_number}"
                )

            clean_row = {}
            for column, value in row.items():
                clean_column = fix_mojibake(column).strip()
                clean_row[clean_column] = text(value)

            # Entrega uma linha de cada vez ao ciclo que chamou csv_rows().
            yield clean_row


def as_date(value):
    """Converte datas de texto ou números de série do Excel para AAAA-MM-DD."""
    value = text(value)
    if not value:
        return None

    for date_format in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            converted = datetime.strptime(value, date_format)
            return converted.date().isoformat()
        except ValueError:
            pass

    try:
        serial = integer(value)
        if not serial:
            return None
        converted = date(1899, 12, 30) + timedelta(days=serial)
        return converted.isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


def as_time(value):
    """Converte horas de texto ou frações de dia do Excel para HH:MM:SS."""
    value = text(value)
    if not value:
        return None

    for time_format in ("%H:%M:%S", "%H:%M"):
        try:
            converted = datetime.strptime(value, time_format)
            return converted.time().strftime("%H:%M:%S")
        except ValueError:
            pass

    try:
        fraction = Decimal(value)
    except InvalidOperation:
        return None
    if not fraction.is_finite() or not 0 <= fraction < 1:
        return None

    # Arredonda ao minuto mais próximo e conserva a data junto da meia-noite.
    minutes = min(round(fraction * 1440), 1439)
    hours, remaining_minutes = divmod(minutes, 60)
    return f"{hours:02}:{remaining_minutes:02}:00"


def load_rooms(graph, filename):
    """Cria salas, edifícios, capacidades e características a partir do catálogo."""
    count = 0
    basic_columns = (
        "Edifício", "Nome sala", "Capacidade Normal", "Capacidade Exame",
        "Nº características",
    )
    capacity_columns = (
        ("Capacidade Normal", BASE.capacidadeNormal),
        ("Capacidade Exame", BASE.capacidadeExame),
    )

    for row in csv_rows(filename):
        name = row.get("Nome sala", "")
        if not name:
            continue
        sala = make(graph, "Sala", name, name)

        building_name = row.get("Edifício", "")
        if building_name:
            edificio = make(graph, "Edificio", building_name, building_name)
            graph.add((sala, BASE.localizadaEm, edificio))

        for column, property_ in capacity_columns:
            capacity = integer(row.get(column))
            if capacity is not None:
                graph.add((sala, property_, Literal(capacity, datatype=XSD.integer)))

        # No catálogo, X significa que a sala possui essa característica.
        for column, value in row.items():
            if column in basic_columns:
                continue
            if value.strip().upper() == "X":
                characteristic = make(graph, "CaracteristicaSala", column, column)
                graph.add((sala, BASE.temCaracteristica, characteristic))

        count += 1
    return count


def source_fingerprints(filename):
    """Calcula os SHA-256 binário e canónico, normalizando apenas CRLF para LF."""
    data = Path(filename).read_bytes()
    binary = hashlib.sha256(data).hexdigest()
    canonical = hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()
    return binary, canonical


def source_calendar(filename):
    """Devolve a proveniência binária e seleciona o calendário pelo hash canónico."""
    binary, canonical = source_fingerprints(filename)
    calendar = load_calendar()
    return binary, calendar if canonical == calendar["sha256_horarios_canonico"] else None


def source_records(filename, limit):
    """Produz as linhas, as chaves de representação e as chaves permanentes."""
    rows = list(islice(csv_rows(filename), limit))
    keys = [tuple(sorted(row.items())) for row in rows]
    totals = Counter(keys)
    signatures = {}
    permanent = {}
    groups = defaultdict(list)
    for key in totals:
        signature = stable_id(*(value for column in key for value in column))
        signatures[key] = signature
        encoded = json.dumps(key, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        permanent[key] = hashlib.sha256(encoded).hexdigest()
        groups[signature].append(key)

    # O identificador antigo é preservado quando a assinatura só corresponde
    # a um conteúdo. Perante colisão, reserva intervalos por conteúdo exato.
    offsets = {}
    for group in groups.values():
        offset = 0
        for key in sorted(group):
            offsets[key] = offset
            offset += totals[key]

    duplicates = Counter()
    for row, key in zip(rows, keys):
        duplicates[key] += 1
        index = duplicates[key]
        occurrence_key = f"{permanent[key]}-{index}"
        lesson_key = f"{signatures[key]}-{offsets[key] + index}"
        yield row, lesson_key, occurrence_key


def link_occurrence(graph, aula, identifier):
    occurrence = make(graph, "OcorrenciaAula", identifier)
    graph.add((occurrence, BASE.identificadorOcorrencia, Literal(identifier, datatype=XSD.string)))
    graph.add((aula, BASE.representaOcorrencia, occurrence))


def load_classes(graph, filename, limite=None):
    """Importa cada registo como uma aula; limite=None importa o ficheiro todo."""
    if limite is not None and limite < 0:
        raise ValueError("O limite não pode ser negativo.")

    count = 0
    if limite == 0:
        return count

    digest, calendar = source_calendar(filename)
    if calendar:
        year, semesters = add_calendar(graph, calendar)
        source_key = "csv-iscte-" + slug(calendar["ano_letivo"])
    else:
        year, semesters = None, {}
        _, canonical = source_fingerprints(filename)
        source_key = f"csv-{canonical}"
    partitions = {}
    for line_number, (row, aula_key, occurrence_key) in enumerate(source_records(filename, limite), start=2):
        course = row.get("Curso", "")
        unit = row.get("Unidade de execução", "")
        turn = row.get("Turno", "")
        room = row.get("Sala da aula", "")
        turma = row.get("Turma", "")
        if not unit or not turn:
            raise ValueError(
                f"UC/turno ausente em {filename}, linha {line_number}; "
                "importação interrompida para não perder aulas."
            )

        unit_id = stable_id(course, unit)
        turno_id = stable_id(course, unit, turn)
        # Conserva os IRIs dos indivíduos anteriores; o tipo é o da classe
        # UnidadeCurricular já existente no modelo validado no Protégé.
        unit_node = make(graph, "UnidadeCurricular", unit_id, unit, iri_prefix="unidadeexecucao")
        turno = make(graph, "Turno", turno_id, turn)
        graph.add((turno, BASE.eDeUnidade, unit_node))
        graph.add((turno, BASE.codigo, Literal(turn)))
        if course:
            curso = make(graph, "Curso", course, course)
            graph.add((turno, BASE.pertenceACurso, curso))
            graph.add((curso, BASE.temUnidadeExecucao, unit_node))

        label_fields = (
            course, unit, turn, turma,
            row.get("Dia", ""), row.get("Início", ""), row.get("Fim", ""), room,
        )
        filled_fields = []
        for value in label_fields:
            if value:
                filled_fields.append(value)
        aula_label = "Aula (" + " - ".join(filled_fields) + ")"
        aula = make(graph, "Aula", aula_key, aula_label)
        link_occurrence(graph, aula, occurrence_key)

        class_date = as_date(row.get("Dia"))
        semester, _ = classify_date(row.get("Dia"), class_date, calendar)
        if semester not in partitions:
            partitions[semester] = import_partition(
                graph, source_key, digest, year, semester, semesters.get(semester),
            )
        horario, version = partitions[semester]
        graph.add((aula, BASE.temTurno, turno))
        graph.add((aula, BASE.pertenceAHorario, horario))
        graph.add((aula, BASE.pertenceAVersao, version))
        if turma:
            turma_node = make(graph, "Turma", turma, turma)
            graph.add((aula, BASE.temTurma, turma_node))
        if room:
            sala = make(graph, "Sala", room, room)
            graph.add((aula, BASE.ocorreEm, sala))

        number_columns = (
            ("Inscritos no turno", BASE.inscritosTurno),
            ("Lotação", BASE.lotacaoReportada),
        )
        for column, property_ in number_columns:
            number = integer(row.get(column))
            if number is not None:
                graph.add((aula, property_, Literal(number, datatype=XSD.integer)))

        if class_date:
            graph.add((aula, BASE.dataAula, Literal(class_date, datatype=XSD.date)))
        if semester is not None:
            graph.add((aula, BASE.emSemestre, semesters[semester]))
        start_time = as_time(row.get("Início"))
        if start_time:
            graph.add((aula, BASE.horaInicio, Literal(start_time, datatype=XSD.time)))
        end_time = as_time(row.get("Fim"))
        if end_time:
            graph.add((aula, BASE.horaFim, Literal(end_time, datatype=XSD.time)))

        text_columns = (
            ("Dia da Semana", BASE.diaSemana),
            ("Características da sala pedida para a aula", BASE.caracteristicaPedida),
            ("Características reais da sala", BASE.caracteristicaReal),
        )
        for column, property_ in text_columns:
            value = row.get(column)
            if value:
                graph.add((aula, property_, Literal(value)))
        count += 1
    return count


# chave, rótulo, inscritos, capacidade, sala atribuída
SCENARIOS = (
    ("valida", "Aula válida", 20, 30, True),
    ("limite", "Aula no limite da capacidade", 30, 30, True),
    ("sobrelotada", "Aula com capacidade insuficiente", 45, 30, True),
    ("sem-capacidade", "Aula sem capacidade conhecida", 40, None, True),
    ("sem-inscritos", "Aula sem inscritos conhecidos", None, 30, True),
    ("sem-sala", "Aula sem sala atribuída", 40, None, False),
)


def add_controlled_scenarios(graph, extended=True):
    """Cria os três exemplos iniciais; extended inclui os casos de regressão."""
    horario = make(graph, "Horario", "demo-capacidade", "Horário de cenários controlados")
    version = register_version(graph, "demo-capacidade", "Versão dos cenários controlados",
                               horario, ORIGINAL, ARQUIVADA)
    edificio = make(graph, "Edificio", "demo-capacidade", "Edifício de demonstração")
    for key, title, enrolled, capacity, has_room in SCENARIOS:
        if not extended and key not in ("valida", "sobrelotada", "sem-capacidade"):
            continue
        aula = make(graph, "Aula", f"demo-{key}", title)
        link_occurrence(graph, aula, f"demo-{key}")
        unidade = make(graph, "UnidadeCurricular", f"demo-{key}", f"UC de demonstração {key}",
                       iri_prefix="unidadeexecucao")
        turno = make(graph, "Turno", f"demo-{key}", f"Turno {key}")
        graph.add((turno, BASE.eDeUnidade, unidade))
        graph.add((aula, BASE.temTurno, turno))
        graph.add((aula, BASE.pertenceAHorario, horario))
        graph.add((aula, BASE.pertenceAVersao, version))
        if enrolled is not None:
            graph.add((aula, BASE.inscritosTurno, Literal(enrolled, datatype=XSD.integer)))
        if has_room:
            sala = make(graph, "Sala", f"demo-{key}", f"Sala {key}")
            graph.add((sala, BASE.localizadaEm, edificio))
            graph.add((aula, BASE.ocorreEm, sala))
            if capacity is not None:
                graph.add((sala, BASE.capacidadeNormal, Literal(capacity, datatype=XSD.integer)))
    return graph


def build_controlled_ontology(model_path=None):
    """Cria três exemplos apenas em memória, sem abrir qualquer CSV."""
    graph = load_model(model_path)
    add_controlled_scenarios(graph, extended=False)
    results = materialize_violations(graph)
    return graph, results


def build_ontology(horarios, salas, limite=None, model_path=None):
    """Lê o OWL conceptual já gravado e acrescenta os indivíduos dos CSV."""
    graph = load_model(model_path)
    load_rooms(graph, salas)
    count = load_classes(graph, horarios, limite)
    results = materialize_violations(graph)
    return graph, count, results


def build_sample_ontology(horarios, salas, limite=100, model_path=None):
    """Mantém a amostra e os seis cenários de regressão fora dos OWL finais."""
    graph, count, _ = build_ontology(horarios, salas, limite, model_path)
    add_controlled_scenarios(graph)
    results = materialize_violations(graph)
    return graph, count, results


def write_quality_report(horarios, salas, results, destination):
    """Regenera o Markdown de qualidade com os leitores e conversões da importação."""
    lessons = list(csv_rows(horarios))
    rooms = list(csv_rows(salas))
    without_date = [line for line, row in enumerate(lessons, 2) if not row.get("Dia")]
    without_room = [line for line, row in enumerate(lessons, 2) if not row.get("Sala da aula")]
    invalid_dates = [line for line, row in enumerate(lessons, 2)
                     if row.get("Dia") and as_date(row["Dia"]) is None]
    _, calendar = source_calendar(horarios)
    daily = Counter()
    terms = Counter()
    pending = Counter()
    for row in lessons:
        raw_date = row.get("Dia")
        iso_date = as_date(raw_date)
        if iso_date:
            daily[iso_date] += 1
        term, reason = classify_date(raw_date, iso_date, calendar)
        if term is None:
            pending[reason] += 1
        else:
            terms[term] += 1
    catalog = {row["Nome sala"] for row in rooms if row.get("Nome sala")}
    referenced = Counter(row["Sala da aula"] for row in lessons if row.get("Sala da aula"))
    missing_rooms = sorted(set(referenced) - catalog)
    collisions = {}
    categories = {"Sala": list(catalog)}
    for cls, column in (("Curso", "Curso"), ("Turno", "Turno"),
                        ("Turma", "Turma"), ("UC", "Unidade de execução")):
        categories[cls] = [row.get(column, "") for row in lessons]
    for cls, names in categories.items():
        by_slug = {}
        for name in names:
            if name:
                by_slug.setdefault(slug(name), set()).add(name)
        collisions[cls] = sum(len(values) > 1 for values in by_slug.values())
    stats = {
        "aulas": len(lessons), "sem_data": len(without_date),
        "datas_invalidas": len(invalid_dates), "sem_sala": len(without_room),
        "registos_catalogo": len(rooms), "salas_catalogo": len(catalog),
        "salas_referenciadas": len(referenced),
        "salas_referenciadas_no_catalogo": len(set(referenced) & catalog),
        "salas_ontologia": len(catalog | set(referenced)),
        "salas_fora_catalogo": {name: referenced[name] for name in missing_rooms},
        "linhas_sem_data": without_date, "linhas_datas_invalidas": invalid_dates,
        "colisoes_slug": collisions,
        "resultados": dict(Counter(row["resultado"] for row in results)),
    }
    names = []
    for source in (horarios, salas):
        path = Path(source).resolve()
        try:
            path = path.relative_to(ROOT)
        except ValueError:
            pass
        names.append(path.as_posix())
    lines = ["# Relatório de qualidade dos dados", "",
             f"Análise de `{names[0]}` e `{names[1]}`, com o mesmo leitor CSV e "
             "as mesmas conversões da importação. Este relatório é regenerado automaticamente.", "",
             "A auditoria executa `knowledge/consultas/capacidade.rq` por RDFLib. "
             "Os resultados não são inferência OWL/SWRL; `AulaSobrelotada` depende de um motor compatível.", "",
             "## Resumo", ""]
    for key, label in (("aulas", "Registos de aulas no CSV"),
                       ("sem_data", "Aulas com Dia vazio"),
                       ("datas_invalidas", "Datas não vazias que falharam a conversão"),
                       ("sem_sala", "Aulas sem sala atribuída"),
                       ("registos_catalogo", "Registos do catálogo de salas"),
                       ("salas_catalogo", "Salas distintas no catálogo"),
                       ("salas_referenciadas", "Salas distintas referenciadas nos horários"),
                       ("salas_referenciadas_no_catalogo", "Salas referenciadas existentes no catálogo"),
                       ("salas_ontologia", "Salas distintas representadas na ontologia")):
        lines.append(f"- {label}: **{stats[key]}**.")
    lines += ["", "## Datas ausentes ou inválidas", "",
              f"Datas não vazias convertidas: {len(lessons) - len(without_date) - len(invalid_dates)}.",
              "Linhas com Dia vazio (incluindo o cabeçalho na numeração): "
              + (", ".join(str(line) for line in without_date) or "nenhuma") + ".",
              "Linhas com data não vazia inválida: "
              + (", ".join(str(line) for line in invalid_dates) or "nenhuma") + ".", ""]
    for line in without_date[:5]:
        row = lessons[line - 2]
        lines.append(f"- `horarios.csv:{line}`: curso `{row.get('Curso', '')}`, "
                     f"turno `{row.get('Turno', '')}`, fim `{row.get('Fim', '')}`.")
    lines += ["", "As datas em falta permanecem por preencher.", "",
              "## Distribuição temporal e semestres", ""]
    if daily:
        days = sorted(daily)
        lines += [f"Datas de **{days[0]}** a **{days[-1]}**. "
                  f"Há registos em {len(days)} dias distintos.", ""]
        months = Counter()
        month = date.fromisoformat(days[0]).replace(day=1)
        while month.isoformat()[:7] <= days[-1][:7]:
            months[month.isoformat()[:7]] = 0
            month = (month + timedelta(days=32)).replace(day=1)
        for day, total in daily.items():
            months[day[:7]] += total
        lines.extend(f"- {month} — {total} registos." for month, total in months.items())
        gaps = []
        for first, last in zip(days, days[1:]):
            start = date.fromisoformat(first) + timedelta(days=1)
            end = date.fromisoformat(last) - timedelta(days=1)
            if (end - start).days >= 6:
                gaps.append(f"{start.isoformat()} a {end.isoformat()}")
        lines += ["", "Intervalos de pelo menos sete dias consecutivos sem registos entre "
                  "as datas extremas: " + (", ".join(gaps) or "nenhum") + "."]
    lines += ["", "Classificação pela data de início da aula no calendário associado à origem.", ""]
    lines.extend(f"- {term}.º semestre — {total} registos." for term, total in sorted(terms.items()))
    lines.extend(f"- Indeterminado ({reason}) — {total} registos."
                 for reason, total in sorted(pending.items()))
    if calendar:
        lines += ["", f"[Calendário letivo do Iscte {calendar['ano_letivo']}]({calendar['fonte']})."]
    lines += ["", "## Salas e capacidades", "",
              "Exemplos de linhas sem sala: "
              + (", ".join(str(line) for line in without_room[:5]) or "nenhuma") + ".",
              "O importador conserva essas aulas e omite `ocorreEm` quando a sala está vazia. "
              "A auditoria trata os dados insuficientes como indeterminados, sem criar violações.", ""]
    for name in missing_rooms:
        first = next(line for line, row in enumerate(lessons, 2) if row.get("Sala da aula") == name)
        lines.append(f"- `{name}` não consta do catálogo: {referenced[name]} aulas; "
                     f"primeira referência em `horarios.csv:{first}`. As capacidades do catálogo são desconhecidas.")
    lines += ["", "`Lotação` é conservada como `lotacaoReportada` e não substitui "
              "a capacidade normal desconhecida do catálogo.", "", "## Identificadores e colisões", "",
              "Os CSV não fornecem um identificador imutável da ocorrência. Os códigos de turno "
              "não identificam isoladamente uma aula. Os IRIs das representações originais "
              "conservam as suas chaves e cada linha fica ligada a uma ocorrência permanente. "
              "As estratégias e os limites de reimportação estão descritos na "
              "[documentação de identidade e temporalidade](../docs/arquitetura/arquitetura.md#identidade-das-ocorrências-e-calendário).",
              "Colisões de slug entre designações distintas observadas: "
              + "; ".join(f"{name}: {count}" for name, count in collisions.items()) + ".", "",
              "## Resultados da auditoria operacional", ""]
    for status in ("Conforme", "Violação", "Indeterminado"):
        lines.append(f"- {status}: **{stats['resultados'].get(status, 0)}** aulas.")
    lines += ["", "A comparação é `inscritosTurno > capacidadeNormal`; os dados de origem "
              "não são corrigidos ou completados. O detalhe está em "
              "[resultados de capacidade](generated/violacoes_capacidade.csv).", ""]
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines), encoding="utf-8")
    return stats


def generate_ontology(horarios, salas, amostra=100, docentes=None):
    if amostra < 0:
        raise ValueError("O tamanho da amostra não pode ser negativo.")

    graph, count, results = build_ontology(horarios, salas)
    if docentes is not None:
        if __package__:
            from .importar_docentes import import_teachers
        else:
            from importar_docentes import import_teachers
        print(f"Docentes: {import_teachers(graph, docentes, horarios)}")
    populated_path = ROOT / "ontology/horarios.owl"
    populated_path.parent.mkdir(parents=True, exist_ok=True)
    graph.serialize(destination=populated_path, format="xml")
    write_report(results, ROOT / "reports/generated/violacoes_capacidade.csv")
    write_quality_report(horarios, salas, results, ROOT / "reports/qualidade_dados.md")
    counts = {"Conforme": 0, "Violação": 0, "Indeterminado": 0}
    for row in results:
        counts[row["resultado"]] += 1
    print(f"horarios.owl: {count} aulas reais; {len(graph)} triplos; resultados: {counts}")

    # A amostra é usada só para o relatório, sem escrever um terceiro OWL.
    sample, sample_count, sample_results = build_sample_ontology(
        horarios, salas, limite=amostra,
    )
    write_report(sample_results, ROOT / "reports/generated/capacidade_teste.csv")
    print(f"Relatório de teste: {sample_count} aulas reais e seis cenários em memória.")
    return populated_path


def main():
    # argparse lê os caminhos e o tamanho da amostra passados na linha de comandos.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--horarios", type=Path, default=ROOT / "data/sample/horarios.csv")
    parser.add_argument("--salas", type=Path, default=ROOT / "data/sample/salas.csv")
    parser.add_argument("--docentes", type=Path, default=None,
                        help="Acrescenta atividades docentes do CSV indicado, sem inferir lecionação")
    parser.add_argument(
        "--amostra", type=int, default=100,
        help="Primeiras N aulas do CSV para o relatório de teste (predefinição: 100)",
    )
    parser.add_argument(
        "--so-cenarios", action="store_true",
        help="Lê modelo.owl e avalia três exemplos em memória, sem ler CSV nem gravar OWL",
    )
    args = parser.parse_args()
    if args.amostra < 0:
        parser.error("--amostra deve ser maior ou igual a zero")
    if args.so_cenarios:
        graph, results = build_controlled_ontology()
        write_report(results, ROOT / "reports/generated/capacidade_teste.csv")
        print("Três exemplos avaliados só em memória; modelo.owl não foi alterado.")
        print("Regra/consulta declaradas; inferência SWRL/SQWRL não executada.")
    else:
        generate_ontology(args.horarios, args.salas, args.amostra, docentes=args.docentes)


if __name__ == "__main__":
    main()
