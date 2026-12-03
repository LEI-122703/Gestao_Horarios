# UML global do domínio ADS

As quatro vistas cobrem as 43 classes de domínio após a Fase 2. Classes repetidas
na margem das vistas representam pontos de ligação. As relações
mostradas usam o nome da orientação principal da ontologia. O inventário
regista as inversas, cardinalidades e restantes axiomas.

```mermaid
flowchart LR
    Dados[Domínio académico e salas] -->|horário e ocorrência| Versoes[Identidade e versões]
    Versoes -->|versão exata| Avaliacoes[Regras e avaliações]
    Versoes -->|submissão, base e resultado| Pedidos[Pedidos de sala]
    Avaliacoes -->|evidências e impacto| Pedidos
    Dados -->|sala, aulas e responsável| Pedidos
```

## Domínio académico, lugares e pessoas

```mermaid
classDiagram
    direction LR
    Curso <-- Turno : pertenceACurso
    UnidadeCurricular <-- Turno : eDeUnidade
    Aula --> Turno : temTurno
    Aula --> Turma : temTurma
    Aula --> Sala : ocorreEm
    Sala --> Edificio : localizadaEm
    Sala --> CaracteristicaSala : temCaracteristica
    Aula <|-- AulaSobrelotada
    Pessoa <|-- Professor
    Pessoa <|-- ResponsavelHorario
    AtividadeDocente --> Professor : docenteDaAtividade
    AtividadeDocente --> UnidadeCurricular : ucReconciliadaAtividade (0..1)
    Professor --> UnidadeCurricular : associadoAUnidade
    Professor --> UnidadeCurricular : coordenaUnidade
    Professor --> Aula : leciona
    Professor --> Turno : lecionaTurno
```

## Calendário, identidade e versões

```mermaid
classDiagram
    direction LR
    AnoLetivo <-- Semestre : pertenceAAnoLetivo
    Horario --> AnoLetivo : referenteAAnoLetivo
    Horario --> Semestre : referenteASemestre
    Horario <|-- HorarioImportacaoIndeterminada
    VersaoHorario --> Horario : versaoDe
    VersaoHorario --> VersaoHorario : derivaDeVersao
    VersaoHorario --> Pessoa : criadaPor
    VersaoHorario --> EstadoVersao : estadoVersao
    VersaoHorario --> TipoVersao : tipoVersao
    Aula --> Horario : pertenceAHorario
    Aula --> VersaoHorario : pertenceAVersao
    Aula --> OcorrenciaAula : representaOcorrencia
    Aula --> Semestre : emSemestre
```

## Regras, avaliações e evidências

```mermaid
classDiagram
    direction LR
    ConfiguracaoRegra --> Regra : configuracaoDaRegra
    ConfiguracaoRegra --> NaturezaRestricao : naturezaRestricao
    ExecucaoAvaliacao --> VersaoHorario : execucaoDaVersao
    ExecucaoAvaliacao --> RevisaoDadosReferencia : usaRevisaoReferencia
    ExecucaoAvaliacao --> ConfiguracaoRegra : usaConfiguracaoRegra
    ResultadoValidacao --> ExecucaoAvaliacao : resultadoDaExecucao
    ResultadoValidacao --> ConfiguracaoRegra : resultadoDaConfiguracaoRegra
    ResultadoValidacao --> EstadoValidacao : estadoResultado
    ResultadoValidacao --> Violacao : registaViolacao
    Violacao <|-- ViolacaoCapacidade
    Violacao --> Aula : violacaoDaAula
    ExecucaoAvaliacao --> ConfiguracaoAvaliacao : usaConfiguracaoAvaliacao
    PesoCriterio --> ConfiguracaoAvaliacao : pesoDaConfiguracao
    PesoCriterio --> CriterioQualidade : criterioDoPeso
    CriterioQualidade --> DirecaoOtimizacao : direcaoOtimizacao
    CriterioQualidade --> Regra : regraRelacionadaCriterio
    AvaliacaoQualidade --> ExecucaoAvaliacao : avaliacaoDaExecucao
    AvaliacaoQualidade --> CriterioQualidade : usaCriterio
    AvaliacaoQualidade --> EstadoMetrica : estadoAvaliacaoQualidade
```

## Pedidos, análises e decisões

```mermaid
classDiagram
    direction LR
    PedidoAlteracao <|-- PedidoMudancaSala
    PedidoAlteracao --> Pessoa : solicitadaPor
    PedidoAlteracao --> Aula : afetaAula
    PedidoAlteracao --> VersaoHorario : referenteAVersao
    PedidoAlteracao --> VersaoHorario : versaoResultante
    PedidoMudancaSala --> VersaoHorario : versaoBaseAplicacao
    PedidoMudancaSala --> OcorrenciaAula : ocorrenciaDoPedido
    PedidoMudancaSala --> Sala : salaAprovadaPedido
    PedidoMudancaSala --> EstadoMudancaSala : estadoMudancaSala
    PedidoMudancaSala --> DecisaoMudancaSala : decisaoMudancaSala
    EventoPedido --> PedidoMudancaSala : eventoDoPedido
    EventoPedido --> EstadoMudancaSala : novoEstadoEvento
    AnalisePedido --> PedidoMudancaSala : analiseDoPedido
    AnalisePedido --> ResponsavelHorario : responsavelAnalisePedido
    AnalisePedido --> RevisaoDadosReferencia : revisaoReferenciaAnalise
    AnalisePedido --> ExecucaoAvaliacao : execucaoImpactoBase
    AlternativaSala --> AnalisePedido : alternativaDaAnalise
    AlternativaSala --> Sala : salaAlternativa
    AlternativaSala --> EstadoValidacao : disponibilidadeAlternativa
    AlternativaSala --> ResultadoValidacao : resultadoDaAlternativa
```

[Inventário histórico da Fase 1](evidencias/fase-1f/inventario.txt) ·
[Integração docente e inventário da Fase 2](integracao_dados.md) ·
[Modelo de versões](modelo_versoes_horarios.md) ·
[Regras e qualidade](modelo_regras_e_qualidade.md) ·
[Pedidos, estados e BPMN](modelo_pedidos_alteracao.md)
