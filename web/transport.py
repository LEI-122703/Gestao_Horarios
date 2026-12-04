"""Transportes do modo operacional. A origem histórica tem um cliente próprio."""
from contextlib import contextmanager
from io import TextIOWrapper
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request

import rdflib
from rdflib.plugins.parsers.ntriples import W3CNTriplesParser

from scripts.cliente_fuseki import FusekiClient, FusekiError
from scripts.publicar_avaliacoes_fuseki import fingerprint, graph_iri

DATASET = re.compile(r'ads-operacional(?:-[a-z0-9]{1,32})?\Z')
STAGE = re.compile(r'urn:ads:6f:preparacao:[0-9a-f]{32}\Z')


class OperationalStore(FusekiClient):
    def __init__(self, dataset, *, timeout=600):
        if not isinstance(dataset, str) or not DATASET.fullmatch(dataset):
            raise ValueError('Nome inválido do dataset operacional.')
        super().__init__(timeout=timeout, allow_update=True)
        self._endpoint = 'http://127.0.0.1:3031/' + dataset

    @contextmanager
    def _send(self, path, *, data=None, method='POST', headers=None):
        request = Request(self._endpoint + path, data=data, method=method, headers=headers or {})
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                yield response
        except (URLError, OSError) as exc:
            raise FusekiError('Comunicação com o Fuseki operacional indisponível.') from exc

    def _post(self, path, text, content_type, accept=None):
        if path not in ('/query', '/update') or (path == '/update' and not self.allow_update):
            raise FusekiError('Transporte operacional não autorizado.')
        headers = {'Content-Type': content_type}
        if accept:
            headers['Accept'] = accept
        with self._send(path, data=text.encode('utf-8'), headers=headers) as response:
            return response.read()

    def construct_triples(self, query):
        class Sink:
            def __init__(self):
                self.rows = set()

            def triple(self, subject, predicate, obj):
                self.rows.add((subject, predicate, obj))

        if not query.startswith('CONSTRUCT '):
            raise ValueError('CONSTRUCT interno inválido.')
        sink = Sink()
        old = rdflib.NORMALIZE_LITERALS
        try:
            rdflib.NORMALIZE_LITERALS = False
            with self._send('/query', data=query.encode('utf-8'), headers={
                'Content-Type': 'application/sparql-query', 'Accept': 'application/n-triples',
            }) as response:
                self._require_nt(response)
                W3CNTriplesParser(sink).parse(TextIOWrapper(response, encoding='utf-8'))
        finally:
            rdflib.NORMALIZE_LITERALS = old
        return sink.rows

    @staticmethod
    def _require_nt(response):
        if response.headers.get_content_type() != 'application/n-triples':
            raise FusekiError('O servidor não devolveu N-Triples.')

    def _upload(self, suffix, path):
        if not self.allow_update:
            raise FusekiError('Escrita desativada.')
        path = Path(path)
        with path.open('rb') as body, self._send('/data?' + suffix, data=body, headers={
            'Content-Type': 'application/n-triples', 'Content-Length': str(path.stat().st_size),
        }) as response:
            response.read()

    def _fingerprint(self, graph):
        suffix = urlencode({'graph': str(graph)})
        with TemporaryDirectory(prefix='ads-operacional-') as tmp:
            path = Path(tmp) / 'grafo.nt'
            with self._send('/data?' + suffix, method='GET',
                            headers={'Accept': 'application/n-triples'}) as response, path.open('wb') as out:
                self._require_nt(response)
                while chunk := response.read(1024 * 1024):
                    out.write(chunk)
            return fingerprint(path)

    def upload(self, graph, path):
        self._upload(urlencode({'graph': str(graph_iri(graph))}), path)

    def fingerprint(self, graph):
        return self._fingerprint(graph_iri(graph))

    def stage_upload(self, graph, path):
        if not STAGE.fullmatch(str(graph)):
            raise ValueError('Grafo de preparação inválido.')
        self._upload(urlencode({'graph': str(graph)}), path)

    def stage_fingerprint(self, graph):
        if not STAGE.fullmatch(str(graph)):
            raise ValueError('Grafo de preparação inválido.')
        return self._fingerprint(graph)

    def seed_empty(self, path):
        if self.ask('ASK { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }'):
            raise ValueError('Dataset operacional não vazio. Nenhum carregamento efetuado.')
        self._upload('default', path)
