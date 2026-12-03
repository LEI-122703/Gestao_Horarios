# Base de dados RDF — Fases 3A–3D

## Instalação local

Referência da Fase 2: commit `96f4d7e` (154 testes aprovados). Apache Jena Fuseki 6.3.0 com Java 21, TDB2, porta 3030, dataset `/ads`, acesso limitado à interface local. Instalação, arranque e carregamento HTTP real confirmados pelo registo do operador.

Distribuição: https://jena.apache.org/download/ . Extrair o ZIP para `$env:USERPROFILE\Tools` e verificar o SHA-512 publicado pelo Apache. Não é necessário alterar a instalação Java do Protégé. Numa janela PowerShell dedicada:

```powershell
cd "$env:USERPROFILE\Tools\apache-jena-fuseki-6.3.0"
New-Item -ItemType Directory -Force "$env:USERPROFILE\Tools\ADS-Fuseki\tdb2"
New-Item -ItemType Directory -Force "$env:USERPROFILE\Tools\ADS-Fuseki\run"
$env:FUSEKI_BASE = "$env:USERPROFILE\Tools\ADS-Fuseki\run"
.\fuseki-server.bat --localhost --port=3030 --tdb2 --update "--loc=$env:USERPROFILE\Tools\ADS-Fuseki\tdb2" /ads
```

Manter o servidor em execução. Não expor a porta à rede: ainda não há autenticação. O armazenamento e a área de execução ficam fora do Git. Não aceder aos mesmos ficheiros TDB2 simultaneamente por outro processo Java.

## Carregamento inicial

Na raiz do projeto, com o ambiente virtual ativo, caso seja preciso regenerar o snapshot:

```powershell
python scripts\gerar_ontologia.py --docentes data\scraped\docentes_uc_parcial.csv
```

Depois:

```powershell
python scripts\importar_fuseki.py
python scripts\importar_fuseki.py --verificar
python -m unittest discover -s tests -p test_importar_fuseki.py -v
```

O importador usa a biblioteca padrão Python para HTTP e RDFLib (dependência existente) para pré-validar a exportação. Verifica que não há triplos no grafo padrão nem em grafos nomeados, lê o RDF/XML e compara as contagens locais com a referência. Envia um único POST ao Graph Store Protocol (`/ads/data?default`) e consulta os totais por SPARQL (`/ads/query`). Não utiliza operações de substituição ou eliminação. O SHA-256 apresentado identifica o ficheiro efetivamente enviado, não um hash semântico do grafo. Não há retentativas automáticas de escrita.

A opção `--verificar` é exclusivamente de leitura. Se já existirem dados, a importação é recusada; não esvaziar nem recarregar automaticamente. Em caso de erro ou timeout após envio, verificar os dados antes de decidir o passo seguinte. A pré-verificação de vazio não constitui um bloqueio transacional entre pedidos HTTP: usar um único operador, sem escritas concorrentes durante a carga inicial. O servidor só é acedido por `127.0.0.1`, sem proxies ou redirecionamentos.

| Indicador | Referência |
|---|---:|
| Triplos | 636365 |
| Aulas | 26019 |
| Ocorrências | 26019 |
| Professores | 467 |
| Atividades docentes | 2421 |
| Horários | 3 |
| Versões | 3 |
| Violações de capacidade | 3341 |

## Validações e limites

Os cinco testes unitários usam substitutos do servidor HTTP: testam recusa de carga em grafo não vazio, recusa de snapshot divergente, envio correto e deteção de contagens divergentes. A pré-validação foi executada também sobre uma exportação completa da Fase 2. A execução HTTP real devolveu 200 e os totais de referência. A preservação após reinício, comparação integral das consultas RDFLib/Jena, tipos `xsd:date`/`xsd:time`, operações SPARQL Update e garantias transacionais serão verificadas nas etapas seguintes. Contagens iguais não demonstram por si só isomorfismo do grafo nem equivalência de todos os resultados. Não confundir armazenamento RDF com classificação OWL/SWRL.

Referências técnicas: https://jena.apache.org/documentation/fuseki2/fuseki-config-endpoint.html e https://jena.apache.org/documentation/tdb2/index.html .

## Cliente de acesso — Fase 3C

`cliente_fuseki.py` centraliza SELECT e ASK via POST, preservando IRIs, literais tipados, língua e campos opcionais ausentes através de resultados RDFLib. Usa `127.0.0.1:3030/ads`, sem proxies, redirecionamentos ou retentativas automáticas. As respostas JSON inválidas e falhas HTTP são comunicadas ao chamador. A opção `allow_update=True` permite a chamada interna explícita ao endpoint de atualização; não é uma autorização de utilizador, nem garante atomicidade entre pedidos. Nunca expor métodos de SPARQL livre a utilizadores; usar consultas versionadas e parâmetros validados. Não há interface de atualização nesta fase.

```powershell
python scripts\consultar_dados.py docentes --fuseki --limite 5
python scripts\consultar_dados.py aulas_por_versao --fuseki --versao "https://example.org/ads/iscte#versaohorario-csv-iscte-2022-2023-s1-original" --limite 5
python scripts\verificar_consultas_fuseki.py
python -m unittest discover -s tests -p test_cliente_fuseki.py -v
```

Sem `--fuseki`, permanece o modo RDFLib local. `--ontologia` e `--fuseki` são mutuamente exclusivos. Os parâmetros remotos das nove consultas de confiança são termos RDF validados, serializados numa cláusula VALUES dentro do WHERE externo. A existência da versão é verificada por ASK antes das consultas semestrais. Não há fallback silencioso para o ficheiro OWL se o servidor falhar. O verificador consulta as nove operações, as três versões e os filtros de estado, confrontando contagens com as referências da Fase 2; não escreve nem demonstra igualdade integral de resultados. Após atualizações legítimas, estes totais históricos poderão deixar de coincidir.

Seis testes do cliente passaram no ambiente de desenvolvimento, com transporte simulado e execução RDFLib de cenários pequenos. A comunicação real desta camada aguarda execução local. A interface de atualização, concorrência, reinício, comparação integral dos resultados e testes temporais ficam para a Fase 3D ou serviços posteriores conforme o âmbito. Os tipos temporais são preservados na descodificação JSON, mas isso não confirma por si só a semântica de comparação no Jena. Não foram alterados os dados, a ontologia nem as consultas SPARQL existentes.

## Fase 3C — execução local confirmada

O operador confirmou as nove consultas e filtros no Fuseki real e os seis testes do cliente (0,564 s). Ver [registo local](evidencias/fase-3c/execucao-local.txt). As contagens de referência coincidem; a equivalência integral ainda está em validação.

## Fase 3D — ensaio de escrita, reinício e comparação

Executar exclusivamente sobre o snapshot inicial e com um único operador, sem escritas concorrentes. Manter `ontology/horarios.owl` da carga original (a proveniência binária depende dos bytes dos CSV usados). O script usa um grafo nomeado único `urn:ads:teste:fase-3d:<token>` e não escreve no grafo padrão. O token fica em `tmp/fase-3d-token.txt`, ignorado pelo Git. Não apagar o token, o armazenamento TDB2 nem repetir a preparação se houver uma falha.

```powershell
python scripts\validar_persistencia_fuseki.py --preparar
```

Insere quatro triplos sintéticos, altera o estado de inicial para atualizado e verifica a tipagem e os valores. A seguir, parar o Fuseki com Ctrl+C na sua janela, verificar a falha de leitura com `python scripts\importar_fuseki.py --verificar` no terminal do projeto e reiniciar o servidor com os mesmos argumentos e diretórios da secção de instalação. Confirmar:

```powershell
python scripts\validar_persistencia_fuseki.py --confirmar
python -m unittest discover -s tests -v
```

O script confirma a presença do marcador atualizado, compara os resultados integrais das seis consultas de docentes e das três consultas de horários em cada um dos três âmbitos (15 conjuntos). Compara multiconjuntos de linhas, incluindo tipos, valores e campos não ligados, independentemente da ordenação; normaliza literais simples/xsd:string e formas lexicais dos mesmos tipos temporais e inteiros. Não compara identificadores de nós anónimos entre motores. Confirma as contagens e filtros de referência, elimina exclusivamente os quatro triplos sintéticos e verifica a ausência de dados em grafos nomeados e os totais do grafo padrão. A ausência de grafos nomeados com dados não implica a inexistência de estruturas vazias internas. Não usa DROP ALL, CLEAR ALL ou substituição do grafo padrão. Se houver divergência, mantém o token e não tenta corrigir/repetir escritas automaticamente; uma falha durante ou depois de uma escrita pode exigir inspeção manual.

A comparação direta de `xsd:time` pode não ser suportada por todos os motores. No RDFLib 7.5.0, BIND sobre a ordenação de horas devolveu variável não ligada; a comparação com `xsd:dateTime` construído a partir de data/hora sem fuso funcionou. O ensaio regista os resultados diretos, distingue não ligado de falso e exige a comparação portável correta. A conversão é limitada ao formato sem fuso utilizado neste cenário; não é uma política genérica para datas de outros fusos. A limitação OWL 2 DL continua distinta da validade RDF. Referência Jena: https://jena.apache.org/documentation/javadoc/arq/org.apache.jena.arq/org/apache/jena/sparql/expr/nodevalue/XSDFuncOp.html .

Cinco novos testes unitários passaram com RDFLib e mocks (isolamento, ciclo de escrita/limpeza, recusa de estado preexistente, divergências, preservação do token após falha, equivalência tipada). O reinício real, a equivalência das consultas entre motores e a regressão integral aguardam validação local. Esta validação não prova isomorfismo integral do grafo nem garantias transacionais de múltiplas operações HTTP, autorização, backup/restauro perante perda de disco ou concorrência dos serviços de negócio. Não expor a base de dados à rede.

## Encerramento da Fase 3D — execução local

Resultados comunicados pelo operador e revistos a partir do log de execução
([evidência](evidencias/fase-3d/execucao-local.txt)):

- INSERT e UPDATE confirmados no grafo nomeado isolado, com quatro triplos.
- Com o servidor parado deliberadamente, a verificação de leitura devolveu
  WinError 10061, tal como esperado.
- Após reiniciar com o mesmo armazenamento TDB2, o marcador atualizado e os
  totais de referência foram recuperados sem nova importação.
- As nove consultas produziram 15 conjuntos equivalentes entre RDFLib e Fuseki,
  contando os três âmbitos das consultas de horários.
- No Fuseki, a comparação direta devolveu `date=true; time=true; inversa=false`.
  Nos testes RDFLib, `date=true; time=None; inversa=None`; a comparação
  portável por `xsd:dateTime` passou nos dois ambientes.
- O grafo de teste foi limpo e o grafo padrão voltou a apresentar os 636 365
  triplos, com todos os totais da tabela de referência.
- Regressão integral: 170 testes aprovados em 223,611 s.
- `git diff HEAD -- data/ ontology/` sem saída; `git diff --check` apresentou
  apenas avisos de finais de linha LF/CRLF.

Os avisos de IRI inválido e indisponibilidade foram deliberados. Os avisos
`DeprecationWarning` relativos às APIs RDFLib e `ResourceWarning` associado
a HTTPError 503 durante os testes ficam registados como manutenção, sem
falhas de teste. O último não prova uma fuga de recursos no servidor real.

**Conclusão:** infraestrutura RDF persistente validada para a carga inicial,
consulta e escrita isolada. Os testes não demonstram isomorfismo integral
do grafo, recuperação após perda de disco ou atomicidade de vários pedidos
HTTP. As garantias de autorização, imutabilidade, concorrência e publicação
transacional dos serviços continuam pendentes. Não expor o Fuseki à rede.
