# Docentes: qualidade e correspondência de UCs

Análise exclusivamente local. Não houve recolha na Internet nem escrita de OWL.

## Fontes e unidade de contagem

- `data/scraped/docentes_uc_parcial.csv` — SHA-256 `e1eef16d860d14689a485e61a9cfabf8488dc2d569e467e69831d5f837f438b5`.
- `data/sample/horarios.csv` — SHA-256 `7ec3e6a523679a42ca521929b2e402028ddb101d37f51ec9f434c04a1ebfac80`.

São 2421 registos de atividades de 467 identificadores de docentes, com 1449 designações de UC. Uma linha não é uma pessoa nem uma UC distinta.
Os horários têm 26019 aulas e 759 contextos curso/UC.

## Resultados da correspondência

- Confirmada: 712 registos.
- Ambígua: 425 registos.
- Não encontrada: 1284 registos.
- UCs dos horários com correspondência confirmada: 417/759.
- UCs com pelo menos um candidato: 636/759.
- UCs com apenas candidatos ambíguos: 219.
- UCs sem qualquer candidato: 123.

Confirmada significa concordância determinística nos CSV: código e nome, um único contexto e ano compatível. Não confirma um código oficial, equivalência OWL ou lecionação de turnos/aulas.

Não encontrada significa ausência de candidato neste CSV de horários, não inexistência da UC nem prova de erro da recolha.

O código dos horários é derivado apenas de turnos com prefixo numérico ou alfanumérico com dígitos e sufixo reconhecido (TP/PL/OT/TC/T/P/S). Siglas livres não são convertidas em códigos. Só códigos totalmente numéricos perdem zeros à esquerda. Prefixos como L/M são preservados.

O campo de código é confrontado com o URL Fénix. O próprio script de origem avisa que esse URL pode apontar para outra edição. Não há fuzzy matching, expansão de siglas de curso ou escolha do primeiro candidato. Apenas o nome ou apenas o código deixam o caso ambíguo.

## Qualidade da recolha

- Duplicados integrais: 0; ignorando só o timestamp: 0.
- Repetições da chave docente/ano/semestre/nome/código: 3 (não eliminadas).
- Perfis incoerentes com docente_id: 0.
- IDs com vários nomes normalizados: 0; nomes normalizados com vários IDs: 1.
- Código vazio no campo: 506; recuperável apenas do URL: 21.
- URL de UC vazio: 483.
- Códigos campo/URL divergentes: 0; formatos diferentes mas equivalentes após normalização: 1050.
- Designações normalizadas de UC associadas a vários códigos: 30.
- Cursos ausentes, incluindo marcadores como --: 987.
- Anos inválidos: 0; semestres inválidos: 0.
- Coordenação inválida: 0; contraditória na mesma associação: 0.
- Grupos UC/ano/semestre com vários coordenadores indicados: 6 (não prova erro ou exclusividade).
- Timestamps inválidos: 0; sem fuso: 0.
- Intervalo de recolha: 2026-10-21T13:35:24+00:00 a 2026-10-21T13:56:59+00:00.

Campos literalmente vazios: {"docente_id": 0, "docente": 0, "ano_letivo": 0, "semestre": 0, "unidade_curricular": 0, "codigo_uc_fonte": 506, "cursos_fonte": 0, "coordenador": 0, "url_uc": 483, "url_fonte": 0, "recolhido_em": 0}.

Avisos de código/URL: {"url_uc_nao_reconhecido": 14}.

Códigos associados a vários nomes: {"sa": ["Seminário de Acompanhamento III", "Seminário de Acompanhamento IV", "Seminário de Acompanhamento V", "Seminário de Acompanhamento VI"], "tapicm": ["Tese em Antropologia", "Tese em Antropologia: Políticas e Imagens da Cultura e Museologia"], "tp": ["Tese em Psicologia", "Tópicos de Gestão"]}.

## Ano, semestre e cobertura

Anos da recolha: {"2022/2023": 2421}.
Semestres da recolha: {"1º": 1265, "2º": 1156}.

As datas dos horários vão de 2022-09-02 a 2023-06-07; há 16 datas vazias e 0 datas inválidas.
O ano dos horários é inferido por contexto a partir das datas, assumindo setembro–agosto. Não é um calendário académico oficial. O CSV não identifica explicitamente o semestre, pelo que a correspondência da UC não valida a oferta semestral nem a afetação do docente.

Há 127 UCs dos horários sem código extraível e 0 códigos derivados associados a vários contextos.

O ficheiro fornecido está identificado como parcial. Não inclui o universo esperado de docentes, o total de perfis visitados ou o log dos erros. A cobertura global de docentes é indeterminada. Os diretórios atuais também podem omitir docentes de 2022/2023.

## Rever resultados

[Correspondências por registo](generated/correspondencias_docentes_uc.csv) conserva todas as linhas originais e acrescenta estado, motivo, códigos comparados e candidatos. Campos de alvo ficam vazios nas ambiguidades. [Cobertura por UC](generated/cobertura_docentes_uc.csv) tem uma linha por contexto dos horários e conta docentes distintos, evitando confundir atividades repetidas com pessoas adicionais.

- Código e nome concordantes num único contexto e ano compatível: 712 registos.
- Código e nome sem candidato nos horários: 1284 registos.
- Código encontrado, mas nome não concordante: 132 registos.
- Só o nome concorda; código correspondente ausente ou diferente: 289 registos.
- url_uc_nao_reconhecido: 4 registos.

## Integração futura na ontologia

1. Rever os códigos derivados e obter uma reconciliação aprovada com identificadores oficiais de UC, contexto de curso e oferta/ano. Não usar owl:sameAs por semelhança de nomes.
2. Identificar pessoas pelo perfil/identificador de origem, nunca apenas pelo nome; confirmar a estabilidade desse identificador e conservar URL, timestamp e CSV original.
3. Só depois validar associadoAUnidade e coordenaUnidade. O indicador Sim exige confirmação da oferta e período; Não não constitui uma negação OWL universal.
4. Não concluir lecionaTurno ou leciona: este CSV não identifica turnos ou ocorrências de aula. Antes de importar relações de 2022/2023, decidir como preservar a sua validade temporal no modelo, sem as apresentar como atribuições atuais.
5. Manter casos ambíguos, não encontrados e valores ausentes fora da integração automática. Nenhum docente foi importado nesta fase.
