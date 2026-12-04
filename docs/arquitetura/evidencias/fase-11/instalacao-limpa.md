# Fase 11 — Instalação limpa no mesmo computador

A validação usou uma cópia local nova de `208bd92b72d876297e685eb654c9f3e8c2e8eb59`
extraída do Git, em Windows. A cópia recebeu um ambiente virtual novo
e uma instalação própria de Playwright e Chromium. A exportação, a
base operacional e as contas de ensaio foram criadas para esta execução.
A experiência reutilizou as instalações locais de Java e Fuseki.

## Ambiente e dados

- Python **3.14.3**, RDFLib **7.6.0**, Flask **3.1.3** e Jinja2 **3.1.6**.
- Java **21**, Apache Jena Fuseki **6.3.0**, Playwright **1.65.3** e
  Chromium **159.0.8154.6**.
- Exportação gerada com `--docentes data/scraped/docentes_uc_parcial.csv`.
  Contagens lidas do RDF/XML: **636 365 triplos**, **26 019 aulas**,
  **26 019 ocorrências**, **467 docentes** e **2 421 atividades docentes**.
  O validador específico de docentes devolveu zero diagnósticos.
- Os CSV, o calendário e o modelo conceptual permaneceram iguais em Git
  na cópia limpa. O modelo conceptual no repositório de trabalho também
  manteve a sua impressão digital. A exportação populada gerada ficou
  fora do arquivo de revisão.

## Operações demonstradas

- **R2** — Pesquisa, horários paginados e consulta do detalhe. Edição
  de rascunho autorizada, recusa por ETag desatualizado, configuração
  das revisões de 180 e 240 minutos e consulta de uma avaliação publicada.
- **R5** — Duas propostas de autores sintéticos, duas avaliações
  publicadas e relatório persistido com política e cobertura. O
  cenário s2 obteve **24,242424%** de cobertura comum (8 de 33
  ocorrências), com o critério demonstrativo de sobrelotação.
- **R7** — Submissão, análise, aprovação e aplicação de um pedido.
  A comparação verificou **uma ocorrência alterada e 32 iguais**.
  Após reabrir o mesmo TDB2, o pedido manteve o estado **Aplicado**,
  quatro eventos e a ligação à versão resultante. As duas impressões
  digitais de avaliação e o estado local das tarefas mantiveram-se.

O ensaio s2 usou a infraestrutura de navegador versionada na Fase 10
para iniciar a interface e um trabalhador independente. A reabertura
do TDB2 fez as verificações em leitura. O cenário correu num Fuseki
operacional próprio em 3031. O Fuseki histórico em 3030 ficou separado.

## Tempos observados

- Cópia Git e criação do ambiente virtual: **16,58 s**.
- Instalação das dependências normais: **17,21 s**.
- Instalação da infraestrutura opcional do Chromium: **224,47 s**.
- Geração da exportação RDF/XML com dados docentes: **198,41 s**.
- Validação específica de docentes: **50,65 s**.
- Arranque do servidor de teste, cenário s2 e verificação antes do
  reinício: **118,33 s**. Reabertura e confirmação: **12,68 s**.

Os tempos são medições locais. A Fase 11 verificou a instalação e uma
demonstração curta com **21 capturas**. A regressão de 540 testes, a
auditoria s1 e as 28 capturas referem-se à
[Fase 10](../fase-10/execucao-local.md).

## Capturas selecionadas

[Edição de rascunho](capturas/edicao.png) ·
[Violação e avaliação](capturas/violacoes.png) ·
[Comparação de qualidade](capturas/qualidade.png) ·
[Pedido aplicado](capturas/pedido-aplicado.png)

## Evidências estruturadas selecionadas

[Contagens da exportação](contagens-exportacao.json) · [Dependências](dependencias.json) ·
[Demonstração s2](demonstracao-s2.json) · [Persistência](persistencia-s2.json) ·
[Verificação de ligações](verificacao-ligacoes.json) · [Diagramas](validacao-diagramas.json) ·
[Revisão independente](revisao-independente.md).
