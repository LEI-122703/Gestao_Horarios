# Manual de utilização

Abra a aplicação no endereço indicado no [manual de instalação](arquitetura/arranque_operacional.md).
Confirme o ambiente e o âmbito na barra superior. Em demonstração, use
uma cópia operacional `s2` do ano letivo de 2022/2023.

## Utilizador

### Consultar e editar horários — R2

1. Em **Horários**, selecione o horário e a versão. Alterne entre **Semana**
   e **Lista**. Use pesquisa, turma, datas ou **Mais filtros** para
   restringir os resultados. A vista semanal pede filtros adicionais
   em semanas densas e assinala o limite da janela.
2. Em **Ver aula**, consulte horários, sala, capacidade, requisitos e
   docentes atribuídos. **Consultar violações desta aula** mostra as
   avaliações publicadas da mesma versão e as evidências disponíveis.
3. Em **Variantes**, escolha a versão original do semestre e crie
   uma proposta. A tarefa conduz ao rascunho. Abra uma aula do seu
   rascunho e guarde os novos valores. Para alterar a hora, indique
   início e fim conjuntamente. Perante conflito, consulte os dados
   atuais antes de decidir sobre uma nova edição.
4. Em **Variantes**, abra o rascunho e use **Submeter proposta**. A
   proposta submetida fica disponível para avaliação pelo responsável.

![Edição de uma aula em rascunho](arquitetura/evidencias/fase-11/capturas/edicao.png)

### Comparar propostas — R5

1. Em **Comparação**, a comparação estrutural mostra diferenças
   entre duas versões compatíveis por ocorrência permanente.
2. Para comparar a qualidade, selecione **duas a dez** avaliações
   publicadas e a revisão da política. Use a pesquisa quando precisar
   de localizar uma proposta pelo nome.
3. Abra o relatório persistido a partir da tarefa. **Cobertura comum**
   identifica a população comparável. Os **pesos** indicam a
   contribuição relativa dos critérios selecionados. A
   **classificação** ordena as propostas pelos resultados reportados.
   A **viabilidade** indica a situação das restrições avaliadas.
4. Consulte os motivos se a política recusar a comparação. Um resultado
   parcial deve ser interpretado com a cobertura e as exclusões
   indicadas. A comparação não torna uma proposta vigente.

![Relatório de qualidade do cenário s2](arquitetura/evidencias/fase-11/capturas/qualidade.png)

### Submeter e acompanhar um pedido — R7

1. Na aula da versão em vigor, abra **Pedir mudança de sala**.
   Indique o motivo e, quando souber, a sala pretendida.
2. Em **Pedidos de sala**, acompanhe os seus pedidos. A timeline
   mostra estado, decisões e fundamentação. O autor pode cancelar
   um pedido que ainda esteja pendente.
3. Quando o estado for **Aplicado**, abra a ligação para a versão
   resultante. O histórico conserva a versão de origem.

## Responsável de horários

Além das ações académicas comuns, o responsável pode atribuir docentes
explicitamente a aulas em rascunho, configurar regras e políticas,
publicar avaliações, colocar propostas em vigor e gerir os pedidos.

### Regras, avaliações e violações

1. Em **Regras e violações**, selecione as regras e a natureza das
   restrições aplicáveis e indique os parâmetros. Registe a revisão.
2. Escolha uma versão elegível e a revisão de regras. Selecione
   **Publicar avaliação**. Consulte o resultado em **Tarefas**.
3. Na avaliação publicada, use os filtros de regra para abrir as
   evidências. As unidades podem ser ocorrências, blocos ou pares.
4. Em **Comparação**, configure pesos, modo e cobertura mínima
   antes de pedir a comparação da qualidade.

- **Conforme** — A verificação aplicável foi satisfeita.
- **Violação** — A evidência confirma o incumprimento da regra.
- **Indeterminado** — A informação disponível não permite concluir.
- **Não aplicável** — A regra não se aplica à unidade verificada.

![Avaliação e violações](arquitetura/evidencias/fase-11/capturas/violacoes.png)

### Decidir e aplicar pedidos

1. Em **Variantes**, publique uma proposta para a tornar **Em vigor**
   no horário respetivo, considerando os efeitos apresentados.
2. Abra o pedido pendente e selecione **Analisar alternativas**.
   Consulte separadamente disponibilidade, capacidade e adequação.
   A evidência indica os valores e os motivos da análise.
3. Em análise, aprove uma alternativa favorável ou registe uma
   rejeição fundamentada. Uma aprovação prepara a decisão.
4. Use **Aplicar decisão** para solicitar a revalidação da versão
   em vigor e da sala. Se a operação for confirmada, abre-se uma
   nova versão em vigor e a anterior é arquivada. Perante conflito
   ou incerteza, consulte o estado da tarefa e o histórico.

![Pedido aplicado e histórico](arquitetura/evidencias/fase-11/capturas/pedido-aplicado.png)

## Administrador

Em **Gestão de contas**, crie contas, escolha perfis e, quando necessário,
altere perfis, ative ou desative uma conta ou reponha a palavra-passe.
A aplicação protege a última conta administrativa ativa. As alterações
de perfil, estado ou palavra-passe podem revogar sessões e exigir novo
login. A função administrativa, por si só, apenas autoriza gestão de contas.

## Estados e tarefas

- **Versões** — A versão original importada mantém-se arquivada.
  Um **Rascunho** é editável sob autorização. Uma **Proposta** está
  submetida. A versão **Em vigor** é a referência do horário operacional.
  O estado **Arquivada** conserva versões anteriores. Uma alteração
  resultante de pedido é um tipo de versão.
- **Avaliações** — Uma revisão de regras pode estar registada antes da
  primeira publicação. Uma avaliação publicada conserva a sua revisão,
  referência e evidências. Os quatro estados acima são dos resultados
  por regra.
- **Pedidos** — Pendente, Em análise, Aprovado, Rejeitado, Cancelado ou
  Aplicado. O histórico mostra transições e motivos.
- **Tarefas** — Pendente, Em execução, Concluída, Falhou ou Resultado
  não confirmado. Uma tarefa concluída encaminha para o recurso,
  quando disponível. Registe a incerteza e siga a
  [recuperação operacional](arquitetura/arranque_operacional.md#encerramento-reinício-e-recuperação).

As capturas mostram contas sintéticas e operação numa cópia de dados
históricos. Consulte o [guião da demonstração](guiao_demonstracao.md)
para uma sessão curta com os três perfis.
