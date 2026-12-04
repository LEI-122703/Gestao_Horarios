# UML da aplicação de gestão de horários

As vistas usam o vocabulário OWL para o domínio e os nomes dos serviços
efetivos para as interações. Os diagramas de casos de utilização e de
componentes usam Mermaid com as convenções dessas vistas. As fontes
editáveis estão nos blocos deste documento. Para cardinalidades e
inversas completas, consulte o [inventário da ontologia](evidencias/fase-1f/inventario.txt).

## Casos de utilização e perfis

O responsável de horários tem as permissões académicas comuns e as de
gestão. O administrador pode acumular um perfil académico explicitamente.
O autor apenas edita ou submete o seu próprio rascunho. Para pedidos,
a autorização depende também do estado e, quando aplicável, da autoria.

```mermaid
flowchart LR
    U["Utilizador"] --> C(["Consultar horários e violações"])
    U --> E(["Criar, editar e submeter proposta própria"])
    U --> Q(["Comparar propostas avaliadas"])
    U --> P(["Submeter e acompanhar pedido de sala"])
    G["Responsável de horários"] -. permissões académicas comuns .-> U
    G --> R(["Configurar regras e políticas, avaliar e publicar"])
    G --> D(["Analisar, decidir e aplicar pedido"])
    G --> T(["Atribuir docentes a rascunho"])
    A["Administrador"] --> M(["Gerir contas e perfis"])
```

## Classes de domínio

`Aula` é a representação numa versão. `OcorrenciaAula` identifica a
ocorrência permanente. A auditoria, a comparação e o pedido usam essa
identidade para seguir a ocorrência sem perder a referência à versão.

```mermaid
classDiagram
    direction TB
    Horario --> Semestre : referenteASemestre
    VersaoHorario --> Horario : versaoDe
    VersaoHorario --> VersaoHorario : derivaDeVersao
    VersaoHorario --> Pessoa : criadaPor
    Aula --> VersaoHorario : pertenceAVersao
    Aula --> OcorrenciaAula : representaOcorrencia
    Aula --> Sala : ocorreEm
    Aula --> Turno : temTurno
    Turno --> UnidadeCurricular : eDeUnidade
    ConfiguracaoRegra --> Regra : configuracaoDaRegra
    ExecucaoAvaliacao --> ConfiguracaoRegra : usaConfiguracaoRegra
    ExecucaoAvaliacao --> VersaoHorario : execucaoDaVersao
    ResultadoValidacao --> ExecucaoAvaliacao : resultadoDaExecucao
    ResultadoValidacao --> Violacao : registaViolacao
    AvaliacaoQualidade --> ExecucaoAvaliacao : avaliacaoDaExecucao
    PedidoMudancaSala --> OcorrenciaAula : ocorrenciaDoPedido
    PedidoMudancaSala --> VersaoHorario : versaoResultante
    EventoPedido --> PedidoMudancaSala : eventoDoPedido
    AnalisePedido --> PedidoMudancaSala : analiseDoPedido
    AlternativaSala --> AnalisePedido : alternativaDaAnalise
    AlternativaSala --> Sala : salaAlternativa
```

## Componentes

```mermaid
flowchart LR
    CSV["CSV 2022/2023"] --> I["Importação RDFLib"]
    OWL["modelo.owl · Protégé"] --> I
    I --> E["horarios.owl · exportação"]
    E --> L["Inicializador operacional"]
    L --> F["Fuseki 3031 · TDB2 operacional"]
    N["Navegador"] <-->|HTTP local| W["Flask / Jinja2"]
    W --> S["Serviços autorizados"]
    W --> DB["SQLite · contas, sessões, fila e relatórios"]
    DB --> J["Trabalhador independente"]
    J --> S
    S --> M["Motor de regras e avaliação"]
    S <-->|SPARQL / Graph Store| F
    S --> P["Pacotes de avaliação e revisões locais"]
    S -->|SELECT e ASK| H["Fuseki 3030 · histórico em leitura"]
```

## Sequência — Edição e avaliação de uma variante

```mermaid
sequenceDiagram
    actor U as Autor
    actor R as Responsável
    participant W as Interface
    participant S as Serviços
    participant T as Trabalhador
    participant F as Fuseki 3031
    U->>W: Abrir aula de rascunho e guardar com ETag
    W->>S: Verificar autor, estado e revisão
    S->>F: Aplicar edição condicionada e registar evento
    U->>W: Submeter a variante
    W->>T: Enfileirar submissão
    T->>S: Confirmar conteúdo e congelar proposta
    S->>F: Guardar transição para proposta
    R->>W: Selecionar proposta e revisão das regras
    W->>T: Enfileirar avaliação
    T->>S: Verificar proveniência e conteúdo publicado
    alt Existe avaliação equivalente verificada
        S-->>W: Referência para a publicação existente
    else É necessária nova avaliação
        S->>F: Ler projeção, avaliar e publicar grafo de resultados
        S-->>W: Referência confirmada para a avaliação
    end
```

## Sequência — Comparação da qualidade de propostas

```mermaid
sequenceDiagram
    actor U as Utilizador
    participant W as Interface
    participant T as Trabalhador
    participant Q as Serviço de qualidade
    participant F as Fuseki 3031
    participant D as SQLite
    U->>W: Selecionar avaliações publicadas e política
    W->>T: Enfileirar pedido de comparação
    T->>Q: Verificar âmbito, referências e parâmetros
    Q->>F: Consultar registo e verificar avaliações
    Q->>Q: Aplicar pesos, cobertura e regras de comparabilidade
    Q->>D: Persistir relatório, incluindo eventual recusa
    W-->>U: Mostrar cobertura, classificação e viabilidade
```

## Sequência — Pedido de mudança de sala

```mermaid
sequenceDiagram
    actor U as Solicitante
    actor R as Responsável
    participant W as Interface e fila
    participant S as Serviços
    participant F as Fuseki 3031
    U->>W: Submeter pedido para aula em versão em vigor
    W->>S: Autorizar e criar pedido pendente
    S->>F: Registar pedido e evento
    R->>W: Solicitar análise
    W->>S: Analisar disponibilidade, capacidade e adequação
    S->>F: Guardar análise e alternativas
    alt Rejeição fundamentada
        R->>W: Rejeitar pedido
        W->>S: Registar rejeição
        S->>F: Guardar evento
    else Aprovação de alternativa favorável
        R->>W: Aprovar sala com fundamento
        W->>S: Registar aprovação
        S->>F: Guardar decisão e evento
        R->>W: Pedir aplicação explicitamente
        W->>S: Revalidar pedido, base em vigor e sala
        alt Escrita confirmada
            S->>F: Criar versão em vigor, arquivar anterior e registar evento
        else Conflito ou confirmação em falta
            S-->>W: Comunicar conflito ou tarefa incerta
        end
    end
```

O [BPMN editável](processo_mudanca_sala.bpmn) apresenta ainda
o cancelamento permitido ao autor enquanto o pedido está pendente.
Veja a [arquitetura](arquitetura_final.md) e a [matriz](matriz_rastreabilidade.csv).
