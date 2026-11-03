# Relatório de qualidade dos dados

Análise de `data/sample/horarios.csv` e `data/sample/salas.csv`, com o mesmo leitor CSV e as mesmas conversões da importação. Este relatório é regenerado automaticamente.

A auditoria executa `knowledge/consultas/capacidade.rq` por RDFLib. Os resultados não são inferência OWL/SWRL; `AulaSobrelotada` depende de um motor compatível.

## Resumo

- Registos de aulas no CSV: **26019**.
- Aulas com Dia vazio: **16**.
- Datas não vazias que falharam a conversão: **0**.
- Aulas sem sala atribuída: **2254**.
- Registos do catálogo de salas: **131**.
- Salas distintas no catálogo: **131**.
- Salas distintas referenciadas nos horários: **99**.
- Salas referenciadas existentes no catálogo: **98**.
- Salas distintas representadas na ontologia: **132**.

## Datas ausentes ou inválidas

Datas não vazias convertidas: 26003.
Linhas com Dia vazio (incluindo o cabeçalho na numeração): 3921, 6495, 8259, 17794, 17795, 17796, 17797, 17799, 17801, 17802, 17805, 18692, 18693, 19939, 19940, 23081.
Linhas com data não vazia inválida: nenhuma.

- `horarios.csv:3921`: curso `CEFORGEP`, turno `SeP_(F)TP02`, fim `18:00:00`.
- `horarios.csv:6495`: curso `DHESD`, turno `03963S01`, fim `20:00:00`.
- `horarios.csv:8259`: curso `MEEC`, turno `01158TP01`, fim `20:00:00`.
- `horarios.csv:17794`: curso `DP, DPSL`, turno `03945S01`, fim `16:30:00`.
- `horarios.csv:17795`: curso `DP, DPSL`, turno `03945S01`, fim `18:30:00`.

Não se deduzem datas a partir do dia da semana ou de outras aulas; as lacunas permanecem ausentes.

## Salas e capacidades

Exemplos de linhas sem sala: 63, 90, 102, 115, 116.
O importador conserva essas aulas e omite `ocorreEm` quando a sala está vazia. A auditoria trata os dados insuficientes como indeterminados, sem criar violações.

- `0S08` não consta do catálogo: 55 aulas; primeira referência em `horarios.csv:3588`. As capacidades do catálogo são desconhecidas.

`Lotação` é conservada como `lotacaoReportada` e não substitui a capacidade normal desconhecida do catálogo.

## Identificadores e colisões

Os CSV não fornecem um identificador imutável da ocorrência. Os códigos de turno não identificam isoladamente uma aula. Os IDs das aulas usam todas as colunas e um sufixo para preservar linhas duplicadas; mudar o conteúdo altera o ID.
Colisões de slug entre designações distintas observadas: Sala: 0; Curso: 0; Turno: 0; Turma: 0; UC: 0.

## Resultados da auditoria operacional

- Conforme: **20369** aulas.
- Violação: **3341** aulas.
- Indeterminado: **2309** aulas.

A comparação é `inscritosTurno > capacidadeNormal`; os dados de origem não são corrigidos ou completados. O detalhe está em [resultados de capacidade](generated/violacoes_capacidade.csv).
