# Fase 1D — Regras, violações e critérios de qualidade

## Contexto e diagnóstico

A base limpa em `goncalo` era `d64e787`, publicada no GitHub. `main`
estava em `9ee75f9`. A ontologia tinha 697 triplos, 26 classes nomeadas,
67 propriedades de objeto, 36 de dados, 31 restrições, 30 pares inversos,
uma regra SWRL e uma consulta SQWRL. A importação tinha 590 553 triplos.

A Fase 1C já distinguia horários, versões, ocorrências permanentes e
representações por versão. `Regra`, `Violacao`, `ViolacaoCapacidade`,
`CriterioQualidade` e `AvaliacaoQualidade` permitiam registar conceitos
separados. Faltava ligar os resultados a uma execução com revisões
explícitas. A auditoria SPARQL de capacidade já distinguia conformidade,
violação e dados insuficientes. A materialização corrente substituía
violações quando os dados mudavam. A regra SWRL classificava apenas a
sobrelotação. A avaliação OWL exigia um valor mesmo sem dados avaliáveis.

Para o ponto 2, a identidade de cada regra sobrevive a novas revisões e
os resultados guardam as evidências usadas. Para o ponto 5, a comparação
alinhará ocorrências e adotará a mesma política de avaliação. Para o
ponto 7, uma futura decisão de mudança de sala poderá usar verificações de
capacidade, disponibilidade e adequação e referenciar os resultados da
versão verificada. O fluxo operacional do pedido pertence a outra fase.

## Relações conceptuais

```mermaid
classDiagram
    direction LR
    ConfiguracaoRegra "0..*" --> "1" Regra : configuracaoDaRegra
    ConfiguracaoRegra "0..*" --> "0..1" ConfiguracaoRegra : revisaoAnteriorRegra
    ExecucaoAvaliacao "0..*" --> "1" VersaoHorario : execucaoDaVersao
    ExecucaoAvaliacao "0..*" --> "0..*" ConfiguracaoRegra : usaConfiguracaoRegra
    ExecucaoAvaliacao "0..*" --> "1" RevisaoDadosReferencia : usaRevisaoReferencia
    ExecucaoAvaliacao "0..*" --> "1" ConfiguracaoAvaliacao : usaConfiguracaoAvaliacao
    ExecucaoAvaliacao "0..*" --> "0..*" OcorrenciaAula : ocorrenciaElegivel
    ConfiguracaoAvaliacao "0..*" --> "0..*" ConfiguracaoRegra : configuracaoQualidadeAplicaRegra
    ResultadoValidacao "0..*" --> "1" ExecucaoAvaliacao : resultadoDaExecucao
    ResultadoValidacao "0..*" --> "1" ConfiguracaoRegra : resultadoDaConfiguracaoRegra
    ResultadoValidacao "0..*" --> "0..1" Violacao : registaViolacao
    Violacao <|-- ViolacaoCapacidade
    Violacao "0..*" --> "0..*" Aula : violacaoDaAula
    Violacao "0..*" --> "0..*" Regra : violaRegra
    PesoCriterio "0..*" --> "1" ConfiguracaoAvaliacao : pesoDaConfiguracao
    PesoCriterio "0..*" --> "1" CriterioQualidade : criterioDoPeso
    CriterioQualidade "0..*" --> "0..*" Regra : regraRelacionadaCriterio
    AvaliacaoQualidade "0..*" --> "1" ExecucaoAvaliacao : avaliacaoDaExecucao
    AvaliacaoQualidade "0..*" --> "1" VersaoHorario : avaliacaoDaVersao
    AvaliacaoQualidade "0..*" --> "1" CriterioQualidade : usaCriterio
```

O diagrama inclui as cardinalidades estruturais de OWL. O validador
verifica ainda, por exemplo, que uma violação de uma execução corresponde
ao resultado e à regra concretos e que todas as aulas afetadas pertencem
à versão da execução.

## Identidade, revisões e catálogo

`Regra` tem `codigoRegra` global, rótulo e descrição RDF e os campos
`finalidadeRegra`, `categoriaRegra`, `fonteRegra`, `mecanismoRegra` e
`estatutoRegra`. `ConfiguracaoRegra` tem uma regra, uma `revisaoRegra`
inteira positiva, `regraAtiva` e `naturezaRestricao`. Admite
`criadaEmConfiguracaoRegra`, `autorConfiguracaoRegra` como `Pessoa`,
`gravidadeConfiguracaoRegra` e `revisaoAnteriorRegra`. A chave
operacional é regra e número de revisão. Uma origem pertence à mesma
regra e tem número inferior. A ativação descreve a revisão utilizada
pela política. Alterar a ativação, a natureza, a gravidade ou um parâmetro
de uma revisão publicada requer uma nova revisão.

O parâmetro `duracaoMaximaMinutos` é um inteiro positivo, com a unidade
no próprio nome. O valor inicial demonstrado de R02 é 180. O valor 240
é uma alternativa fictícia, guardada em revisão diferente. Acrescentar um
parâmetro com semântica própria poderá exigir uma propriedade tipada.
Acrescentar um algoritmo requer implementação e testes. O catálogo
conceptual está em `modelo.owl`. Configurações e pesos dos cenários
ficam nas cópias de validação, sem ativação de políticas na importação.

- **R01 · Capacidade normal.** Implementada no projeto por SWRL, SQWRL,
  SPARQL e Python. Compara inscritos com a capacidade normal observada.
  Conserva o IRI `regra-capacidade-normal`.
- **R02 · Duração consecutiva da mesma UC.** O ponto 2 do enunciado,
  registado em [Âmbito e critérios de aceitação](../requisitos/ambito.md),
  exemplifica o limite de três horas. Falta definir consecutividade,
  pausas e o agrupamento por turma, turno ou conjunto de estudantes.
  A UC sozinha é insuficiente para agrupar aulas. Algoritmo futuro.
- **R03 · Conflitos de salas.** Proposta do grupo. A sobreposição exige
  distinguir aulas incompatíveis, duplicados e ocorrências partilhadas.
- **R04 · Conflitos de turmas.** Proposta do grupo. O significado e o
  âmbito dos identificadores de turma nos CSV precisam de confirmação.
- **R05 · Adequação da sala.** Proposta do grupo. Os requisitos das aulas
  devem distinguir características obrigatórias, preferenciais,
  desconhecidas e não aplicáveis.
- **R06 · Conflitos de turnos.** Proposta do grupo. A avaliação dependerá
  da identidade do turno e da distinção entre aulas incompatíveis.
- **R07 · Validade dos intervalos horários.** Proposta do grupo. Um fim
  igual ou anterior ao início viola a regra num período intradiário.
  Valores ausentes ou ilegíveis deixam a comparação indeterminada, com
  diagnóstico de qualidade do dado. Os intervalos entre dias precisam
  de um contrato próprio.
- **R08 · Conflitos de docentes.** Proposta dependente de uma associação
  fiável de lecionação à aula ou ao turno. Uma associação com a UC não
  estabelece essa lecionação. O critério correspondente fica adiado.
- **R09 · Mancha horária.** Proposta dependente de uma mancha documentada
  e aplicável ao curso, semestre e restante contexto. O modelo fica sem
  horários oficiais presumidos.

`NaturezaRestricao` distingue **Obrigatória** e **Preferencial** por
indivíduos enumerados. A atribuição é uma decisão da revisão de regra e
da política aplicável. Violações obrigatórias e indeterminações que
impeçam verificar viabilidade devem aparecer separadamente da qualidade.
Uma pontuação elevada nunca prevalece sobre a decisão de viabilidade.

## Execuções, resultados e evidências

`ExecucaoAvaliacao` tem `identificadorExecucao` global, `dataExecucao`,
`execucaoDaVersao`, `usaConfiguracaoRegra`, `usaConfiguracaoAvaliacao` e
`usaRevisaoReferencia`. Admite `versaoMecanismoAvaliacao` e
`classificacaoGlobal`. `ocorrenciaElegivel` identifica a população de
referência e `ambitoElegivelCompleto` indica se a lista está completa.
As revisões de regras são as concretamente usadas, no máximo uma por
regra na execução. A execução aponta para a política de qualidade que
fixa essas revisões. Uma reavaliação recebe um novo identificador.

`ResultadoValidacao` identifica execução, revisão da regra,
`identificadorAmbito`, `entidadeAvaliada`, `justificacaoResultado` e
`estadoResultado`. O âmbito deve ter uma chave canónica no produtor.
Pode identificar uma aula, um conjunto com ordenação normalizada para
conflitos, ou uma avaliação global que use a versão da execução.
Um mesmo conjunto pode ter âmbitos diferentes quando a regra distingue
intervalos ou testes independentes. O validador deteta repetição da chave
execução, revisão e âmbito. `entidadeAvaliada` aceita várias entidades
com tipagem explícita no grafo. Um IRI local no espaço ADS tem de
identificar um recurso descrito e tipado com uma classe de domínio
declarada ou uma sua subclasse nomeada. Para capacidade, admitem-se
aulas, ocorrências, salas e versões. Uma aula tem de pertencer à versão
da execução e uma ocorrência tem de ter representação nessa versão.
Quando a entidade avaliada é uma versão, tem de coincidir com a da
execução. Outras regras podem avaliar pessoas ou outros recursos tipados,
conforme o seu âmbito. Uma sala candidata pode ser avaliada mesmo
quando ainda não está atribuída.

Uma referência fora do espaço ADS usa um IRI HTTP(S) absoluto e tem
no próprio grafo a tipagem compatível e, em `dcterms:source`, pelo menos
um IRI HTTP(S) absoluto que identifica a fonte. Usar uma fonte
versionada quando disponível. O validador verifica estas asserções
localmente e a interpretação da fonte cabe ao produtor da avaliação.

`EstadoValidacao` enumera **Conforme**, **Violação**, **Indeterminado**
e **Não aplicável**. Indeterminado significa que a entidade é elegível
mas faltam dados ou confirmação. Não aplicável é uma decisão explícita
de aplicabilidade. A falta de um resultado significa que esse âmbito
ficou por avaliar ou por publicar. A falta de uma inferência positiva
SWRL não prova conformidade.

Um resultado em violação liga-se por `registaViolacao` a uma `Violacao`
própria, com a inversa `violacaoDoResultado`. Daí se obtêm a revisão e a
versão exatas. `violaRegra`, `violacaoDaAula`, `violacaoNaSala` e
`descricaoViolacao` conservam o significado. Uma violação pode envolver
várias aulas. `valorObservadoResultado`, `limiteEsperadoResultado`,
`unidadeResultado` e `referenciaEvidencia` representam a evidência
usada. A natureza e a gravidade vêm da revisão da regra.
`ViolacaoCapacidade` conserva `inscritosObservados`, `capacidadeObservada`
e `excesso`. A auditoria corrente continua idempotente e só substitui as
violações correntes. Uma violação ligada a um resultado de execução
é preservada. O futuro armazenamento deverá usar identidades próprias
por execução e impedir alterações retroativas.

`ClassificarAulaSobrelotada` e `ConsultarAulasSobrelotadas` permanecem
com a semântica anterior. A primeira classifica a aula com os dados
conhecidos no grafo. A segunda consulta a classe inferida. O SPARQL e o
Python classificam a auditoria operacional corrente. Uma avaliação
histórica guarda a revisão e os valores observados nesse momento.

## Critérios, pesos e cobertura

`CriterioQualidade` tem `codigoCriterio`, `unidadeMedidaCriterio`,
`direcaoOtimizacao`, `metodoCalculoCriterio`, `normalizacaoCriterio` e
zero ou mais ligações `regraRelacionadaCriterio`. O catálogo propõe
minimizar as oito percentagens seguintes. Para cada métrica, o numerador
conta aulas distintas afetadas. Várias violações de uma aula contam uma
vez nessa métrica. A contagem de violações mantém significado próprio.

- Aulas sobrelotadas dividido pelas aulas avaliadas quanto à capacidade.
- Aulas afetadas por excesso de duração dividido pelas aulas avaliadas
  em agrupamentos com consecutividade verificável.
- Aulas com conflito de sala dividido pelas aulas avaliadas quanto a
  ocupação de salas.
- Aulas com conflito de turma dividido pelas aulas avaliadas com turma
  identificada no âmbito aplicável.
- Aulas em salas inadequadas dividido pelas aulas avaliadas quanto aos
  requisitos de sala aplicáveis.
- Aulas com conflito de turno dividido pelas aulas avaliadas quanto a
  conflitos no turno identificado.
- Aulas com ausência de sala confirmada dividido pelas aulas avaliadas
  quanto à atribuição de sala. É um critério autónomo. Uma atribuição
  desconhecida fica indeterminada. Atividades em que uma sala não se
  aplica ficam fora da população elegível.
- Aulas fora da mancha dividido pelas aulas avaliadas com mancha
  conhecida e aplicável.

Cada regra deve definir a população aplicável de forma reproduzível. As
aulas elegíveis correspondem a avaliadas mais indeterminadas. As
avaliáveis são as elegíveis com dados suficientes. Uma avaliação
concluída conta essas aulas nas avaliadas. Nos critérios de conformidade,
avaliadas é a soma de conformes e aulas distintas em violação. A
cobertura é `100 × avaliadas / elegíveis`. A percentagem observada usa
as avaliadas como denominador. No cenário de 100 elegíveis, 90 avaliadas,
80 conformes e 10 em violação, a cobertura é 90% e a conformidade é
`80/90`, ou aproximadamente 88,89%. A sobrelotação é `10/90`.

`AvaliacaoQualidade` conserva `avaliacaoDaVersao` e `usaCriterio` e
acrescenta `avaliacaoDaExecucao`, `unidadeAvaliacao`,
`pontuacaoNormalizada`, as cinco contagens de cobertura e
`estadoAvaliacaoQualidade`. `valorAvaliacao` admite zero ou um valor.
Com zero avaliadas, o estado é **Sem dados avaliáveis** e tanto o valor
observado como a pontuação ficam ausentes. Com zero elegíveis também
fica ausente a cobertura. Havendo elegíveis mas nenhuma avaliada, a
cobertura conhecida é 0%. As contagens de conformes e de aulas em
violação são facultativas em critérios autónomos.

`ConfiguracaoAvaliacao` identifica e revê uma política, fixa as revisões
de regras, a normalização, o tratamento de indeterminações e o autor
facultativo. `PesoCriterio` associa um critério à configuração com
`valorPeso`. Os pesos são não negativos, cada critério ocorre uma vez na
mesma configuração e a soma é positiva. Os pares 3/1 e 1/3 são exemplos
sintéticos. A futura classificação global proposta é
`Q = Σ(wᵢ × qᵢ) / Σ(wᵢ)`, com pontuações normalizadas de 0 a 100.
Para os exemplos percentuais a normalização proposta é `100 − valor`.
Não se presume uma soma de pesos de 100. Uma métrica sem dados não
contribui com um número fictício, e não se omite um critério de peso
positivo para produzir isoladamente uma classificação mais favorável.

## Comparabilidade e histórico

O contrato de comparação exige o mesmo horário e semestre e os mesmos
IRIs de ocorrências elegíveis, ou uma diferença apresentada expressamente
sem ordenar as versões. Exige as mesmas revisões de regras e de política
de qualidade, incluindo critérios, pesos, normalização e indeterminações.
A verificação conservadora atual exige também a mesma revisão de dados
e a mesma versão do mecanismo. Revisões distintas só serão compatíveis
depois de demonstrada equivalência para os dados usados.

`comparison_reasons` verifica as condições sobre execuções previamente
validadas. Exige ainda uma lista explícita de ocorrências e cobertura
integral dessa população em cada critério com peso positivo. Quando a
cobertura difere ou está incompleta, apresentam-se os indicadores e a
cobertura sem classificação comparativa. Uma futura reavaliação pode
declarar um subconjunto comum elegível e explicitar a população excluída.
A importação de semestre indeterminado fica fora da comparação
semestral. Mesmo com cobertura integral, a viabilidade é avaliada
separadamente e as violações obrigatórias devem continuar visíveis.

`RevisaoDadosReferencia` identifica os dados por
`identificadorRevisaoReferencia` e `referenciaDados`. A referência
futura deverá identificar o artefacto imutável ou a assinatura da revisão
que inclui capacidades, características de salas e requisitos das aulas.
O cenário da sala com 30 e depois 50 lugares mantém a evidência de 30
na primeira execução e o novo limite na execução posterior. As
configurações de regras, de qualidade e do mecanismo ficam ligadas
explicitamente. A persistência de revisões, a escrita atómica e o
controlo de alterações históricas são garantias da futura base de dados.

OWL define domínios, contradomínios, inversas, cardinalidades, tipos
numéricos e os vocabulários enumerados. Em particular, cada revisão tem
uma regra, cada execução tem uma versão e uma política, cada resultado
tem uma execução, uma revisão e um estado e cada peso tem um critério e
uma configuração. O validador verifica os valores explícitos, a
unicidade de chaves, as relações condicionais, os intervalos numéricos,
as contagens e a coerência entre registos. A ontologia usa cardinalidade
OWL sem chaves nem propriedades inversamente funcionais para estes
registos. A futura base de dados precisa de garantir a unicidade sob
escrita concorrente e congelar revisões e evidências já referenciadas.

## Reprodução e evidências

```powershell
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py
.\.venv\Scripts\python.exe scripts\analisar_docentes.py
.\.venv\Scripts\python.exe scripts\validar_integridade_versoes.py
.\.venv\Scripts\python.exe scripts\validar_integridade_avaliacoes.py
.\.venv\Scripts\python.exe scripts\validar_integridade_avaliacoes.py --cenarios
.\.venv\Scripts\python.exe scripts\validar_integridade_avaliacoes.py --cenarios-invalidos
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

O modo inválido devolve código 1. Para o HermiT, usar as cópias lógicas
produzidas por `scripts/preparar_validacao_ontologia.py`, primeiro sem
opções e depois com `--cenarios-avaliacoes`. Com `--cenarios-swrl`, usar
SWRLTab e SQWRLTab nos seis casos de capacidade. A exportação regular
carrega o catálogo e o vocabulário de `modelo.owl`, mantendo os
resultados da auditoria corrente. As novas execuções e métricas
permanecem nos cenários de validação.

A descoberta integral passou 110 testes, incluindo 97 anteriores e
13 novos. O validador de avaliações devolveu zero diagnósticos nos
cenários válidos e 23 no conjunto inválido. Os validadores de versões
e avaliações devolveram zero diagnósticos na exportação real.
[Execução](evidencias/fase-1d/execucao.txt) ·
[Cenários inválidos](evidencias/fase-1d/cenarios-invalidos.txt)

No Protégé 5.6.9, o HermiT 1.4.3.456 classificou as duas cópias
lógicas, com 953 e 1 439 axiomas. A verificação direta confirmou
consistência e zero classes nomeadas insatisfazíveis nas duas. O Drools
executou os seis casos. Entre 2 319 axiomas inferidos, a única nova
asserção de `AulaSobrelotada` foi a aula de 45 inscritos para 30
lugares. A consulta SQWRL devolveu apenas essa aula. As inferências
ficaram em memória. [HermiT](evidencias/fase-1d/hermit.txt) ·
[Drools e SQWRL](evidencias/fase-1d/swrl-sqwrl.txt)

A ontologia passou de 697 para 1 371 triplos, com 36 classes de
domínio, 95 propriedades de objeto, 77 de dados, 80 restrições e
36 pares inversos. A exportação passou de 590 553 para 591 227
triplos. Os 674 triplos adicionais correspondem integralmente às
declarações, axiomas e catálogo conceptual da Fase 1D. O grafo
preservou as asserções de dados da Fase 1C, incluindo 26 019 aulas,
as correspondentes ocorrências, três horários e três versões originais,
e os identificadores das 3 341 violações de capacidade. A exportação
manteve 20 369 aulas conformes e 2 309 indeterminadas. A análise local
de docentes conservou 2 421 registos, 467 docentes e 712, 425 e 1 284
correspondências confirmadas, ambíguas e não encontradas, respetivamente.
As duas importações integrais LF e CRLF foram semanticamente equivalentes
depois de excluir as três asserções de proveniência binária. Os hashes
dos três CSV ficaram iguais aos iniciais.
[Reconciliação e SHA-256](evidencias/fase-1d/reconciliacao.txt)
