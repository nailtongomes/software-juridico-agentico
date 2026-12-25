"""Refaz a imagem que o X e o WhatsApp mostram quando alguém manda o link da página de lançamento.

uv run --group telas python scripts/imagem_do_x.py
"""

import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from pauta import contas, porta_contas
from pauta.config import Config
from pauta.web import PASTA_ESTATICA

SEM = ".barra nav, .acoes, .vagas, .folha > p, .folha li:nth-child(4)"
ESTILO = f"""
* {{ animation: none !important; }} {SEM} {{ display: none !important; }}
.abertura {{ padding-top: 14px; gap: 48px; }} h1 {{ font-size: 62px !important; }}
.mesa {{ min-height: 630px; }} .folha li:nth-child(3) {{ border: 0; }}
"""

html = porta_contas.renderizar_lancamento(
    Config(_env_file=None), contas.Porta(True, 100), PASTA_ESTATICA.as_uri()
)
with tempfile.TemporaryDirectory() as pasta, sync_playwright() as pw:
    pagina = Path(pasta) / "x.html"
    pagina.write_text(html, "utf-8")
    p = pw.chromium.launch().new_page(viewport={"width": 1200, "height": 630})
    p.goto(pagina.as_uri())
    p.add_style_tag(content=ESTILO)
    p.wait_for_timeout(500)
    p.screenshot(path=str(PASTA_ESTATICA / "lancamento.png"))
