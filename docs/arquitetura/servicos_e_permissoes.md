# Fase 5A — Contratos dos serviços e autorização

Base: `d277f6881865c09f3060c7fcf8f45626437da2f6`, 243 testes aprovados na execução local da Fase 4G. Esta especificação é uma política proposta para o protótipo académico, não uma política institucional do ISCTE. Não introduz escritas nem autenticação real.

## Arquitetura

```mermaid
flowchart TD
  UI[Interface web futura] --> AUTH[Autenticação e autorização]
  AUTH --> S[Serviços de domínio]
  S --> Q[Consultas parametrizadas]
  S --> M[Motor de regras]
  S --> P[Publicador de avaliações]
  Q --> F[(Fuseki TDB2)]
  P --> F
  M --> Q
```

Reutilizar `cliente_fuseki.FusekiClient`, `consultar_dados.run_remote`, `motor_regras.load_snapshot/evaluate/summarize`, `avaliacoes_versionadas` e `publicar_avaliacoes_fuseki`. Os comandos anteriores são ferramentas de manutenção local, não uma API autorizada; não expor SPARQL arbitrário, caminhos de ficheiro ou credenciais pelo serviço web. Manter Fuseki em loopback. A interface Flask continua proposta para a fase 9; não é instalada nesta fase.

## Política proposta

| Ação | Utilizador | Responsável de horários | Administrador isolado |
|---|---|---|---|
| Consultar horários e avaliações | Sim | Sim | Não |
| Propor variante e submeter pedido | Sim | Sim | Não |
| Editar rascunho próprio | Sim | Sim | Não |
| Cancelar pedido próprio pendente | Sim | Sim | Não |
| Configurar regras e publicar avaliação | Não | Sim | Não |
| Atribuir docente a rascunho | Não | Sim | Não |
| Decidir pedido pendente | Não | Sim | Não |
| Aplicar pedido aprovado | Não | Sim | Não |
| Submeter variante própria em rascunho (6D) | Sim | Sim | Não |
| Publicar variante submetida (6D) | Não | Sim | Não |
| Gerir contas | Não | Não | Sim |

Perfis acumuláveis. Negar por omissão, incluindo principal ausente/inativo, perfil desconhecido, ação desconhecida e metadados de recurso ausentes em operações condicionadas. Nenhuma edição sobre originais históricos ou versões publicadas; a evolução cria novas versões. O estado `historico` do recurso é uma proteção adicional; os estados operacionais normalizados do módulo não são literais OWL. O adaptador deve mapear explicitamente os estados e tipos da ontologia, rejeitando valores desconhecidos. `Pessoa` é a identidade de autoria; `Professor` não confere privilégios; o perfil responsável exige associação verificada a `ResponsavelHorario` quando a operação RDF o requer. Não inferir atribuições letivas a partir de atividades docentes. O módulo `permissoes.py` é uma função pura, não uma fronteira de segurança autónoma: principal e recurso só podem vir de fontes confiáveis do servidor. Não aceitar perfis, autoria ou estados declarados pelo cliente.

## Contratos e sequência

| Etapa | Serviço previsto | Contrato e aceitação |
|---|---|---|
| 5B | listar horários, versões, aulas, salas e docentes | Filtros tipados e pesquisa literal; paginação limitada (por omissão 50, máximo 200); ordenação estável por chave única; versão explícita; dados ausentes preservados; distinção entre docentes candidatos e atribuídos |
| 5C | autenticar, resolver principal, gerir contas | Contas separadas da ontologia, associação à Pessoa; hashes de password com salt e função de derivação; sem credenciais no Git; sessões revogáveis; perfis resolvidos no servidor; negar contas inativas; bootstrap administrativo local explícito |
| 5D | atualizar rascunhos autorizados e atribuições | Alterações específicas e validadas, autoria derivada do principal; proteção de originais; precondições verificadas atomicamente na escrita ou recusa; sem repetir após erro ambíguo; validar identidade e referências; criação completa de variantes na Fase 6 |
| 5E | configurar, avaliar e consultar violações | Reutilizar cadeia de revisões e publicador; parâmetros validados; histórico imutável; sem aceitar caminhos de ficheiro do cliente; leitura limitada/paginada |
| 5F | integração | Testar permissões por recurso, caminhos negativos, integridade e regressão integral; evidência real no Fuseki |

Contrato transversal: erros distinguem entrada inválida, ausência de autenticação, falta de autorização, recurso inexistente, conflito de estado e indisponibilidade da base de dados. Não revelar detalhes internos ao cliente. A autorização precede a escrita; a operação verifica estado e autoria novamente junto da escrita. Registar ator, ação, recurso, instante UTC e resultado sem passwords ou tokens. Uma operação permitida não é necessariamente válida; aplicar também restrições de negócio e validadores da ontologia. A política não estabelece ainda acesso privado por curso ou departamento; consulta académica autenticada comum é a proposta inicial. Revisitar com o grupo. A publicação de variantes (6), comparação (7) e pedidos (8) serão integradas mais tarde.

## Limites e testes

Sete testes unitários de política pura, sem acesso ao Fuseki. Não há servidor de autenticação, contas, sessão, autorização integrada, atualização persistente, interface ou teste de concorrência nesta entrega. Não afirmar cumprimento integral de R2, R5 ou R7 até à implementação e integração. O acesso direto ao Fuseki permanece ferramenta do operador local; uma implantação multiutilizador exige isolamento do endpoint e gestão de segredos. As escolhas de perfis e limites de paginação são propostas de implementação, não requisitos expressos do enunciado.

## Fase 5B — Consultas de leitura paginadas

`servicos_consulta.consultar(source, kind, filtros=..., pagina=1, limite=50, total=False)` suporta `horarios`, `versoes`, `aulas`, `salas`, `docentes`, `atividades`. O cliente por omissão da CLI é Fuseki local, exclusivamente de leitura. `--ontologia` permite manutenção local com RDFLib. O serviço ainda não constitui uma fronteira de autorização: não expor diretamente à web; integrar a resolução de principal na 5C.

| Consulta | Filtros opcionais |
|---|---|
| Horários | pesquisa (rótulo) |
| Versões | horário (IRI), pesquisa (rótulo) |
| Aulas | versão (IRI obrigatório), UC, curso, turno, sala, docente (IRIs), turma, data de/até (inclusive), pesquisa (rótulo da aula) |
| Salas | pesquisa (rótulo) |
| Docentes | pesquisa (nomePessoa) |
| Atividades | docente (IRI), pesquisa (nome UC de origem) |

A página é selecionada por `SELECT DISTINCT ?id ORDER BY STR(?id) LIMIT limite+1 OFFSET ...`; a linha extra identifica a existência de página seguinte. Só os identificadores da página são usados na consulta de detalhes, através de VALUES. A contagem exata é opcional (`--total`) e é feita no servidor com COUNT DISTINCT. Não há transferência integral do horário para a aplicação; o servidor pode continuar a percorrer dados para ordenar/contar. A ordenação por IRI é estável para um snapshot imutável, não cronológica. Páginas e detalhes são leituras separadas; não se promete isolamento entre pedidos concorrentes. Limites: 1–200 resultados, 1–100000 páginas. Todos os filtros são validados antes do pedido; nomes de propriedades fixos; texto literal com escape, não regex introduzida pelo cliente; pesquisa não distingue maiúsculas de minúsculas mas conserva acentos. Turma compara uma designação completa numa lista separada por vírgulas, sem inferir identidade curricular; adicionar filtro de curso/UC para restringir. Filtros selecionam entidades com valores observados, não certificam integridade de registos ambíguos. As aulas exigem uma versão explicitamente existente. Relações diretas e inversas suportadas nas propriedades previstas no motor de regras. Docente filtra apenas lecionadaPor/leciona com tipo Professor; não usa atividade curricular nem atribuição de turno. As atividades são evidências de associação, não aulas lecionadas.

Cada item contém `id` e `campos`: arrays de termos com valor, tipo, datatype/idioma quando literal e rótulos de referências. Lista vazia significa ausência de valor; vários valores preservam ambiguidade. Não converter ausência em zero. Normaliza strings RDF simples para xsd:string no JSON. Não expõe caminhos de ficheiro nem SPARQL arbitrário numa API; a opção local de ficheiro é apenas CLI. Não muda a ontologia, os dados ou os módulos anteriores.

Validação: 12 testes (RDFLib 7.5.0, Python 3.13), incluindo amostra real das primeiras 100 aulas e catálogo de 131 salas. Regressão direcionada de permissões: 7/7. `verificar_servicos_consulta.py` verifica no Fuseki o snapshot histórico, duas páginas sem duplicação, 98 aulas da designação MEA1 e 389 aulas em 2022-12-02 no primeiro semestre (referências calculadas dos CSV), docentes, atividades e ausência de atribuição direta no docente da amostra. Não exige repetição da regressão integral nesta subfase. O Fuseki real ainda não foi testado neste ambiente. A pesquisa por rótulo não substitui os filtros relacionais; vistas de calendário e ordenação cronológica ficarão para integração posterior.

Validação local 5B (Windows, Fuseki real): 12/12 testes (1,710 s); 3 horários, 3 versões, 467 docentes, 2421 atividades; aulas 25849/33/137; 98 aulas da designação MEA1 e 389 em 2022-12-02; zero atribuições diretas no docente da amostra; 132 entidades Sala na base (não confundir com as 131 linhas de catálogo); paginação confirmada.

## Fase 5C — Contas, sessões e fronteira de consulta autenticada

Decisão de implementação: armazenamento das credenciais e sessões em SQLite (`instance/contas.sqlite3`, excluído pelo `.gitignore` existente). A ontologia e o Fuseki mantêm apenas o domínio académico; não guardar passwords ou tokens RDF. Sem dependências novas. Cada conta tem um identificador de autoria estável, gerado pelo servidor (`ads:conta-pessoa-<uuid>`), distinto do nome de login e dos docentes históricos. A identidade é reservada na conta mas ainda não é um indivíduo materializado no Fuseki. Antes de usar autoria ou competência em escritas RDF, as fases 5D/6/8 devem materializar/verificar a Pessoa e, quando necessário, ResponsavelHorario, sem fabricar associações a docentes reais. Não confundir perfil da aplicação com tipo OWL.

- `Contas.bootstrap`: operação exclusiva do operador local, permitida uma única vez numa base vazia; cria administrador isolado. Não expor na web.
- `Contas.criar/listar/atualizar`: administração autenticada, perfis reconhecidos e acumuláveis, nomes únicos, proteção transacional do último administrador ativo. Não apagar contas para preservar a identidade; desativar. Alteração de perfis, estado ou password revoga todas as sessões da conta. A gestão e validação administrativa decorrem na mesma transação SQLite (`BEGIN IMMEDIATE`).
- Passwords: 15–256 caracteres na criação/reposição, salt aleatório de 16 bytes, PBKDF2-HMAC-SHA256 com 600000 iterações, comparação com `hmac.compare_digest`; armazenar apenas derivado, salt e iterações. Algoritmo escolhido para a biblioteca padrão; OWASP recomenda Argon2id preferencialmente e especifica 600000 iterações para PBKDF2-HMAC-SHA256 (https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). Não representa certificação de segurança. Mensagem comum para credenciais erradas, conta inexistente ou inativa; executar derivação fictícia para nome válido inexistente. Nomes de login ASCII minúsculos 3–64 caracteres, sem normalização implícita de passwords.
- Sessões: token opaco aleatório de 32 bytes, guardar apenas SHA-256 do token, validade absoluta de oito horas; logout elimina a sessão, expiração e inatividade impedem acesso. Expiradas removidas em login bem-sucedido. Resolver perfis e estado no servidor em cada operação. Não devolver tokens na CLI administrativa, não passar passwords como argumentos; usar `getpass` e recusar fallback com eco. A auditoria local regista criação/alteração de contas, bootstrap, login e logout com ator (quando conhecido), ação, recurso, instante UTC e resultado, sem credenciais. Não é um log imutável nem uma auditoria completa de todas as operações de negócio.
- `ServicosAutorizados(contas, source).consultar(token, kind, ...)`: verifica sessão e Acao.CONSULTAR antes de contactar RDFLib/Fuseki. Recebe apenas token e filtros, não um Principal ou perfis declarados pelo cliente. Administrador isolado é recusado; utilizador ou responsável autorizado. Os módulos/CLI de manutenção anteriores não mudam e não são endpoints públicos. O objeto de serviço, a fonte e a base de contas são dependências internas de confiança.

CLI local (opcional, não necessária para validação desta etapa): `python scripts/autenticacao.py bootstrap admin`; `python scripts/autenticacao.py criar admin demo-user --perfil utilizador`; `python scripts/autenticacao.py listar admin`; `python scripts/autenticacao.py atualizar admin demo-user --estado inativo`. O operador define passwords próprias, sem valores predefinidos. Proteger `instance/` com permissões do sistema operativo (incluindo ACL Windows), backups privados e nunca publicar base de contas. Não apagar a base para recuperar acesso. A gestão de recuperação de conta ainda não está definida.

Validação: `python -m unittest discover -s tests -p test_autenticacao.py -v` usa bases temporárias e RDFLib simulado; `python scripts/verificar_autenticacao.py` usa base efémera com identidades e credenciais aleatórias sintéticas e consultas de leitura ao Fuseki real. Não cria contas permanentes, não publica credenciais, não altera os dados académicos. Espera 3 horários, 2 na primeira página, recusa sem sessão, recusa administrador isolado, autorização de utilizador, recusa após revogação. Fuseki real pendente de validação local nesta subfase.

Limites: autenticação e autorização integradas apenas nas seis consultas de 5B, mais administração de contas; as operações RDF de escrita ainda não são expostas pela aplicação. Nenhum servidor web, cookies, CSRF, limitação de tentativas, MFA, recuperação de conta, TLS ou proteção distribuída contra concorrência/revogação durante uma operação em curso. Antes de exposição web, implementar limites de tentativas e proteção da sessão, isolamento do Fuseki, gestão de segredos e erros públicos genéricos. O token deve ficar no servidor/cliente autorizado, nunca em URLs ou logs. A autorização de uma consulta é verificada no início; uma sessão revogada durante consulta já iniciada não interrompe retroativamente essa leitura. SQLite e Fuseki não partilham transação; futuras escritas devem validar autoria/estado junto à escrita, com política de concorrência explícita. Não assumir que esta camada protege o endpoint Fuseki diretamente.

Validação local 5C (Windows, Fuseki real): demonstração de contas temporárias aprovada, 3 horários, acesso sem sessão e administrador isolado recusados, utilizador autorizado, sessão revogada recusada, zero escritas; 14/14 testes em 15,501 s.

## Fase 5D — Atualização autorizada de aulas em rascunho

`ServicosAutorizados.estado_edicao(token, versao, aula)` e `atualizar_aula(token, versao, aula, etag=..., alteracoes=...)` são fronteiras internas da aplicação. O servidor resolve a identidade, o tipo e estado da versão, autoria, horário, identidade de ocorrência e pertença da aula à versão. Não aceita metadados de autorização do cliente. Exige uma variante proposta de tipo `tipo-variante-proposta` em `estado-rascunho` (não `estado-proposta`, `estado-em-vigor` ou `estado-arquivada`). O autor pode mudar a sala ou o intervalo dentro do mesmo dia; o responsável pode substituir a lista de docentes explícitos, incluindo remoção integral. Responsável não tem privilégio de editar sala/hora de variante alheia. Não há edição de data, turno, turma, ocorrência, autoria, semestre ou identidade; não há criação de variante nesta etapa. Não associa professores por atividade curricular ou turno. Uma sala ou professor alvo deve existir explicitamente com tipo adequado. A sala pode existir por referência e não no catálogo; a avaliação de adequação/capacidade é independente. Ao mudar a sala, retirar os relatos `caracteristicaReal` e `lotacaoReportada` associados à sala anterior do rascunho, preservando os valores removidos no registo de auditoria e no original. Relações diretas e inversas antigas de sala/docente são retiradas, com inserção canónica da relação direta. Mantêm-se a data, a ocorrência e os restantes atributos. Não valida todos os critérios de qualidade antes de permitir um rascunho; este pode conter violações para análise.

Controlo de concorrência otimista: ETag SHA-256 dos campos lidos (incluindo valores explícitos e inversos, autoria e estado). O `DELETE/INSERT WHERE` único exige a manutenção exata desses campos (`sameTerm`, ausência de valores adicionais), os tipos das referências, unicidade de representação e ausência de avaliação da versão (grafo padrão ou nomeado) e de violação materializada da aula no padrão. Assim, se o estado ou os campos guardados mudarem antes da escrita, a atualização e o registo de auditoria não são inseridos. Não é uma revisão de todos os atributos RDF nem uma garantia de serialização entre todas as operações de negócio. O serviço revalida sessão/permissão antes da escrita, mas SQLite e Fuseki não partilham transação; uma revogação ocorrida imediatamente depois pode não cancelar uma operação em curso. A coordenação de publicação/edição concorrente, inclusive com o publicador 4F, deve ser integrada antes de expor escritas multiutilizador. Não publicar avaliações de rascunho enquanto houver possibilidade de edição concorrente. O publicador 4F e as verificações de importação exigem as contagens históricas originais; a Fase 6 deverá adaptar a integração para distinguir a referência histórica de novas versões, sem enfraquecer as verificações dos dados originais.

Auditoria: o mesmo UPDATE escreve um evento único no grafo `urn:ads:5d:auditoria:registo` com ator (IRI da conta), ação, versão, aula, instante UTC, ETags, valores antes/depois. É metadado operacional, não uma afirmação OWL de que a conta é um Professor ou ResponsavelHorario. A futura criação de versões/pedidos deve materializar a Pessoa autora de forma controlada. O serviço confirma a existência do evento após a escrita. Em caso de erro no pedido ou na confirmação, devolve `EscritaIncerta` e o identificador do evento; não faz retry automático. Se a guarda impedir a atualização, devolve conflito. O registo não é inviolável perante o operador do Fuseki; não contém tokens, palavras-passe ou nomes de login. Não disponibilizar o endpoint de escrita diretamente ao cliente web.

Validação desta entrega: 15 testes em Dataset RDFLib exclusivamente sintético, incluindo SPARQL Update, mudança de sala/horas, atribuição e remoção, inversas, autoria, dados concorrentes, versão avaliada, falhas de transporte e confirmação; 14 testes de regressão de autenticação. `verificar_atualizacoes.py` usa contas temporárias e cliente Fuseki de leitura: testa recusa de dois tipos de atualização em cada um dos três âmbitos originais, sem efetuar ou tentar escritas. O caminho de escrita ainda não foi executado no Fuseki real, uma vez que não há rascunhos autorizados de teste na base histórica. A validação positiva de escrita real deverá usar uma variante controlada ou dataset de teste separado na Fase 6. Não alterar/importar novamente a ontologia original nem remover os grafos de avaliação para testar esta etapa.

Validação local 5D (Windows, Fuseki real): seis recusas dos três âmbitos originais, zero tentativas de escrita; 15/15 testes em 15,121 s. A escrita positiva continua testada apenas no Dataset sintético.

## Fase 5E — Configurações e avaliações autenticadas

A fachada `ServicosAutorizados` reutiliza os módulos 4F.1 e 4F.2 sem os modificar. O objeto de serviço recebe uma fonte de confiança (cliente de leitura para consultas, `publicar_avaliacoes_fuseki.Store()` para publicação) e os caminhos locais configurados pelo servidor. Por omissão, usa `tmp/4f/configuracoes`, `tmp/4f/execucoes` e `data/sample/salas.csv`. Não aceita caminhos, SPARQL, identidade do autor ou IDs de execução arbitrários fornecidos pelo cliente. Uma avaliação usa um identificador aleatório `5e-<uuid>` gerado no servidor. Nenhuma sessão ou credencial vai para o RDF.

| Método (além do token) | Permissão | Comportamento |
|---|---|---|
| `configuracoes(pagina=1, limite=50)` | CONSULTAR | Cadeia local e prefixo registado no Fuseki; `publicada` indica revisão incluída no registo, não necessariamente avaliada individualmente |
| `registar_configuracao(config, anterior_sha256=...)` | CONFIGURAR | Valida JSON, limite de 64 KiB, parâmetros e hash da cabeça; acrescenta revisão local, sem sobrescrever |
| `historico_avaliacoes(pagina=1, limite=50)` | CONSULTAR | Lista avaliações registadas e respetivos resumos |
| `resultados_avaliacao(execucao)` | CONSULTAR | Contagens SPARQL reconciliadas com manifesto |
| `violacoes_avaliacao(execucao, pagina=1, limite=50)` | CONSULTAR | SELECT limitado a `limite+1`, OFFSET e ordenação estável, grafo da execução validado, evidências JSON |
| `avaliar_publicar(versao, revisao=...)` | AVALIAR | Exporta, revalida sessão/estado e publica pelo protocolo 4F.2 (reexecução e impressão digital incluídas) |

As configurações e o histórico são paginados em memória depois da leitura integral dos metadados do registo; os resultados detalhados de violações são paginados no Fuseki (máximo 200 por página, página máxima 100000). Consulta de revisões publicadas funciona mesmo sem os ficheiros locais; escrita exige cadeia local completa compatível com o prefixo publicado. Uma revisão local não publicada é apresentada como pendente até estar incluída no registo. O serviço não repara nem elimina automaticamente grafos órfãos, nem reconstrói ficheiros locais em falta. A configuração atual é identificada pelo hash, não por uma revisão presumida enviada pelo cliente. O catálogo é escolhido pelo servidor apenas quando R05 está ativa; uma mancha de outra versão é recusada pelo produtor existente.

A publicação nesta fase exige explicitamente uma VersaoHorario com tipo original importada e estado arquivada, antes e depois da exportação. Não permite avaliação persistente de rascunhos/variantes nesta etapa, pois a integração com a edição e o ciclo de versões ainda falta (Fase 6). Não é necessário voltar a publicar as avaliações existentes para testar a leitura. A publicação usa a comparação da projeção e as guardas do publicador 4F.2; não certifica o grafo histórico inteiro a cada nova execução. A validação dos totais históricos mantém-se na auditoria independente. O `RLock` serializa operações deste módulo no mesmo processo, não substitui transação distribuída nem coordena ferramentas CLI ou processos externos. A fase pressupõe operador único e não executar as ferramentas de manutenção em paralelo. Não disponibilizar esta publicação em modo web concorrente sem resolver a normalização global de literais do produtor 4F, o consumo de memória e a coordenação entre operações. A revogação imediatamente após a última verificação de sessão não cancela uma publicação em curso.

A auditoria SQLite regista ator, ação, recurso e resultado iniciado/ok/não confirmado. O registo de configuração concluída referencia o hash da revisão; o de publicação referencia o IRI de execução. Não é uma transação atómica entre ficheiros, SQLite e Fuseki. Erro após publicação ou registo local confirmado, mas antes de confirmar auditoria, produz `AuditoriaIncerta`; consultar histórico e não repetir automaticamente. Se o publicador falhar, respeitar a sua política de investigação do grafo reservado. Não remover ficheiros de execução, mesmo em caso de falha. A autoria desta operação é metadado operacional SQLite, não um indivíduo OWL novo. A proteção contra acesso direto ao Fuseki e a gestão de credenciais da aplicação web continuam pendentes.

Validação: 12 testes novos com contas temporárias reais SQLite e Dataset RDFLib exclusivamente sintético (incluindo publicação de duas revisões, recuperação de leitura do prefixo, conflito, paginação, revogação antes de publicar, falha de registo RDF e falha da auditoria final). Regressão direta de 14 testes de autenticação e 15 de atualização. `python scripts/verificar_servicos_avaliacoes.py` usa contas temporárias e fonte Fuseki exclusivamente de leitura: verifica duas revisões publicadas, duas avaliações, 1228 e 875 violações R02, seis resultados distintos em duas páginas e quatro recusas por falta de autorização. A publicação pelo serviço autenticado está testada positivamente apenas em RDFLib; teste de leitura real pendente nesta entrega. Não voltar a publicar ou importar os dados para validar esta subfase.

Validação local 5E (Windows, Fuseki real): duas revisões e avaliações consultadas, 1228 e 875 violações R02, seis resultados distintos paginados, quatro recusas, zero escritas; 12/12 testes em 6,961 s.

## Fase 5F — Auditoria integrada e regressão

Executar `python scripts/verificar_fase_5.py` no dataset histórico já carregado e com as duas avaliações publicadas na Fase 4. A auditoria usa uma única fachada autenticada com contas SQLite temporárias (administrador, utilizador e responsável), fonte de leitura explícita e pasta de avaliações local inexistente. Confirma três horários e versões, totais por versão (25849/33/137 aulas), paginação, seis recusas de edição histórica, quatro recusas iniciais por sessão/perfil, parâmetros e âmbito das duas revisões, os quatro estados de R02 em ambas as avaliações, amostras de violações com limite e pertença das aulas à versão, consistência do registo RDF e duas recusas após revogação. Confirma os totais históricos com o verificador da Fase 3. Não importa nem publica dados, não recria as avaliações e não executa escrita Fuseki. Não se destina a datasets com novas variantes ou outras publicações: os valores esperados são os da referência atual. Não substitui a comparação integral dos grafos realizada na Fase 4F.2.

Dois novos testes de auditoria em Dataset sintético: percurso integrado sem alterações nos quads, e recusa de totais divergentes sem escritas. Bateria direcionada das seis etapas 5A–5F: 62 testes aprovados em 31,204 s (Python 3.13/RDFLib 7.5.0). Descoberta de 305 testes no total; regressão integral local e auditoria no Fuseki real posteriormente confirmadas no encerramento (ver abaixo). Comparação byte a byte do arquivo base da Fase 5 com o código acumulado antes do fecho da documentação: entre ficheiros já existentes no arquivo, apenas o índice de evidências foi alterado; dados, ontologia e módulos anteriores inalterados.

A Fase 6 deverá integrar a criação e publicação de variantes, materialização de autores, escritas positivas no Fuseki, comparação com referência histórica (sem exigir que os totais do grafo padrão continuem fixos após acrescentar variantes) e coordenação de edição/publicação. Continuam pendentes a interface web, proteções de exposição à rede, transações entre subsistemas e recuperação de perda de disco.

### Encerramento da Fase 5 (03-12-2026)

Validação em Windows, Python 3.14 e Fuseki real, conforme o registo de
execução fornecido pelo operador: [execução local final](evidencias/fase-5f/execucao-local.txt).
A auditoria integrada confirmou 3 horários, 3 versões, 26 019 aulas,
2 revisões e 2 avaliações R02 (1 228 e 875 violações), 12 operações
recusadas, zero grafos em falta ou não registados e zero tentativas de
escrita. A referência histórica manteve os 636 365 triplos e as contagens
originais de aulas, ocorrências, docentes, atividades e violações de capacidade.
A regressão integral aprovou 305/305 testes em 395,860 s (62 novos na Fase 5).
O `git diff HEAD -- data/ ontology/` não apresentou diferenças; `git diff --check`
apresentou apenas aviso de conversão LF/CRLF do índice de evidências (ainda
sem incluir os ficheiros não rastreados; repetir após staging).

Avisos não bloqueantes: depreciações internas de RDFLib, IRI deliberadamente
inválido num teste negativo e `ResourceWarning` na limpeza de um erro HTTP
simulado (ponto de manutenção já identificado). Não há falhas de teste.
As escritas positivas dos serviços continuam validadas apenas com RDFLib
sintético; não se presume validação positiva no Fuseki a partir desta auditoria
de leitura. Autenticação na aplicação não protege acesso direto ao Fuseki.
Mantêm-se os limites de concorrência entre subsistemas, exposição web e
recuperação de perda de disco.

## Atualização da política na Fase 6D

A permissão PUBLICAR foi restringida a propostas já submetidas pelo autor; a nova ação SUBMETER_VARIANTE exige autoria e estado rascunho. Ver [ciclo operacional](gestao_operacional_versoes.md). A ação SUBMETER relativa a pedidos não foi modificada.

## Atualização das avaliações na Fase 6E

O limite 5E a originais arquivados foi alargado a variantes submetidas
(proposta, em vigor ou arquivada), preservando a autorização do responsável
e a recusa de rascunhos. Exige coerência estrutural com a origem e com o evento
de submissão 6D, e revalida o conteúdo antes da publicação. Ver
[gestão operacional](gestao_operacional_versoes.md#6e--avaliação-de-variantes-submetidas).
A publicação de resultados não altera o estado operacional da variante.


## Encerramento da integração de versões (Fase 6)

A validação positiva de escrita anteriormente pendente na Fase 5 foi
realizada no Fuseki de teste: criação, edição, submissão, avaliação e entrada
em vigor. A demonstração sintética de dois autores confirmou isolamento e
permissões; as auditorias 6F.1/6F.2 confirmaram o ciclo integral com 33 e
25849 aulas reais em cópias TDB2 separadas. A atribuição docente explícita
foi demonstrada no cenário sintético; não se inventaram atribuições no
horário histórico. Nenhuma escrita em `/ads`. Regressão integral: 375/375.
Ver [gestão operacional](gestao_operacional_versoes.md) e
[execução final](evidencias/fase-6f2/execucao-local.txt).
A autorização da aplicação continua distinta da segurança do endpoint
SPARQL; o acesso direto deve permanecer restrito. A integração não oferece
transações distribuídas com SQLite nem garantias de latência interativa.

### Integração 7E — Comparação da qualidade

A fachada autenticada acrescenta operações de consulta das políticas,
indicadores, comparação e histórico/detalhe de relatórios com `CONSULTAR`;
registar uma política exige `CONFIGURAR`. Não foram acrescentados perfis
ou alteradas as permissões anteriores. A qualidade não dá autorização
para publicar uma versão. A comparação recebe IRI de execuções publicadas,
resolve pacotes exclusivamente no servidor e usa um adaptador RDF de
leitura. O histórico partilhado entre perfis de consulta é guardado em
SQLite; a autoria da comparação provém da sessão e a gravação do relatório
e da auditoria ocorre na mesma transação. As políticas continuam em
ficheiros versionados e têm auditoria separada. Ver [especificação 7E](comparacao_qualidade.md).

### Encerramento da integração de qualidade (Fase 7)

Os 12 testes do serviço 7E e a demonstração em Fuseki isolado confirmaram
permissões, persistência de dois relatórios, recuperação após reabertura
SQLite e ausência de escritas RDF durante qualidade. A auditoria 7F
validou duas propostas de 25849 aulas por autores distintos e uma
comparação persistida, preservando a referência histórica e avaliações
4F. Regressão integral: 444/444. Ver [execução final](evidencias/fase-7f/execucao-local.txt).
A autorização para comparar não concede autorização para publicar.
Continuam a aplicar-se os limites de concorrência, proteção de ficheiros
e segurança do endpoint descritos em 7E.

## Fase 8A — Pedidos de alteração de sala

O serviço autenticado de pedidos está disponível na fachada: submissão de uma
ocorrência da versão em vigor, detalhe, lista paginada e cancelamento pelo autor
com ETag. Utilizadores comuns consultam apenas os próprios pedidos por decisão
conservadora de privacidade; responsáveis consultam todos. Mantêm-se as ações
SUBMETER/CANCELAR e a separação do administrador. Não se aprovam nem aplicam
pedidos nesta etapa. Contrato, histórico e limites em
[gestão operacional dos pedidos](gestao_operacional_pedidos.md).

### Fase 8B — decisões e aplicação de mudanças de sala

A ação `DECIDIR` permite iniciar a análise de um pedido pendente e decidir
um pedido em análise, apenas por responsável autenticado. `APLICAR` exige
estado aprovado. A fachada fornece `analisar_pedido`, `analises_pedido`,
`decidir_pedido` e `aplicar_pedido`; a consulta das análises obedece à mesma
visibilidade do pedido. A decisão de aprovação não altera a ocupação até à
aplicação, que revalida o estado atual, preserva a identidade das ocorrências
e cria uma versão descendente. A publicação de propostas sobre uma alteração
aprovada em vigor é recusada até existir reconciliação explícita.
O papel materializado em RDF é histórico; as permissões atuais provêm de SQLite.
Ver [gestão operacional de pedidos](gestao_operacional_pedidos.md).

### Encerramento da Fase 8

A auditoria 8C confirmou a fachada autenticada de pedidos com dados históricos
em TDB2 isolado: submissão, análise, decisão, revalidação, aplicação, duas
recusas e avaliação publicada da versão resultante. Uma alteração em 33 aulas,
originais e histórico 4F preservados, zero escritas em `/ads`, zero diagnósticos
nos validadores. Regressão integral 491/491. As decisões são de contas sintéticas,
não atos institucionais. Mantêm-se a visibilidade restrita, as guardas de
concorrência e as limitações operacionais da [gestão de pedidos](gestao_operacional_pedidos.md).
A interface web ainda não foi implementada; autenticação, autorização do lado
servidor, proteção CSRF, gestão segura de sessões e tratamento de escritas
incertas devem ser preservados na integração.
