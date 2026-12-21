# Pauta (codinome)

Motor de conhecimento do escritório de advocacia, operado pela IA de cada advogado via MCP.
É pequeno, roda numa VPS, atende até 10 pessoas e funciona com a IA que cada uma já usa
(Claude, ChatGPT ou outra com MCP).

- Proposta e plano: [docs/proposta-mvp.md](docs/proposta-mvp.md)
- Regras de negócio (R-xx): [docs/regras.md](docs/regras.md)
- Extensibilidade (workflows, kanban, rotinas, portas): [docs/extensibilidade.md](docs/extensibilidade.md)
- Decisões de implementação (D-xx): [docs/decisoes.md](docs/decisoes.md)

## Estado: semana 1 do núcleo

| Pronto | Ainda não |
|---|---|
| Notas tipadas (16 tipos em JSON Schema), vínculos, histórico de eventos | `contexto`, linha do tempo, conhecimento (semana 2) |
| Equipe com 6 papéis, token por pessoa, escopo total ou leitura | caixa de entrada, pedidos, passagem de bastão (semana 3) |
| Visibilidade: sigilosos, participantes, notas privadas, estagiário (R-40, R-41) | ciclo do prazo: `conferir_prazo`, `cumprir_prazo` (semana 4) |
| Estados protegidos: o `atualizar` recusa mudar situação, destino e responsável (R-92) | triagem de publicações, telas (semana 5) |
| Busca sem acento (FTS5), filtros por campo, paginação | extensões, portas (semanas 6 a 8) |
| MCP: `onde_estamos`, `tipos`, `equipe`, `buscar`, `ler`, `registrar`, `atualizar`, `vincular` | |
| API `/v1`, `/llms.txt`, linha de comando, Docker | |

## Rodar no computador

Requer [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

```bash
uv run pauta demo
```

O `demo` cria um escritório fictício (sócia, dois advogados, controladoria, secretaria e
estagiário) e mostra um token para cada pessoa. Guarde os tokens: eles não aparecem de novo.

```bash
uv run pauta servir
```

O MCP fica em `http://localhost:8000/mcp`, a API em `/v1` (documentação em `/docs`) e o guia
da IA em `/llms.txt`. O banco é um arquivo SQLite em `dados/pauta.db` (mude com `PAUTA_BANCO`).

## Conectar a IA

Qualquer cliente MCP com Streamable HTTP e cabeçalho de autorização. No Claude Code:

```bash
claude mcp add --transport http pauta http://localhost:8000/mcp --header "Authorization: Bearer <token da pessoa>"
```

Depois, é só conversar: "onde estamos?", "cadastra o cliente João da Silva e abre o caso da
revisional do FIES comigo como responsável", "o que temos sobre prescrição?".

## Equipe e tokens

```bash
uv run pauta pessoa criar --nome "Ana Lima" --papel socio --email ana@escritorio.adv.br
```

```bash
uv run pauta token criar --pessoa pes_xxxxxxxx --nome "Claude da Ana"
```

```bash
uv run pauta token revogar --prefixo pauta_AbCdEf
```

Papéis: `socio`, `advogado`, `controladoria`, `secretaria`, `estagiario`, `agente`. Um token
com `--escopo leitura` só consulta.

## Na VPS

```bash
cp .env.example .env
```

```bash
docker compose up -d --build
```

```bash
docker compose exec pauta pauta pessoa criar --nome "Ana Lima" --papel socio
```

Exponha a porta 8000 só por HTTPS (Caddy ou Cloudflare Tunnel). O banco fica no volume `dados`.

## Testes

```bash
uv run pytest -q
```

```bash
uv run ruff check src tests
```
