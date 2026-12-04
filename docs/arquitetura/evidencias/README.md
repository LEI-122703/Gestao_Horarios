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

- Fase 4A — [diagnóstico](fase-4a/diagnostico.json), [testes](fase-4a/testes.txt).
- Fase 4B — [testes](fase-4b/testes.txt), [reconciliação](fase-4b/reconciliacao.txt), [ambiente e limites](fase-4b/ambiente.txt), [execução local](fase-4b/execucao-local.txt).

- Fase 4C — [testes unitários e regressão](fase-4c/testes.txt), [reconciliação R02 em RDFLib](fase-4c/reconciliacao.txt).
- Fase 4C — [resumo da validação local](fase-4c/execucao-local.txt): R02 equivalente nos dois motores e 19 testes aprovados.
- Fase 4D — [testes unitários e regressão](fase-4d/testes.txt), [reconciliação em RDFLib](fase-4d/reconciliacao.txt).
- Fase 4D — [validação local](fase-4d/execucao-local.txt): equivalência dos dois motores e 34 testes aprovados.
- Fase 4E — [testes](fase-4e/testes.txt), [reconciliação em RDFLib](fase-4e/reconciliacao.txt) e [demonstração exclusivamente sintética](fase-4e/demo-sintetica.json).

- Fase 4E — [validação local](fase-4e/execucao-local.txt): 14 novos testes, 34 de regressão e equivalência Fuseki/RDFLib.
- Fase 4F.1 — [testes](fase-4f1/testes.txt), [regressão](fase-4f1/regressao.txt) e [execuções em RDFLib](fase-4f1/reconciliacao.txt).
- Fase 4F.1 — [validação local](fase-4f1/execucao-local.txt): duas revisões, zero diagnósticos, reexecução integral da revisão 1 e 12 testes aprovados.
- Fase 4F.2 — [testes](fase-4f2/testes.txt), [regressão](fase-4f2/regressao.txt) e [impressões digitais das exportações locais](fase-4f2/impressoes.txt).

- Fase 4F.2 — [validação local](fase-4f2/execucao-local.txt): duas publicações, duas revisões, equivalência integral do conteúdo RDF publicado, zero grafos em falta ou não registados; 13 testes novos e 12 de regressão aprovados.

- Fase 4G — [auditoria conjunta em RDFLib](fase-4g/auditoria-rdflib.txt): 27 combinações regra/âmbito; validação Fuseki e regressão integral concluídas.
- Fase 4G — [execução local final](fase-4g/execucao-local.txt): 27 combinações equivalentes, quatro validadores sem diagnósticos, 243 testes aprovados (309,173 s) e registo persistente consistente.

- Fase 5A — [testes da política de permissões](fase-5a/testes.txt); [contratos dos serviços](../servicos_e_permissoes.md).

- Fase 5B — [testes de consultas paginadas](fase-5b/testes.txt), incluindo amostra histórica; validação Fuseki pendente.

- Fase 5B — [validação local](fase-5b/execucao-local.txt): consultas e paginação Fuseki confirmadas, 12 testes aprovados.
- Fase 5C — [testes de autenticação](fase-5c/testes.txt), [regressão direcionada](fase-5c/regressao.txt); validação Fuseki real pendente. Bases de contas exclusivamente temporárias nos testes.

- Fase 5C — [validação local](fase-5c/execucao-local.txt): demonstração Fuseki sem escritas e 14 testes aprovados.
- Fase 5D — [testes de atualização em Dataset sintético](fase-5d/testes.txt), [regressão de autenticação](fase-5d/regressao.txt). Recusa dos originais no Fuseki real pendente; escrita positiva Fuseki reservada a uma variante de teste.

- Fase 5D — [validação local](fase-5d/execucao-local.txt): seis recusas no Fuseki, zero escritas, 15 testes aprovados.
- Fase 5E — [testes dos serviços de avaliação](fase-5e/testes.txt), [regressão direcionada](fase-5e/regressao.txt): 12 + 29 testes aprovados. Publicação sintética; validação Fuseki de leitura pendente.

- Fase 5E — [validação local](fase-5e/execucao-local.txt): leitura autenticada no Fuseki, 12 testes aprovados.
- Fase 5F — [regressão direcionada](fase-5f/regressao-direcionada.txt): 62 testes aprovados, incluindo dois da auditoria integrada; regressão integral e auditoria real posteriormente concluídas.
- Fase 5F — [execução local final](fase-5f/execucao-local.txt): auditoria integrada no Fuseki sem escritas, 12 recusas, 305 testes aprovados (395,860 s), referência histórica e avaliações preservadas.

- Fase 6A — [arquitetura operacional das versões](../gestao_operacional_versoes.md), [testes](fase-6a/testes.txt): inspeção de leitura e plano de identidades, 11 testes aprovados; [reconciliação das 26019 aulas históricas](fase-6a/reconciliacao.txt) em RDFLib; validação Fuseki pendente.

- Fase 6A — [validação local](fase-6a/execucao-local.txt): inspeção Fuseki, 26019 ocorrências, 11 testes aprovados.
- Fase 6B — [testes](fase-6b/testes.txt), [regressão direcionada](fase-6b/regressao.txt): criação autenticada, guardas SPARQL, auditoria, demonstração isolada e preservação do original em RDFLib; validação Fuseki efémera pendente.
- Fase 6B — [validação local](fase-6b/execucao-local.txt): escrita Fuseki efémera, duas variantes e 17 testes aprovados.
- Fase 6C — [testes](fase-6c/testes.txt): diferenças estruturais e demonstração isolada em RDFLib; validação Fuseki pendente.
- Fase 6C — [validação local](fase-6c/execucao-local.txt): edição independente no Fuseki efémero, oito testes aprovados.
- Fase 6D — [testes](fase-6d/testes.txt), [regressão](fase-6d/regressao.txt): ciclo de vida e publicação condicionada em Dataset RDFLib sintético; validação Fuseki efémera pendente.
- Fase 6D — [validação local](fase-6d/execucao-local.txt): ciclo de vida confirmado no Fuseki efémero, dez testes do ciclo e sete de permissões aprovados.
- Fase 6E — [testes](fase-6e/testes.txt), [regressão](fase-6e/regressao.txt): oito testes de avaliações de variantes e doze de regressão 5E aprovados em Dataset RDFLib; validação Fuseki efémera pendente.
- Fase 6E — [validação local](fase-6e/execucao-local.txt): duas avaliações publicadas no Fuseki efémero, oito testes novos e doze de regressão aprovados.
- Fase 6F.1 — [medição offline da escala s1](fase-6f1/dimensao-pedidos.txt): subtotal de 247581704 bytes para uma criação; não enviado. [Testes da auditoria](fase-6f1/testes.txt); ciclo completo de s2 no Fuseki isolado pendente. Otimização s1 e regressão geral pendentes.
- Fase 6F.1 — [validação local](fase-6f1/execucao-local.txt): ciclo completo de s2 no Fuseki isolado, sete testes aprovados, referência histórica integral e avaliações preservadas.
- Fase 6F.2 — [testes da preparação](fase-6f2/testes.txt), [regressão direcionada](fase-6f2/regressao.txt), [medição offline](fase-6f2/dimensao-pedidos.txt): validação à escala s1 no Fuseki e regressão integral pendentes.
- Fase 6F.2 — [execução local final](fase-6f2/execucao-local.txt): nove testes de preparação, ciclo completo s1 em TDB2 isolado (25849 aulas; 2205,532 s), originais e avaliações preservados, zero escritas em `/ads`, regressão integral 375/375 (1037,984 s).

- Fase 7A — [contrato de qualidade](../comparacao_qualidade.md), [testes](fase-7a/testes.txt), [regressão do motor](fase-7a/regressao.txt): 10 novos testes e 9 de regressão aprovados em RDFLib; validação local pendente. Documentação final da Fase 6 reintegrada do ZIP de encerramento, que não constava da base recebida.

- Fase 7A — [validação local](fase-7a/execucao-local.txt): dez testes aprovados (0,122 s).
- Fase 7B — [testes](fase-7b/testes.txt), [regressão](fase-7b/regressao.txt): 12 novos + 35 de regressão aprovados; indicadores derivados de pacotes 4F reproduzidos, confirmação de publicação em Dataset RDFLib sem escritas. Validação de leitura dos dois pacotes históricos no Fuseki real pendente.

- Fase 7B — [validação local](fase-7b/execucao-local.txt): 12 testes aprovados, duas reexecuções e publicações históricas equivalentes em leitura; 1809/1236 ocorrências em violação R02, cobertura 99,740802%.
- Fase 7C — [testes](fase-7c/testes.txt), [regressão](fase-7c/regressao.txt), [demonstração de políticas](fase-7c/politicas.txt): 12 novos + 22 de regressão aprovados, histórico local e interseção comum; validação pelo operador pendente.
- Fase 7C — [validação local](fase-7c/execucao-local.txt): 12 testes aprovados, duas políticas e cadeia SHA-256 confirmadas.
- Fase 7D — [testes](fase-7d/testes.txt), [regressão](fase-7d/regressao.txt), [demonstração](fase-7d/demonstracao.txt): classificação parcial de duas propostas em Dataset RDFLib; validação Fuseki de teste pendente.
- Fase 7D — [validação local](fase-7d/execucao-local.txt): 16 testes aprovados e classificação confirmada no Fuseki isolado, sem escritas durante comparação.
- Fase 7E — [testes](fase-7e/testes.txt), [regressão](fase-7e/regressao.txt): integração autenticada, revisões locais e relatórios SQLite; demonstração no Fuseki real pendente.
- Fase 7E — [validação local](fase-7e/execucao-local.txt): 12 testes aprovados, duas comparações persistidas e recuperadas, zero escritas RDF durante qualidade.
- Fase 7F — [testes da auditoria](fase-7f/testes.txt), [regressão dirigida](fase-7f/regressao.txt), [reconciliação histórica offline](fase-7f/reconciliacao.txt): preparação da auditoria de duas propostas completas; execução Fuseki real e regressão integral pendentes.

- Fase 7F — [execução local final](fase-7f/execucao-local.txt): sete testes específicos (33,835 s), comparação de duas propostas completas no Fuseki isolado (2847,123 s), cobertura comum R01 de 91,415529%, pontuações A 85,873889/B 85,878121, originais e avaliações históricas preservados, zero escritas em `/ads`; regressão integral 444/444 (1431,101 s).

- Fase 8A — [testes de pedidos](fase-8a/testes.txt), [equivalência das otimizações](fase-8a/equivalencia.txt), [regressão direcionada](fase-8a/regressao.txt) e [medição offline](fase-8a/desempenho.txt). Validação no Fuseki Windows pendente.

- `fase-8a/execucao-local.txt`: resumo da validação do operador.
- `fase-8b/`: testes de análise, decisão, aplicação, regressões e cenário integrado.

- Fase 8B — [validação local da correção](fase-8b/execucao-local.txt): dois testes aprovados, inspeção somente de leitura, equivalência RDF confirmada (oito diferenças de representação; zero ausentes e zero inesperados); zero diagnósticos.
- Fase 8C — [testes da auditoria](fase-8c/testes.txt), [seleção histórica offline](fase-8c/reconciliacao.txt): ciclo integrado de mudança de sala preparado para s2. Execução Fuseki e regressão integral pendentes.

- Fase 8C — [execução local final](fase-8c/execucao-local.txt): quatro testes específicos (35,805 s), auditoria histórica s2 (324,093 s), uma mudança em 33 aulas, zero diagnósticos e zero escritas no original; regressão 491/491 (1727,754 s), incluindo os vinte testes mais lentos.

- Fase 9 — [registo local de validação do Codex](fase-9/validacao-codex.txt), [revisão independente](fase-9/revisao-independente.txt): interface histórica e operacional, três requisitos demonstrados em s2, três âmbitos de inicialização testados, 37 métodos de teste acrescentados (528 identificados), 18 capturas revistas. Regressão integral, escrita operacional s1 e recuperação sob interrupção pendentes da Fase 10.

- Fase 10 — [execução integral e revisão](fase-10/execucao-local.md): 540/540 testes, 11 etapas aprovadas, 4988,741 s, comparação e pedido s1 completos, interface s2 e consultas s1, histórico preservado. Resultados estruturados selecionados no mesmo diretório.

- Fase 11 — [instalação limpa](fase-11/instalacao-limpa.md), [revisão independente](fase-11/revisao-independente.md): reprodução no mesmo computador, demonstração dos três requisitos em s2 e preservação do código validado. Evidências estruturadas selecionadas no mesmo diretório. A documentação F11 foi publicada em `2962444`; o encerramento documental complementa esse commit. As ações do grupo permanecem por confirmar.
