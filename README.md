# ADS — Gestão de horários do ISCTE

Aplicação académica para consultar, alterar e avaliar horários e acompanhar
pedidos de mudança de sala. Usa dados do ISCTE-IUL de 2022/2023 e preserva a
identidade das ocorrências entre versões.

- **R2** — Consultar horários, editar rascunhos autorizados e acompanhar
  revisões de regras, avaliações e violações.
- **R5** — Comparar propostas de autores diferentes para o mesmo semestre,
  com critérios, pesos e cobertura explícitos.
- **R7** — Submeter, analisar, decidir e aplicar pedidos de mudança
  de sala com revalidação e histórico.

A importação RDFLib combina os três CSV com o modelo OWL mantido no
Protégé. O Fuseki disponibiliza SPARQL sobre TDB2. Flask e Jinja2
apresentam os serviços autorizados, com um trabalhador separado para as
tarefas demoradas. O SQLite guarda contas, sessões e estado operacional.
A referência histórica usa a porta 3030 em leitura. O ambiente operacional
usa um dataset separado na porta 3031.

## Instalar e experimentar

Siga o [manual de instalação](docs/instalacao.md) para criar o ambiente
Python, gerar a ontologia populada, iniciar o Fuseki e preparar o dataset
e o administrador. O segundo semestre (`s2`, 33 aulas) serve para o
[guião de demonstração](docs/guiao_demonstracao.md).

Depois de preparar o dataset, execute estes comandos na raiz, em dois terminais.

```powershell
# Trabalhador
.\.venv\Scripts\python.exe -m web --operacional ads-operacional --worker

# Aplicação
.\.venv\Scripts\python.exe -m web --operacional ads-operacional --port 8001
```

Abra a [interface local](http://127.0.0.1:8001). O [manual de utilização](docs/manual_utilizacao.md)
explica os fluxos para utilizadores, responsáveis de horários e administradores.

## Estrutura

- `data/`, `ontology/modelo.owl` e `knowledge/` guardam as entradas
  históricas, o modelo conceptual, o calendário e as consultas SPARQL.
- `scripts/` contém a importação, os serviços e os validadores de instalação.
- `web/` contém a interface, o trabalhador e os recursos locais.
- `tests/` contém os testes e `tests/support/` os auxiliares e as auditorias.
- `docs/` contém os manuais, os requisitos, os diagramas e as evidências.

A ontologia populada `ontology/horarios.owl`, os relatórios gerados e
o estado em `instance/` são locais. As dependências Python normais
estão em [requirements.txt](requirements.txt).

## Documentação

- [Arquitetura e componentes](docs/arquitetura/arquitetura.md),
  [UML](docs/arquitetura/uml_dominio.md) e
  [processo BPMN de mudança de sala](docs/arquitetura/processo_mudanca_sala.bpmn).
- [Âmbito](docs/requisitos/ambito.md), [processo de gestão](docs/gestao/processo.md),
  [backlog](docs/gestao/backlog.csv) e [rastreabilidade](docs/arquitetura/matriz_rastreabilidade.csv).
- [Validação, reprodução e limitações](docs/validacao.md), incluindo as
  provas de escala em s1 e os comandos de regressão.
