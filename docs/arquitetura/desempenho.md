# Desempenho — medição e otimização na Fase 8A

## Referência de desempenho

A execução 7F no computador do operador (i7-12700H, 14 núcleos, 20 processadores
lógicos, 16 GB DDR5 e SSD NVMe) demorou 2847,123 s. O Gestor de Tarefas mostrou
92–94% de RAM física ocupada durante a execução, com cerca de 1,2–1,6 GB
disponíveis. Esta observação não prova que a RAM seja a causa dominante.
A regressão de 444 testes demorou 1431,101 s.

| Operação | Tempo (s) | Percentagem aproximada da auditoria |
| --- | ---: | ---: |
| Criação A e B | 468,226 | 16,4% |
| Submissão A e B | 612,792 | 21,5% |
| Avaliação e publicação A e B | 812,652 | 28,5% |
| Comparação | 554,786 | 19,5% |
| Restante auditoria | 398,667 | 14,0% |

Submissão, avaliação/publicação e comparação totalizam aproximadamente 69,6%.
Aumentar o heap sem medir a memória comprometida pode agravar a paginação.
Não se modifica a memória JVM nesta etapa. Não executar vários testes pesados
em paralelo com os dois Fuseki ativos numa máquina já sob pressão de RAM.

## Otimizações conservadoras implementadas

1. `servicos_diferencas.project`: cache LRU local de até 8192 conjuntos de termos,
   guarda apenas as representações canónicas textuais e reconstrói listas
   independentes para cada ocorrência. Reduz serializações repetidas de campos
   como salas, turmas e intervalos. Não persiste cache entre pedidos, não altera
   a leitura do Fuseki, as guardas ou os ETags. Os valores RDF são normalizados
   pelo mesmo `term_key` e `canonical` da implementação anterior.
2. `criterios_qualidade.Metrica.resumo`: contagem de estados numa passagem com
   `Counter`, em vez de construir cinco conjuntos de ocorrências. As fórmulas
   exatas, populações e relatórios permanecem iguais.
3. Os novos pedidos usam consultas de âmbito restrito à aula, pedido e eventos,
   não reconstruções do horário completo.

### Ensaio offline da projeção

Foram reconstruídas as 26019 linhas CSV com o modelo e o importador existentes,
selecionadas as 25849 aulas do primeiro semestre e construído o mesmo conjunto
normalizado de 432895 triplos. Comparou-se a função `project(..., rows=rows)`
do commit de referência com a nova função, usando o mesmo objeto BaseVariante,
mesmos termos e mesmo ambiente Python 3.13/RDFLib 7.5.0. Três pares de execuções
alternadas, medindo apenas a função com `perf_counter` e calculando o SHA-256
de cada resultado fora da região cronometrada. Ver detalhes em
[evidências](evidencias/fase-8a/desempenho.txt).

| Implementação | Mediana (s) |
| --- | ---: |
| Anterior | 5,839 |
| Otimizada | 4,834 |

Redução observada de cerca de 17,2% nesta operação local (1,005 s), com
impressões digitais idênticas nas seis execuções. Não é uma estimativa de
redução de 17,2% para a auditoria integral; a leitura HTTP, serialização de
ficheiros, SPARQL e publicação não estão incluídas. Outros testes decorriam
no ambiente durante parte das medições, pelo que o resultado é indicativo,
não um benchmark controlado de hardware.

## Estratégia de validação a partir da Fase 8

Executar testes diretamente afetados em cada entrega, reservando a regressão
integral para o fecho da fase. Para identificar os casos lentos no Windows,
utilizar `python -m unittest discover -s tests -v --durations 15` (Python 3.14)
na próxima regressão integral. Comparar apenas execuções com âmbito e ambiente
semelhantes. Não eliminar a reexecução dos pacotes, a verificação de publicação,
as guardas de concorrência nem a auditoria histórica para melhorar tempos.

A paralelização de testes não foi ativada: há testes que usam recursos/ficheiros
partilhados, e a memória disponível observada é insuficiente para assumir ganhos.
Uma futura experiência deverá separar explicitamente os grupos seguros e medir
picos de RAM, duração e resultados, começando com dois processos e sem Fuseki
ativos. As otimizações de consultas, transporte e verificações de avaliação
continuam sujeitas a equivalência integral; o motor e o produtor histórico 4F
permanecem byte a byte inalterados.

## 8C — Diagnóstico da regressão integral

Usar `python -m unittest discover -s tests -v --durations 20` no Python 3.14
do operador. O relatório identifica os vinte testes mais lentos sem alterar
os testes selecionados, o seu isolamento ou as guardas. A referência de
444 testes (1431,101 s) é a execução 7F. Não comparar diretamente o tempo
agregado sem considerar o aumento do número de testes. Não se ativa execução
paralela nem se altera o heap nesta entrega; não repetir a auditoria s1
apenas para medir desempenho. A auditoria 8C usa s2 e mede preparação da base,
processo do pedido e avaliação. Não é uma medição equivalente da auditoria 7F.

### Resultados observados em 03-12-2026

Auditoria s2: 324,093 s; preparação da base operacional 6,623 s;
processo do pedido e aplicação 10,589 s; avaliação 2,734 s. O restante
inclui carga, verificação de integridade, histórico e outras operações do
verificador. A preparação operacional não é a carga integral do grafo.
Regressão: 491 testes em 1727,754 s (28 min 47,754 s).
Os 20 testes mais lentos somam 813,406 s (47,08% do tempo agregado).

| Teste (cinco maiores durações) | Segundos |
| --- | ---: |
| ExportacoesTests.test_preserva_as_26019_aulas_e_as_lacunas_reais | 176,392 |
| QualityServiceTests.test_demo_nonempty_guard | 78,773 |
| RankingTests.test_demo_and_nonempty_guard | 48,395 |
| Phase7AuditTests.test_refusal_low_coverage | 47,700 |
| Phase7AuditTests.test_workflow_complete | 46,544 |

A regressão 7F tinha 444 testes (1431,101 s); a diferença não demonstra
uma regressão de desempenho por si só, pois foram acrescentados 47 testes.
Não comparar auditorias s1 e s2 como benchmark equivalente. Priorizar a
análise do teste integral de exportação e dos ciclos repetidos de qualidade,
sem remover verificações. Usar testes direcionados durante a implementação
web e uma regressão integral na validação final. Não ativar paralelização
ou aumentar heap sem medir a memória e verificar isolamento.
Registo completo dos tempos: [execução 8C](evidencias/fase-8c/execucao-local.txt).
