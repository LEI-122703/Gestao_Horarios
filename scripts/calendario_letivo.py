"""Calendário geral documentado para o CSV histórico dos horários do Iscte."""
import json

from rdflib import Literal, XSD

if __package__:
    from .modelo_ontologia import BASE, ROOT, make
else:
    from modelo_ontologia import BASE, ROOT, make


CALENDAR_PATH = ROOT / "knowledge" / "calendario_iscte_2022_2023.json"


def load_calendar():
    return json.loads(CALENDAR_PATH.read_text(encoding="utf-8"))


def classify_date(raw_date, iso_date, calendar):
    """Classifica apenas datas ISO dentro do período de aulas do calendário."""
    if not raw_date:
        return None, "sem data"
    if iso_date is None:
        return None, "data inválida"
    if calendar is None:
        return None, "origem sem calendário associado"

    for semester in calendar["semestres"]:
        if any(start <= iso_date <= end for start, end in semester["interrupcoes"]):
            return None, "interrupção letiva"
        start, end = semester["avaliacoes"]
        if start <= iso_date <= end:
            return None, "período de avaliação"
        start, end = semester["aulas"]
        if start <= iso_date <= end:
            return semester["numero"], "período de aulas"
    start, end = calendar["epoca_especial"]
    if start <= iso_date <= end:
        return None, "época especial"
    return None, "fora dos períodos de aulas"


def add_calendar(graph, schedule, calendar):
    year_code = calendar["ano_letivo"]
    year = make(graph, "AnoLetivo", year_code, year_code)
    graph.add((year, BASE.codigoAnoLetivo, Literal(year_code, datatype=XSD.string)))
    graph.add((schedule, BASE.referenteAAnoLetivo, year))
    semesters = {}
    for term in calendar["semestres"]:
        number = term["numero"]
        semester = make(graph, "Semestre", f"{year_code}-{number}", f"{number}.º semestre de {year_code}")
        graph.add((semester, BASE.pertenceAAnoLetivo, year))
        graph.add((semester, BASE.numeroSemestre, Literal(number, datatype=XSD.integer)))
        start, end = term["limites"]
        graph.add((semester, BASE.dataInicioSemestre, Literal(start, datatype=XSD.date)))
        graph.add((semester, BASE.dataFimSemestre, Literal(end, datatype=XSD.date)))
        semesters[number] = semester
    return semesters
