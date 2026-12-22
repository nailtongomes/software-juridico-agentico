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

## Semana 2

**D-13 · Telas de link com Jinja2 e JavaScript puro, sem build.** As views (agenda e envio) são
HTML renderizado no servidor, com um CSS próprio (~6 KB) e SortableJS 1.15.6 (MIT) copiado do
npm para `src/pauta/estatico`. Assim não dependemos de CDN, de Node no servidor nem de etapa
de build. HTMX e Pico entram quando vierem as telas de fallback.

**D-14 · Serviços compõem gravações numa transação.** `caderno.registrar_em` e
`caderno.aplicar_mudanca` trabalham dentro de uma transação aberta. Os serviços (agenda e
documentos) gravam várias notas atomicamente. `aplicar_mudanca(liberar=...)` deixa o serviço
dono de uma regra mudar os campos protegidos que ele mesmo valida. O `atualizar` não libera
nenhum.

**D-15 · Proveniência derivada dos eventos.** `ler` devolve `origem_campos`: quem pôs o valor
atual de cada campo, por qual via e quando. A informação é calculada a partir da tabela
`evento`, sem coluna nova.

**D-16 · Arquivos por porta.** `documentos.Guarda` é a interface; `GuardaLocal` grava em
`dados/arquivos/{cliente}/`, numa escrita atômica com nome `data_hash_nome`. Google Drive e
OneDrive serão outras implementações, sem mudar o serviço (R-90).

**D-17 · Fotos de tela automáticas.** `scripts/telas.py` sobe um escritório fictício com dia
fixo (`PAUTA_HOJE=2026-03-10`) e gera os links como a IA faria. Depois fotografa as telas num
iPhone 13 emulado (Playwright). Na mesma execução, monta o site estático com as fotos e as telas
em modo demonstração (arrastar funciona, nada é gravado). O workflow `telas` roda a cada push
(fotos como artefato) e publica no GitHub Pages a partir da `main`.

**D-18 · A view da agenda mostra a semana de segunda a domingo.** A ferramenta `agenda` (texto
para a IA) começa em hoje. No celular, a view abre no dia de hoje (modo "Dia") e alterna para a
semana inteira.

**D-19 · Licença AGPL-3.0.** O núcleo é software livre sob AGPL-3.0: quem oferecer uma versão
modificada como serviço precisa abrir as modificações. Isso protege o modelo de hospedagem e
suporte sem impedir o uso comercial. As telas e o `/llms.txt` apontam para o código-fonte
(§13). Extensões que falam só por API ou MCP são programas separados (R-90, R-91) e escolhem a
própria licença.
