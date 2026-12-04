"""Validação dos parâmetros HTTP autorizados pela interface."""
import re
from flask import abort
from scripts.modelo_ontologia import BASE as ADS
from scripts.servicos_consulta import conditions

LOCAL = re.compile(r'[A-Za-z0-9._~-]+\Z')


def fields(data, limits):
    result = {}
    for key, values in data.lists():
        if key not in limits or len(values) != 1 or len(values[0]) > limits[key]:
            abort(400)
        result[key] = values[0]
    return result


def page(value):
    if value is None:
        return 1
    if not re.fullmatch(r'[1-9][0-9]{0,5}', value) or int(value) > 100000:
        abort(400)
    return int(value)


def identifier(value):
    local = value.removeprefix(str(ADS))
    if not LOCAL.fullmatch(local):
        abort(400)
    return str(ADS[local])


def filters(kind, criteria):
    try:
        conditions(kind, criteria)
    except ValueError:
        abort(400)
    return criteria
