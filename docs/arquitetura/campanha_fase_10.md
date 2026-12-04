# Reprodução das auditorias de escala

Este guia é opcional para a utilização normal. A instalação e os
cenários de apresentação estão em [Instalação](../instalacao.md) e
[Validação](../validacao.md).

## Preparar o navegador

No Python da `.venv`, instale as dependências opcionais antes de
executar uma prova de navegador:

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m playwright install chromium
```

A campanha encontra Playwright no ambiente Python. Para fornecer uma
instalação separada, defina `ADS_FASE10_PLAYWRIGHT` com o diretório que
contém a pasta `playwright`. O caminho explícito tem prioridade e
deve conter o pacote válido. `PLAYWRIGHT_BROWSERS_PATH` é opcional
para selecionar um diretório de navegadores. Sem essa variável,
Playwright usa a sua localização habitual. `ADS_FASE10_JAVA` permite
selecionar o executável Java.

## Auditorias separadas

As auditorias dos requisitos usam a base histórica em 3030 apenas
como referência. Inicie o destino num TDB2 **novo e vazio**, na porta
3031, com o nome `ads-test-6b`. Use o procedimento de Fuseki do
[manual](../instalacao.md), alterando o nome e o diretório TDB2. Para a
comparação e para o pedido use armazenamentos distintos.

```powershell
# Provas de leitura em 3030, com a referência histórica já preparada
.\.venv\Scripts\python.exe -m scripts.verificar_fase_4 --fuseki
.\.venv\Scripts\python.exe -m scripts.verificar_fase_5

# R5, num destino TDB2 novo
.\.venv\Scripts\python.exe -m scripts.verificar_fase_7 --ambito s1 --evidencias pasta-comparacao

# R7, noutro destino TDB2 novo
.\.venv\Scripts\python.exe -m scripts.verificar_fase_8 --ambito s1 --evidencias pasta-pedido
```

Use uma pasta de evidências ainda inexistente em cada execução. O
pedido aceita `--ambito s2` para uma prova menor. Verifique a
conclusão e preserve o armazenamento de cada ensaio. Uma falha de
confirmação requer inspeção antes de qualquer nova escrita.

## Campanha histórica integral

`scripts/executar_fase_10.ps1` orquestra as 11 etapas da auditoria
histórica. `-Ensaio` verifica o orquestrador em TDB2 descartáveis.
`-Preflight` testa a referência, o ambiente, o espaço, as portas e
o navegador. O modo integral executa as etapas em série e regista
manifesto, resultados e ZIP, mantendo os artefactos volumosos locais.

A execução histórica utiliza o estado de partida fixado pelo executor
em `e99cf14`, com as alterações preparatórias da campanha da Fase 10.
O preflight da campanha recusa a referência de encerramento e as
revisões posteriores. Use as auditorias separadas para repetir
provas específicas e o comando de regressão da
[validação](../validacao.md) para a revisão corrente.
