# Fase 2A — Auditoria dos dados e estratégia de integração docente

## Âmbito e reprodução

Referência: commit `a853ad8` da branch `goncalo`. Análise local dos três CSV originais, sem nova recolha na Internet nem alteração da ontologia conceptual. O comando `python scripts/auditar_integracao_docentes.py` reproduz os indicadores abaixo, reutilizando a correspondência existente e o calendário da Fase 1. O relatório por linha e por contexto continua a ser produzido por `python scripts/analisar_docentes.py`.

## Resultados da reconciliação

| Indicador | Valor |
|---|---:|
| Registos de atividade | 2 421 |
| Identificadores de docentes distintos | 467 |
| Docentes com pelo menos uma correspondência | 327 |
| Docentes sem correspondência confirmada | 140 |
| Registos confirmados | 712 |
| Registos ambíguos | 425 |
| Registos não encontrados | 1 284 |
| Pares docente–contexto curricular distintos confirmados | 643 |
| Associações docente–contexto–ano–semestre distintas confirmadas | 712 |
| Indicações de coordenação entre as correspondências confirmadas | 445 |
| Contextos curso/UC com correspondência confirmada | 417 de 759 |
| Contextos com apenas candidatos ambíguos | 219 |
| Contextos sem candidato | 123 |

A confirmação refere-se à concordância determinística de código, nome, contexto e ano nos CSV, e não à validação oficial de lecionação. As três repetições da chave de atividade docente não correspondem a duplicados integrais. Existe um nome normalizado associado a dois ou mais identificadores e seis grupos com vários coordenadores indicados; não há evidência suficiente para fundir pessoas ou impor exclusividade da coordenação. Os 467 identificadores são coerentes com os URLs de perfil segundo o validador existente, não independentemente verificados online.

| Semestre na fonte docente | Total | Confirmadas | Ambíguas | Não encontradas |
|---|---:|---:|---:|---:|
| 1.º | 1 265 | 614 | 336 | 315 |
| 2.º | 1 156 | 98 | 89 | 969 |

## Cobertura temporal e sugestões

A amostra de horários concentra-se no primeiro semestre. O semestre da atividade docente e o período de aulas inferido pelo calendário são noções distintas. Das 712 correspondências curriculares, 611 têm aulas no período letivo correspondente e 101 não têm. Não se alteram os resultados do algoritmo de correspondência devido a esta diferença; restringe-se apenas a utilização futura como sugestão de docente.

| Âmbito dos horários | Aulas | Contextos | Aulas com candidato no mesmo período | Contextos com candidato |
|---|---:|---:|---:|---:|
| 1.º semestre | 25 849 | 745 | 15 958 | 412 |
| 2.º semestre | 33 | 9 | 0 | 0 |
| Indeterminado | 137 | 27 | 0 | 0 |

A cobertura de candidatos no primeiro semestre é 61,73% das aulas e 55,30% dos contextos. Os contextos não são aditivos entre semestres. Em 271 dos 412 contextos cobertos no primeiro semestre existe apenas um candidato; tal não demonstra exclusividade nem afetação a qualquer turno. A cobertura de candidatos não equivale à cobertura de atribuições confirmadas. A atribuição a aulas/turnos permanece desconhecida nos dados históricos.

## Estratégia híbrida acordada

1. Dados reais: integrar os 467 docentes por identificador da fonte, conservar as 2 421 evidências de atividade com ano, semestre, estado da reconciliação e proveniência; ligar a UC local apenas nas 712 correspondências determinísticas. Preservar os 1 709 registos não reconciliados sem criar UCs locais artificiais. A entidade associativa temporal a definir na Fase 2B será a referência principal; o indicador de coordenação é evidência da fonte, não uma confirmação independente de uma oferta letiva específica.
2. Atribuição manual: futuramente apresentar candidatos por UC, ano e semestre, permitir atribuição fundamentada e registar autor, momento, versão e proveniência. Atribuições a turnos só são propagadas às ocorrências quando a cobertura estiver explicitamente indicada, preservando exceções e eventual co-lecionação.
3. Dados simulados: em cenário separado, com docentes fictícios ou identificadores de teste, criar atribuições reproduzíveis e casos com conflitos conhecidos. Não preencher aleatoriamente os horários históricos nem misturar resultados reais e simulados.

Não inferir `leciona` ou `lecionaTurno` por associação à UC ou coordenação. Não materializar relações globais sem qualificação temporal que possam parecer atuais. A regra R08 fica indeterminada quando faltarem atribuições suficientes; os conflitos confirmados em dados introduzidos posteriormente podem ser reportados, mas a ausência de conflito conhecido não demonstra conformidade integral.

## Qualidade dos restantes dados

| Indicador | Quantidade | Impacto |
|---|---:|---|
| Turnos distintos por curso/UC/turno | 1 727 | Não usar a sigla isolada como chave |
| Aulas com turma vazia | 46 | R04: informação insuficiente |
| Designações de turma em vários valores de curso | 171 | R02/R04: reconciliar identidade antes de agrupar |
| Registos adicionais integralmente duplicados | 3 | R03/R04/R06: não assumir conflitos entre duplicados |
| Aulas sem data | 16 | Regras temporais: indeterminado |
| Aulas sem sala | 2 254 | R01/R03/R05: informação insuficiente |
| Aulas na sala ausente do catálogo 0S08 | 55 | R01: capacidade desconhecida |
| Requisitos de sala vazios | 16 | R05: não inferir requisitos |
| Características reais de sala vazias no CSV de horários | 2 254 | R05: consultar catálogo quando aplicável |
| Intervalos com horas ausentes ou inválidas | 0 | R07: conversão válida na amostra |
| Intervalos com fim menor ou igual ao início | 0 | R07: sem casos observados |
| Salas do catálogo | 131 | Preservar dados de origem |

Não foram corrigidos nem eliminados registos. As limitações de identidade, de aulas partilhadas, de requisitos e de docentes devem refletir-se nos resultados e na cobertura das avaliações.

## Plano de integração

Na Fase 2B, acrescentar apenas o vocabulário estritamente necessário para representar evidências temporais de atividades docentes e importar dados determinísticos. Os 759 contextos curriculares têm chaves distintas no importador; os 417 contextos confirmados correspondem a chaves existentes. Reutilizar os IRIs `unidadeexecucao-*` calculados por `stable_id(curso, unidade)`; não duplicar UCs. Preservar a diferença entre identidade da pessoa, associação e evidência de origem.

Na Fase 2C, preparar consultas SPARQL por docente, ano, semestre, contexto e proveniência, e validar referências, unicidade e ausência de lecionação inventada. Na Fase 2D, executar regressão completa, reimportação e comparação LF/CRLF. A atribuição manual fica para as fases de consulta/atualização e interface; as demonstrações de R08 ficam para os testes de regras e de integração.

## Verificações efetuadas

A regeneração da ontologia de referência reproduziu 26 019 aulas, 591 595 triplos, 20 369 conformes, 3 341 violações e 2 309 indeterminadas. Os 19 testes do módulo `test_docentes.py` passaram após a geração da ontologia populada (pré-requisito documentado). A auditoria não executou a bateria completa de 143 testes nem o Protégé: não houve alterações ao modelo ou aos módulos existentes nesta etapa.
