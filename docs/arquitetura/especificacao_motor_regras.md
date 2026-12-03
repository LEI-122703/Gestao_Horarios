# Fase 4A — Especificação operacional do motor de regras

## Âmbito e evidência

Base: commit `a9fd906d32001bf86b8d4a0e287818520b1c228c`, arquivo Git com 153 ficheiros; integridade CRC confirmada. Os três CSV coincidem byte a byte com o arquivo Git da Fase 2. A ontologia e os dados permanecem inalterados. A auditoria é exclusivamente de leitura: `python scripts/auditar_motor_regras.py`. Resultados em [diagnostico.json](evidencias/fase-4a/diagnostico.json) e [testes.txt](evidencias/fase-4a/testes.txt).

O ponto 2 do enunciado, conforme [âmbito e critérios de aceitação](../requisitos/ambito.md), exige regras evolutivas e identificação de violações; o exemplo explícito é a duração consecutiva de três horas. R01 é o conhecimento já implementado; R03–R09 são propostas de engenharia, não regulamentos institucionais confirmados. O motor será reutilizado para os pontos 5 e 7. A presente etapa não implementa o motor nem altera a base de dados.

## Diagnóstico reproduzível

- 26 019 linhas, 26 016 conteúdos distintos. Dois grupos de duplicados integrais, de três e duas linhas, ambos relativos a `Tese em Psicologia (0 Ects)` sem data. Os três registos adicionais permanecem na importação. A deduplicação temporária da auditoria serve apenas para evitar repetir contagens exploratórias.
- 11 085 linhas com vários cursos e 8 055 com várias turmas (listas separadas por vírgula). Existem 529 designações de turma depois de separar listas, 289 em mais de um contexto de curso (texto completo do campo Curso). Esta unidade de contagem não é a mesma dos 171 rótulos completos repetidos anteriormente.
- 26 003 conteúdos distintos com data e intervalo válidos, 16 linhas sem data (incluindo os duplicados), 46 sem turma, 2 254 sem sala. A ausência de data não é resolvida com o dia da semana.
- A auditoria preserva os três âmbitos: 25 849 / 33 / 137. Não compara aulas de versões diferentes. Os resultados incluem todos os âmbitos separadamente e não equiparam o âmbito indeterminado a um semestre.

### R02: duração

Agrupamento exploratório por âmbito semestral, data, contexto completo de curso, UC e cada designação de turma individual. Intervalos contíguos ou sobrepostos são reunidos pela união temporal. Pausas positivas separam blocos. Resultados: 35 686 blocos (8 743 com mais de uma aula), 8 671 de exatamente 180 minutos, 1 279 acima de 180 minutos, envolvendo 1 869 conteúdos distintos de aula. Dos blocos acima do limite, 1 098 incluem várias aulas, 181 uma só, e nenhum tem sobreposição. Distribuição: 1 228 no primeiro semestre, 14 no segundo e 37 no âmbito indeterminado. Um bloco por turma pode partilhar aulas com outros blocos: não somar estes números como aulas distintas. Estes resultados dependem do agrupamento proposto, não são violações institucionais confirmadas.

### R03/R04/R06: sobreposições

| Agrupamento exploratório | Pares únicos | Registos distintos afetados |
|---|---:|---:|
| Sala atribuída, mesma data/âmbito | 0 | 0 |
| Turno contextual, mesma data/âmbito | 0 | 0 |
| Turma individual e contexto de curso idêntico | 579 | 764 |
| Turma individual sem distinguir contexto | 931 | 1 152 |

Dos 931 pares, 350 têm contextos diferentes com interseção dos códigos de curso e dois têm contextos sem interseção. Os 579 restantes pertencem ao mesmo contexto. Os 931 ocorrem no primeiro semestre. Uma coincidência de rótulo não comprova a identidade dos estudantes. Não foram encontradas sobreposições de sala entre os registos datados com sala atribuída. A ausência de pares não prova ausência de conflitos nos dados em falta, nem nos horários não fornecidos.

### R05: catálogo de salas

| Situação observada (por linha, mutuamente exclusiva) | Total |
|---|---:|
| Requisito com coluna exata e marca X | 20 131 |
| Requisito com coluna exata, sem X | 596 |
| Sala no catálogo, requisito sem coluna exata | 2 953 |
| Requisito explícito, sem sala atribuída | 1 013 |
| Sala ausente do catálogo | 55 |
| Dispensa explícita de sala, sem sala atribuída | 1 225 |
| Dispensa explícita, com sala atribuída | 30 |
| Requisito desconhecido | 16 |
| Total | 26 019 |

As 55 aulas fora do catálogo referem a sala `0S08`. Os requisitos sem coluna exata são `Sala/anfiteatro aulas` (2 691 linhas com sala no catálogo) e `Lab ISTA` (262). O primeiro poderá admitir uma disjunção explícita entre categorias de sala; o segundo exige uma lista documentada de características equivalentes. Não adivinhar essa lista. Há seis casos de `videoconferencia` reportada nas características reais da aula sem X no catálogo. As características reais são evidência histórica, não necessariamente equivalentes ao catálogo; a ausência de uma expressão no campo textual não comprova ausência da característica. A versão da referência utilizada tem de ser identificada. Os 1 255 casos de dispensa não são automaticamente problemas de sala. R01 mantém a auditoria anterior, incluindo as suas indeterminações; qualquer nova política de não aplicabilidade deve ser uma revisão explícita, não uma mudança silenciosa dos totais históricos.

## Contrato operacional proposto

Todas as regras são executadas para uma `VersaoHorario` explícita. A fonte será o cliente Fuseki já existente (leitura), com possibilidade de um grafo RDFLib para testes. O motor trabalhará com um conjunto coerente de dados lidos de uma revisão de referência; não misturar leituras que possam pertencer a revisões diferentes. O cálculo utiliza Python e tipos temporais validados, sem depender de comparação `xsd:time` em SPARQL (diferença de motores demonstrada na Fase 3). Preservar tipos originais na ontologia. Não aceitar relações múltiplas ou ambíguas escolhendo um valor arbitrariamente.

### Semântica das regras

| Regra | Âmbito e condição | Dados insuficientes e casos especiais |
|---|---|---|
| R01 Capacidade | Uma aula; inscritos > capacidade normal da sala; igualdade conforme. Reutilizar o conhecimento existente, incluindo zero válido. | Sala, tipo, capacidade ou inscritos em falta/inválidos/múltiplos: indeterminado. Não utilizar lotação reportada como substituto. Reproduzir 20 369 / 3 341 / 2 309 no conjunto histórico. |
| R02 Duração | Mesma UC contextual, mesma turma individual, mesma data, mesma versão. Blocos de intervalos contíguos; limite configurável de 180 minutos; violação estritamente acima. Uma aula longa também pode constituir um bloco. | Sem turma, data ou intervalo válido: indeterminado para agrupamento. Interseções de turmas entre contextos distintos requerem resolução explícita. Sobreposição não soma minutos duas vezes e deve ter diagnóstico separado; quando a identidade das sessões é ambígua, não concluir automaticamente. |
| R03 Sala | Mesma sala atribuída, mesma data e versão; dois intervalos incompatíveis sobrepostos. | Sem sala e dispensa explícita: não aplicável; sem sala necessária/desconhecida: indeterminado. Sala atribuída apesar de dispensa continua a ocupar a sala. Identidade de sala e data em falta impedem conclusões completas. |
| R04 Turma | Mesma turma individual, mesma data e versão; contexto curricular idêntico ou identidade partilhada confirmada; intervalos incompatíveis sobrepostos. | Contextos distintos sem identidade de turma confirmada: candidatos indeterminados, mesmo quando exista interseção de cursos. Não fundir turmas globalmente pelo nome. |
| R05 Adequação | Requisito conhecido e mapeado; consultar características da sala na revisão do catálogo; comparar com a política definida (obrigatória/preferencial). | Dispensa explícita: não aplicável à adequação; sem sala necessária: indeterminado com diagnóstico próprio; requisitos desconhecidos, não mapeados ou evidência contraditória: indeterminado. Uma coluna completa com valor vazio permite concluir ausência na revisão adotada somente se a política documentar a semântica da fonte; não inferir ausência a partir de um grafo arbitrário incompleto. |
| R06 Turno | Mesmo IRI contextual de turno, mesma data e versão; sobreposição incompatível. | Turno ou intervalo desconhecido: indeterminado. Código bruto igual entre contextos não prova identidade. |
| R07 Intervalo | Data concreta válida, início e fim válidos no mesmo dia; fim posterior ao início. | Horas ausentes/inválidas/múltiplas: indeterminado com diagnóstico. Fim <= início: violação intradiária quando horas conhecidas; sem data, não concluir conformidade integral. Não presumir aulas que atravessam a meia-noite. |
| R08 Docente | Docente com atribuição efetiva à ocorrência/turno, mesmo dia e versão; sobreposição incompatível. | Associação curricular ou coordenação não confirmam lecionação. No histórico, sem atribuições efetivas. Implementar algoritmo e cenários sintéticos; atribuições manuais autorizadas em fases posteriores; nunca misturar simulação com histórico. |
| R09 Mancha | Intervalo integralmente contido numa janela aplicável de política explicitamente definida para o contexto. | Sem mancha fornecida: indeterminado/não executado conforme ativação, não conforme fictício. Testar políticas sintéticas sem atribuição institucional. |

### Intervalos, identidade e contagens

Usar intervalos semiabertos [início,fim): duas aulas 10h–11h30 e 11h30–13h são consecutivas e não sobrepostas. Uma pausa positiva inicia novo bloco. Comparar segundos exatos e usar duração da união para não contar sobreposições duas vezes. Agrupamento por turma inclui todos os turnos da mesma UC contextual; não agregar toda a UC independentemente dos estudantes. Separar listas com vírgula e retirar espaços externos, sem fuzzy matching ou fusão de IRIs. Se houver evidência validada de identificação transversal, pode ser introduzida numa revisão futura. A política atual pode subestimar conflitos entre contextos distintos; a aplicação deve expor essa limitação.

Uma duplicação de conteúdo não prova que duas ocorrências são a mesma sessão. Conservar ambos os IRIs. Para a deteção de conflitos, excluir a autocombinação e não classificar um par de possíveis duplicados/partilhados como violação confirmada sem distinção fiável; assinalar a incerteza. Uma sessão comprovadamente partilhada não deve ser contabilizada como conflito consigo própria. Uma sessão só é considerada a mesma com evidência explícita; igualdade de sala, UC, código e intervalo é indício, não prova. A auditoria exploratória colapsa apenas conteúdo integralmente igual, o que não altera os resultados temporais reais (duplicados sem data).

O resultado deve distinguir a unidade de avaliação (aula, par, bloco, turma), a lista de ocorrências/representações afetadas e a razão. Pares não ordenados são únicos por regra e versão; se várias turmas justificarem o mesmo par, guardar as evidências de cada turma sem duplicar o par. Blocos por turma podem partilhar aulas. Para a qualidade, contar ocorrências distintas afetadas e nunca somar violações como se fossem aulas. Conservar a cobertura e as lacunas dos dados. Um conflito demonstrado mantém-se mesmo com informação adicional desconhecida; ausência de conflito na população verificável não significa ausência de conflito na população completa. Uma regra desativada é não executada, não conforme nem não aplicável.

### Evolução e persistência

Reutilizar `Regra`, `ConfiguracaoRegra`, `ExecucaoAvaliacao`, `ResultadoValidacao`, `Violacao` e `RevisaoDadosReferencia`. Regra e revisão distintas; parâmetros tipados, estados explícitos e evidência quantitativa (por exemplo, segundos sobrepostos e duração). Novas avaliações não substituem resultados históricos. Fase 4F deverá materializar resultados numa execução identificada e preservar as revisões usadas; a escrita deve ter pré-condições e não depender de várias chamadas HTTP supostamente atómicas. Não alterar o modelo conceptual nesta etapa. Não exigir ordenação global de horários nesta fase; a cobertura incompleta e a comparabilidade serão abordadas na Fase 7.

## Plano de validação

4B: contrato de dados normalizado, seleção por versão e R01/R07; testes de valores ausentes, múltiplos, limites, invariância e isolamento. 4C: R02, casos de 180 e >180 minutos, pausas, turmas múltiplas, UC diferente, datas distintas, duplicados/partilhados e configuração alternativa. 4D: R03/R04/R06, intervalos adjacentes, contidos, iguais, múltiplas turmas, diferentes contextos e referências ambíguas. 4E: R05/R08/R09, dados em falta, dispensa de sala, vocabulário explícito, docentes simulados e política de mancha sintética. 4F: configuração e persistência, isolamento e preservação do histórico. 4G: testes de regressão e comparação dos resultados com o diagnóstico desta etapa.

Os quatro testes da auditoria passaram no ambiente de análise (Python 3.13/RDFLib 7.5.0; consultar versões efetivas no log se necessário). Não foi executada a bateria de 170 testes nem consultado o servidor local do utilizador nesta etapa, pois não houve alterações aos módulos existentes. As escolhas acima são propostas técnicas do projeto e não regras oficiais confirmadas. Os resultados exploratórios não são uma classificação definitiva dos horários.
