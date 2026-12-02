# Fase 0 — Referência inicial e reprodução

Validação em cópia temporária do ZIP `Gestao_Horarios-main.zip`, 02/12/2026.
Commit indicado no comentário do ZIP: `9ee75f97363fb914b7aacf0d19c1a69260701c33`.
SHA-256 do ZIP: `69e2ebd0fd55b84efd3c7ae3cbb4743022cb24f5da2ee4b02f7b70ea78749c24`.
Ambiente de validação: Linux, Python 3.13.5, RDFLib 7.5.0.

## Resultados reproduzidos

| Indicador | Valor |
|---|---:|
| Aulas | 26019 |
| Triplos RDF após importação | 460294 |
| Conformes | 20369 |
| Violações de capacidade | 3341 |
| Indeterminadas | 2309 |
| Classes OWL | 20 |
| Propriedades de objeto | 54 |
| Propriedades de dados | 28 |
| Restrições OWL | 9 |
| Registos docentes | 2421 |
| Docentes distintos | 467 |
| Correspondências confirmadas | 712 |
| Ambíguas | 425 |
| Não encontradas | 1284 |
| Contextos UC/curso confirmados | 417/759 |
| Testes aprovados | 63/63 |
| Tempo dos testes (s) | 75,040 |

Os 17 ficheiros originais foram comparados byte a byte com o ZIP após execução: nenhum foi alterado. As saídas geradas permaneceram fora do pacote de documentação.

## Comandos de reprodução (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\gerar_ontologia.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\analisar_docentes.py
```

## Limitações

Validação local Python/RDFLib; não foi executada a interface do Protégé nem o seu motor SWRL nesta sessão. Não foi realizado novo scraping. O repositório privado e a sua branch atual não foram verificados remotamente. Os dados são históricos e não identificam inequivocamente os docentes de cada aula. O quadro de gestão, os responsáveis e os prazos reais aguardam confirmação do grupo.

## Reprodução adicional em Windows

Resultados comunicados pelo elemento do grupo através do output do PowerShell, em 02/12/2026. Não constituem uma execução remota independente.

- Windows PowerShell 5.1; Python 3.14.3; RDFLib 7.6.0; pyparsing 3.3.3; pip 26.3.
- Ambiente virtual `.venv` ativo; branch local `goncalo` criada a partir de `origin/main`, no commit de referência.
- Importação: 26 019 aulas, 460 294 triplos, 20 369 conformes, 3 341 violações, 2 309 indeterminadas.
- Docentes: 2 421 registos, 467 docentes, 712 correspondências confirmadas, 425 ambíguas, 1 284 não encontradas, 417/759 contextos confirmados.
- Testes: 63/63 aprovados, 132,304 segundos.
- `git status`: árvore de trabalho limpa; `git diff --stat`: sem alterações.

Todos os indicadores reproduzem a referência inicial. A validação do reasoner no Protégé e a configuração do quadro de gestão do grupo ainda não foram demonstradas.
