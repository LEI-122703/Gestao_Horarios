# Instalação e arranque do ambiente operacional

Este procedimento destina-se a Windows e a uma cópia nova do projeto. Inicie
os comandos Python na raiz do repositório, onde estão `requirements.txt` e
`ontology/modelo.owl`. O ambiente operacional usa apenas o Fuseki da porta
3031. O Fuseki histórico da porta 3030 é opcional para a utilização normal.

## Pré-requisitos

- Python 3.14 e PowerShell. Use o executável Python instalado no seu computador.
- JDK e Apache Jena Fuseki 6.3.0 já instalados. A instalação limpa foi
  verificada com Java 21. Confirme com `java -version`.
- Um navegador atual para aceder a `127.0.0.1`. Playwright/Chromium são
  opcionais para automatizar testes. Protégé é útil para inspecionar
  `ontology/modelo.owl` e dispensável no arranque da aplicação.
- Git para clonar o repositório, quando tiver acesso, ou uma cópia entregue
  e extraída. Reserve espaço local para o OWL gerado, o TDB2 e as avaliações.

## Primeira instalação

### 1. Preparar o Python e a exportação

```powershell
python -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar o ambiente Python.' }
$adsPython = '.\.venv\Scripts\python.exe'
& $adsPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar dependências.' }
& $adsPython -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependências inconsistentes.' }
& $adsPython -m scripts.gerar_ontologia --docentes data/scraped/docentes_uc_parcial.csv
if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar a ontologia populada.' }
& $adsPython -m scripts.validar_integridade_docentes
if ($LASTEXITCODE -ne 0) { throw 'Falha na verificação dos dados docentes.' }
```

`ontology/horarios.owl` é uma saída local ignorada pelo Git. Inclua sempre
`--docentes` nesta geração para reproduzir o conjunto integrado. O comando
lê os três CSV versionados e o modelo conceptual. Atualiza a exportação e
relatórios derivados em `reports/`. A referência tem 26 019 aulas e ocorrências, 467
docentes e 2 421 atividades docentes. Este procedimento utiliza a recolha
fornecida no repositório.

### 2. Iniciar o servidor Fuseki

Num **terminal próprio**, ajuste os caminhos de exemplo. Use uma pasta nova
para a primeira instalação ou a mesma pasta para retomar o dataset. A
porta 3031 deve estar livre antes de iniciar outro servidor. Se encontrar
um listener, identifique o respetivo proprietário e resolva o conflito
antes de continuar.

```powershell
$adsFuseki = 'C:\Tools\apache-jena-fuseki-6.3.0'
$adsJdk = 'C:\Tools\jdk-21'
$adsStore = 'C:\Dados\ADS-Operacional'
$adsDataset = 'ads-operacional'
$adsJar = Join-Path $adsFuseki 'fuseki-server.jar'
$adsJava = Join-Path $adsJdk 'bin\java.exe'
if (!(Test-Path -LiteralPath $adsJar -PathType Leaf)) { throw 'Indique o JAR do Fuseki.' }
if (!(Test-Path -LiteralPath $adsJava -PathType Leaf)) { throw 'Indique o executável Java.' }
if (Get-NetTCPConnection -LocalPort 3031 -State Listen -ErrorAction SilentlyContinue) {
    throw 'A porta 3031 já tem um servidor ativo.'
}
$adsTdb = (New-Item -ItemType Directory -Force (Join-Path $adsStore 'tdb2')).FullName
$env:FUSEKI_BASE = (New-Item -ItemType Directory -Force (Join-Path $adsStore 'run')).FullName
& $adsJava -Xmx2g -jar $adsJar --localhost --port=3031 --tdb2 --update "--loc=$adsTdb" "/$adsDataset"
if ($LASTEXITCODE -ne 0) { throw 'O Fuseki terminou com erro.' }
```

Confirme o arranque pelo log do Fuseki. Num segundo terminal pode executar
`Invoke-RestMethod 'http://127.0.0.1:3031/$/ping'`. Use `ads-operacional` ou
`ads-operacional-<sufixo>` com letras minúsculas e algarismos no sufixo.
Configure um armazenamento distinto para cada ensaio que queira preservar.

### 3. Inicializar e criar o administrador

Na raiz do projeto, **uma única vez por dataset vazio**:

```powershell
$adsPython = '.\.venv\Scripts\python.exe'
$adsDataset = 'ads-operacional'
& $adsPython -m web --operacional $adsDataset --inicializar s2
if ($LASTEXITCODE -ne 0) { throw 'Inicialização não concluída.' }
& $adsPython -m web --operacional $adsDataset --bootstrap admin_local
if ($LASTEXITCODE -ne 0) { throw 'Bootstrap não concluído.' }
```

O âmbito `s2` carrega 33 aulas e serve para a demonstração rápida. `s1`
carrega 25 849 aulas para validação à escala. `completo` carrega 26 019
aulas dos três âmbitos, incluindo as 137 de semestre indeterminado.
O inicializador valida identidade e contagens, recusa um dataset ocupado
e regista a proveniência. As avaliações publicadas historicamente e os
estados de trabalho de outros ambientes ficam fora da nova instalação.
O bootstrap pede localmente a palavra-passe e a respetiva confirmação.

## Arranque normal

Com o Fuseki pronto, abra dois terminais na raiz do projeto. Use o mesmo
nome de dataset no Fuseki, no trabalhador e na interface.

```powershell
# Terminal 1
.\.venv\Scripts\python.exe -m web --operacional ads-operacional --worker

# Terminal 2
.\.venv\Scripts\python.exe -m web --operacional ads-operacional --port 8001
```

Abra [o ambiente operacional](http://127.0.0.1:8001). Entre com o
administrador criado no bootstrap e, em **Gestão de contas**, crie dois
utilizadores académicos e um responsável de horários para o
[guião de demonstração](guiao_demonstracao.md). As contas podem combinar
perfis quando isso corresponde à autorização pretendida. Utilize contextos
de navegador separados para apresentar vários perfis em simultâneo.

O arranque `python -m web`, sem `--operacional`, é o modo opcional de
consulta histórica em [localhost:8000](http://127.0.0.1:8000). Requer o seu
próprio serviço Fuseki em 3030, dataset `/ads` e contas locais.

### Restaurar o estado histórico

Restaure o estado a partir do arquivo local. Use
`instance/historico/avaliacoes/configuracoes/` para as revisões,
`instance/historico/avaliacoes/execucoes/` para os pacotes e
`instance/historico/politicas/` para as políticas de qualidade.
Estes dados locais são ignorados pelo Git. Cada ambiente operacional
mantém o seu próprio estado em `instance/operacional/<dataset>/`.

Ao usar os comandos de linha de comandos da referência, indique as
localizações explícitas. Para gerar um novo pacote local com
`scripts.avaliacoes_versionadas avaliar`, passe também
`--saida instance/historico/avaliacoes/execucoes`.

```powershell
.\.venv\Scripts\python.exe -m scripts.avaliacoes_versionadas --historico instance/historico/avaliacoes/configuracoes listar
.\.venv\Scripts\python.exe -m scripts.politicas_qualidade --raiz instance/historico/politicas listar
.\.venv\Scripts\python.exe -m scripts.publicar_avaliacoes_fuseki verificar instance/historico/avaliacoes/execucoes/r02-180
```

A verificação do último comando consulta o registo e o grafo já
publicados. Use [validação e reprodução](validacao.md) para os
procedimentos de auditoria.

## Encerramento, reinício e recuperação

1. Termine a atividade no navegador e confirme o estado das tarefas.
2. Use **Ctrl+C** nos terminais da interface, do trabalhador e, por fim, do
   Fuseki que iniciou. Ao regressar, inicie o mesmo armazenamento TDB2 e os
   mesmos processos, com o mesmo nome do dataset.
3. Reutilize a pasta `instance/operacional/<dataset>/` correspondente.
   Ela guarda contas, sessões, chave, tarefas, ficheiros de políticas e
   pacotes de avaliação. Restrinja o acesso a essa pasta e ao TDB2.

Uma escrita interrompida pode ficar em **Resultado não confirmado** e
suspender novas mutações académicas. Consulte a aula ou o pedido, a
pré-condição, o histórico e os registos de publicação e preparação.
Inspecione o estado efetivo antes de reconciliar. Quando o estado estiver
confirmado, o operador pode registar a reconciliação:

```powershell
.\.venv\Scripts\python.exe -m web --operacional ads-operacional --confirmar-reconciliacao ID_DA_TAREFA
```

O ID está nos detalhes técnicos da tarefa. A reconciliação conserva
o registo e a operação original. Falhas de disco e restauro integral
de infraestrutura ficam fora da recuperação demonstrada.
