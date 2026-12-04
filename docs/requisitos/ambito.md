# Âmbito e critérios de aceitação — ADS

Projeto 1 — Gestão de horários do ISCTE. Requisitos atribuídos ao grupo: 2, 5 e 7.
Fonte: enunciado Moodle26 ADS_03754, pp. 1–3, última alteração indicada em 9/10/2026.

| ID | Requisito | Critérios de aceitação propostos |
|---|---|---|
| R2 | Transformar informação num modelo de dados e motor de base de dados que suportem consulta e atualização; representar regras atuais, permitir a sua evolução e mostrar violações. | Dados importados com proveniência; consultas e atualizações persistentes; regras configuráveis; deteção demonstrável de capacidade e duração consecutiva superior a três horas, com dados insuficientes diferenciados. |
| R5 | Comparar a qualidade de variantes de um horário do mesmo semestre, propostas por diferentes utilizadores. | Criar pelo menos duas variantes com autoria e identidade de aulas preservadas; comparar no mesmo âmbito e com os mesmos critérios; mostrar métricas, diferenças e cobertura. |
| R7 | Gerir solicitações de mudanças de salas num horário em uso ao longo do semestre. | Submeter, consultar, decidir e aplicar um pedido autorizado; verificar disponibilidade e adequação; conservar histórico; rejeição não modifica o horário. |
| RT | Adotar processo e plataforma digital de gestão, publicar artefactos no GitHub e documentar com notações de engenharia de software/processos. | Backlog, registos de gestão e evidências de trabalho; documentação UML/BPMN e instruções de reprodução no repositório. |

## Fora do âmbito

Não se pretende implementar recolha geral de novas fontes (R1), geração automática de horários (R3), distribuição global automática de salas (R4), aulas de substituição (R6), alterações ad hoc complexas (R8) ou colaboração em tempo real (R9). Utiliza-se a recolha já existente como entrada, sem a substituir. A criação de variantes e a consulta de salas disponíveis para um pedido são parte dos requisitos atribuídos.

## Implementação e validação

- Protégé e `ontology/modelo.owl` são a fonte do conhecimento conceptual.
  RDFLib importa os dados e o Fuseki/TDB2 mantém a persistência RDF.
  A aplicação web utiliza Flask e Jinja2.
- A [matriz](../arquitetura/matriz_rastreabilidade.csv) aponta para as
  provas dos três requisitos atribuídos. A
  [campanha da Fase 10](../arquitetura/evidencias/fase-10/execucao-local.md)
  verifica os serviços e o funcionamento da aplicação.
- Os dados de 2022/2023 são históricos. A demonstração de um horário
  em vigor usa uma cópia operacional com contas e operações de ensaio.
  Uma associação docente–UC, por si só, não estabelece lecionação
  de aulas ou turnos.
- Para o requisito transversal, os diagramas, o backlog, a documentação
  e a publicação Git estão demonstrados. A
  [gestão do projeto](../gestao/processo.md) regista o que resta confirmar
  sobre a coordenação do grupo e a entrega.
