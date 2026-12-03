# Fase 4F.1 — Configuração e preparação de avaliações persistentes

A fase 4E foi validada no Fuseki real: 14 testes novos e 34 anteriores aprovados; 590 violações R05, 4 043 indeterminações, 20 131 conformes e 1 255 não aplicáveis. R08 e R09 ficam indeterminadas nas 26 019 aulas históricas; a demonstração sintética confirma um par R08 em violação e uma aula R09 fora da mancha. A base continua com 636 365 triplos. A bateria integral foi posteriormente concluída na 4G (243 testes).

## Contrato de revisão

`knowledge/configuracoes/demonstracao-r02-180.json` e `demonstracao-r02-240.json` são políticas demonstrativas, não normativos institucionais. O objeto contém `regras` (mapa de códigos ativos para `obrigatoria` ou `preferencial`), `limite_duracao` (inteiro positivo), `equivalencias` (mapa R05) e `mancha` (política R09 ou null). Regras omitidas estão inativas. R05 ativa exige seleção explícita do catálogo no momento da avaliação; R09 sem mancha permanece indeterminada. Equivalências são validadas contra o catálogo selecionado. Uma mancha de outra versão é recusada na preparação da execução. Nenhuma regra adicional é inventada.

`registar` cria um ficheiro `revisao-NNNNNN.json` com SHA-256 canónico e referência ao hash anterior. `listar` valida todas as revisões e a sequência. Um registo idêntico ao último é recusado; uma configuração diferente cria uma revisão nova, conservando as anteriores. A implementação assume um escritor local único e um histórico por instalação. Não é uma assinatura digital, não protege contra quem reescreve todo o histórico e não resolve concorrência entre instalações. A 4F.2 deverá recusar bifurcações/incompatibilidades de revisões já publicadas. Não editar nem apagar a cadeia para corrigir valores: registar uma revisão posterior.

## Avaliação RDF local

`avaliar` lê uma projeção da versão, através de uma SELECT no Fuseki ou do OWL local. O motor avalia as regras ativas. O RDF produzido utiliza as classes e propriedades da fase 1D: `ConfiguracaoRegra`, `ConfiguracaoAvaliacao`, `RevisaoDadosReferencia`, `ExecucaoAvaliacao`, `ResultadoValidacao`, `Violacao` e `ViolacaoCapacidade`. Cada revisão de política cria revisões explícitas das nove regras, mesmo das inativas, e liga-as à revisão anterior. Apenas as ativas são usadas na execução. A natureza atribuída às inativas é estrutural, não uma decisão de viabilidade. Os pesos unitários provisórios dos critérios já existentes satisfazem o contrato estrutural de `ConfiguracaoAvaliacao`; não se calculam métricas ou classificações globais. A definição de pesos definitivos e a comparabilidade de qualidade pertencem à fase 7.

Cada resultado tem um âmbito identificado por hash das aulas e evidências, e um IRI próprio da execução; os vários blocos de uma aula em turmas distintas conservam a identidade. A justificação, o estado, a evidência JSON e a relação às aulas são guardados no RDF. Cada violação tem um IRI próprio e ligações às aulas afetadas, à regra e ao resultado; não se altera a violação de capacidade histórica da importação. Os números observados de R01 e R02 são guardados quando disponíveis (estudantes ou segundos). A validação utiliza o modelo conceptual e a projeção da mesma leitura, sem reconsultar dados mutáveis. `ambitoElegivelCompleto` descreve as representações incluídas, não a ausência de lacunas. A revisão de referência identifica a versão, o hash da projeção e o catálogo selecionado quando aplicável. O manifesto regista ainda a data de execução e hashes do motor, produtor e modelo.

O pacote local, por defeito em `tmp/4f/execucoes/<id>/`, contém `projecao.nt`, `revisoes.json`, `avaliacao.nt`, `catalogo.csv` quando aplicável e `manifesto.json`. O manifesto é escrito por último. `verificar` confere a cadeia, inventário e hashes; `--reexecutar` recalcula e compara o RDF e o resumo, com a data original, usando o código e o modelo atuais. A releitura preserva os termos literais sem normalização lexical; a comparação usa as linhas N-Triples ordenadas do delta, que não contém nós anónimos. Não sobrescreve uma execução existente. Uma escrita interrompida pode deixar uma pasta parcial sem manifesto; não a publicar, inspecionar e usar novo identificador. Os pacotes e histórico locais não são backup nem prova criptográfica de autenticidade; ficam fora do Git. O hash da projeção depende dos termos RDF recebidos (incluindo representação lexical), não afirma identidade binária entre motores. Nós anónimos na projeção são recusados para evitar identidade instável.

Nenhuma escrita HTTP é efetuada. O RDF de avaliação é um delta, não uma ontologia autónoma; as referências às aulas e o vocabulário são resolvidos através da projeção e do modelo. A 4F.2 deverá estabelecer o armazenamento em grafos nomeados, o controlo de conflitos e a consulta de histórico, sem misturar dados de avaliação com o grafo padrão. A proteção local contra sobrescrita não é ainda uma garantia transacional no servidor.

## Reprodução (PowerShell, a partir da raiz)

```powershell
python scripts\avaliacoes_versionadas.py registar knowledge\configuracoes\demonstracao-r02-180.json
python scripts\avaliacoes_versionadas.py registar knowledge\configuracoes\demonstracao-r02-240.json
python scripts\avaliacoes_versionadas.py listar
$v = "https://example.org/ads/iscte#versaohorario-csv-iscte-2022-2023-s1-original"
python scripts\avaliacoes_versionadas.py avaliar --fuseki --versao $v --revisao 1 --id r02-180
python scripts\avaliacoes_versionadas.py avaliar --fuseki --versao $v --revisao 2 --id r02-240
python scripts\avaliacoes_versionadas.py verificar tmp\4f\execucoes\r02-180 --reexecutar
python scripts\avaliacoes_versionadas.py verificar tmp\4f\execucoes\r02-240 --reexecutar
python -m unittest discover -s tests -p test_avaliacoes_versionadas.py -v
python scripts\importar_fuseki.py --verificar
```

Começar com histórico novo; em caso de reexecução, listar as revisões já existentes e não duplicar os registos. Usar identificadores distintos para novas execuções. Manter as duas avaliações para a etapa seguinte. Espera-se 1 228 blocos em violação com 180 minutos e 875 com 240, ambos com 59 resultados indeterminados. Os testes unitários usam cenários isolados e uma projeção remota simulada. A validação local da execução real com Fuseki foi confirmada (ver 4F.2).

Os dois pacotes do primeiro semestre ocupam cerca de 400 MiB no total; reservar espaço adicional para execução/reexecução. A reexecução integral é mais exigente em memória e CPU do que a simples verificação dos hashes. Não incluir `tmp/` no Git.

Validação em análise: 12 testes novos e 48 testes anteriores do motor (34 das etapas 4A–4D e 14 da 4E) passaram. A exportação integral das duas revisões no primeiro semestre (25 849 aulas; 1 228 e 875 violações; zero diagnósticos) passou antes da última melhoria da releitura lexical e do manifesto. A primeira tentativa de reexecução integral foi interrompida para reduzir consumo de memória; não foi registada como aprovada. Na versão final, ambas as revisões do segundo semestre (33 aulas, 14 e zero violações) foram exportadas e reexecutadas com sucesso. A reexecução integral da primeira revisão do primeiro semestre e a comunicação com o Fuseki real foram confirmadas localmente; a publicação das duas avaliações exige reexecução.

## Fase 4F.2 — Publicação e consulta das avaliações

A validação local de 4F.1 confirmou as duas revisões, 434 993 e 433 087 triplos de avaliação, os hashes dos pacotes, zero diagnósticos e a reexecução integral da primeira revisão do primeiro semestre. Os 12 testes passaram. Os dados de referência ficaram intactos (636 365 triplos no grafo padrão). A segunda avaliação foi verificada por hashes; a publicação também exige a sua reexecução.

`publicar_avaliacoes_fuseki.py` mantém um grafo nomeado por execução (`urn:ads:4f:publicacao:dados:<uuid>`) e um registo de publicação separado (`urn:ads:4f:publicacao:registo`). O registo contém o manifesto, a impressão digital do delta, a referência ao grafo e as revisões canónicas, ligadas pela cadeia SHA-256. A projeção e os catálogos permanecem no pacote local, que deve ser preservado e copiado em segurança. Não há migração do grafo padrão nem alteração ao produtor 4F.1. As revisões repetidas, idênticas, são partilhadas no registo; bifurcações são recusadas. Pode publicar-se uma execução de revisão anterior, desde que compatível com a cadeia existente.

O fluxo de publicação valida e reexecuta o pacote, confirma a projeção da mesma versão no Fuseki, recusa a duplicação da execução e cadeias incompatíveis, reserva um IRI aleatório, usa POST Graph Store Protocol para carregar apenas `avaliacao.nt`, relê por GET N-Triples e compara todos os triplos por impressão digital independente da ordem. A impressão digital usa os termos RDF, tratando literal simples como xsd:string e normalizando valores dos tipos numéricos inteiros/decimal, booleanos e dateTime (mesmo datatype); não afirma igualdade lexical ou binária do RDF remoto. Não suporta nós anónimos no delta. Uma única operação SPARQL INSERT/WHERE condicionada regista a publicação e as revisões, com verificações de identidade e ausência de revisão conflitante dentro da operação. O grafo carregado só é considerado publicado pelos serviços depois deste registo. O processo não é uma única transação HTTP; uma interrupção pode deixar um grafo não registado. Não há PUT, DROP, CLEAR ou reenvio automático. `diagnosticar` lista grafos publicados, ausentes e não registados; se houver divergência, conservar os pacotes e investigar, sem apagar ou repetir cegamente. O script recusa novas publicações enquanto existirem grafos órfãos no seu namespace. Um operador local único é pressuposto para o fluxo completo; o INSERT condicionado protege de colisões de registo mas não é controlo de acesso, bloqueio da versão durante toda a avaliação ou garantia perante escritores externos. Não executar alterações concorrentes nem expor endpoints de atualização. O grafo não registado pode ser visível por SPARQL direto; a visibilidade de publicação é uma convenção dos serviços. As contagens de referência do grafo padrão são verificadas antes/depois da publicação e na verificação. A igualdade integral dos grafos publicados é testada separadamente; não se afirma que só as contagens do grafo padrão provem igualdade de todos os seus triplos.

### Validação local (PowerShell)

Com o Fuseki a correr, publicar uma execução de cada vez (o replay e a releitura são exigentes, e o POST usa o delta completo em memória):

```powershell
python scripts\publicar_avaliacoes_fuseki.py diagnosticar
python scripts\publicar_avaliacoes_fuseki.py publicar tmp\4f\execucoes\r02-180
python scripts\publicar_avaliacoes_fuseki.py publicar tmp\4f\execucoes\r02-240
python scripts\publicar_avaliacoes_fuseki.py listar
python scripts\publicar_avaliacoes_fuseki.py resultados 'https://example.org/ads/iscte#4f-execucao-r02-180'
python scripts\publicar_avaliacoes_fuseki.py resultados 'https://example.org/ads/iscte#4f-execucao-r02-240'
python scripts\publicar_avaliacoes_fuseki.py violacoes 'https://example.org/ads/iscte#4f-execucao-r02-180' --limite 3
```

As contagens SPARQL dos resultados devem reproduzir 1 228 e 875 violações. Os detalhes incluem evidência e identificadores das aulas. Reiniciar o Fuseki mantendo o mesmo TDB2, sem reimportar. Em seguida:

```powershell
python scripts\publicar_avaliacoes_fuseki.py verificar tmp\4f\execucoes\r02-180
python scripts\publicar_avaliacoes_fuseki.py verificar tmp\4f\execucoes\r02-240
python scripts\publicar_avaliacoes_fuseki.py diagnosticar
python -m unittest discover -s tests -p test_publicar_avaliacoes_fuseki.py -v
python -m unittest discover -s tests -p test_avaliacoes_versionadas.py -v
python scripts\importar_fuseki.py --verificar
```

`verificar` compara todos os triplos do grafo publicado com o pacote local, e `resultados` calcula contagens SPARQL diretamente no grafo registado. `listar` apresenta o resumo do manifesto, não recalcula o resultado. O ensaio de referência 3D exige dataset sem grafos nomeados e não deve ser repetido neste dataset já populado com avaliações. As duas avaliações permanecem no TDB2; não eliminar a pasta TDB2 nem os pacotes locais.

No ambiente de análise foram aprovados 13 testes novos (Dataset RDFLib e transporte simulado) e 12 anteriores. As impressões digitais foram calculadas sobre as duas exportações integrais locais da análise 4F.1 (434 993 e 433 087 triplos). Não houve teste HTTP com Jena real neste ambiente; a comparação dos termos remotos e persistência após reinício foram confirmadas localmente na 4F.2. A persistência de políticas não avaliadas, autorização de utilizadores, concorrência de negócio e métricas de qualidade não são concluídas por esta etapa.

## Validação local da Fase 4F.2

O ensaio fornecido confirmou as duas publicações no Fuseki real: 434 993 e 433 087 triplos de avaliação; 1 228 e 875 violações R02. As duas verificações do conteúdo RDF foram equivalentes após o procedimento de reinício indicado, com impressões digitais iguais às da publicação. O registo apresenta duas revisões, zero grafos em falta e zero não registados. Os 13 novos testes e os 12 de regressão passaram. O grafo padrão conserva as contagens de referência (636 365 triplos). Ver [registo local](evidencias/fase-4f2/execucao-local.txt). A autorização e a concorrência de negócio permanecem em aberto.

## Encerramento 4G

A auditoria conjunta e a regressão integral de 243 testes passaram. O diagnóstico final confirmou duas revisões e dois grafos publicados, sem faltas ou órfãos. Não se repetiu a publicação. O grafo padrão mantém as contagens de referência. Ver [execução local](evidencias/fase-4g/execucao-local.txt). Os hashes não substituem controlo de acesso; não expor o Fuseki nem eliminar os pacotes locais.
