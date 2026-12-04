"""Composição e preparação explícita de um ambiente operacional isolado."""
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from rdflib import Graph, RDF, URIRef

from scripts.autenticacao import DEFAULT_DB, Contas
from scripts.modelo_ontologia import BASE as ADS, ROOT
from .jobs import worker_lock
from .transport import OperationalStore

MARKER = URIRef('urn:ads:web:origem-9b')
SOURCE = URIRef('urn:ads:web:fonte:exportacao-historica-2022-2023')
PARTITIONS = {
    key: (ADS[f'versaohorario-csv-iscte-2022-2023-{key}-original'], count)
    for key, count in (('s1', 25849), ('s2', 33), ('indeterminado', 137))
}
S2 = PARTITIONS['s2'][0]
SCOPES = {'s1': ('s1',), 's2': ('s2',), 'completo': tuple(PARTITIONS)}
SCOPE_LABELS = {'s1': '1.º semestre', 's2': '2.º semestre', 'completo': 'Três âmbitos'}


def scope_marker(scope):
    return URIRef('urn:ads:web:ambito:' + scope)


@dataclass(frozen=True)
class Environment:
    dataset: str
    directory: Path

    @classmethod
    def local(cls, dataset):
        OperationalStore(dataset)  # valida o nome antes de o usar como segmento local
        return cls(dataset, DEFAULT_DB.parent / 'operacional' / dataset)

    def source(self):
        return OperationalStore(self.dataset)

    def contas(self):
        return Contas(self.directory / 'contas.sqlite3')

    @property
    def marker(self):
        return URIRef('urn:ads:web:dataset:' + self.dataset)

    def ready(self, source):
        rows = list(source.select(f'SELECT DISTINCT ?ambito WHERE {{ {self.marker.n3()} {MARKER.n3()} ?ambito }} LIMIT 2'))
        if len(rows) == 1:
            value = rows[0].ambito
            if value == S2:
                return 's2'
            for scope in SCOPES:
                if value == scope_marker(scope) and source.ask(
                    f'ASK {{ {self.marker.n3()} <urn:ads:web:proveniencia> {SOURCE.n3()} }}'
                ):
                    return scope
        raise ValueError('Inicialize explicitamente um dataset operacional vazio e com origem reconhecida.')


def related(graph, node, forward, reverse):
    return set(graph.objects(node, forward)) | set(graph.subjects(reverse, node))


def subset(graph, scope='s2'):
    """Valida as partições pedidas e conserva os catálogos da exportação."""
    links, occurrences, schedules, versions = set(), set(), set(), set()
    for key in SCOPES[scope]:
        version, count = PARTITIONS[key]
        members = related(graph, version, ADS.incluiAulaNaVersao, ADS.pertenceAVersao)
        owners = related(graph, version, ADS.versaoDe, ADS.temVersao)
        if (len(members) != count or len(owners) != 1 or links & members or schedules & owners
                or set(graph.objects(version, ADS.tipoVersao)) != {ADS['tipo-original-importada']}
                or set(graph.objects(version, ADS.estadoVersao)) != {ADS['estado-arquivada']}
                or related(graph, version, ADS.derivaDeVersao, ADS.originaVersao)
                or (version, RDF.type, ADS.VersaoHorario) not in graph):
            raise ValueError(f'Partição histórica {key} incoerente.')
        for lesson in members:
            identity = related(graph, lesson, ADS.representaOcorrencia, ADS.temRepresentacao)
            if (len(identity) != 1 or identity & occurrences or
                    related(graph, lesson, ADS.pertenceAVersao, ADS.incluiAulaNaVersao) != {version} or
                    related(graph, lesson, ADS.pertenceAHorario, ADS.incluiAula) != owners or
                    (lesson, RDF.type, ADS.Aula) not in graph or
                    any(not isinstance(node, URIRef) or (node, RDF.type, ADS.OcorrenciaAula) not in graph for node in identity)):
                raise ValueError(f'Identidades de {key} incoerentes.')
            occurrences.update(identity)
        links.update(members)
        schedules.update(owners)
        versions.add(version)
    ignored = {
        subject for cls, kept in ((ADS.Aula, links), (ADS.OcorrenciaAula, occurrences),
                                   (ADS.VersaoHorario, versions), (ADS.Horario, schedules),
                                   (ADS.HorarioImportacaoIndeterminada, schedules))
        for subject in graph.subjects(RDF.type, cls) if subject not in kept
    }
    ignored.update(
        node for cls in (ADS.ResultadoValidacao, ADS.ExecucaoAvaliacao, ADS.AvaliacaoQualidade,
                         ADS.PedidoAlteracao, ADS.PedidoMudancaSala, ADS.AnalisePedido, ADS.EventoPedido,
                         ADS.AlternativaSala, ADS.ConfiguracaoAvaliacao, ADS.ConfiguracaoRegra,
                         ADS.PesoCriterio, ADS.RevisaoDadosReferencia)
        for node in graph.subjects(RDF.type, cls)
    )
    ignored.update(node for node, lesson in graph.subject_objects(ADS.violacaoDaAula) if lesson in ignored)
    for node in ignored:
        graph.remove((node, None, None))
        graph.remove((None, None, node))
    return graph


def initialize(environment, scope='s2'):
    """Carregamento explícito, sem rede para o histórico nem substituição de dados."""
    environment.directory.mkdir(parents=True, exist_ok=True)
    source = environment.source()
    with worker_lock(environment.directory / 'operacao.lock'), TemporaryDirectory() as temporary:
        if source.ask('ASK { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }'):
            raise ValueError('Dataset operacional não vazio. Nenhum carregamento efetuado.')
        graph = subset(Graph().parse(ROOT / 'ontology/horarios.owl', format='xml'), scope)
        graph.add((environment.marker, MARKER, scope_marker(scope)))
        graph.add((environment.marker, URIRef('urn:ads:web:proveniencia'), SOURCE))
        path = Path(temporary) / 'semestre.nt'
        graph.serialize(destination=path, format='nt', encoding='utf-8')
        source.seed_empty(path)
        environment.ready(source)
        return len(graph)
