# Fase 10 — validação final

Execução integral `20261204-011122-integral-7b781319`, 4 de dezembro de 2026.
Base: `e99cf14d5afaa4047721ad4d1b920a7d351760c2` (branch `goncalo`).
Duração: 4988,741 s. Onze etapas aprovadas, sem resultados incompletos.

## Resultados

| Etapa | Segundos | Estado |
|---|---:|---|
| preflight | 6,372 | Aprovada |
| integridade-inicial | 60,494 | Aprovada |
| regressao | 1205,439 | Aprovada |
| requisito-2-regras | 114,685 | Aprovada |
| requisito-2-servicos | 23,074 | Aprovada |
| requisito-5-s1 | 1822,376 | Aprovada |
| requisito-7-s1 | 1483,827 | Aprovada |
| persistencia-tdb2 | 43,968 | Aprovada |
| interface-s2 | 83,248 | Aprovada |
| interface-s1 | 62,017 | Aprovada |
| integridade-final | 81,463 | Aprovada |

- Regressão integral: 540 testes executados e aprovados, zero falhas, erros ou ignorados; 1195,262 s segundo o unittest (1205,439 s incluindo a etapa). Os 528 testes de referência e os 12 novos foram identificados no inventário. O log contém avisos de descontinuação e limpeza de recursos, sem falhas.
- R2: equivalência Fuseki/RDFLib nas 27 combinações regra/âmbito, abrangendo 26 019 ocorrências; duas revisões e avaliações históricas R02 (1228 e 875 resultados em violação, respetivamente 180 e 240 minutos). Doze operações recusadas no ensaio de serviços; zero tentativas de escrita no histórico.
- R5: duas propostas s1, dois autores sintéticos, 25 849 aulas por proposta, 77 717 representações no total e 26 019 identidades permanentes. R01: A 20 292 conformes/3338 violações/2219 indeterminadas; B 20 293/3337/2219. Cobertura comum 91,415529%; pontuações A 85,873889 e B 85,878121. Cinco valores de referência reproduzidos. Duas avaliações publicadas, um relatório persistido e zero escritas RDF durante a comparação de qualidade. Ambas apresentam violações observadas; a classificação não certifica viabilidade global. Política demonstrativa com R01 ponderada.
- R7: pedido sintético sobre uma ocorrência histórica s1; C5.02 para a designação de origem `2,00E+04`, 39 inscritos e capacidade 50. Uma ocorrência alterada, 25 848 iguais, cinco versões, 77 717 representações, 26 019 identidades permanentes. Quatro eventos, três análises, 393 alternativas, zero diagnósticos de pedidos e versões. Avaliação R01/R05/R07 publicada. Reabertura do TDB2 confirmou pedido aplicado, eventos e impressão digital da avaliação (750 180 triplos). Disponibilidade segundo os dados registados, não reserva externa.
- Interface: fluxos operacionais em s2 (33 aulas) e consultas em s1 (25 849 aulas), três perfis, 28 capturas Chromium e larguras de 1440, 820 e 390 px. Os estados de indisponibilidade e incerteza foram exercitados com falha injetada e fixture, respetivamente. A comparação web parcial cobre 8/33 ocorrências (24,242424%).
- Recuperação: testes de interrupção de processos HTTP/trabalhador com efeito de escrita simulado e saída abrupta, bloqueio persistente e reconciliação sem repetição; não equivalem a uma interrupção física da JVM durante um commit TDB2. Reutilização de avaliações verifica referências e conteúdo RDF publicado.
- Integridade: documentos JSON inicial/final do histórico idênticos; hashes locais protegidos idênticos; 636 365 triplos no grafo padrão, 26 019 aulas e ocorrências, 467 docentes, 2421 atividades docentes, três versões originais e duas avaliações publicadas preservadas. Main e referência remota local permaneceram em `9ee75f9`. A branch de trabalho permaneceu sobre a base de referência durante a campanha.

## Limites e rastreabilidade

A revisão independente do ZIP verificou CRC, SHA-256, 540 entradas distintas do log da regressão, a igualdade das evidências inicial/final e a sintaxe dos 12 ficheiros Python incluídos. Não repetiu a campanha local, não acedeu ao Fuseki nem verificou diretamente os TDB2 preservados no computador do operador. Os testes de recuperação são controlados; não constituem prova de tolerância a todas as falhas distribuídas. Não foi demonstrada uma instalação limpa numa segunda máquina nesta campanha. R08 e R09 mantêm os limites de cobertura docente e de mancha horária documentados. A medição de memória por processo não agrega descendentes, JVM, navegador e sistema; não usar os valores de cerca de 4 MiB como consumo global do Python ou da campanha.

O executor é uma campanha histórica vinculada ao commit de partida, não um comando de regressão genérico para o commit de encerramento. Depois do commit, o preflight estrito recusa a nova referência; não alterar a referência apenas para simular a reprodução da campanha original. O comando de regressão isolada continua a ser `python -m unittest discover -s tests -v --durations 30`.

Arquivo de evidências original: `ADS_Fase_10_Resultados.zip`, 95 ficheiros, 4 949 155 bytes, SHA-256 `f10951299a269ac9ca4ee5d2a9d4d8a7cfa85c359b3c311552067572c459e2dd`. Guardar este arquivo e os artefactos volumosos localmente. Os resultados selecionados neste diretório permitem consultar as provas principais sem incluir bases de dados, credenciais ou pacotes RDF.
