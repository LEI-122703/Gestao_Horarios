"""Política de autorização pura (Fase 5A). Não autentica nem executa operações."""
from dataclasses import dataclass
from enum import Enum

class Perfil(str, Enum):
    UTILIZADOR = 'utilizador'
    RESPONSAVEL = 'responsavel_horarios'
    ADMIN = 'administrador'

class Acao(str, Enum):
    CONSULTAR = 'consultar'
    PROPOR = 'propor_variante'
    EDITAR = 'editar_variante'
    SUBMETER = 'submeter_pedido'
    CANCELAR = 'cancelar_pedido'
    CONFIGURAR = 'configurar_regras'
    AVALIAR = 'publicar_avaliacao'
    ATRIBUIR = 'atribuir_docente'
    DECIDIR = 'decidir_pedido'
    APLICAR = 'aplicar_pedido'
    SUBMETER_VARIANTE = 'submeter_variante'
    PUBLICAR = 'publicar_versao'
    CONTAS = 'gerir_contas'

@dataclass(frozen=True)
class Principal:
    pessoa: str
    perfis: frozenset[Perfil]
    ativo: bool = True

@dataclass(frozen=True)
class Recurso:
    # Metadados resolvidos pelo serviço, nunca pelo formulário do cliente.
    autor: str
    estado: str
    historico: bool = False

COMUNS = frozenset({Acao.CONSULTAR, Acao.PROPOR, Acao.EDITAR, Acao.SUBMETER_VARIANTE, Acao.SUBMETER, Acao.CANCELAR})
GESTAO = frozenset({Acao.CONFIGURAR, Acao.AVALIAR, Acao.ATRIBUIR, Acao.DECIDIR, Acao.APLICAR, Acao.PUBLICAR})

def permitido(principal, acao, recurso=None):
    """Decisão conservadora; principal deve vir de autenticação futura.

    Estados aqui são estados operacionais normalizados pelo serviço.
    Não substitui validações RDF, transações ou verificação de âmbito.
    """
    if not isinstance(principal, Principal) or principal.ativo is not True:
        return False
    if not isinstance(principal.pessoa, str) or not principal.pessoa.strip():
        return False
    if not isinstance(principal.perfis, frozenset) or not principal.perfis or any(not isinstance(p, Perfil) for p in principal.perfis):
        return False
    if not isinstance(acao, Acao):
        return False
    if acao == Acao.CONTAS:
        return Perfil.ADMIN in principal.perfis
    comum = bool(principal.perfis & {Perfil.UTILIZADOR, Perfil.RESPONSAVEL})
    gestor = Perfil.RESPONSAVEL in principal.perfis
    if acao in COMUNS and not comum or acao in GESTAO and not gestor:
        return False
    if acao in {Acao.EDITAR, Acao.SUBMETER_VARIANTE, Acao.ATRIBUIR, Acao.PUBLICAR, Acao.CANCELAR, Acao.DECIDIR, Acao.APLICAR}:
        if not isinstance(recurso, Recurso) or recurso.historico is not False:
            return False
        if acao in {Acao.EDITAR, Acao.SUBMETER_VARIANTE}:
            return recurso.estado == 'rascunho' and recurso.autor == principal.pessoa
        if acao == Acao.CANCELAR:
            return recurso.estado == 'pendente' and recurso.autor == principal.pessoa
        if acao == Acao.ATRIBUIR:
            return recurso.estado == 'rascunho'
        if acao == Acao.PUBLICAR:
            return recurso.estado == 'proposta'
        if acao == Acao.DECIDIR:
            return recurso.estado in ('pendente','em-analise')
        return recurso.estado == 'aprovado'
    return acao in COMUNS or acao in GESTAO
