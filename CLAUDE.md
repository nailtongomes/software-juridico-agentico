# Prumo — instruções para agentes que trabalham neste repositório

- **Antes de criar qualquer coisa, passe pela régua de `docs/principios.md#o-que-entra-e-o-que-fica-de-fora`.** Só
  entra o que precisa ser lembrado e compartilhado entre pessoas do escritório, ou o que garante uma regra.
  O resto é da IA de fora: vira receita, ou nada. Ferramenta, tipo de nota ou dependência nova exige
  um D-xx dizendo o que saiu no lugar (`tests/test_regua.py` conta).
- Português em código de domínio, mensagens, docs e commits (como no Alfred e no Datalake).
- Toda regra de negócio mora em `src/prumo/caderno.py` (ou em módulos de serviço). MCP
  (`servidor_mcp.py`) e API (`api.py`) só chamam o serviço; não têm regra própria.
- Regra nova recebe número R-xx em `docs/regras.md`; decisão técnica, D-xx em `docs/decisoes.md`.
- Toda leitura de notas passa por `acesso.clausula_visivel` (R-40, R-41). Não escreva SQL de
  leitura de `nota` sem ela.
- Tipos ficam em `src/prumo/tipos/*.json`. Campo de estado que exige regra vai em `x-protegidos`.
- Tela nova ou mudada segue `docs/design.md`: o prazo no centro, o fio do tempo, letra de 18 e um botão cheio por vez.
  Cor e tamanho só se declaram em `src/prumo/estatico/traco.css`.
- `docs/roadmap.md` diz onde estamos e o que falta. Atualize em todo PR: o que ficou pronto, a ordem do que
  falta, o que nunca foi verificado e o que foi descartado ou adiado, com o motivo e quando rever.
- Antes de commitar: `uv run ruff format src tests`, `uv run ruff check src tests`, `uv run pytest -q`.
