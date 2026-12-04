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

As datas em falta permanecem por preencher.

## Distribuição temporal e semestres

Datas de **2022-09-02** a **2023-06-07**. Há registos em 142 dias distintos.

- 2022-09 — 5340 registos.
- 2022-10 — 8668 registos.
- 2022-11 — 9127 registos.
- 2022-12 — 2718 registos.
- 2023-01 — 107 registos.
- 2023-02 — 20 registos.
- 2023-03 — 13 registos.
- 2023-04 — 9 registos.
- 2023-05 — 0 registos.
- 2023-06 — 1 registos.

Intervalos de pelo menos sete dias consecutivos sem registos entre as datas extremas: 2022-12-23 a 2023-01-01, 2023-03-25 a 2023-04-04, 2023-04-21 a 2023-06-06.

Classificação pela data de início da aula no calendário associado à origem.

- 1.º semestre — 25849 registos.
- 2.º semestre — 33 registos.
- Indeterminado (interrupção letiva) — 16 registos.
- Indeterminado (período de avaliação) — 105 registos.
- Indeterminado (sem data) — 16 registos.

[Calendário letivo do Iscte 2022/2023](https://area-estudante.iscte-iul.pt/contents/estudantes/informacao-academica/calendarios/1172/calendario-letivo).

## Salas e capacidades

Exemplos de linhas sem sala: 63, 90, 102, 115, 116.
O importador conserva essas aulas e omite `ocorreEm` quando a sala está vazia. A auditoria trata os dados insuficientes como indeterminados, sem criar violações.

- `0S08` não consta do catálogo: 55 aulas; primeira referência em `horarios.csv:3588`. As capacidades do catálogo são desconhecidas.

`Lotação` é conservada como `lotacaoReportada` e não substitui a capacidade normal desconhecida do catálogo.

## Identificadores e colisões

Os CSV não fornecem um identificador imutável da ocorrência. Os códigos de turno não identificam isoladamente uma aula. Os IRIs das representações originais conservam as suas chaves e cada linha fica ligada a uma ocorrência permanente. As estratégias e os limites de reimportação estão descritos na [documentação de identidade e temporalidade](../docs/arquitetura/identidade_e_temporalidade.md).
Colisões de slug entre designações distintas observadas: Sala: 0; Curso: 0; Turno: 0; Turma: 0; UC: 0.

## Resultados da auditoria operacional

- Conforme: **20369** aulas.
- Violação: **3341** aulas.
- Indeterminado: **2309** aulas.

A comparação é `inscritosTurno > capacidadeNormal`. O detalhe é gerado
localmente em `generated/violacoes_capacidade.csv` pelo procedimento de
[instalação](../docs/instalacao.md#1-preparar-o-python-e-a-exportação).
