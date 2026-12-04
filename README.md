# ADS — gestão de horários orientada pela ontologia

`ontology/modelo.owl` é a única fonte de verdade da ontologia conceptual.
É mantido e editado diretamente no Protégé. Python lê o ficheiro, acrescenta
indivíduos dos CSV numa cópia em memória e guarda `ontology/horarios.owl`.
A importação nunca escreve o modelo conceptual.

Em versões anteriores, Python compunha o modelo a partir de fontes Turtle.
Esse modelo foi depois corrigido e validado no Protégé, conforme confirmado
pelo utilizador. Esta refatoração adota esse OWL como fonte de verdade,
preservando a história de desenvolvimento do projeto.

## Estrutura e responsabilidades

```text
ontology/
  modelo.owl                  Modelo conceptual mantido no Protégé
  horarios.owl                Modelo e indivíduos reais; saída gerada
scripts/
  modelo_ontologia.py          Leitura do modelo e utilitários RDF/identificadores
  gerar_ontologia.py           Importação dos CSV e escrita de horarios.owl
  calendario_letivo.py         Classificação temporal dos horários de origem conhecida
  versoes_horarios.py          Identidade e âmbitos das versões
  validar_integridade_versoes.py  Validação operacional de versões
  validar_integridade_avaliacoes.py  Validação de revisões, resultados e métricas
  cenarios_avaliacao.py        Cenários isolados de regras e qualidade
  validar_integridade_pedidos.py  Validação do ciclo e da aplicação de pedidos
  cenarios_pedidos.py         Cenários isolados de mudanças de sala
  cenario_integrado.py        Cenário isolado dos pontos 2, 5 e 7
  validar_capacidade.py        Auditoria SPARQL, evidências e relatórios
  docentes_iscte.py            Recolha independente de atividades letivas
  analisar_docentes.py         Qualidade e correspondência dos CSV locais
  auditar_integracao_docentes.py  Reconciliação e cobertura temporal
  importar_docentes.py         Importação histórica de atividades docentes
  preparar_validacao_docentes.py  Cópia lógica para validação no Protégé
  validar_integridade_docentes.py  Integridade do snapshot docente
  consultar_dados.py           Consultas SPARQL locais
knowledge/
  calendario_iscte_2022_2023.json  Calendário e SHA-256 canónico do CSV histórico
  consultas/                   Auditoria de capacidade e nove consultas da Fase 2
data/sample/
  horarios.csv                26 019 registos reais de aulas
  salas.csv                   Catálogo de 131 salas
data/scraped/
  docentes_uc_parcial.csv      Recolha fornecida, preservada sem alterações
tests/
  test_ontologia.py            Regressões do modelo, importação e auditoria
  test_docentes.py             Regressões da recolha e análise local
  test_identidade_temporalidade.py  Identidade, versões e fronteiras do calendário
  test_versoes_horarios.py      Integridade, derivação e reconciliação de versões
  test_regras_e_qualidade.py    Regras, avaliações, histórico e comparabilidade
  test_pedidos_alteracao.py     Pedidos, alternativas, decisões e revalidação
  test_auditoria_integrada.py   Regressões da consolidação e validação transversal
  test_importar_docentes.py     Integração e proveniência docente
  test_consultas_docentes.py    Consultas e integridade docente
reports/
  qualidade_dados.md           Qualidade dos horários e salas
  docentes_qualidade_correspondencias.md  Qualidade e correspondência de UCs
  generated/                  CSV de resultados regeneráveis, ignorados pelo Git
```

Existem exatamente dois OWL finais. São autónomos, sem `owl:imports`, com o IRI
`https://example.org/ads/iscte` e o vocabulário `https://example.org/ads/iscte#`.
Abrir as versões separadamente no Protégé, pois partilham a identidade da ontologia.

`load_model()` lê o RDF/XML existente. Se faltar, termina com erro, sem criar
um modelo alternativo. O importador não declara classes, propriedades, axiomas
ou regras. `make()` rejeita classes não declaradas no modelo carregado.
RDFLib é a única dependência obrigatória. `requirements.txt` identifica também
`lxml` como opcional, usado apenas para novas recolhas de docentes.

Foram removidas as funções de geração/composição conceptual e as fontes
redundantes `knowledge/modelo.ttl` e `knowledge/regras_consultas.ttl`.
A consulta `.rq` foi mantida: audita dados e não define ou reconstrói o modelo.
Os CSV de origem em `data/` são entradas; os relatórios são resultados derivados.
Os Markdown de análise mantêm-se em `reports/` e os CSV de resultados ficam
em `reports/generated/`. Não se editam estes CSV para alterar os dados ou o modelo.

Antes da remoção, foram comparados classes, propriedades, hierarquias, inversas,
restrições, regras, rótulos e comentários. A comparação considerou a renomeação
da UC já validada, os nós anónimos das regras, a orientação equivalente de
inversas/disjunções e os literais de texto guardados pelo Protégé. O OWL inclui
ainda declarações de datatype `xsd:date` e `xsd:time` acrescentadas na gravação.

Havia uma diferença documental anterior: o backlink
`regra-aula-sobrelotada rdfs:seeAlso regra-capacidade-normal` estava guardado
num nó anónimo separado, em vez de ligado ao nó da regra. A indicação original
fica registada aqui. O OWL validado, incluindo esse metadado anónimo, foi
mantido exatamente como estava e é copiado integralmente para a saída.

## Modelo conceptual

O modelo contém 43 classes de domínio, 127 propriedades de objeto, 98 de
dados, 40 pares de propriedades inversas e 139 restrições (Fase 2). `UnidadeCurricular`, `Turno` e `Aula` distinguem UC, grupo de ensino
e representação de uma ocorrência letiva e são classes disjuntas.
`Turma` representa um grupo de alunos.

`Professor` e `ResponsavelHorario` são subclasses de `Pessoa` e podem coincidir.
Os docentes têm `nomePessoa` e `identificadorPessoa`. As relações distinguem
associação à UC (`associadoAUnidade`), coordenação (`coordenaUnidade`), lecionação
de turnos (`lecionaTurno`) e de aulas concretas (`leciona`). Coordenação implica
associação, sem implicar lecionar todas as aulas.

A propriedade `temUnidadeExecucao` continua declarada no modelo validado, com
Range `UnidadeCurricular` e inversa `integraCurso`. O importador respeita esse
IRI. `pertenceACurso` e `eDeUnidade` ligam turnos a cursos e UCs, com inversas.
As salas conservam capacidades normal/exame, características e localização.

`Horario` e `VersaoHorario` são distintos. `pertenceAVersao` associa aulas a
versões e `derivaDeVersao` relaciona versões. Cada `Aula` liga-se a uma
`OcorrenciaAula` permanente através de `representaOcorrencia`. Uma nova
representação pode alterar sala, data e horas conservando essa ligação.
O ano letivo de 2022/2023 tem dois horários semestrais e um âmbito
de importação indeterminado, cada um com a sua versão original
arquivada. As aulas classificadas pela data ligam-se ao horário do
semestre correspondente. A proveniência de cada versão identifica o CSV
e referencia o IRI agregado anterior. A estratégia temporal consta de
[Identidade e temporalidade](docs/arquitetura/identidade_e_temporalidade.md)
e a migração de [Modelo de versões](docs/arquitetura/modelo_versoes_horarios.md).

Na importação, `sha256Fonte` regista o SHA-256 dos bytes efetivamente
lidos. O calendário histórico usa um SHA-256 canónico calculado após
converter apenas os finais de linha CRLF em LF. Assim, as duas variantes
recebem a mesma classificação. Alterações em campos, espaços, colunas
ou na ordem dos registos alteram o hash canónico e exigem nova validação
da origem. Os resultados da reprodução constam das
[evidências de validação](docs/arquitetura/evidencias/).

`AvaliacaoQualidade` associa
versão, critério e valor decimal. `PedidoAlteracao` representa aula/versão,
sala pretendida, solicitante, motivo, estado, decisão, justificação, datas,
decisor e versão resultante. Estas declarações não executam um fluxo de aprovação.

As restrições incluem:

```text
Aula SubClassOf temTurno some Turno
Aula SubClassOf pertenceAHorario exactly 1 Horario
Aula SubClassOf pertenceAVersao exactly 1 VersaoHorario
Aula SubClassOf ocorreEm only Sala
Aula SubClassOf ocorreEm max 1 Sala
Aula SubClassOf representaOcorrencia exactly 1 OcorrenciaAula
Aula SubClassOf emSemestre max 1 Semestre
Sala SubClassOf localizadaEm some Edificio
Turno SubClassOf eDeUnidade some UnidadeCurricular
```

Cada avaliação tem exatamente uma versão, um critério e um valor. Não se exige
sala para todas as aulas. Sob a Open World Assumption, uma relação ausente não
prova automaticamente inconsistência. Domain/Range permitem inferir tipos;
não são campos obrigatórios. RDFLib não materializa as inversas automaticamente.

O modelo conceptual contém o catálogo de nove regras e oito critérios,
incluindo `regra-capacidade-normal`, e vocabulários controlados. As
aulas e salas são dados importados ou de validação. As configurações,
pesos e execuções fictícias aparecem apenas nas cópias de validação.

A Fase 1D separa a identidade das regras das suas revisões, as execuções
dos resultados e os critérios permanentes dos pesos por política.
Consultar o [modelo de regras e qualidade](docs/arquitetura/modelo_regras_e_qualidade.md)
para o catálogo, a cobertura, a comparabilidade e o histórico.

A Fase 1E modela a mudança de sala de uma ocorrência, da submissão
à análise, decisão e eventual aplicação numa nova versão. Consultar o
[modelo de pedidos, UML e BPMN](docs/arquitetura/modelo_pedidos_alteracao.md)
para a proveniência, verificação de alternativas e revalidação.

A Fase 1F auditou a ontologia e a exportação, reproduziu a instalação
limpa e testou um cenário transversal dos pontos 2, 5 e 7. A
[validação final](docs/arquitetura/validacao_final_ontologia.md) regista
as correções, a limitação de datatypes no perfil OWL 2 DL dos grafos
populados e o plano da fase seguinte. Consultar também o
[UML global](docs/arquitetura/uml_dominio.md) e a
[matriz de rastreabilidade](docs/arquitetura/matriz_rastreabilidade.csv).

## Importar e testar

Os testes que verificam `.gitignore` requerem o executável Git no `PATH`.

Na raiz, preparar o ambiente em PowerShell se necessário:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Com `modelo.owl` já existente e guardado no Protégé:

```powershell
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py --docentes data\scraped\docentes_uc_parcial.csv
.\.venv\Scripts\python.exe scripts\validar_integridade_versoes.py
.\.venv\Scripts\python.exe scripts\validar_integridade_avaliacoes.py
.\.venv\Scripts\python.exe scripts\validar_integridade_pedidos.py
.\.venv\Scripts\python.exe scripts\validar_integridade_docentes.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

O comando importa as 26 019 aulas, as respetivas identidades permanentes e
as salas, materializa evidências da auditoria e escreve `horarios.owl` e os
relatórios seguintes:

- `reports/qualidade_dados.md`: qualidade dos CSV, lacunas e resumo da auditoria.
- `reports/generated/violacoes_capacidade.csv`: todas as aulas e o seu resultado,
  incluindo conformes e indeterminadas, apesar do nome histórico do ficheiro.
- `reports/generated/capacidade_teste.csv`: amostra e cenários controlados.

O modelo conceptual é uma entrada, nunca uma saída Python.
A ordem dos triplos e os nomes dos nós
anónimos da saída podem variar; o conhecimento e os identificadores mantêm-se.

Para escolher entradas e a amostra usada apenas no relatório de teste:

```powershell
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py `
  --horarios data\sample\horarios.csv --salas data\sample\salas.csv --amostra 100
```

`--amostra` não limita os dados de `horarios.owl`. A amostra e os seis cenários
de regressão ficam só em memória, sendo usados em
`reports/generated/capacidade_teste.csv`.
Para executar apenas os três exemplos iniciais:

```powershell
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py --so-cenarios
```

Este modo lê o modelo existente, não lê CSV e não escreve OWL. Verifica 20/30
(conforme), 45/30 (violação, excesso 15) e 40 inscritos sem capacidade
(indeterminado). Outros testes cobrem igualdade, ausência de inscritos e de sala.
Substitui apenas o CSV de teste pelos três exemplos; a importação normal volta
a gerar a amostra e os seis cenários.

Os testes validam RDF/XML, vocabulário, inversas/disjunções em qualquer orientação
equivalente, restrições, listas e argumentos SWRL/SQWRL, modelo sem dados,
ausência de reconstrução automática, preservação byte a byte do modelo e
igualdade integral do conhecimento na saída. Também verificam edições numa
cópia temporária, as 26 019 aulas, IDs, atributos, duplicados, lacunas,
relatórios e evidências. Não dependem de Turtle ou geração conceptual e
não executam um reasoner OWL/SWRL. As cópias de teste não alteram o modelo real.

Na refatoração anterior da leitura do modelo, os 43 testes passaram. O SHA-256 do modelo permaneceu igual
ao valor registado antes da importação completa; os CSV e os relatórios
existentes conservaram o seu conteúdo.

## Manter e consultar no Protégé

1. Abrir `modelo.owl`, editar classes, propriedades, axiomas e regras e guardar
   em RDF/XML. A próxima importação lê diretamente essa versão.
2. Em **Entities > Classes**, consultar **SubClass Of** e **Disjoint With** de
   `Aula`, `Sala` e `Turno`, e as hierarquias de pessoas, violações e versões.
3. Em **Object properties**, consultar Domain, Range e **Inverse Of**, por
   exemplo `ocorreEm`/`recebeAula`. Em **Data properties**, consultar capacidades,
   inscritos, datas e horas com os respetivos tipos XSD.
4. Abrir `horarios.owl` separadamente para consultar `Aula`, `Sala` e
   `ViolacaoCapacidade` em **Individuals by class**. Manter as edições
   conceptuais em `modelo.owl`, que alimenta cada importação.

Para validar a lógica e reproduzir os cenários sintéticos, gerar as cópias
a partir da raiz do repositório.

```powershell
.\.venv\Scripts\python.exe scripts\preparar_validacao_ontologia.py
.\.venv\Scripts\python.exe scripts\preparar_validacao_ontologia.py --cenarios-swrl
```

O primeiro comando devolve `validacao-hermit.owl`, com os axiomas
OWL e sem regras SWRL/SQWRL. Abrir a cópia e usar **Reasoner >
HermiT > Start reasoner**, selecionando o HermiT antes de iniciar.
O segundo devolve `cenarios-swrl.owl`, com as regras e seis aulas
sintéticas. Usar **SWRLTab > OWL+SWRL->Drools > Run Drools** e,
em **SQWRLTab**, executar `ConsultarAulasSobrelotadas`.
As cópias ficam em `tmp/validacao-ontologia/`, ignorada pelo Git.

Com `--cenarios-versoes`, o mesmo script prepara uma cópia lógica
para o HermiT com uma versão original e duas propostas fictícias.
`scripts/validar_integridade_versoes.py --cenarios` verifica as
asserções dessas versões. O validador devolve um código de saída
diferente de zero quando encontra violações e deixa o grafo intacto.

Para a Fase 1D, `--cenarios-avaliacoes` prepara a cópia lógica de
revisões e avaliações para HermiT. O validador de avaliações aceita
`--cenarios` e `--cenarios-invalidos`. O segundo modo deve devolver
código de saída 1 e mostrar os diagnósticos.

Para a Fase 1E, `--cenarios-pedidos` prepara a cópia lógica do ciclo
do pedido para HermiT. O validador de pedidos aceita `--cenarios` e
`--cenarios-invalidos`. A importação regular permanece sem pedidos fictícios.

`--cenario-integrado` produz uma cópia lógica com versões, avaliações
e um pedido de sala. Usar `python scripts/analisar_docentes.py` para
reproduzir a análise local a partir dos CSV. Gerar `horarios.owl`
antes da descoberta integral dos testes numa instalação limpa.

A regra `ClassificarAulaSobrelotada` infere sobrelotação quando os
inscritos excedem a capacidade normal. O HermiT rejeita os átomos
`swrlb:greaterThan` e `sqwrl:select` durante a normalização.
A consistência dos axiomas OWL e a conformidade operacional são
verificações distintas. A auditoria SPARQL/Python distingue ainda
os casos indeterminados. Os passos completos, o inventário e os
resultados da execução encontram-se na
[auditoria da Fase 1A](docs/arquitetura/auditoria_ontologia.md).

## Auditoria e dados preservados

A auditoria RDFLib executa `knowledge/consultas/capacidade.rq` e produz
**Conforme**, **Violação** ou **Indeterminado**. A consulta compara inscritos
com capacidade normal; Python identifica ausências, ambiguidades e valores
inválidos e apresenta os resultados. Não escreve tipos `AulaSobrelotada`.
É uma auditoria dos dados disponíveis, distinta da inferência SWRL positiva.
Ao mudar a política no Protégé, rever também a consulta operacional e os testes.

As violações são indivíduos `ViolacaoCapacidade`, separados das aulas/salas,
com aula, sala, regra, inscritos, capacidade, excesso e descrição. O recálculo
é idempotente e dados insuficientes não geram violações. Para recalcular só
o relatório:

```powershell
.\.venv\Scripts\python.exe scripts\validar_capacidade.py
```

São **20 369 conformes**, **3 341 violações** e **2 309 indeterminados**:
2 254 aulas sem sala e 55 na sala `0S08`, sem capacidade conhecida. Há 132 salas
distintas e 16 aulas sem data. `lotacaoReportada` conserva o campo `Lotação`,
sem substituir a capacidade desconhecida. Ver [qualidade dos dados](reports/qualidade_dados.md).

UCs e turnos usam hashes do contexto original. As aulas usam um hash de todas
as colunas e um sufixo para preservar linhas duplicadas. Os indivíduos UC
mantêm o prefixo histórico `unidadeexecucao-` para conservar os IRIs, mas têm
o tipo atual `UnidadeCurricular`. A coluna original e `unidade_execucao` nos
relatórios também se mantêm; não são referências a uma classe antiga.
Nenhuma lacuna é preenchida por suposição.

## Docentes: recolha e análise separadas

O script e o CSV fornecidos foram integrados em `scripts/docentes_iscte.py`
e `data/scraped/docentes_uc_parcial.csv`. O CSV é uma cópia integral do original.
Os scripts de recolha e análise continuam independentes de RDFLib.
A Fase 2B introduz a importação histórica opcional, sem relações de lecionação.
Para gerar a exportação integrada de referência da Fase 2:

```powershell
python scripts\gerar_ontologia.py --docentes data\scraped\docentes_uc_parcial.csv
```

Sem `--docentes`, mantém-se a exportação anterior, só de horários e salas.
Ver [integração de docentes](docs/arquitetura/integracao_dados.md).

Na Fase 2C foram introduzidas nove consultas SELECT e uma validação local
específica do snapshot histórico. Depois de gerar com `--docentes`:

```powershell
python scripts\validar_integridade_docentes.py
python scripts\consultar_dados.py docentes --limite 5
python scripts\consultar_dados.py --help
```

As consultas de horários exigem `--versao` com o IRI completo da versão.
Os parâmetros de docentes/UCs são IRIs, não nomes. Não existem atribuições
letivas inventadas. A descrição completa das consultas e do contrato de
integridade está no documento de integração.

Para analisar apenas os ficheiros locais, sem rede e sem instalar `lxml`:

```powershell
.\.venv\Scripts\python.exe scripts\analisar_docentes.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_docentes.py -v
```

O analisador produz:

- `reports/generated/correspondencias_docentes_uc.csv`: uma linha por registo recolhido,
  com estado, motivo e candidatos; só os confirmados têm um alvo selecionado.
- `reports/generated/cobertura_docentes_uc.csv`: uma linha por contexto curso/UC dos horários.
- `reports/docentes_qualidade_correspondencias.md`: qualidade, critérios,
  proveniência, cobertura e recomendações para uma integração futura.

Na amostra fornecida há 2 421 registos de 467 identificadores de docentes,
todos referentes a 2022/2023. A análise encontrou **712 correspondências
confirmadas nos CSV**, **425 ambíguas** e **1 284 não encontradas**.
São 417 das 759 UCs dos horários com correspondência confirmada.

Confirmada exige código e nome concordantes, um único contexto e ano compatível.
Os códigos dos horários são derivados apenas de padrões explícitos nos turnos;
os códigos do Fénix são evidência auxiliar e podem corresponder a outra edição.
Nome isolado, siglas de curso sem reconciliação e candidatos múltiplos não
produzem associações automáticas. Códigos alfanuméricos conservam os prefixos;
só códigos totalmente numéricos perdem zeros à esquerda para comparação.

Para a correspondência de docentes, este script infere o ano das datas
usando setembro–agosto. A classificação por calendário na ontologia é
independente. O CSV dos horários não identifica o semestre curricular da
oferta. Confirmar a UC não confirma a afetação do docente a um turno/aula.
A cobertura global de docentes é indeterminada: o CSV parcial não inclui o
universo esperado de perfis ou o log da recolha. Os registos não encontrados
podem referir UCs fora do recorte dos horários, sem serem erros.

Os testes de docentes cobrem normalização, códigos/URLs, duplicados, campos
ausentes, identificadores, anos, ambiguidades, cobertura, caminhos e resultados
reproduzíveis. Incluem a verificação de que os CSV de origem e os dois OWL
permanecem inalterados. Não fazem pedidos HTTP.
Nesta integração foram executados e aprovados os 19 testes de `test_docentes.py`.

### Recolha futura, não executada nesta fase

O scraper requer a dependência opcional `lxml`. A análise local e os restantes
scripts do projeto não dependem dela. Quando se pretender autorizar nova recolha:

```powershell
.\.venv\Scripts\python.exe -m pip install lxml
.\.venv\Scripts\python.exe scripts\docentes_iscte.py --ano 2022/2023
```

Os caminhos relativos são resolvidos a partir da raiz do projeto, mesmo que
o comando seja iniciado noutra pasta. Por omissão, a saída é
`data/scraped/docentes_uc_recolha.csv` e a cache HTML fica em
`data/scraped/.cache_docentes_iscte/`. `--saida` e `--cache` permitem mudá-los.
A saída parcial recebe o sufixo `_parcial`; estes nomes não substituem o CSV
fornecido por omissão. O modo `--docente URL` limita a recolha aos perfis indicados.
O script mantém a verificação de `robots.txt`, o intervalo entre pedidos e a cache.
`--help` funciona sem `lxml` e não inicia recolha.

Para analisar futuramente uma nova recolha em separado, indicar o seu ficheiro
e uma pasta de relatório própria, por exemplo:

```powershell
.\.venv\Scripts\python.exe scripts\analisar_docentes.py `
  --docentes data\scraped\docentes_uc_recolha.csv --saida reports\docentes_nova_recolha
```

`--saida` escolhe a pasta do Markdown; os dois CSV são escritos na sua subpasta
`generated/`, criada automaticamente. Não altera os dados de origem nem os OWL.

A integração histórica da Fase 2B conserva todos os registos, usando o
identificador/perfil de origem das pessoas, nunca apenas o nome. Apenas as
correspondências reconciliadas apontam para as UCs locais; as restantes
atividades conservam a evidência sem ligação curricular automática. Não
materializa associações ou coordenações atemporais nem `lecionaTurno` ou `leciona`.
A confirmação oficial das afetações letivas continua indisponível.

## Regenerar relatórios e ficheiros locais

Os dois comandos seguintes regeneram todos os relatórios a partir dos dados
existentes, sem executar scraping. A importação também atualiza `horarios.owl`:

```powershell
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py --docentes data\scraped\docentes_uc_parcial.csv
.\.venv\Scripts\python.exe scripts\analisar_docentes.py
```

Para recalcular só o CSV completo de capacidade, a partir de `horarios.owl`,
usar `scripts\validar_capacidade.py`. A saída predefinida é
`reports/generated/violacoes_capacidade.csv`; `--saida` permite outro destino.
Os Markdown são regenerados pelos dois comandos acima, sem manter contagens
manualmente. O scraping, a análise local e a importação continuam independentes.

Os quatro CSV gerados não são versionados. Os relatórios Markdown e os CSV
de origem são preservados. `.venv/`, `__pycache__/`, caches do scraper e
ficheiros temporários também são ignorados pelo Git; os ficheiros locais
existentes não são eliminados. Se o ambiente já existir, pode ser reutilizado.

## Próximas fases

O requisito 2 tem o motor de nove regras e as avaliações versionadas e persistentes validados; faltam os serviços de consulta/atualização autorizada e a interface.
O requisito 5 precisa de métricas, preferências, pesos e comparação efetiva de
versões. O requisito 7 precisa de estados/transições, autorizações, análise de
impacto e aplicação de pedidos com novas versões e histórico. A criação de
novas versões deverá conservar o identificador permanente da ocorrência.
A correspondência entre CSV externos requer uma chave persistida ou
reconciliação validada.

A Fase 2 está concluída e publicada em `96f4d7e` (154 testes aprovados). Os dados de
scraping são incluídos na exportação de referência com `--docentes`, preservando
a informação histórica e os casos por reconciliar. Não há novas interfaces
ou bases de dados nesta fase.
Os CSV foram preservados. `horarios.owl` continua excluído do Git por ser uma
saída integral gerada; `modelo.owl` é o modelo conceptual a manter e versionar.
Nenhum script faz commit, push ou alterações ao histórico Git.

## Base de dados RDF (Fase 3)

Consultar [instalação e cliente Fuseki](docs/arquitetura/base_dados_rdf.md).
Com o servidor local em execução e o snapshot inicial carregado:

```powershell
python scripts\consultar_dados.py docentes --fuseki --limite 5
python scripts\verificar_consultas_fuseki.py
```

Sem `--fuseki`, o modo local RDFLib permanece disponível. O cliente é de
leitura por defeito; a atualização interna explícita não constitui uma
autorização de negócio. Não expor a base de dados à rede. Não repetir a carga
inicial sobre dados existentes.

### Validação do armazenamento (Fase 3D)

Com o snapshot inicial carregado, sem outros operadores a escrever:
`python scripts/validar_persistencia_fuseki.py --preparar`, reiniciar o servidor
com o mesmo diretório TDB2, depois
`python scripts/validar_persistencia_fuseki.py --confirmar`.
Ver [procedimento e condições de segurança](docs/arquitetura/base_dados_rdf.md).
Não repetir a preparação nem apagar o token se houver erro. O ensaio não
escreve no grafo padrão e compara 15 conjuntos de resultados entre motores.

A Fase 3 foi validada no Fuseki 6.3.0 com TDB2: escrita isolada,
indisponibilidade controlada, reinício, 15 conjuntos de resultados equivalentes
e limpeza do grafo de teste. Os 170 testes de regressão passaram (223,611 s).
O grafo padrão conserva os 636 365 triplos de referência e os CSV/modelo OWL
não apresentam alterações no Git. Consultar o [registo local](docs/arquitetura/evidencias/fase-3d/execucao-local.txt).
A ordenação direta de `xsd:time` funcionou no Fuseki, mas não nos testes RDFLib;
preferir Python ou comparação portável de `xsd:dateTime` para intervalos locais.
Não estão validados backup/restauro perante perda de disco, concorrência nem
autorização de negócio. O ensaio 3D exige ausência de grafos nomeados; não o repetir no dataset que já contém avaliações publicadas.

## Motor de regras e avaliações persistentes (Fase 4)

Fase 4 concluída e validada localmente em 03-12-2026: 243 testes
(309,173 s), quatro validadores com zero diagnósticos e 27 combinações
regra/âmbito equivalentes em RDFLib e Fuseki, sobre 26 019 aulas.
O motor suporta nove regras e os quatro estados de avaliação; a R08 e a R09
ficam indeterminadas nos dados históricos, mas foram demonstradas com dados
sintéticos. Não se inferem atribuições docentes nem mancha institucional.

```powershell
$v = "https://example.org/ads/iscte#versaohorario-csv-iscte-2022-2023-s1-original"
python scripts\motor_regras.py --fuseki --versao $v --catalogo data\sample\salas.csv
python scripts\publicar_avaliacoes_fuseki.py listar
python scripts\publicar_avaliacoes_fuseki.py diagnosticar
```

As revisões da R02 (180 e 240 minutos) conservam 1 228 e 875 violações
no primeiro semestre. Os dois grafos de avaliação contêm 434 993 e
433 087 triplos, além do registo de publicação separado; as contagens
do grafo padrão permanecem em 636 365 triplos. Preservar os pacotes
locais `tmp/4f/` e o TDB2, fora do Git. Não repetir a carga ou publicação
das mesmas execuções. Em instalação nova, seguir as instruções de criação
e publicação, não presumir a existência do histórico.

Referências: [motor](docs/arquitetura/motor_regras.md),
[avaliações versionadas](docs/arquitetura/avaliacoes_versionadas.md),
[registo final](docs/arquitetura/evidencias/fase-4g/execucao-local.txt).
A camada de serviços foi implementada e validada na Fase 5 (ver abaixo).
A comparação de qualidade entre variantes, a gestão de pedidos, a interface,
a concorrência de negócio e a recuperação de perda de disco ainda não estão concluídas.

## Serviços de consulta, atualização e autorização (Fase 5)

Fase 5 concluída e validada localmente em 03-12-2026: 305 testes
aprovados (395,860 s), incluindo os 62 acrescentados nesta fase.
A camada de serviços Python fornece consultas paginadas, autenticação
com contas e sessões SQLite, autorização por perfil e autoria, edição
condicionada de aulas em rascunho e acesso a configurações e avaliações
versionadas. Os perfis de acesso não implicam papéis académicos na ontologia.

Com o Fuseki local e a referência histórica já carregados, incluindo as duas
avaliações R02 da Fase 4:

```powershell
python scripts\verificar_fase_5.py
python -m unittest discover -s tests -v
```

A auditoria utiliza contas temporárias e não escreve no Fuseki. Confirmou
3 horários, 3 versões, 26 019 aulas, 2 revisões, 2 avaliações, 12 recusas
de operações não autorizadas, zero grafos em falta ou não registados e
636 365 triplos no grafo padrão. A regressão integral terminou sem falhas
ou erros; os datasets e a ontologia permanecem inalterados.

Referências: [serviços e permissões](docs/arquitetura/servicos_e_permissoes.md),
[registo final](docs/arquitetura/evidencias/fase-5f/execucao-local.txt).
Não guardar credenciais, tokens, bases SQLite de execução ou pacotes de
avaliação gerados no Git. Não expor diretamente o Fuseki à rede.

Limites: as escritas positivas dos serviços foram testadas em Dataset RDFLib
sintético; no Fuseki real foram confirmadas leituras e recusas sem escritas.
A criação de variantes, validação positiva de escrita real, adaptação dos
controlos da referência histórica e coordenação de edição/publicação são
tarefas da Fase 6. A publicação autenticada ainda se restringe a versões
originais arquivadas. Comparação, pedidos e interface permanecem pendentes.


## Gestão operacional de versões (Fase 6)

Fase 6 concluída e validada localmente em 03-12-2026: 375 testes aprovados
(1037,984 s), dos quais 70 novos nesta fase. Criação autenticada com autoria,
identidades permanentes, edição independente, diferenças estruturais,
submissão, entrada em vigor e arquivo da versão substituída. Avaliações
persistentes de variantes submetidas preservam as revisões e o histórico.
O âmbito de semestre indeterminado não permite criar variantes.

A auditoria real percorreu o ciclo completo de uma variante de 33 aulas
(s2) e outra de 25849 aulas (s1), em cópias isoladas TDB2, com contas
sintéticas e avaliação R01/R07. Em s1: 51868 representações, 26019
ocorrências permanentes, uma ocorrência alterada e 25848 iguais. A base
histórica de 636365 triplos e as duas avaliações 4F foram preservadas;
nenhuma escrita no dataset histórico `/ads`. O teste s1 demorou 2205,532 s;
a criação demorou 204,203 s. O maior pedido SPARQL Update foi de 23849
bytes e a maior preparação N-Triples de 101274396 bytes. As operações
pesadas não são instantâneas.

Reprodução (opcional; não repetir para fechar esta fase): manter o Fuseki
original em 3030, exclusivamente para leitura pela auditoria, e criar
um dataset TDB2 vazio separado em 3031, com diretórios temporários próprios:

```powershell
cd "$env:USERPROFILE\Tools\apache-jena-fuseki-6.3.0"
$testRoot = Join-Path $env:TEMP ("ADS-Fuseki-6F-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $testRoot | Out-Null
New-Item -ItemType Directory -Path "$testRoot\tdb2" | Out-Null
$env:FUSEKI_BASE = Join-Path $testRoot "run"
.\fuseki-server.bat --localhost --port=3031 --tdb2 --update "--loc=$testRoot\tdb2" /ads-test-6b
```

No terminal do projeto, com ambiente virtual ativo:

```powershell
python scripts\verificar_fase_6.py --ambito s1 --ciclo
python -m unittest discover -s tests -v
```

Usar uma nova cópia vazia para cada execução; não apagar o TDB2 histórico,
não repetir automaticamente uma escrita incerta e não adicionar bases TDB2,
contas, tokens ou pacotes gerados ao Git. A cópia de teste contém dados
académicos reais. Não expor os servidores à rede.

Referências: [gestão operacional](docs/arquitetura/gestao_operacional_versoes.md),
[execução s2](docs/arquitetura/evidencias/fase-6f1/execucao-local.txt),
[execução s1 e regressão](docs/arquitetura/evidencias/fase-6f2/execucao-local.txt).
A comparação de qualidade com critérios e pesos comuns é a Fase 7;
a gestão de pedidos é a Fase 8. Permanecem pendentes a interface web,
coordenação entre subsistemas, recuperação de falhas de disco e proteção
contra escritores externos ao serviço. A validação positiva foi feita
em cópias isoladas, não em alterações oficiais à base histórica.

## Comparação da qualidade dos horários (Fase 7)

Fase 7 concluída e validada localmente em 03-12-2026: 444 testes aprovados
(1431,101 s), dos quais 69 novos nesta fase. O serviço de qualidade calcula
indicadores por ocorrência permanente a partir de avaliações versionadas e
verificadas, aplica políticas de pesos e cobertura estrita ou interseção
comum, compara propostas e preserva relatórios e autoria em SQLite. A
comparação não altera os horários nem publica automaticamente propostas.

Na auditoria real em TDB2 isolado, duas variantes de 25849 aulas tiveram
uma alteração controlada de sala na B (63 inscritos; capacidade de 38 para
498). R01: 3338/3337 violações, 2219 indeterminadas em cada variante;
cobertura comum 91,415529%; pontuações A 85,873889 e B 85,878121. Ambas
permaneceram propostas com violações observadas. A auditoria demorou
2847,123 s; a comparação 554,786 s. Foram preservadas 26019 ocorrências,
a referência histórica de 636365 triplos e as duas avaliações 4F, sem
escritas em `/ads`. A cópia final tinha 77717 representações.

Referências: [comparação da qualidade](docs/arquitetura/comparacao_qualidade.md),
[serviços e permissões](docs/arquitetura/servicos_e_permissoes.md),
[execução final](docs/arquitetura/evidencias/fase-7f/execucao-local.txt).
A reprodução opcional usa o Fuseki histórico em 3030 e um destino TDB2
vazio em 3031 (`/ads-test-6b`), preparado como na Fase 6, e o comando
`python -m scripts.verificar_fase_7 --ambito s1`. Não repetir escritas
num destino não vazio. Os pacotes e contas da auditoria são temporários.
A prova de escala utiliza duas regras (R01/R07) e um critério ponderado;
não constitui certificação de viabilidade integral. A Fase 8 trata os
pedidos de mudança de sala; a Fase 9 integra a interface. O desempenho,
a segurança web e a recuperação de falhas permanecem pontos de atenção.

## Gestão operacional dos pedidos de mudança de sala (Fase 8)

Fase 8 concluída e validada localmente em 03-12-2026: 491 testes aprovados
(1727,754 s), dos quais 47 novos nesta fase. Submissão, consulta, cancelamento,
análise de disponibilidade, capacidade e adequação, aprovação/rejeição e
aplicação autenticada com revalidação e criação de versão descendente.

A auditoria em TDB2 isolado utilizou o segundo semestre completo (33 aulas),
com contas e pedido sintéticos. Uma aula com 31 inscritos passou da sala D1.01
para a sala identificada pelo IRI `sala-1-00e-02` (50 lugares), adequada ao
requisito `Sala de Aulas normal`. Uma ocorrência alterada e 32 iguais;
26019 ocorrências permanentes, 26085 representações, cinco versões,
640266 triplos no grafo padrão da cópia final, três análises e quatro eventos.
Uma avaliação R01/R05/R07 foi publicada na cópia. Zero diagnósticos de pedidos
ou versões; referência histórica de 636365 triplos e duas avaliações 4F
preservadas, sem escritas em `/ads`. Auditoria: 324,093 s.

Referências: [pedidos](docs/arquitetura/gestao_operacional_pedidos.md),
[desempenho](docs/arquitetura/desempenho.md),
[execução final](docs/arquitetura/evidencias/fase-8c/execucao-local.txt).
Reprodução opcional: Fuseki histórico 3030 e destino TDB2 novo e vazio 3031
(`/ads-test-6b`), como na Fase 6; `python -m scripts.verificar_fase_8`.
Não repetir num destino não vazio, não apagar dados históricos, nem guardar
contas, tokens ou pacotes de execução no Git. A prova de aplicação real
abrange s2, não s1, e disponibilidade no horário registado, não reservas externas.
A avaliação da versão resultante ainda apresenta uma violação R05 e dados
indeterminados; não equivale a uma certificação integral do horário.
A fundação da interface web foi implementada na [Fase 9A](#interface-web-fase-9a).

## Interface web (Fase 9A)

A aplicação **Horários — Gestão académica** disponibiliza autenticação,
dashboard, horários, salas, docentes e listagem de contas por perfil.
Usa a base Fuseki histórica em `127.0.0.1:3030/ads` para consultas e o
SQLite local de contas. Consulte a [arquitetura da interface](docs/arquitetura/interface_web.md).

**Servidor Fuseki, numa janela independente.** Se ainda não estiver a
correr, inicie o servidor local com a configuração TDB2 existente da
[Fase 3](docs/arquitetura/base_dados_rdf.md#instalação-local).

**Terminal do PyCharm, na raiz do projeto.** As duas linhas comentadas
são exemplos de configuração inicial, para executar apenas quando a
conta ainda não existe. O bootstrap cria um administrador exclusivamente
administrativo. A segunda linha cria uma conta de consulta. O programa
pede as palavras-passe localmente.

```powershell
& {
    function Invoke-AdsPython {
        & .\.venv\Scripts\python.exe @args
        if ($LASTEXITCODE -ne 0) { throw "Falhou o comando Python: $args" }
    }

    Invoke-AdsPython -m pip install -r requirements.txt
    # Invoke-AdsPython -m scripts.autenticacao bootstrap admin_local
    # Invoke-AdsPython -m scripts.autenticacao criar admin_local consulta_local --perfil utilizador
    foreach ($suite in 'test_interface_web.py', 'test_autenticacao.py', 'test_permissoes.py', 'test_servicos_consulta.py', 'test_cliente_fuseki.py') {
        Invoke-AdsPython -m unittest discover -s tests -p $suite -v
    }
    Invoke-AdsPython -m web
}

```

Abra `http://127.0.0.1:8000`. Use `Ctrl+C` para parar o servidor.

## Interface operacional (Fase 9B)

A interface operacional acrescenta calendário semanal e detalhe de
aulas, ciclo de variantes, regras e avaliações, comparação estrutural
e de qualidade, pedidos de mudança de sala e administração de contas.
Os trabalhos de longa duração usam um trabalhador independente e
estados persistentes. Para preparar um dataset separado na porta 3031,
carregar a amostra histórica do segundo semestre, iniciar o trabalhador
e abrir a interface, siga o [arranque operacional](docs/arquitetura/arranque_operacional.md).
O modo histórico permanece a opção de arranque por omissão.

## Interface final (Fase 9C)

A interface final melhora a leitura do calendário, a edição de aulas,
as revisões de regras, as comparações e a decisão de pedidos. O modo
operacional pode ser inicializado com `--inicializar completo`,
`--inicializar s1` ou `--inicializar s2`. Cada ambiente usa uma
cópia própria em 3031 e o histórico mantém o arranque de leitura em
3030. Consulte o [arranque, recuperação e testes](docs/arquitetura/arranque_operacional.md)
e a [arquitetura da interface](docs/arquitetura/interface_web.md).

### Encerramento da implementação da interface (Fase 9)

A interface dos requisitos 2, 5 e 7 está implementada e foi demonstrada localmente pelo Codex em s2. Foram acrescentados 37 métodos de teste web (528 identificados por inspeção estática no projeto). O histórico permanece em leitura; o ambiente operacional suporta s1, s2 e o âmbito completo. As evidências estão em [Fase 9](docs/arquitetura/evidencias/fase-9/validacao-codex.txt) e a [revisão independente](docs/arquitetura/evidencias/fase-9/revisao-independente.txt) explicita os limites da validação. A regressão integral, a campanha operacional s1 e a verificação de recuperação foram concluídas na Fase 10. Não interpretar a comparação demonstrativa de 24,24% de cobertura como uma avaliação global de qualidade.

## Campanha integral (Fase 10)

A campanha sequencial usa o histórico em leitura e ambientes de teste
independentes. O launcher PowerShell prepara o manifesto, executa a
regressão e as provas dos requisitos 2, 5 e 7 e produz o ZIP de evidências.
Consulte [preparação, execução e recuperação](docs/arquitetura/campanha_fase_10.md).


### Resultado da campanha

A execução de 4 de dezembro de 2026 aprovou as 11 etapas e os 540 testes (sem falhas, erros ou ignorados), em 4988,741 s. A comparação de duas propostas e a aplicação de um pedido de sala foram verificadas com 25 849 aulas por versão. Os fluxos web foram demonstrados em s2 e as consultas em s1. O histórico e os ficheiros protegidos mantiveram as impressões digitais. Ver [evidências e limites](docs/arquitetura/evidencias/fase-10/execucao-local.md). A campanha tem uma referência de partida fixa; para a regressão normal do projeto usar `python -m unittest discover -s tests -v --durations 30`.
