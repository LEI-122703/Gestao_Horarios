# Validação e reprodução

Este documento consolida as provas de referência do projeto. Distingue a
auditoria integral, a instalação limpa e os ensaios de demonstração.
As capturas de utilização encontram-se no [manual](manual_utilizacao.md).

## Resultados da auditoria integral

A execução `20261204-011122-integral-7b781319`, de 4 de dezembro de 2026,
partiu de `e99cf14`. Aprovou **540 testes** sem falhas, erros ou ignorados e
**11 etapas** em **4 988,741 s**. O `unittest` mediu **1 195,262 s**.
A publicação da campanha está em `208bd92` na branch `goncalo`.

- **Integridade** — 636 365 triplos no grafo padrão, 26 019 aulas e
  ocorrências permanentes, 467 docentes, 2 421 atividades e três versões
  originais. Os hashes dos ficheiros protegidos e das duas avaliações
  históricas foram confirmados antes e depois. A auditoria leu a referência
  em 3030 e executou as escritas em TDB2 de teste separados.
- **R2** — RDFLib e Fuseki produziram resultados equivalentes em **27
  combinações regra/âmbito**. As revisões da R02 com 180 e 240 minutos
  deram **1 228** e **875** violações no cenário histórico s1. O resultado
  dessa regra distingue blocos de duração de aulas que não puderam ser
  agrupadas. O ensaio de serviços verificou 12 recusas e zero tentativas
  de escrita histórica.
- **R5** — Duas propostas s1, de autores sintéticos, tinham **25 849
  aulas** cada. A tinha 3 338 violações R01 e B tinha 3 337. Ambas
  tinham 2 219 resultados indeterminados. A política demonstrativa
  produziu **91,415529%** de cobertura comum e pontuações **85,873889**
  para A e **85,878121** para B. O relatório persistiu e a comparação
  de qualidade teve zero escritas RDF. Ambas as propostas tinham
  violações observadas.
- **R7** — Em s1, o pedido sintético mudou uma aula da sala C5.02 para
  a alternativa cuja designação de origem é `2,00E+04`. Havia **39
  inscritos** e **50 lugares**. Uma ocorrência mudou e **25 848**
  mantiveram-se. O cenário terminou com cinco versões, 77 717
  representações, 26 019 ocorrências permanentes, quatro eventos,
  três análises e 393 alternativas. A reabertura confirmou o pedido
  aplicado e a impressão digital da avaliação R01/R05/R07.
- **Interface** — A auditoria produziu **28 capturas Chromium** a
  1440, 820 e 390 px, com ações operacionais em s2 e consultas em s1.
  A comparação s2 cobriu **8 de 33** ocorrências no critério
  demonstrativo. Os estados de indisponibilidade e incerteza foram
  validados com uma falha injetada e uma intenção de teste.
- **Recuperação** — As provas controladas verificaram a interrupção
  de processos, o estado incerto persistente e a reconciliação sem
  repetir a operação. O ensaio de reutilização confirmou a verificação
  das referências e do conteúdo RDF publicado.

O arquivo original da campanha tem **95 ficheiros**, **4 949 155 bytes**
e SHA-256 `f10951299a269ac9ca4ee5d2a9d4d8a7cfa85c359b3c311552067572c459e2dd`.
A revisão independente verificou o ZIP, a contagem de testes e as
evidências inicial e final. Os registos, os resultados JSON completos
e as bases de ensaio foram preservados no arquivo local da limpeza,
fora do repositório, com as suas impressões digitais.

## Instalação limpa e ensaio em s2

A instalação limpa da Fase 11 foi executada em Windows, no mesmo
computador, sobre uma cópia nova de `208bd92`, com Python 3.14.3,
RDFLib 7.6.0, Flask 3.1.3, Java 21 e Fuseki 6.3.0. Playwright 1.65.3
e Chromium 159.0.8154.6 foram usados para validar a interface.

A exportação reproduziu as contagens históricas. A validação de
docentes terminou com zero diagnósticos. A edição de rascunho,
as revisões de regras, a comparação parcial e a aplicação de um
pedido passaram em s2. A aplicação alterou uma ocorrência e
preservou 32. Após reabrir o TDB2, o estado aplicado, os quatro
eventos e as duas impressões digitais de avaliação coincidiram.
Foram guardadas 21 capturas.

A geração da exportação demorou **198,41 s**. O arranque do servidor,
o ensaio s2 e a verificação inicial demoraram **118,33 s**. A
reabertura e confirmação demoraram **12,68 s**. São tempos daquela
instalação, úteis como referência local.

A revisão independente da Fase 11 confirmou a integridade, o conteúdo
do ZIP e a correspondência dos ficheiros protegidos incluídos. A
instalação Windows ficou comprovada pelo ensaio local descrito acima.
O arquivo de revisão verificado continha 463 ficheiros e tinha SHA-256
`0fef02302c8ac189ce03931615ace1755d2ed002efb18a981a1276605a2f7a12`.

Na preparação da árvore simplificada, o ensaio s2 voltou a passar
no Chromium 159.0.8154.6. Produziu duas avaliações, um relatório de
qualidade e um pedido aplicado com quatro eventos. O ciclo curto em
Fuseki isolado demorou **97,77 s**, incluindo arranque e fecho do servidor.

## Reprodução

1. Siga a [instalação](instalacao.md) para gerar `ontology/horarios.owl`
   com os docentes históricos e abrir a aplicação num TDB2 novo. O
   [guião](guiao_demonstracao.md) permite repetir os fluxos em s2.
2. Na raiz, use o Python do projeto para inventariar ou executar os
   testes. A regressão é independente do executor histórico.

```powershell
.\.venv\Scripts\python.exe -c "from scripts.fase_10_verificacoes import inventory; print(len(inventory()['testes']))"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v --durations 30
```

3. Para verificar os dados integrados e os contratos locais sem
   servidor, use os validadores abaixo após gerar a exportação.

```powershell
.\.venv\Scripts\python.exe -m scripts.validar_integridade_docentes
.\.venv\Scripts\python.exe -m scripts.validar_integridade_versoes
.\.venv\Scripts\python.exe -m scripts.validar_integridade_avaliacoes
.\.venv\Scripts\python.exe -m scripts.validar_integridade_pedidos
```

4. Para a prova OWL, gere a cópia lógica com
   `python -m scripts.preparar_validacao_ontologia`. Abra-a no Protégé
   e execute HermiT. Para as regras, use uma cópia separada gerada com
   `--cenarios-swrl`, execute Drools no SWRLTab e a consulta
   `ConsultarAulasSobrelotadas` no SQWRLTab. A prova de seis aulas
   inferiu uma aula sobrelotada e devolveu uma linha SQWRL, preservando
   as asserções de classe de origem. A inferência positiva, a
   consistência OWL e a auditoria operacional são verificações distintas.
5. A [reprodução da campanha](arquitetura/campanha_fase_10.md) explica
   como executar verificações de escala em ambientes próprios e a
   referência fixa do launcher integral.

## Limites da validação

Os dados são históricos, de 2022/2023. A associação docente–UC não
estabelece atribuição a aulas, e a mancha horária institucional está
incompleta. As regras correspondentes podem devolver indeterminado.
A qualidade depende dos pesos, população e cobertura e distingue-se
da viabilidade. Os critérios e as alterações dos ensaios são
demonstrativos. A disponibilidade de salas reflete os dados registados.

A aplicação destina-se a utilização académica local. As falhas
controladas não cobrem perda de disco ou interrupções físicas da JVM
durante um commit TDB2. Os picos de memória foram medidos por processo,
sem agregação de descendentes, JVM, navegador ou sistema. Os testes
demonstram o comportamento observado nos cenários executados.
