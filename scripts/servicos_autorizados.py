"""Fronteira de aplicação para consultas autenticadas; não recebe Principal do cliente."""
if __package__:
    from .permissoes import Acao
    from .servicos_consulta import consultar, contar_aulas, contar_catalogo, detalhes, primeira_data
    from .servicos_atualizacao import Atualizacoes
    from .servicos_avaliacoes import Avaliacoes
    from .servicos_variantes import Variantes
    from .servicos_diferencas import Diferencas
    from .servicos_ciclo_versoes import CicloVersoes
else:
    from permissoes import Acao
    from servicos_consulta import consultar, contar_aulas, contar_catalogo, detalhes, primeira_data
    from servicos_atualizacao import Atualizacoes
    from servicos_avaliacoes import Avaliacoes
    from servicos_variantes import Variantes
    from servicos_diferencas import Diferencas
    from servicos_ciclo_versoes import CicloVersoes

class ServicosAutorizados:
    def __init__(self,contas,source,*,avaliacoes_root=None,catalogo=None,politicas_root=None):
        # Ambos são dependências de confiança construídas no servidor.
        self.contas=contas
        self.source=source
        self._variantes=Variantes(contas,source)
        self._diferencas=Diferencas(contas,source)
        self._ciclo=CicloVersoes(contas,source)
        self._atualizacoes=Atualizacoes(contas,source)
        self._avaliacoes=Avaliacoes(contas,source,root=avaliacoes_root,catalog=catalogo)
        self._quality_roots=(avaliacoes_root,politicas_root)
        self._qualidade=None
        self._pedidos=None
        self._catalogo_pedidos=catalogo

    def consultar(self,token,kind,*,filtros=None,pagina=1,limite=50,total=False,detalhes_limiar=None):
        self.contas.exigir(token,Acao.CONSULTAR)
        return consultar(self.source,kind,filtros=filtros,pagina=pagina,limite=limite,total=total,
                         detalhes_limiar=detalhes_limiar)

    def estado_edicao(self,token,versao,aula):
        return self._atualizacoes.estado(token,versao,aula)

    def primeira_data(self, token, versao, *, filtros=None):
        self.contas.exigir(token, Acao.CONSULTAR)
        return primeira_data(self.source, versao, filtros=filtros)

    def metricas_catalogo(self, token, versao=None):
        self.contas.exigir(token, Acao.CONSULTAR)
        return contar_catalogo(self.source, versao)

    def contar_aulas(self, token, filtros):
        self.contas.exigir(token, Acao.CONSULTAR)
        return contar_aulas(self.source, filtros)

    def detalhes(self, token, kind, ids):
        self.contas.exigir(token, Acao.CONSULTAR)
        return detalhes(self.source, kind, ids)

    def atualizar_aula(self,token,versao,aula,*,etag,alteracoes):
        return self._atualizacoes.atualizar(token,versao,aula,etag=etag,alteracoes=alteracoes)

    def configuracoes(self,token,*,pagina=1,limite=50):
        return self._avaliacoes.configuracoes(token,pagina=pagina,limite=limite)

    def registar_configuracao(self,token,config,*,anterior_sha256):
        return self._avaliacoes.registar_configuracao(token,config,anterior_sha256=anterior_sha256)

    def historico_avaliacoes(self,token,*,pagina=1,limite=50,versao=None,pesquisa=None):
        return self._avaliacoes.historico_avaliacoes(token,pagina=pagina,limite=limite,versao=versao,pesquisa=pesquisa)

    def resultados_avaliacao(self,token,execucao):
        return self._avaliacoes.resultados_avaliacao(token,execucao)

    def violacoes_avaliacao(self,token,execucao,*,pagina=1,limite=50,aula=None,regra=None):
        return self._avaliacoes.violacoes_avaliacao(token,execucao,pagina=pagina,limite=limite,aula=aula,regra=regra)

    def avaliar_publicar(self,token,versao,*,revisao):
        return self._avaliacoes.avaliar_publicar(token,versao,revisao=revisao)

    def avaliacao_reutilizavel(self,token,versao,*,revisao):
        return self._avaliacoes.avaliacao_reutilizavel(token,versao,revisao=revisao)

    def criar_variante(self,token,origem,*,nome):
        return self._variantes.criar(token,origem,nome=nome)

    def comparar_variantes(self,token,esquerda,direita,*,pagina=1,limite=50):
        return self._diferencas.comparar(token,esquerda,direita,pagina=pagina,limite=limite)

    def capturar_comparacao(self, token, esquerda, direita):
        return self._diferencas.capturar(token, esquerda, direita)

    def estado_variante(self,token,versao):
        return self._ciclo.estado(token,versao)

    def submeter_variante(self,token,versao,*,etag):
        return self._ciclo.submeter(token,versao,etag=etag)

    def publicar_versao(self,token,versao,*,etag):
        return self._ciclo.publicar(token,versao,etag=etag)

    def _quality(self):
        # Import tardio para não introduzir ciclos nos serviços anteriores.
        if self._qualidade is None:
            if not __package__:
                raise RuntimeError("Os serviços de qualidade devem ser importados pelo pacote scripts.")
            from .servicos_qualidade import Qualidade
            a,p=self._quality_roots
            self._qualidade=Qualidade(self.contas,self.source,avaliacoes_root=a,politicas_root=p)
        return self._qualidade

    def politicas_qualidade(self,token,*,pagina=1,limite=50):
        return self._quality().politicas(token,pagina=pagina,limite=limite)

    def registar_politica_qualidade(self,token,config,*,revisao_esperada,anterior_sha256):
        return self._quality().registar_politica(token,config,revisao_esperada=revisao_esperada,anterior_sha256=anterior_sha256)

    def indicadores_qualidade(self,token,execucao):
        return self._quality().indicadores(token,execucao)

    def comparar_qualidade(self,token,execucoes,*,revisao):
        return self._quality().comparar(token,execucoes,revisao=revisao)

    def historico_qualidade(self,token,*,pagina=1,limite=50):
        return self._quality().historico(token,pagina=pagina,limite=limite)

    def relatorio_qualidade(self,token,ident):
        return self._quality().relatorio(token,ident)

    def _requests(self):
        if self._pedidos is None:
            if not __package__: raise RuntimeError("Importar serviços pelo pacote scripts.")
            from .servicos_decisao_pedidos import DecisaoPedidos
            self._pedidos=DecisaoPedidos(self.contas,self.source,catalog=self._catalogo_pedidos)
        return self._pedidos

    def submeter_pedido(self,token,versao,aula,*,motivo,sala_pretendida=None):
        return self._requests().submeter(token,versao,aula,motivo=motivo,sala_pretendida=sala_pretendida)

    def consultar_pedido(self,token,pedido):
        return self._requests().obter(token,pedido)

    def listar_pedidos(self,token,*,estado=None,meus=False,pagina=1,limite=50):
        return self._requests().listar(token,estado=estado,meus=meus,pagina=pagina,limite=limite)

    def contar_pedidos(self, token):
        return self._requests().contar(token)

    def cancelar_pedido(self,token,pedido,*,etag,motivo):
        return self._requests().cancelar(token,pedido,etag=etag,motivo=motivo)

    def analisar_pedido(self,token,pedido,*,etag):
        return self._requests().analisar(token,pedido,etag=etag)

    def decidir_pedido(self,token,pedido,*,etag,aprovar,sala=None,motivo):
        return self._requests().decidir(token,pedido,etag=etag,aprovar=aprovar,sala=sala,motivo=motivo)

    def aplicar_pedido(self,token,pedido,*,etag):
        return self._requests().aplicar(token,pedido,etag=etag)

    def analises_pedido(self,token,pedido):
        return self._requests().analises(token,pedido)
