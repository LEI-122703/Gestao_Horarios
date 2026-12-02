# Processo de trabalho — proposta inicial

Estado: proposta a validar pelo grupo; não representa sprints ou reuniões já realizados.

- Plataforma: GitHub Issues + GitHub Projects (ou a plataforma já adotada pelo grupo).
- Processo: Scrum adaptado; definir responsáveis, duração dos sprints, objetivos e reuniões com o grupo.
- Colunas propostas: Backlog, Ready, In Progress, Review, Done.
- Cada tarefa deve ter um responsável, critérios de aceitação, referência ao requisito e evidência de validação.
- Branches de trabalho e pull requests para `main`; evitar alterações concorrentes ao mesmo OWL. O responsável pela ontologia integra edições no Protégé e verifica os axiomas.
- Não versionar `.venv`, caches, dados gerados ou credenciais. Preservar CSV originais e não colocar dados pessoais adicionais sem autorização.

## Definition of Done

1. Critérios de aceitação satisfeitos e testados.
2. Código e conhecimento revistos, sem regressões injustificadas.
3. Documentação, instruções e limitações atualizadas.
4. Alterações à ontologia validadas no Protégé com motor compatível quando aplicável.
5. Commit e revisão no GitHub; evidência real registada na tarefa.

## Sequência proposta

F0 referência e planeamento; F1 modelo conceptual; F2 importação; F3 persistência; F4 regras; F5 consulta/atualização; F6 versões; F7 comparação; F8 pedidos; F9 interface; F10 testes integrados; F11 documentação e entrega. Documentação e testes acompanham cada fase. Não definir datas ou responsáveis fictícios.
