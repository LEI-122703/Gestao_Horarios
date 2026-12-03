"""Cliente SPARQL local. Apenas para consultas/comandos internos de confiança."""
import json
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import URLError, HTTPError
from rdflib import URIRef, Literal, BNode, Variable
from rdflib.query import Result

BASE_URL = 'http://127.0.0.1:3030/ads'

class FusekiError(RuntimeError):
    """Falha de comunicação ou resposta inválida."""

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class FusekiClient:
    def __init__(self, timeout=120, *, allow_update=False):
        if timeout <= 0:
            raise ValueError('Timeout deve ser positivo.')
        self.timeout = timeout
        self.allow_update = allow_update
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def _post(self, path, text, content_type, accept=None):
        headers = {'Content-Type': content_type}
        if accept:
            headers['Accept'] = accept
        req = Request(BASE_URL + path, data=text.encode('utf-8'), headers=headers, method='POST')
        try:
            with self.opener.open(req, timeout=self.timeout) as response:
                return response.read()
        except HTTPError as exc:
            raise FusekiError(f'Fuseki HTTP {exc.code} ({path}).') from exc
        except (URLError, OSError) as exc:
            raise FusekiError(f'Falha de comunicação com Fuseki ({path}).') from exc

    def _query(self, sparql):
        body = self._post('/query', sparql, 'application/sparql-query', 'application/sparql-results+json')
        try:
            obj = json.loads(body)
            if not isinstance(obj, dict):
                raise ValueError('Resposta não é objeto.')
            return obj
        except (ValueError, UnicodeError) as exc:
            raise FusekiError('Resposta JSON SPARQL inválida.') from exc

    def select(self, sparql):
        obj = self._query(sparql)
        try:
            names = obj['head']['vars']
            if not isinstance(names, list) or not all(isinstance(n, str) for n in names) or len(set(names)) != len(names):
                raise ValueError('Variáveis inválidas.')
            rows = obj['results']['bindings']
            if not isinstance(rows, list):
                raise ValueError('Linhas inválidas.')
            result = Result('SELECT')
            result.vars = [Variable(n) for n in names]
            result.bindings = []
            for row in rows:
                if not isinstance(row, dict) or set(row)-set(names):
                    raise ValueError('Binding inválido.')
                result.bindings.append({Variable(k): decode_term(v) for k,v in row.items()})
            return result
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise FusekiError('Resposta SELECT inválida.') from exc

    def ask(self, sparql):
        value = self._query(sparql).get('boolean')
        if type(value) is not bool:
            raise FusekiError('Resposta ASK inválida.')
        return value

    def update(self, sparql):
        """Uso interno explícito; não é autorização nem transação entre pedidos.

        Nunca repetir automaticamente uma escrita após erro ou timeout.
        """
        if not self.allow_update:
            raise FusekiError('Escritas desativadas neste cliente.')
        self._post('/update', sparql, 'application/sparql-update')


def decode_term(term):
    kind, value = term['type'], term['value']
    if not isinstance(value, str):
        raise ValueError('Valor RDF inválido.')
    if kind == 'uri':
        return URIRef(value)
    if kind == 'bnode':
        return BNode(value)
    if kind in ('literal', 'typed-literal'):
        lang, datatype = term.get('xml:lang'), term.get('datatype')
        if lang and datatype:
            raise ValueError('Literal com língua e datatype.')
        return Literal(value, lang=lang, datatype=URIRef(datatype) if datatype else None, normalize=False)
    raise ValueError('Tipo RDF não suportado.')
