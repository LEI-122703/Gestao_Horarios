# Arquitetura implementada

## Componentes e comunicação

![Componentes da aplicação ADS](componentes_ads.svg)

A [fonte Mermaid do diagrama](uml_dominio.md#componentes) e as sequências
complementam esta vista. O transporte de cada operação é decidido no
servidor. Os parâmetros do navegador identificam recursos, versões e
filtros autorizados.

## Dados, importação e persistência

1. Os CSV versionados conservam horários, catálogo de salas e atividades
   docentes de 2022/2023. A classificação por calendário e a identidade
   canónica permitem reproduzir os âmbitos s1, s2 e indeterminado.
2. O Protégé mantém o modelo conceptual `ontology/modelo.owl`. O importador
   RDFLib lê o modelo e acrescenta os indivíduos a uma cópia em memória.
   O ficheiro gerado `ontology/horarios.owl` contém o modelo, dados de
   referência e evidências produzidas durante a importação.
3. Apache Jena Fuseki serve SPARQL sobre armazenamento persistente TDB2.
   O histórico em 3030 serve consultas de referência. A instância
   operacional em 3031 recebe a cópia inicial e as mutações autorizadas.
   Consultas, alterações, `CONSTRUCT` e Graph Store usam o destino da
   própria instância operacional.

Os três CSV originais são entradas preservadas. A data letiva define a
partição da aula quando existe evidência suficiente. O calendário usa o
SHA-256 canónico do CSV após normalizar apenas CRLF para LF. A proveniência
regista separadamente a impressão dos bytes efetivamente importados.
O primeiro semestre contém 25 849 aulas, o segundo 33 e o âmbito
indeterminado 137. Este último admite consulta.
O [contrato de identidade e calendário](identidade_e_temporalidade.md)
descreve a reconciliação de duplicados e os limites da reimportação.

A integração conserva 467 docentes e 2 421 atividades do CSV histórico.
Foram reconciliadas 712 atividades com UCs locais. Há 425 correspondências
ambíguas e 1 284 sem correspondência. A relação curricular não estabelece
lecionação. Uma atribuição operacional só produz efeito na representação em
que é registada. Os [relatórios de dados](../../reports/qualidade_dados.md)
e [docentes](../../reports/docentes_qualidade_correspondencias.md) registam as
lacunas e a proveniência.

`Horario` identifica o contexto letivo. `VersaoHorario` distingue as
representações de um original, proposta ou alteração aplicada.
`OcorrenciaAula` mantém a identidade permanente quando a representação
`Aula` muda de versão, sala ou intervalo.

`modelo.owl` contém o vocabulário OWL e regras de conhecimento. A
exportação integra indivíduos e preserva os axiomas conceptuais.
No Protégé, abra o modelo e a exportação separadamente, pois partilham
o IRI. A ausência de uma relação não é, por si só, uma contradição OWL.
Os [diagramas de domínio](uml_dominio.md#classes-de-domínio) mostram as
ligações principais.

## Serviços e interface

- **Consulta e alteração** — A fachada valida perfis, autoria e estado.
  Consulta listas paginadas e verifica ETags junto às mutações em rascunho.
- **Versões** — Conservam origem, autoria, conteúdo submetido e historial
  das transições. A publicação torna uma versão operacional vigente.
- **Motor de regras** — Calcula evidência por ocorrência, bloco ou par,
  consoante a regra. As configurações são imutáveis por revisão. A
  publicação preserva a projeção de referência, a revisão e os resultados
  para consulta. A reutilização exige compatibilidade e conteúdo confirmado.
- **Qualidade** — Cruza avaliações publicadas do mesmo âmbito segundo uma
  política explícita. Os relatórios persistem com cobertura, exclusões,
  classificação e viabilidade, sem alterar horários.
- **Pedidos** — Conservam a decisão, fundamentos e eventos. A aplicação
  revalida o pedido e a sala e confirma a versão resultante e o estado
  anterior. O [BPMN](processo_mudanca_sala.bpmn) e a
  [vista do processo](processo_mudanca_sala.svg) detalham as condições.
- **Web e execução local** — Flask e Jinja2 apresentam os serviços,
  autenticação e tarefas. SQLite guarda contas, sessões, fila e relatórios.
  Revisões, políticas e pacotes de avaliação têm ficheiros locais próprios.
  O trabalhador executa tarefas demoradas separadamente do processo HTTP.

### Identidade, versões e autorização

Os originais importados ficam arquivados. Uma cópia autorizada nasce como
rascunho, pode ser editada pelo autor e torna-se proposta quando submetida.
O conteúdo submetido fica congelado. O responsável pode colocar a proposta
em vigor e a versão anterior é arquivada. Um pedido aplicado cria uma
descendente própria, mantendo a identidade permanente e o histórico.
A comparação estrutural confronta representações do mesmo conjunto de
ocorrências e conserva uma captura das diferenças.

As consultas, a pesquisa e a apresentação de resultados paginam as
entidades. A vista semanal tem uma janela limitada e recomenda filtrar
se for densa. A sessão web usa um cookie com um identificador assinado e
uma credencial verificada do lado do servidor. Formulários POST verificam
CSRF. Operações verificam perfil, autoria e estado quando aplicáveis. O
responsável acumula ações académicas e gere regras e pedidos. O
administrador pode acumular um perfil académico explicitamente.
O [manual por perfil](../manual_utilizacao.md) explica as ações.

### Regras e avaliação

O motor avalia as seguintes regras operacionais:

- **R01** — Capacidade normal da sala.
- **R02** — Duração consecutiva da mesma UC e turma na janela relevante.
- **R03, R04 e R06** — Sobreposições de sala, turma e turno.
- **R05** — Adequação da sala aos requisitos, com catálogo e
  equivalências configuradas.
- **R07** — Validade do intervalo da aula.
- **R08** — Sobreposição de docentes explicitamente atribuídos.
- **R09** — Enquadramento numa mancha horária configurada para a versão.

Cada revisão fixa as regras ativas, a natureza da restrição e
parâmetros específicos. Cada execução referencia uma versão, uma revisão
e uma projeção verificável dos dados, com catálogo quando aplicável.
Resultados por ocorrência, bloco ou par conservam a respetiva unidade.
A publicação mantém o grafo de resultados e o registo de publicação
verificáveis. A reutilização exige a referência atual e a equivalência
do conteúdo publicado.

### Comparação e pedidos

A política de qualidade indica os critérios ponderados e os requisitos
de cobertura. A comparação exige propostas compatíveis do mesmo âmbito e
avaliações verificadas. O modo estrito exige a cobertura definida pela
política e o modo de interseção usa a população comum admissível. O
relatório mantém a cobertura, os pesos, os casos excluídos, a ordenação
e a viabilidade.

O pedido referencia uma ocorrência da versão em vigor na submissão. O
autor pode cancelá-lo enquanto pendente. O responsável analisa, aprova
ou rejeita com fundamento. A aplicação é uma operação explícita com
revalidação da versão vigente, da disponibilidade, da capacidade e da
adequação. Confirma-se a nova versão, conserva-se o historial e as
evidências da sala anterior deixam de descrever a aula alterada.

## Coordenação e recuperação

A aplicação usa um bloqueio do sistema operativo por ambiente para
serializar as mutações académicas, separado do bloqueio de instância
única do trabalhador. A intenção de escrita imediata é gravada no SQLite
antes da chamada ao serviço. ETags e guardas junto da escrita reduzem
conflitos e as verificações posteriores confirmam o efeito. Consultas
mantêm-se disponíveis durante a coordenação das mutações.

Quando o resultado é incerto, o operador inspeciona a operação e confirma
o estado real antes de registar uma reconciliação. O comando de
reconciliação não repete a mutação. A [recuperação operacional](../instalacao.md#encerramento-reinício-e-recuperação)
identifica os registos e o procedimento.

## Limites e evidências

- Os dados provêm de 2022/2023. As associações docentes–UC históricas e
  a documentação disponível não determinam todas as atribuições a aulas
  nem uma mancha horária institucional completa. Resultados com
  evidência insuficiente permanecem indeterminados.
- As políticas demonstrativas não constituem políticas institucionais.
  A classificação depende da cobertura e dos pesos e pode coexistir
  com violações observadas e inviabilidade.
- A disponibilidade é relativa ao horário e aos dados registados. O
  sistema cria versões operacionais locais e não efetua reservas externas.
- A recuperação e a persistência foram verificadas em cenários
  controlados. Falhas de disco, perda simultânea de componentes e
  certificação de produção permanecem fora da prova. Os picos de
  memória foram medidos por processo, sem agregação do sistema.

O [registo de validação](../validacao.md) reúne a auditoria integral,
a instalação limpa e os limites das provas.
