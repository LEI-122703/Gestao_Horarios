# Processo de gestão do projeto

## Processo demonstrado

O desenvolvimento está organizado por fases numeradas. O
[backlog versionado](backlog.csv) regista requisitos, dependências e
critérios de aceitação. A [matriz de rastreabilidade](../arquitetura/matriz_rastreabilidade.csv)
liga as entregas ao código, aos testes, aos diagramas e à validação.
As fases deixam revisões no Git e evidências locais ou versionadas.

- **Preparação** — F0 estabeleceu a referência, o âmbito e o backlog.
  F1 consolidou o modelo conceptual, os identificadores e a validação
  das relações no Protégé. F2 integrou os dados históricos.
- **Implementação** — F3 a F8 introduziram persistência RDF, regras,
  serviços autorizados, versões, comparação e pedidos. F9 reuniu os
  fluxos na interface.
- **Validação** — F10 executou a campanha integral em ambientes
  isolados e preservou a referência. O resultado foi publicado em
  `origin/goncalo`, commit `208bd92`. F11 concluiu a reprodução limpa
  no mesmo computador e a revisão independente do arquivo. A documentação
  F11 foi publicada no commit `2962444`. O
  [registo de validação](../validacao.md#instalação-limpa-e-ensaio-em-s2)
  reúne essas provas.

O GitHub privado é a plataforma verificável de publicação dos artefactos
Git. A branch `goncalo` contém as fases 0 a 11 publicadas, desde a
referência inicial `346032e`. `main` mantém-se em `9ee75f9`. O
[registo de validação](../validacao.md) documenta as provas
principais. A referência inicial do projeto está em âmbito e no Git.

O Codex foi usado como apoio à implementação, à validação local e à
documentação. A autoria, as responsabilidades e as declarações exigidas
pelo docente são confirmadas pelo grupo.

## Critérios de encerramento

Cada fase identifica o âmbito, os critérios e a prova: testes ou
reprodução direcionada, registo de integridade e documentação dos limites.
Alterações ao modelo têm validação própria. A entrega final agrega
instruções, fontes diagramáticas, prova de reprodução e evidências
selecionadas, preservando a fonte original dos dados.

A proposta inicial sugeria Scrum adaptado e GitHub Issues/Projects,
com um quadro de trabalho. O repositório confirma o backlog e a
publicação dos commits. A utilização efetiva de uma plataforma de
coordenação adicional, sprints ou reuniões depende de evidência do grupo.
Os responsáveis individuais continuam por confirmar.

## Antes da entrega

1. Confirmar autoria, elementos do grupo e responsabilidades a indicar
   no trabalho e na plataforma académica.
2. Confirmar a plataforma e o processo realmente usados pelo grupo.
   Se houver quadro ou registos de gestão, acrescentar apenas ligações
   ou evidências que o docente possa consultar. Se a prova disponível
   for o backlog no GitHub privado, identificá-la claramente.
3. Garantir o acesso do docente ao repositório privado ou a entrega
   pelo canal autorizado e confirmar o formato e prazo definidos pelo docente.
4. Decidir, em grupo, a integração
   final, preservando as contribuições dos colegas. Preparar as contas sintéticas e ensaiar o
   [guião de apresentação](../guiao_demonstracao.md).
