# Fase 1A — Auditoria conceptual da ontologia

## Seguimento na Fase 1F

A [validação final](validacao_final_ontologia.md) regista o inventário,
as três correções de validação, a reprodução limpa e a reconciliação
integral. A comparação por axiomas confirmou que a cópia lógica
retira exclusivamente SWRL e SQWRL. A limitação de perfil OWL 2 DL
dos dados temporais fica identificada na revisão final.

## Seguimento na Fase 1E

O pedido de mudança de sala ganhou identidade, histórico, análise
de alternativas e decisão controlada. A versão de submissão é
preservada e a aplicação exige revalidação sobre a versão base.
Consultar o [modelo, UML e BPMN](modelo_pedidos_alteracao.md) e as
[evidências da Fase 1E](evidencias/fase-1e/).

## Seguimento na Fase 1D

A regra de capacidade conserva a identidade, o SWRL, a SQWRL e a
auditoria SPARQL. A Fase 1D acrescenta revisões de regras, execuções,
estados de validação e evidências históricas. Critérios, pesos e
cobertura passam a ter contratos explícitos de comparabilidade.
Consultar o [modelo de regras e qualidade](modelo_regras_e_qualidade.md)
e as [evidências da Fase 1D](evidencias/fase-1d/).

## Seguimento na Fase 1C

A revisão das observações A01 a A03 separou a importação em dois
horários semestrais e num âmbito indeterminado, com autoria, estado,
proveniência e regras de integridade explícitas para as versões.
As contagens e evidências atualizadas estão no
[modelo de versões de horários](modelo_versoes_horarios.md).

## Seguimento na Fase 1B

As observações A01 e A02 deram origem a `OcorrenciaAula`, `AnoLetivo` e
`Semestre`. A importação preserva os IRIs históricos e classifica as aulas
cuja data é sustentada pelo calendário oficial. O inventário e os resultados
abaixo registam a Fase 1A. As alterações posteriores encontram-se em
[Identidade e temporalidade](identidade_e_temporalidade.md).

## Referência e âmbito

Projeto 1 — Gestão de horários do ISCTE, requisitos 2, 5 e 7.
Modelo auditado: `ontology/modelo.owl`, versão de referência `9ee75f97363fb914b7aacf0d19c1a69260701c33` (ZIP do repositório). A documentação inicial foi publicada na branch `goncalo`, commit `346032e`, segundo o output Git fornecido pelo elemento do grupo.

## Verificação estrutural

A leitura RDF/XML com RDFLib 7.5.0 foi bem-sucedida. Foram contabilizados 452 triplos, 20 classes nomeadas, 54 propriedades de objeto, 28 propriedades de dados, 25 declarações de inversão e 14 declarações binárias de disjunção. Existem 9 restrições OWL em `subClassOf`, uma regra SWRL de sobrelotação e uma consulta SQWRL associada.

As classes `Aula`, `Turno`, `UnidadeCurricular`, `Horario`, `VersaoHorario`, `Sala`, `Pessoa`, `Regra`, `Violacao`, `CriterioQualidade`, `AvaliacaoQualidade` e `PedidoAlteracao` já fornecem a estrutura principal do domínio. Preservar os IRIs existentes e a separação entre modelo conceptual e dados importados.

A restrição de no máximo uma sala por aula é adequada à representação de cada versão. As restrições existenciais não substituem a validação de dados explícitos sob a hipótese de mundo aberto; por exemplo, a ausência de uma sala ou de um edifício declarado não implica, por si só, uma inconsistência lógica.

## Lacunas e ações propostas

| ID | Observação confirmada | Ação proposta |
|---|---|---|
| A01 | O identificador de `Aula` é calculado a partir de todas as colunas da linha original, incluindo sala e horas. | Criar identidade de origem persistente, distinguindo a ocorrência original da sua representação numa versão. Preservar as três linhas integralmente repetidas além da primeira ocorrência de cada grupo. |
| A02 | O importador cria um único horário `csv-iscte` e uma única versão `importacao-csv` para todo o dataset. Não existem conceitos ou propriedades específicos de semestre/ano letivo no modelo. | Definir o âmbito académico; usar calendário histórico validado e manter não classificadas as ocorrências sem evidência suficiente. |
| A03 | `pertenceAVersao` e `derivaDeVersao` existem, mas não há restrição de pertença única da aula à versão nem autoria explícita de versões. | Definir a pertença, autoria, estado e regras de imutabilidade de versões; validar coerência operacional. |
| A04 | `Regra`, `Violacao` e `ViolacaoCapacidade` existem. A regra SWRL de capacidade tem comparação fixa. | Definir catálogo de regras, parâmetros e versões de configuração; garantir alinhamento com as verificações SPARQL/Python. |
| A05 | Uma avaliação já referencia uma versão, um critério e um valor decimal. | Representar configuração, cobertura, resultados indeterminados e critérios de avaliação comparáveis. |
| A06 | O pedido já representa aula, versão, sala pretendida, pessoa solicitante, decisor, motivo, estado e decisão. | Definir estados/transições, autorização, evidências da análise, sala original e relação inequívoca com a versão resultante. |
| A07 | `Turma` é criada pelo texto da coluna Turma, sem contexto adicional. 171 designações não vazias surgem associadas a mais de um valor da coluna Curso. | Investigar o significado das designações e aulas partilhadas antes de definir conflitos; a observação não prova que todas estas turmas sejam distintas. |
| A08 | A associação de docentes às UCs é distinta da lecionação de turnos/aulas; o scraper não fornece esta última informação. | Preservar esta distinção e importar apenas correspondências confirmadas com proveniência. |
| A09 | O README regista um metadado `rdfs:seeAlso` da regra de sobrelotação num nó anónimo separado. | Rever no Protégé sem alterar a regra SWRL inadvertidamente; não é um bloqueio identificado nesta auditoria. |

## Diagnóstico e solução

Em 2 de dezembro de 2026, foi verificada a branch local `goncalo` em
`346032e`, com `main` em `9ee75f9`. A versão inicial desta auditoria
já estava preparada no índice do Git. A revalidação usou Python 3.14.3
e RDFLib 7.6.0.

O HermiT 1.4.3.456 rejeita `SWRLBuiltInAtom` na normalização das
regras. O modelo contém dois destes átomos. `ClassificarAulaSobrelotada`
usa `swrlb:greaterThan(?n, ?c)` no corpo e
`ConsultarAulasSobrelotadas` usa `sqwrl:select(?a)` na cabeça.
A OWL API lê ambos como axiomas SWRL. A exceção foi reproduzida ao
inicializar o HermiT sobre o original, antes da verificação de
consistência. A marca de ativação da SWRLAPI é uma anotação e não
impede que o HermiT receba estes axiomas.
[Código do HermiT](https://github.com/phillord/hermit-reasoner/blob/master/src/main/java/org/semanticweb/HermiT/structural/OWLNormalization.java)

`scripts/preparar_validacao_ontologia.py` lê `modelo.owl` e, no modo
predefinido, retira os dois recursos `swrl:Imp` e os seus nós auxiliares
exclusivos, incluindo listas, átomos e variáveis. A travessia preserva
os nós auxiliares referenciados de fora das regras e as suas
dependências. Ficam também a declaração de `swrla:isRuleEnabled`
e as anotações independentes do indivíduo `regra-capacidade-normal`.
A cópia conserva o IRI da ontologia e o grafo OWL restante.

Cada execução cria um ficheiro RDF/XML novo em
`tmp/validacao-ontologia/ads-*/`, coberto pela regra `tmp/` do Git.
A geração abre o destino em modo de criação exclusiva e mantém apenas
`modelo.owl` e `horarios.owl` em `ontology/`. A comparação das cópias
usa isomorfismo RDF, dado que a ordenação dos triplos e os identificadores
dos nós anónimos na serialização podem variar.

O Protégé permitiria retirar as regras à mão de uma cópia e a OWL API
permitiria retirá-las como axiomas tipados. A edição manual exigiria
repetir e verificar os passos a cada versão. A OWL API é adequada para
verificar o que o HermiT recebe, mas a sua execução autónoma exigiu
montar o classpath da distribuição do Protégé e pode reserializar as
anotações pelo seu próprio mapeamento. Foi escolhido RDFLib, já usado
pelo importador, com uma comparação independente do grafo resultante.
Na verificação adicional com a OWL API, o original tinha 348 axiomas,
incluindo as duas regras, e a cópia tinha 346, com zero regras.

## Inventário do modelo conceptual

O original tem 452 triplos RDF e a cópia HermiT tem 379. O IRI da
ontologia é `https://example.org/ads/iscte`, sem imports. Os nomes do
domínio usam `https://example.org/ads/iscte#`.

- **20 classes** — `Aula`, `AulaSobrelotada`, `AvaliacaoQualidade`,
  `CaracteristicaSala`, `CriterioQualidade`, `Curso`, `Edificio`,
  `Horario`, `PedidoAlteracao`, `Pessoa`, `Professor`, `Regra`,
  `ResponsavelHorario`, `Sala`, `Turma`, `Turno`,
  `UnidadeCurricular`, `VersaoHorario`, `Violacao` e `ViolacaoCapacidade`.
- **Hierarquia de classes** — `AulaSobrelotada ⊑ Aula`,
  `Professor ⊑ Pessoa`, `ResponsavelHorario ⊑ Pessoa` e
  `ViolacaoCapacidade ⊑ Violacao`. A única subpropriedade declarada
  é `coordenaUnidade ⊑ associadoAUnidade`.
- **Nove restrições** — `Aula` tem algum `pertenceAHorario` para
  `Horario` e algum `temTurno` para `Turno`. Todos os valores de
  `ocorreEm` são `Sala`, com máximo qualificado de uma sala.
  `Sala` tem algum `localizadaEm` para `Edificio`.
  `Turno` tem algum `eDeUnidade` para `UnidadeCurricular`.
  `AvaliacaoQualidade` tem cardinalidade exatamente um para
  `avaliacaoDaVersao` em `VersaoHorario`, `usaCriterio` em
  `CriterioQualidade` e `valorAvaliacao`.
- **14 disjunções** — `Aula` com `Edificio`, `Pessoa`, `Sala`,
  `Turno`, `UnidadeCurricular` e `Violacao`. `AvaliacaoQualidade`
  com `CriterioQualidade` e `VersaoHorario`. Os restantes pares são
  `Edificio–Sala`, `Horario–VersaoHorario`, `Pessoa–Sala`,
  `Regra–Violacao`, `Sala–Violacao` e `Turno–UnidadeCurricular`.
- **Declarações e anotações** — dois datatypes explicitamente declarados,
  `xsd:date` e `xsd:time`, e uma propriedade de anotação declarada,
  `swrla:isRuleEnabled`. `rdfs:label`, `rdfs:comment` e
  `rdfs:seeAlso` são usados para metadados. O único indivíduo nomeado
  é `regra-capacidade-normal`, da classe `Regra`. O `rdfs:seeAlso`
  do indivíduo aponta para um IRI, embora a regra tenha um nó anónimo.
  O modelo também contém a anotação inversa de um nó anónimo separado.

### Propriedades

O inventário dá o domínio, o contradomínio e, quando declarada nessa
direção no RDF/XML, a propriedade inversa.

**54 propriedades de objeto, 25 pares inversos**

```text
Propriedade | Domínio | Contradomínio | Inversa
afetaAula | PedidoAlteracao | Aula | afetadaPorPedido
afetadaPorPedido | Aula | PedidoAlteracao | —
associadoAUnidade | Professor | UnidadeCurricular | temProfessorAssociado
avaliaVersao | CriterioQualidade | VersaoHorario | avaliadaPor
avaliacaoDaVersao | AvaliacaoQualidade | VersaoHorario | temAvaliacao
avaliadaPor | VersaoHorario | CriterioQualidade | —
caracteristicaDeSala | CaracteristicaSala | Sala | temCaracteristica
contemSala | Edificio | Sala | localizadaEm
coordenaUnidade | Professor | UnidadeCurricular | coordenadaPor
coordenadaPor | UnidadeCurricular | Professor | —
decidePedido | Pessoa | PedidoAlteracao | decididoPor
decididoPor | PedidoAlteracao | Pessoa | —
derivaDeVersao | VersaoHorario | VersaoHorario | originaVersao
eDeUnidade | Turno | UnidadeCurricular | temTurnoDaUnidade
gereHorario | ResponsavelHorario | Horario | geridoPor
geridoPor | Horario | ResponsavelHorario | —
incluiAula | Horario | Aula | pertenceAHorario
incluiAulaNaVersao | VersaoHorario | Aula | pertenceAVersao
integraCurso | UnidadeCurricular | Curso | temUnidadeExecucao
leciona | Professor | Aula | lecionadaPor
lecionaTurno | Professor | Turno | turnoLecionadoPor
lecionadaPor | Aula | Professor | —
localizadaEm | Sala | Edificio | —
ocorreEm | Aula | Sala | recebeAula
originaVersao | VersaoHorario | VersaoHorario | —
pertenceACurso | Turno | Curso | temTurnoDoCurso
pertenceAHorario | Aula | Horario | —
pertenceAVersao | Aula | VersaoHorario | —
recebeAula | Sala | Aula | —
referenteAVersao | PedidoAlteracao | VersaoHorario | —
resultanteDePedido | VersaoHorario | PedidoAlteracao | versaoResultante
salaPretendida | PedidoAlteracao | Sala | —
solicitaAlteracao | Pessoa | PedidoAlteracao | solicitadaPor
solicitadaPor | PedidoAlteracao | Pessoa | —
temAula | Turno | Aula | temTurno
temAvaliacao | VersaoHorario | AvaliacaoQualidade | —
temCaracteristica | Sala | CaracteristicaSala | —
temProfessorAssociado | UnidadeCurricular | Professor | —
temTurma | Aula | Turma | —
temTurno | Aula | Turno | —
temTurnoDaUnidade | UnidadeCurricular | Turno | —
temTurnoDoCurso | Curso | Turno | —
temUnidadeExecucao | Curso | UnidadeCurricular | —
temVersao | Horario | VersaoHorario | versaoDe
temViolacao | Aula | Violacao | violacaoDaAula
temViolacaoDaRegra | Regra | Violacao | violaRegra
turnoLecionadoPor | Turno | Professor | —
usaCriterio | AvaliacaoQualidade | CriterioQualidade | utilizadoNaAvaliacao
utilizadoNaAvaliacao | CriterioQualidade | AvaliacaoQualidade | —
versaoDe | VersaoHorario | Horario | —
versaoResultante | PedidoAlteracao | VersaoHorario | —
violaRegra | Violacao | Regra | —
violacaoDaAula | Violacao | Aula | —
violacaoNaSala | ViolacaoCapacidade | Sala | —
```

**28 propriedades de dados**

```text
Propriedade | Domínio | Contradomínio
capacidadeExame | Sala | xsd:integer
capacidadeNormal | Sala | xsd:integer
capacidadeObservada | ViolacaoCapacidade | xsd:integer
caracteristicaPedida | Aula | xsd:string
caracteristicaReal | Aula | xsd:string
codigo | Turno | xsd:string
dataAula | Aula | xsd:date
dataCriacaoVersao | VersaoHorario | xsd:dateTime
dataDecisao | PedidoAlteracao | xsd:dateTime
dataPedido | PedidoAlteracao | xsd:dateTime
decisaoPedido | PedidoAlteracao | xsd:string
descricaoViolacao | Violacao | xsd:string
diaSemana | Aula | xsd:string
estadoPedido | PedidoAlteracao | xsd:string
excesso | ViolacaoCapacidade | xsd:integer
horaFim | Aula | xsd:time
horaInicio | Aula | xsd:time
identificadorPessoa | Pessoa | xsd:string
identificadorVersao | VersaoHorario | xsd:string
inscritosObservados | ViolacaoCapacidade | xsd:integer
inscritosTurno | Aula | xsd:integer
justificacaoDecisao | PedidoAlteracao | xsd:string
lotacaoReportada | Aula | xsd:integer
motivoPedido | PedidoAlteracao | xsd:string
nome | UnidadeCurricular | xsd:string
nomePessoa | Pessoa | xsd:string
unidadeMedida | CriterioQualidade | xsd:string
valorAvaliacao | AvaliacaoQualidade | xsd:decimal
```

### Regras e consulta

Os dois recursos `swrl:Imp` usam listas RDF. As variáveis são
`urn:swrl:var#a`, `urn:swrl:var#s`, `urn:swrl:var#n` e
`urn:swrl:var#c`. A variável da aula é partilhada pela regra e pela
consulta.

```text
ClassificarAulaSobrelotada
Aula(?a) ^ ocorreEm(?a, ?s) ^ inscritosTurno(?a, ?n) ^
capacidadeNormal(?s, ?c) ^ swrlb:greaterThan(?n, ?c)
-> AulaSobrelotada(?a)

ConsultarAulasSobrelotadas
AulaSobrelotada(?a) -> sqwrl:select(?a)
```

## Procedimento de validação

Executar os comandos a partir da raiz do repositório, em PowerShell.

### HermiT

```powershell
.\.venv\Scripts\python.exe scripts\preparar_validacao_ontologia.py
```

1. Abrir o caminho impresso, terminado em `validacao-hermit.owl`,
   com **File > Open** no Protégé. Se surgir a pergunta sobre a janela
   atual, escolher **No** para abrir uma janela separada.
2. Selecionar **Reasoner > HermiT 1.4.3.456**. No mesmo menu,
   escolher **Start reasoner** e aguardar pelo estado **Reasoner active**.
3. Em **Entities > Classes**, escolher **Inferred** e expandir
   `owl:Thing`. Procurar classes do domínio a vermelho, agrupadas
   com `owl:Nothing` quando existam. Registar o estado e a hierarquia.

Consistência lógica significa que há uma interpretação que satisfaz os
axiomas testados. As restrições existenciais e a cardinalidade empregam
a semântica de mundo aberto do OWL. O HermiT pode satisfazer uma
restrição existencial sem uma asserção explícita e pode identificar
dois valores como a mesma entidade na ausência de uma desigualdade.
A conformidade dos horários exige a verificação dos dados operacionais.

### SWRLAPI/Drools e SQWRL

```powershell
.\.venv\Scripts\python.exe scripts\preparar_validacao_ontologia.py --cenarios-swrl
```

1. Abrir o `cenarios-swrl.owl` devolvido numa janela separada. A
   opção reutiliza os seis exemplos sintéticos do importador e começa
   sem asserções de `AulaSobrelotada` ou `ViolacaoCapacidade`.
2. Em **Window > Tabs**, ativar **SWRLTab** e **SQWRLTab** se não
   estiverem visíveis. No **SWRLTab**, confirmar que
   `ClassificarAulaSobrelotada` está ativa e escolher **Control >
   OWL+SWRL->Drools**, seguido de **Run Drools**. Usar **Inferred
   Axioms** para inspecionar as conclusões em memória.
3. No **SQWRLTab**, selecionar `ConsultarAulasSobrelotadas`, premir
   **Run** e abrir o separador de resultados com o nome da consulta.
   O próprio motor da consulta executa as regras necessárias em
   memória. Manter a sessão de trabalho sem exportar inferências.
   [SWRLTab e Drools](https://github.com/protegeproject/swrlapi-drools-engine/wiki/SWRLDroolsTab)
   [SQWRLTab](https://github.com/protegeproject/swrlapi/wiki/SQWRLQueryTab)

### SPARQL e Python

```powershell
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py
.\.venv\Scripts\python.exe scripts\analisar_docentes.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

`gerar_ontologia.py` lê horários e salas, acrescenta os indivíduos ao
grafo carregado de `modelo.owl` e chama o validador operacional. A
consulta `knowledge/consultas/capacidade.rq` compara os inscritos e a
capacidade normal e calcula o excesso. Em `validar_capacidade.py`, o
Python exige uma sala, um valor único de inscritos e um valor único de
capacidade, ambos inteiros não negativos. Dados insuficientes ou
ambíguos produzem `Indeterminado`. A geração coloca indivíduos
`ViolacaoCapacidade` em `horarios.owl` para os casos confirmados.
O CSV `reports/generated/violacoes_capacidade.csv` cobre todas as
aulas. Para correr só a verificação sobre a saída já gerada, usar
`scripts\validar_capacidade.py` com o mesmo Python.

A comparação estrita `>` é comum à auditoria operacional e à regra
SWRL. Em SWRL, uma classificação positiva aparece quando existe uma
combinação de factos que satisfaz a regra. Em Python, a classificação
`Conforme` requer dados válidos e suficientes e
`inscritos <= capacidade`. O SQWRL devolve os indivíduos com a
classificação positiva. A ausência de uma linha é compatível tanto com
conformidade como com dados insuficientes.
`analisar_docentes.py` faz a análise dos CSV separadamente e conserva
a distinção entre associação à UC e atribuição de aulas.

## Resultados observados em 2 de dezembro de 2026

- **Instalação local** — Protégé 5.6.9. O menu **Reasoner** mostrou
  HermiT 1.4.3.456 e ELK 0.6.0. JARs em `plugins/` incluem SWRLTab
  2.0.10 (SWRLTab e SQWRLTab), SPARQL Query 3.0.0, RDF Library 3.0.1,
  DL Query 4.0.1, Explanation Workbench 3.0.1, OntoGraf 2.0.3,
  OWLViz 5.0.3, OWLDoc 3.0.3, Cellfie 2.1.0, Existential Query
  2.0.0 e Code Generation 2.0.0.
- **HermiT** — o Protégé abriu a cópia e classificou-a em 468 ms,
  segundo o seu log. Uma verificação com o mesmo HermiT via OWL API
  devolveu `isConsistent() = true` e
  `getUnsatisfiableClasses().getEntitiesMinusBottom() = []`.
- **Drools** — execução bem-sucedida sobre seis aulas sintéticas.
  O painel registou 648 axiomas inferidos no total, incluindo
  inferências OWL do motor. **SQWRL** devolveu exatamente uma linha,
  `aula-demo-sobrelotada` (45 inscritos, capacidade 30).
- **Verificação dos cenários** — 20/30 e 30/30 ficaram fora do
  resultado SQWRL e foram `Conforme` na auditoria operacional.
  45/30 foi inferido como sobrelotado e produziu `Violação`, com
  excesso de 15. O caso de capacidade desconhecida ficou fora do
  SQWRL e foi `Indeterminado`, tal como os casos sem inscritos e
  sem sala. As inferências ficaram em memória.
- **Importação e capacidade** — 26 019 aulas, 460 294 triplos,
  20 369 conformes, 3 341 violações e 2 309 indeterminadas.
- **Docentes** — 2 421 registos, 467 docentes distintos,
  712 correspondências confirmadas, 425 ambíguas e 1 284 não
  encontradas. Foram confirmados 417 de 759 contextos dos horários.
  Os valores de importação, lotação e docentes coincidem com a
  referência inicial.
- **Testes** — 70 aprovados em 239,570 s, incluindo os 63 existentes e
  sete novos. Os novos testes verificam RDF/XML legível, ausência de
  regras e dos seus auxiliares exclusivos, preservação do restante
  grafo e de nós partilhados, integridade do original e das regras,
  determinismo semântico, exclusão pelo Git e cenários operacionais.

### SHA-256 antes e depois

Os quatro pares de hashes coincidiram.

```text
9cfa62574924b3e2d07f81d8d6c5b4eef024af0baa52c140d359174d1147b6ab  ontology/modelo.owl
7ec3e6a523679a42ca521929b2e402028ddb101d37f51ec9f434c04a1ebfac80  data/sample/horarios.csv
6d9227691d4dff5491762ef2432bfdbc977c06ce72ab62ff559c7bee1430fa921  data/sample/salas.csv
e1eef16d860d14689a485e61a9cfabf8488dc2d569e467e69831d5f837f438b5  data/scraped/docentes_uc_parcial.csv
```

## Limites e preparação das fases seguintes

A validação HermiT cobre o modelo conceptual sem a camada de regras e
sem as aulas reais. O motor Drools foi exercitado com dados sintéticos
e usa raciocínio baseado em OWL 2 RL. Os 26 019 registos reais foram
avaliados através de SPARQL e Python. Os testes automáticos verificam
o conteúdo e a integridade dos ficheiros, enquanto a validação dos
motores foi feita separadamente no Protégé.

As observações A01 a A09 mantêm-se para discussão e planeamento. A
identidade de ocorrências e versões, o calendário académico, o catálogo
de regras, as métricas comparáveis e o ciclo de pedidos requerem as
decisões de modelação e de grupo indicadas na auditoria.
