# Fase 11 — Revisão independente do arquivo

Data: 4 de dezembro de 2026.

Base comparada: `ADS_Fase_11_Base.zip`, commit
`208bd92b72d876297e685eb654c9f3e8c2e8eb59`.
Arquivo revisto: `ADS_Fase_11_Review.zip`, 463 ficheiros,
18 059 521 bytes, SHA-256
`0fef02302c8ac189ce03931615ace1755d2ed002efb18a981a1276605a2f7a12`.

## Verificações efetuadas sobre os arquivos

- Integridade ZIP confirmada; todos os 400 ficheiros da base presentes.
- Após normalização LF/CRLF, 11 ficheiros anteriores modificados,
  todos de documentação; 10 novos ficheiros de documentação e evidência,
  mais 53 ficheiros temporários de revisão.
- Nenhuma alteração funcional, aos testes, aos dados ou à ontologia.
- Sintaxe de 132 ficheiros Python verificada por AST; 540 métodos de teste
  identificados. A regressão de 540 testes da Fase 10 não foi repetida.
- 24 hashes de ficheiros protegidos presentes coincidem com o manifesto.
  O 25.º, relativo a `ontology/horarios.owl`, não pôde ser verificado
  diretamente porque a exportação local não integra o ZIP.
- 303 referências Markdown locais verificadas quanto à existência do destino,
  sem falhas; os registos do operador abrangem 542 referências locais.
- XML do BPMN e dez SVG analisados; referências sourceRef, targetRef e
  bpmnElement existentes. Os registos do operador documentam a validação
  XSD e a renderização dos seis diagramas Mermaid de estilo UML.
- Revisão das capturas Chromium e das vistas de componentes e BPMN;
  manuais, guião, README e rastreabilidade adequados ao âmbito atribuído.

## Reprodução local reportada pelo operador

Os resultados estruturados documentam 26 019 aulas e ocorrências,
467 docentes, 2 421 atividades docentes, duas avaliações publicadas,
comparação demonstrativa de 8/33 ocorrências e um pedido aplicado com
32 ocorrências preservadas. A persistência após reabertura foi registada.
A instalação limpa decorreu numa cópia nova no mesmo computador;
esta revisão do arquivo não repetiu o ensaio em Windows.

## Conclusão

Sem bloqueios técnicos identificados para publicar a Fase 11 na branch
`goncalo`. A revisão não equivale a uma certificação de produção.
O registo de terminal de 4 de dezembro de 2026 confirma o push de
`2962444fb94c3365e03ac87c42d7755495eef769` para `origin/goncalo`,
com working tree limpa. A comparação do ZIP desse commit com a base
F10 confirmou 410 ficheiros, sem alterações funcionais. Este complemento
integra as evidências de encerramento que não constavam desse commit.
Autoria, responsabilidades, plataforma de coordenação, acesso do docente
e integração das contribuições do grupo continuam a cargo dos intervenientes. Não foi efetuado merge na `main`.
