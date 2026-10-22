# Relatório de qualidade dos dados

Análise dos ficheiros `data/sample/horarios.csv` e `data/sample/salas.csv`,
usando o mesmo leitor CSV e as mesmas funções de conversão do gerador da
ontologia. Os números abaixo descrevem os ficheiros presentes no projeto.
A auditoria executa a consulta declarativa `knowledge/consultas/capacidade.rq`
por RDFLib. Os resultados não constituem inferência OWL/SWRL; a classe
`AulaSobrelotada` depende da execução da regra SWRL num motor compatível.

## Resumo

| Verificação | Resultado |
|---|---:|
| Registos de aulas no CSV | 26 019 |
| Aulas sem data (`Dia` vazio) | 16 |
| Datas não vazias que falharam a conversão | 0 |
| Aulas sem sala atribuída (`Sala da aula` vazia) | 2 254 |
| Registos do catálogo de salas | 131 |
| Salas com nomes distintos no catálogo | 131 |
| Nomes de sala distintos referenciados nos horários | 99 |
| Salas referenciadas que existem no catálogo | 98 |
| Salas distintas representadas na ontologia | 132 |

## Aulas sem data

Os 16 registos têm o campo `Dia` realmente vazio no CSV. Não são datas
preenchidas que tenham falhado o parser. As outras 26 003 datas não vazias
foram convertidas com sucesso a partir do formato `DD/MM/AAAA`.

Exemplos (número de linha incluindo o cabeçalho):

| Ficheiro / linha | Curso | Turno | Hora de fim |
|---|---|---|---|
| `horarios.csv:3921` | CEFORGEP | SeP_(F)TP02 | 18:00:00 |
| `horarios.csv:6495` | DHESD | 03963S01 | 20:00:00 |
| `horarios.csv:17794` | DP, DPSL | 03945S01 | 16:30:00 |
| `horarios.csv:18692` | MF | 02036S01 | 20:30:00 |
| `horarios.csv:19939` | DPAGE | TPAGE_(0)S01 | 20:30:00 |

As 16 linhas são: 3921, 6495, 8259, 17794, 17795, 17796, 17797, 17799,
17801, 17802, 17805, 18692, 18693, 19939, 19940 e 23081.
Não é seguro inferir as datas a partir do dia da semana ou de outras aulas;
esses valores permanecem ausentes.

## Aulas sem sala atribuída

Em 2 254 registos, `Sala da aula` está vazio. Por exemplo, as linhas 63, 90,
102 e 115 não indicam sala, embora tenham turno, data e horas. As 16 aulas
sem data também estão entre os registos sem sala. O importador preserva essas
aulas, mas não cria a relação `ocorreEm` quando o campo está vazio.

Sem sala não existe capacidade normal a consultar. A auditoria operacional
marca essas aulas como **Indeterminado**, sem criar evidência de violação.

## Diferença no número de salas

O catálogo contém 131 salas distintas. Dos 99 nomes de sala diferentes
referenciados em horários, 98 correspondem a indivíduos criados a partir do
catálogo e reutilizam o mesmo identificador RDF. A referência adicional é
`0S08`, que surge, por exemplo, em `horarios.csv:3588`, mas não consta de
`salas.csv`. Por isso, a ontologia contém os 131 indivíduos do catálogo e
mais o indivíduo `Sala-0S08`, referenciado por aulas, totalizando 132.

`0S08` surge em 55 aulas. Como não existe no catálogo, não tem
`capacidadeNormal` na ontologia. O campo `Lotação` do horário não é usado
como substituto: é um campo distinto e não foi estabelecida equivalência
semântica com a capacidade normal do catálogo.

## IDs e colisões observadas

Os CSV não disponibilizam um identificador próprio da aula. Os turnos têm
códigos, mas esses códigos não identificam isoladamente a ocorrência de uma
aula; a UC é identificada pelo curso e pela designação. A análise não
encontrou colisões de slug entre os nomes observados de sala, curso, turno,
turma ou UC. Os IDs de aulas continuam a ser hashes do conteúdo integral do
registo: mudar a sala, o horário ou qualquer outra coluna altera o ID. Um
identificador de ocorrência de aula fornecido pela origem permitiria maior
estabilidade entre versões; não foi inventado um ID para o substituir.

## Resultados da auditoria operacional

Na execução de `scripts/validar_capacidade.py` sobre a importação atual:

- **20 369** aulas estão conformes;
- **3 341** excedem a capacidade normal da sala;
- **2 309** são indeterminadas: 2 254 sem sala e 55 na sala `0S08`, sem
  capacidade normal conhecida.

Estes números descrevem a comparação `inscritosTurno > capacidadeNormal`;
não corrigem nem completam os dados de origem. O CSV detalhado é
`reports/violacoes_capacidade.csv`.
