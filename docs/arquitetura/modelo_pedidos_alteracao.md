# Fase 1E — Pedidos de alteração de salas

## Contexto e âmbito

A base limpa em `goncalo` era `a9fe358`, publicada no GitHub. `main`
estava em `9ee75f9`. A Fase 1D tinha 1 371 triplos conceptuais,
36 classes de domínio, 95 propriedades de objeto, 77 de dados,
80 restrições e 36 pares inversos. A exportação tinha 591 227 triplos.

O ponto 7 pede a gestão de solicitações de mudanças de salas durante
o semestre. `PedidoAlteracao` já ligava solicitante, decisor, aula, versão
e eventual sala pretendida. Faltavam a sala observada, o histórico de
estados, a análise de alternativas e a base efetiva da aplicação.
`PedidoMudancaSala` especializa o pedido genérico e restringe o efeito a
uma ocorrência. A mudança mantém a identidade estabelecida na Fase 1C
e pode referenciar verificações e avaliações da Fase 1D, ligando os
pontos 2, 5 e 7.

## Identidade, proveniência e relações

```mermaid
classDiagram
    direction LR
    PedidoAlteracao <|-- PedidoMudancaSala
    PedidoMudancaSala "*" --> "1" Pessoa : solicitadaPor
    PedidoMudancaSala "*" --> "0..1" Pessoa : decididoPor
    PedidoMudancaSala "*" --> "1" Aula : afetaAula
    PedidoMudancaSala "*" --> "1" OcorrenciaAula : ocorrenciaDoPedido
    PedidoMudancaSala "*" --> "1" VersaoHorario : referenteAVersao
    PedidoMudancaSala "*" --> "0..1" VersaoHorario : versaoBaseAplicacao
    PedidoMudancaSala "*" --> "0..1" VersaoHorario : versaoResultante
    PedidoMudancaSala "*" --> "1" Sala : salaOriginalPedido
    PedidoMudancaSala "*" --> "0..1" Sala : salaPretendida
    PedidoMudancaSala "*" --> "0..1" Sala : salaAprovadaPedido
    EventoPedido "*" --> "1" PedidoMudancaSala : eventoDoPedido
    AnalisePedido "*" --> "1" PedidoMudancaSala : analiseDoPedido
    AnalisePedido "*" --> "1" ResponsavelHorario : responsavelAnalisePedido
    AnalisePedido "*" --> "1" VersaoHorario : versaoAnalisadaPedido
    AnalisePedido "*" --> "1" RevisaoDadosReferencia : revisaoReferenciaAnalise
    AnalisePedido "*" --> "0..1" ExecucaoAvaliacao : execucaoImpactoBase
    AnalisePedido "*" --> "0..1" ExecucaoAvaliacao : execucaoImpactoVariante
    AlternativaSala "*" --> "1" AnalisePedido : alternativaDaAnalise
    AlternativaSala "*" --> "1" Sala : salaAlternativa
    AlternativaSala "*" --> "*" ResultadoValidacao : resultadoDaAlternativa
```

A aplicação atribuirá uma vez `identificadorPedido`, num espaço global
de IDs opacos, por exemplo UUID. O IRI deriva só do identificador.
Estado, motivo, sala escolhida e versão resultante podem evoluir sem
mudar a identidade. Conservam-se a `Aula` de submissão, a sua ocorrência
permanente, a versão e a sala observada. O horário deriva da versão
por `versaoDe`. A ligação direta à ocorrência simplifica a procura da
representação noutra versão. O validador exige coerência com a aula.
Um pedido corresponde a uma ocorrência concreta. Uma alteração para
várias ocorrências exigirá um contrato próprio.

`afetaAula`/`afetadaPorPedido`, `referenteAVersao`, `salaPretendida`,
`solicitadaPor`/`solicitaAlteracao`, `decididoPor`/`decidePedido`,
`versaoResultante`/`resultanteDePedido`, `dataPedido`, `dataDecisao`,
`motivoPedido` e `justificacaoDecisao` conservam o significado.
`originaVersao` continua a ser a inversa de `derivaDeVersao` entre
versões. O vínculo entre pedido e resultado usa `versaoResultante`.

O solicitante é `Pessoa`. Nos estados de aprovação, rejeição ou
aplicação, o decisor tem o papel `ResponsavelHorario`. No cancelamento,
`decididoPor` identifica a pessoa que cancelou. A separação entre
solicitante e decisor é uma decisão de negócio em aberto. Papéis OWL
descrevem a organização. A futura conta de autenticação e a autorização
para agir sobre um horário pertencem à aplicação.

`motivoPedido` contém texto obrigatório. `rdfs:comment` admite descrição
complementar e notas de análise. Climatização e ruído são exemplos do
enunciado. Obras, equipamento, capacidade e acessibilidade são exemplos
propostos de utilização. Um motivo pode justificar o pedido mesmo com
as regras em conformidade. Uma taxonomia de motivos pode ser acrescentada
quando existir uma necessidade de pesquisa ou análise agregada.

## Estados, decisão e histórico

```mermaid
stateDiagram-v2
    state "Em análise" as EmAnalise
    [*] --> Pendente
    Pendente --> EmAnalise
    Pendente --> Cancelado
    EmAnalise --> Aprovado
    EmAnalise --> Rejeitado
    EmAnalise --> Cancelado
    Aprovado --> Aplicado
    Rejeitado --> [*]
    Cancelado --> [*]
    Aplicado --> [*]
```

`EstadoMudancaSala` e `DecisaoMudancaSala` são enumerações OWL com
indivíduos distintos. `estadoMudancaSala` regista o estado atual.
`decisaoMudancaSala` regista aprovação, rejeição ou cancelamento. O
estado Aplicado conserva a aprovação e o decisor. `estadoPedido` e
`decisaoPedido` continuam propriedades de dados textuais para dados
genéricos legados. Estão descontinuadas para `PedidoMudancaSala`, que
admite zero valores nesses campos. Assim existe uma única representação
de estado e decisão nos pedidos especializados. Um produtor futuro
terá de converter texto histórico confirmado para o termo controlado
antes de especializar um pedido legado. A exportação atual não contém
pedidos históricos a migrar.

Cada `EventoPedido` guarda a transição, autor, instante, sequência e
observação opcional. O primeiro evento entra em Pendente, sem estado
anterior. Os eventos têm ordem consecutiva e instantes com fuso
explícito. O validador compara a cadeia com o estado atual e com os
instantes e autores das decisões e aplicações. Rejeitado, Cancelado e
Aplicado são terminais. Uma eventual revogação depois de aprovar
requer uma política futura explícita. Enquanto a aplicação estiver
bloqueada por informação em falta, mantém-se Aprovado e guarda-se
uma nova análise quando houver evidência. A imutabilidade do histórico
exigirá armazenamento e transações próprios.

Uma aprovação identifica decisor, data, sala diferente da original e
justificação. Pode apontar para uma análise própria e anterior em
`analiseDaDecisao`. Uma rejeição exige decisor, data e fundamentação.
Um cancelamento guarda autor, instante e, quando aplicável, motivo.
Rejeitados e cancelados não têm dados de aplicação nem versão resultante.

## Análise, alternativas e impacto

`AnalisePedido` liga pedido, responsável, instante, versão analisada e
`RevisaoDadosReferencia`. Pode repetir-se, preservando as anteriores.
`AlternativaSala` identifica uma sala no contexto de uma análise.
As três verificações explícitas usam `EstadoValidacao` nas relações
`disponibilidadeAlternativa`, `capacidadeAlternativa` e
`adequacaoAlternativa`. Para disponibilidade, Conforme significa que
a análise confirmou a sala livre no intervalo. Violação indica conflito
confirmado. Dados insuficientes produzem Indeterminado. A falta de uma
asserção de ocupação nunca é prova de disponibilidade. A mesma distinção
vale para capacidade e adequação, respeitando a aplicabilidade da regra.

`resultadoDaAlternativa` reutiliza os resultados da Fase 1D para guardar
evidências, quando disponíveis. O validador confere a sala, execução,
versão, revisão de dados e coerência com o resumo das regras de conflito
de sala, capacidade e adequação. `alternativaRecomendada` aponta para
uma alternativa da própria análise. Sala original, pretendida,
alternativa, recomendada, aprovada e efetivamente aplicada têm papéis
distintos. A sala pretendida é facultativa e pode diferir da aprovada.
A sala aplicada lê-se na `Aula` da versão resultante.

`execucaoImpactoBase` e `execucaoImpactoVariante` ligam execuções
históricas de `ExecucaoAvaliacao` na revisão de referência da análise.
A primeira corresponde à versão analisada e a segunda a uma variante
derivada do mesmo horário. A comparação futura poderá distinguir
violações preexistentes, resolvidas e novas, diferenças de métricas e
de cobertura, e inspecionar as configurações usadas. `estadoImpactoPedido`
permite guardar Indeterminado. A presença de duas execuções não prova
comparabilidade nem viabilidade. O critério conservador de cobertura
integral da Fase 1D poderá impedir comparações úteis com os dados
reais. A Fase 7 deverá tratar essa questão sem beneficiar versões com
dados ausentes. Resultados de restrições obrigatórias continuam visíveis
independentemente da pontuação global.

## Aplicação, desatualização e concorrência

`referenteAVersao` fica fixo na submissão. `versaoBaseAplicacao`
identifica a base realmente usada. Quando diferente, a base deve ser
sucessora explícita no mesmo horário. `analiseDaAplicacao` identifica
uma revalidação própria nessa base e exige disponibilidade, capacidade
e adequação confirmadas para a sala aprovada. O seu instante situa-se
entre decisão e aplicação. O resultado é uma versão nova do tipo de
alteração aprovada, derivada diretamente da base. A comunicação entre
aplicação e base de dados usará a identidade do pedido para garantir
que o mesmo efeito não é aplicado duas vezes.

O validador compara a base efetiva e a versão resultante pela identidade
permanente de cada ocorrência. As duas versões têm o mesmo conjunto de
ocorrências e uma representação própria para cada uma. Preservam o
turno e a UC que este identifica, a turma, a data, o dia da semana, as
horas, os inscritos, o horário, o semestre, a lecionação, a lotação
reportada e as características pedidas e registadas. A aplicação
individual só muda a sala da ocorrência do pedido, para a sala aprovada.
A versão de submissão conserva a representação e a sala originais e a
base efetiva pode incluir mudanças legítimas posteriores à submissão.
Uma eventual aplicação em lote exigirá a associação explícita de cada
alteração ao respetivo pedido aprovado. A publicação em vigor é uma
transição própria da versão, fora desta fase.

Se V002 substituir V001 antes da aplicação, a decisão anterior e a
análise em V001 ficam preservadas. `needs_revalidation` sinaliza a
mudança tendo a versão operacional explícita como entrada. Mesmo
quando a versão se mantém, a aplicação deve revalidar a sala. Se outro
pedido entretanto a ocupou, o registo mantém a autorização histórica
e aguarda nova análise. Uma aplicação futura verificará autorização,
versão em vigor e intervalos e fará a gravação atómica do pedido,
do evento, da versão e da ocupação. A validação atual não pode impedir
duas escritas concorrentes a partir do mesmo estado. Estes são os
contratos de implementação do fluxo da Fase 8.

## Processo BPMN

O diagrama representa a implementação final com raias para solicitante,
responsável e aplicação. O autor pode cancelar enquanto o pedido está
pendente. O responsável analisa, rejeita ou aprova e solicita a aplicação
separadamente. A aplicação revalida o pedido e confirma a nova versão
e o evento. Uma escrita incerta aguarda reconciliação pelo operador.
O ficheiro BPMN 2.0 é editável e contém a geometria BPMN DI utilizada
pela vista SVG. A secção anterior conserva o contrato conceptual da
Fase 1E. A [gestão operacional](gestao_operacional_pedidos.md) descreve
os serviços introduzidos na Fase 8.

[BPMN editável](processo_mudanca_sala.bpmn) · [Exportação visual](processo_mudanca_sala.svg)

## Restrições e validação

As novas relações específicas incluem `ocorrenciaDoPedido`,
`salaOriginalPedido`, `salaAprovadaPedido`, `versaoBaseAplicacao`,
`analiseDaDecisao` e `analiseDaAplicacao`. As novas inversas são
`eventoDoPedido`/`temEventoPedido`, `analiseDoPedido`/`temAnalisePedido`
e `alternativaDaAnalise`/`temAlternativaSala`. As novas propriedades de
dados são `identificadorPedido`, `dataAplicacaoPedido`,
`ordemEventoPedido`, `dataEventoPedido`, `observacaoEventoPedido` e
`dataAnalisePedido`. OWL define classe, domínio e contradomínio,
enumerações, valores obrigatórios e limites onde há um só valor.
Não foram introduzidas chaves OWL nem propriedades inversamente
funcionais. O validador opera sobre asserções explícitas, usa também
relações inversas e comunica inconsistências de contexto, cronologia,
identidade, transições e duplicação sem alterar o grafo.

```powershell
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py
.\.venv\Scripts\python.exe scripts\analisar_docentes.py
.\.venv\Scripts\python.exe scripts\validar_integridade_versoes.py
.\.venv\Scripts\python.exe scripts\validar_integridade_avaliacoes.py
.\.venv\Scripts\python.exe scripts\validar_integridade_pedidos.py
.\.venv\Scripts\python.exe scripts\validar_integridade_pedidos.py --cenarios
.\.venv\Scripts\python.exe scripts\validar_integridade_pedidos.py --cenarios-invalidos
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

As cópias para Protégé são geradas por
`scripts/preparar_validacao_ontologia.py`. Para HermiT, usar o modo
predefinido e `--cenarios-pedidos`. Para SWRLTab e SQWRLTab, usar
`--cenarios-swrl`. O modo de cenários inválidos do validador devolve
código 1. Os dados fictícios ficam nas cópias de validação.

A descoberta integral passou 123 testes, incluindo 110 anteriores e
13 novos. Os oito cenários válidos passaram nos validadores de pedidos,
versões e avaliações. O conjunto inválido produziu 36 diagnósticos.
Na exportação real, os três validadores devolveram zero violações e há
zero pedidos fictícios. [Execução](evidencias/fase-1e/execucao.txt) ·
[Cenários inválidos](evidencias/fase-1e/cenarios-invalidos.txt)

No Protégé 5.6.9, o HermiT 1.4.3.456 classificou as cópias lógicas do
modelo e dos pedidos, com 1 150 e 1 757 axiomas. A verificação direta
confirmou consistência e zero classes nomeadas insatisfazíveis em
ambas. As cópias abertas no Protégé receberam um IRI de versão local
para as distinguir na interface. Removido esse metadado, os grafos
são isomorfos aos ficheiros usados na verificação direta. O Drools
executou os seis casos de capacidade e inferiu apenas a aula de 45
inscritos para 30 lugares como `AulaSobrelotada`. A consulta SQWRL
devolveu apenas essa aula. As inferências ficaram em memória.
[HermiT](evidencias/fase-1e/hermit.txt) ·
[Drools e SQWRL](evidencias/fase-1e/swrl-sqwrl.txt)

A ontologia passou de 1 371 para 1 739 triplos, com 42 classes de
domínio, 124 propriedades de objeto, 83 de dados, 123 restrições e
39 pares inversos. A exportação passou de 591 227 para 591 595
triplos. Os 368 triplos adicionais correspondem integralmente às
declarações, restrições e vocabulários do modelo. As asserções de
produção, incluindo as 26 019 aulas, ocorrências e ligações, os
três horários e versões originais e os IRIs das 3 341 violações de
capacidade, permanecem iguais às da Fase 1D. A distribuição é 25 849,
33 e 137, com 16 aulas sem data no terceiro âmbito. Os resultados de
capacidade mantiveram-se em 20 369 conformes, 3 341 violações e
2 309 indeterminados. A análise de docentes manteve 2 421 registos,
467 docentes e 712, 425 e 1 284 correspondências confirmadas, ambíguas
e não encontradas, respetivamente. As importações LF e CRLF foram
equivalentes após excluir as três asserções de proveniência binária.
Os SHA-256 dos três CSV coincidem com os iniciais.
[Reconciliação e hashes](evidencias/fase-1e/reconciliacao.txt)
