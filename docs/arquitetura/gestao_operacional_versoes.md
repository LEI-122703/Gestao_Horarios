# Fase 6A — Arquitetura operacional das versões

## Referência e âmbito

Arquivo Git `ADS_Fase_6_Base.zip`, commit
`eae3b928fc2b1985bbbefd9978d6d76e48e9d6bf`; Fase 5 encerrada com 305 testes.
Reutilizar os conceitos da [Fase 1C](modelo_versoes_horarios.md), as
[permissões e serviços da Fase 5](servicos_e_permissoes.md) e a
[persistência das avaliações](avaliacoes_versionadas.md). A Fase 6 prepara a
comparação de alternativas (R5) e a criação de uma versão resultante de
mudança de sala aprovada (R7, a executar na Fase 8). Não implementa geração
automática de horários, otimização, alocação automática ou aulas de substituição.

## Decisões de armazenamento e identidade (a implementar nas etapas seguintes)

- Conservar `Horario` por ano/semestre, `OcorrenciaAula` como identidade estável
  e `Aula` como representação da ocorrência numa versão. Uma variante contém
  todas as ocorrências da origem, uma única representação por ocorrência.
  Não criar ocorrências novas, nem fundir as linhas duplicadas da referência.
- Na primeira criação, selecionar apenas um original importado arquivado com
  semestre determinado. O âmbito de 137 aulas indeterminadas continua
  consultável, mas não permite criar variantes semestrais. Na 6D definir de
  forma explícita se e quando se pode derivar de outra versão imutável; não
  derivar de um rascunho editável.
- Armazenar novas versões, representações e autores controlados no grafo padrão
  para manter a compatibilidade das consultas, regras e atualizações 5D.
  Usar relações canónicas com sujeito novo (`versaoDe`, `derivaDeVersao`,
  `criadaPor`, `pertenceAVersao`, `pertenceAHorario`, `representaOcorrencia`,
  `ocorreEm`, `lecionadaPor`); não adicionar inversas aos sujeitos históricos.
  Manter avaliações 4F e auditorias em grafos nomeados separados.
- Identificadores novos gerados exclusivamente pelo servidor. A representação
  é calculada por `representation_iri(ocorrencia, versao)` já existente.
  Usar autor da sessão SQLite (`conta-pessoa-<uuid>`), materializado como
  Pessoa, sem divulgar login, palavra-passe, token ou identificar como
  Professor/ResponsavelHorario. Verificar colisões de IRI e de identificador
  antes e durante a operação de criação; não sobrescrever.
- Copiar os atributos afirmados relevantes (datas, intervalos, sala, turma,
  turno, inscritos, características pedidas/reais, lotação reportada e docentes
  diretamente atribuídos quando existem). Preservar ausências e valores
  múltiplos; não converter atividades docentes em atribuições. Distinguir
  atributos copiados de avaliações/violações derivadas: não copiar estas.
  Os rótulos antigos podem conter sala/hora; usar os campos estruturados
  para apresentar variantes e resolver a atualização dos rótulos na 6C.
  As relações inversas relevantes devem ser normalizadas sem perder valores.
- Criar com `Acao.PROPOR`, autoria do principal autenticado e estado Rascunho.
  Reservar e criar os dados e um evento de auditoria numa escrita condicionada
  (sem dados parciais visíveis). Confirmar o conteúdo e a integridade após a
  escrita. Em caso de resultado incerto, investigar o identificador do evento;
  não repetir automaticamente nem apagar dados. Para a primeira validação
  positiva em Fuseki usar um dataset de teste isolado ou uma cópia controlada
  dos dados, nunca substituir nem limpar a base histórica /ads.

## Ciclo de vida a concretizar na 6D

Rascunho é editável apenas nas condições de 5D. Proposta é uma fotografia
imutável candidata à comparação; o autor pode submetê-la; a passagem a Em
vigor exige responsável e guardas de unicidade no mesmo horário. Arquivada
preserva o histórico e não é editável. O original importado permanece arquivado.
Apenas uma versão em vigor por horário; transição da anterior e promoção da
nova na mesma escrita condicionada. Não apagar versões publicadas, nem mudar
uma versão avaliada para permitir edição. Uma nova revisão de regras não cria
uma nova versão de horário. Os detalhes de transição, rejeição de estados
inválidos e concorrência serão testados em 6D/6E, não são funcionalidades
entregues nesta etapa.

## Proteção do original e compatibilidade

Os verificadores 3–5 foram escritos para o snapshot sem variantes. Depois da
criação de variantes, a contagem global de aulas/versões/triplos do grafo padrão
cresce; a expectativa fixa de 636365 triplos não pode ser simplesmente alterada
ou removida para fazer passar testes. Antes de escrever no dataset histórico,
implementar uma auditoria da referência imutável separada da contagem de novos
sujeitos: usar a referência inicial e o registo de criação, comparar os
originais, ocorrências, dados partilhados e esquema, distinguir nós novos
autorizados e verificar também as avaliações existentes. A mera contagem ou um
prefixo de IRI não demonstra que o original está intacto. A comparação deve
considerar nós anónimos e a semântica dos literais armazenados no TDB2.
As ferramentas históricas continuam válidas para o dataset de referência.
Não substituir a ontologia/datasets no Git nem reimportar a base real.

A integração de avaliação de variantes deve impedir edição entre exportação
e publicação. Reutilizar revisão, projeção, verificação do pacote e registo
4F.2; não modificar o resultado histórico. A proteção por sessão/ETag de 5D
não substitui coordenação de operações entre subsistemas. Nesta fase continua
a pressupor-se um operador local sem ferramentas CLI concorrentes; a aplicação
web não deverá oferecer SPARQL nem acesso direto a Fuseki.

## Entrega 6A: inspeção de leitura e plano de identidades

`bases_variantes.inspect(source, versao)` lê os metadados e todos os membros
por SELECT no Fuseki e travessia indexada dos membros em RDFLib, incluindo relações diretas/inversas de pertença. Exige original
arquivado sem origem, um único original no horário, identificador textual,
ano tipificado, semestre consistente (ou âmbito explicitamente indeterminado),
representações Aula com IRI, uma única versão/horário/ocorrência por aula e
ocorrências tipificadas e não repetidas. Para o calendário histórico, exige
uma data válida dentro do período de aulas do semestre. Não rejeita problemas
de capacidade/sala/hora: são objeto do motor de regras. `plan(base,destino)`
calcula os pares de identidade e a nova representação; recusa âmbito
indeterminado e autoderivação. Não reserva IRIs no armazenamento, não cria
versões, não copia triplos, não autentica utilizadores e não faz escritas.
É um componente interno de pré-validação, não uma API pública.

A impressão digital SHA-256 resume a identidade e o âmbito temporal (versão,
horário, ano, semestre, pares aula/ocorrência e datas ordenados). Não certifica
sala, intervalo ou conteúdo RDF integral. A leitura faz vários pedidos e
pressupõe ausência de escrita concorrente. A 6B deverá acrescentar as guardas
atómicas e a verificação de todos os atributos relevantes. O plano pode ser
reproduzido para um mesmo destino, mas uma segunda tentativa de criação deve
ser recusada pelo futuro serviço de escrita.

`python scripts/verificar_bases_variantes.py` usa o Fuseki apenas para leitura.
Espera 25849/33/137 aulas (26019 ocorrências distintas entre os três âmbitos),
dois originais elegíveis e 16 aulas sem data no âmbito indeterminado. Calcula
dois planos independentes por semestre, sem materializar variantes nem
reservar identificadores. As consultas não alteram as avaliações existentes.

## Plano de validação

| Etapa | Entrega / critério de aceitação |
|---|---|
| 6A | Inspeção de referência e plano de identidade; sem escritas |
| 6B | Criação autenticada completa; cópia íntegra e auditoria; proteção de originais |
| 6C | Diferenças por ocorrência e edição independente via 5D |
| 6D | Transições autorizadas, estado imutável, unicidade de versão em vigor |
| 6E | Avaliação de variantes estáveis e preservação do histórico |
| 6F | Validação positiva em Fuseki, auditoria dos originais e regressão integral |

Validação da 6A: 11 testes unitários/de integração em RDFLib, incluindo amostra
histórica de 100 aulas; teste da inspeção no Fuseki real pendente. Nenhuma
alteração ao código anterior, ontologia, datasets ou avaliações persistidas.

Reconciliação local completa: importação em memória das 26019 linhas do CSV histórico
com o modelo conceptual existente (sem importar docentes nem materializar avaliações);
inspeção das três bases e planos distintos confirmados em 17,268 s, incluindo a
importação. O SHA-256 refere-se apenas às identidades e ao âmbito, não ao grafo
completo. A consulta SPARQL foi comparada com a travessia RDFLib na amostra de
100 aulas e nos cenários sintéticos. Validação real do transporte Fuseki pendente.

## Entrega 6B — Criação autenticada completa

Validação 6A no Fuseki real concluída: 26019 ocorrências distintas, duas bases
elegíveis e 11 testes aprovados. Ver registo em `evidencias/fase-6a/execucao-local.txt`.

`ServicosAutorizados.criar_variante(token, origem, nome=...)` usa `Acao.PROPOR` e
obtém o autor da sessão, sem aceitar um autor/IRI de destino fornecido pelo cliente.
O identificador da versão é aleatório (UUID), as representações são derivadas da
ocorrência e da nova versão. São inseridas apenas relações com sujeito novo,
incluindo `versaoDe`, `derivaDeVersao`, `criadaPor` e `representaOcorrencia`,
 e o autor controlado, caso ainda não esteja materializado. O autor é Pessoa e
NamedIndividual, identificado pelo identificador interno da conta, não pelo login
nem por credenciais. O estado inicial é Rascunho. Os rótulos das aulas novas usam
apenas a identidade estável, não a sala/hora antiga. Os dados estruturados são
preservados (incluindo valores ausentes/múltiplos). Não copiar violações,
avaliações, classificações derivadas ou pedidos de mudança. A lista explícita de
campos copiados encontra-se em `FIELDS` no serviço.

A criação verifica novamente a sessão e usa uma única operação SPARQL INSERT
condicionada, sem DELETE, com o evento no grafo `urn:ads:6b:auditoria:registo`.
Compara o conjunto normalizado de campos RDF da origem em ambos os sentidos por
MINUS e verifica os metadados, unicidade do original, identidade do autor e colisões
com os novos IRIs no grafo padrão e nos grafos nomeados. A leitura posterior compara
o conjunto de triplos criados (valores RDF segundo a política 4F.2, incluindo
normalização de literais numéricos/dateTime) e relê a base. O evento guarda ator,
origem, versão, instante, total de aulas e hashes da identidade, campos copiados e
criação. Os hashes deste evento são dos termos locais usados na operação, não
assinaturas criptográficas nem certificações de todo o grafo. Não há transação
distribuída com SQLite. Se ocorrer falha de transporte ou confirmação, não repetir
nem apagar automaticamente; inspecionar versão e evento. O contrato pressupõe
que os originais e referências partilhadas não são alterados por clientes externos.

### Validação isolada

A primeira escrita Fuseki real deve ocorrer apenas num segundo servidor em memória,
porta 3031, dataset `/ads-test-6b`, com FUSEKI_BASE separado. O script
`verificar_criacao_variantes.py` tem endpoint fixo, recusa dataset não vazio e não
contacta `/ads`. Cria um original sintético, três ocorrências, duas variantes de
três aulas e dois autores temporários; verifica as nove representações, dois
eventos, recusa de administrador isolado, preservação de todos os triplos dos
sujeitos originais e zero diagnósticos de versões (juntando modelo conceptual
local ao grafo de teste para validação). Não limpar o dataset de produção.
Ao terminar, parar apenas o servidor de teste: `--mem` é não persistente.

```powershell
cd "$env:USERPROFILE\Tools\apache-jena-fuseki-6.3.0"
$env:FUSEKI_BASE = Join-Path $env:TEMP ("ADS-Fuseki-6B-" + [guid]::NewGuid().ToString("N"))
.\fuseki-server.bat --localhost --port=3031 --mem --update /ads-test-6b
```

No PyCharm: `python scripts\verificar_criacao_variantes.py` e
`python -m unittest discover -s tests -p test_servicos_variantes.py -v`.

Testes em Dataset RDFLib e amostra de 10 aulas reais; transporte de teste simulado.
As guardas de igualdade e o INSERT são proporcionais à dimensão da versão (tabelas
VALUES e template de triplos). Ainda não foi medido o desempenho da criação completa
de 25849 aulas no Fuseki; confirmar escala e eventual otimização antes de escrever
na base persistente. A auditoria integral do grafo histórico, a edição comparada,
o ciclo de vida e a integração com avaliações continuam pendentes (6C–6F).

## 6C — Edição independente e diferenças estruturais

A validação local de 6B confirmou a escrita no Fuseki efémero: duas variantes,
dois autores, três ocorrências permanentes, nove representações, dois eventos,
original preservado e zero diagnósticos. Os 17 testes passaram (18,449 s).

O serviço `comparar_variantes(token, esquerda, direita, pagina=1, limite=50)`
exige sessão com permissão CONSULTAR. Aceita duas versões distintas do mesmo
original semestral (original arquivado ou variante diretamente derivada). As
variantes têm de conter exatamente as representações determinísticas previstas,
com as mesmas ocorrências, horário, semestre e atributos não editáveis do
original. Rejeita referências ambíguas, origens divergentes, ocorrências
adicionadas/removidas e alterações de atributos não editáveis. Não é uma
comparação de qualidade nem decide qual versão é melhor (Fase 7).

Compara por ocorrência, nunca pelo identificador da representação. Reutiliza a
projeção normalizada de relações diretas/inversas de 6B. Os campos mutáveis
são sala, horas inicial/final, docentes explícitos, característica real e
lotação reportada (os dois últimos deixam de ser evidência quando a sala muda).
Os valores usam `term_key` da fase 4F.2: listas de termos RDF normalizados por
valor e datatype; uma lista vazia representa ausência de valores, não zero.
Devolve contagens de ocorrências iguais/alteradas, contagem por campo, hashes
das duas projeções e diferenças com IRI da ocorrência e das representações.
Uma ocorrência pode ter várias diferenças de campo. Os hashes não abrangem
todos os metadados ou referências partilhadas. Paginação determinística por
IRI da ocorrência, máximo 200 diferenças; o cálculo lê as projeções completas
no servidor Python (não pagina a consulta SPARQL). Não garante snapshot
transacional em rascunhos concorrentes; a interface deve comparar hashes entre
páginas e atualizar a consulta se mudarem. O desempenho no semestre integral
com variantes ainda não foi medido.

As edições reutilizam a Fase 5D; não foi alterado o código de escrita. A prova
isolada cria duas variantes de três ocorrências, altera a sala da primeira,
as horas da segunda e atribui um docente explicitamente por um responsável.
Verifica duas recusas por autorização, uma por ETag desatualizado, três eventos
de atualização, duas ocorrências diferentes e uma igual, paginação, original
preservado e zero diagnósticos de versões. Só utiliza o endpoint efémero
3031/ads-test-6b, que deve estar vazio. Parar e reiniciar apenas esse servidor
antes da demonstração; nunca apagar ou reiniciar a base TDB2 para este teste.
As contas e os dados da prova são exclusivamente sintéticos. Validação real
pendente. A integridade dos originais e o desempenho à escala real continuam
por confirmar antes de escrever em /ads persistente.

## 6D — Ciclo de vida operacional

A política 5A é refinada: `SUBMETER_VARIANTE` exige autor autenticado e
rascunho; `PUBLICAR` exige responsável de horários e estado proposta (não
rascunho). A proposta fica congelada pelas guardas de edição da Fase 5D.
Não há retorno a rascunho, reativação de arquivadas, alteração de autor ou
eliminação de versões nesta etapa. O original importado continua arquivado.
O responsável pode selecionar uma proposta e, se existir outra variante em
vigor do mesmo horário, arquivá-la na mesma operação SPARQL Update.

Fachada: `estado_variante(token, versao)` devolve metadados, estado atual,
versão em vigor, hash da projeção e ETag; `submeter_variante(token, versao,
etag=...)` e `publicar_versao(token, versao, etag=...)` exigem o ETag obtido
por leitura. São validados origem, autoria, pertença ao horário, conjunto de
representações, atributos imutáveis e unicidade da versão em vigor. As guardas
SPARQL comparam os conjuntos normalizados de campos da variante e do original,
metadados relevantes e membros/estados do horário antes de alterar os estados.
A transição e o evento em `urn:ads:6d:auditoria:registo` são escritos juntos;
o evento inclui ator autenticado, estados, versão anterior em vigor quando
substituída, instante UTC, ETag e hash do conteúdo. A confirmação relê os
estados e as projeções. Não repetir automaticamente em caso de resultado
incerto; consultar o estado e o evento. Os ETags não abrangem todos os triplos
ou referências externas. As leituras são múltiplas; não há transação distribuída
com SQLite. Pressupõe-se aplicação controlada, sem manutenção direta concorrente.

A seleção é manual e demonstra o ciclo de vida, não uma certificação de
qualidade nem aprovação institucional. Nesta etapa não é exigida uma avaliação
persistente para a entrada em vigor: integração de avaliações em 6E e
comparação de qualidade em 7 continuam pendentes. Não disponibilizar esta
operação em /ads persistente antes da auditoria histórica e da validação de
escala. Os conjuntos VALUES das guardas crescem com a dimensão das versões.
A prova em Dataset RDFLib usa somente três ocorrências e contas temporárias:
duas submissões e duas publicações, quatro eventos, uma variante em vigor e
uma arquivada, quatro recusas por autorização, uma por ETag desatualizado,
original e aulas preservados e zero diagnósticos de versões. O comando real
`python scripts/verificar_ciclo_versoes.py` usa exclusivamente o Fuseki efémero
3031/ads-test-6b, que deve estar vazio. Nunca escreve em /ads.

## 6E — Avaliação de variantes submetidas

A fachada `avaliar_publicar(token, versao, revisao=...)` conserva o contrato
5E para originais arquivados e aceita agora variantes em proposta, em vigor
ou arquivadas. Exige o perfil responsável. Rascunhos, estados ambíguos e
origens incompatíveis são recusados. A comparação estrutural com o original
verifica as identidades, a pertença ao semestre e os campos imutáveis. O hash
do conteúdo da variante tem de coincidir com um único evento de submissão
6D, com autor e horário coerentes. Estas guardas são verificadas antes e
depois da exportação; o publicador 4F.2 relê ainda a projeção dos dados de
referência antes de escrever. A verificação não protege contra acesso direto
não autorizado ao RDF nem garante uma transação entre todos os subsistemas.
Pressupõe-se o operador único e ausência de manutenção concorrente.

Cada avaliação preserva a revisão da configuração, a versão avaliada, a
projeção de referência, os resultados, as violações e a respetiva evidência.
A avaliação de uma variante não altera o grafo padrão, o original ou os
resultados das outras versões. A seleção de uma versão em vigor continua a
ser manual; nesta entrega não se exige avaliação prévia para a publicação
operacional da versão, nem se classificam ou ordenam as propostas (Fase 7).
A comparação das projeções e a auditoria da submissão não substituem a futura
política de comparação de cobertura e referências partilhadas.

A demonstração cria duas variantes de três ocorrências, muda uma sala da
primeira para uma sala de capacidade insuficiente e submete ambas. Com a
mesma revisão (R01 e R07), confirma uma violação R01 na variante A e zero na
B, três resultados conformes R07 em cada uma, duas publicações independentes,
duas verificações de pacotes, três recusas de autorização/estado e preservação
do grafo padrão e do original. R01 mantém os estados indeterminados quando
faltam dados; zero violações não significa conformidade integral.

O script `verificar_avaliacoes_variantes.py` usa exclusivamente o dataset
vazio efémero `http://127.0.0.1:3031/ads-test-6b`, com contas, horários e
configuração sintéticos e ficheiros temporários. Também os pedidos Graph Store
POST/GET têm esse destino fixo. Não usa a configuração histórica em tmp/4f
nem escreve em /ads. Não repetir após erro de escrita; verificar o estado.
Testado em Dataset RDFLib: oito testes novos e doze de regressão 5E aprovados.
Falta a demonstração real no Fuseki efémero. Mantêm-se por validar a escala
integral e a preservação da referência histórica antes de escritas persistentes.
O produtor, publicador, motor e modelo da Fase 4 não foram modificados, para
preservar a compatibilidade das avaliações históricas e da sua reexecução.

## 6F.1 — Auditoria histórica e diagnóstico de escala

A validação local de 6E foi comunicada e confirmada: duas avaliações em
Fuseki efémero, dois pacotes verificados, oito testes novos e doze testes
5E aprovados. A auditoria final distingue a correção funcional da escala.

A medição offline sobre todas as 25849 aulas do primeiro semestre, com o
modelo e CSV históricos, reconstruiu 432895 triplos da projeção e 458754
triplos planeados para uma nova variante. Só as duas guardas de conjunto
VALUES ocupam 143257324 bytes; a guarda de colisões 3050554 bytes; o INSERT
101273826 bytes. O subtotal calculado é 247581704 bytes (236,11 MiB), ainda
sem metadados, evento e restantes guardas. Não foi enviado ao Fuseki.
A medição identifica um risco de memória, parsing e timeout; não demonstra
que Jena tenha recusado o pedido. A 6F.2 deverá reduzir os pedidos sem perder
as guardas de igualdade de conjuntos, colisões, autoria e atomicidade da
publicação. Não habilitar a operação na base persistente até validar essa
solução. A validação integral de s1 e a regressão geral ficam pendentes.

O script `verificar_fase_6.py --ambito s2 --ciclo` prova o ciclo completo das
33 ocorrências do segundo semestre com contas temporárias e sintéticas.
Lê exclusivamente `/ads` na porta 3030, confirma as contagens e as três
impressões digitais de identidades 6A, e verifica as duas publicações 4F
contra as impressões digitais registadas. Descarrega o grafo padrão por GET
N-Triples e faz POST exclusivamente no dataset de teste vazio, porta 3031
`/ads-test-6b`. Não copia os grafos de avaliação para o teste. As escritas
seguintes utilizam os serviços normais de criação, atualização, submissão,
avaliação e entrada em vigor. Verifica uma alteração temporal intencional de
uma aula, a preservação das outras 32 ocorrências, a cobertura das regras
R01/R07 e a publicação/verificação do pacote. A edição não constitui uma
proposta institucional; é exclusivamente um teste isolado.

A auditoria compara todos os triplos do grafo padrão por multiconjunto de
valores RDF normalizados, e os triplos com nós anónimos por isomorfismo.
Verifica que nenhum triplo original desapareceu e que as adições só têm
sujeitos permitidos (autor, nova versão e novas representações). Confirma
novamente o grafo histórico, o registo e o conteúdo das duas avaliações no
fim. A referência inicial é a base histórica observada, não uma assinatura
independente publicada por terceiros. A comparação por valores RDF admite
as normalizações lexicais já explicitadas na 4F.2; não é comparação de bytes
N-Triples. Nenhuma escrita, limpeza ou repetição automática em `/ads`.
As leituras e a cópia pressupõem exclusividade do operador, sem manutenção
concorrente. A guarda de 32 MiB nos pedidos SPARQL do cliente de auditoria
é uma escolha conservadora local, não um limite oficial de Jena; não limita
o carregamento Graph Store do snapshot. Não muda os serviços de produção.
A CLI desta entrega bloqueia s1. Para o teste, usar servidor separado com
TDB2 numa pasta temporária exclusiva; não usar o TDB2 histórico. A cópia
contém dados académicos reais, não deve ser exposta a rede ou adicionada ao
Git; no fim pode ser eliminada pelo operador após parar o servidor de teste.
A aplicação completa de 6F.1 no Fuseki real fica pendente. Os testes
sintéticos da auditoria não substituem esta execução.

Validação em ambiente de desenvolvimento: sete testes da auditoria
aprovados (10,310 s); 366 testes descobertos no conjunto do projeto.
A reconstrução integral RDFLib a partir dos CSV, incluindo atividades
docentes, confirmou 636365 triplos e a equivalência de duas leituras do
N-Triples, incluindo 786 triplos com nós anónimos (80,822 s no total).
A impressão digital local é evidência da reconstrução, não uma exigência
byte a byte para os CSV CRLF do operador. A auditoria real usa a referência
observada no Fuseki e preserva-a de ponta a ponta.
## 6F.2 — Preparação de operações de grande dimensão

A execução 6F.1 do operador foi concluída: 33 aulas, uma ocorrência alterada,
32 iguais, uma variante em vigor, duas regras avaliadas e pacote verificado.
O grafo histórico e as duas avaliações 4F permaneceram equivalentes. Sete
testes aprovados em 9,457 s. A referência RDF observada em 6F.1 é agora
verificada explicitamente antes de qualquer carregamento na cópia de teste.

Para projeções com mais de 1000 triplos, a criação e as transições usam
`preparacao_variantes.py`. As projeções esperadas e, na criação, os novos
triplos são carregados em grafos nomeados privados `urn:ads:6f:preparacao:`
com sufixos aleatórios. Cada preparação é verificada pela contagem e pela
impressão digital de valores RDF. No backend de auditoria, o carregamento
é feito pelo Graph Store com N-Triples em fluxo, exclusivamente em 3031;
para clientes sem esse transporte, há um caminho genérico de INSERT DATA
em lotes de aproximadamente 1 MiB. A verificação usa o mesmo contrato de
normalização de valores RDF da Fase 4F.2.

A instrução final usa os grafos preparados como relações SPARQL: dois
anti-joins MINUS verificam a igualdade dos conjuntos de cada versão;
as guardas de metadados, autoria, colisões e estado continuam ativas.
A criação usa uma subconsulta que devolve uma única autorização antes de
ler o delta e grava o delta e o evento de auditoria na mesma atualização.
A transição insere os estados e o evento e remove os estados anteriores
na mesma atualização. A confirmação pós-escrita verifica novamente os
conjuntos RDF e o evento. Só depois de confirmar a operação, a limpeza
elimina exclusivamente os grafos privados criados pela própria tentativa
(`DROP GRAPH` para cada IRI exato, nunca DROP ALL nem CLEAR DEFAULT).
Se uma preparação ou escrita falhar, não se repete automaticamente nem se
apagam os grafos de diagnóstico; a existência de preparação não resolvida
bloqueia uma nova preparação de grande dimensão. O caminho pequeno conserva
as instruções condicionadas originais. A preparação não constitui uma
transação distribuída com SQLite. Os grafos privados são confiáveis sob o
pressuposto do operador local exclusivo: clientes da aplicação não podem
alterá-los, e não há proteção contra um escritor externo que tenha acesso
SPARQL direto e os adultere. Antes de disponibilizar a aplicação numa rede,
restringir o acesso ao Fuseki e serializar/gerir a recuperação de escritas.
As leituras de estado são verificadas por repetição das projeções e dos
metadados; não constituem isolamento transacional multi-pedido. Na escrita
as guardas dos conjuntos continuam a ser verificadas pelo servidor dentro
da própria operação condicionada. A projeção para o ETag usa os conjuntos
capturados, evitando novas consultas para reconstruir o mesmo conteúdo.

O cliente `ScaleStore` usa CONSTRUCT/N-Triples em fluxo para reduzir o
volume e a memória das leituras de projeções, sem alterar a semântica de
`SELECT DISTINCT`. As respostas são validadas e as escritas permanecem
restritas ao endpoint de teste. O produtor de avaliações, o publicador,
o motor de regras, a ontologia e os datasets não foram alterados.

O comando `python scripts/verificar_fase_6.py --ambito s1 --ciclo` está
habilitado para testar a criação de uma variante completa de 25849 aulas,
edição de uma ocorrência, comparação, submissão, avaliação R01/R07 e
entrada em vigor. O destino deve estar vazio, ser uma cópia temporária
isolada, e não pode ter qualquer preparação residual. Esperam-se 51868
representações, 26019 ocorrências permanentes, uma diferença e 25848 iguais.
A auditoria verifica de novo a referência integral histórica e as duas
avaliações da Fase 4. A guarda conservadora de 32 MiB para SPARQL mantém-se;
a dimensão máxima do carregamento N-Triples é medida separadamente.
Na entrega inicial, o teste à escala s1 no Fuseki real e a regressão integral
estavam pendentes; a medição de dimensão era offline e não provava latência
ou consumo de memória do Jena. Ambos foram posteriormente executados (ver encerramento). Não escrever no /ads persistente nesta etapa.

Resultados locais: nove testes novos (13,008 s) e 50 testes de regressão
(17 criação, 8 diferenças, 10 ciclo, 8 avaliação e 7 auditoria) aprovados.
Medição offline sobre 25849 aulas: 432895 triplos de projeção preparados em
71626975 bytes N-Triples; 458757 triplos novos (incluindo autor) em
101274396 bytes N-Triples. ASK da criação: 12042 bytes; atualização:
13027 bytes, contra o subtotal anterior de 247581704 bytes. Guardas de
snapshot de duas versões para a transição: 6984 bytes. O tamanho do pedido
não mede a complexidade do processamento SPARQL no servidor. A medição
utilizou as funções reais de construção do pedido, com transporte simulado;
não constitui execução à escala s1.


## Encerramento da Fase 6 (03-12-2026)

Validação no Windows, Python 3.14 e Fuseki 6.3.0/TDB2, conforme a execução
fornecida pelo operador ([registo integral](evidencias/fase-6f2/execucao-local.txt)).
Nove testes da preparação aprovados em 18,614 s; regressão integral de
375/375 testes em 1037,984 s, incluindo 70 novos testes na Fase 6.
O `git diff HEAD -- data/ ontology/` não apresentou alterações. O `git diff --check`
apresentou apenas avisos LF/CRLF em ficheiros rastreados (repetir após staging).

| Indicador | s2 (6F.1) | s1 (6F.2) |
|---|---:|---:|
| Aulas da variante | 33 | 25849 |
| Ocorrências alteradas | 1 | 1 |
| Ocorrências iguais | 32 | 25848 |
| Representações totais | 26052 | 51868 |
| Ocorrências permanentes | 26019 | 26019 |
| Triplos do grafo padrão da cópia final | 636897 | 1095122 |
| Criação (s) | 1,873 | 204,203 |
| Comparação inicial (s) | 0,301 | 49,783 |
| Edição e comparação (s) | 0,546 | 51,801 |
| Ciclo e avaliação (s) | 7,562 | 1608,591 |
| Auditoria total (s) | 185,790 | 2205,532 |

Ambas as variantes terminaram em vigor nas respetivas cópias isoladas.
Em s1, R01 devolveu 20292 conformes, 3338 violações e 2219 indeterminados;
R07 devolveu 25849 conformes. Em s2, R01 devolveu 8 conformes, zero
violações e 25 indeterminados; R07 devolveu 33 conformes. A alteração
intencional não demonstrou melhoria de qualidade. Só R01 e R07 foram
avaliadas no ciclo integral à escala real; as nove regras têm validação
anterior na Fase 4. A demonstração de duas variantes com autores distintos
foi realizada no dataset sintético da Fase 6B–6E, não em duas variantes
completas de s1 simultâneas.

Maior SELECT/CONSTRUCT observado: 15333 bytes; maior SPARQL Update: 23849
bytes; maior preparação N-Triples: 101274396 bytes. São máximos observados
na auditoria, não apenas a instrução de criação medida offline. A conclusão
bem-sucedida confirma a ausência de grafos de preparação residuais pela
verificação no script. O ciclo e avaliação representam cerca de 73% da
duração total; o desempenho não é interativo e será considerado no desenho
da interface. Não se mediu o pico de memória nem se estabeleceu um SLA.

A referência de 636365 triplos foi preservada, incluindo 786 triplos com
nós anónimos. SHA-256 dos triplos sem nós anónimos:
`18822144ca490ecc5b5e214b650a5752ee93323789d3c6207532e1577bf01871`.
Digest dos nós anónimos:
`44277853407189524610084243661321424183991730209392895169666691117969882321011802`.
As duas avaliações 4F foram verificadas na origem antes e depois;
nenhuma escrita em `/ads`. A cópia não é um horário oficial e as contas
usadas são sintéticas. Os avisos RDFLib, de conversão LF/CRLF, IRI inválido
intencional e ResourceWarning HTTP simulado não impediram a aprovação.

A fase operacional de versões fica validada. Mantêm-se o acesso exclusivo
controlado ao Fuseki, a falta de transação distribuída com SQLite, a gestão
de falhas de preparação e a necessidade de segurança web e backup/restauro.
A comparação de qualidade (Fase 7), os pedidos (Fase 8) e a interface
(Fase 9) continuam pendentes; não há seleção automática do melhor horário.
