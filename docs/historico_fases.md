# Histórico técnico e comandos de reprodução

Os resultados abaixo referem-se à fase que os produziu. O estado atual, a
instalação e a utilização estão no [README](../README.md). O antigo README
integral fica disponível no Git com `git show 208bd92:README.md`.

## Fases 0 a 2 — Dados e ontologia

- **F0** — Referência de partida e [âmbito](requisitos/ambito.md).
- **F1** — O modelo OWL mantido no Protégé tornou-se a fonte conceptual.
  A composição anterior a partir de Turtle foi retirada. O importador lê o
  RDF/XML, mantém os axiomas e declara apenas indivíduos de classes do modelo.
  A ocorrência permanente, as versões, as revisões e o ciclo dos pedidos
  foram verificados separadamente. Consulte a [auditoria](arquitetura/auditoria_ontologia.md),
  a [identidade e temporalidade](arquitetura/identidade_e_temporalidade.md) e a
  [validação final](arquitetura/validacao_final_ontologia.md).
- **F2** — A integração docente preservou o CSV e distinguiu atividades,
  correspondências e atribuições. A referência contém 712 correspondências
  confirmadas, 425 ambíguas e 1 284 sem correspondência.
  O calendário usa o hash canónico do CSV após conversão exclusiva de CRLF
  para LF. A proveniência conserva o hash dos bytes efetivamente lidos.
  Veja a [integração](arquitetura/integracao_dados.md), a
  [qualidade docente](../reports/docentes_qualidade_correspondencias.md)
  e a [qualidade de horários e salas](../reports/qualidade_dados.md).

### Comandos locais que continuam disponíveis

Execute os exemplos com o Python do projeto, na respetiva raiz. Os cenários
geram cópias ou relatórios locais. Para uma instalação nova use primeiro o
[procedimento atual](arquitetura/arranque_operacional.md).

```powershell
python -m scripts.gerar_ontologia --docentes data/scraped/docentes_uc_parcial.csv
python -m scripts.analisar_docentes
python -m scripts.validar_capacidade
python -m scripts.validar_integridade_docentes
python -m scripts.validar_integridade_versoes
python -m scripts.validar_integridade_avaliacoes
python -m scripts.validar_integridade_pedidos
python -m scripts.consultar_dados docentes --limite 5
```

`--amostra 100` controla apenas o relatório da amostra e `--so-cenarios`
gera apenas o resultado dos cenários iniciais. Os relatórios CSV derivados
ficam em `reports/generated/`. A consulta de aulas exige `--versao`.
O scraper pode ser executado separadamente com `lxml` se houver uma nova
recolha autorizada. A instalação e os comandos acima usam os CSV fornecidos.

Para inspecionar no Protégé, abra `modelo.owl` e a exportação `horarios.owl`
separadamente, pois partilham o IRI. `python -m scripts.preparar_validacao_ontologia`
cria a cópia lógica para HermiT. As opções `--cenarios-swrl`,
`--cenarios-versoes`, `--cenarios-avaliacoes`, `--cenarios-pedidos` e
`--cenario-integrado` geram as cópias específicas. A consulta
`ConsultarAulasSobrelotadas` corre no SQWRLTab após o cenário validado com
Drools. O HermiT percorre os axiomas OWL da cópia lógica. Veja o
[registo de SWRL e SQWRL](arquitetura/evidencias/fase-1f/swrl-sqwrl.txt).

## Fases 3 a 5 — Armazenamento, avaliações e serviços

- **F3** — Fuseki/TDB2, consultas equivalentes e persistência após
  reinício. O ensaio 3D depende de uma base de teste com as pré-condições
  da sua fase. Consulte [base de dados RDF](arquitetura/base_dados_rdf.md)
  para `verificar_consultas_fuseki` e as duas etapas
  `validar_persistencia_fuseki --preparar` / `--confirmar`.
- **F4** — Nove regras e avaliações versionadas, com duas publicações R02
  no histórico. Consulte [motor](arquitetura/motor_regras.md) e
  [publicação, verificação e diagnóstico](arquitetura/avaliacoes_versionadas.md).
  Os comandos `python -m scripts.publicar_avaliacoes_fuseki listar` e
  `python -m scripts.publicar_avaliacoes_fuseki diagnosticar` consultam o registo.
- **F5** — Serviços autenticados, consultas, edição condicionada e
  autorização contextual. `python -m scripts.verificar_fase_5` verifica
  o ambiente histórico preparado com as duas avaliações.
  Consulte [serviços e permissões](arquitetura/servicos_e_permissoes.md).

## Fases 6 a 9 — Operações e interface

- **F6** — Criação de versões, diferenças, transições e preparação à escala.
  A prova `python -m scripts.verificar_fase_6 --ambito s1 --ciclo` usa a
  referência histórica e um TDB2 isolado e vazio. Consulte
  [gestão de versões](arquitetura/gestao_operacional_versoes.md).
- **F7** — `python -m scripts.verificar_fase_7 --ambito s1` reproduz duas
  propostas e uma comparação demonstrativa em TDB2 isolado e vazio.
  Consulte [comparação da qualidade](arquitetura/comparacao_qualidade.md).
- **F8** — `python -m scripts.verificar_fase_8` mantém o cenário s2 por
  omissão. A Fase 10 também usou `--ambito s1` num dataset dedicado.
  Consulte [gestão de pedidos](arquitetura/gestao_operacional_pedidos.md).
- **F9** — Interface em leitura e modo operacional, pesquisa e calendário,
  tarefas, comparação e pedidos. Consulte a
  [evolução da interface](arquitetura/interface_web.md) e a
  [revisão independente](arquitetura/evidencias/fase-9/revisao-independente.txt).

As provas de escrita F6–F8 usam o destino isolado `/ads-test-6b` em 3031.
Os documentos de cada fase descrevem a infraestrutura e as guardas. A
instalação normal usa um dataset operacional com outro nome.

## Fases 10 e 11 — Auditoria e entrega

- **F10** — Auditoria de 540 testes e 11 etapas. O executor preserva a
  referência de partida da campanha. Consulte a
  [campanha](arquitetura/campanha_fase_10.md) e os
  [resultados](arquitetura/evidencias/fase-10/execucao-local.md).
- **F11** — Consolidação da documentação, dos diagramas e da reprodução
  a partir de uma cópia nova. Consulte a
  [evidência de instalação](arquitetura/evidencias/fase-11/instalacao-limpa.md)
  e a [revisão independente](arquitetura/evidencias/fase-11/revisao-independente.md).
  A documentação foi publicada em `2962444`; as
  [ações do grupo](gestao/processo.md#antes-da-entrega) permanecem por confirmar.
