# ADS — Gestão de horários do ISCTE

Aplicação académica para consultar, alterar e avaliar horários e acompanhar
pedidos de mudança de sala. Parte dos dados do ISCTE de 2022/2023, preserva a
identidade das ocorrências entre versões e mantém um histórico das decisões.

Para experimentar os três fluxos, instale o ambiente operacional `s2` e siga
o [guião de demonstração](docs/guiao_demonstracao.md). As operações à escala
do primeiro semestre estão nas [evidências da Fase 10](docs/arquitetura/evidencias/fase-10/execucao-local.md).

## Objetivos e âmbito

- **Requisito 2** — Consultar horários, editar rascunhos autorizados,
  configurar revisões de regras e consultar avaliações e violações.
- **Requisito 5** — Comparar a qualidade de propostas do mesmo semestre,
  criadas por utilizadores distintos, com critérios, pesos e cobertura explícitos.
- **Requisito 7** — Submeter, analisar, decidir e aplicar pedidos de mudança
  de sala com revalidação e histórico.
- **Transversal** — Documentar o processo de gestão, os artefactos publicados,
  a arquitetura e os processos de negócio em UML e BPMN.

A geração automática de horários, a distribuição global de salas,
as substituições de aulas e a colaboração em tempo real estão fora do
[âmbito atribuído](docs/requisitos/ambito.md).

## Funcionalidades principais

- Consulta autenticada do calendário e de listas paginadas, com pesquisa
  por UC, curso, turma, sala e outros filtros.
- Versões com autoria e identidade permanente das ocorrências. Uma edição
  autorizada atua no rascunho e verifica a revisão lida através de ETag.
- Nove regras operacionais. As publicações conservam a revisão, a referência
  dos dados, os resultados por regra e evidências das violações.
- Comparação estrutural lado a lado e relatórios persistentes de qualidade
  com resultados, exclusões, classificação e viabilidade.
- Mudanças de sala com evidência de disponibilidade, capacidade e adequação.
  A aplicação bem-sucedida cria uma nova versão em vigor e arquiva a anterior.

## Arquitetura

Os CSV versionados e o modelo conceptual `ontology/modelo.owl` alimentam
a importação RDFLib. O modelo OWL é mantido no Protégé. A importação gera
`ontology/horarios.owl`, que contém o modelo e os indivíduos históricos.
O Fuseki serve SPARQL sobre armazenamento persistente TDB2.

A interface Flask/Jinja2 acede aos serviços Python autorizados. Os serviços
executam consultas, transições, avaliações e comparações. O trabalhador
independente executa tarefas demoradas. O SQLite guarda contas, sessões,
fila de tarefas e registos operacionais locais. A aplicação separa a
referência histórica em 3030 do ambiente operacional em 3031.
Consulte a [arquitetura e o diagrama de componentes](docs/arquitetura/arquitetura_final.md).

## Tecnologias

- **Dados e conhecimento** — CSV, RDF, OWL, SPARQL, Protégé e RDFLib.
- **Persistência** — Apache Jena Fuseki 6.3.0 com TDB2, SQLite e
  ficheiros locais de configuração e evidência.
- **Aplicação** — Python, Flask, Jinja2, CSS e JavaScript.
- **Validação** — `unittest` para testes, Playwright/Chromium para
  demonstrações automatizadas, UML e BPMN para documentação.

As dependências Python normais estão em [requirements.txt](requirements.txt)
e incluem **RDFLib e Flask**. Playwright e Chromium são opcionais para
automatizar a validação de navegador. A campanha histórica tem pré-requisitos
próprios. `lxml` serve apenas para uma nova recolha de dados, fora da
instalação e da demonstração documentadas.

## Estrutura do repositório

```text
data/sample/          CSV históricos de horários e salas
data/scraped/         CSV histórico de atividades docentes
ontology/modelo.owl   Ontologia conceptual versionada
knowledge/            Calendário histórico, configurações e consultas SPARQL
scripts/              Importação, serviços, validadores e auditorias
web/                  Aplicação, trabalhador, templates e recursos locais
tests/                Testes automatizados
docs/                 Requisitos, gestão, arquitetura, guias e evidências
reports/              Relatórios de qualidade dos dados
```

`ontology/horarios.owl`, `instance/`, ambientes virtuais, bases TDB2,
exportações, credenciais e artefactos de execução são locais. As evidências
selecionadas e os dados de origem estão versionados.

## Instalação

O [manual de instalação](docs/arquitetura/arranque_operacional.md) explica
uma instalação Windows a partir de uma cópia limpa. Tenha Python 3.14,
um JDK compatível com Fuseki 6.3.0, a distribuição Fuseki e um navegador.
O Git é útil para obter o projeto e verificar a sua proveniência.

Na raiz do projeto, crie o ambiente e gere a exportação com os docentes históricos:

```powershell
python -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar o ambiente Python.' }
$adsPython = '.\.venv\Scripts\python.exe'
& $adsPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar dependências.' }
& $adsPython -m scripts.gerar_ontologia --docentes data/scraped/docentes_uc_parcial.csv
if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar a ontologia populada.' }
```

`horarios.owl` é gerado localmente e está excluído do Git. O argumento
`--docentes` inclui o CSV fornecido, sem recolher novos dados. Inicie o
Fuseki operacional num armazenamento TDB2 próprio e inicialize o dataset
vazio uma vez, conforme o manual.

## Arranque da aplicação

Com o Fuseki operacional em execução e o dataset e o administrador já
preparados, execute cada comando num terminal diferente, a partir da raiz:

```powershell
# Terminal do trabalhador
.\.venv\Scripts\python.exe -m web --operacional ads-operacional --worker

# Terminal da aplicação
.\.venv\Scripts\python.exe -m web --operacional ads-operacional --port 8001
```

Abra [a aplicação local](http://127.0.0.1:8001). Use o mesmo nome de dataset
nos três processos. `s2` tem **33 aulas** e é o âmbito recomendado para
demonstrar. `s1` tem **25 849** e serve para validação à escala.
`completo` tem **26 019** e inclui ainda 137 aulas de âmbito indeterminado.

A instalação operacional funciona independentemente do servidor histórico.
Consulte o manual para [reinício e recuperação](docs/arquitetura/arranque_operacional.md#encerramento-reinício-e-recuperação).

## Perfis e utilização

- **Utilizador** — Consulta, propõe e edita os próprios rascunhos,
  submete propostas, compara versões e submete ou acompanha pedidos próprios.
- **Responsável de horários** — Acumula as ações académicas comuns e pode
  atribuir docentes a rascunhos, publicar versões e avaliações, configurar
  regras e políticas de qualidade e decidir ou aplicar pedidos autorizados.
- **Administrador** — Cria e gere contas, perfis, estados e palavras-passe.
  Para ações académicas precisa também de autorização de um perfil académico.

Os passos e estados de cada fluxo estão no [manual de utilização](docs/manual_utilizacao.md).

## Validação e resultados

A [campanha integral da Fase 10](docs/arquitetura/evidencias/fase-10/execucao-local.md)
aprovou **540 testes**, com zero falhas, erros ou ignorados, e **11 etapas**
em **4 988,741 s**. Preservou a referência histórica e as **26 019
ocorrências permanentes**, verificou **27 combinações regra/âmbito** e
produziu **28 capturas Chromium**.

- **R2** — A avaliação histórica R02 registou 1 228 resultados em violação
  com o limite de 180 minutos e 875 com o de 240 minutos.
- **R5** — Duas propostas s1 de 25 849 aulas obtiveram **85,873889** e
  **85,878121** com **91,415529%** de cobertura comum na política demonstrativa.
- **R7** — A aplicação do pedido em s1 alterou **uma ocorrência** e
  preservou **25 848** na versão resultante.

O [registo da Fase 11](docs/arquitetura/evidencias/fase-11/instalacao-limpa.md)
descreve a reprodução operacional curta numa cópia nova, no mesmo computador.
A auditoria extensa e o cenário interativo s2 têm objetivos e dados distintos.

## Limitações

Os horários são históricos. As atividades docentes conhecidas não
implicam atribuição a todas as aulas e a mancha horária institucional está
incompleta. A aplicação apresenta resultados indeterminados quando a
evidência é insuficiente. As políticas de comparação são demonstrativas
e a classificação e a viabilidade são avaliadas separadamente.

A disponibilidade de salas reflete os dados registados. A recuperação
de operações incertas exige inspeção humana. As medições de memória por
processo não correspondem ao consumo agregado. A aplicação destina-se a
utilização académica local. Consulte [os limites da validação](docs/arquitetura/arquitetura_final.md#limites-e-evidências).

## Documentação técnica

- [Âmbito e critérios de aceitação](docs/requisitos/ambito.md)
- [Processo de gestão](docs/gestao/processo.md) e [backlog](docs/gestao/backlog.csv)
- [Matriz de rastreabilidade](docs/arquitetura/matriz_rastreabilidade.csv)
- [Arquitetura](docs/arquitetura/arquitetura_final.md) e [diagramas UML](docs/arquitetura/uml_dominio.md)
- [Processo BPMN de mudança de sala](docs/arquitetura/processo_mudanca_sala.bpmn) e [vista do processo](docs/arquitetura/processo_mudanca_sala.svg)
- [Instalação e recuperação](docs/arquitetura/arranque_operacional.md), [manual de utilização](docs/manual_utilizacao.md) e [guião](docs/guiao_demonstracao.md)
- [Histórico técnico e comandos anteriores](docs/historico_fases.md) e [evidências de auditoria](docs/arquitetura/evidencias/)
