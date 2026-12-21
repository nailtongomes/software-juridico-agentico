# Decisões de implementação

Decisões numeradas (D-xx) tomadas no código. As regras de negócio (R-xx) ficam em
[regras.md](regras.md).

## Semana 1 — fundação do núcleo

**D-01 · Mesma stack do Alfred e do Datalake.** Python 3.13, FastAPI, FastMCP 4 (Streamable
HTTP, sem sessão no servidor), `uv`, `ruff`, `pytest`. Reaproveita a experiência e a operação.

**D-02 · SQLite com a biblioteca padrão, sem ORM.** `sqlite3` + WAL + FTS5 + JSON1. Para até
10 pessoas, um arquivo basta; sem ORM, o SQL da visibilidade fica explícito e auditável. Cada
operação abre a própria conexão (barato no SQLite) e escreve com `BEGIN IMMEDIATE`, o que evita
o "database is locked" no meio da transação. O MCP roda cada chamada numa thread.

**D-03 · Migrações em SQL numerado.** `migracoes/0001_*.sql`, versão em `PRAGMA user_version`.
Sem Alembic: o esquema muda pouco, porque os tipos ficam no JSON Schema (D-04).

**D-04 · Tipo é JSON Schema, não tabela.** Uma tabela `nota` guarda todos os tipos, com
`campos_json` validado pelo schema do tipo (`tipos/*.json`). Metadados `x-` dizem o prefixo do
id, o modelo do título, as referências (`x-ref`) e os estados protegidos (`x-protegidos`). Um
tipo ou um campo novo não exige migração. É a base das extensões das semanas 6 e 7.

**D-05 · `additionalProperties: false`.** Campo desconhecido é recusado, com a lista dos campos
do tipo no próximo passo. Isso pega erro de digitação da IA. Campos personalizados entram
pelas extensões, que mudam o schema.

**D-06 · Visibilidade como cláusula SQL única.** `acesso.clausula_visivel` gera o filtro de
R-40/R-41 para cada papel e é aplicado em toda leitura: `ler`, `buscar`, vínculos, "citada
por", contagens e recentes. Uma nota pertence a um caso (`caso_id`) por herança das
referências: o processo herda do caso, o prazo herda do processo. Se o processo muda de caso,
o que depende dele acompanha.

**D-07 · Referência invisível é "não encontrada".** Apontar para uma nota que a pessoa não
pode ver dá o mesmo erro de nota inexistente. Assim não se descobre por tentativa que um caso
sigiloso existe (R-95).

**D-08 · Estados protegidos no schema (R-92).** `x-protegidos` lista o campo, o valor inicial
e a ferramenta que o muda. `registrar` força o valor inicial; `atualizar` recusa qualquer
mudança e indica a ferramenta. As ferramentas específicas (`conferir_prazo`, `passar`…) chegam
nas próximas semanas. Até lá, esses estados ficam como nasceram.

**D-09 · Versão otimista.** `atualizar` exige a versão lida. Se outra pessoa ou IA mudou antes,
volta "conflito" com o próximo passo ("leia de novo"). Ninguém sobrescreve o trabalho alheio
sem ver.

**D-10 · Pessoa por id, nome ou e-mail.** Campos que apontam para pessoa aceitam o nome (sem
acento e sem caixa) ou o e-mail e guardam o id. Nome ambíguo volta com as opções. A IA não
precisa decorar ids.

**D-11 · Respostas em Markdown curto para a IA; JSON na API.** `ler`, `buscar` e
`onde_estamos` devolvem Markdown com os ids; `registrar`, `atualizar` e `vincular` devolvem
objeto estruturado. Erros trazem mensagem, regra e próximo passo (padrão do Alfred).

**D-12 · Token por conexão, guardado como hash.** `pauta_` + 32 bytes aleatórios; no banco
fica o sha256 e um prefixo de 12 caracteres para revogar. Escopo `total` ou `leitura`. OAuth
dos apps de IA fica para depois.
