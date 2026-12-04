# Campanha de auditoria ADS

A campanha da Fase 10 valida os requisitos 2, 5 e 7 e a integridade histórica.
O PowerShell 5.1 chama o Python da pasta `.venv`. O preflight verifica a
branch `goncalo`, a referência inicial `e99cf14`, as referências remotas locais,
a `main`, o inventário dos 528 testes da base e os novos testes. Confirma a
instalação existente de Java, Fuseki 6.3.0 e Chromium, as dependências Python
e pelo menos 15 GiB livres. O modo integral repete o preflight antes das etapas.

O Fuseki de 3030 tem de corresponder ao armazenamento
`%USERPROFILE%\Tools\ADS-Fuseki\tdb2` e ao endpoint `/ads`. Um servidor
histórico já em execução pode ser reutilizado para leitura. Se estiver
desligado, a campanha abre o armazenamento com o serviço de leitura.
A porta 3031 tem de estar livre. O preflight identifica um listener
preexistente pelo PID e termina com erro se a porta estiver ocupada. O
operador pode parar a instância identificada pelos seus próprios meios,
preservando o armazenamento.

O Chromium é lançado através do Playwright, utilizando a instalação
disponível no Python ou a infraestrutura local da Fase 9. Quando esta se
encontra noutro diretório, defina `ADS_FASE10_PLAYWRIGHT` com o diretório que
contém a pasta `playwright`. A variável habitual `PLAYWRIGHT_BROWSERS_PATH`
pode indicar a instalação local do navegador. `ADS_FASE10_JAVA` permite
selecionar o executável Java quando há várias instalações. Prepare estes
componentes antes da campanha. O preflight abre uma página local de teste.

## Utilização

Execute o launcher da raiz do projeto. Use `-Preflight` para verificar a
preparação e `-Ensaio` para exercitar apenas o orquestrador numa porta
livre. O ensaio abre dois TDB2 independentes, provoca uma saída controlada
com código 7, verifica o bloqueio da etapa dependente, reabre um TDB2 para
confirmar persistência e produz um ZIP de teste. A execução sem parâmetros
é a campanha integral. Tanto o preflight como a campanha usam código de
saída diferente de zero quando uma condição obrigatória falha.

O operador pode fechar o Codex após iniciar a campanha no terminal.
Mantenha o terminal e o computador ligados, com alimentação e sem
suspensão automática durante a janela de execução.

## Execução e recuperação

A campanha executa as etapas pesadas em sequência. A comparação s1, o
pedido s1 e os cenários web s2 e s1 usam diretórios TDB2 separados. A prova
do pedido reabre o próprio TDB2 em leitura e verifica o pedido aplicado,
os quatro eventos e o pacote publicado. As contas de auditoria são
sintéticas. Os cenários operacionais usam a cópia histórica, e as edições
deliberadas servem para testar mecanismos e critérios.

Cada etapa guarda estado, duração e código de saída quando lança um processo.
Uma falha de integridade impede etapas dependentes. Um ensaio de escrita
interrompido conserva o dataset, os logs e os artefactos para inspeção.
A integridade final verifica os ficheiros protegidos e o Git, além da
referência RDF sempre que esta responder.

Na aplicação, as escritas imediatas registam a intenção no SQLite antes
de invocar o serviço. O bloqueio do sistema operativo protege a operação
e a recuperação. Após interrupção, consulte os dados e o histórico antes
de marcar a tarefa como reconciliada através da CLI da interface. A ação
de reconciliação regista a decisão do operador e conserva a tarefa e o
seu estado de incerteza. O recurso, a aula e a impressão da pré-condição,
quando disponíveis, constam dos detalhes técnicos da tarefa. Uma publicação candidata à reutilização é
comparada com a projeção, o catálogo, a configuração e as versões do
avaliador e do modelo. O conteúdo do grafo publicado também é verificado.

## Evidências e entrega

Cada execução tem uma pasta em `tmp/fase-10/`. O manifesto, o inventário,
os logs, o relatório Markdown e JSON e as capturas indicam exatamente o
que correu e o que ficou por confirmar. A regressão integral é executada
uma vez. O stderr contém os avisos e as durações dos 30 testes mais lentos.
As medições registam tempos locais e picos dos processos observados.

A saída integral cria `../ADS_Fase_10_Resultados.zip` e verifica o CRC e
o conteúdo de cada membro. O manifesto aponta para os TDB2 e artefactos
RDF preservados na pasta local. O ZIP inclui os resultados e o código
alterado, com exclusão de chaves, contas SQLite, pacotes RDF e TDB2. O
launcher recusa sobrescrever um ZIP de resultados existente. O arquivo
de ensaio fica dentro da própria pasta do ensaio.

As contagens de R02 distinguem blocos de duração de aulas que não puderam
ser agrupadas. Os resultados de conflitos podem ter unidades diferentes.
A ausência de atribuições confirmadas ou de uma mancha horária
documentada mantém as respetivas verificações indeterminadas. A
viabilidade e a classificação de uma variante são resultados distintos.
A disponibilidade de sala tem por referência os dados registados.


## Encerramento

A campanha integral de 4 de dezembro de 2026 aprovou as 11 etapas e os 540 testes. Consulte [os resultados e limites da revisão](evidencias/fase-10/execucao-local.md). O preflight está intencionalmente vinculado ao commit de partida `e99cf14`; após o commit de encerramento deixa de aceitar HEAD. A regressão normal pode ser executada separadamente com unittest. Os valores de memória por processo não são uma medição agregada do consumo da campanha.
