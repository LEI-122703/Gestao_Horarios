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

## Decisões por validar

- Protégé e `ontology/modelo.owl` mantêm-se como fonte do conhecimento conceptual; os scripts apenas populam e consultam.
- Proposta técnica: Fuseki/TDB2 para persistência RDF e Flask para a interface. Validar com o grupo antes da adoção.
- Proposta de gestão: Scrum adaptado e GitHub Projects. Confirmar processo, membros, responsáveis e prazos reais.
- Confirmar regras institucionais, calendário histórico por curso/semestre, identidade das aulas e significado de registos partilhados/duplicados.
- Não inferir lecionação de aulas ou turnos apenas a partir de associações docentes–UC.
- Os dados de 2022/2023 são históricos; a demonstração de horário em vigor será uma simulação documentada, a menos que haja dados atuais autorizados.
