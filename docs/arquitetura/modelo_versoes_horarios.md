# Fase 1C — Modelo conceptual de versões de horários

## Contexto e diagnóstico

A auditoria partiu de `goncalo` em `166d623`, confirmado no GitHub,
e de `main` em `9ee75f9`. A árvore estava limpa. O modelo da Fase 1B.1
tinha 554 triplos, 23 classes nomeadas, 63 propriedades de objeto, 34
de dados, 19 restrições, 29 pares inversos, uma regra SWRL e uma
consulta SQWRL. A exportação agregava as 26 019 aulas num único horário
e numa versão, apesar da classificação temporal já existir por aula.
O esquema continha as ligações de pertença e derivação, mas ainda
carecia de autoria, estado, tipo e garantias explícitas de integridade.

`AnoLetivo` e `Semestre` delimitam o contexto académico. `Horario`
identifica o horário nesse contexto, e `VersaoHorario` identifica uma
versão concreta. `OcorrenciaAula` conserva a identidade permanente.
`Aula` representa essa ocorrência numa versão e conserva as datas,
horas, sala, turma e turno dessa representação. `Pessoa` é suficiente
para a autoria de uma proposta. `Professor` e `ResponsavelHorario`
são papéis distintos e nenhum deles é exigido ao autor.

```mermaid
classDiagram
    direction LR
    AnoLetivo "1" <-- "*" Semestre : pertenceAAnoLetivo
    Horario "*" --> "0..1" AnoLetivo : referenteAAnoLetivo
    Horario "*" --> "0..1" Semestre : referenteASemestre
    Horario <|-- HorarioImportacaoIndeterminada
    VersaoHorario "*" --> "1" Horario : versaoDe
    VersaoHorario "*" --> "0..1" VersaoHorario : derivaDeVersao
    VersaoHorario "*" --> "0..1" Pessoa : criadaPor
    Aula "*" --> "1" VersaoHorario : pertenceAVersao
    Aula "*" --> "1" Horario : pertenceAHorario
    Aula "*" --> "1" OcorrenciaAula : representaOcorrencia
    Aula "*" --> "0..1" Semestre : emSemestre
```

Uma aula de um horário semestral possui a mesma ligação ao semestre.
O âmbito indeterminado não tem semestre. O diagrama apresenta
cardinalidades do modelo e as condições operacionais estão descritas
abaixo.

## Partição da importação e migração

O caso histórico usa o prefixo de origem `csv-iscte-2022-2023`.
Cada âmbito com aulas recebe um `Horario` e uma versão de referência
do tipo **Original importada**, com identidade estável. A versão
leva o sufixo `-original` e `identificadorVersao` recebe a chave
completa. O primeiro semestre é a referência de desenvolvimento
seguinte e o segundo permanece disponível.

- `s1` e `s1-original` — 25 849 aulas do primeiro semestre.
- `s2` e `s2-original` — 33 aulas do segundo semestre.
- `indeterminado` e `indeterminado-original` — 137 aulas, das quais
  16 não têm data. O horário é da subclasse
  `HorarioImportacaoIndeterminada`, tem o ano conhecido e nenhuma
  ligação a um semestre. Fica fora de comparações semestrais.

O calendário geral serve para identificar períodos de aulas e possíveis
lacunas. O semestre curricular de cada UC continua por confirmar. Um CSV
sem correspondência canónica entra num âmbito indeterminado identificado
pelo seu SHA-256 canónico, com ano e semestre por determinar.

A migração retira as asserções de indivíduo de `horario-csv-iscte` e
`versaohorario-importacao-csv`. Cada novo horário referencia o IRI
agregado anterior por `rdfs:seeAlso`, e cada nova versão faz o mesmo
para o IRI da versão agregada. Todos os originais guardam em
`sha256Fonte` o hash binário do CSV efetivamente importado. A referência
anterior é documental, sem uma derivação entre horários. As consultas
que filtravam pelos IRIs agregados devem selecionar o âmbito desejado
via horário, versão e semestre, ou reunir os três âmbitos, conforme o
objetivo. A migração atualiza apenas as pertenças de horário e versão
das aulas. Não copia as representações nem recalcula os seus IRIs.

## Versão, autoria e estado

Foram reutilizados `temVersao` / `versaoDe`,
`pertenceAVersao` / `incluiAulaNaVersao`,
`pertenceAHorario` / `incluiAula`,
`derivaDeVersao` / `originaVersao`,
`identificadorVersao`, `dataCriacaoVersao` e `sha256Fonte`.
O nome e a descrição usam `rdfs:label` e `rdfs:comment`. Os rótulos
da importação descrevem o âmbito técnico de cada referência.
Autor, nome histórico, criação e publicação históricos permanecem
desconhecidos. `dataImportacaoVersao` permite registar o momento de
uma futura importação persistida, separado da criação e publicação.
A exportação reproduzível fica sem timestamp de execução.

As novas relações são `criadaPor` de `VersaoHorario` a `Pessoa`,
a sua inversa `criouVersao`, e `estadoVersao` e `tipoVersao`
de `VersaoHorario` a `EstadoVersao` e `TipoVersao`. Os novos
dados `dataPublicacaoVersao` e `dataImportacaoVersao` têm domínio
`VersaoHorario` e contradomínio `xsd:dateTime`.

Os estados **Rascunho**, **Proposta**, **Em vigor** e **Arquivada**
e os tipos **Original importada**, **Variante proposta por
utilizador** e **Versão resultante de alteração aprovada** são
indivíduos controlados, enumerados em OWL com `owl:oneOf` e
explicitamente distintos dentro de cada conjunto. Isto permite
consultar e restringir vocabulários sem depender de grafias em texto.
Estado e tipo têm ligações independentes. As três referências históricas
estão **Arquivadas** no contexto local da aplicação. Esse estado
regista a decisão da importação de referência, sem inferência sobre
o estado que o horário teve no Iscte.

Transições previstas para a futura aplicação:

- Um rascunho pode ser submetido como proposta ou arquivado.
- Uma proposta pode voltar a rascunho para revisão, ser arquivada
  sem publicação ou passar a em vigor após decisão e validação.
  Uma alteração aprovada pode gerar uma nova versão derivada, com
  o tipo correspondente e referência ao pedido, conforme a política
  da aplicação.
- Uma versão em vigor passa a arquivada quando é substituída ou
  retirada. Publicação e arquivo da versão anterior pertencem à
  mesma transação quando há substituição.
- Uma versão arquivada pode ser origem de uma nova proposta.
  Preservam-se o conteúdo original e o de todas as versões publicadas.
  O histórico das transições deve guardar agente, momento e decisão,
  enquanto o estado atual pode ser atualizado.

## Identidade e garantias

A versão futura deve receber um identificador global estável, atribuído
uma única vez. Para uma nova representação, o IRI usa SHA-256 sobre o
par ordenado de IRIs persistidos da ocorrência e da versão, codificado
em JSON UTF-8. Sala, data, horas e metadados não entram no cálculo.
As representações importadas mantêm o IRI histórico, e o validador
verifica duplicação do par independentemente do formato do IRI.
Os duplicados integrais do CSV continuam a ter ocorrências distintas.
Coincidências entre cursos continuam a exigir correspondência validada.

Em OWL, uma representação tem exatamente um horário, uma versão e
uma ocorrência. Cada versão tem exatamente um horário, identificador,
estado e tipo. Admite no máximo um autor, uma origem direta, uma data
de criação, publicação e importação e um hash da fonte. A derivação
é irreflexiva. A subclasse de importação indeterminada admite zero
semestres. A cardinalidade conta indivíduos na interpretação OWL.
Os IRIs distintos nos dados operacionais são comparados explicitamente
pelo validador, sem fusão por chaves ou propriedades inversamente
funcionais. [OWL 2 Primer — igualdade e desigualdade](https://www.w3.org/TR/owl2-primer/#Equality_and_Inequality_of_Individuals)

O validador Python lê as asserções nas duas direções de relações
inversas e comunica violações por código e IRI. Verifica ligações
obrigatórias, identidade por ocorrência e versão, autoria, valores
controlados, unicidade global do identificador, origem no mesmo
horário, ciclos, coerência de horário e semestre e os limites de data
quando o calendário geral histórico se aplica. Exige um original e
admite no máximo uma versão em vigor por horário. Dois escritores
concorrentes ainda precisam de validação e escrita atómicas na futura
base de dados. Imutabilidade, publicação e histórico de transições
pertencem ao contrato transacional.

Uma alteração de data fora do semestre exige revisão explícita.
A política futura deve decidir em que contexto académico a mudança
é permitida. O validador atual sinaliza a incompatibilidade com o
calendário aplicável ou com o semestre declarado. A ocorrência
permanece a referência permanente.

## Avaliações históricas e fases seguintes

Cada avaliação deve identificar a versão com `avaliacaoDaVersao`,
a revisão dos dados de referência usados, a configuração aplicável
das regras e a data da execução. Uma atualização da sala deve gerar
uma nova revisão de referência. Os resultados históricos de avaliação
devem conservar os valores observados, incluindo a capacidade usada,
e referências a dados e regras passíveis de reprodução. Uma
reavaliação sobre dados atuais cria um novo resultado explicitamente
identificado. Em Fase 1C, a proveniência CSV identifica a origem do
horário e a auditoria operacional continua a produzir o resultado
da execução corrente. A persistência de revisões de referência e
das avaliações faz parte do trabalho seguinte.

Para o ponto 5, o par ocorrência–versão permite alinhar aulas de
duas variantes do mesmo horário. Para o ponto 7, mantêm-se
`referenteAVersao`, `afetaAula` e `versaoResultante` para ligar
pedido, base afetada e versão resultante. A Fase 1D deverá especificar
o catálogo e a configuração das regras, a comparação de qualidade e
o modelo do ciclo dos pedidos. O fluxo operacional depende dessas decisões.

## Verificação

```powershell
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py
.\.venv\Scripts\python.exe scripts\analisar_docentes.py
.\.venv\Scripts\python.exe scripts\validar_integridade_versoes.py
.\.venv\Scripts\python.exe scripts\validar_integridade_versoes.py --cenarios
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

No cenário válido, O001 tem três representações distintas. A referência
V001 fica na sala A101 às 10h–12h. V002 mantém as horas, muda para B202
e é do autor fictício A. V003 fica na A101 às 14h–16h e é do autor
fictício B. V002 e V003 derivam separadamente de V001. O validador
devolveu zero violações no cenário válido e na exportação completa.
Nos cenários negativos, os testes confirmaram a deteção de duplicação
do par ocorrência–versão, dois horários, derivação intersemestral,
ciclo, autoderivação, semestre divergente ou em falta, horário da
aula incoerente e dois estados em vigor, bem como ID ou original
duplicado, dia fora do semestre e valores fora das enumerações.

O Protégé 5.6.9 classificou com HermiT 1.4.3.456 o modelo conceptual
e o cenário de versões. A verificação direta confirmou consistência e
zero classes nomeadas insatisfazíveis nas duas cópias (478 e 570
axiomas no OWL API). Nos seis cenários de capacidade, sem sobrelotação
asserida à partida, o Drools inferiu apenas a aula de 45 inscritos para
30 lugares como sobrelotada. A consulta SQWRL devolveu essa mesma aula.
Os 1 239 axiomas inferidos incluem outros resultados OWL. As inferências
ficaram em memória.

Para repetir no Protégé, gerar as cópias com
`scripts/preparar_validacao_ontologia.py` no modo predefinido, com
`--cenarios-versoes` e com `--cenarios-swrl`. Usar HermiT nas duas
primeiras cópias e SWRLTab e SQWRLTab na terceira.
[Evidências](evidencias/fase-1c/)

O modelo contém 697 triplos, 26 classes nomeadas, 67 propriedades de
objeto, 36 de dados, 31 restrições, 30 pares inversos, uma regra SWRL e
uma consulta SQWRL. Aos 590 374 triplos populados anteriores somaram-se
143 triplos conceptuais e 36 triplos líquidos de âmbito, versões e
proveniência, totalizando 590 553. As 26 019 ligações a horários e as
26 019 ligações a versões mudaram de destino, mantendo a contagem.
Os totais de capacidade e de análise de docentes coincidiram com a
referência. Os três CSV conservaram os SHA-256 iniciais.

Passaram os 97 testes automatizados, incluindo os 82 anteriores e
15 novos. A reconciliação confirmou os IRIs das 26 019 aulas e das
26 019 ocorrências e as suas ligações. A importação integral a partir
das variantes LF e CRLF produziu grafos semanticamente equivalentes,
incluindo os nós anónimos por isomorfismo, depois de excluir exatamente
as três asserções `sha256Fonte` de proveniência binária.
[Execução dos testes](evidencias/fase-1c/execucao.txt) ·
[Reconciliação e SHA-256](evidencias/fase-1c/reconciliacao.txt)
