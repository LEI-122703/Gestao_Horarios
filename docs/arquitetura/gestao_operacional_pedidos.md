# Fase 8 — Gestão operacional dos pedidos de mudança de sala

Base: commit `2d4741eaa4f0469574bab7c1f82f5999f967b0c6` (Fase 7). Os
444 testes da regressão anterior passaram em 1431,101 s no Windows do operador.
Esta fase concretiza o requisito 7, reutilizando o
[modelo de pedidos da Fase 1E](modelo_pedidos_alteracao.md), sem alterar o OWL.

## 8A — Submissão, consulta e cancelamento

O serviço `Pedidos` e a fachada `ServicosAutorizados` utilizam exclusivamente
as contas autenticadas e o backend injetado pelo servidor. Não aceitam um
Principal, caminho, endereço do Fuseki, SPARQL, estado, autor ou evento
fornecido pelo cliente. A interface pública utilizará o pacote `scripts`.

| Método da fachada | Entradas | Resultado |
| --- | --- | --- |
| `submeter_pedido` | token, versão, aula, motivo, sala pretendida opcional | Pedido pendente e evento inicial |
| `consultar_pedido` | token, IRI do pedido | Dados, estado, histórico, ETag |
| `listar_pedidos` | token, estado opcional, meus, página, limite | Página de pedidos e indicador de página seguinte |
| `cancelar_pedido` | token, IRI, ETag, motivo | Pedido cancelado, decisão e evento |

A identidade é gerada pelo servidor (UUID). Só se aceitam pedidos relativos a
uma representação unívoca na versão em vigor do horário, com semestre coerente,
data e intervalo intradiário válidos e sala original conhecida. A sala pretendida
é facultativa, tem de existir e ser diferente da sala original. Não é uma
reserva nem uma confirmação de disponibilidade. A data da aula pode pertencer
à exportação histórica; não é aplicada uma restrição de data civil atual nos
ensaios académicos. A política temporal operacional será definida na interface.

Uma conta pode ter apenas um pedido não terminal por ocorrência (pendente,
em análise ou aprovado). Pedidos concorrentes de autores diferentes são
admitidos; o conflito será resolvido na decisão e aplicação (8B). O motivo é
texto entre 1 e 1000 caracteres, sem controlos. Não inferir uma sala nem inventar
dados para ocorrências com lacunas.

### Permissões e privacidade

- Utilizador: submeter, consultar os próprios pedidos e cancelar os próprios
  pedidos pendentes. O filtro `meus` é obrigatório por autorização para este perfil.
- Responsável de horários: consultar todos, submeter e cancelar os próprios
  pedidos pendentes. `meus=True` restringe também a consulta deste perfil.
- Administrador isolado: sem permissão de operação académica.

A consulta restrita dos motivos é uma decisão conservadora de privacidade
adotada nesta fase, distinta da consulta académica comum de horários.
O cancelamento em análise não é permitido pela política da Fase 5, embora
o modelo OWL preveja essa transição. Nesta implementação conserva-se a política
mais restritiva; a decisão durante a análise fica para 8B.

### Persistência e integridade

A submissão insere o pedido, a Pessoa autora (se necessário) e o primeiro
`EventoPedido` numa única instrução SPARQL Update condicionada. Não altera
triplos dos sujeitos académicos existentes, nem acrescenta relações inversas
nesses sujeitos. O serviço confirma a representação, identidade, sala, âmbito,
estado em vigor exclusivo, inexistência de pedido duplicado e colisões de IDs.
A sessão é novamente verificada antes da escrita. São usadas as propriedades
canónicas do OWL e as relações inversas do horário são normalizadas na leitura.

O cancelamento insere o segundo evento e os dados da decisão na mesma
operação que substitui o estado. Exige autoria, ETag atual e estado pendente.
O ETag é derivado do conjunto de triplos do pedido, eventos e relações de
identidade. A condição compara os conjuntos RDF nos dois sentidos e confirma
as ligações à representação histórica. Não se alteram os eventos anteriores.
O cancelamento pode ocorrer depois de arquivar a versão de submissão; não
necessita de alterar a nova versão em vigor. Uma falha de transporte ou de
confirmação após escrita exige inspeção do estado; não há retry automático.
A permissão da conta e a transação Fuseki não constituem uma transação distribuída.
O operador com acesso direto ao Fuseki continua fora do modelo de ameaça.

A leitura pagina primeiro os identificadores (até 200, no máximo 100000
páginas); por cada pedido da página verifica os campos e a cadeia de eventos.
Não há leitura de uma projeção semestral completa para estas operações. Não há
snapshot transacional entre a seleção de uma página e os seus detalhes. A
lista opera sobre pedidos produzidos pelo serviço, com asserções diretas
canónicas; não é um migrador de pedidos legados.

### Validação

`python -m scripts.verificar_pedidos` recusa um dataset de teste não vazio e
usa exclusivamente `http://127.0.0.1:3031/ads-test-6b`. O cenário da Fase 1E
é fictício e contém três versões, uma ocorrência e três salas. São submetidos
dois pedidos de autores distintos; um é cancelado. Verificam-se quatro recusas,
três eventos, paginação, preservação integral dos sujeitos originais e zero
diagnósticos nos validadores de pedidos e versões. O modelo conceptual é
carregado separadamente para a validação, não é publicado no servidor de teste.
A demonstração local em RDFLib não substitui a execução real no Fuseki.

O serviço não executa uma análise de disponibilidade, aprovação, rejeição,
revalidação ou aplicação. Os pedidos ainda não produzem novas versões. Na 8B
será necessário integrar os tipos de versão de alteração aprovada com os
serviços de versões/avaliações e resolver explicitamente a materialização do
papel ResponsavelHorario sem comprometer as identidades de conta preexistentes.
A 8C conclui a auditoria integrada e a regressão integral. Nenhum ensaio deve
escrever na referência histórica `/ads`.

## 8B — Análise, decisão, revalidação e aplicação

A validação local de 8A confirmou 20 testes de pedidos e dois testes de
equivalência, assim como a demonstração no Fuseki isolado: dois pedidos,
um pendente, um cancelado, três eventos, quatro operações recusadas e zero
diagnósticos. Os originais não foram alterados.

### Contrato operacional

| Método da fachada | Entradas | Efeito |
| --- | --- | --- |
| `analisar_pedido` | token, pedido, ETag | Pendente → em análise; registo de alternativas |
| `analises_pedido` | token, pedido | Consulta autorizada das análises históricas e da recomendação |
| `decidir_pedido` | token, pedido, ETag, aprovar, sala (só aprovação), motivo | Em análise → aprovado/rejeitado |
| `aplicar_pedido` | token, pedido, ETag | Aprovado → aplicado e nova versão em vigor |

Apenas responsáveis autenticados podem analisar, decidir ou aplicar. A sessão
é confirmada antes da escrita. A classificação RDF `ResponsavelHorario`
regista o papel no ato; não concede permissões futuras, que continuam a ser
resolvidas exclusivamente pelas contas SQLite. A identidade canónica da Pessoa
pode conter esse tipo adicional, sem quebrar a autoria das variantes.
O cancelamento continua reservado ao autor de um pedido pendente.

### Alternativas e recomendação

São consideradas as salas explicitamente tipadas no catálogo RDF, excluindo
a sala original. A pesquisa é delimitada à versão em vigor do mesmo horário.
As verificações são independentes:

- Disponibilidade: interseção de intervalos intradiários semiabertos; uma
  sobreposição explícita na sala impede aprovação, incluindo horários idênticos.
  Uma reserva com data ou intervalo indeterminado não é considerada livre.
  Aulas sem sala atribuída não constituem reservas de uma sala específica.
- Capacidade: reutiliza R01, sem substituir inscritos ou capacidade em falta.
- Adequação: reutiliza R05 e o CSV de características de confiança configurado
  no servidor. A evidência da sala anterior não é usada para a nova sala.
  Requisitos sem correspondência exata, catálogo divergente ou característica
  desconhecida são tratados pelo motor como indeterminados. Não se inventam
  equivalências. Uma dispensa explícita de sala não justifica uma mudança.

Uma alternativa só é favorável se as três verificações forem `Conforme`.
A recomendação é a sala pretendida se favorável; caso contrário, escolhe-se
entre as favoráveis a de menor capacidade suficiente, com desempate pelo IRI.
Não há reserva automática nem aprovação pela recomendação. O responsável
pode selecionar qualquer alternativa favorável ou rejeitar fundamentadamente.
O serviço guarda `AnalisePedido`, `AlternativaSala`, a `RevisaoDadosReferencia`
com SHA-256 do conteúdo de referência e as evidências das verificações.
Uma prova no grafo `urn:ads:8b:auditoria:registo` identifica a análise e o
fingerprint dos seus triplos. Uma análise antiga alterada é recusada.

A decisão de aprovação repete as verificações com a base atual. A rejeição
pode encerrar uma análise histórica, sem recalcular a ocupação e sem modificar
qualquer horário. As três análises de um pedido aplicado (inicial, decisão e
revalidação) são preservadas; um pedido rejeitado preserva a análise inicial.

### Aplicação e integridade

A aplicação exige estado aprovado e volta a verificar a sala escolhida;
não altera a sala aprovada. A base atual deve ser a versão de submissão ou
uma descendente do mesmo horário, com a mesma ocorrência e sala original.
Se outra mudança tiver alterado essa sala ou a origem for incompatível,
a aplicação é recusada. Uma alteração de outra ocorrência pode ser preservada
através da base descendente, depois de revalidar a disponibilidade.

A nova versão tem tipo `tipo-alteracao-aprovada`, deriva diretamente da base
efetiva e possui novas representações determinísticas de todas as ocorrências
sem criar ocorrências permanentes. Preservam-se os atributos operacionais
canónicos da base, exceto a sala da ocorrência alvo e a remoção, exclusivamente
na nova representação, de `lotacaoReportada` e `caracteristicaReal`, evidências
históricas da sala anterior. O validador operacional foi alinhado com este
contrato (já utilizado para alterações em rascunho na Fase 5D). A base
anterior não é editada, exceto pela transição de em vigor para arquivada.

O registo da aplicação, a nova versão, a mudança de estado do pedido e o
arquivamento da base são escritos na mesma atualização condicionada. As
condições comparam a projeção da base, os dados RDF de referência, a cadeia
de versões, o histórico do pedido, as análises anteriores e as identidades.
A prova da aplicação contém os hashes da base e do resultado e é verificada
antes de avaliações posteriores. Em conjuntos grandes, os dados são preparados
em grafos temporários reutilizando a infraestrutura da Fase 6F.2. A limpeza
ocorre apenas após confirmação; falhas incertas exigem diagnóstico e nunca
repetição automática. A verificação do catálogo CSV e da sessão não é uma
transação distribuída com o Fuseki. A aplicação pressupõe operador exclusivo.

Os serviços de diferenças reconhecem a cadeia das alterações aprovadas e
as avaliações autenticadas exigem a prova da aplicação. Uma nova proposta
pode ser preparada e submetida, mas a publicação sobre uma alteração aprovada
em vigor é recusada: ainda não há reconciliação explícita para evitar anular
silenciosamente as mudanças aplicadas durante o semestre.

### Limitações assumidas

A disponibilidade é relativa à ocupação explicitamente registada na versão
analisada, não uma garantia de reservas institucionais externas, obras ou
outras atividades. O catálogo de características é uma fonte explícita; a
capacidade é verificada no RDF. A ausência de informação não constitui prova
favorável. O fluxo aprovado → aplicado segue o vocabulário OWL; não existe
transição operacional para revogar uma aprovação que ficou inaplicável.
Uma aprovação bloqueada permanece registada e requer tratamento pelo
responsável; não se altera a ontologia para contornar essa restrição.
O desempenho à escala real e a auditoria integrada serão confirmados em 8C.

A demonstração 8B usa apenas dados fictícios e o endpoint isolado da porta
3031. Não se escreve no Fuseki histórico. O motor de regras, o produtor de
avaliações históricas, o publicador e a ontologia permanecem inalterados.

### Correção da auditoria da demonstração 8B

Na primeira execução no Fuseki, a verificação final reportou dados originais
alterados. A comparação inicial utilizava a equivalência RDF do contrato 4F.2,
mas a comparação final confrontava os termos devolvidos pelo servidor com os
literais Python da fixture. A diferença entre literal simples e xsd:string
pode produzir uma desigualdade de representação sem alteração dos valores RDF.
A causa concreta no servidor deve ser confirmada pela inspeção só de leitura.

A demonstração passa a conservar o conjunto exato lido imediatamente após a
carga e a compará-lo com a leitura final. São permitidas apenas a transição da
versão anterior para arquivada e a adição do tipo ResponsavelHorario ao autor
responsável. Não é excluído todo o sujeito do responsável. Em caso de divergência
são mostradas as diferenças. O comando --inspecionar reconstrói a fixture
sintética, compara valores segundo 4F.2, verifica contagens, validadores, sala,
evidência da sala anterior e prova de aplicação; não efetua escritas RDF.
Esta inspeção não substitui a comparação exata com uma leitura inicial que
não foi guardada pela execução anterior. Não repetir a operação num dataset
não vazio. O endpoint histórico 3030 não é utilizado.

Dois novos testes passaram em RDFLib: equivalência de representação e deteção
de alterações reais; inspeção do estado existente sem escritas, incluindo a
prova de aplicação. A confirmação no Fuseki local está pendente.

### Validação local da correção 8B

O operador executou os dois testes da correção (2/2, 23,386 s) e a
inspeção do dataset 3031 sem reiniciar nem repetir a aplicação. Resultado:
8 diferenças de representação bruta, zero triplos ausentes, zero inesperados,
equivalência RDF confirmada. Dois pedidos (um aplicado e um rejeitado), quatro
análises, sete eventos, uma versão em vigor, uma ocorrência permanente e quatro
representações. Sala/evidência e prova de aplicação confirmadas; zero diagnósticos
de pedidos e versões. A inspeção foi somente de leitura. O erro anterior foi um
falso alarme de representação segundo o contrato de equivalência RDF 4F.2.

## 8C — Auditoria integrada com dados históricos

O script `python -m scripts.verificar_fase_8` utiliza exclusivamente a porta
3031 para escrita e a porta 3030 para leitura. Exige um destino vazio, verifica
as identidades, a impressão digital dos 636 365 triplos e as duas publicações
4F, e carrega uma cópia integral do grafo padrão. Não replica as avaliações
históricas no destino: verifica-as na origem antes e depois. A execução
não utiliza contas reais, não constitui uma decisão institucional e não
escreve em `/ads`. Uma falha não autoriza repetir a operação nem apagar dados.

Para limitar tempo e memória, o ciclo operacional é demonstrado com as 33
ocorrências reais do segundo semestre, sem repetir a comparação de duas propostas
s1 da Fase 7F. Reconstrução offline a partir dos CSV originais confirma uma
ocorrência com 31 inscritos, sala D1.01 e requisito `Sala de Aulas normal`,
para a qual a sala 1.00E.02 (capacidade 50) satisfaz as três verificações no
âmbito do horário registado. A seleção é determinística e recalculada na cópia;
se não houver alternativa confirmada, a criação das variantes é recusada.

A auditoria cria uma variante de todas as 33 aulas, submete-a e coloca-a em
vigor através da fachada autenticada. Depois submete, analisa, aprova e aplica
um pedido de mudança de sala; comprova que a versão anterior conserva o
conteúdo (só muda o estado para arquivada), a nova representação muda apenas
na ocorrência alvo e a evidência desatualizada da sala anterior não é copiada.
Verifica a recusa de análise por um utilizador sem permissão e da aplicação
duplicada. Confirma os quatro eventos e três análises, a prova de aplicação,
a publicação de uma avaliação da versão resultante (R01, R05 e R07) e a
recuperação do pedido após reabertura da SQLite. Os originais são comparados
por multiconjunto de valores RDF e isomorfismo dos nós anónimos; novos sujeitos
são delimitados às entidades da operação. Os validadores de pedidos e versões
são aplicados ao grafo padrão final. As contagens previstas são 26 019
ocorrências permanentes, 26 085 representações e cinco versões; não são ainda
resultados observados no Fuseki Windows.

Esta auditoria não prova a aplicação de pedidos em s1 (25 849 aulas), nem
confirma reservas externas. A preparação por grafos temporários para aplicação
foi testada sinteticamente na 8B, e o mecanismo de preparação geral foi validado
à escala s1 nas fases 6 e 7. A auditoria 8C usa a configuração de catálogo
original, sem criar equivalências artificiais para requisitos não mapeados.
Quatro testes novos verificam seleção, ausência de alternativa, proteção do
destino e ciclo integrado em Dataset RDFLib; a regressão integral e a execução
no Fuseki do operador permanecem pendentes.

### Encerramento — validação Fuseki Windows (03-12-2026)

Quatro testes específicos aprovados em 35,805 s; auditoria histórica em
324,093 s e regressão integral 491/491 em 1727,754 s, sem falhas ou erros.
A origem 3030 permaneceu em leitura: 636365 triplos, SHA-256 sem nós anónimos
`18822144ca490ecc5b5e214b650a5752ee93323789d3c6207532e1577bf01871`,
786 triplos com nós anónimos, digest
`44277853407189524610084243661321424183991730209392895169666691117969882321011802`.
Histórico 4F e originais preservados. O destino final tem 640266 triplos
no grafo padrão, cinco versões, 26019 ocorrências e 26085 representações.

Pedido sintético aplicado a uma aula histórica (31 inscritos), de D1.01
para `https://example.org/ads/iscte#sala-1-00e-02` (50 lugares).
Requisito `Sala de Aulas normal`, marca X no catálogo original.
Uma ocorrência alterada; 32 iguais. Campos alterados: `ocorreEm`,
`caracteristicaReal`, `lotacaoReportada` (os dois últimos deixam de conservar
as evidências da sala anterior). Três análises, 393 registos de alternativas,
quatro eventos, duas operações recusadas, prova de aplicação confirmada.
Zero diagnósticos dos validadores de pedidos e versões.

| Regra | Conforme | Violação | Indeterminado | Não aplicável |
| --- | ---: | ---: | ---: | ---: |
| R01 | 8 | 0 | 25 | 0 |
| R05 | 3 | 1 | 4 | 25 |
| R07 | 33 | 0 | 0 | 0 |

Uma avaliação publicada na cópia. A análise favorável da ocorrência alvo não
implica conformidade integral do horário. Mantêm-se os limites de s2,
reservas externas, dados indeterminados e ausência de revogação de aprovação.
Evidência: [execução local integral](evidencias/fase-8c/execucao-local.txt).
