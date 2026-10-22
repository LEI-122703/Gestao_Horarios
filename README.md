<<<<<<< HEAD
# ADS - arquitetura orientada por ontologias

Projeto 1 de Arquitetura e Desenho de Software: conhecimento sobre horários,
qualidade e pedidos de mudança de sala, independente da transformação dos CSV
do ISCTE. Python e RDFLib carregam esse conhecimento e importam indivíduos.
As classes, axiomas e regras são fontes declarativas editáveis em `knowledge/`.

## Arquitetura e fonte de verdade

```text
knowledge/
  modelo.ttl                  Classes, propriedades e axiomas OWL
  regras_consultas.ttl         Regra SWRL e consulta SQWRL, em RDF
  consultas/capacidade.rq      Consulta SPARQL da auditoria operacional
scripts/
  modelo_ontologia.py          Carregamento do conhecimento e utilitários RDF/IDs
  gerar_ontologia.py           Importador existente, exemplos e composição das saídas
  validar_capacidade.py        Execução da auditoria, evidência e relatórios CSV
tests/
  test_ontologia.py            Testes do conhecimento, importação e auditoria
data/sample/
  horarios.csv                26 019 registos reais
  salas.csv                   Catálogo de 131 salas
ontology/
  ads_teste.owl               Conhecimento completo + exemplos + amostra
  ads_completo.owl            Mesmo conhecimento + dados reais completos
reports/                      Resultados CSV e qualidade_dados.md
```

Os `.ttl` e `.rq` são fontes, não uma terceira exportação OWL. Há exatamente
dois ficheiros `.owl` finais. Ambos são autónomos, contêm classes, axiomas,
regra SWRL e consulta SQWRL e não têm `owl:imports`. Partilham o IRI
`https://example.org/ads/iscte` e o vocabulário `https://example.org/ads/iscte#`;
abrir as exportações separadamente no Protégé, pois são versões do mesmo modelo.

`load_knowledge()` lê as fontes locais antes de qualquer CSV. O importador
usa as classes e relações já declaradas; `make()` rejeita classes desconhecidas.
As listas de classes e axiomas deixaram de existir em Python. `declare()`
é apenas uma entrada de compatibilidade para copiar as fontes para um grafo.

A camada de execução local é `validar_capacidade.py`: executa SPARQL e
apresenta relatórios. A execução OWL/SWRL/SQWRL é responsabilidade de motores
compatíveis externos, por exemplo no Protégé. Não foi criado um motor SWRL
improvisado nem um serviço vazio; não há dependências de aplicações web.

## Diagnóstico e decisões de modelação

Antes da implementação foram identificados estes problemas: conhecimento
definido por listas Python, ausência de inversas, comparação de capacidade
no validador e testes que proibiam SWRL. Foram registadas e aplicadas as
seguintes decisões:

- Conservar os IRIs, o importador funcional e os identificadores das aulas.
  O código de leitura, conversões e resolução dos IDs continua reutilizado.
- Manter `UnidadeExecucao`. Os CSV não permitem distinguir com segurança
  uma unidade curricular abstrata da sua execução ou identificar a sua edição.
  `Curso`, `UnidadeExecucao`, `Turno` e `Turma` são conceitos distintos.
  Valores de curso/turma com várias designações continuam preservados como
  estão na origem; não se inventam entidades por separação de texto.
- `Professor` e `ResponsavelHorario` são subclasses de `Pessoa`. Uma pessoa
  pode desempenhar ambos os papéis, pelo que não são disjuntos. Não se criam
  docentes ou responsáveis fictícios, pois os CSV não os identificam.
- `Horario` representa a organização das aulas e `VersaoHorario` um estado
  dessa organização. São classes disjuntas. O importador liga as aulas à
  versão importada através de `pertenceAVersao`, sem atribuir um novo ID à aula.
- `PedidoAlteracao` referencia aulas, uma versão e, quando indicada, uma
  `salaPretendida`. `solicitaAlteracao` tem Domain `Pessoa`, para admitir
  diferentes papéis como solicitantes. Um pedido não altera automaticamente
  as asserções do horário.
- `CriterioQualidade` pode avaliar versões por `avaliaVersao`. Não se inventam
  pesos, pontuações ou um algoritmo de comparação ainda não especificado.
- `ViolacaoCapacidade` é subclasse de `Violacao` e tem indivíduos próprios.
  `AulaSobrelotada` é subclasse de `Aula` e será concluída pela regra SWRL.
  Uma evidência operacional e uma classificação inferida são conceitos diferentes.
- Acrescentar inversas úteis; não atribuir transitividade, simetria,
  funcionalidade global ou inversa funcional. O máximo de uma sala é uma
  restrição da classe `Aula`. Não se criam hierarquias artificiais de
  propriedades apenas para agrupar nomes.

O modelo contém ainda `Sala`, `Edificio`, `Regra` e `CaracteristicaSala`.
As classes do domínio são conceitos de conhecimento, não classes Python
com atributos e métodos. Os seus indivíduos são recursos RDF.

Os PDFs `Ontology 1 - T.pdf` e `AA - Ontology 1 - TP.pdf` não estavam presentes
no workspace desta refatoração. A metodologia aplicada inclui os elementos
indicados no enunciado: classes, subclasses, disjunções, Domain/Range,
inversas, restrições, indivíduos e asserções. As referências técnicas estão
na [introdução OWL 2 do W3C](https://www.w3.org/TR/owl2-primer/), na
[especificação SWRL](https://www.w3.org/submissions/SWRL/) e na
[documentação SQWRL](https://github.com/protegeproject/swrlapi/wiki/SQWRL).

## Relações e restrições OWL

Cada propriedade de objeto e de dados tem Domain e Range explícitos.
Exemplos: `temTurno(Aula, Turno)`, `ocorreEm(Aula, Sala)`,
`leciona(Professor, Aula)`, `afetaAula(PedidoAlteracao, Aula)` e
`capacidadeNormal(Sala, xsd:integer)`.

As inversas incluem:

- `temTurno inverseOf temAula`: as aulas associadas a um turno.
- `ocorreEm inverseOf recebeAula`: a sala recebe as aulas que nela ocorrem.
- `localizadaEm inverseOf contemSala`: edifício e suas salas.
- `pertenceAHorario inverseOf incluiAula` e `temVersao inverseOf versaoDe`.
- `pertenceAVersao inverseOf incluiAulaNaVersao`.
- `leciona inverseOf lecionadaPor` e `gereHorario inverseOf geridoPor`.
- `solicitaAlteracao inverseOf solicitadaPor` e `afetaAula inverseOf afetadaPorPedido`.
- `avaliaVersao inverseOf avaliadaPor`.

O importador escreve as relações da origem numa direção. As relações
inversas são consequências esperadas de OWL; RDFLib não as materializa
automaticamente ao ler ou serializar o grafo.

As cinco restrições conservadas são:

```text
Aula SubClassOf temTurno some Turno
Aula SubClassOf pertenceAHorario some Horario
Aula SubClassOf ocorreEm only Sala
Aula SubClassOf ocorreEm max 1 Sala
Sala SubClassOf localizadaEm some Edificio
```

`some` exige um preenchimento, `only` restringe os preenchimentos existentes
e admite zero, e `max 1 Sala` é uma cardinalidade qualificada. Os Domain/Range
permitem deduzir tipos; não funcionam como campos obrigatórios de uma tabela.
As disjunções impedem que o mesmo indivíduo seja, por exemplo, `Aula` e
`Sala`, `Sala` e `Edificio`, ou `Violacao` e `Aula`.

Não se impõe `ocorreEm some Sala`: há 2 254 aulas sem sala. Todas as aulas
importadas têm turno e horário. As salas físicas situam-se num edifício;
as 131 do catálogo identificam-no, mas `0S08` não consta do catálogo.
Sob a Open World Assumption, a falta do nome do edifício não contradiz
`localizadaEm some Edificio`. Não se inventa o preenchimento desconhecido.
Também não se exige que todos os professores tenham aulas ou que todas
as aulas tenham um professor identificado nos dados.

OWL não pressupõe nomes únicos: dois IRIs podem designar o mesmo indivíduo.
Uma cardinalidade máxima não equivale, por si só, à contagem de nomes
distintos nos dados. A auditoria trata múltiplas salas explícitas como ambiguidade.

## Regra SWRL, consulta SQWRL e auditoria

Em `regras_consultas.ttl` a regra está representada por `swrl:Imp`, com
listas RDF de átomos, variáveis e o built-in `swrlb:greaterThan`:

```text
ads:Aula(?a) ^ ads:ocorreEm(?a, ?s) ^ ads:inscritosTurno(?a, ?n) ^
ads:capacidadeNormal(?s, ?c) ^ swrlb:greaterThan(?n, ?c)
-> ads:AulaSobrelotada(?a)
```

A consulta SQWRL usa a classificação, sem voltar a comparar os valores:

```text
ads:AulaSobrelotada(?a) -> sqwrl:select(?a)
```

A ausência de uma conclusão SWRL não prova que a aula está conforme. Sem
capacidade, não se satisfaz o antecedente, mas também não se conclui uma
negação de `AulaSobrelotada`. Um reasoner OWL tradicional não garante a
execução de built-ins SWRL nem de consultas SQWRL.

A auditoria operacional executa `knowledge/consultas/capacidade.rq` por
RDFLib. A comparação e o cálculo do excesso saíram do Python. O código
Python verifica se os dados são conhecidos, unívocos e inteiros não negativos,
consome os resultados e produz:

- **Conforme**: inscritos menores ou iguais à capacidade conhecida.
- **Violação**: inscritos superiores à capacidade conhecida.
- **Indeterminado**: sala, inscritos ou capacidade ausentes, ambíguos ou inválidos.

**Justificação das duas formas declarativas:** SWRL expressa uma conclusão
positiva e monotónica sobre a classe de uma aula. A consulta SPARQL serve
para uma auditoria dos dados disponíveis, incluindo um estado operacional
de conformidade e evidência numérica, que a ausência de inferência SWRL não
fornece. As duas fontes representam a mesma comparação nos casos válidos
conhecidos; os testes cobrem os exemplos, a igualdade, zero e dados insuficientes.
Ao mudar a política, rever a regra e a consulta em conjunto. A consulta SQWRL
apenas seleciona a classe inferida. Não há um `if inscritos > capacidade`
duplicado em Python.

`materialize_violations()` cria indivíduos `ViolacaoCapacidade` apenas para
violações confirmadas pela auditoria. As propriedades `violacaoDaAula`,
`violacaoNaSala` e `violaRegra` ligam a evidência à aula, sala e descrição da
regra. `inscritosObservados`, `capacidadeObservada`, `excesso` e
`descricaoViolacao` guardam os valores usados. Os Domain dessas propriedades
evitam deduzir que uma violação é uma aula ou uma sala. O recálculo é idempotente
e retira evidência antiga desta regra quando deixa de se aplicar.

A descrição `regra-capacidade-normal` conserva o IRI anterior e referencia
a regra formal `regra-aula-sobrelotada`. É conhecimento fixo, não um cenário
fictício. O Python não escreve tipos `AulaSobrelotada`. A auditoria SPARQL,
uma inferência SWRL e a consistência lógica OWL são verificações diferentes.

## Executar incrementalmente

Na raiz, em PowerShell, instalar a única dependência se necessário:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Primeiro validar apenas o conhecimento e criar os três exemplos, sem abrir CSV:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -k ConhecimentoTests -v
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py --so-cenarios
```

Esse modo escreve apenas `ads_teste.owl` e o seu relatório: aula válida
20/30, aula sobrelotada 45/30 e aula com 40 inscritos sem capacidade conhecida.
A auditoria produz conforme, violação com excesso 15 e indeterminado.
Nenhum dos exemplos é previamente marcado como `AulaSobrelotada`.

Depois gerar as duas exportações e executar a bateria completa:

```powershell
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Na geração completa, `ads_teste.owl` contém as primeiras 100 aulas do CSV,
o catálogo e seis cenários: os três iniciais, igualdade 30/30, ausência de
inscritos e ausência de sala. Mantêm-se estes casos adicionais para regressão.
`ads_completo.owl` contém as 26 019 aulas reais, sem cenários fictícios.
O pequeno catálogo é importado integralmente em ambas. A versão final
disponibilizada no projeto corresponde a esta geração completa.

É possível escolher entradas e tamanho da amostra:

```powershell
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py `
  --horarios data\sample\horarios.csv --salas data\sample\salas.csv --amostra 100
```

`data/sample/` já contém os dados reais completos fornecidos neste projeto.
O modo `--so-cenarios` é uma etapa inicial; executar a geração normal antes
dos testes completos, que esperam 100 aulas reais e seis cenários no teste.

Para recalcular só o relatório, sem alterar o OWL:

```powershell
.\.venv\Scripts\python.exe scripts\validar_capacidade.py
.\.venv\Scripts\python.exe scripts\validar_capacidade.py `
  --ontologia ontology\ads_teste.owl --saida reports\capacidade_teste.csv
```

## Editar conhecimento e abrir no Protégé

1. Editar classes, relações e axiomas em `knowledge/modelo.ttl`. Este ficheiro
   pode ser aberto diretamente no Protégé para inspecionar o modelo sem dados.
   Guardar em Turtle se for editado aí. O ficheiro de regras é composto na geração.
2. Editar regras/consulta SQWRL em `knowledge/regras_consultas.ttl`; editar a
   auditoria em `knowledge/consultas/capacidade.rq`. Não é necessário alterar
   o leitor CSV para mudar um axioma ou uma regra sobre o vocabulário existente.
   Um novo conceito sem coluna correspondente não ganha indivíduos automaticamente;
   novos mapeamentos de dados podem exigir adaptação do importador.
3. Regenerar. O mesmo carregamento alimenta as duas exportações. Os testes
   verificam igualdade do conhecimento por isomorfismo, incluindo listas RDF
   de regras e consultas. A ordem dos triplos e os nomes dos nós anónimos
   podem variar; os axiomas e IDs mantêm-se reproduzíveis.
4. Abrir `ads_teste.owl` em **File > Open**. Em **Entities > Classes**, selecionar
   `Aula` e consultar **Description > SubClass Of** para `some`, `only` e
   `max 1 Sala`; em `Sala`, verificar `localizadaEm some Edificio`.
5. Em **Disjoint With**, verificar `Aula`/`Sala`. Consultar as hierarquias
   `Pessoa > Professor`, `Pessoa > ResponsavelHorario`, `Aula > AulaSobrelotada`
   e `Violacao > ViolacaoCapacidade`.
6. Em **Object properties**, selecionar `ocorreEm`: Domain `Aula`, Range `Sala`
   e **Inverse Of** `recebeAula`. Verificar as restantes inversas. Em **Data
   properties**, consultar `inscritosTurno` e `capacidadeNormal` com Range
   `xsd:integer`, e datas/horas com `xsd:date`/`xsd:time`.
7. Em **Individuals by class** ou **Instances**, consultar `Aula`, `Sala` e
   `ViolacaoCapacidade`. A evidência da aula 45/30 contém excesso 15. A classe
   `AulaSobrelotada` deve estar sem instâncias assertadas antes da inferência.

Os painéis OWL normais não requerem plugins adicionais. Para editar ou executar
SWRL/SQWRL graficamente é necessária uma ferramenta compatível, quando disponível.
Não se instala nenhum plugin automaticamente. Alterações manuais aos OWL gerados
serão substituídas: transferir as mudanças pretendidas para as fontes de conhecimento.

## Executar inferência quando existir um motor compatível

No [SWRLTab](https://github.com/protegeproject/swrltab/wiki), se estiver instalado
com um motor compatível, abrir os separadores SWRL e SQWRL em **Window > Tabs**.
A regra `ClassificarAulaSobrelotada` e a consulta `ConsultarAulasSobrelotadas`
estão declaradas no OWL. Verificar se a versão instalada as reconhece e comparar
com as expressões acima. A execução/importação de regras pode variar com a versão.

No separador do motor, importar os axiomas/regras, executar a inferência e,
se necessário para as vistas de indivíduos, exportar os axiomas inferidos de
volta para a ontologia em memória. A aula `aula-demo-sobrelotada` deverá ser
classificada como `AulaSobrelotada`; não se deve concluir conformidade dos outros
casos apenas pela ausência dessa classificação. **Este resultado é esperado,
não foi executado neste ambiente.**

No [SQWRL Query Tab](https://github.com/protegeproject/swrlapi/wiki/SQWRLQueryTab),
selecionar e executar `ConsultarAulasSobrelotadas` para consultar a classe.
SQWRL pode usar resultados das regras; a tabela de resultados não é, por si só,
uma atualização dos indivíduos. Uma consulta vazia antes da classificação não
constitui uma prova de validade do horário.

Um reasoner OWL com suporte às inversas poderá concluir, por exemplo,
`sala-demo-valida recebeAula aula-demo-valida`. Não se atribui essa execução a
RDFLib ou aos testes estruturais. HermiT ou outro reasoner OWL não deve ser
assumido como executor de SQWRL ou de todos os built-ins SWRL.

## Testes, resultados e limites

A bateria contém 29 testes: os 22 anteriores foram conservados/adaptados e
sete cobrem a nova arquitetura. O antigo teste que rejeitava SWRL verifica
agora a presença das definições formais exigidas.

Foi verificado automaticamente: parsing Turtle/RDF/XML/SPARQL; hierarquias,
inversas e as cinco restrições; átomos, variáveis, argumentos e conclusão da
regra SWRL; estrutura SQWRL; três exemplos sem CSV; propagação de alterações
de axiomas/regras para dois grafos sem mudar o importador; consulta operacional
editável; igualdade do conhecimento das exportações; IDs anteriores, atributos,
26 019 aulas e lacunas; ausência de cenários na completa; auditoria, evidência,
igualdade, zero, ambiguidades e dados inválidos. Não se afirma uma prova de
consistência OWL completa a partir destes testes.

**Inferências efetivamente executadas por um motor OWL/SWRL/SQWRL: nenhuma.**
Não foi detetado um motor adequado, não foram instalados plugins e a interface
do Protégé não foi executada. Foi executada a auditoria SPARQL por RDFLib.
Os testes de átomos não demonstram a execução de `greaterThan` por um motor SWRL.

Na completa: **20 369 conformes**, **3 341 violações operacionais**, **2 309
indeterminados** (2 254 sem sala e 55 em `0S08`, sem capacidade). Há 132 salas
distintas e 16 aulas sem data. `lotacaoReportada` conserva o campo `Lotação`,
sem o usar como substituto de `capacidadeNormal`. Ver
[qualidade dos dados](reports/qualidade_dados.md) e os relatórios CSV.

As UCs e turnos mantêm os hashes do contexto original; as aulas mantêm o hash
de todas as colunas e um sufixo para preservar duplicados. Uma mudança nos
atributos altera o ID; um identificador imutável da origem continua indisponível.
Os testes comparam os conjuntos de IDs com assinaturas registadas antes da
refatoração. A amostra depende da ordem do CSV; nenhuma lacuna é preenchida por suposição.

Os pontos 5 e 7 têm os conceitos e relações preparados. Ainda não se implementam
pontuações entre horários, aprovação/aplicação de pedidos, histórico transacional
ou cálculo completo do impacto de uma mudança. Estas políticas devem ser
modeladas e testadas antes de acrescentar serviços. O ficheiro completo pode
demorar a abrir devido ao volume.

`data/raw/` e `ontology/ads_completo.owl` continuam excluídos do Git. Nenhum
script faz commit, push, instalação de plugins ou publicação automática.
=======
# Gestao_Horarios
Projeto de Arquitetura e Desenho de Software - Gestão de Horários do ISCTE
>>>>>>> 99a031e34df5d4f4cbb1abdff63af22f3c52ff47
