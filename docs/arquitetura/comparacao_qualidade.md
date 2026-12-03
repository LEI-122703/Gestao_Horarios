# Fase 7A — Contrato de qualidade e comparabilidade

Base: `d7e8a566a837ab67dc1fca0d1e083c7174ffb2b7`. Requisito 5, de acordo com
[âmbito e critérios de aceitação](../requisitos/ambito.md), e catálogo
[conceptual da Fase 1D](modelo_regras_e_qualidade.md). Esta fase concretiza
as métricas, sem persistir classificações ou alterar a ontologia.

## Critérios e unidades

Os oito códigos de `CriterioQualidade` existentes são mantidos. Todos
minimizam percentagens de ocorrências em incumprimento.

| Código | Origem | Unidade original do motor |
|---|---|---|
| `aulas-sobrelotadas` | R01 | aula |
| `aulas-excesso-duracao` | R02 | bloco contextual/turma ou aula não agrupável |
| `aulas-conflito-sala` | R03 | par candidato ou aula sem par |
| `aulas-conflito-turma` | R04 | par candidato ou aula sem par |
| `aulas-salas-inadequadas` | R05 | aula |
| `aulas-conflito-turno` | R06 | par candidato ou aula sem par |
| `aulas-sem-sala` | autónomo | aula |
| `aulas-fora-mancha` | R09 | aula |

R07 (validade temporal) e R08 (conflitos docentes) são apresentados
separadamente como diagnósticos de viabilidade, usando a mesma unidade de
agregação. Não constituem novos critérios ponderados nesta fase. As
restrições obrigatórias, incluindo outras regras classificadas como tal
na revisão concreta, são tratadas separadamente da qualidade; os estados
observados não implicam certificação institucional de viabilidade.

## Agregação por ocorrência

Cada execução deve identificar uma única representação por ocorrência
permanente. A associação aula/ocorrência dos resultados tem de coincidir
com a projeção da mesma versão. O agregador recebe resultados do motor
já validados; não verifica autenticidade ou integridade de pacotes RDF
publicados. A leitura e validação desses pacotes será integrada em 7B.

Para cada regra e ocorrência, a prioridade é Violação > Indeterminado >
Conforme. Não aplicável é exclusivo; mistura com outro estado é rejeitada.
A ausência de resultados é `Sem resultado`, distinta de indeterminação
explícita. Não conta como conformidade. A precedência de uma violação
confirmada não apaga as evidências originais nem a indicação de atribuições
incompletas de R08; os resultados brutos permanecem disponíveis na execução.
As contagens de resultados e de violações registadas são separadas das
contagens de ocorrências. Uma aula em três pares em violação conta uma
vez na métrica dessa regra. As métricas de regras distintas não são
somadas como se representassem ocorrências únicas.

Para o critério autónomo de ausência de sala, a projeção atual não contém
um indicador explícito de ausência confirmada: não é legítimo inferi-la
pela falta de uma relação RDF. Dispensa explícita é não aplicável; requisito
conhecido e uma sala tipada e unívoca é conforme; restantes casos são
indeterminados. Não se fabricam violações autónomas. Uma futura fonte
explícita de ausência confirmada exigirá revisão deste contrato.

## Fórmulas

Sejam C, V, I, N e F as contagens disjuntas de ocorrências conformes, em
violação, indeterminadas, não aplicáveis e sem resultado. A população
elegível é E=C+V+I+F e a avaliada A=C+V. A população total é E+N.

- Incumprimento = 100 V/A, indefinido se A=0.
- Cobertura = 100 A/E, indefinida se E=0.
- Pontuação = 100 - incumprimento, indefinida se A=0.

As frações são exatas (`Fraction`); arredondamento apenas na apresentação.
Por exemplo, R01 histórico s1 tem C=20292, V=3338 e I=2219. E=25849,
A=23630, incumprimento=14,13%, cobertura=91,42%, pontuação=85,87.
Isto é um indicador parcial, não a nota global nem prova de viabilidade.

## Contrato de comparação

A primeira política proposta é estrita: para cada critério de peso
positivo, as duas versões devem ter a mesma população de ocorrências,
a mesma população não aplicável e cobertura integral das elegíveis.
Uma métrica sem população elegível ou sem dados não recebe pontuação
fictícia. `diferencas_cobertura` testa apenas estas condições; não é uma
função de classificação completa. Uma percentagem de cobertura igual
não prova que as mesmas ocorrências foram observadas.

Nas fases 7C/7D serão definidas políticas explícitas para comparar
cobertura parcial em interseção comum, com exclusões e cobertura reportadas
para ambas as propostas, sem reponderação unilateral. A eventual comparação
parcial será identificada como tal e não será apresentada como garantia
sobre as ocorrências excluídas. A seleção de critérios e pesos deverá ser
comum, versionada, com pesos não negativos e soma positiva. A fórmula
proposta no modelo conceptual é Q=sum(w*q)/sum(w). Não se atribui Q quando
um critério de peso positivo não é comparável segundo a política escolhida.

A comparação completa deverá exigir mesmo horário/semestre, ocorrências
permanentes, revisão de regras, política de qualidade, mecanismo e dados
externos de referência compatíveis. O hash da projeção integral da Fase 4
inclui a versão e os seus dados; não pode ser exigido igual entre variantes
legitimamente distintas. Em 7B/7D será necessário verificar os dados de
referência partilhados relevantes (por exemplo catálogo de salas e
capacidades) separadamente das alterações legítimas à versão e preservar
os dois hashes integrais. Sem demonstração de equivalência não há ranking.
A decisão de publicação continua manual e independente da pontuação.

## Validação e limites

`python -m unittest discover -s tests -p test_criterios_qualidade.py -v`

Os testes cobrem catálogo real OWL, resultados do motor em fixture,
identidades, deduplicação, precedência, aplicabilidade, falta de dados,
frações e condições de cobertura. Os nove testes do motor R01/R07 foram
reexecutados. Não há dependência do Fuseki nem de ficheiros gerados.
Nenhum módulo anterior, dataset ou ficheiro OWL foi modificado.
A Fase 7B integrará as métricas com execuções verificadas e dados de
referência; 7C pesos e políticas, 7D comparação/classificação, 7E serviços
autenticados, 7F demonstração e regressão final.

## Fase 7B — Indicadores a partir de avaliações verificadas

A função `scripts.indicadores_qualidade.calcular(dest, client=None)` recebe
um diretório local de pacote 4F (dependência interna, não caminho enviado
por um cliente web). Exige `verify_package(..., replay=True)` antes de
consumir os resultados; os hashes de ficheiros, revisão, mecanismo,
modelo, projeção, resumo e delta RDF são verificados pelo contrato 4F.
Lê a projeção histórica, confirma as identidades aula/ocorrência e lê
as evidências RDF do delta, confrontando execução, configuração, estado,
entidades e resumo. Não reavalia contra o horário corrente. Confirma
novamente os hashes do pacote e o manifesto no fim. O operador deve
manter os ficheiros estáveis durante a leitura; o procedimento não é
uma assinatura criptográfica de origem nem uma transação entre disco e Fuseki.

Com `client`, exige correspondência do manifesto e da impressão digital
RDF com a publicação registada, através de `publicar_avaliacoes_fuseki.verify`.
O cliente CLI `LeituraPublicacoes` usa exclusivamente o endpoint original
local `/ads`, com UPDATE desativado e sem método de upload. A confirmação
da publicação é opcional para utilização offline e explicitamente indicada
no resultado; sem ela não se afirma que a execução foi publicada.

Cada resultado `Indicadores` contém metadados de proveniência, ocorrências
permanentes, mapas de estados de todas as métricas calculadas e impressões
digitais por entidade de referência observada. `resumo()` produz apenas
contagens e frações exatas (numerador e denominador, mais percentagem de
apresentação com seis casas). Uma regra inativa é `nao-executada` e os
seus indicadores são nulos; a ausência autónoma de sala deriva sempre da
projeção, segundo o contrato 7A. R07, R08 e todas as regras declaradas
obrigatórias na revisão concreta são apresentadas em viabilidade. Isto
não constitui uma certificação nem uma classificação global.

As impressões de referência são calculadas por IRI referenciado (sala,
turno, turma, docente, UC, curso e características relacionadas), usando
campos RDF relevantes: tipos, rótulos, capacidade, características e
ligações de turno. As representações e os seus intervalos não entram no
hash das referências, permitindo comparar a mesma entidade em versões
com aulas distintas. Referências sem descrição recebem um hash de campos
vazios; são preservados os termos RDF, sem converter valores por aproximação.
O catálogo CSV, quando utilizado, mantém o hash do produtor 4F.
Os hashes inteiros da projeção e os mapas por referência são distintos.
A igualdade do mapa observado não demonstra equivalência de um catálogo
inteiro; se uma proposta usa outra sala, as referências observadas podem
diferir legitimamente. Em 7D será necessário estabelecer a equivalência
relevante para ambos os âmbitos, sem presumir que a ausência de uma
referência numa projeção prova igualdade ou diferença do catálogo.
Os metadados de horário e semestre são os que constam da projeção, incluindo
lacunas. A cadeia de derivação, autor e estado operacional não são inferidos
a partir desta projeção limitada; a sua validação fica para a integração.

### Validação

12 testes de integração novos: reexecução, imutabilidade de ficheiros,
revisões, deduplicação de blocos, regras inativas, resultados indeterminados,
correspondência da publicação, adulterações, transporte de leitura,
referências independentes da representação e integração das nove regras.
35 testes de regressão (12 avaliações versionadas, 10 critérios, 13
publicação). Executados em Python 3.13/RDFLib 7.5.0 com avisos suprimidos
apenas no registo destes testes; não foram alteradas dependências.
Nenhum módulo anterior, dataset ou ontologia foi modificado.

A validação local de leitura dos dois pacotes históricos já publicados
está pendente. Com o Fuseki original em execução, na raiz do projeto:

```powershell
python -m unittest discover -s tests -p test_indicadores_qualidade.py -v
python -m scripts.indicadores_qualidade --pacote tmp/4f/execucoes/r02-180 --fuseki
python -m scripts.indicadores_qualidade --pacote tmp/4f/execucoes/r02-240 --fuseki
```

Resultados históricos esperados (a confirmar): 25849 ocorrências em cada
pacote, 1228 e 875 violações registadas de R02 e 1809 e 1236 ocorrências
em violação, respetivamente. As duas revisões são diferentes e não podem
ser apresentadas como uma comparação de propostas concorrentes. A
reexecução e confirmação dos pacotes grandes podem ser demoradas. Não é
necessário gerar novas avaliações nem escrever no Fuseki. A política de
pesos e de cobertura parcial será desenvolvida em 7C.

### Validação local 7B concluída

Registo recebido do operador: 12 testes aprovados em 7,605 s. Os dois
pacotes 4F foram reexecutados e confirmados no Fuseki, sem escritas.
R02: 25849 ocorrências, 25782 avaliadas e 67 indeterminadas em ambas
as revisões; 1809/1236 ocorrências em violação, 1228/875 violações
registadas. Cobertura comum em contagem de 99,740802%, mas as revisões
são diferentes: não constitui uma comparação de qualidade de propostas.
O critério autónomo de sala tem 1013 ocorrências indeterminadas e 1181
não aplicáveis; não se presume ausência confirmada de sala.

## Fase 7C — Políticas de qualidade e cobertura comum

`scripts/politicas_qualidade.py` define políticas independentes das
revisões 4F. Cada política explicita os oito códigos do catálogo, com
pesos inteiros de 0 a 100, soma positiva. Peso zero desativa apenas a
participação no cálculo ponderado; não desativa regras do motor nem
oculta diagnósticos obrigatórios. Não há reponderação automática de
critérios de peso positivo indisponíveis. O modelo OWL e os pesos
provisórios dos pacotes 4F permanecem intactos.

Dois modos: `estrita` com cobertura mínima de 100%; `intersecao-comum`
com limiar inteiro explícito entre 1% e 100%. Para cada critério de
peso positivo, todas as versões têm de apresentar a mesma população
permanente e a mesma população não aplicável. Métrica não executada,
âmbito incompatível, ausência de elegíveis ou de observações comuns e
cobertura inferior ao limiar impedem a comparação desse critério.
A ausência de resultados é distinta de indeterminação e não é conforme.

Para a população elegível comum E e para cada versão j, A_j contém
as ocorrências conformes ou em violação. Define-se K como a interseção
A_1 ∩ ... ∩ A_n, não uma sequência de comparações aos pares. A cobertura
comum é 100 |K| / |E|. A pontuação comum de j é
100 (|K| - |V_j ∩ K|) / |K|. Não se arredondam frações para aplicar
limiares ou decidir pontuações. Todos os participantes usam exatamente
o mesmo K. A função `cobertura_comum` conserva os conjuntos E, K, E\K,
não aplicáveis e as contagens individuais de violações, conformidades,
indeterminações e ausência de resultado excluídas de K. Não devolve
pontuações de critério quando as guardas falham. O modo parcial não
prova superioridade no universo inteiro e pode excluir violações
confirmadas de uma versão: essas exclusões são visíveis; em 7D devem
ser consideradas nos diagnósticos e na interpretação da classificação.

O registo local usa `revisao-NNNNNN.json`, SHA-256 canónico do conteúdo,
encadeamento ao hash anterior, validação integral, revisão esperada e
criação exclusiva sem sobrescrita. Não há revisões consecutivas iguais.
O contrato pressupõe diretório de confiança e operador local; não é
assinatura, armazenamento inviolável, garantia contra remoção do fim
do histórico, nem transação com Fuseki. Ficheiro incompleto após falha
bloqueia o histórico até diagnóstico manual, sem repetição automática.
As políticas locais ainda não são configuradas por contas autenticadas;
a integração de identidade, persistência de classificações e respetiva
auditoria fica para 7D/7E. Os exemplos são opções demonstrativas, não
políticas oficiais: R01 e R02 têm peso 1, outros critérios peso zero;
o modo parcial usa 90%, sujeito a configuração explícita.

```powershell
python -m unittest discover -s tests -p test_politicas_qualidade.py -v
python -m scripts.politicas_qualidade registar --config knowledge/configuracoes/qualidade-demo-estrita.json --revisao-esperada 0
python -m scripts.politicas_qualidade registar --config knowledge/configuracoes/qualidade-demo-intersecao-comum.json --revisao-esperada 1
python -m scripts.politicas_qualidade listar
```

A raiz por defeito é `tmp/7c/politicas` (ignorada no Git). Para repetir
uma demonstração usar outra raiz local vazia via `--raiz` antes da ação;
não apagar o histórico existente. Nenhum acesso ao Fuseki é necessário.
12 testes novos e 22 de regressão (7A/7B) aprovados em Python 3.13/RDFLib
7.5.0. O módulo não verifica proveniência completa, revisão das regras,
catálogo de referências ou cadeia de derivação, nem calcula ranking
ponderado; essas guardas são necessárias em 7D. Em particular, a mancha
R09 da Fase 4 é associada a uma versão concreta; a sua comparabilidade
entre variantes não pode ser presumida com revisões diferentes.

### Validação local 7C concluída

12 testes aprovados em 0,067 s; as duas políticas foram registadas e
listadas na cadeia esperada. A revisão 2 aponta para o SHA-256 da revisão
1. Ver [evidência](evidencias/fase-7c/execucao-local.txt).

## Fase 7D — Classificação explicável de avaliações publicadas

O módulo `scripts/comparar_qualidade.py` aceita 2 a 10 pacotes locais
4F distintos (limite operacional inicial, configurável no código, não
requisito institucional) e uma revisão do histórico de políticas 7C.
Cada pacote é reexecutado e confirmado contra a publicação, incluindo
a impressão digital do grafo publicado. Não recebe indicadores JSON
fornecidos por clientes. Pacotes adulterados/incompletos produzem erro;
incompatibilidades de comparação produzem relatório sem classificação.

Guardas: versões e execuções distintas, mesma revisão e SHA-256 de
configuração de regras, mesmas regras/naturezas, mecanismo e hashes de
motor/produtor/modelo, mesmo catálogo externo quando utilizado, mesmo
horário e semestre determinados e mesma população permanente. As duas
avaliações históricas de R02 (180/240) são incompatíveis tanto pela revisão
como por representarem o mesmo horário/versão. Não se exige igualdade de
hash da projeção integral entre versões diferentes.

Cada referência observada em mais de uma versão tem de apresentar o
mesmo hash de atributos. Uma sala utilizada apenas numa variante pode
ser legítima: a união das referências observadas é confirmada contra
uma fonte RDF corrente de confiança, verificando o hash integral de
cada projeção atual contra o respetivo pacote. Verifica-se também a
origem original arquivada, o âmbito e as identidades de origem, e o
contrato de imutabilidade/submissão da Fase 6E. A classificação é recusada
se qualquer projeção divergir da avaliação. Não se substituem os dados
históricos pelos atuais: exige-se correspondência. O relatório conserva
os hashes de ambas as projeções, as referências observadas, o autor,
origem e estado da versão na fonte quando confirmado. Não se afirma que
salas não utilizadas foram verificadas, nem que as referências eram
idênticas no instante de todas as avaliações além dos dados capturados.
R05 exige igualdade do catálogo externo; R09 com mancha específica de
uma versão não pode ser executada em duas versões sob a mesma revisão
4F com o contrato atual; não se presume equivalência de políticas R09.

O cálculo usa `cobertura_comum` para todos os critérios de peso positivo,
com denominadores comuns e sem reponderação de critérios em falta.
Q é a média ponderada exata (`Fraction`). A ordem é decrescente de Q;
empates têm a mesma posição (1,1,3) e a ordem de apresentação dentro
do empate é por IRI, não um desempate de qualidade. São apresentados
os indicadores individuais e a cobertura comum, exclusões, hashes das
identidades comuns e identificadores das ocorrências excluídas e das
violações excluídas por versão. Peso zero não elimina diagnósticos.
A classificação parcial limita-se à interseção de ocorrências avaliadas
em cada critério. A viabilidade (R07, R08 e regras obrigatórias ativas)
é separada: violações observadas, informação incompleta ou ausência de
violações observadas nas regras verificadas. Estes estados não são uma
certificação de viabilidade. Uma pontuação de 100 não prova que todos os
requisitos estão satisfeitos. A publicação continua decisão manual.

O relatório JSON pode ser guardado localmente em criação exclusiva e
com SHA-256 canónico, sem alterar os pacotes, o histórico de políticas
ou o RDF. `ler_relatorio` verifica a integridade do ficheiro, não constitui
uma nova reexecução nem assinatura. A comparação exige operador único,
pacotes estáveis e fonte de referência sem escritas concorrentes; a
sequência de consultas não constitui snapshot transacional. A integração
com autenticação, controlo de caminhos e persistência de resultados no
serviço da aplicação fica para 7E. A reexecução de pacotes grandes e
as verificações de origem podem ser demoradas; a escala real fica para
7F. Não se modificaram os módulos anteriores, o motor ou a ontologia.

### Demonstração sintética

`python -m scripts.verificar_comparacao_qualidade` utiliza exclusivamente
`http://127.0.0.1:3031/ads-test-6b`, exigindo dataset vazio. Cria dados
sintéticos de dez ocorrências e duas variantes de autores diferentes.
A tem uma violação R01 e uma R02; B não apresenta violações nesses
critérios; uma ocorrência de ambas fica indeterminada em R01. As duas
avaliações são publicadas sob a mesma revisão de regras. A política
estrita é recusada; a parcial (90%) classifica B em primeiro (100) e A
em segundo (805/9 = 89,444444...). R01: 9/10 comuns; R02: 10/10 comuns.
A classificação não publica nenhuma versão em vigor. É demonstrado o
registo local e a preservação do grafo padrão e do registo de avaliações
durante a comparação. Os ficheiros e contas da demonstração são
exclusivamente temporários. O relatório guardado pela demonstração é
validado antes de remover o diretório temporário. Nenhuma escrita em
`/ads` é efetuada pela demonstração. O operador pode usar o CLI geral
com pacotes existentes, e `--saida` fora dos pacotes e das políticas.

```powershell
python -m unittest discover -s tests -p test_comparar_qualidade.py -v
python -m scripts.verificar_comparacao_qualidade
```

## 7E — Serviços autenticados e histórico de comparações

A fachada `ServicosAutorizados`, importada através do pacote `scripts`,
expõe seis operações. Os caminhos da configuração e dos pacotes são
injeções de confiança do servidor na construção da fachada (nunca são
recebidos em chamadas de utilizadores).

| Método | Permissão | Persistência |
|---|---|---|
| `politicas_qualidade(token, pagina=1, limite=50)` | CONSULTAR | Nenhuma |
| `registar_politica_qualidade(token, config, revisao_esperada=..., anterior_sha256=...)` | CONFIGURAR | Nova revisão e auditoria |
| `indicadores_qualidade(token, execucao)` | CONSULTAR | Nenhuma |
| `comparar_qualidade(token, execucoes, revisao=...)` | CONSULTAR | Relatório e auditoria SQLite |
| `historico_qualidade(token, pagina=1, limite=50)` | CONSULTAR | Nenhuma |
| `relatorio_qualidade(token, ident)` | CONSULTAR | Nenhuma |

Utilizadores e responsáveis podem consultar e guardar comparações.
Só responsáveis podem registar políticas. Um administrador exclusivamente
administrativo não tem acesso a estas operações. A classificação continua
independente da decisão de publicação de versões. O histórico é partilhado
entre perfis com CONSULTAR, não privado por autor. A responsabilidade pela
comparação é obtida da sessão, distinta da autoria das variantes.

O serviço exige os IRI das execuções publicadas, em número de 2 a 10 para
comparar, distintos e com sintaxe validada. Resolve os pacotes segundo a
convenção `tmp/4f/execucoes/<id>` (ou raiz definida no servidor), verifica o
registo Fuseki e a igualdade do manifesto e recusa caminhos simbólicos nos
pacotes e ficheiros principais. Não aceita caminhos, SPARQL, métricas,
identidades de autor ou resultados calculados enviados pelo cliente.
Pacotes publicados sem cópia local são recusados; não se inventam valores.
Todos os cálculos continuam a usar as guardas 7B/7D e a fonte de leitura.

As políticas reutilizam as revisões locais 7C (`tmp/7c/politicas` por omissão),
com confirmação do número e hash da revisão anterior, autorização e
registos de início e conclusão. O histórico prévio criado pelo operador
não é retroativamente atribuído a utilizadores. Não existe transação
entre os ficheiros das políticas e SQLite; uma falha de auditoria após
registo exige consulta do histórico, não repetição automática.

Comparações aceites e recusas por incompatibilidade produzidas por 7D
são guardadas na tabela `qualidade_relatorios` na mesma base SQLite das
contas (por omissão `instance/contas.sqlite3`), com UUID, autor, revisão,
indicador de comparabilidade, JSON canónico e SHA-256. A tabela é criada
na primeira gravação, não em consultas. A sessão e a autorização são
revalidadas dentro da transação de escrita antes da gravação, e o registo
na tabela de auditoria é atómico com o relatório. Erros de validação ou
falha de autenticação não geram um relatório válido. A leitura detalhada
confirma o hash, metadados e o registo de auditoria. A listagem apresenta
metadados paginados; não é uma revalidação integral de todos os relatórios.
O histórico é histórico: a consulta de um relatório guardado não equivale
a uma nova comparação com os dados correntes. SHA-256 deteta divergências,
mas não oferece assinatura contra um administrador da base de dados.

Limitações: `LOCK` protege as operações cooperantes num processo, não
oferece isolamento transacional das consultas RDF nem protege contra
escritores externos. A fase pressupõe ficheiros locais e base SQLite
protegidos, pacotes estáveis e fonte de referência sem alterações
concorrentes. Os CLI anteriores são exclusivos do operador. Os relatórios
podem ser grandes; a comparação continua síncrona no serviço Python e
será necessário um tratamento adequado na interface. Não guardar `tmp/`
ou `instance/` no Git; conservar cópias locais para recuperação.

Demonstração: `python -m scripts.verificar_servicos_qualidade` utiliza
apenas `http://127.0.0.1:3031/ads-test-6b` vazio, prepara as duas propostas
sintéticas 7D, cria contas temporárias independentes para testar as
permissões, regista duas políticas pelo responsável e guarda os dois
relatórios de comparação. Confirma a reabertura da SQLite, as pontuações,
a recusa estrita e a ausência de escritas RDF durante as operações de
qualidade. Os ficheiros e contas da demonstração são temporários.

## 7F — Auditoria histórica e comparação à escala real

O script `python -m scripts.verificar_fase_7 --ambito s1` reutiliza os
transportes fixos da auditoria 6F. O endpoint `/ads` (3030) é apenas lido;
`/ads-test-6b` (3031) deve estar vazio, numa pasta TDB2 independente e sob
controlo exclusivo do operador. Antes e depois, compara-se o conteúdo RDF
original (incluindo isomorfismo dos nós anónimos), o histórico 4F e as
impressões digitais dos dois grafos de avaliação. A cópia isolada contém
apenas o grafo padrão inicial; as publicações 4F permanecem na origem.
Não há DROP, CLEAR ou reimportação do dataset histórico.

Duas contas sintéticas propõem variantes completas da mesma origem. Uma
mudança controlada de sala numa delas utiliza exclusivamente uma sala
existente com capacidade unívoca. Preferencialmente resolve uma violação
R01; na ausência de uma reparação possível, introduz uma violação de teste
na proposta A. Não se trata de uma proposta institucional nem de prova
de adequação ou disponibilidade da sala. As duas variantes são submetidas
sem entrada em vigor, avaliadas sob a mesma revisão R01/R07 e comparadas
através do serviço autenticado de 7E. A política temporária usa apenas R01
(peso 1, outros pesos 0) com interseção comum mínima de 90%; R07 é um
indicador de viabilidade obrigatório, não um critério ponderado. A opção
privilegia o teste de escala de uma métrica com cobertura histórica
conhecida, sem repetir a avaliação de todas as nove regras. A demonstração
7D já testa pesos combinados de R01/R02, e 7B valida R02 histórica.

A reconstrução local dos CSV originais confirma os valores de referência:
s1: 25849 aulas por proposta, 23630 ocorrências avaliáveis R01, 2219
indeterminadas, A 3338 violações e B 3337 após a alteração controlada.
Pontuações previstas: 85,873889 e 85,878121; cobertura comum 91,415529%.
A comparação é parcial e não certifica viabilidade. A opção `--ambito s2`
é uma prova complementar de recusa: 33 aulas por proposta, oito avaliáveis
(24,242424%), 25 indeterminadas; o limiar de 90% impede a classificação.
Não é necessário executar ambos os âmbitos para a prova de escala s1.

O script confirma a preservação das identidades, a alteração de uma só
ocorrência, os resultados da avaliação, a publicação, os autores distintos,
a recusa do administrador isolado, a persistência e reabertura SQLite, a
ausência de tentativas de escrita RDF durante qualidade e a preservação das
avaliações publicadas. O relatório nunca altera o estado das propostas.
Na cópia final s1 esperam-se 77717 representações de 26019 ocorrências
permanentes, cinco versões e zero grafos de preparação residuais. O
resultado é apresentado no terminal; pacotes, relatórios SQLite e contas
são temporários e eliminados no encerramento do script. O dataset de teste
fica na pasta TDB2 independente para eventual diagnóstico. Não repetir
uma execução com escritas sem preparar um novo destino vazio.

Limitações: a demonstração escala duas variantes e uma métrica ponderada,
não dez variantes nem todas as regras combinadas. O teste não garante
isolamento de leitores/escritores externos; pressupõe operador exclusivo.
As operações de avaliação, comparação e submissão continuam síncronas e
pesadas. A Fase 7F só é encerrada após a confirmação no Fuseki real e a
regressão integral. Os dados, ontologia, produtores e serviços anteriores
não foram alterados.

## Encerramento 7F — resultados efetivos (03-12-2026)

A execução do operador no Fuseki TDB2 isolado confirmou duas propostas de
25849 aulas por autores distintos e uma única alteração controlada na B:
63 inscritos, sala AA3.25 (38 lugares) para Grande Auditório (498 lugares).
Trata-se de uma intervenção experimental sobre a capacidade, não de uma
recomendação de sala nem de uma alteração oficial.

| Indicador | A | B |
|---|---:|---:|
| R01 conforme | 20292 | 20293 |
| R01 violação | 3338 | 3337 |
| R01 indeterminado | 2219 | 2219 |
| Pontuação ponderada R01 | 85,873889 | 85,878121 |
| Posição | 2 | 1 |

Cobertura comum: 23630/25849 (91,415529%). Ambas as propostas apresentam
violações observadas; a classificação não certifica viabilidade e não
publica automaticamente horários. Ambas permanecem em estado proposta.
Foram publicadas duas avaliações na cópia, persistido um relatório e
confirmadas zero escritas RDF durante qualidade. SHA-256 do relatório:
`b914f1c9cd13425616d7cd5d4bb867140cf7b431d151b8c7396f2a58f5e6c988`.
A cópia final tinha 1553877 triplos no grafo padrão, 77717 representações
e 26019 ocorrências permanentes. A referência histórica de 636365 triplos
(incluindo 786 com nós anónimos) e as duas publicações 4F foram preservadas;
nenhuma escrita no dataset `/ads`.

| Operação | Tempo (s) |
|---|---:|
| Criação A | 260,510 |
| Submissão A | 328,034 |
| Criação B | 207,716 |
| Submissão B | 284,758 |
| Avaliação A | 399,816 |
| Avaliação B | 412,836 |
| Comparação | 554,786 |
| Restante auditoria (diferença) | 398,667 |
| Total | 2847,123 |

Maior consulta: 19788 bytes; maior atualização: 28304 bytes; maior
preparação N-Triples: 101274390 bytes. A regressão integral terminou com
444/444 testes aprovados em 1431,101 s (69 novos na Fase 7); os sete testes
específicos da auditoria passaram em 33,835 s. O diff de `data/` e
`ontology/` ficou vazio; `git diff --check` apresentou avisos LF/CRLF.
Ver [registo integral da execução](evidencias/fase-7f/execucao-local.txt).

A validação encerra a Fase 7 ao nível de serviços. Continua pendente a
interface web. A prova de escala usa R01/R07 e apenas R01 na classificação;
os restantes critérios e políticas foram testados em cenários menores.
Não se comprovou escala de dez propostas ou de todas as regras combinadas.
As verificações de integridade permanecem obrigatórias. Antes de otimizar,
usar estes tempos como referência e medir os custos por operação; evitar
reexecuções redundantes só quando a equivalência e a atualidade dos dados
forem demonstradas. Não presumir ganhos por paralelização ou por aumentar
heap Java sem medir a memória disponível. A interface deve tratar as
operações pesadas como processamento de duração variável.
