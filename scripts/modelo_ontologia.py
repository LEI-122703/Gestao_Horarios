"""Lê o modelo mantido no Protégé e disponibiliza utilitários RDF comuns.

Este módulo nunca escreve o modelo conceptual nem declara o vocabulário.
"""
import hashlib
import re
import unicodedata
from pathlib import Path

from rdflib import Graph, Literal, Namespace, OWL, RDF, RDFS, URIRef


ROOT = Path(__file__).resolve().parents[1]
BASE = Namespace("https://example.org/ads/iscte#")
ONTOLOGY = URIRef("https://example.org/ads/iscte")
RULE = BASE["regra-capacidade-normal"]
MODEL_PATH = ROOT / "ontology/modelo.owl"
CAPACITY_QUERY = ROOT / "knowledge/consultas/capacidade.rq"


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


def load_model(path=None):
    """Lê uma cópia em memória do OWL existente, sem o criar ou alterar."""
    if path is None:
        path = MODEL_PATH
    graph = Graph().parse(Path(path).resolve().as_uri(), format="xml")
    if list(graph.objects(None, OWL.imports)):
        raise ValueError("O modelo deve ser autónomo, sem owl:imports.")
    if set(graph.subjects(RDF.type, OWL.Ontology)) != {ONTOLOGY}:
        raise ValueError("É esperado um único cabeçalho de ontologia do domínio.")
    return graph


def make(graph, cls, key, label=None, iri_prefix=None):
    """Cria um indivíduo com IRI, classe e, opcionalmente, um rótulo."""
    if (BASE[cls], RDF.type, OWL.Class) not in graph:
        raise ValueError(f"Classe {cls} não declarada no conhecimento carregado.")
    if iri_prefix is None:
        iri_prefix = cls.lower()
    uri = BASE[iri_prefix + "-" + slug(key)]
    graph.add((uri, RDF.type, OWL.NamedIndividual))
    graph.add((uri, RDF.type, BASE[cls]))
    if label:
        graph.add((uri, RDFS.label, Literal(label, lang="pt")))
    return uri
