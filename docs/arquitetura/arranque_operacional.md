# Arranque local do ambiente operacional

O Fuseki histórico continua em `127.0.0.1:3030/ads`; a interface abre
nesse ambiente por omissão e apenas consulta. O modo operacional usa um
dataset TDB2 persistente independente em `127.0.0.1:3031`, com um nome
`ads-operacional` ou `ads-operacional-<sufixo>`.

## Servidor Fuseki operacional

Numa janela PowerShell própria, com o JDK compatível com o Fuseki e a
distribuição local já instalados, defina uma pasta de armazenamento
**nova** para a primeira inicialização. O exemplo usa a instalação
documentada na [Fase 3](base_dados_rdf.md). Em reinícios, use a mesma
pasta para retomar o dataset. Se a porta 3031 já servir outra instância,
crie nela um dataset TDB2 com o nome novo, sem substituir os existentes,
ou use uma instância própria quando a porta estiver livre.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $installation = "$env:USERPROFILE\Tools\apache-jena-fuseki-6.3.0"
    $store = "$env:USERPROFILE\Tools\ADS-Fuseki-Operacional"
    $env:FUSEKI_BASE = (New-Item -ItemType Directory -Force "$store\run").FullName
    Set-Location -LiteralPath $installation
    .\fuseki-server.bat --localhost --port=3031 --tdb2 --update "--loc=$store\tdb2" /ads-operacional
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao iniciar o Fuseki operacional.' }
}

```

## Terminal do PyCharm

Na raiz do projeto, inicialize cada dataset vazio uma única vez. A
fonte é a exportação local `ontology/horarios.owl` com os dados
integrados de 2022/2023. Use `--inicializar completo` para carregar
as 26 019 aulas e ocorrências dos três âmbitos, `--inicializar s1`
para as 25 849 aulas do primeiro semestre ou `--inicializar s2`
para as 33 do segundo. O alias `--inicializar-s2` mantém-se.

O inicializador verifica as contagens, a correspondência entre aulas
e ocorrências e as relações com os horários e versões originais.
Preserva os catálogos e recusa um dataset ocupado, incluindo
datasets com apenas grafos nomeados. O marcador regista o âmbito
e a proveniência local. Os marcadores legados do segundo semestre
continuam reconhecidos. Os pacotes de avaliações, as revisões e
os estados operacionais da base histórica não são importados.

```powershell
& {
    function Invoke-AdsPython {
        & .\.venv\Scripts\python.exe @args
        if ($LASTEXITCODE -ne 0) { throw "Falhou o comando Python: $args" }
    }

    Invoke-AdsPython -m pip install -r requirements.txt
    # Execute só na primeira instalação de um dataset vazio:
    # Invoke-AdsPython -m web --operacional ads-operacional --inicializar completo
    # Invoke-AdsPython -m web --operacional ads-operacional --bootstrap admin_local
    foreach ($suite in 'test_aperfeicoamento_web.py','test_interface_operacional.py','test_interface_web.py','test_servicos_consulta.py','test_servicos_pedidos.py','test_decisao_pedidos.py') {
        Invoke-AdsPython -m unittest discover -s tests -p $suite -v
    }
    Invoke-AdsPython -m web --operacional ads-operacional --port 8001
}

```

Em outra janela PowerShell, na mesma raiz, execute uma instância do
trabalhador com `.\.venv\Scripts\python.exe -m web --operacional ads-operacional --worker`.
Use o mesmo nome de dataset no inicializador, no bootstrap, no servidor
web e no trabalhador. Abra `http://127.0.0.1:8001`. O administrador
cria as contas académicas na página de administração. O modo histórico
continua acessível por `python -m web`, na porta 8000, com as suas contas.

As contas, a chave, as sessões, as tarefas, as políticas e os pacotes
operacionais ficam em `instance/operacional/<dataset>/`, fora do Git.
Proteja essa pasta e o diretório TDB2 com ACL locais. Uma tarefa
interrompida durante a execução passa a **Resultado não confirmado** no
reinício do trabalhador. Uma escrita incerta suspende novas mutações
académicas no dataset. Consulte o recurso, os estados e o histórico,
e siga o procedimento de recuperação dos serviços para inspecionar
grafos de preparação ou pacotes pendentes. Só depois de confirmar
o estado real, o operador pode registar a reconciliação com
`python -m web --operacional ads-operacional --confirmar-reconciliacao ID_DA_TAREFA`.
O identificador consta dos detalhes técnicos da tarefa. A operação
anterior permanece registada com o estado original e nunca é repetida
por este comando.
