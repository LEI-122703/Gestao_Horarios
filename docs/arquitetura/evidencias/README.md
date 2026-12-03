# Evidências de validação da ontologia

- [Fase 1A](fase-1a/) — log HermiT, capturas de HermiT, Drools e SQWRL
  e verificação posterior da reconciliação com a exportação de referência.
- [Fase 1B](fase-1b/) — capturas no Protégé, verificações diretas dos
  motores e reconciliação das 26 019 aulas entre as duas fases.
- [Fase 1B.1](fase-1b.1/comparacao-lf-crlf.txt) — duas importações completas
  em cópias temporárias e comparação semântica dos grafos.

- [Fase 1C](fase-1c/) — consistência do modelo e das versões em HermiT,
  validação de capacidade em Drools e SQWRL, testes e reconciliação LF/CRLF.
- [Fase 1D](fase-1d/) — consistência do modelo e dos cenários de avaliação,
  execução de Drools e SQWRL, testes de integridade e reconciliação LF/CRLF.
- [Fase 1E](fase-1e/) — ciclo dos pedidos, HermiT, Drools e SQWRL,
  validação formal do BPMN, testes e reconciliação LF/CRLF.
- [Fase 1F](fase-1f/) — inventário, perfil OWL 2 DL e diferença de axiomas,
  cenário integrado, instalações, testes e reconciliação LF/CRLF.
- [Fase 1F.1](fase-1f.1/) — reproduções antes e depois, diffs, testes,
  reconciliação integral e equivalência dos grafos usados no Protégé.

As capturas de execução são as das sessões originais. Foi omitida a
barra de título, onde o Protégé mostra o caminho local do ficheiro.
Os [logs históricos do projeto](../../gestao/evidencias/) mantêm-se
disponíveis na sua localização original.

- Fase 2B — [execução Python](fase-2b/execucao.txt), [extrato HermiT](fase-2b/hermit.txt) e [captura](fase-2b/hermit.webp).
- Fase 2C — [execução das consultas e testes](fase-2c/execucao.txt).

- Fase 2D — [regressão integral e validação local](fase-2d/execucao-local.txt): 154 testes e quatro validadores.

- Fase 3B — [execução local](fase-3b/execucao-local.txt), [contagem](fase-3b/consulta-triplos.webp) e [consulta de docentes](fase-3b/consulta-docentes.webp).
- Fase 3C — [testes do cliente](fase-3c/testes-cliente.txt); [execução HTTP real e testes locais](fase-3c/execucao-local.txt).

- Fase 3D — [testes unitários do ensaio](fase-3d/testes-unitarios.txt); [persistência real, equivalência e regressão integral](fase-3d/execucao-local.txt): 170 testes aprovados.
