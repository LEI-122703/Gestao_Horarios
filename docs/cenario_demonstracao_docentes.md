# Demonstração — atribuição simulada de docentes e mancha horária

**Todos os pares docente–aula desta demonstração são simulados.** Os docentes e UCs
existem no catálogo histórico, mas as atribuições aos turnos e os conflitos não
são afirmações sobre a atividade real de qualquer pessoa.

## Metodologia e resultados locais

A leitura do OWL integrado (636 365 triplos) considera apenas atividades docentes
com correspondência `Confirmada`, ano 2022/2023, semestre igual ao do horário,
indicação de coordenação `Não` e referências unívocas. Por prudência, exclui também
as atividades assinaladas como coordenação, mesmo que o docente possa lecionar.
A distribuição por turno usa a seed 20261209 e minimiza sobreposições incompatíveis
com uma heurística gulosa; não garante ótimo global. Cada turno elegível recebe o
mesmo docente nas ocorrências com data e intervalo válidos. A versão A acrescenta
um conflito deliberado, reversível na versão B. Nenhum horário original é editado.

| Âmbito | Aulas | Atribuíveis | Sem atribuição | Turnos elegíveis |
|---|---:|---:|---:|---:|
| s1 | 25 849 | 8 955 | 16 894 | 527 |
| s2 | 33 | 0 | 33 | 0 |

A cobertura de atribuições em s1 é 34,64%. A variante de demonstração deve usar s1;
s2 continua útil para as operações rápidas do guião original.

Resultado do motor existente numa simulação em memória (não constitui publicação
RDF ou confirmação de dados operacionais):

| Resultado | A — Com conflitos | B — Após correções |
|---|---:|---:|
| R08 — pares em violação | 13 | 12 |
| R08 — aulas distintas em violação | 23 | 21 |
| R08 — resultados indeterminados (pares ou aulas) | 25 122 | 25 124 |
| R08 — resultados conformes | 0 | 0 |
| R09 — aulas conformes | 24 727 | 24 727 |
| R09 — aulas em violação | 1 122 | 1 122 |
| R09 — aulas indeterminadas | 0 | 0 |

A R08 conserva a cobertura incompleta e os possíveis casos de sessões partilhadas
com intervalos idênticos como indeterminados. Os 12 pares em violação residuais
na variante B são conflitos da distribuição simulada de base; a variante B não é
um horário sem problemas. A R09 utiliza uma política **não institucional**, das
08:00 às 22:00 em todos os dias ISO. Não se alteram horas nem salas para este ensaio.

## Planeamento sem escritas

Na raiz do repositório, com o ambiente virtual ativo:

```powershell
python -m scripts.criar_cenario_demonstracao --semestre 1
python -m scripts.criar_cenario_demonstracao --semestre 2
```

A execução lê o OWL local e imprime o relatório JSON, incluindo identificadores
das ocorrências a corrigir, evidência de conflitos e os resultados calculados.
Não requer Fuseki. Para verificar os dados do ambiente operacional, iniciar apenas
o Fuseki existente e executar (ajustar o nome ao dataset realmente em uso):

```powershell
python -m scripts.criar_cenario_demonstracao --dataset ads-operacional --semestre 1
```

A leitura remota utiliza consultas simples por predicado, sem junções SPARQL ou UNION,
com filtragem local pelo identificador da versão. O progresso é apresentado em stderr.
As consultas podem transferir relações de outras versões antes da filtragem;
não são realizadas escritas nem alterados os limites de comunicação.

O planeamento remoto não escreve. É necessário que o dataset inclua s1 e possua
origem reconhecida. Se a cobertura diferir da local, investigar antes de aplicar.

## Aplicação autorizada

Parar Flask e trabalhador, manter apenas o Fuseki e confirmar o nome do dataset.
Recomenda-se uma cópia operacional isolada; se for utilizada a cópia já existente,
fazer previamente uma cópia de segurança do TDB2 com o servidor parado e da pasta
`instance/operacional/<dataset>/`. Nunca inicializar sobre um dataset ocupado.
Seguir `docs/instalacao.md` para uma nova cópia operacional s1, se necessário.

Apenas após validar o planeamento remoto, executar o comando abaixo, substituindo
`gestor` pelo nome de uma conta **existente** com perfil responsável de horários.
O script pede a palavra-passe de forma interativa e não a guarda no repositório.

```powershell
python -m scripts.criar_cenario_demonstracao --dataset ads-operacional --semestre 1 --aplicar --confirmar-dataset ads-operacional --utilizador gestor --configurar --rascunho-extra
```

O comando cria A, B e, opcionalmente, C (rascunho para edição ao vivo). Omitir
`--rascunho-extra` para criar somente A e B. Todas começam em rascunho e têm uma
identificação demonstrativa explícita. A criação usa `Variantes.criar` com uma
opção interna não exposta por HTTP: valida os candidatos, conserva a identidade
permanente de cada ocorrência, usa a escrita condicionada e os grafos de preparação
existentes e regista a impressão digital das atribuições simuladas no evento de
criação. Não há colocação automática em vigor, nem alterações a variantes existentes.
A opção `--configurar` acrescenta revisões de regras pelo serviço autenticado.
São registadas uma revisão comum R01/R07/R08 e duas revisões específicas R08/R09,
uma para A e outra para B. O terminal indica os números e IRIs efetivos.

Não repetir automaticamente em caso de falha ou escrita incerta. As criações e
revisões são operações separadas; uma falha posterior pode deixar as anteriores
confirmadas. O script recusa a duplicação dos nomes demonstrativos. Consultar a
interface e os registos, e seguir a recuperação documentada para grafos de preparação.
Não apagar grafos de preparação ou dados por tentativa e erro.

## Demonstração na interface

1. Iniciar Flask e trabalhador para o mesmo dataset. Entrar com o responsável que
   criou as variantes. Em Variantes, localizar os títulos `DEMONSTRAÇÃO — Docentes
   simulados — A — Com conflitos`, `B — Após correções` e, se criado, `C — Edição ao vivo`.
2. Submeter A e B como propostas; manter C em rascunho. Não colocar nenhuma em vigor.
3. Em Regras, avaliar A e B com a revisão comum R01/R07/R08. Preparar as publicações
   antecipadamente: cada variante contém 25 849 ocorrências e a operação pode ser demorada.
4. Avaliar A e B separadamente com a respetiva revisão R08/R09. A mancha está vinculada
   ao IRI de uma única versão, pelo que a revisão R09 de A não serve para B. Não avaliar
   a versão original com essas revisões. Selecionar explicitamente a revisão pretendida.
5. Consultar as violações R08 e R09. O caso deliberado encontrado no OWL local é da UC
   **Classes Sociais e Estratificação**, turnos **L6102TP01** e **L6102TP05**, em
   14/09/2022, com intervalos 16:00–17:30 e 16:30–18:00. A simulação A atribui o mesmo
   docente às duas aulas; a variante B altera o docente do turno L6102TP01 (24 ocorrências).
   Usar os IRIs do relatório para localizar a aula. Confirmar a seleção pela UC, turno e data.
   O exemplo é fictício quanto à atribuição de docentes, apesar de utilizar aulas e pessoas reais.
6. Abrir C (rascunho), localizar a aula de L6102TP01 da data acima, usar **Docentes
   atribuídos** e escolher o docente alternativo indicado em `introducao.docente_corrigido`
   do relatório. O formulário edita uma ocorrência, não todas as 24. B já contém a correção
   consistente ao turno inteiro. Para avaliar C, seria necessário submetê-la primeiro.
7. Em Comparação, comparar estruturalmente A e B: as duas variantes têm a mesma população;
   a atribuição docente muda em 24 ocorrências. Comparar as avaliações publicadas de A/B
   com a revisão comum, usando uma política de qualidade existente compatível com R01
   (por exemplo, a política de sobrelotação por interseção do guião). A R08 é regra de
   viabilidade e não um critério ponderado. Não prometer melhoria da pontuação: a capacidade
   é igual em A e B; o resultado de viabilidade e as evidências de conflito é que diferem.
   Não comparar publicações R09 com revisões diferentes como se fossem equivalentes.
8. Regressar ao guião s2 para o requisito 7, se os casos já preparados estiverem nesse âmbito.

## Testes

```powershell
python -m unittest tests.test_cenario_demonstracao_docentes tests.test_servicos_variantes tests.test_adequacao_docentes_mancha -v
```

A validação local de referência inclui os novos testes de elegibilidade, exclusão de
correspondências ambíguas, determinismo, cobertura parcial, leitura equivalente local/remota
simulada, criação autenticada, preservação dos originais e prevenção de duplicação.
A integração real com Jena Fuseki, a submissão, as publicações e a interface gráfica
precisam de verificação no ambiente Windows; não se presume que tenham sido executadas.
