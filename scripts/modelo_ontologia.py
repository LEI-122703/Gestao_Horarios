"""Carrega o conhecimento declarativo e disponibiliza utilitários RDF comuns.

As classes, propriedades, axiomas e regras são definidos em knowledge/, não
neste módulo. Os identificadores existentes são conservados.
"""
import hashlib
import re
import unicodedata
from pathlib import Path

from rdflib import BNode, Graph, Literal, Namespace, OWL, RDF, RDFS, URIRef


ROOT = Path(__file__).resolve().parents[1]
BASE = Namespace("https://example.org/ads/iscte#")
ONTOLOGY = URIRef("https://example.org/ads/iscte")
RULE = BASE["regra-capacidade-normal"]
ONTOLOGY_FILES = ("ads_teste.owl", "ads_completo.owl")
KNOWLEDGE_DIR = ROOT / "knowledge"
KNOWLEDGE_FILES = ("modelo.ttl", "regras_consultas.ttl")
CAPACITY_QUERY = KNOWLEDGE_DIR / "consultas/capacidade.rq"
SWRL = Namespace("http://www.w3.org/2003/11/swrl#")
SWRLB = Namespace("http://www.w3.org/2003/11/swrlb#")
SQWRL = Namespace("http://sqwrl.stanford.edu/ontologies/built-ins/3.4/sqwrl.owl#")
SWRL_RULE = BASE["regra-aula-sobrelotada"]
SQWRL_QUERY = BASE["consulta-aulas-sobrelotadas"]


def slug(value):
    """Prepara nomes para usar em IRIs: retira acentos e troca espaços por hífen."""
    cleaned = unicodedata.normalize("NFKD", str(value))
    without_accents = ""
    for character in cleaned:
        if not unicodedata.combining(character):
            without_accents += character

    # Mantém letras, algarismos, hífen e underscore; substitui o resto por hífen.
    result = re.sub(r"[^a-zA-Z0-9_-]+", "-", without_accents)
    result = result.strip("-").lower()
    if not result:
        return "sem-valor"
    return result


def stable_id(*parts):
    """Produz o mesmo identificador sempre que recebe os mesmos dados."""
    normalized_parts = []
    for part in parts:
        normalized = str(part or "").strip().casefold()
        normalized_parts.append(normalized)

    value = "|".join(normalized_parts)
    # SHA-256 calcula uma assinatura dos dados; os primeiros 24 caracteres
    # são usados no IRI. Não se está a cifrar informação.
    encoded_value = value.encode("utf-8")
    signature = hashlib.sha256(encoded_value).hexdigest()
    return signature[:24]


def load_knowledge(directory=None):
    """Lê as fontes locais de conhecimento, sem consultar os CSV nem a rede."""
    if directory is None:
        directory = KNOWLEDGE_DIR
    graph = Graph()
    for filename in KNOWLEDGE_FILES:
        graph.parse(Path(directory) / filename, format="turtle")
    if list(graph.objects(None, OWL.imports)):
        raise ValueError("As fontes devem ser autónomas, sem owl:imports.")
    if set(graph.subjects(RDF.type, OWL.Ontology)) != {ONTOLOGY}:
        raise ValueError("É esperado um único cabeçalho de ontologia do domínio.")
    return graph


def declare(graph):
    """Entrada de compatibilidade: copia o conhecimento declarativo para o grafo."""
    knowledge = load_knowledge()
    for prefix, namespace in knowledge.namespaces():
        graph.bind(prefix, namespace)
    for triple in knowledge:
        graph.add(triple)
    return graph


def make(graph, cls, key, label=None):
    """Cria um indivíduo com IRI, classe e, opcionalmente, um rótulo."""
    if (BASE[cls], RDF.type, OWL.Class) not in graph:
        raise ValueError(f"Classe {cls} não declarada no conhecimento carregado.")
    uri = BASE[cls.lower() + "-" + slug(key)]
    graph.add((uri, RDF.type, OWL.NamedIndividual))
    graph.add((uri, RDF.type, BASE[cls]))
    if label:
        graph.add((uri, RDFS.label, Literal(label, lang="pt")))
    return uri


def schema_graph(graph):
    """Extrai o conhecimento, incluindo listas RDF de restrições, regras e consultas.

    Os indivíduos provenientes dos CSV/cenários ficam fora desta comparação.
    Os nomes dos nós anónimos podem mudar na serialização; comparar por isomorfismo.
    """
    subjects = set()
    for subject in load_knowledge().subjects():
        if isinstance(subject, URIRef):
            subjects.add(subject)
    for type_ in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty,
                  OWL.AnnotationProperty, OWL.Restriction, SWRL.Imp, SWRL.Variable):
        for subject in graph.subjects(RDF.type, type_):
            subjects.add(subject)
    result = Graph()
    pending = list(subjects)
    visited = set()
    while pending:
        subject = pending.pop()
        if subject in visited:
            continue
        visited.add(subject)
        for triple in graph.triples((subject, None, None)):
            result.add(triple)
            if isinstance(triple[2], BNode):
                pending.append(triple[2])
    return result
