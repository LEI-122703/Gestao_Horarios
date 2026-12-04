# Validação e reprodução

## Qualidade dos dados de origem

Os CSV de horários e salas contêm 26 019 aulas e 131 salas no catálogo.
Das aulas, 16 não têm data, nenhuma tem data preenchida inválida e 2 254
não têm sala atribuída. Os horários referenciam 99 salas distintas. Uma
delas, `0S08`, falta no catálogo e é usada por 55 aulas. A lotação
declarada no horário conserva-se na importação. A regra de capacidade
usa os inscritos do turno e a capacidade normal conhecida no catálogo.

A auditoria de capacidade, que usa a consulta SPARQL em RDFLib, registou
**20 369 aulas conformes**, **3 341 em violação** e **2 309 indeterminadas**
(R01, uma linha por aula).
A inferência SWRL de `AulaSobrelotada` é uma prova separada no Protégé.
A [identidade e o calendário](arquitetura/arquitetura.md#identidade-das-ocorrências-e-calendário)
explicam a distribuição de 25 849 aulas em s1, 33 em s2 e 137 indeterminadas.

A análise local das 2 421 atividades de 467 docentes encontrou **712
correspondências confirmadas**, **425 ambíguas** e **1 284 sem candidato**.
Dos 759 contextos curso/UC nos horários, 417 têm confirmação e 636
têm pelo menos um candidato. A confirmação exige código e nome coerentes,
um único contexto e ano compatível. A fonte é parcial. Foram observados 506
códigos e 483 URLs de UC em falta, 987 cursos ausentes ou assinalados como
desconhecidos e três repetições da chave de associação, que foram preservadas.
O CSV descreve atividades e a associação curricular. A afetação a turnos
ou aulas exige evidência própria.

A [instalação](instalacao.md#1-preparar-o-python-e-a-exportação) gera o
relatório de dados e o CSV de capacidade em `reports/`. A análise de
docentes é feita com o comando abaixo. Os CSV em `reports/generated/`
discriminam as correspondências por atividade e a cobertura por contexto
curso/UC. Pode indicar outro destino com `--saida`.

```powershell
.\.venv\Scripts\python.exe -m scripts.analisar_docentes
```

## Resultados da auditoria integral

A campanha de referência de 4 de dezembro de 2026 partiu de `e99cf14`.
Aprovou **540 testes** sem falhas, erros ou ignorados e **11 etapas** em
**4 988,741 s**. O `unittest` mediu **1 195,262 s**. A revisão
`208bd92` na branch `goncalo` documenta a campanha. O executor e as
instruções originais ficam no arquivo externo da auditoria.

- **Integridade** — 636 365 triplos no grafo padrão, 26 019 ocorrências
  permanentes, 467 docentes, 2 421 atividades e três versões originais.
  A referência em 3030 foi consultada em leitura. Os ensaios de mutação
  decorreram em TDB2 isolados.
- **R2** — RDFLib e Fuseki produziram resultados equivalentes em 27
  combinações regra/âmbito. As revisões da R02 com 180 e 240 minutos deram
  **1 228** e **875** violações no cenário histórico s1. A regra avalia
  blocos de duração e evidencia as aulas que ficaram por agrupar. Os
  serviços registaram 12 recusas e zero tentativas de escrita histórica.
- **R5** — Duas propostas s1, com 25 849 aulas por proposta, obtiveram
  **85,873889** e **85,878121** com **91,415529%** de cobertura comum na
  política demonstrativa. Tinham, respetivamente, 3 338 e 3 337 violações
  R01, e ambas tinham 2 219 resultados indeterminados. A comparação
  persistiu o relatório sem escritas RDF.
- **R7** — Em s1, a aplicação do pedido mudou uma ocorrência e
  preservou **25 848**. A aula tinha 39 inscritos e a sala alternativa
  50 lugares. A reabertura confirmou o pedido aplicado, quatro eventos
  e a impressão digital da avaliação R01/R05/R07.
- **Recuperação** — As provas controladas verificaram uma interrupção,
  a persistência do estado incerto e a reconciliação sem repetição
  da operação. A reutilização de avaliações verificou a referência
  e o conteúdo RDF publicado.

## Instalação limpa e ensaio em s2

Uma instalação a partir de uma cópia nova foi validada no mesmo
computador, em Windows com Python 3.14.3, RDFLib 7.6.0, Flask 3.1.3,
Java 21 e Fuseki 6.3.0. A interface foi ensaiada com Playwright 1.65.3
e Chromium 159.0.8154.6.

A exportação reproduziu as contagens históricas. A validação de
docentes terminou com zero diagnósticos. Em s2 passaram a edição de
rascunho, as revisões e publicações de avaliações, a comparação parcial
e o pedido aplicado. A comparação cobriu **8 de 33** ocorrências no
critério demonstrativo. O pedido alterou uma ocorrência e preservou
32. Após a reabertura do TDB2 coincidiram o estado aplicado, os quatro
eventos e as impressões digitais das duas avaliações.

## Verificação da reorganização

A regressão da árvore reorganizada aprovou **540 de 540 testes** em
quatro processos `unittest` (501,693 s decorridos), com zero falhas,
erros ou casos ignorados. O inventário
coincide com os 540 casos da revisão de referência.

O ensaio Chromium em s2 confirmou a edição de rascunho e as violações
(R2), a comparação com cobertura de 8 em 33 ocorrências (R5) e um
pedido aplicado com quatro eventos (R7), com o trabalhador em execução.
Na interface histórica, a consulta autenticada apresentou as duas
avaliações R02. Os dois pacotes coincidiram com os grafos já publicados
em 3030, em leitura. Os 12 ficheiros migrados foram verificados por SHA-256.

## Reprodução

Na raiz do projeto, use o Python do projeto para inventariar e
executar os testes automatizados.

```powershell
.\.venv\Scripts\python.exe -c "from tests.support.verificacoes_integradas import inventory; print(len(inventory()['testes']))"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v --durations 30
```

Use a [instalação](instalacao.md) para gerar `ontology/horarios.owl`
e abrir a aplicação num TDB2 próprio. Para repetir os fluxos use
o [guião s2](guiao_demonstracao.md). Com a exportação gerada,
estes validadores verificam os contratos locais sem servidor.

```powershell
.\.venv\Scripts\python.exe -m scripts.validar_integridade_docentes
.\.venv\Scripts\python.exe -m scripts.validar_integridade_versoes
.\.venv\Scripts\python.exe -m scripts.validar_integridade_avaliacoes
.\.venv\Scripts\python.exe -m scripts.validar_integridade_pedidos
```

Para a prova OWL, gere a cópia lógica com
`python -m tests.support.preparar_validacao_ontologia`. Abra-a no Protégé
e execute HermiT. Para as regras, use uma cópia separada gerada com
`--cenarios-swrl`, execute Drools no SWRLTab e a consulta
`ConsultarAulasSobrelotadas` no SQWRLTab. A prova de seis aulas inferiu
uma aula sobrelotada e devolveu uma linha SQWRL, preservando as
asserções de classe de origem. O comando indica a localização da cópia
no diretório temporário do sistema.

As auditorias em `tests/support/` podem ser executadas separadamente.
A comparação e os pedidos exigem o histórico em leitura e cada um
usa um Fuseki novo e vazio na porta 3031, com dataset `ads-test-6b`.
Siga o procedimento de [arranque do Fuseki](instalacao.md#2-iniciar-o-servidor-fuseki)
com esse nome. Use uma pasta nova de evidências em cada ensaio.

```powershell
.\.venv\Scripts\python.exe -m tests.support.auditoria_regras --fuseki
.\.venv\Scripts\python.exe -m tests.support.auditoria_servicos
# Use um TDB2 de ensaio separado para cada um dos dois comandos.
.\.venv\Scripts\python.exe -m tests.support.auditoria_qualidade --ambito s1 --evidencias C:\Dados\ADS-Auditoria\qualidade
.\.venv\Scripts\python.exe -m tests.support.auditoria_pedidos --ambito s2 --evidencias C:\Dados\ADS-Auditoria\pedido
```

## Limites da validação

Os dados de 2022/2023 são históricos. A mancha horária institucional e
as atribuições docentes a aulas estão incompletas, pelo que as regras
correspondentes podem devolver indeterminado. A qualidade depende dos
pesos, população e cobertura. A classificação e a viabilidade são
avaliadas separadamente. A disponibilidade de salas reflete os dados
registados.

A aplicação destina-se a utilização académica local. As falhas
controladas não cobrem perda de disco ou interrupções físicas da JVM
durante um commit TDB2. Os picos de memória foram medidos por processo.
