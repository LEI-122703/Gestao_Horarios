# Interface web — evolução e estado final

Para a utilização atual, consulte o [manual](../manual_utilizacao.md), a
[instalação operacional](arranque_operacional.md) e a
[arquitetura consolidada](arquitetura_final.md).

## Fase 9A — consulta em leitura

Horários — Gestão académica é uma aplicação académica de consulta. O
layout usa o esboço fornecido como referência para a navegação e os
indicadores. Os ícones são locais e a folha de estilos usa Inter quando
instalada no dispositivo, com fallback para a fonte do sistema.

## Arquitetura e transportes

`web.create_app(config, contas=..., source=...)` compõe Flask e Jinja2
com `Contas` e `ServicosAutorizados`. A configuração e as dependências
vêm do processo servidor. As rotas recebem filtros conhecidos e
identificadores locais, com limites e validação também no serviço.
O código de apresentação mantém todos os valores e rótulos recebidos.
As tabelas distinguem valores ausentes de zero e mantêm os
identificadores RDF nos controlos que precisam deles.

A fonte histórica usa `FusekiClient(timeout=5, allow_update=False)`.
O adaptador só apresenta `select` e `ask` à fachada. A interface tem
acesso apenas a consultas, ao histórico de avaliações e à listagem
de contas. Os únicos formulários POST são entrada e saída, com
alterações de sessão no SQLite. O POST que o cliente envia a
`/ads/query` transporta uma consulta SPARQL de leitura.

Os serviços de escrita existentes continuam a ter transportes
distintos. Os updates usam o cliente Fuseki, a publicação usa
Graph Store, as impressões digitais leem dados publicados e a
preparação de variantes pode recorrer a estágios e respetiva limpeza.
Cada um terá de receber dependências próprias num ensaio de escrita
isolado. Alterar apenas o endereço das consultas deixaria os outros
transportes fora desse isolamento. Nenhum desses métodos de escrita
é exposto na Fase 9A.

## Sessão, autorização e perfil

`Contas.login` emite uma credencial mantida no SQLite web em
`instance/web.sqlite3`. O cookie Flask assinado contém apenas um
identificador aleatório. Na base web usa-se o seu hash como chave.
O login substitui a sessão anónima e o respetivo segredo CSRF.
Cada acesso protegido verifica a sessão em `Contas` e a ação em
causa. Expiração, remoção da sessão e revogação por alteração da conta
são, assim, efetivas no pedido seguinte. A saída usa POST e revoga a
credencial também no backend. Contas concorrentes no mesmo navegador
devem usar perfis ou contextos de navegador separados.

A chave de assinatura local fica em `instance/web.key`. A pasta
`instance/` é ignorada pelo Git e deve ter permissões de acesso
restritas ao operador e ao processo, incluindo ACL adequadas no Windows.
Os cookies usam HttpOnly e SameSite=Lax, com Secure em pedidos HTTPS.
Por omissão, o servidor de desenvolvimento só escuta em `127.0.0.1`,
sem debug. A proteção CSRF cobre todos os POST registados. A limitação
local permite oito tentativas, válidas ou inválidas, por endereço em
cinco minutos. Os cabeçalhos de encaminhamento do cliente não entram
nessa decisão. A navegação após login tem destinos fixos.

Utilizador e responsável de horários têm acesso às consultas académicas.
Um administrador administrativo tem acesso à listagem de contas.
Os perfis acumulados usam a união definida por `scripts/permissoes.py`.
Alterações às contas requerem a ferramenta local já existente. Os
módulos de gestão da Fase 9B surgem como indisponíveis.

## Consultas e limites

* O dashboard conta representações de aulas na versão selecionada.
  As métricas de salas e docentes são explicitamente de catálogo.
  O seletor e a lista de semestres são obtidos do RDF. A referência
  histórica é identificada como 2022/2023.
* As avaliações apresentadas provêm do histórico publicado existente,
  por correspondência exata de versão. Consulta-se a primeira página de
  metadados. O serviço atual carrega os metadados do registo antes de
  paginar em memória. A interface distingue ausência, informação
  indisponível e janela parcial. O dashboard não executa avaliações,
  reconstrói grafos ou lê todas as aulas.
* As tabelas usam 20 resultados por página. Os horários incluem pesquisa
  pela designação da aula, datas, turma e filtros por identificador local
  de UC, curso, turno, sala e docente atribuído. O filtro da versão está
  sempre limitado ao horário selecionado.
* A consulta de docentes apresenta atividades curriculares e uma ligação
  separada para a consulta das aulas efetivamente atribuídas na versão
  selecionada. Uma atividade curricular, mesmo confirmada, não estabelece
  atribuição a uma aula.

Os testes da interface usam SQLite temporário e um Dataset RDFLib em
memória. O modo de demonstração é assinalado explicitamente quando
ativado na configuração injetada. Não consulta a base histórica.
Ver [arranque histórico e operacional](arranque_operacional.md#arranque-normal).

## Fase 9B — Operações no ambiente isolado

O modo operacional requer ativação explícita. Os recursos de cada
dataset têm contas, chave de sessão, ficheiros e SQLite independentes.
O cliente operacional partilha um único destino fixo em 3031 para
SELECT, ASK, CONSTRUCT, UPDATE e Graph Store. A publicação, as
impressões digitais, o carregamento e verificação de grafos de
preparação e a confirmação de limpeza usam esse mesmo destino.
O modo histórico monta apenas rotas de leitura académica e os POST
de login e logout. [Arranque operacional](arranque_operacional.md)

O calendário consulta uma semana da versão escolhida e assinala o
limite de 200 aulas. Uma aula com data ou intervalo ambíguo é
apresentada separadamente quando está na janela consultada. A contagem
de aulas sem data usa uma consulta limitada ao âmbito selecionado.
Os seletores de catálogo consultam por nome, por páginas de 20
resultados. O detalhe distingue os resultados por revisão publicada.

A interface delega as transições e a edição com ETag na fachada.
Formulários revalidados no servidor recebem uma chave de submissão
por sessão. A fila em SQLite usa essa chave para deduplicação. O
trabalhador corre num processo separado, com exclusão via bloqueio
do sistema operativo. Valida a sessão e a identidade antes de cada
operação. Os serviços voltam a verificar estado, autor e perfis no
momento da escrita. O processo HTTP de leitura não usa o CONSTRUCT
que altera temporariamente `rdflib.NORMALIZE_LITERALS`. A fila
serializa as tarefas com impressão digital, avaliação ou preparação.
Uma falha de confirmação exige inspeção e não desencadeia retentativas.

A comparação estrutural aplica o contrato vigente de correspondência
por ocorrência. A adição ou remoção ilegítima torna as versões
incompatíveis e não é apresentada como uma comparação válida. Na
comparação de qualidade, a camada web mostra a classificação, a
viabilidade, a cobertura e as exclusões já calculadas pelo serviço.
A comparação usa as avaliações selecionadas na página corrente.

Os pedidos usam a versão em vigor e a autorização contextual do
backend. As análises mostram separadamente disponibilidade, capacidade
e adequação. A aplicação confirma a decisão com nova análise e usa
uma nova versão. As alterações a contas mantêm a proteção do último
administrador ativo e revogam as sessões anteriores.

### Validação da integração

A demonstração carregou 33 aulas originais do segundo semestre de
2022/2023 num dataset separado. Criou duas variantes, editou uma
aula, submeteu as propostas e confirmou a diferença estrutural.
Publicou as duas avaliações com o trabalhador independente e
persistiu a recusa da política estrita por cobertura insuficiente.
Com uma política de demonstração de 20% mínimos, a classificação
parcial usou 8 de 33 ocorrências elegíveis (24,24% de cobertura
comum). O pedido de sala completou quatro eventos e alterou uma
ocorrência, preservando as outras 32.

A prova de transportes incluiu upload e verificação Graph Store,
CONSTRUCT e limpeza do próprio grafo de preparação em 3031.
Os dois fingerprints históricos publicados foram confirmados
por GET em 3030. As capturas do Chromium estão na pasta local
ignorada `tmp/9b-web/`.

## Fase 9C — Apresentação, escala e coordenação

Os títulos das aulas provêm das unidades curriculares. Os nomes de
salas e versões vêm do RDF. A designação de um autor é resolvida no
SQLite apenas para as identidades presentes nos recursos autorizados
da página. O serviço de consulta não disponibiliza a lista de contas.
Os identificadores permanecem nos formulários, ligações e detalhes
técnicos recolhíveis.

O calendário trabalha com segundos e frações de segundo e calcula a
primeira data no intervalo filtrado. Uma ligação de retorno assinada
preserva o semestre, a versão e os filtros ao abrir ou editar a aula.
A agenda continua legível em ecrãs estreitos. Uma semana com mais de
100 resultados convida a filtrar; acima de 200 o limite é assinalado
explicitamente. O servidor não consulta os detalhes dos blocos
omitidos. As sugestões de turma respeitam o curso selecionado e
preservam as designações efetivamente registadas.

As revisões de regras usam campos para equivalências e intervalos por
dia. As violações podem ser filtradas pela regra e ligam às aulas
afetadas. A comparação estrutural executa as verificações originais e
grava a observação, os hashes e as diferenças no SQLite. A paginação
posterior lê essa observação pelo proprietário e não volta a comparar.
O seletor de avaliações de qualidade mantém a seleção entre páginas
da pesquisa. As barras e exclusões usam os valores persistidos pelo
backend. Em pedidos de sala, a análise mais recente tem prioridade e
as restantes ficam disponíveis no histórico.

O processo web e o trabalhador partilham um bloqueio de mutações por
execução, distinto do bloqueio que garante um único trabalhador. As
consultas não adquirem esse bloqueio. Uma tarefa interrompida ou uma
escrita não confirmada bloqueia novas mutações académicas até
reconciliação explícita pelo operador. As tarefas guardam operação,
data, recurso quando disponível e resultado. O estado é consultado
por JSON durante o processamento e a página atualiza-se quando
há um resultado final. As credenciais permanecem na sessão do servidor.

O arranque completo e a prova operacional usam datasets diferentes.
O calendário e as tabelas foram exercitados por leitura no âmbito
completo. A demonstração de escrita continuou no segundo semestre.
[Arranque e recuperação](arranque_operacional.md) · [Medições](desempenho.md)

## Revisão de encerramento da Fase 9

O [registo de validação local](evidencias/fase-9/validacao-codex.txt) e a [revisão independente](evidencias/fase-9/revisao-independente.txt) documentam os resultados e limitações. A implementação está pronta para constituir a referência da campanha final. A regressão integral de 528 métodos identificados, a aplicação à escala s1 e a recuperação de interrupções abruptas durante mutações imediatas ou tarefas devem ser verificadas na Fase 10; não se presume certificação integral pela demonstração s2.

## Estado após a Fase 10

A [campanha integral](evidencias/fase-10/execucao-local.md) aprovou 540
testes e verificou os fluxos operacionais em s2 e consultas em s1.
As mutações imediatas passaram a guardar a intenção antes da chamada
ao serviço. O trabalhador valida a proveniência e o conteúdo RDF antes
de reutilizar uma avaliação. A [reprodução limpa](evidencias/fase-11/instalacao-limpa.md)
regista um ensaio posterior de instalação e dos fluxos.
