# Motor de regras — Fase 4B

## Âmbito

Implementação da estrutura comum de avaliação e das regras R01 (capacidade) e R07 (validade temporal), de acordo com a [especificação 4A](especificacao_motor_regras.md). Sem alterações ao modelo OWL, às fontes CSV ou aos serviços de persistência. A execução é exclusivamente de leitura. R07 é uma política proposta pelo projeto, não uma afirmação de regulamento institucional.

## Arquitetura

`motor_regras.py` seleciona uma versão explícita pelo seu IRI, lê os dados dessa versão e as referências necessárias, produz uma projeção RDF em memória, e congela os campos de cada aula e das referências (`Snapshot`, `AulaDados`). A projeção local percorre o grafo RDFLib; a remota executa uma única consulta SELECT através do `FusekiClient` em modo de leitura. Não carrega a ontologia completa do servidor nem mistura várias consultas de leitura. O TDB2 serve essa consulta numa leitura; não se presume uma transação que abranja pedidos HTTP diferentes. A leitura local pressupõe que o grafo não sofre mutações simultâneas.

A projeção mantém todos os valores de cada campo, incluindo relações inversas normalizadas, para não selecionar arbitrariamente dados ambíguos. As aulas têm IRI, pertença unívoca à versão e ocorrência permanente explicitamente tipada; uma representação duplicada da ocorrência ou uma pertença incompatível impede a avaliação. Não se considera que o motor substitua o validador integral de versões. A seleção é feita sobre asserções explícitas, sem inferência OWL. O motor só usa a versão selecionada, nunca agrega diferentes versões ou semestres.

`evaluate` seleciona as regras implementadas e devolve uma coleção de `Resultado` por regra. Cada resultado identifica a regra, estado, aula(s), ocorrência(s), motivo e evidência quantitativa/temporal. A versão consta do snapshot e do resumo. Nesta etapa existe um resultado por aula e regra; a estrutura aceita referências a várias aulas, a explorar nas fases de agrupamento. A ausência de uma regra executada não é conformidade. A sumarização inclui os quatro estados, inclusive zero para os estados que as regras atuais não usam.

## Regras operacionais

- **R01**: capacidade normal explicitamente conhecida e número de inscritos inteiro não negativo. Zero é válido; igualdade é conforme; excesso = inscritos − capacidade quando positivo. Sala/valor ausente, inválido ou múltiplo: indeterminado. Não se usa lotação reportada. Preserva a política da auditoria histórica, mesmo para aulas com dispensa de sala; não altera a materialização anterior de violações. A normalização das relações inversas permite ainda ler uma representação válida que só contenha a inversa.
- **R07**: data local `xsd:date`, início e fim locais `xsd:time`. Fim posterior ao início e data válida: conforme. Fim igual ou anterior: violação intradiária mesmo se a data faltar, quando ambas as horas são válidas. Valores ausentes, múltiplos, mal tipados ou com fuso horário: indeterminado quando não é possível determinar uma violação. Não presumir mudança de dia nem deduzir data do dia da semana. Usar Python em vez de depender da comparação SPARQL direta de `xsd:time`. Precisão suportada: até microssegundos; a fonte atual tem segundos. Não introduzir normalização temporal adicional.

A evidência preserva os valores observados disponíveis, não valores fictícios para ausências. O motor não grava resultados na base de dados nem atualiza a auditoria histórica. Revisões imutáveis da configuração/dados, identificadores de execução e transações pertencem à Fase 4F. A API atual é interna, não é uma interface de autorização.

## Execução

Na raiz do projeto, com a ontologia populada da Fase 2:

```powershell
python scripts\motor_regras.py --versao "https://example.org/ads/iscte#versaohorario-csv-iscte-2022-2023-s1-original"
python scripts\motor_regras.py --fuseki --versao "https://example.org/ads/iscte#versaohorario-csv-iscte-2022-2023-s1-original" --regra R01
python scripts\verificar_motor_regras.py --fuseki
python -m unittest discover -s tests -p test_motor_regras.py -v
```

Na Fase 4B, sem `--fuseki`, a fonte é `ontology/horarios.owl`; sem `--regra`, executava R01 e R07 (ver atualização 4C abaixo). `--regra` pode ser repetida para selecionar regras distintas. `--saida tmp/resultados-4b.json` produz resultados individuais em JSON e recusa sobrescrever o ficheiro. Não colocar dados gerados no Git. A verificação histórica usa uma referência regenerada da Fase 2 e compara estados e evidências quantitativas de capacidade com a auditoria anterior, aula a aula, nos três âmbitos. Com `--fuseki`, compara adicionalmente os resultados completos das duas regras, incluindo IRIs, motivos e evidências, entre as fontes. Exige o dataset histórico não modificado; não serve como verificador de versões futuras.

## Referência esperada

| Âmbito | Aulas | R01 conforme | R01 violação | R01 indeterminado | R07 conforme | R07 violação | R07 indeterminado |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1.º semestre | 25 849 | 20 292 | 3 338 | 2 219 | 25 849 | 0 | 0 |
| 2.º semestre | 33 | 8 | 0 | 25 | 33 | 0 | 0 |
| Indeterminado | 137 | 69 | 3 | 65 | 121 | 0 | 16 |
| Total | 26 019 | 20 369 | 3 341 | 2 309 | 26 003 | 0 | 16 |

O âmbito indeterminado pode ser auditado, mas não é um semestre comparável. Não há atribuições docentes inventadas. Os testes unitários exercitam limites, lacunas, multiplicidade, tipos, identidade, isolamento de versões, equivalência da projeção SPARQL num cenário sintético e ausência de mutações. A consulta remota real da Fase 4B foi validada no computador do utilizador (ver evidência de execução local); a regressão integral fica para a Fase 4G.

## Fase 4C — R02: duração consecutiva

A R02 avalia blocos por versão, data local válida, IRI de UC contextual, IRI do contexto de curso e designação individual de turma. Os turnos não separam blocos da mesma UC e turma. A representação histórica de turma tem um rótulo que pode listar várias designações separadas por vírgula; a divisão é feita apenas em memória, retirando espaços exteriores e repetições, sem alterar IRIs. Exigem-se referências unívocas e tipadas para turno, UC, curso e turma e um rótulo unívoco. Não se fundem contextos diferentes nem se pressupõe identidade de estudantes fora desse âmbito.

Ordenam-se os intervalos intradiários por início, fim e IRI. A união de intervalos contíguos evita duplicar a duração; uma pausa positiva, mesmo de um microssegundo, separa blocos. O limite é um inteiro positivo em minutos, 180 por defeito; igualdade é conforme e excesso estrito é violação. Uma aula isolada acima do limite também constitui violação. Sobreposições dentro do bloco são conservadas e assinaladas como indeterminadas (política conservadora de identidade de sessões); o valor da união é informativo, não uma violação confirmada. Nenhuma ocorrência é apagada. Uma aula sem dados suficientes tem um resultado indeterminado próprio, sem bloco inventado. A R07 continua a avaliar a validade temporal autonomamente.

Cada resultado de bloco identifica todas as representações/ocorrências, turma, UC, contexto, data, extremos temporais (microssegundos desde a meia-noite), duração em segundos, limite, excesso quando determinável e indicador de sobreposição. A duração é comparada em microssegundos inteiros. A ausência de dados noutros registos não permite concluir a conformidade global do horário: os blocos conformes referem-se aos intervalos observados no agrupamento. A política não resolve possíveis turmas partilhadas entre contextos distintos. Um resultado por bloco e um resultado por aula não agrupável são unidades diferentes: `regras.R02` conta resultados, enquanto `R02_detalhe` discrimina as unidades e conta as aulas distintas em violação. Uma aula pode participar em vários blocos de turmas distintas; nunca somar contagens de blocos como se fossem aulas. Na futura avaliação de qualidade serão necessárias métricas por ocorrência e cobertura explícita.

### Resultados sobre o snapshot histórico

| Âmbito | Blocos | Conformes (180) | Violações (180) | Blocos indeterminados | Aulas não agrupáveis | Aulas distintas em violação (180) | Violações (240) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1.º semestre | 35 544 | 34 303 | 1 228 | 13 | 46 | 1 809 | 875 |
| 2.º semestre | 30 | 16 | 14 | 0 | 0 | 17 | 0 |
| Indeterminado | 112 | 75 | 37 | 0 | 16 | 43 | 0 |
| Total | 35 686 | 34 394 | 1 279 | 13 | 62 | 1 869 | 875 |

A referência exploratória 4A foi reproduzida para os excessos e aulas afetadas. As 62 aulas não agrupáveis correspondem às 46 sem turma e às 16 sem data. O limite hipotético de 240 minutos é uma configuração alternativa de demonstração, não uma regra institucional. Alterá-lo não modifica o snapshot nem guarda uma nova revisão; a persistência pertence à 4F.

```powershell
python scripts\motor_regras.py --fuseki --versao "https://example.org/ads/iscte#versaohorario-csv-iscte-2022-2023-s1-original" --regra R02
python scripts\motor_regras.py --fuseki --versao "https://example.org/ads/iscte#versaohorario-csv-iscte-2022-2023-s1-original" --regra R02 --limite-duracao 240
python scripts\verificar_duracao.py --fuseki
python -m unittest discover -s tests -p test_duracao_regras.py -v
python -m unittest discover -s tests -p test_motor_regras.py -v
```

Sem seleção explícita de regras, o motor executa R01, R07 e R02. O verificador histórico `verificar_motor_regras.py` continua a avaliar explicitamente R01/R07. O teste de seleção foi adaptado para testar R02 como válida e R99 como inválida; as restantes garantias foram preservadas. `verificar_duracao.py` compara os resultados integrais nos dois limites e verifica a cobertura de todas as representações. A comparação Fuseki real foi confirmada na execução local da 4C. Os testes unitários (10 novos e 9 anteriores) e a reconciliação RDFLib foram executados no ambiente de análise. Não houve escritas RDF, alterações à ontologia ou aos CSV. A bateria integral fica para a Fase 4G. Sem Codex.

## Fase 4D — R03, R04 e R06: sobreposições

As três regras usam intervalos locais semiabertos `[início, fim)` validados pela mesma política temporal de R07. A versão é explícita; não são comparadas versões distintas. Dentro de cada data e recurso, ordenam-se os intervalos e mantém-se um conjunto ativo dos intervalos cujo fim é estritamente posterior ao novo início. Cada par não ordenado de representações aparece uma única vez por regra, mesmo quando várias designações de turma coincidem. Conservam-se as duas ocorrências, a data, os recursos coincidentes, os extremos da sobreposição em microssegundos e a duração em segundos. A ordenação de pares e recursos é determinística. Não há escritas RDF.

- R03: recurso é o IRI de sala atribuído, unívoco e tipado. Sem sala e com dispensa explícita, não aplicável; sem sala necessária/desconhecida ou com dados temporais inválidos, indeterminado. Uma sala atribuída apesar de dispensa entra na deteção. Um IRI tipado de sala fora do catálogo continua a ser um recurso de ocupação (a adequação pertence à R05).
- R06: recurso é o IRI unívoco e tipado do turno; não comparar códigos brutos de turnos. R03/R06 classificam intervalos idênticos como indeterminados (possíveis duplicados/partilhados), sem fundir as ocorrências. Sobreposição não idêntica no mesmo recurso é violação segundo a política adotada.
- R04: divide rótulos de turma por vírgula e preserva o contexto de curso. A coincidência de uma designação permite detetar candidatos; só a mesma UC contextual ou UC desconhecida, e possíveis sessões partilhadas (intervalo idêntico na mesma sala conhecida), impedem a classificação de violação entre aulas do mesmo contexto. Aulas de UCs distintas, do mesmo contexto, sobrepostas e sem estes indícios são violações segundo a política proposta, não uma confirmação de inscrições individuais. Contextos distintos são sempre indeterminados, mesmo quando os rótulos dos cursos têm interseção. As evidências guardam os contextos, as UCs e, quando aplicável e conhecida, a interseção dos códigos de curso. Uma revisão futura poderá usar uma identidade de turma ou sessão partilhada efetivamente confirmada; a fonte atual não permite essa resolução.

Cada resultado é um par candidato ou uma aula sem par. Uma aula com dados insuficientes tem um resultado individual indeterminado; uma aula elegível sem pares recebe conforme **nos recursos observáveis**. A ausência de pares não prova a conformidade global dos recursos com informação incompleta. Uma aula que aparece num par não recebe também um resultado individual conforme. Uma aula pode participar em vários pares e em pares com estados diferentes; os resumos detalhados distinguem pares, aulas distintas afetadas e cobertura. Não somar pares e aulas como se fossem a mesma unidade de medida.

### Reconciliação histórica em RDFLib

| Regra | Pares candidatos | Pares em violação | Pares indeterminados | Aulas distintas em violação | Aulas distintas em pares | Aulas não avaliáveis | Aulas sem par observado | Não aplicáveis |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| R03 | 0 | 0 | 0 | 0 | 0 | 1 029 | 23 765 | 1 225 |
| R04 | 931 | 568 | 363 | 744 | 1 152 | 62 | 24 805 | 0 |
| R06 | 0 | 0 | 0 | 0 | 0 | 16 | 26 003 | 0 |

Todos os pares R04 pertencem ao primeiro semestre: 579 no mesmo contexto (568 violações e 11 indeterminados por possível sessão partilhada/UC), 350 em contextos distintos com cursos em comum e dois sem cursos em comum (352 indeterminados por identidade transversal não demonstrada). Reproduzem-se os pares candidatos da 4A. Em R03, as 1 225 dispensas sem sala são não aplicáveis e os restantes 1 029 registos sem sala/dados suficientes são indeterminados. Os números não representam uma auditoria oficial à instituição.

```powershell
python scripts\motor_regras.py --fuseki --versao "https://example.org/ads/iscte#versaohorario-csv-iscte-2022-2023-s1-original" --regra R03 --regra R04 --regra R06
python scripts\verificar_conflitos.py --fuseki
python -m unittest discover -s tests -p test_conflitos_regras.py -v
```

Sem seleção explícita, o motor executa seis regras: R01, R07, R02, R03, R04 e R06. A verificação histórica compara os resultados integrais, incluindo evidências, entre os dois motores quando `--fuseki` é utilizado, e valida a referência, a unicidade dos pares e a cobertura de todas as representações. Os 11 novos testes e os 23 testes anteriores das etapas 4A–4C passaram no ambiente de análise (Python 3.13/RDFLib 7.5.0). A execução no Fuseki real foi confirmada na 4D e a regressão integral na 4G. A ontologia, os CSV e os dados históricos não foram alterados. Sem Codex.

## Fase 4E — R05, R08 e R09

A seleção predefinida do motor passa a incluir as nove regras. A R05 exige a seleção explícita de um catálogo (`--catalogo`), salvo dispensa explícita ou diagnóstico de requisito/sala em falta. A R09 exige `--mancha`; a ausência de política não é conformidade. As avaliações continuam exclusivamente em memória; não há revisão persistente, gravação de violações ou alteração à ontologia. A 4F estabeleceu a configuração e proveniência persistentes através de módulos separados (ver avaliações versionadas). A 4D foi validada no Fuseki real conforme o registo local.

### R05: catálogo explícito e equivalências

A política considera as colunas do CSV de referência completo: X representa presença e uma célula vazia representa ausência **nessa revisão**, não ausência física universal. O leitor recusa duplicados, linhas incompletas e marcas não reconhecidas. A identificação utiliza o rótulo unívoco da sala tipada e exige a coincidência do conjunto completo de características RDF tipadas com o catálogo selecionado para concluir conformidade/violação de um requisito mapeado. A evidência inclui SHA-256 canónico do CSV (CRLF normalizado), requisito, sala e alternativas/marcas observadas. O catálogo fornecido deve ser a referência apropriada à versão; não existe ainda ligação persistente automática da revisão do catálogo à versão. A ausência de marca e presença da alternativa nas características reais reportadas torna o resultado indeterminado; ausência no texto histórico não é prova de ausência física. Uma dispensa explícita de sala é não aplicável mesmo se existir sala atribuída. A R01 não é alterada.

Correspondência exata por defeito, sem equivalências inventadas. Um JSON opcional `--equivalencias` contém um objeto de requisitos sem coluna exata para listas não vazias de alternativas existentes no catálogo (disjunção, qualquer alternativa satisfaz); não pode redefinir uma coluna exata. `Lab ISTA` e `Sala/anfiteatro aulas` ficam sem correspondência até se definir uma política validada. A ausência de sala exigida, sala ausente do catálogo, dados contraditórios ou divergência entre RDF e referência são indeterminados. As classificações dependem da política proposta e não de uma auditoria institucional.

| Âmbito | Conforme | Violação | Indeterminado | Não aplicável |
|---|---:|---:|---:|---:|
| 1.º semestre | 20 091 | 584 | 3 993 | 1 181 |
| 2.º semestre | 2 | 2 | 4 | 25 |
| Indeterminado | 38 | 4 | 46 | 49 |
| Total | 20 131 | 590 | 4 043 | 1 255 |

Indeterminados: 2 953 sem mapeamento, 1 013 sem sala, 55 fora do catálogo, 16 requisitos desconhecidos e seis evidências contraditórias. Os 596 casos sem X da 4A dividem-se em 590 violações e seis indeterminações. Reproduzidos os totais exploratórios da 4A.

### R08: atribuições explícitas e cobertura

Só `lecionadaPor` (ou `leciona` inversa) à representação de Aula na versão em análise conta como atribuição efetiva. As ligações a turnos globais, a associação curricular, a coordenação e os candidatos não bastam: um turno pode estar associado a aulas de várias versões ou períodos. Uma futura atribuição qualificada de turno deverá ser resolvida explicitamente em representações autorizadas. Não se escolhe automaticamente um professor, mesmo que seja o único candidato. Professores devem ter IRI e tipo explícito. Vários professores efetivos por aula são admitidos; pares são únicos e preservam a lista de docentes comuns. Intervalos idênticos são indeterminados por possível sessão partilhada. Uma atribuição válida ainda pode comprovar um conflito quando outra referência é inválida; o par guarda a indicação de atribuições incompletas. Se houver aulas não avaliáveis na versão, aulas conhecidas sem pares ficam indeterminadas devido à cobertura incompleta. Mesmo com todas as aulas atribuídas, conforme significa ausência de conflito observado entre atribuições explícitas, não garantia institucional. No histórico, 26 019 indeterminações, nenhum par. Não houve simulação no grafo histórico.

### R09: política explícita por versão

`--mancha` recebe JSON com `versao` (IRI), `identificador` e `dias` (objeto de chaves de dia ISO 1 a 7 para listas de pares de horas locais HH:MM:SS). Exemplo de estrutura exclusivamente sintética: `{"versao":"https://example.org/ads/iscte#demo-4e-versao","identificador":"DEMO","dias":{"1":[["08:00:00","12:00:00"],["13:00:00","18:00:00"]],"7":[]}}`. Dia omitido significa política desconhecida, lista vazia significa explicitamente fechado. Janelas positivas e não sobrepostas; janelas adjacentes unem-se. A aula deve caber integralmente numa janela contínua; atravessar uma pausa constitui violação. Data/intervalo inválido, política inexistente, de outra versão ou dia omitido: indeterminado. Sem política oficial, 26 019 indeterminações no histórico. Não se adotou uma mancha institucional fictícia.

`demonstrar_regras_4e.py` constrói três aulas e dois professores fictícios num grafo em memória independente, sem Fuseki: um par R08 em violação (30 minutos, duas aulas) e uma aula R09 fora da janela de demonstração (08h–18h). Nenhuma escrita no histórico.

```powershell
python scripts\motor_regras.py --fuseki --versao "https://example.org/ads/iscte#versaohorario-csv-iscte-2022-2023-s1-original" --catalogo data\sample\salas.csv --regra R05 --regra R08 --regra R09
python scripts\demonstrar_regras_4e.py
python scripts\verificar_adequacao_docentes_mancha.py --fuseki
python -m unittest discover -s tests -p test_adequacao_docentes_mancha.py -v
python -m unittest discover -s tests -p "test_*regras.py" -v
```

14 novos testes e 34 testes anteriores do motor passaram (Python 3.13/RDFLib 7.5.0). Reconciliação integral em RDFLib das três novas regras concluída; a equivalência Fuseki real foi confirmada na 4E e a bateria integral na 4G. Sem Codex. Nenhuma alteração aos CSV, à ontologia ou à base de dados histórica.

## Auditoria conjunta (Fase 4G)

`python scripts/verificar_fase_4.py --fuseki` avalia simultaneamente as nove regras com o catálogo de salas, limite R02 de 180 minutos, sem equivalências adicionais e sem política de mancha. Confirma os estados de referência, a cobertura das representações e as identidades das ocorrências em cada âmbito; compara as impressões digitais dos resultados completos (estado, identificadores, motivo e evidência), independentemente da ordem das linhas. Não escreve na base de dados. A auditoria em RDFLib 7.5.0 passou nas 27 combinações de regra e âmbito. A execução no Fuseki real passou nas 27 combinações e a regressão integral de 243 testes passou em 309,173 s. Os testes de persistência da Fase 3D que requerem um dataset sem grafos nomeados não devem ser executados diretamente no dataset atual; os testes unitários usam cenários isolados. Os resultados da R02 contam blocos ou aulas não agrupáveis, os de conflito contam pares ou aulas sem par; não somar estes resultados como número de aulas únicas. A R08 e a R09 são indeterminadas nos dados históricos, mas possuem cenários sintéticos aprovados.

Os quatro validadores de integridade terminaram com zero diagnósticos. O grafo padrão conserva as contagens de referência, e o registo de publicação contém as duas avaliações e duas revisões, sem grafos em falta ou não registados. O Git não apresentou alterações a `data/` ou `ontology/`. O `ResourceWarning` HTTP simulado e os avisos de depreciação do RDFLib são pontos de manutenção, sem falhas na bateria. Ver [execução local final](evidencias/fase-4g/execucao-local.txt).
