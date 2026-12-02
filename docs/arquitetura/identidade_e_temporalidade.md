# Fase 1B — Identidade permanente das aulas e representação temporal

## Situação inicial

A auditoria partiu de `goncalo` em `45b0c7e`, confirmado também no
GitHub, e de `main` em `9ee75f9`. A árvore estava limpa.
A referência da Fase 1A tinha 452 triplos conceptuais, 20 classes,
54 propriedades de objeto, 28 de dados, 25 pares inversos e 9 restrições.

`Aula` ligava a um `Turno`, a um `Horario` e à respetiva
`VersaoHorario`. Um turno identifica o grupo de ensino de uma UC no
contexto importado. O importador mantém as ligações do turno à
`UnidadeCurricular` e, quando conhecido, ao `Curso`. A `Turma` continua
a ser um grupo de alunos ligado à aula quando a coluna está preenchida.
A chave histórica da aula usava todas as colunas, incluindo sala, data e
horas. Alterar esses valores e recalcular a chave mudaria a identidade.

## Modelo conceptual

`OcorrenciaAula` identifica a ocorrência letiva permanente. Uma `Aula`
representa essa ocorrência numa versão e continua a conter a sala, a data,
as horas e os restantes dados operacionais. Uma ocorrência admite várias
representações, cada uma com IRI próprio. `AnoLetivo` e `Semestre`
representam o contexto académico. Um horário pode ter o ano conhecido e
abranger vários semestres através das suas aulas. Por isso, o horário
agregado importado recebe o ano 2022/2023, e as aulas com base temporal
suficiente recebem diretamente o respetivo semestre.

### Propriedades de objeto

- `representaOcorrencia` liga `Aula` a `OcorrenciaAula`. A inversa é
  `temRepresentacao`.
- `temSemestre` liga `AnoLetivo` a `Semestre`. A inversa é
  `pertenceAAnoLetivo`.
- `referenteASemestre` liga `Horario` a `Semestre` quando o horário está
  circunscrito a um semestre. A inversa é `temHorario`.
- `referenteAAnoLetivo` liga `Horario` a `AnoLetivo`. A inversa é
  `temHorarioNoAno`.
- `emSemestre` liga uma representação `Aula` a `Semestre`.

Cada propriedade e cada inversa tem domínio e contradomínio declarados.
O exportador escreve uma direção de cada relação importada. A inversa
pode ser inferida por um motor OWL.

### Propriedades de dados e restrições

- `identificadorOcorrencia` é `xsd:string`, com cardinalidade exatamente
  um em `OcorrenciaAula`. `Aula` tem exatamente uma `representaOcorrencia`
  para `OcorrenciaAula` e no máximo um `emSemestre`.
- `codigoAnoLetivo` é `xsd:string`, com cardinalidade exatamente um em
  `AnoLetivo`. `Horario` admite no máximo uma ligação direta ao ano e uma
  ao semestre. Ambas são opcionais.
- `numeroSemestre` é `xsd:integer`, com cardinalidade exatamente um em
  `Semestre`. Cada semestre pertence a exatamente um `AnoLetivo`.
  `dataInicioSemestre` e `dataFimSemestre` são `xsd:date` e admitem, cada
  uma, no máximo um valor. Os limites abrangem o semestre do calendário.
  As janelas de aulas usadas na classificação são configuradas à parte.
- `sha256Fonte` é `xsd:string`, com domínio `VersaoHorario`. Na versão
  inicial, o importador regista o SHA-256 binário do CSV dos horários.
- Foram declaradas as disjunções `OcorrenciaAula`–`Aula` e
  `AnoLetivo`–`Semestre`. Existem dez restrições novas, quatro pares
  inversos novos e mais 67 axiomas na OWL API.

O OWL usa a hipótese de mundo aberto. As cardinalidades expressam o modelo
mas a importação e a reconciliação verificam explicitamente a existência e
a unicidade das ligações e identificadores. O modelo deixa por preencher
datas e classificações temporais desconhecidas.

## Atribuição e continuidade dos identificadores

1. Na primeira importação, o leitor conserva todos os campos da linha
   segundo as normalizações CSV já usadas pelo projeto. A chave permanente
   usa o SHA-256 completo dos pares coluna/valor, com as colunas ordenadas
   e codificação JSON UTF-8. Cada repetição integral recebe um ordinal
   próprio. O identificador é um literal e também faz parte do IRI.
2. O IRI da representação inicial mantém a assinatura histórica e o
   ordinal. Se dois conteúdos diferentes produzirem a mesma assinatura
   histórica, a ordem lexicográfica dos conteúdos separa os seus intervalos
   de ordinais. Assim, mudar a ordem dos registos mantém o conjunto de
   pares representação–ocorrência na importação completa. Uma amostra
   limitada continua a depender dos registos selecionados.
3. Uma variante criada futuramente recebe um novo IRI de `Aula`, ligado à
   mesma `OcorrenciaAula`. Uma alteração de sala, data ou horas conserva
   essa ligação e o identificador persistido. Os testes exercitam as três
   alterações através de representações distintas no mesmo grafo.

Os três duplicados integrais adicionais foram preservados. Como são
indistinguíveis pelo conteúdo, o ordinal preserva a multiplicidade.
Também não se fundem aulas de cursos diferentes apenas por coincidirem
a UC, o turno, a sala ou o horário. Uma designação com vários cursos
continua a ser representada de acordo com o registo de origem.

A reimportação dos mesmos registos reproduz a identidade inicial.
Para um CSV externo alterado, os identificadores são sementes de uma
nova importação. Uma correspondência entre versões de ficheiros requer
uma chave persistida ou validação explícita. A ordem das linhas pode
mudar sem alterar o conjunto de chaves. A reordenação altera o SHA-256
canónico e exige confirmação da associação ao calendário.

## Calendário letivo e dados reais

O ficheiro `knowledge/calendario_iscte_2022_2023.json` associa o calendário
geral ao SHA-256 canónico do CSV histórico. A classificação considera a data de início
da aula. Atribui o semestre somente dentro do período de aulas do calendário,
excluindo as interrupções. Datas em avaliações, na época especial, fora dos
períodos de aulas, inválidas ou ausentes ficam indeterminadas. Um ficheiro
externo sem calendário associado também fica sem classificação temporal.
O leitor aceita datas textuais nos formatos já suportados e números de
série Excel positivos e inteiros. Um número de série fracionário no
campo `Dia` é tratado como data inválida.

O 1.º semestre decorre de 1 de setembro de 2022 a 28 de janeiro de 2023,
com período máximo de aulas até 17 de dezembro. O 2.º decorre de
30 de janeiro a 1 de julho de 2023, com aulas até 27 de maio. A configuração
regista separadamente as interrupções, avaliações e época especial.
[Calendário letivo do Iscte, secção 2022–2023](https://area-estudante.iscte-iul.pt/contents/estudantes/informacao-academica/calendarios/1172/calendario-letivo) ·
[Orientações Pedagógicas do Iscte, calendário de 2022–2023](https://www.iscte-iul.pt/assets/files/2022/12/07/1670427928729_Pedagocical_Guidelines.pdf#page=19)

O CSV tem 13 colunas, sem ano letivo ou semestre explícitos. Observam-se
26 003 datas válidas, em 142 dias de 2 de setembro de 2022 a 7 de junho de
2023. Há 16 registos sem data e zero datas inválidas.

- **2022** — setembro 5 340, outubro 8 668, novembro 9 127 e dezembro 2 718.
- **2023** — janeiro 107, fevereiro 20, março 13, abril 9, maio 0 e junho 1.
- **Semestre** — 25 849 no primeiro, 33 no segundo e 137 indeterminados.
  Destes últimos, 105 recaem nos períodos gerais de avaliações, 16 em
  interrupções letivas e 16 têm a data em falta.
- **Lacunas de pelo menos sete dias** — 23 de dezembro de 2022 a 1 de janeiro
  de 2023, 25 de março a 4 de abril e 21 de abril a 6 de junho de 2023.
  São lacunas da amostra observada. O calendário geral não estabelece que
  uma linha nestes períodos seja uma avaliação, nem confirma o calendário
  particular de cada curso ou o semestre curricular da sua UC.

O [relatório de qualidade](../../reports/qualidade_dados.md) é regenerado
pelo importador e apresenta a distribuição e as lacunas.

## Reconciliação, testes e motores

Foram reconciliados 26 019 registos com 26 019 `Aula` e 26 019
`OcorrenciaAula`. Todos os IRIs históricos de `Aula` permaneceram
presentes. Foram preservadas as lacunas de sala e data e as asserções
anteriores sem nós anónimos na exportação de referência. Os testes
existentes verificam separadamente o conhecimento com nós anónimos,
incluindo as estruturas SWRL e SQWRL.

A exportação passou de **460 294** para **590 374** triplos, um aumento de
**130 080**. A diferença compreende 102 triplos conceptuais, 104 076 triplos
de identidade (quatro por ocorrência), 25 882 ligações de aulas a semestres,
19 triplos do calendário e 1 de proveniência da versão inicial.
Mantiveram-se 20 369 aulas conformes, 3 341 violações de capacidade e 2 309
indeterminadas. A análise de docentes manteve 2 421 registos e 467 docentes,
com 712 correspondências confirmadas, 425 ambíguas e 1 284 não encontradas.

Foram executados os três comandos de importação, análise de docentes e
`unittest discover -s tests -v` com Python 3.14.3 e RDFLib 7.6.0.
Passaram **78 testes** em 98,499 s, incluindo os 70 existentes e oito
novos. O teste estrutural de `Aula` conserva as asserções anteriores e
verifica também as cardinalidades de ocorrência e semestre. Os testes
novos cobrem domínios, contradomínios, inversas, restrições, reimportação,
ordem, colisões, duplicados, alterações de sala, data e horas, fronteiras
letivas, datas em falta ou inválidas e CSV externos. Uma comparação por
isomorfismo RDF confirmou que os 452 triplos conceptuais anteriores,
incluindo as estruturas das regras, permanecem no modelo.

Reutilizou-se o procedimento da Fase 1A no Protégé 5.6.9. O HermiT
1.4.3.456 classificou em 127 ms a cópia lógica de 413 axiomas. A verificação direta
via OWL API devolveu consistência e zero classes nomeadas insatisfazíveis.
No SWRLTab 2.0.10, o Drools executou as regras sobre os seis cenários de
lotação, todos inicialmente sem `AulaSobrelotada`. O painel registou
882 axiomas inferidos, incluindo as inferências OWL do motor. A consulta
`ConsultarAulasSobrelotadas` devolveu apenas `aula-demo-sobrelotada`,
com 45 inscritos para 30 lugares. As restantes aulas ficaram fora da
consulta, incluindo a aula sem capacidade conhecida. Houve uma segunda
execução direta do Drools e da consulta em JARs da mesma versão do
SWRLTab. As inferências ficaram em memória.

### SHA-256 dos CSV antes e depois

```text
7ec3e6a523679a42ca521929b2e402028ddb101d37f51ec9f434c04a1ebfac80  data/sample/horarios.csv
6d9227691d4dff5491762ef2432bfdbc977c06ce72ab62ff559c7bee1430fa921  data/sample/salas.csv
e1eef16d860d14689a485e61a9cfabf8488dc2d569e467e69831d5f837f438b5  data/scraped/docentes_uc_parcial.csv
```

## Fase 1B.1 — Reprodutibilidade do calendário

A auditoria independente detetou que a seleção do calendário comparava
o SHA-256 binário do CSV com o da variante CRLF. Reproduziu-se a falha
com o seletor e a configuração do ZIP da Fase 1B. A variante LF tinha
os mesmos registos e ficava sem calendário porque os bytes diferiam.
A configuração passou a guardar `sha256_horarios_canonico`.
O importador calcula esse valor substituindo apenas cada sequência
CRLF por LF. A comparação preserva a codificação e o BOM, os CR
isolados, os espaços, os valores, as colunas e a ordem das linhas.
`sha256Fonte` continua a guardar o SHA-256 binário da origem efetiva.

```text
CRLF binário  7ec3e6a523679a42ca521929b2e402028ddb101d37f51ec9f434c04a1ebfac80
LF binário    b734574dcac8ea5a88c14b883bd4bf71459c5ff22ef6fcb0e655b75b7b83a72a
Canónico      b734574dcac8ea5a88c14b883bd4bf71459c5ff22ef6fcb0e655b75b7b83a72a
```

Os 78 testes existentes passaram sem alterações, juntamente com quatro
novos testes de regressão. A suite executou 82 testes em 99,993 s. A
análise de docentes manteve 2 421 registos e 467 docentes, com 712
correspondências confirmadas, 425 ambíguas e 1 284 não encontradas.

As importações completas foram executadas em dois diretórios
temporários, cada um com a sua cópia do CSV e as suas próprias saídas.
Em ambas as variantes observaram-se 26 019 aulas e 26 019 ocorrências
distintas, 25 849 aulas no primeiro semestre, 33 no segundo e 137 com
semestre indeterminado. Mantiveram-se as 16 aulas sem data. A auditoria
de capacidade teve 20 369 conformes, 3 341 violações e 2 309 resultados
indeterminados nas duas variantes.

Cada exportação tem 590 374 triplos. Retirando apenas a asserção
`sha256Fonte`, os grafos são isomorfos, incluindo os nós anónimos
do modelo. Isto confirma a identidade dos IRIs das aulas e das
ocorrências e das respetivas classificações. A secção temporal do
relatório de qualidade é igual. Os três CSV e o modelo conceptual
conservaram os bytes originais. O modelo tem 554 triplos.
[Registo da comparação integral](evidencias/fase-1b.1/comparacao-lf-crlf.txt)

## Enquadramento e preparação da Fase 1C

No ponto **2**, a importação associa cada registo à identidade permanente
e a validação de capacidade continua a operar sobre a representação.
No ponto **5**, a ligação à ocorrência permite alinhar representações
entre versões para futuras comparações. No ponto **7**, um pedido poderá
identificar a representação afetada e conservar a referência à ocorrência
ao aplicar a mudança numa nova versão.

Ficam para a fase de versões a geração dos IRIs das novas representações,
a gravação da versão de origem, a validação explícita de uma representação
por ocorrência em cada versão e a política de atualização temporal se
uma alteração cruzar períodos académicos. A reconciliação entre CSV
externos, os calendários por curso e a integração de docentes aguardam
evidência ou decisões específicas.
