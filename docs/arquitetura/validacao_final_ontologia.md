# Fase 1F — Auditoria e validação final da ontologia

## Base e âmbito

A auditoria partiu da árvore limpa de `goncalo`, em `42fae7f`,
confirmada no GitHub. `main` estava em `9ee75f9`. A bateria inicial
passou os 123 testes antes das correções. O âmbito continua limitado
aos pontos 2, 5 e 7 do projeto. `ontology/modelo.owl` mantém-se como
fonte conceptual e `ontology/horarios.owl` como exportação gerada.

Foram revistos os 86 ficheiros versionados da base, incluindo código,
consultas, calendário, datasets, relatórios, documentação, diagramas e
evidências. Os logs históricos foram mantidos. Os CSV gerados que os
relatórios apontam são recriados pelos comandos do README. A inspeção
do texto versionado não encontrou caminhos pessoais ou referências locais
em falta. A execução limpa é também uma prova de independência da
configuração da IDE. [Inventário e revisão documental](evidencias/fase-1f/)

## Inventário, coerência e complexidade

O modelo final contém 42 classes de domínio, 124 propriedades de objeto,
83 de dados, 123 restrições, 39 pares inversos e 1 739 triplos. Há uma
regra SWRL e uma consulta SQWRL. `rdfs:label`, `rdfs:comment`,
`rdfs:seeAlso` e `owl:deprecated` são anotações relevantes, além da
ativação da SWRL. O inventário inclui hierarquias, domínios,
contradomínios, inversas, disjunções, cardinalidades, enumerações,
indivíduos conceptuais e as características das propriedades.
[Inventário completo](evidencias/fase-1f/inventario.txt)

As 123 restrições compreendem 59 cardinalidades exatas simples, 9
qualificadas, 44 máximas simples, 7 máximas qualificadas, três
existenciais e uma universal. `derivaDeVersao` é irreflexiva.
O modelo evita chaves OWL e propriedades inversamente funcionais para
identidades operacionais. Uma cardinalidade OWL pode igualar dois recursos
na interpretação. Os validadores comparam IRIs e valores explícitos
para detetar duplicação. Os vocabulários enumerados declaram os seus
membros distintos. O contradomínio de `entidadeAvaliada` fica aberto
para avaliações de aulas, salas, grupos ou versões. As ligações por
RDF são verificadas no contexto do resultado.

A inspeção encontrou a referência histórica `regra-aula-sobrelotada`
apenas como alvo de `rdfs:seeAlso`. A regra ativa tem rótulo próprio e
a identidade estável do catálogo é `regra-capacidade-normal`.
Não se justificou alterar essa anotação ou substituir a hierarquia de
papéis. A OWL API não assinalou declaração incompatível, sobreposição
de propriedade de objeto e de dados, ou infração de perfil no modelo
conceptual. O HermiT não identificou classes nomeadas insatisfazíveis
nas seis cópias lógicas classificadas.

A evolução de 20 para 42 classes e de 452 para 1 739 triplos é
proporcional à separação de responsabilidades.

- **Ponto 2.** Aulas, turnos, turmas, UCs, salas, características, dados
  de referência, regras, revisões, resultados e violações sustentam
  consulta, validação e proveniência. A capacidade já funciona. Os
  algoritmos restantes e a persistência transacional pertencem a fases
  operacionais.
- **Ponto 5.** Versão, ocorrência, representação, autoria, execução,
  critério e peso permitem rastrear comparações e conservar o contexto.
  Separar revisão de política de peso por critério evita duplicar o
  catálogo e suporta configurações diferentes. O algoritmo de ordenação
  global está modelado como contrato.
- **Ponto 7.** Pedido especializado, evento, análise e alternativa
  distinguem história, múltiplas verificações e efeito aprovado. Fundir
  análise com pedido perderia as reavaliações. Fundir alternativa com
  sala perderia o contexto e a revisão.
- **Transversais.** `Pessoa`, `Horario`, `VersaoHorario`,
  `OcorrenciaAula`, `RevisaoDadosReferencia` e `ExecucaoAvaliacao`
  ligam os três requisitos. `Aula` conserva também a ligação direta a
  `Horario`, além da ligação via versão. A redundância é verificada e
  preserva consultas existentes. A ligação do pedido à ocorrência tem
  função semelhante durante a revalidação. Numa futura migração, pode
  estudar-se uma vista derivada para essas ligações.
- **Fases futuras.** Tipos de pedido mais gerais, ativação de políticas,
  publicação, revisões históricas e papéis docentes apoiam as operações
  previstas. O texto legado de pedido genérico pode ser descontinuado
  quando os consumidores forem migrados. A especialização de mudança
  de sala já impede valores nos dois campos textuais legados.

## Auditoria das fases 1A–1E

- **1A, OWL e capacidade.** O modelo é autónomo. A auditoria da
  capacidade conserva o propósito, os IRIs, o SPARQL, a regra e a
  consulta. Uma ausência de inferência deixa a condição por determinar.
  [Auditoria inicial](auditoria_ontologia.md)
- **1B e 1B.1, identidade e temporalidade.** Os IRIs de aula e a
  correspondência um para um com as ocorrências foram reconciliados
  integralmente. Os três duplicados adicionais conservam ocorrências
  distintas. Alterar sala, data ou hora numa variante cria outra
  representação da ocorrência permanente. O calendário geral está
  associado por identificação da fonte e classifica períodos de aulas.
  O CSV não confirma o semestre curricular de cada UC. O SHA canónico
  normaliza CRLF/LF para reconhecer a fonte e, para CSV externos, serve
  também de chave do âmbito da própria fonte. Não entra na identidade
  histórica da aula nem substitui o SHA binário em `sha256Fonte`.
  Alterações de conteúdo ou ordem podem invalidar o reconhecimento.
  Ocorrências partilhadas entre cursos exigem evidência adicional.
  Registos sem data ou fora dos períodos continuam no âmbito
  indeterminado quando aplicável. [Identidade e temporalidade](identidade_e_temporalidade.md)
  Os limites, interrupções e avaliações de 2022/2023 foram confrontados
  com o arquivo institucional. [Calendário letivo do Iscte](https://area-estudante.iscte-iul.pt/contents/estudantes/informacao-academica/calendarios/1172/calendario-letivo)
- **1C, versões.** Cada horário tem um original. A chave global da
  versão e o par ocorrência–versão são únicos. Autoria, tipo e estado
  são independentes da origem. A derivação deteta ciclos, autoderivação
  e mudanças de horário. Os originais de 2022/2023 estão arquivados.
  A importação indeterminada fica fora das comparações semestrais.
  Foi testada a divergência entre relações diretas e inversas.
  [Modelo de versões](modelo_versoes_horarios.md)
- **1D, regras e avaliações.** Há nove regras catalogadas, com execução
  operacional de R01. As restantes são exemplo, propostas ou dependem
  dos dados. A revisão preserva a regra permanente e a execução fixa
  política, versão e dados. Resultados podem envolver várias aulas.
  Pesos pertencem à configuração e valores negativos ou critérios
  repetidos são rejeitados. O denominador distingue elegíveis,
  avaliadas e indeterminadas. Sem dados avaliáveis, não há pontuação
  nem valor fictício. O recálculo corrente preservou as asserções
  históricas mesmo quando o IRI coincidiu com o da auditoria corrente.
  [Modelo de regras e qualidade](modelo_regras_e_qualidade.md)
- **1E, pedidos.** O modelo separa a submissão, decisão, análise,
  aplicação e versão resultante. O histórico é consecutivo, preserva
  a aprovação e impede transições terminais ou aplicações repetidas.
  Proposta, recomendação, aprovação e sala aplicada são distintas.
  Disponibilidade desconhecida permanece indeterminada. São verificados
  âmbito, atributos da aula, derivação, revalidação e referências a
  evidências compatíveis. O modelo deixa autorização e concorrência
  para a fase operacional. [Modelo de pedidos e diagramas](modelo_pedidos_alteracao.md)

## Cenário integrado

V001 apresenta O001 em A101, com 20 inscritos para 15 lugares e
uma violação de capacidade. A proposta V002, com autor e a mesma
ocorrência, usa B202 e tem 30 lugares. Uma análise compara alternativas
e conserva as avaliações datadas na respetiva configuração e revisão.
O pedido é submetido sobre V001 e revalidado em V002. V003 deriva de
V002 e aplica C303, com 30 lugares. O pedido mantém V001 como origem
histórica. O002 tem uma representação por versão e conserva as suas
asserções de aula, exceto a pertença à respetiva versão. Os três
validadores devolveram zero diagnósticos. [Execução integrada](evidencias/fase-1f/integrado.txt)

## Problemas e correções

- **F1F-01 · Elevado, pendente.** O perfil OWL 2 DL sinaliza o uso de
  `xsd:date` e `xsd:time` nos literais do grafo populado. Reproduzir com
  `OWL2DLProfile` sobre a cópia lógica da amostra real. O HermiT
  classifica a amostra, mas ferramentas estritas podem rejeitá-la.
  A correção exige decidir a representação temporal, preservar fuso e
  precisão, rever consultas e migrar os grafos com regressão. É uma
  alteração ao contrato RDF e fica sujeita a revisão. A limitação não
  bloqueia a preparação da integração de docentes ou a auditoria
  SPARQL atual. Se um consumidor exigir OWL 2 DL estrito nos dados,
  essa integração fica condicionada à migração.
- **F1F-02 · Moderado, corrigido.** `validar_integridade_versoes.py`
  aceitava uma aula sem data num semestre histórico. Reproduzir no
  cenário de versões, atribuindo o código 2022/2023 ao ano de teste
  sem adicionar `dataAula`. A validação exige agora uma única data
  `xsd:date` válida nesse contexto. O âmbito indeterminado conserva
  o tratamento das datas ausentes.
- **F1F-03 · Moderado, corrigido.** `validar_integridade_avaliacoes.py`
  aceitava 101 como valor observado de uma métrica em percentagem.
  Reproduzir no cenário de cobertura com `valorAvaliacao = 101`. O
  validador passou a exigir o intervalo de 0 a 100 para a unidade `%`.
- **F1F-04 · Elevado, corrigido.** `validar_integridade_pedidos.py`
  adotava o pedido aplicado sem confirmar que a aula na versão base
  tinha sala conhecida. Reproduzir retirando `ocorreEm` da representação
  intermédia no cenário H. A validação exige uma única sala conhecida
  e rejeita também as relações diretas e inversas que divergem.
- **F1F-05 · Moderado, pendente.** A ordenação com cobertura integral
  pode excluir versões reais em que faltam dados. A Fase 7 deve definir
  a política de comparabilidade, sem criar vantagem pela falta de dados.
- **F1F-06 · Moderado, pendente.** Um grafo isolado não garante
  autorização, atualização da disponibilidade nem exclusão de aplicações
  concorrentes. Reproduz-se conceptualmente com dois pedidos elegíveis
  sobre a mesma base e sala antes de qualquer escrita. A Fase 8 deve
  definir a transação e a eventual revogação depois de aprovar.
- **F1F-07 · Baixo, corrigido.** A primeira bateria extraída sem
  `.git` falhou no teste dos destinos ignorados. A prova continua a
  usar `git check-ignore`, num repositório descartável com o
  `.gitignore` do projeto. Continua a verificar os destinos fora
  de `ontology/`. A verificação requer o executável Git. Parte dos
  testes de exportação usa `horarios.owl`. Por isso, o README indica
  que se gere esse artefacto antes da descoberta integral.

Não foi encontrado problema crítico. As correções feitas alteram
somente os validadores, as cópias de validação e os testes. O cenário
antigo de data fora do semestre passou a preencher validamente as
duas aulas de controlo, mantendo a asserção isolada. Há comparação antes e
depois para as três lacunas comprovadas. [Provas das correções](evidencias/fase-1f/lacunas.txt)

## Perfil OWL 2 DL, HermiT e SWRL

`OWL2DLProfile` da OWL API reportou zero infrações no ficheiro conceptual
completo e na cópia lógica conceptual. O ficheiro completo contém também
SWRL e SQWRL, que exigem motor próprio. O resultado do perfil da OWL API
é estrutural e não atesta execução dos built-ins. Os grafos com horários
reportaram `UseOfDefinedDatatypeInLiteral` em literais `xsd:date` e
`xsd:time`. Os limites de mapa de datatypes são relevantes para a
interoperabilidade estrita. [Especificação OWL 2 do W3C](https://www.w3.org/TR/owl2-syntax/)

A comparação de conjuntos de axiomas verificou **dois removidos e
zero acrescentados**, por identidade dos axiomas removidos e do conjunto
de regras. O único identificador de nó anónimo de `rdfs:seeAlso` foi
normalizado entre leituras. A anotação completa foi preservada.
Os testes preservam também estruturas partilhadas e comprovam o
isomorfismo das cópias repetidas. O original nunca é sobrescrito.

No Protégé 5.6.9 e na verificação independente com OWL API 4.5.29,
o HermiT 1.4.3.456 confirmou consistência e zero classes nomeadas
insatisfazíveis no modelo, cenários de versões, avaliações, pedidos
e integrado. A execução direta também classificou a amostra de
100 aulas reais com o mesmo resultado. No perfil, os quatro
cenários com aulas tiveram 6, 12, 9 e 18 infrações de datatype,
respetivamente. A amostra teve 304. Esta prova demonstra viabilidade
local da amostragem. A exportação integral não foi submetida a HermiT.
O Drools 7.57.0.Final, com SWRLAPI 2.0.10, inferiu apenas
`aula-demo-sobrelotada` como sobrelotada, nos
seis casos, com 45 inscritos para 30 lugares. SQWRL devolveu uma linha.
As inferências ficaram em memória.
[Perfil, axiomas e HermiT](evidencias/fase-1f/hermit-perfil-axiomas.txt) ·
[Drools e SQWRL](evidencias/fase-1f/swrl-sqwrl.txt) ·
[Código da comparação pela OWL API](evidencias/fase-1f/AuditOWL.java)

## Testes, reprodução e reconciliação

A bateria inicial passou 123 testes. Após as correções, passaram os
130 testes no repositório (344,277 s) e os mesmos 130 na cópia limpa
(345,362 s), incluindo sete novos testes. A primeira descoberta final
expôs duas dependências dos testes. A verificação de `.gitignore` passou
a criar o seu próprio repositório temporário. Foram preenchidas duas
datas válidas nas aulas de controlo do teste de semestre, preservando
as asserções existentes.

A cópia limpa foi montada só com as fontes do projeto. Num ambiente
virtual novo, `requirements.txt` instalou RDFLib 7.6.0 e pyparsing 3.3.3
com Python 3.14.3. A geração, a análise de docentes e os três
validadores terminaram com sucesso. Os dois relatórios Markdown foram
reproduzidos byte a byte.
[Bateria inicial](evidencias/fase-1f/bateria-inicial.txt) ·
[Execução no repositório](evidencias/fase-1f/execucao-local.txt) ·
[Instalação e execução limpas](evidencias/fase-1f/execucao-limpa.txt)

Os testes de estrutura protegem o contrato de classes, domínios e
cardinalidades. Os de comportamento verificam identidades em versões,
regras de capacidade e fronteiras do calendário, métricas e cobertura,
eventos, decisões e aplicações. Os negativos são mutações deliberadas
de grafos válidos e verificam códigos de erro. Os novos testes verificam
as três lacunas, conflitos entre relações escritas nos dois sentidos,
preservação de outra ocorrência, não reescrita do mesmo IRI histórico
e isomorfismo da cópia integrada. As três execuções do validador em
produção têm interpretações diferentes. Versões verifica dados
populados. Avaliações verifica o catálogo e a ausência de resultados
operacionais históricos a migrar. Pedidos não encontra indivíduos
do tipo especializado, pelo que a cobertura funcional vem dos
cenários controlados.

A reconciliação preservou as asserções de produção, incluindo 26 019
IRIs de aulas, 26 019 ocorrências e ligações, 3 341 IRIs de violações,
três horários e três versões. A distribuição é 25 849, 33 e 137,
incluindo 16 sem data. Foram preservados os três duplicados integrais
adicionais. A capacidade manteve 20 369 conformes, 3 341 violações e
2 309 indeterminados. As importações de LF e CRLF produziram grafos
equivalentes após excluir as três asserções `sha256Fonte`. Os SHA-256
dos três CSV e do modelo conceptual coincidem com os iniciais. Mantêm-se
1 739 triplos conceptuais e 591 595 na exportação.
[Reconciliação integral e hashes](evidencias/fase-1f/reconciliacao.txt)

O BPMN foi validado de novo contra o esquema oficial e verificado quanto
à pertença dos nós às raias, alcançabilidade, estados terminais e
ciclos de revalidação. A exportação mantém a legibilidade e as mesmas
responsabilidades. Os documentos anteriores conservam contagens e
resultados das respetivas fases. O README aponta para esta atualização.
[Revisão documental e BPMN](evidencias/fase-1f/documentacao.txt) ·
[Especificação BPMN 2.0.2 da OMG](https://www.omg.org/spec/BPMN/2.0.2)

## Rastreabilidade e preparação da Fase 2

A [matriz de rastreabilidade](matriz_rastreabilidade.csv) distingue
as operações já demonstradas, a modelação, as dependências de dados
e a implementação futura. O [UML global](uml_dominio.md) divide o
domínio em quatro vistas e mostra as ligações transversais.

O CSV parcial contém `docente_id`, nome, ano, semestre, UC, código,
cursos, indicador de coordenação, URLs da UC e da fonte, e instante de
recolha. Os relatórios reproduzíveis preservam as linhas originais e
acrescentam estado, motivo, contexto e candidatos. O segundo relatório
agrega cobertura por contexto de UC. Há 2 421 registos e 467 IDs de
docente. São 712 correspondências confirmadas, 425 ambíguas e 1 284
não encontradas. As confirmadas abrangem 417 dos 759 contextos dos
horários. [Relatório de docentes](../../reports/docentes_qualidade_correspondencias.md)

Plano para a Fase 2, sujeito a validação pelo grupo:

1. Definir o identificador estável de `Professor` a partir do ID da
   origem, conservar o nome e separar homónimos. Auditar nomes
   normalizados com vários IDs e preservar as três repetições da chave
   de atividade como candidatos a revisão.
2. Gerar uma reconciliação auditável das 712 confirmações com o contexto
   e o ano, usando proveniência, hash da fonte, linha de origem, URLs,
   ano e semestre. Manter as 425 ambiguidades e 1 284 não encontradas
   numa lista de revisão, sem escolher por proximidade ou pelo primeiro
   candidato.
3. Distinguir `associadoAUnidade` de `coordenaUnidade`, conforme a
   evidência explícita. Avaliar uma entidade associativa temporal para
   preservar várias afirmações e a respetiva proveniência. Os seis grupos
   com vários coordenadores indicados precisam de revisão contextual.
   `leciona` exige evidência independente de turma, turno ou aula.
4. Testar reimportação idempotente, IDs e homónimos, proveniência e
   intervalos, repetição, coordenação contraditória, exclusão de
   correspondências incertas e preservação dos 26 019 IRIs e da
   capacidade. Executar a comparação integral antes de publicar.

**Conclusão.** A Fase 1 está concluída com limitações documentadas.
A ontologia sustenta o trabalho conceptual dos pontos 2, 5 e 7 e a
integração de docentes pode ser preparada. O perfil dos dados temporais
e as garantias operacionais acima continuam por resolver nas fases
indicadas. Nesta fase foi feita apenas a análise preparatória dos docentes.

## Fase 1F.1 — Correções da auditoria independente

1. A alteração dos inscritos de uma segunda aula devolvia zero
   diagnósticos. O validador de pedidos compara agora a base efetiva
   em `versaoBaseAplicacao` com a versão resultante, pela identidade
   permanente de cada ocorrência. Deteta adições, remoções, duplicações
   e alterações de atributos. A sala só pode mudar na ocorrência do
   pedido aplicado. Uma eventual aplicação em lote terá de ligar
   explicitamente cada alteração ao seu pedido aprovado.
2. Um IRI local inexistente inserido em `entidadeAvaliada` era aceite.
   O validador exige existência, tipo de domínio explícito e
   compatibilidade com a regra e a versão quando aplicável. As referências
   externas exigem tipagem local e identificação e fonte HTTP(S)
   explícitas. A verificação decorre sem acesso à rede.
   [Contrato de referências](modelo_regras_e_qualidade.md#execuções-resultados-e-evidências)
3. Frações negativas e iguais ou superiores a um dia podiam regressar
   a uma hora aparentemente válida. O infinito lançava `OverflowError`.
   A importação aceita apenas frações decimais finitas no intervalo
   `[0, 1)`. Arredonda ao minuto mais próximo, com empates para o
   minuto par. Quando o arredondamento daria 24:00, usa 23:59:00
   no mesmo dia. As horas textuais válidas preservam os segundos.

Antes da correção, os 13 novos testes reproduziram problemas com
21 falhas de asserção e dois erros de subteste. Depois da alteração,
passaram os 13 novos testes e os 130 existentes, num total de
143 testes em 249,763 s. Os nove ficheiros de testes da Fase 1F
conservam os bytes do ZIP auditado. Os três validadores devolveram
zero violações no grafo real e no cenário integrado válido.

As exportações de 1F e 1F.1 são semanticamente equivalentes em todo
o grafo, com 591 595 triplos cada. As 26 019 aulas e ocorrências
permanentes, os 3 341 IRIs de violações, os três horários originais,
as versões e as distribuições foram preservados. LF e CRLF são
equivalentes após excluir as três asserções de hash binário da fonte.
Os três CSV originais e o modelo conceptual preservam os SHA-256.
Os dois relatórios de qualidade foram reproduzidos byte a byte.

Reutilizaram-se as evidências de HermiT, Drools e SQWRL da Fase 1F.
O modelo conceptual mantém os mesmos bytes e 1 739 triplos. O modelo
lógico, os quatro cenários lógicos, a amostra de 100 aulas reais e
o grafo dos seis cenários de capacidade foram regenerados e
verificados por isomorfismo com os usados nessa fase.

[Reproduções](evidencias/fase-1f.1/reproducoes.txt) ·
[Diffs 1F.1](evidencias/fase-1f.1/correcoes.diff) ·
[Execução](evidencias/fase-1f.1/execucao.txt) ·
[Reconciliação e hashes](evidencias/fase-1f.1/reconciliacao.txt) ·
[Equivalência dos cenários](evidencias/fase-1f.1/cenarios.txt)

O perfil temporal OWL 2 DL continua com a limitação descrita acima.
Os tipos OWL temporais foram preservados. Os testes de integração
com a base de dados da Fase 3 devem cobrir a leitura, a escrita, a
consulta e a reexportação desses literais.
