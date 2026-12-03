# Integração dos dados — Fase 2

A recolha pública é parcial e histórica. O professor da UC aceitou a limitação de não existir informação de afetação a aulas/turnos, conforme comunicado pelo grupo. A associação curricular não prova lecionação. A estratégia híbrida separa dados de fonte, futuras atribuições manuais autorizadas e simulação em cenário independente.

## Modelo e importação

Acrescenta-se `AtividadeDocente`, uma evidência de cada linha, com `docenteDaAtividade` (inversa `temAtividadeDocente`) e `ucReconciliadaAtividade` (facultativa). `Professor` mantém a hierarquia de `Pessoa`, `identificadorPessoa` e `nomePessoa`. O IRI deriva do SHA-256 de um par JSON (origem Ciência Iscte, identificador), sem normalizar pelo nome. A atividade deriva do SHA-256 do conteúdo de todos os campos, origem e ordinal de repetição idêntica. As evidências distintas não são fundidas. O registo JSON conserva os campos originais inclusive marcadores de ausência; propriedades tipadas disponibilizam o período, recolha, identificação curricular, estado, motivo, candidatos, indicação de coordenação e hash binário. O hash admite mais do que uma representação física da mesma evidência. A data de recolha não é a data de lecionação.

São importados 467 docentes e 2 421 atividades: 712 confirmadas pelo algoritmo de correspondência existente (643 pares docente/UC e 327 docentes), 425 ambíguas e 1 284 sem correspondência. A UC reconciliada é a UC já existente para o contexto curso/UC; não há UCs novas. Das 712, 445 têm indicação de coordenação positiva na fonte, não uma atribuição oficial confirmada para um turno. Não são materializadas relações diretas `associadoAUnidade`, `coordenaUnidade`, `leciona` ou `lecionaTurno`, evitando interpretação atemporal. A futura pesquisa de candidatos deverá filtrar pelo ano e semestre e nunca promover automaticamente um candidato a uma atribuição real.

A reimportação da mesma fonte não duplica indivíduos; mudanças exclusivas de LF/CRLF preservam identidades e acrescentam apenas proveniência binária quando a importação ocorre no mesmo grafo. Reconciliar a mesma evidência de forma divergente requer revisão explícita. A atualização de fontes e a afetação manual permanecem trabalho futuro. A importação é offline e falha perante referência curricular confirmada ausente, perfil incoerente ou período inválido. Os dados originais não são modificados.

## Execução

```powershell
python scripts\gerar_ontologia.py --docentes data\scraped\docentes_uc_parcial.csv
python -m unittest discover -s tests -p test_importar_docentes.py -v
python scripts\preparar_validacao_docentes.py
```

A opção `--docentes` é explícita na exportação completa de referência; sem ela mantém-se o fluxo anterior de horários e salas. O último comando gera uma cópia lógica temporária com uma atividade de cada estado, para classificação manual no Protégé. Não guarda inferências no modelo original. As consultas e o validador operacional dedicado foram introduzidos na Fase 2C; a regressão integral e a reconciliação final foram realizadas na 2D, descrita abaixo. Ver `auditoria_dados_docentes.md` para cobertura e limitações da fonte.


## Consultas SPARQL e integridade — Fase 2C

As nove consultas SELECT encontram-se em `knowledge/consultas/`, com parâmetros
RDF através de `scripts/consultar_dados.py`. Não modificam o grafo. Não há rede,
inferência ou servidor SPARQL nesta fase. Os resultados dizem respeito à fonte
histórica; nenhuma associação curricular é apresentada como lecionação.

| Consulta | Resultado esperado no snapshot | Parâmetros opcionais |
|---|---|---|
| `docentes` | 467 docentes | docente |
| `ucs_por_docente` | 712 associações temporais | docente, UC, curso, ano, semestre |
| `docentes_por_uc` | 712 associações temporais | docente, UC, curso, ano, semestre |
| `coordenacao_docentes` | 445 indicações positivas reconciliadas | docente, UC, ano, semestre |
| `proveniencia_docentes` | 2 421 evidências (um hash por linha numa importação limpa) | docente, ano, semestre, estado |
| `cobertura_docentes` | 759 contextos, 417 com candidatos confirmados | UC, curso |
| `aulas_por_versao` | aulas da versão selecionada | versão obrigatória |
| `sobrelotacao_por_versao` | violações correntes de capacidade | versão obrigatória |
| `capacidade_indeterminada_por_versao` | aulas sem capacidade avaliável | versão obrigatória |

A cobertura é curricular, não uma medida de atribuições a turnos ou aulas. Não se
faz uma união dos semestres para sugerir candidatos: quando se pretendem sugestões,
filtra-se pelo ano e semestre da ocorrência, sem converter uma associação em
atribuição. A consulta de proveniência mantém os casos ambíguos e não encontrados;
se uma evidência conservar mais de um hash binário, pode aparecer em várias linhas.

As consultas de horários usam as asserções explícitas produzidas pelo importador,
sem exigir inferências das propriedades inversas. A versão é selecionada por IRI
completo e deve existir. As consultas de capacidade agregam os valores distintos
por aula: só aceitam uma sala tipada e uma quantidade inteira não negativa por
campo; dados ausentes, múltiplos ou inválidos são indeterminados. Os resultados
são correntes e não substituem o histórico de avaliações. A consulta de aulas
pode devolver mais de uma linha para uma aula com campos multivalorados; a
integridade do grafo deve ser validada antes da utilização. Os tipos temporais
existentes não foram alterados.

```powershell
python scripts\validar_integridade_docentes.py
python scripts\consultar_dados.py docentes --limite 5
python scripts\consultar_dados.py ucs_por_docente --ano '2022/2023' --semestre 1 --limite 5
$v = 'https://example.org/ads/iscte#versaohorario-csv-iscte-2022-2023-s1-original'
python scripts\consultar_dados.py sobrelotacao_por_versao --versao $v --limite 5
python -m unittest discover -s tests -p test_consultas_docentes.py -v
```

O limite restringe a apresentação, não a execução. `--saida` permite guardar o CSV
integral; a consulta é sempre local. Nos filtros de entidades deve usar-se o IRI,
não o nome. As consultas serão novamente testadas com Fuseki na Fase 3.

O validador é específico do **snapshot histórico de importação**. Recalcula o
contrato de reconciliação a partir dos CSV originais e verifica os indivíduos,
identificadores, propriedades, contexto curricular, proveniência binária,
referências, relações inversas quando explicitadas e ausência de atribuições
sem suporte. Exige o snapshot completo. Não permite relações de associação ou
coordenação atemporais nem atribuições a aulas ou turnos nesta etapa. Não deve
ser usado como política de autorização de futuras atribuições manuais ou de
cenários simulados: essas funcionalidades exigirão regras de proveniência e
validação próprias. Não altera o grafo e devolve código de saída não nulo em
caso de diagnósticos. Não confirma externamente os dados recolhidos.

A classificação da cópia lógica com a amostra docente foi realizada pelo utilizador
no Protégé 5.6.9/HermiT 1.4.3.456 (4 878 ms), conforme [log](evidencias/fase-2b/hermit.txt)
e [captura](evidencias/fase-2b/hermit.webp). A evidência não constitui uma nova
classificação da exportação integral ou uma execução Drools/SQWRL.

## Encerramento — Fase 2D

A validação local em Windows/PowerShell reproduziu a exportação integrada e os relatórios,
com 154 testes aprovados em 226,379 s (143 anteriores e 11 novos).
Os quatro validadores devolveram zero diagnósticos; `git diff HEAD -- data/`
não apresentou alterações. `git diff --check` apresentou apenas avisos de conversão LF/CRLF.
A evidência é o [registo de execução local](evidencias/fase-2d/execucao-local.txt),
fornecido pelo utilizador, com o caminho pessoal da raiz substituído por `<RAIZ>`.

| Indicador | Fase 1F.1 | Fase 2 |
|---|---:|---:|
| Classes de domínio | 42 | 43 |
| Propriedades de objeto | 124 | 127 |
| Propriedades de dados | 83 | 98 |
| Restrições OWL | 123 | 139 |
| Pares inversos | 39 | 40 |
| Triplos conceptuais | 1 739 | 1 860 |
| Triplos da exportação | 591 595 | 636 365 |
| Aulas | 26 019 | 26 019 |
| Ocorrências permanentes | 26 019 | 26 019 |
| Professores | 0 | 467 |
| Atividades | 0 | 2 421 |
| Capacidade conforme / violação / indeterminada | 20 369 / 3 341 / 2 309 | 20 369 / 3 341 / 2 309 |

A comparação canónica RDF dos modelos distribuídos nas alterações 2B/2C e do
arquivo base `a853ad8` confirmou 1 739 triplos comuns, zero eliminados e 121 novos.
A exportação cresceu 44 770 triplos (incluindo os 121 conceptuais).
A regressão de identidade e o teste de importação verificam a preservação da base.
Os dados curriculares confirmados continuam limitados a 712 atividades; 445
registam uma indicação positiva de coordenação na fonte. Não foram atribuídos
docentes automaticamente a aulas ou turnos. No primeiro semestre, 15 958 de
25 849 aulas têm pelo menos um candidato curricular do mesmo período; isso não
confirma a lecionação. As restantes lacunas permanecem explícitas.

## Preparação da Fase 3

A entrada de referência será `ontology/horarios.owl` regenerado com `--docentes`
(636 365 triplos), não o modelo conceptual isolado. O servidor SPARQL será
Apache Jena Fuseki com TDB2 persistente. O primeiro passo será validar o ambiente
Java e instalar localmente, sem modificar o Java usado pelo Protégé. O servidor
de desenvolvimento deve ficar restrito à máquina local. A base gerada e os
backups de trabalho não serão versionados; configuração e procedimentos serão.
Devem ser testados importação, persistência após reinício, consultas SPARQL,
atualização em cenário isolado, recuperação e compatibilidade de `xsd:date` e
`xsd:time`. A limitação de perfil OWL 2 DL continua documentada na Fase 1F;
nenhuma inferência automática será presumida no servidor. A autenticação,
permissões e transações de negócio pertencem às fases operacionais seguintes.
A importação de referência não deverá sobrescrever dados operacionais existentes.
A Fase 2 não inclui a implementação de atribuições manuais ou simuladas, nem
o serviço de persistência. As fases 2A–2D foram realizadas sem Codex.
