"""Lê os CSV do ISCTE e gera ads_teste.owl e ads_completo.owl."""
import argparse
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from rdflib import Graph, Literal, XSD

# Os testes importam este módulo; a linha de comandos executa-o diretamente.
if __package__:
    from .modelo_ontologia import BASE, ROOT, load_knowledge, make, stable_id
    from .validar_capacidade import materialize_violations, write_report
else:
    from modelo_ontologia import BASE, ROOT, load_knowledge, make, stable_id
    from validar_capacidade import materialize_violations, write_report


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
        days = int(float(value))
        converted = date(1899, 12, 30) + timedelta(days=days)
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
        minutes = round(float(value) * 24 * 60) % 1440
        hours = minutes // 60
        remaining_minutes = minutes % 60
        return f"{hours:02}:{remaining_minutes:02}:00"
    except (TypeError, ValueError):
        return None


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


def load_classes(graph, filename, limite=None):
    """Importa cada registo como uma aula; limite=None importa o ficheiro todo."""
    if limite is not None and limite < 0:
        raise ValueError("O limite não pode ser negativo.")

    count = 0
    horario = make(graph, "Horario", "csv-iscte", "Horário importado dos CSV ISCTE")
    version = make(graph, "VersaoHorario", "importacao-csv", "Importação dos CSV ISCTE")
    graph.add((horario, BASE.temVersao, version))
    occurrences = {}
    if limite == 0:
        return count

    for line_number, row in enumerate(csv_rows(filename), start=2):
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
        unit_node = make(graph, "UnidadeExecucao", unit_id, unit)
        turno = make(graph, "Turno", turno_id, turn)
        graph.add((turno, BASE.eDeUnidade, unit_node))
        graph.add((turno, BASE.codigo, Literal(turn)))
        if course:
            curso = make(graph, "Curso", course, course)
            graph.add((turno, BASE.pertenceACurso, curso))

        # Usa todas as colunas, em ordem fixa, para identificar o conteúdo.
        signature_parts = []
        for column in sorted(row):
            signature_parts.append(column)
            signature_parts.append(row[column])
        signature = stable_id(*signature_parts)

        # Linhas iguais recebem sufixos 1, 2, ... para não perder duplicados.
        if signature not in occurrences:
            occurrences[signature] = 0
        occurrences[signature] += 1
        aula_key = f"{signature}-{occurrences[signature]}"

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

        class_date = as_date(row.get("Dia"))
        if class_date:
            graph.add((aula, BASE.dataAula, Literal(class_date, datatype=XSD.date)))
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
        # Termina antes de ler a linha seguinte, quando a amostra está completa.
        if limite is not None and count >= limite:
            break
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
    version = make(graph, "VersaoHorario", "demo-capacidade", "Versão dos cenários controlados")
    graph.add((horario, BASE.temVersao, version))
    edificio = make(graph, "Edificio", "demo-capacidade", "Edifício de demonstração")
    for key, title, enrolled, capacity, has_room in SCENARIOS:
        if not extended and key not in ("valida", "sobrelotada", "sem-capacidade"):
            continue
        aula = make(graph, "Aula", f"demo-{key}", title)
        unidade = make(graph, "UnidadeExecucao", f"demo-{key}", f"UC de demonstração {key}")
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


def build_controlled_ontology():
    """Primeira etapa: conhecimento e três exemplos, sem abrir qualquer CSV."""
    graph = load_knowledge()
    add_controlled_scenarios(graph, extended=False)
    results = materialize_violations(graph)
    return graph, results


def build_ontology(horarios, salas, limite=None, controlled=False, knowledge_dir=None):
    """Carrega conhecimento definido previamente e importa apenas indivíduos."""
    graph = load_knowledge(knowledge_dir)
    load_rooms(graph, salas)
    count = load_classes(graph, horarios, limite)
    if controlled:
        add_controlled_scenarios(graph)
    results = materialize_violations(graph)
    return graph, count, results


def generate_ontologies(horarios, salas, amostra=100):
    if amostra < 0:
        raise ValueError("O tamanho da amostra não pode ser negativo.")

    outputs = []
    configurations = (
        ("ads_teste.owl", amostra, True, "capacidade_teste.csv"),
        ("ads_completo.owl", None, False, "violacoes_capacidade.csv"),
    )
    for filename, limit, controlled, report in configurations:
        graph, count, results = build_ontology(horarios, salas, limit, controlled)
        path = ROOT / "ontology" / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        graph.serialize(destination=path, format="xml")
        write_report(results, ROOT / "reports" / report)

        counts = {"Conforme": 0, "Violação": 0, "Indeterminado": 0}
        for row in results:
            counts[row["resultado"]] += 1
        scenario_count = len(results) - count
        print(
            f"{filename}: {count} aulas reais; {scenario_count} cenários; "
            f"{len(graph)} triplos; resultados: {counts}"
        )
        outputs.append(path)
    return outputs


def main():
    # argparse lê os caminhos e o tamanho da amostra passados na linha de comandos.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--horarios", type=Path, default=ROOT / "data/sample/horarios.csv")
    parser.add_argument("--salas", type=Path, default=ROOT / "data/sample/salas.csv")
    parser.add_argument(
        "--amostra", type=int, default=100,
        help="Primeiras N aulas do CSV para ads_teste.owl (predefinição: 100)",
    )
    parser.add_argument(
        "--so-cenarios", action="store_true",
        help="Gera só ads_teste.owl com os três exemplos iniciais, sem ler CSV",
    )
    args = parser.parse_args()
    if args.amostra < 0:
        parser.error("--amostra deve ser maior ou igual a zero")
    if args.so_cenarios:
        graph, results = build_controlled_ontology()
        destination = ROOT / "ontology/ads_teste.owl"
        destination.parent.mkdir(parents=True, exist_ok=True)
        graph.serialize(destination=destination, format="xml")
        write_report(results, ROOT / "reports/capacidade_teste.csv")
        print(f"Três exemplos sem CSV: {destination}")
        print("Regra/consulta declaradas; inferência SWRL/SQWRL não executada.")
    else:
        generate_ontologies(args.horarios, args.salas, args.amostra)


if __name__ == "__main__":
    main()
