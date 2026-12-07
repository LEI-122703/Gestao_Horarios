# Guião de demonstração académica

Duração indicativa de **12 minutos**, ajustável ao tempo atribuído pelo docente.
Use uma cópia operacional de `s2` com 33 aulas. A prova de escala s1 fica
disponível como evidência previamente validada.
Para mostrar R08/R09 com dados explicitamente simulados em s1, consulte
[o cenário docente e de mancha horária](cenario_demonstracao_docentes.md).
Prepare essas avaliações antecipadamente e conserve o ensaio rápido s2.

## Preparação

- Execute o [manual de instalação](instalacao.md),
  confirme o Fuseki e o trabalhador e abra contextos separados de
  navegador para dois autores, um responsável e o administrador.
  Use contas sintéticas.
- Prepare duas propostas do mesmo semestre com autores diferentes.
  Guarde pelo menos um rascunho adicional para a edição ao vivo.
  Submeta e avalie as duas propostas com a mesma revisão. Guarde um
  relatório de qualidade para mostrar se o processamento em sessão atrasar.
- Configure o ensaio de qualidade com peso positivo só no critério
  de sobrelotação, em modo de interseção comum com mínimo de 20%.
  Identifique claramente a política de demonstração e a eventual
  cobertura parcial. Abra antecipadamente a avaliação com violações.
- Tenha uma proposta em vigor. Confirme uma aula e uma alternativa
  favorável pelos dados locais. Pode deixar um pedido em análise para
  demonstrar aprovação e aplicação. Guarde outro pedido já aplicado
  como alternativa de apresentação.
- Tenha abertos os resultados de escala em s1. Use o
  [manual por perfil](manual_utilizacao.md) como referência.

## Roteiro

### 0–2 min — Problema, arquitetura e ontologia

Explique a gestão de horários a partir dos CSV históricos de 2022/2023.
Mostre o [diagrama de componentes](arquitetura/arquitetura.md) e
distinga o modelo conceptual, a exportação gerada e o TDB2. Use uma
aula para explicar a ocorrência permanente e a sua representação em
cada versão. Mostre o indicador de ambiente operacional.

### 2–5 min — Requisito 2

Como utilizador, filtre os horários, abra o detalhe e altere em conjunto
as horas de início e fim de uma aula do seu rascunho. Mostre a confirmação
e a distinção do original em leitura. Como responsável, mostre a revisão
de regras, a avaliação preparada e a evidência de uma violação. Explique
porque um resultado de informação insuficiente fica indeterminado.

### 5–8 min — Requisito 5

Mostre as duas propostas s2 e a diferença estrutural. Selecione as
avaliações e a política e abra a tarefa ou o relatório já guardado.
Explique cobertura, pesos, exclusões, classificação e viabilidade.
O cenário reproduzido na instalação limpa cobriu **8 de 33** ocorrências
no critério demonstrativo. Mostre também a
[prova s1](validacao.md#resultados-da-auditoria-integral) de 25 849
aulas por proposta e cobertura de 91,415529%.

### 8–11 min — Requisito 7

Mostre a aula em vigor e o formulário de submissão. Troque para o
responsável e abra as alternativas. Destaque os resultados separados
de disponibilidade, capacidade e adequação. Aprove com fundamento,
peça a aplicação e mostre a tarefa, a timeline e a versão resultante.
Na [prova s1](validacao.md#resultados-da-auditoria-integral), mudou
uma ocorrência e as restantes 25 848 mantiveram-se.

### 11–12 min — Validação e limites

Apresente a [auditoria](validacao.md)
de 540 testes e 11 etapas e a instalação limpa no mesmo computador.
Mencione o recorte histórico, as lacunas docentes e de mancha horária
e a diferença entre disponibilidade registada e uma reserva externa.

## Alternativas durante a sessão

- **Operação demorada** — Abra o relatório ou o pedido aplicado já
  preparado e explique o estado da tarefa em curso.
- **Navegador indisponível** — Use o [manual](manual_utilizacao.md),
  o BPMN e os resultados s1 da auditoria.
- **Fuseki indisponível** — Use o diagrama e os relatórios já guardados. Se houver tempo, reinicie o mesmo armazenamento e confirme
  os estados. Uma tarefa incerta fica para inspeção e reconciliação.
