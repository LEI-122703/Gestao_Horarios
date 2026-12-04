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

## Interface web, Fase 9C

Medições locais com Flask e Fuseki 3031, no mesmo dataset de validação
`ads-operacional-validacao` antes e depois. Cada valor indica chamadas
do pedido web ao Fuseki e a duração de uma leitura. A carga integral usa
o dataset independente `ads-operacional-9c` e uma versão com 25 849 aulas.
Os tempos incluem a renderização e variam com o estado do servidor e a
população selecionada. São observações locais, sem teste de carga.

- Visão geral passou de 17 chamadas e 394 ms para 9 chamadas e 80 ms.
  Na carga integral foram 9 chamadas e 606 ms.
- Semana passou de 12 chamadas e 318 ms para 10 chamadas e 182 ms.
  Na carga integral foram 10 chamadas e 2709 ms.
- Lista de aulas manteve 9 chamadas e passou de 182 ms para 147 ms.
  Na carga integral foram 9 chamadas e 1132 ms.
- Salas mantiveram 3 chamadas e passaram de 84 ms para 69 ms.
  Na carga integral foram 3 chamadas e 79 ms.
- Docentes mantiveram 3 chamadas e passaram de 88 ms para 63 ms.
  Na carga integral foram 3 chamadas e 50 ms.
- Detalhe da aula manteve 7 chamadas e passou de 127 ms para 91 ms.
  Na carga integral foram 7 chamadas e 52 ms.
- Pedidos passaram de 4 chamadas e 116 ms para 8 chamadas e 176 ms.
  O aumento inclui a resolução em lote de aulas e salas. Na carga
  integral, sem pedidos, foi 1 chamada e 15 ms.

A visão geral agrega contagens num único pedido e os catálogos necessários
são reutilizados durante o pedido HTTP. A grelha semanal só resolve os
rótulos quando tem até 100 blocos visíveis. O serviço limita a recolha a
200 aulas por semana e sinaliza resultados parciais. A lista normal mostra
20 resultados por página. Os resultados de comparação estrutural são
persistidos com o âmbito e as impressões digitais da execução. Paginar
um resultado concluído lê a parcela autorizada do registo local.

A demonstração das três áreas em s2 levou 41,38 s e o processo web
registou 571 consultas e duas atualizações. O trabalhador correu num
processo separado. Estes totais web incluem a leitura repetida de páginas
para capturas e têm âmbito diferente dos números de cada rota.
