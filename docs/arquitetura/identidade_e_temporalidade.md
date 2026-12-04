# Identidade das ocorrências e calendário

Cada `Aula` tem uma representação por versão e aponta para uma
`OcorrenciaAula` permanente. Uma variante recebe representações
próprias. Uma edição de sala, data ou hora conserva a ligação à
ocorrência. O [modelo de domínio](uml_dominio.md#classes-de-domínio)
mostra como essa identidade liga o horário, as avaliações e os pedidos.

## Identificadores da importação

A chave permanente é o SHA-256 completo dos pares coluna/valor,
ordenados por coluna e representados em JSON UTF-8. Repetições
integrais recebem ordinais distintos. Os IRIs das representações
originais conservam a assinatura histórica e o ordinal. Quando
essa assinatura coincide para conteúdos diferentes, a ordem
lexicográfica dos conteúdos separa os ordinais.

A mesma população conserva o conjunto de identidades quando se altera
a ordem das linhas. A reimportação de um CSV externo com conteúdos
diferentes pode exigir uma chave persistida ou reconciliação explícita.
O algoritmo mantém a multiplicidade dos duplicados e conserva as
designações de origem.

## Classificação letiva

O [calendário versionado](../../knowledge/calendario_iscte_2022_2023.json)
associa a classificação ao SHA-256 canónico do CSV. A única
normalização do hash é a conversão de CRLF para LF. Mudanças na ordem
das linhas ou nos seus conteúdos exigem confirmar a associação ao
calendário. O SHA-256 dos bytes importados integra a proveniência.

A classificação considera a data de início da aula e as janelas
de aulas, excluindo interrupções e avaliações. O âmbito fica
indeterminado para datas ausentes, inválidas ou fora dessas janelas.
O resultado histórico é **25 849** em s1, **33** em s2 e **137**
indeterminadas. Destas, 105 recaem nos períodos gerais de avaliações,
16 em interrupções e 16 não têm data. São resultados do calendário
geral; o CSV não identifica o semestre curricular de cada UC.

Fontes do calendário: [calendário letivo do Iscte](https://area-estudante.iscte-iul.pt/contents/estudantes/informacao-academica/calendarios/1172/calendario-letivo)
e [orientações pedagógicas de 2022/2023](https://www.iscte-iul.pt/assets/files/2022/12/07/1670427928729_Pedagocical_Guidelines.pdf#page=19).
