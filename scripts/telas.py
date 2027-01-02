"""Gera as capturas de tela e o site de acompanhamento (GitHub Pages).

    uv run --group telas python scripts/telas.py              # PNGs em ./site-telas
    uv run --group telas python scripts/telas.py --site site  # e o site estático em ./site

Sobe um escritório fictício num banco temporário, com o dia fixo (PRUMO_HOJE), gera os links
como a IA faria e fotografa as telas num celular emulado (iPhone 13). O site leva as fotos e as
telas em modo demonstração (arrastar funciona, nada é gravado).
"""

import argparse
import contextlib
import html
import io
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
from datetime import date, timedelta
from pathlib import Path

DIA_FIXO = "2026-03-10"  # uma terça: as fotos só mudam quando a tela muda
os.environ.setdefault("PRUMO_HOJE", DIA_FIXO)

import uvicorn  # noqa: E402
from playwright.sync_api import Error, sync_playwright  # noqa: E402
from playwright.sync_api import TimeoutError as Demorou  # noqa: E402

from prumo import (  # noqa: E402
    agentes,
    assentos,
    caderno,
    chaves,
    chegou,
    contexto,
    copia,
    correio,
    db,
    demonstracao,
    documentos,
    escritorio,
    escritorios,
    fluxos,
    importacao,
    markdown,
    mestre,
    meu_painel,
    predio,
    protocolos,
    trabalho,
    views,
    vitrine,
    web,
)
from prumo.acesso import Ator  # noqa: E402
from prumo.config import Config  # noqa: E402
from prumo.main import criar_app  # noqa: E402
from prumo.porta_agente import renderizar_agentes  # noqa: E402
from prumo.relogio import hoje  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent


AGENTE_DEMO = "Agente de minutas"


def sugestoes(banco: Path, ana: Ator) -> None:
    """A IA do assento Cadastro devolve um lote, que espera a sócia."""
    r = assentos.ocupar(banco, ana, "cadastro", "Grok")
    acesso = agentes.abrir(banco, r["url"].rsplit("/", 1)[1])
    with db.leitura(banco) as con:
        falta = assentos.sem_cadastro(con, ana, True)[:3]
    ditos = {
        "polo": "ativo",
        "parte_contraria": "Banco Horizonte S.A.",
        "orgao": "3ª Vara Cível de Natal",
        "classe": "Procedimento Comum Cível",
    }
    linhas = [
        {
            "processo": x["numero"],
            **{k: ditos[k] for k in x["falta"]},
            "trecho": "PROCEDIMENTO COMUM CÍVEL. A parte autora requereu a tutela de urgência.",
        }
        for x in falta
    ]
    assentos.sugerir(banco, acesso, linhas)
    assentos.responder(banco, ana, "cadastro", "Na Justiça do Trabalho, a classe vai por extenso.")
    assentos.propor(
        banco,
        acesso,
        "Procure a vara no topo do texto, antes do nome das partes.",
        "Deixei a vara em branco em três processos, e ela estava lá.",
        falta[0]["numero"],
    )


def agente_demo(banco: Path, ana: Ator, caso: str, url: str = "https://exemplo") -> str:
    """Um agente de fora com uma tarefa na fila e um envio esperando a sócia. Devolve o endereço."""
    r = agentes.criar(banco, ana, {"nome": AGENTE_DEMO}, pode=["tarefas", "dados"], url_publica=url)
    caderno.registrar(
        banco,
        ana,
        "tarefa",
        {"o_que": "Minutar a réplica", "quem": r["id"], "caso": caso},
        corpo_md="Peça a inversão do ônus da prova. Até quatro páginas.",
    )
    acesso = agentes.abrir(banco, r["url"].rsplit("/", 1)[1])
    clientes = [{"cliente.nome": "Rita Alves"}, {"cliente.nome": "Padaria Sol Ltda"}]
    agentes.enviar(banco, acesso, "Pasta de clientes", "clientes", clientes)
    return r["url"]


@contextlib.contextmanager
def servidor(cfg: Config, app=None):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    srv = uvicorn.Server(
        uvicorn.Config(app or criar_app(cfg), host="127.0.0.1", port=porta, log_level="warning")
    )
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    limite = time.time() + 15
    while not srv.started:
        if time.time() > limite:
            raise RuntimeError("servidor não subiu")
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{porta}"
    finally:
        srv.should_exit = True
        t.join(timeout=10)


PAGINA_TEXTO = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="{estatico}/prumo.css"><title>{titulo}</title>
<style>
.balao {{ background:#fff; border:1px solid var(--linha); border-radius:16px; padding:12px 14px;
  margin:10px 0; font-size:14px; }}
.balao.eu {{ background:var(--marca); color:#fff; margin-left:48px; border:0; }}
.balao.ferramenta {{ background:#eef1f6; font-family:ui-monospace,monospace; font-size:12px;
  white-space:pre-wrap; max-height:none; }}
.rotulo {{ font-size:11px; color:var(--suave); text-transform:uppercase; letter-spacing:.05em; }}
</style></head><body>
<header class="topo"><h1>{titulo}</h1><div class="sub">{sub}</div></header>
<div class="pagina">{corpo}</div></body></html>"""


IA_DEMO = {
    "nome": "Analista de recursos",
    "papel": "ia",
    "responsavel": "Nailton Gomes",
    "faz": "Analisa sentenças e prepara a mensagem para o cliente",
}
FLUXO_DEMO = {
    "quando": "sentença improcedente",
    "passos": [
        {"o_que": "Recorrer", "prazo": True, "dias": 15},
        {
            "o_que": "Análise do recurso e mensagem ao cliente",
            "instrucoes": "Entregue dois títulos: Análise do recurso e Mensagem ao cliente.",
            "quem": "Analista de recursos",
            "dias": 1,
        },
    ],
}
SENTENCA = (
    "SENTENÇA. Ante o exposto, julgo improcedente o pedido de revisão do contrato de "
    "financiamento estudantil. Publique-se. Intimem-se."
)
ANALISE = "# Análise do recurso\n\nCabe apelação.\n\n# Mensagem ao cliente\n\nOlá, João."


def pagina_conversa(estatico: str, pedido: str, ferramenta: str, saida: str, sub: str) -> str:
    corpo = (
        f'<div class="balao eu">{html.escape(pedido)}</div>'
        f'<div class="rotulo">a IA chama o Prumo: {html.escape(ferramenta)}</div>'
        f'<div class="balao ferramenta">{html.escape(saida)}</div>'
        '<p class="pe">Isto é o que o Prumo devolve à IA. A IA escreve a resposta final '
        "em linguagem simples a partir daqui.</p>"
    )
    return PAGINA_TEXTO.format(estatico=estatico, titulo="Agente de IA", sub=sub, corpo=corpo)


def abrir(p, *textos: str):
    """Abre o assunto da lista do dia que tem estes textos dentro, e devolve o cartão."""
    fio = p.locator("details.fio:not(.dobra), a.fio")
    for texto in textos:
        fio = fio.filter(has_text=texto)
    fio = fio.first
    fio.evaluate(
        "f => { for (let d = f; d; d = d.parentElement.closest('details')) d.open = true }"
    )
    return fio


def conferir_filas(p, base):
    p.goto(base + "/demonstracao")
    mesa = p.frame_locator("iframe")
    mesa.locator("#resumo-mesa").wait_for()
    assert "Meus prazos" in mesa.locator("[data-bloco=pessoais] summary").inner_text()
    mesa.locator("#configurar").first.click()
    for depois in ("Retirar", "Incluir"):
        mesa.locator("[data-plantao]").first.click()
        mesa.locator(".prumo-dialogo [data-aceitar]").click()
        mesa.locator("[data-plantao]", has_text=depois).wait_for()
    mesa.locator("#ficha [data-voltar]").click()
    mesa.locator("#cobertura summary").click()
    assert "Conferência sugerida" in mesa.locator("#cobertura").inner_text()
    mesa.locator("#cobertura summary").click()
    mesa.locator("#supervisao summary").click()
    mesa.locator("#supervisao button", has_text="Atlas").click()
    assert "Pesquisar juros abusivos" in mesa.locator("#ficha h2").inner_text()
    mesa.locator("#ficha [data-voltar]").click()
    mesa.locator("#supervisao summary").click()
    for fila in ("minha", "triagem", "ia", "revisao"):
        botao = mesa.locator(f"#fluxo [data-fila={fila}]")
        total = int(botao.locator("b").inner_text())
        botao.click()
        assert botao.get_attribute("aria-pressed") == "true"
        assert mesa.locator("#lista .row").count() == total
    mesa.locator("#fluxo [data-fila=ia]").click()
    mesa.locator("#lista .row", has_text="Comparar contratos").click()
    mesa.locator("#progresso h3").wait_for()
    assert "Falta o anexo de preços" in mesa.locator("#progresso").inner_text()
    mesa.locator("#ficha [data-voltar]").click()
    busca = mesa.locator("#busca")
    mesa.locator("[data-vista=processo]").first.click()
    for consulta in ("08012347620268205001", "0801234-76.2026.8.20.5001", "petrobras (simulacao)"):
        busca.fill(consulta)
        assert mesa.locator("#lista .row").count() == 1
        assert "0801234-76.2026.8.20.5001" in mesa.locator("#lista").inner_text()
    busca.fill("")
    mesa.locator("[data-vista=hoje]").first.click()
    mesa.locator("#fluxo [data-fila=revisao]").click()
    busca.fill("nenhum-resultado-173")
    assert mesa.locator("#lista .row").count() == 0
    assert mesa.locator("#lista .vazio").is_visible()
    busca.fill("")
    mesa.locator("#lista .row").first.click()
    mesa.locator("#ficha [data-voltar]").click()
    mesa.locator(".fila-ativa button").click()
    mesa.locator("#resumo-mesa [data-id]").first.click()
    mesa.locator("#ficha [data-voltar]").click()
    mesa.locator("#novo").click()
    campo = mesa.locator("#principal [name=descricao]")
    campo.fill("Conferir documentos")
    mesa.locator("#fluxo [data-fila=ia]").click()
    assert campo.input_value() == "Conferir documentos"
    assert mesa.locator("#corpo").evaluate("e=>e.scrollWidth<=e.clientWidth")


def conferir_distribuicao(p, base):
    p.goto(base + "/demonstracao")
    mesa = p.frame_locator("iframe")
    mesa.locator('.rapidos a[href="#espera"]').click()
    assert mesa.locator("#espera h2").evaluate("e=>e.getBoundingClientRect().top<innerHeight")
    mesa.locator('a[href$="/painel?rapido=novo"]').click()
    resumo = mesa.locator("#distribuicao")
    assert resumo.is_hidden()
    mesa.locator("#principal [name=minutos]").fill("90")
    mesa.locator("#incluir").click()
    etapa = mesa.locator(".etapa")
    etapa.locator("[name=data]").fill("2099-01-01")
    assert "2 h" in resumo.locator("summary").inner_text()
    etapa.locator("[name=quem]").select_option(label="◇ IA · Dot")
    assert resumo.locator("h4 b").all_text_contents() == ["1 h 30 min", "30 min"]
    assert resumo.evaluate("e => e.scrollWidth <= e.clientWidth")
    etapa.locator("[name=minutos]").fill("0")
    assert "Rever minutos" in resumo.inner_text()
    resumo.locator("summary", has_text="Dot").click()
    resumo.locator("details[open] button").click()
    assert etapa.locator("[name=minutos]:focus").count()
    etapa.locator("[name=minutos]").fill("45")
    assert "45 min" in resumo.locator("details[open] button").inner_text()
    etapa.locator("[data-remover]").click()
    assert resumo.is_hidden()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--telas", default=str(RAIZ / "site-telas"))
    ap.add_argument("--site", default=None, help="pasta do site estático (GitHub Pages)")
    args = ap.parse_args()
    destino = Path(args.telas)
    destino.mkdir(parents=True, exist_ok=True)

    tmp = Path(tempfile.mkdtemp(prefix="prumo-telas-"))
    cfg = Config(
        banco=tmp / "prumo.db",
        email_servidor="smtp.exemplo.com",
        escritorio="N3W Advocacia",
        url_publica="https://prumo.escritorio.example",
        mestre=tmp / "mestre.db",
    )

    db.migrar(cfg.banco)
    gente, _ = demonstracao.criar_equipe(cfg.banco)
    dados = demonstracao.popular(cfg.banco, gente)
    ana, nailton, eva = gente["ana"], gente["nailton"], gente["eva"]
    fies = dados["casos"]["fies"]["id"]

    link_escritorio = views.gerar(cfg.banco, ana, "agenda", {"pessoa": "escritorio"})["caminho"]
    link_nailton = views.gerar(cfg.banco, nailton, "agenda", {"pessoa": "eu"})["caminho"]
    link_caixa = views.gerar(cfg.banco, nailton, "caixa")["caminho"]
    link_caixa_carla = views.gerar(cfg.banco, gente["carla"], "caixa")["caminho"]
    link_chegou = views.gerar(cfg.banco, gente["dora"], "chegou")["caminho"]
    link_envio = documentos.link_de_envio(
        cfg.banco, eva, fies, "contrato do FIES; boletos de 2025; RG", canal="WhatsApp"
    )["caminho"]
    ctx_cliente = markdown.contexto(contexto.contexto(cfg.banco, nailton, fies, para="cliente"))

    fotos: list[tuple[str, str]] = []

    with servidor(cfg) as base, sync_playwright() as pw:
        navegador = pw.chromium.launch(
            env={**os.environ, "LANGUAGE": "pt_BR", "LANG": "pt_BR.UTF-8"}
        )
        celular = pw.devices["iPhone 13"]

        def nova_pagina(modo: str | None = None):
            ctx = navegador.new_context(**celular, locale="pt-BR")
            if modo:
                ctx.add_init_script(f"localStorage.setItem('prumo-modo', '{modo}')")
            return ctx, ctx.new_page()

        ctx, p = nova_pagina()
        desktop = navegador.new_page(viewport={"width": 1440, "height": 900}, locale="pt-BR")
        conferir_filas(desktop, base)
        desktop.close()
        conferir_distribuicao(p, base)
        ctx.close()

        def foto(pagina, nome: str, legenda: str, inteira: bool = False) -> None:
            if pagina.locator("body").inner_text().strip() == "Not Found":
                raise SystemExit(f"{nome}: a página não existe ({pagina.url})")
            if inteira:
                pagina.evaluate("scrollTo(0, 0)")
            pagina.wait_for_timeout(250)
            arquivo = str(destino / f"{nome}.png")
            try:
                pagina.screenshot(path=arquivo, full_page=inteira)
            except Error as erro:  # o Chromium às vezes não entrega a imagem; a página está certa
                if "Unable to capture screenshot" not in str(erro):
                    raise
                print(f"  {nome}: o navegador não entregou a foto; tentando mais uma vez")
                pagina.wait_for_timeout(1000)
                pagina.screenshot(path=arquivo, full_page=inteira)
            fotos.append((nome, legenda))
            print(f"  {nome}.png — {legenda}")

        ctx, p = nova_pagina("semana")
        p.goto(base + link_escritorio)
        foto(
            p,
            "01-agenda-socia-semana",
            "Sócia: semana do escritório inteiro, com filtro por pessoa",
        )
        ctx.close()

        ctx, p = nova_pagina("dia")
        p.goto(base + link_nailton)
        foto(p, "02-agenda-advogado-dia", "Advogado: o dia, com o que deixar pronto no topo")
        p.locator(".dia.sel .cartao").first.click()
        p.wait_for_selector("#folha.aberta")
        foto(
            p, "03-agenda-opcoes", "Tocar em Mudar: outro dia, outra hora, outro advogado ou copiar"
        )
        p.locator("[data-acao=transferir]").click()
        foto(p, "04-agenda-transferir", "Transferir para outro advogado com um toque")
        p.locator("[data-acao=fechar]").click()
        p.locator(".dia.sel .cartao").first.click()
        p.locator("[data-acao=amanha]").click()
        p.wait_for_selector("#aviso", state="visible")
        foto(p, "05-agenda-empurrado", "Mudou de dia: confirma em palavras e deixa desfazer")
        ctx.close()

        # arrastar com o dedo de verdade (eventos de toque), e conferir no banco
        ctx, p = nova_pagina("dia")
        p.goto(base + link_nailton)
        cartao, alvo = p.locator(".dia.sel .cartao").last, p.locator(".chip-dia").nth(3)
        cid = cartao.get_attribute("data-id")
        toque = ctx.new_cdp_session(p)

        def tocar(tipo: str, x: float = 0, y: float = 0) -> None:
            pontos = [] if tipo == "touchEnd" else [{"x": x, "y": y}]
            toque.send("Input.dispatchTouchEvent", {"type": tipo, "touchPoints": pontos})

        a, b = cartao.bounding_box(), alvo.bounding_box()
        x0, y0 = a["x"] + 60, a["y"] + a["height"] / 2
        x1, y1 = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        tocar("touchStart", x0, y0)
        p.wait_for_timeout(400)
        for i in range(1, 13):
            tocar("touchMove", x0 + (x1 - x0) * i / 12, y0 + (y1 - y0) * i / 12)
            p.wait_for_timeout(30)
        dentro = p.evaluate(
            "document.querySelector('#aviso').getBoundingClientRect().bottom"
            " <= visualViewport.height && document.querySelector('#aviso').offsetHeight > 0"
        )
        if not dentro:
            raise SystemExit("a frase 'Solte para…' ficou fora da tela ao arrastar")
        foto(p, "10-agenda-arrastando", "Segurar e arrastar para o dia de cima")
        tocar("touchEnd")
        p.wait_for_selector("#desfazer")
        quando = caderno.ler(cfg.banco, nailton, cid)["campos"]["quando"][:10]
        esperado = alvo.get_attribute("data-data")
        if quando != esperado:
            raise SystemExit(f"arrastar falhou: ficou em {quando}, esperado {esperado}")
        foto(p, "11-agenda-desfazer", "Mudou sem querer? Um toque em Desfazer")
        p.locator("#desfazer").click()
        p.wait_for_function("document.querySelector('#aviso').textContent.includes('voltou')")
        if caderno.ler(cfg.banco, nailton, cid)["campos"]["quando"][:10] != DIA_FIXO:
            raise SystemExit("desfazer falhou")
        ctx.close()

        ctx, p = nova_pagina()
        p.goto(base + link_caixa)
        foto(p, "12-para-voce", "A lista do dia: o que vence, o que decidir e as suas IAs", True)
        p.goto(base + link_caixa.removesuffix("/caixa") + "/lista?tipo=caso")
        foto(p, "82-casos", "Cada caso diz quem é o cliente, de que lado e o que falta", True)
        p.goto(base + link_caixa)
        abrir(p, "Precisa corrigir")
        with p.expect_download() as baixado:
            p.locator("a[download]:visible").first.click()
        if baixado.value.path().read_bytes()[:2] != b"PK":  # um .docx é um zip
            raise SystemExit("baixar a minuta falhou")
        data_do_prazo = abrir(p, "Sim, a data está certa").locator("[data-id]").first
        conferido = data_do_prazo.get_attribute("data-id")
        with p.expect_navigation():
            data_do_prazo.locator("[data-acao=certo]").click()
        if caderno.ler(cfg.banco, nailton, conferido)["campos"]["situacao"] != "conferido":
            raise SystemExit("conferir a data falhou")
        abrir(p, "Precisa corrigir")
        p.locator("[data-acao=abrir][data-situacao=errado]:visible").first.click()
        p.locator("form:visible textarea").fill("No terceiro, peça também o cálculo mês a mês.")
        foto(p, "16-conferir-minuta", "Conferir a minuta do colega: está certo ou o que corrigir")
        p.locator("form:visible [data-acao=voltar]").click()
        abrir(p, "Já fiz o que")
        p.locator("[data-situacao=atendido]:visible").first.click()
        p.locator("form:visible textarea").fill("Revisei. Só ajustei o segundo parágrafo.")
        foto(p, "13-responder-pedido", "Responder um colega sem sair do celular")
        with p.expect_navigation():
            p.locator("form:visible [type=submit]").click()
        abrir(p, "Não passar")
        p.locator("[data-acao=confirmar]:visible").click()
        p.wait_for_function("document.querySelector('#aviso').textContent.includes('Carla')")
        foto(p, "14-caso-passado", "Caso passado para a colega, com a nota")
        ctx.close()

        ctx, p = nova_pagina()
        p.goto(base + link_caixa_carla)
        foto(p, "15-quem-recebe", "Quem recebe o caso já vê o que fazer primeiro", True)
        abrir(p, "Réplica", "Arquivos e comprovante").get_by_text("Arquivos e comprovante").click()
        p.wait_for_selector("form[data-envio]")
        prazo = p.url.rsplit("/", 1)[1]
        p.locator("form:has([name=rascunho]) [name=link]").fill("https://example.com/drive/replica")
        with p.expect_navigation():
            p.get_by_role("button", name="Anotar onde está").click()
        p.get_by_role("link", name="Abrir a minuta").wait_for()
        foto(p, "17-prazo", "O prazo: a minuta e a pasta do caso, no Drive do escritório", True)
        p.get_by_text("Prefiro informar o link do comprovante").click()
        p.locator("form:has([name=comprovante]) [name=link]").fill(
            "https://example.com/drive/recibo"
        )
        foto(p, "18-comprovante", "Registro por mensagem ou link")
        with p.expect_navigation():
            p.get_by_role("button", name="Encerrar com este comprovante").click()
        p.get_by_text("Cumprido.").wait_for()
        if caderno.ler(cfg.banco, nailton, prazo)["campos"]["situacao"] != "cumprido":
            raise SystemExit("o comprovante não encerrou o prazo")
        foto(p, "19-prazo-cumprido", "Cumprido, com a prova guardada no caso", True)
        ctx.close()

        ctx, p = nova_pagina()
        p.goto(base + link_chegou)
        foto(p, "20-chegou", "Chegou: três montes, e nada vira prazo sem alguém validar", True)
        with p.expect_navigation():  # as sem dúvida, de uma vez
            p.locator("#com_voce [data-validar]").click()
        if p.locator("#com_voce").count():
            raise SystemExit("validar em bloco falhou")
        sentenca = p.locator("article", has_text="Julgo parcialmente")
        pub = sentenca.get_attribute("data-id")
        sentenca.get_by_role("button", name="É outro prazo").click()
        sentenca.locator("[name=descricao]:visible").fill("Recurso ordinário")
        sentenca.get_by_role("button", name="8 dias úteis").click()
        sentenca.locator(".conta b").wait_for()
        sentenca.get_by_label("Começar").check()
        # a data e o botão na mesma foto, abaixo do cabeçalho fixo
        p.wait_for_timeout(300)  # a conta empurra a página ao aparecer
        sentenca.locator(".conta").evaluate("e => scrollBy(0, e.getBoundingClientRect().top - 260)")
        foto(
            p,
            "21-conta-do-prazo",
            "O texto dá as datas, e a pessoa escolhe com qual trabalhar",
        )
        with p.expect_navigation():
            sentenca.get_by_role("button", name="Criar o prazo").click()
        c = caderno.ler(cfg.banco, gente["carla"], pub)
        feito = caderno.buscar(cfg.banco, gente["dora"], "Recurso ordinário", tipo="processual")
        if feito["itens"][0]["campos"].get("trabalhar_com") != "inicial":
            raise SystemExit("a escolha da data não foi guardada")
        if c["campos"]["destino"] != "virou_prazo" or len(c["fio"]) != 2:
            raise SystemExit("a publicação não virou prazo")
        recado = p.locator("article", has_text="boleto de fevereiro")
        with p.expect_navigation():
            recado.get_by_role("button", name="Sim, guardar nesse caso").click()
        p.get_by_text("Chegou outra coisa?").click()
        p.locator("#novo [name=resumo]").fill("Cliente novo perguntou sobre pensão")
        with p.expect_navigation():
            p.locator("#novo [type=submit]").click()
        p.locator("article", has_text="pensão").wait_for()
        p.locator("#deu > summary").click()
        foto(p, "22-no-que-deu", "No que deu: da publicação ao prazo e ao comprovante", True)
        ctx.close()

        ctx, p = nova_pagina()
        p.goto(base + link_envio)
        foto(p, "06-envio-documentos", "Cliente: abre a pasta que o escritório indicou no Drive")
        p.fill("#nome", "João Batista")
        p.get_by_label("contrato do FIES").check()
        p.fill("#o_que", "O RG eu levo na quinta.")
        foto(p, "07-envio-preenchido", "Depois de mandar, o cliente marca na lista o que mandou")
        p.locator("#enviar").click()
        p.wait_for_selector(".ok")
        foto(
            p,
            "08-envio-recebido",
            "O escritório foi avisado: vira prazo interno de conferência (R-82)",
        )
        ctx.close()

        # importação: a sócia envia a planilha, resolve o que falta e grava
        velha = tmp / "processos.csv"
        velha.write_bytes(demonstracao.planilha_exemplo())
        ctx, p = nova_pagina()
        p.goto(base + views.gerar(cfg.banco, gente["ana"], "importacao")["caminho"])
        p.fill("#trazer [name=sistema]", "Sistema antigo")
        p.set_input_files("[name=arquivo]", str(velha))
        foto(
            p,
            "23-trazer-dados",
            "Trazer ou levar dados: o pedido pronto, ou um arquivo de cada vez",
            True,
        )
        with p.expect_navigation():
            p.get_by_role("button", name="Ler o arquivo").click()
        foto(p, "24-conferir-importacao", "O que entra, o que fica de fora e por quê", True)
        if caderno.buscar(cfg.banco, gente["ana"], texto="Helena Prado")["itens"]:
            raise SystemExit("a planilha entrou antes do ok")
        p.locator("form[data-ajuste=pessoas] select").select_option(label="Nailton Gomes")
        with p.expect_navigation():
            p.locator("form[data-ajuste=pessoas] [type=submit]").click()
        p.get_by_text("6 de 6 linhas entram").wait_for()
        with p.expect_navigation():
            p.get_by_role("button", name="Gravar no Prumo").click()
        p.get_by_text("6 de 6 linhas entraram").wait_for()
        foto(p, "25-importado", "Já está no Prumo, com os totais, e dá para desfazer", True)
        casos = caderno.buscar(cfg.banco, gente["ana"], tipo="caso", texto="Helena")["itens"]
        if len(casos) != 1:  # dois processos da mesma pasta, um caso só
            raise SystemExit("a importação não juntou a pasta em um caso")
        ctx.close()

        # sem planilha: só os números, um por linha
        ctx, p = nova_pagina()
        p.goto(base + views.gerar(cfg.banco, gente["ana"], "importacao")["caminho"])
        p.locator("#so-numeros > summary").click()
        p.fill("#lista textarea", demonstracao.LISTA_EXEMPLO)
        with p.expect_navigation():
            p.locator("#lista [type=submit]").click()
        p.get_by_text("De quem são estes processos?").wait_for()
        foto(
            p, "49-lista-de-processos", "Só os números: o que está errado e de quem é cada um", True
        )
        ctx.close()

        # primeiro acesso: a sócia convida, a estagiária nova pega o código e liga a IA
        ctx, p = nova_pagina()
        p.goto(base + views.gerar(cfg.banco, gente["ana"], "equipe")["caminho"])
        p.locator("#chamar").get_by_label("Nome").fill("Maria Alves")
        p.locator("#chamar").get_by_label("Função").select_option("estagiario")
        p.get_by_role("button", name="Criar o convite").click()
        item = p.locator("#chamado")
        item.get_by_role("link", name="Enviar pelo WhatsApp").wait_for()
        foto(p, "26-equipe", "Convidar: só o nome e a função, e sai o link")
        mensagem = item.locator("[data-copiar]").get_attribute("data-copiar")
        ctx.close()
        ctx, p = nova_pagina()
        p.goto(base + "/convite/" + mensagem.split("/convite/")[1])
        p.get_by_role("button", name="Mostrar o meu código").click()
        p.get_by_role("button", name="Mostrar outro código").wait_for()
        foto(p, "27-convite", "Convite: copiar o endereço, colar na IA e digitar o código", True)
        p.get_by_text("A minha IA se configura sozinha").click()
        p.get_by_role("button", name="Copiar o recado para a minha IA").click()
        p.get_by_role("button", name="Copiar outro recado").wait_for()
        codigo = p.locator("#codigo").inner_text()
        volta = "https://claude.ai/api/mcp/auth_callback"
        app = p.request.post(
            base + "/register",
            data={"redirect_uris": [volta], "token_endpoint_auth_method": "none"},
        ).json()
        pedido = p.request.get(
            base + "/authorize",
            params={
                "client_id": app["client_id"],
                "redirect_uri": volta,
                "response_type": "code",
                "code_challenge": "x" * 43,
                "code_challenge_method": "S256",
                "state": "s",
            },
            max_redirects=0,
        ).headers["location"]
        p.goto(base + "/entrar/" + pedido.rsplit("/", 1)[1])
        p.fill("[name=codigo]", codigo)
        foto(p, "28-conectar", "A IA pede acesso, a pessoa digita o código e pronto", True)
        destinos = []

        def sem_sair_daqui(rota) -> None:
            """Lê para onde o login manda, sem visitar o site: rota não pega redirecionamento."""
            destinos.append(rota.fetch(max_redirects=0).headers.get("location", ""))
            rota.fulfill(body="de volta ao Claude")

        ctx.route("**/entrar/**", sem_sair_daqui)
        p.get_by_role("button", name="Conectar").click()
        p.get_by_text("de volta ao Claude").wait_for()
        foi_para = destinos[0]
        if not (foi_para.startswith(volta) and "code=" in foi_para and "state=s" in foi_para):
            raise SystemExit("o login não voltou ao aplicativo com o código")
        ctx.close()

        # cenário B: a controladora pede, a sentença chega, a IA faz e o advogado aprova
        dora = gente["dora"]
        nova_ia = escritorio.montar_equipe(cfg.banco, ana, [IA_DEMO], confirmar=True)["ias"][0]
        analista = Ator(nova_ia["id"], nova_ia["nome"], "agente")
        ensaio = markdown.ensaio_do_fluxo(fluxos.salvar(cfg.banco, dora, **FLUXO_DEMO))
        fluxos.salvar(cfg.banco, dora, **FLUXO_DEMO, confirmar=True)
        processo = caderno.buscar(cfg.banco, ana, tipo="processo", caso=fies)["itens"][0]["id"]
        sentenca = {"processo": processo, "data": os.environ["PRUMO_HOJE"], "teor": SENTENCA}
        nova = chegou.registrar_publicacao(cfg.banco, dora, sentenca)["id"]
        # nada entra na agenda antes: a pessoa escolhe a data, e só aí o fluxo abre os passos
        ctx, p = nova_pagina()
        p.goto(base + link_chegou)
        cartao = p.locator(f"article[data-id={nova}]")
        cartao.scroll_into_view_if_needed()
        foto(p, "70-escolher-a-data", "Dúvida: o motivo, as datas possíveis e a pessoa escolhe")
        with p.expect_navigation():
            cartao.locator("[data-escolha]").first.click()
            p.locator(".prumo-dialogo [data-aceitar]").click()
        if caderno.ler(cfg.banco, ana, nova)["campos"]["destino"] != "virou_prazo":
            raise SystemExit("a data escolhida na tela não foi gravada")
        ctx.close()
        tarefa = caderno.buscar(
            cfg.banco, analista, tipo="tarefa", filtros={"quem": analista.pessoa_id}
        )["itens"][0]["id"]
        trabalho.pegar(cfg.banco, analista, tarefa)
        trabalho.entregar(
            cfg.banco,
            analista,
            tarefa,
            texto=ANALISE,
            recado="Cabe apelação. A mensagem ao cliente está no fim, para você ajustar e enviar.",
        )
        regra_html = tmp / "regra.html"
        regra_html.write_text(
            pagina_conversa(
                base + "/estatico",
                "Quando sair sentença improcedente, pede à IA a análise para o "
                "recurso e uma mensagem pronta para o cliente.",
                "fluxos(…)",
                ensaio,
                "Fluxo: primeiro o ensaio, depois o ok",
            ),
            encoding="utf-8",
        )
        ctx, p = nova_pagina()
        p.goto(regra_html.as_uri())
        foto(p, "30-regra", "Fluxo: a IA mostra o que ele abriria antes de valer", True)
        p.goto(base + views.gerar(cfg.banco, ana, "equipe")["caminho"])
        cartao = p.locator(".pessoa", has_text=IA_DEMO["nome"])
        cartao.locator("> summary").click()
        cartao.scroll_into_view_if_needed()
        cartao.get_by_text("Na fila: 0 · esperando uma pessoa: 1").wait_for()
        foto(p, "31-ia-na-equipe", "A IA do escritório tem fila e uma pessoa que responde por ela")
        # o caso já mudou de mãos nas fotos da passagem: confere quem responde por ele hoje
        responsavel = caderno.ler(cfg.banco, ana, fies)["campos"]["responsavel"]
        dono = next(g for g in gente.values() if g.pessoa_id == responsavel)
        p.goto(base + views.gerar(cfg.banco, dono, "caixa")["caminho"])
        cartao = abrir(p, "Precisa corrigir")
        cartao.scroll_into_view_if_needed()
        foto(p, "32-ia-entregou", "A IA entregou; quem confere e envia ao cliente é uma pessoa")
        cartao.get_by_role("button", name="Está certo").click()
        p.wait_for_selector("#aviso:visible")
        ctx.close()

        # piloto: painel do sócio, protocolo por um executor e agenda no calendário do celular
        protocolos.ligar(cfg.banco, ana, "Robô do Tribunal")
        with db.transacao(cfg.banco) as con:
            con.execute("UPDATE pessoa SET oab = 'RN 1234' WHERE id = ?", (dono.pessoa_id,))
        prazo = next(
            x
            for x in caderno.buscar(cfg.banco, dono, tipo="prazo processual")["itens"]
            if caderno.ler(cfg.banco, dono, x["id"])["campos"]["responsavel"] == dono.pessoa_id
            and caderno.ler(cfg.banco, dono, x["id"])["campos"]["situacao"]
            not in ("cumprido", "dispensado", "perdido")
        )["id"]
        final = {"link": "https://example.com/drive/peca-final", "nome": "peca-final.pdf"}
        entregue = trabalho.entregar(cfg.banco, dono, prazo, **final)
        with db.leitura(cfg.banco) as con:
            c = json.loads(
                con.execute(
                    "SELECT campos_json FROM nota WHERE id = ?", (entregue["id"],)
                ).fetchone()["campos_json"]
            )
        if c.get("revisor"):
            revisor = next(g for g in gente.values() if g.pessoa_id == c["revisor"])
            trabalho.conferir(cfg.banco, revisor, entregue["id"], True)
        copia.fazer(cfg.banco, tmp / "copias")
        ctx, p = nova_pagina()
        vitrine_html = web.renderizar_inicio(vitrine.NOME, vitrine.equipe())
        p.route("**/vitrine", lambda r: r.fulfill(body=vitrine_html, content_type="text/html"))
        p.goto(base + "/vitrine")
        foto(p, "37-demonstracao", "Demonstração aberta: escolha uma pessoa ou ligue a sua IA")
        p.goto(base + views.gerar(cfg.banco, ana, "caixa")["caminho"] + "?ver=lista")
        foto(p, "33-painel", "A lista do dia da sócia, com o que parou no escritório", True)
        p.goto(base + views.gerar(cfg.banco, ana, "caixa")["caminho"].replace("caixa", "mais"))
        p.get_by_role("link", name="Comandos prontos para a sua IA").click()
        p.locator("[data-comando]").first.click()
        p.get_by_text("Copiado.").wait_for()
        foto(p, "99-comandos-prontos", "Comandos prontos: copiar, colar na IA e resolver", True)
        p.go_back()
        foto(p, "33-mais", "Mais: o que parou, os números, a equipe e os ajustes", True)
        # o computador: o escritório numa página, um painel por perfil
        tela = navegador.new_context(viewport={"width": 1440, "height": 900}, locale="pt-BR")
        q = tela.new_page()
        for quem, nome, legenda in (
            (
                "ana",
                "95-computador-socio",
                "No computador, a sócia: a semana da equipe numa página",
            ),
            (
                "dora",
                "96-computador-controladoria",
                "Controladoria: validar várias publicações juntas",
            ),
            ("eva", "97-computador-secretaria", "Secretaria: o dia de todos, hora a hora"),
            (
                "nailton",
                "98-computador-operacional",
                "Advogado e estagiário: o que fazer, com o caso ao lado",
            ),
        ):
            q.goto(base + views.gerar(cfg.banco, gente[quem], "painel")["caminho"])
            foto(q, nome, legenda)
        tela.close()
        # o advogado pede à IA uma lista fixa
        parada = {"o_que": "Retornar à Padaria do Zé sobre a proposta", "quem": "Nailton"}
        parada = caderno.registrar(cfg.banco, nailton, "tarefa", parada)["id"]
        with db.transacao(cfg.banco) as con:
            con.execute(
                "UPDATE nota SET atualizada_em = datetime(atualizada_em, '-9 days') || '+00:00' "
                "WHERE id = ?",
                (parada,),
            )
        fixar = {"titulo": "Propostas sem retorno", "tipo": "tarefa", "parado_ha": 7}
        meu_painel.mudar(cfg.banco, nailton, {"fixar": fixar})
        dele = base + views.gerar(cfg.banco, nailton, "caixa")["caminho"]
        p.goto(dele)
        foto(p, "51-painel-do-jeito-da-pessoa", "Uma lista fixa, embaixo da lista do dia", True)
        p.goto(dele.replace("/caixa", "/mais"))
        p.locator("#meu-painel summary").click()
        p.locator("#meu-painel").scroll_into_view_if_needed()
        foto(p, "52-mudar-ou-cancelar", "Listas fixas pela conversa, e cancelar o link")
        p.goto(base + views.gerar(cfg.banco, ana, "caixa")["caminho"].replace("caixa", "lista"))
        p.get_by_text("Filtrar por pessoa").click()
        foto(p, "53-lista-com-filtros", "Qualquer número abre a lista, com filtros simples", True)

        # uma IA de fora: o sócio cria o endereço, ela faz tarefa e traz dados
        fora = agente_demo(cfg.banco, ana, fies, base)
        p.goto(base + views.gerar(cfg.banco, ana, "equipe")["caminho"] + "/agentes")
        foto(p, "54-agentes-de-ia", "Assentos: escolha o trabalho e diga qual IA vai fazer", True)
        sugestoes(cfg.banco, ana)
        importar = views.gerar(cfg.banco, ana, "importacao")["caminho"]
        do_grok = importacao.listar(cfg.banco, ana)[0]["id"]
        p.goto(f"{base}{importar}/{do_grok}")
        foto(p, "54b-sugestoes", "O que a IA achou, com a frase que prova", True)
        p.goto(base + views.gerar(cfg.banco, ana, "equipe")["caminho"] + "/agentes")
        foto(p, "54d-caderninho", "O caderninho: o que a pessoa escreve e o que a IA propõe", True)
        r = assentos.ocupar(cfg.banco, ana, "tribunal", "Muse", cfg.escritorio, base)
        p.goto(r["url"])
        foto(p, "54c-assento-tribunal", "Assento Tribunal: o endereço que a IA recebe", True)
        p.goto(fora)
        p.get_by_text("Mandar para conferência").wait_for()
        foto(p, "55-ponte-com-a-ia", "A outra IA não consegue enviar? A pessoa copia e cola aqui")
        p.goto(base + views.gerar(cfg.banco, ana, "equipe")["caminho"])
        p.get_by_text("Levar os dados embora").click()
        p.locator("#levar").evaluate("f => scrollTo(0, f.closest('.item').offsetTop - 150)")
        foto(p, "56-levar-os-dados", "O escritório baixa tudo quando quiser")
        meu_painel.mudar(cfg.banco, nailton, {"padrao": True})
        repetido, tel = {"nome": "Construtora Sol Ltda."}, "84 99999-0000"
        fica = caderno.registrar(cfg.banco, ana, "cliente", repetido)["id"]
        sai = caderno.registrar(cfg.banco, ana, "cliente", {**repetido, "telefone": tel})["id"]
        p.goto(base + views.gerar(cfg.banco, ana, "arrumar")["caminho"])
        foto(p, "38-arrumar", "Cadastros repetidos: a pessoa decide na tela", True)
        p.get_by_text("Listas do escritório").click()
        p.get_by_text("Listas do escritório").scroll_into_view_if_needed()
        foto(p, "68-listas", "A IA escolhe entre estas opções, e o escritório acrescenta as suas")
        for botao, some in (
            (p.locator(f"[data-pares*='{sai}'] [data-juntar]"), "Feito há pouco"),
            (p.get_by_role("button", name="Desfazer").last, "Parecem repetidos"),
        ):
            with p.expect_navigation():
                botao.first.click()
                if some == "Feito há pouco":
                    p.locator(".prumo-dialogo [data-aceitar]").click()
            p.get_by_text(some).first.wait_for()
        if caderno.ler(cfg.banco, ana, sai)["campos"].get("telefone") != tel or not fica:
            raise SystemExit("juntar e desfazer pela tela não devolveu o cadastro")
        p.goto(base + views.gerar(cfg.banco, dono, "trabalho", {"trabalho": prazo})["caminho"])
        p.get_by_role("button", name="Conferir antes de enviar").click()
        p.get_by_role("button", name="Protocolar agora").wait_for()
        foto(
            p, "34-protocolar", "Antes de protocolar, a pessoa confere o que vai ao tribunal", True
        )
        with p.expect_navigation():
            p.get_by_role("button", name="Protocolar agora").click()
        p.get_by_text("Na fila para protocolar").wait_for()
        p.wait_for_timeout(4200)  # o aviso some e a situação fica
        foto(p, "35-na-fila", "O prazo segue aberto até o registro de cumprimento")
        p.goto(base + views.gerar(cfg.banco, ana, "caixa")["caminho"].removesuffix("/caixa"))
        with p.expect_navigation():
            p.get_by_role("button", name="Ver a agenda no calendário do celular").click()
        p.get_by_role("link", name="iPhone ou Mac").wait_for()
        foto(p, "36-calendario", "A agenda do Prumo dentro do calendário do celular", True)
        p.goto(base + views.gerar(cfg.banco, ana, "caixa")["caminho"].replace("caixa", "mais"))
        p.locator("#entrar-direto summary").click()
        p.locator("#entrar-direto").scroll_into_view_if_needed()
        foto(p, "58-entrada-fixa", "Entrar no celular sem pedir link todo dia")
        ctx.close()

        # plano B do diário: o CNJ é simulado; a página é a de verdade
        with db.transacao(cfg.banco) as con:
            con.execute("UPDATE pessoa SET oab = NULL WHERE id != ?", (gente["ana"].pessoa_id,))
            con.execute(
                "UPDATE pessoa SET oab = 'RN 1', email = 'ana@n3w.exemplo' WHERE id = ?",
                (gente["ana"].pessoa_id,),
            )
        ctx, p = nova_pagina()
        ctx.route("https://comunicaapi.pje.jus.br/**", lambda r: r.abort())
        p.goto(base + views.gerar(cfg.banco, gente["ana"], "diario")["caminho"])
        p.get_by_role("button", name="Buscar agora").click()
        p.get_by_text("O navegador não deixou").wait_for()
        foto(
            p, "29-diario-plano-b", "Diário: o navegador busca quando o servidor não alcança", True
        )
        achada = {
            "id": 1,
            "data_disponibilizacao": os.environ["PRUMO_HOJE"],
            "siglaTribunal": "TJRN",
            "texto": "Intimação de teste do plano B.",
        }
        resposta = {"status": "success", "count": 1, "items": [achada]}
        ctx.unroute("https://comunicaapi.pje.jus.br/**")
        ctx.route(
            "https://comunicaapi.pje.jus.br/**",
            lambda r: r.fulfill(json=resposta, headers={"Access-Control-Allow-Origin": "*"}),
        )
        p.get_by_role("button", name="Tentar de novo").click()
        p.get_by_text("Tudo lido até hoje").wait_for(timeout=45_000)
        if "1 publicação nova" not in p.locator("#andamento").inner_text():
            raise SystemExit(f"o navegador não entregou: {p.locator('#andamento').inner_text()}")
        ctx.close()

        # notícias: o advogado lê, aprova e manda; o cliente abre a página dele
        ctx, p = nova_pagina()
        p.goto(base + link_caixa_carla)  # o caso do João passou para a Carla: a notícia foi junto
        abrir(p, "Notícias para clientes").click()
        aprovar = p.get_by_role("button", name="Está bom, aprovar")
        aprovar.wait_for()
        try:  # a caixa cresce quando o script da página termina de carregar
            p.wait_for_function(
                "(t => t.scrollHeight <= t.clientHeight + 1)"
                "(document.querySelector('[name=texto]'))",
                timeout=5000,
            )
        except Demorou:
            raise SystemExit("o texto a aprovar aparece cortado") from None
        foto(p, "39-noticias", "Notícias: a IA escreve, o advogado lê, ajusta e aprova", True)
        aprovar.click()
        zap = p.get_by_role("link", name="Mandar pelo WhatsApp")
        zap.wait_for()
        recado = p.locator(".recado").inner_text()
        if not zap.get_attribute("href").startswith("https://wa.me/5584999990001?text="):
            raise SystemExit("o link do WhatsApp saiu errado")
        foto(p, "40-noticia-aprovada", "Aprovada: um toque abre o WhatsApp com o recado pronto")
        p.get_by_role("button", name="Já mandei").click()
        p.get_by_text("Anotado: mandada hoje.").wait_for()
        p.reload()
        if p.get_by_role("button", name="Já mandei").count():
            raise SystemExit("a notícia mandada continuou na lista")
        caminho = re.search(r"/cliente/[\w-]+", recado).group()
        p.goto(base + caminho)
        foto(p, "41-pagina-do-cliente", "O cliente lê, manda documentos e tira dúvidas", True)
        p.fill("#recado", "Os boletos podem ser em foto?")
        p.locator("#enviar").click()
        p.get_by_text("Recebido. O escritório foi avisado.").wait_for()
        ctx.close()

        # avisos por e-mail: cada pessoa liga o seu e confirma pelo link que chega
        cartas: list[str] = []
        correio.por_smtp = lambda cfg, para, assunto, texto: cartas.append(texto) or ""
        ctx, p = nova_pagina()
        p.goto(base + link_caixa.replace("/caixa", "/mais"))
        p.locator("#avisos-email summary").click()
        p.fill("#avisos-email [name=email]", "nailton@limacosta.example")
        p.select_option("#avisos-email [name=resumo]", "08:30")
        p.locator("#avisos-email [type=submit]").scroll_into_view_if_needed()
        foto(p, "47-avisos-por-email", "Cada um liga os próprios avisos e o resumo da manhã")
        p.locator("#avisos-email [type=submit]").click()
        p.get_by_text("Abra e toque em confirmar").wait_for()
        p.goto(base + re.search(r"/avisos/\S+", cartas[0]).group())
        foto(p, "48-confirmar-email", "Nada sai antes de a pessoa confirmar o endereço")
        p.get_by_role("button", name="Sim, receber aqui").click()
        p.get_by_text("Pronto. Os avisos vão para").wait_for()
        ctx.close()

        # para decidir: a pergunta que a IA não resolveu, e o que falta no Prumo
        ctx, p = nova_pagina()
        p.goto(base + link_caixa)
        abrir(p, "precisa que você decida").click()
        p.get_by_role("button", name="É do FIES", exact=True).wait_for()
        foto(p, "61-para-decidir", "Para decidir: a IA ficou em dúvida e pergunta", True)
        p.get_by_text("Falta algo no Prumo?").click()
        p.get_by_label("Conte com as suas palavras").fill(
            "Queria ver os prazos separados por comarca. Hoje eu rolo a lista inteira."
        )
        with p.expect_navigation():
            p.get_by_role("button", name="Ver como vai").click()
        mandar = p.get_by_role("button", name="Enviar", exact=True)
        mandar.scroll_into_view_if_needed()
        p.wait_for_timeout(4200)  # o aviso some
        foto(p, "62-pedir-ao-prumo", "Faltou algo? A pessoa lê o texto exato antes de enviar")
        with p.expect_navigation():
            mandar.click()
        ctx.close()
        ctx, p = nova_pagina()
        p.goto(f"{base}/mestre/{mestre.nova_chave(cfg.mestre)}")
        p.get_by_role("button", name="Vou fazer", exact=True).wait_for()
        foto(p, "63-pedidos-dos-escritorios", "Quem hospeda vê os pedidos de todos e responde")
        p.get_by_text("Listas de todos os escritórios").click()
        foto(p, "69-listas-de-todos", "Quem hospeda muda as opções de todos os escritórios")
        ctx.close()

        # vários escritórios num endereço: quem hospeda cria mais um e manda o convite
        varios = Config(
            escritorios=tmp / "e",
            url_publica=cfg.url_publica,
            contas=100,
            responsavel="Exemplo Tecnologia Ltda.",
            contato="fale@prumo.example",
        )
        sorteio = iter(("k7pm", "m3xq", "t9wd", "h4rc"))  # sempre os mesmos, para a foto não mudar
        chaves.novo_escritorio = lambda: next(sorteio)
        for nome, socio in (("N3W Advocacia", "Nailton Gomes"), ("Souza e Souza", "Hugo Souza")):
            escritorios.criar(varios, nome, socio)
        with servidor(varios, predio.criar(varios)) as endereco:
            ctx, p = nova_pagina()
            p.goto(f"{endereco}/mestre/{mestre.nova_chave(varios.mestre)}/escritorios")
            p.get_by_text("Criar escritório").click()
            p.get_by_label("Nome do escritório").fill("Prado Advocacia")
            p.get_by_label("Nome completo do primeiro sócio").fill("Íris Prado")
            p.get_by_role("button", name="Criar", exact=True).click()
            p.get_by_role("button", name="Copiar o recado").wait_for()
            p.evaluate(
                "() => { const c = document.querySelector('#convite');"
                "c.value = c.value.replace(/t9wd\\..*/, 't9wd.Qm4…'); }"
            )
            foto(p, "64-escritorios", "Quem hospeda cria o escritório e manda o convite", True)
            # a página de lançamento, e a conta que a própria pessoa cria
            p.goto(endereco)
            p.wait_for_timeout(2800)  # a pauta termina de se escrever
            foto(p, "65-lancamento", "A página de lançamento, com o pedido pronto para a IA", True)
            p.goto(f"{endereco}/conta?nome=Rosa+Nunes&oab=RN+4321")
            foto(p, "66-criar-a-conta", "Nome e OAB bastam para criar a conta", True)
            p.get_by_role("checkbox").check()
            p.get_by_role("button", name="Criar a conta").click()
            p.get_by_text("A conta está pronta").wait_for()
            foto(p, "67-conta-pronta", "A conta criada já mostra como ligar a IA")
            ctx.close()

        # relatórios: o que se fez para um cliente, e a carteira
        ctx = navegador.new_context(**celular, locale="pt-BR")
        p = ctx.new_page()
        caixa_ana = views.gerar(cfg.banco, ana, "caixa")["caminho"]
        p.goto(f"{base}{caixa_ana.removesuffix('/caixa')}/relatorio")
        p.get_by_text("Mudar o período").click()
        p.locator("select[name=cliente]").select_option(label="João Batista Silva")
        p.get_by_role("button", name="Mostrar").click()
        p.get_by_text("Prazos internos feitos").wait_for()
        foto(p, "68-relatorio", "O que se fez para um cliente no mês, pronto para imprimir", True)
        ontem = (hoje() - timedelta(days=1)).isoformat()
        boletim = f"relatorio?tipo=boletim&de={ontem}&ate={ontem}"
        p.goto(f"{base}{caixa_ana.removesuffix('/caixa')}/{boletim}")
        p.get_by_text("Registrou:").first.wait_for()
        foto(p, "82-boletim", "O boletim de ontem: o que entrou e saiu no nome de cada um", True)
        p.goto(f"{base}{caixa_ana.removesuffix('/caixa')}/relatorio?tipo=carteira")
        p.get_by_text("Por responsável").wait_for()
        foto(p, "69-carteira", "A carteira por área, responsável e cliente", True)

        # o risco dos processos: a IA do Nailton sugere, a Ana confirma, e entra no relatório do mês
        obra = dados["casos"]["obra"]["id"]
        achados = caderno.buscar(cfg.banco, ana, tipo="processo", limite=50)["itens"]
        campos = {
            "processo": next(
                x["id"]
                for x in achados
                if caderno.ler(cfg.banco, ana, x["id"])["campos"]["caso"] == obra
            ),
            **{"chance": "provavel", "valor": 180000.0},
            "por_que": "O laudo atribui o atraso à construtora e afasta a chuva como motivo.",
        }
        caderno.registrar(cfg.banco, nailton, "risco", campos)
        p.goto(f"{base}{caixa_ana}")
        cartao = abrir(p, "provável, R$", "Confirmar")
        cartao.evaluate("c => scrollTo(0, c.offsetTop - 150)")
        foto(p, "72-risco-a-confirmar", "O risco que a IA sugeriu espera o ok do advogado")
        cartao.get_by_role("button", name="Confirmar").click()
        cartao.wait_for(state="detached")
        # um que terminou bem: sai do risco e entra no que a defesa evitou
        cliente = caderno.ler(cfg.banco, ana, obra)["campos"]["cliente"]
        campos = {"titulo": "Rescisão — Laura x Construtora", "cliente": cliente, "polo": "passivo"}
        campos["responsavel"] = ana.pessoa_id
        fim = caderno.registrar(cfg.banco, ana, "caso", campos)["id"]
        campos = {"numero": "0844444-54.2025.8.20.5001", "caso": fim}
        fim = caderno.registrar(cfg.banco, ana, "processo", campos)["id"]
        campos = {"processo": fim, "chance": "evitada", "valor": 65000.0}
        campos["por_que"] = "Improcedente, transitou em julgado."
        fim = caderno.registrar(cfg.banco, ana, "risco", campos)["id"]
        trabalho.conferir(cfg.banco, ana, fim, True)
        p.goto(f"{base}{caixa_ana.removesuffix('/caixa')}/relatorio?tipo=risco")
        p.get_by_text("Processo por processo").wait_for()
        foto(p, "73-risco-do-mes", "O risco de cada processo, somado para a contabilidade", True)
        p.goto(f"{base}{caixa_ana.removesuffix('/caixa')}/chegou")
        cartao = p.locator("article", has_text="Processo novo contra")
        cartao.evaluate("c => scrollTo(0, c.offsetTop - 150)")
        foto(p, "74-processo-novo", "O radar achou uma ação contra o cliente: é nosso?")
        cartao.get_by_role("button", name="É nosso: abrir o caso").click()
        cartao.locator("form:visible button[type=submit]").click()
        cartao.wait_for(state="detached")
        ctx.close()

        # fechar o dia: uma resposta por item, e o que travou pede ajuda
        for o_que, dias in (("Ligar para o perito", 0), ("Pedir a certidão de matrícula", 1)):
            campos = {"o_que": o_que, "quem": nailton.pessoa_id, "caso": fies}
            campos["ate_quando"] = (date.fromisoformat(DIA_FIXO) - timedelta(days=dias)).isoformat()
            caderno.registrar(cfg.banco, ana, "tarefa", campos)
        ctx, p = nova_pagina()
        p.goto(base + link_caixa)
        abrir(p, "Fechar o dia").click()
        p.get_by_role("button", name="Travou").first.wait_for()
        foto(p, "43-fechar-o-dia", "Fechar o dia: já fiz, fica para depois ou travou", True)
        p.get_by_role("button", name="Travou").first.click()
        p.get_by_label("O que está travando?").first.fill("Falta o contato do perito")
        with p.expect_navigation():
            p.get_by_role("button", name="Pedir ajuda").first.click()
        ctx.close()

        # a Carla vê a agenda de todos: do que não acompanha, só o horário tomado
        ctx, p = nova_pagina("semana")
        todos = views.gerar(cfg.banco, gente["carla"], "agenda", {"pessoa": "escritorio"})
        p.goto(base + todos["caminho"])
        p.get_by_text("Fora dos seus casos").first.wait_for()
        foto(p, "45-agenda-ocupado", "Agenda da equipe: do caso alheio, só o horário tomado")
        ctx.close()

        # quem vê o quê: o sócio abre ou limita por pessoa
        ctx, p = nova_pagina()
        p.goto(base + views.gerar(cfg.banco, ana, "equipe")["caminho"])
        cartao = p.locator(f'.pessoa[data-id="{nailton.pessoa_id}"]')
        cartao.locator("> summary").click()
        cartao.get_by_role("button", name="Deixar ver todos os casos").wait_for()
        cartao.evaluate("c => scrollTo(0, c.offsetTop - 90)")
        foto(p, "46-quem-ve-o-que", "Equipe: o sócio decide quem vê todos os casos")
        cartao.get_by_role("link", name="Deixou o escritório").click()
        p.get_by_text("Quem recebe tudo").wait_for()
        foto(p, "71-saiu-do-escritorio", "Quem saiu: o que está com a pessoa e quem recebe", True)
        ctx.close()

        # trazer do sistema antigo: a sócia cria o pedido e cola numa IA com navegador
        ctx, p = nova_pagina()
        p.goto(base + views.gerar(cfg.banco, gente["ana"], "importacao")["caminho"])
        p.get_by_label("Qual sistema?", exact=True).fill("Sistema antigo")
        p.locator("#pedido").get_by_role("button", name="Criar o pedido").click()
        p.get_by_role("button", name="Copiar o pedido").wait_for()
        foto(p, "76-pedido-para-a-ia", "Trazer do sistema antigo: um texto para colar numa IA")
        p.goto(
            base + p.locator("#pronto .recado").text_content().split(cfg.url_publica)[1].split()[0]
        )
        p.get_by_label("O que é").select_option("processos")
        p.get_by_label("Cole a tabela").fill(demonstracao.planilha_exemplo().decode("cp1252"))
        p.get_by_role("button", name="Mandar", exact=True).click()
        p.locator("#resposta").wait_for()
        foto(p, "77-mandar-dados", "A IA que não consegue enviar cola a tabela e lê a resposta")
        # na volta, a IA conta como foi, e a sócia vê quem parou
        p.locator("#visita [name=recado]").fill("pediu o código do celular")
        p.get_by_role("button", name="Não consegui").click()
        p.get_by_text("Avisei o escritório").wait_for()
        importar = views.gerar(cfg.banco, gente["ana"], "importacao")["caminho"]
        p.goto(base + importar)
        p.get_by_text("Sistemas ligados pela sua IA").evaluate(
            "x => scrollTo(0, x.offsetTop - 300)"
        )
        foto(p, "78-acompanhar", "Trazer dados: os sistemas que a IA acompanha, e o que parou")
        p.locator("#levar [name=sistema]").fill("Projuris")
        p.locator("#levar [name=cliente]").fill("Construtora Atlântico")
        p.locator("#levar [type=submit]").click()
        p.locator("#pronto-levar button").wait_for()
        foto(p, "80-levar", "Levar para outro sistema: só o que é de um cliente")
        levar = p.locator("#pronto-levar .recado").text_content().split(cfg.url_publica)[1]
        p.goto(base + levar.split()[0])
        p.locator("#consulta textarea").fill(
            'SELECT p.numero AS "Processo", c.nome AS "Cliente"\nFROM processo p\n'
            "JOIN caso k ON k.id = p.caso\nJOIN cliente c ON c.id = k.cliente"
        )
        p.get_by_role("button", name="Ver", exact=True).click()
        p.locator("#linhas td").first.wait_for()
        foto(p, "81-consulta", "A IA de fora monta a planilha que o outro sistema pede")
        ctx.close()

        # a primeira conversa: o que o diário mostrou e as poucas perguntas (partes inventadas)
        partes = {
            "processos": 48,
            "ativos": 48,
            "lidas": 60,
            "total": 60,
            "fora_da_carteira": 48,
            "com_cliente": 21,
            "restritos": 0,
            "sem_partes": 0,
            "areas": [("Cível", 26), ("Trabalhista", 14), ("Previdenciário", 8)],
            "lista": "",
            "da_casa": [],
            "parados": 0,
            "deixados": [],
            "provaveis": [
                {
                    "nome": "Maria Aparecida Souza",
                    "processos": 3,
                    "porque": "a sua OAB aparece como advogado desta parte",
                },
                {
                    "nome": "Construtora Atlântico Ltda.",
                    "processos": 2,
                    "porque": "já é seu cliente em outro processo",
                },
            ],
            "quem": [
                {"nome": "Banco Exemplo S.A.", "processos": 17, "contra": ["João B.", "Rita M."]},
                {"nome": "Mercado Modelo Ltda.", "processos": 5, "contra": ["Pedro A."]},
            ],
        }
        primeira = tmp / "primeira.html"
        primeira.write_text(
            pagina_conversa(
                base + "/estatico",
                "Me ajuda a montar o escritório",
                "diario(processos=true)",
                markdown.processos_achados(partes),
                "Duas respostas resolvem 22 processos",
            ),
            encoding="utf-8",
        )
        ctx, p = nova_pagina()
        p.goto(primeira.as_uri())
        foto(
            p,
            "44-ia-carteira-pelo-diario",
            "IA: a carteira sai do diário",
            True,
        )
        ctx.close()

        conversa = tmp / "conversa.html"
        conversa.write_text(
            pagina_conversa(
                base + "/estatico",
                "O João do FIES mandou mensagem perguntando como está o processo dele. "
                "Me dá um resumo para eu responder.",
                'contexto_do_caso(id, para="cliente")',
                ctx_cliente,
                "Resumo para o cliente, vindo da base de conhecimento",
            ),
            encoding="utf-8",
        )
        ctx, p = nova_pagina()
        p.goto(conversa.as_uri())
        foto(
            p,
            "09-ia-resumo-para-cliente",
            "IA: resumo do caso para o cliente, sem dado interno",
            True,
        )
        ctx.close()

        # a equipe que falta, de uma vez
        falta = [
            {"nome": n, "papel": "advogado", "email": e}
            for n, e in (("Lia Prado", "lia@demo.adv.br"), ("Otto Reis", "otto@demo.adv.br"))
        ]
        escritorio.montar_equipe(cfg.banco, gente["ana"], falta, confirmar=True)
        ctx, p = nova_pagina()
        p.goto(base + views.gerar(cfg.banco, gente["ana"], "equipe")["caminho"])
        with p.expect_navigation():  # a recarga fecharia o cartão aberto antes dela
            p.locator("[data-por-email='']").click()
        p.locator(".pessoa", has_text="Otto").locator("> summary").click()
        p.get_by_text("Convite enviado hoje para otto@demo.adv.br").wait_for()
        foto(p, "50-convites-de-uma-vez", "Um convite por e-mail para cada pessoa da equipe")
        ctx.close()
        navegador.close()

    if args.site:
        montar_site(Path(args.site), destino, fotos, cfg, gente)
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


def montar_site(site: Path, telas: Path, fotos, cfg: Config, gente) -> None:
    """Galeria + telas em modo demonstração, tudo estático."""
    if site.exists():
        shutil.rmtree(site)
    (site / "telas").mkdir(parents=True)
    (site / "demo").mkdir()
    shutil.copytree(web.PASTA_ESTATICA, site / "estatico")
    for nome, _ in fotos:
        shutil.copy(telas / f"{nome}.png", site / "telas" / f"{nome}.png")

    # telas vivas em modo demonstração (sem servidor)
    demo_db = Path(tempfile.mkdtemp()) / "demo.db"

    db.migrar(demo_db)
    g, _ = demonstracao.criar_equipe(demo_db)
    d = demonstracao.popular(demo_db, g)
    rotas = {"escritorio": "agenda-escritorio.html"}
    for p in g.values():
        if p.papel in ("socio", "advogado"):
            rotas[p.pessoa_id] = f"agenda-{p.nome.split()[0].lower()}.html"
    for alvo, arquivo in rotas.items():
        (site / "demo" / arquivo).write_text(
            web.renderizar_agenda(
                demo_db,
                g["ana"],
                cfg.escritorio,
                base="#",
                pessoa=alvo,
                estatico="../estatico",
                demo=True,
                links=rotas,
            ),
            encoding="utf-8",
        )
    abas = {
        "caixa": "para-voce.html",
        "chegou": "chegou.html",
        "agenda": "minha-agenda.html",
        "mais": "mais.html",
    }
    da_socia = abas | {"caixa": "painel.html", "mais": "mais-escritorio.html"}
    for quem, arquivo, dela in (("nailton", "mais", abas), ("ana", "mais-escritorio", da_socia)):
        pagina = web.renderizar_mais(
            *(demo_db, g[quem], cfg.escritorio, "#", dela),
            estatico="../estatico",
            demo=True,
            base_trabalho="trabalho",
        )
        (site / "demo" / f"{arquivo}.html").write_text(pagina, encoding="utf-8")
    (site / "demo" / "comandos.html").write_text(
        web.renderizar_comandos(
            g["ana"], cfg.escritorio, "#", abas, estatico="../estatico", demo=True
        ),
        encoding="utf-8",
    )
    (site / "demo" / "chegou.html").write_text(
        web.renderizar_chegou(
            demo_db, g["nailton"], cfg.escritorio, "#", abas, estatico="../estatico", demo=True
        ),
        encoding="utf-8",
    )
    from prumo import planilha

    exportada = planilha.Planilha("processos.csv", io.BytesIO(demonstracao.planilha_exemplo()))
    trazida = importacao.trazer(demo_db, g["ana"], "Sistema antigo", exportada)
    (site / "demo" / "importar.html").write_text(
        web.renderizar_importacao(
            demo_db,
            g["ana"],
            cfg.escritorio,
            "#",
            trazida["id"],
            voltar="../index.html",
            estatico="../estatico",
            demo=True,
        ),
        encoding="utf-8",
    )
    copia.fazer(demo_db, demo_db.parent / "copias")
    (site / "demo" / "painel.html").write_text(
        web.renderizar_caixa(
            demo_db,
            g["ana"],
            cfg.escritorio,
            "#",
            da_socia,
            estatico="../estatico",
            demo=True,
        ),
        encoding="utf-8",
    )
    mesas = {
        "painel:semana": ("ana", "semana", "mesa-socio.html"),
        "painel:publicacoes": ("dora", "publicacoes", "mesa-controladoria.html"),
        "painel:dia": ("eva", "dia", "mesa-secretaria.html"),
        "painel:meu": ("nailton", "meu", "mesa-operacional.html"),
    }
    lugares = {
        **{lugar: arquivo for lugar, (_, _, arquivo) in mesas.items()},
        **{
            x: f"{x}.html"
            for x in ("chegou", "pendencias", "lista", "relatorio", "noticias", "fechar")
        },
        "lista_do_dia": "painel.html",
        "agenda": "agenda-escritorio.html",
        "mais": "mais-escritorio.html",
        "comandos": "comandos.html",
    }
    for quem, vista, arquivo in mesas.values():
        pagina = web.renderizar_mesa(
            *(demo_db, g[quem], cfg.escritorio, "#", vista), estatico="../estatico", demo=lugares
        )
        (site / "demo" / arquivo).write_text(pagina, encoding="utf-8")
    (site / "demo" / "lista.html").write_text(
        web.renderizar_lista(
            demo_db,
            g["ana"],
            cfg.escritorio,
            "#",
            {"tipo": "prazo"},
            da_socia,
            estatico="../estatico",
            demo=True,
        ),
        encoding="utf-8",
    )
    (site / "demo" / "relatorio.html").write_text(
        web.renderizar_relatorio(
            demo_db,
            g["ana"],
            cfg.escritorio,
            "#",
            {"tipo": "carteira"},
            da_socia,
            estatico="../estatico",
            demo=True,
        ),
        encoding="utf-8",
    )
    (site / "demo" / "calendario.html").write_text(
        web.renderizar_calendario(
            g["nailton"], cfg.escritorio, "#", "https://exemplo", estatico="../estatico", demo=True
        ),
        encoding="utf-8",
    )
    escritorio.montar_equipe(demo_db, g["ana"], [IA_DEMO], confirmar=True)
    (site / "demo" / "equipe.html").write_text(
        web.renderizar_equipe(
            demo_db, g["ana"], cfg.escritorio, "#", estatico="../estatico", demo=True
        ),
        encoding="utf-8",
    )
    (site / "demo" / "saida.html").write_text(
        web.renderizar_saida(
            demo_db,
            g["ana"],
            cfg.escritorio,
            "#",
            g["nailton"].pessoa_id,
            estatico="../estatico",
            demo=True,
        ),
        encoding="utf-8",
    )
    casos_demo = [x["id"] for x in caderno.buscar(demo_db, g["ana"], tipo="caso")["itens"]]
    aberto = next(
        c for c in casos_demo if not caderno.ler(demo_db, g["ana"], c)["campos"].get("sigiloso")
    )
    agente_demo(demo_db, g["ana"], aberto)
    sugestoes(demo_db, g["ana"])
    (site / "demo" / "agentes.html").write_text(
        renderizar_agentes(
            demo_db,
            g["ana"],
            cfg.escritorio,
            "#",
            estatico="../estatico",
            demo=True,
            voltar="equipe.html",
        ),
        encoding="utf-8",
    )
    (site / "demo" / "convite.html").write_text(
        web.renderizar_convite(
            g["nailton"],
            cfg.escritorio,
            "#",
            f"{cfg.url_publica}/mcp",
            por="Ana Lima",
            estatico="../estatico",
            demo=True,
        ),
        encoding="utf-8",
    )
    (site / "demo" / "para-voce.html").write_text(
        web.renderizar_caixa(
            demo_db,
            g["nailton"],
            cfg.escritorio,
            "#",
            abas,
            estatico="../estatico",
            demo=True,
            base_trabalho="trabalho",
        ),
        encoding="utf-8",
    )
    from prumo import conexao

    d_nailton = conexao.onde_estamos(demo_db, g["nailton"])
    for x in [*d_nailton["meus_prazos"], *d_nailton["minhas_tarefas"]]:
        pasta = site / "demo" / "trabalho" / x["id"]
        pasta.mkdir(parents=True)
        (pasta / "index.html").write_text(
            web.renderizar_trabalho(
                trabalho.ficha(demo_db, g["nailton"], x["id"]),
                g["nailton"],
                cfg.escritorio,
                "#",
                "#",
                "../../para-voce.html",
                estatico="../../../estatico",
                demo=True,
            ),
            encoding="utf-8",
        )
    (site / "demo" / "minha-agenda.html").write_text(
        web.renderizar_agenda(
            demo_db,
            g["nailton"],
            cfg.escritorio,
            base="#",
            estatico="../estatico",
            demo=True,
            links={},
            abas=abas,
        ),
        encoding="utf-8",
    )
    (site / "demo" / "noticias.html").write_text(
        web.renderizar_noticias(
            demo_db, g["nailton"], cfg.escritorio, "#", abas, estatico="../estatico", demo=True
        ),
        encoding="utf-8",
    )
    (site / "demo" / "fechar.html").write_text(
        web.renderizar_fechar(
            demo_db, g["nailton"], cfg.escritorio, "#", abas, estatico="../estatico", demo=True
        ),
        encoding="utf-8",
    )
    (site / "demo" / "pendencias.html").write_text(
        web.renderizar_pendencias(
            demo_db,
            g["nailton"],
            cfg.escritorio,
            "#",
            abas,
            {"repo": "", "escritorio": cfg.escritorio, "destino": cfg.mestre},
            estatico="../estatico",
            demo=True,
        ),
        encoding="utf-8",
    )
    from prumo import noticias

    (site / "demo" / "cliente.html").write_text(
        web.renderizar_cliente(
            noticias.pagina(demo_db, g["nailton"], d["clientes"]["joao"]["id"]),
            cfg.escritorio,
            "#",
            f"{DIA_FIXO}T23:59:00+00:00",
            estatico="../estatico",
            demo=True,
        ),
        encoding="utf-8",
    )
    (site / "demo" / "envio.html").write_text(
        web.renderizar_envio(
            {
                "titulo": d["casos"]["fies"]["titulo"],
                "faltam": [
                    {"id": "1", "arquivo": "contrato do FIES", "voltou": False},
                    {"id": "2", "arquivo": "boletos de 2025", "voltou": True},
                ],
                "pasta": "#",
                "email": {
                    "para": "documentos@limaecosta.example",
                    "codigo": "CASO-1",
                    "mailto": "#",
                },
            },
            "Eva Rocha",
            cfg.escritorio,
            "#",
            f"{DIA_FIXO}T23:59:00+00:00",
            estatico="../estatico",
            demo=True,
        ),
        encoding="utf-8",
    )
    cartoes = "\n".join(
        f'<figure><a href="telas/{n}.png"><img src="telas/{n}.png" alt="{html.escape(leg)}" '
        f'loading="lazy"></a><figcaption>{html.escape(leg)}</figcaption></figure>'
        for n, leg in fotos
    )
    (site / "index.html").write_text(
        INDEX.format(
            cartoes=cartoes,
            gerado=date.today().strftime("%d/%m/%Y"),
            commit=os.environ.get("GITHUB_SHA", "")[:7] or "local",
        ),
        encoding="utf-8",
    )
    (site / ".nojekyll").write_text("")
    print(f"site em {site}")


INDEX = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Prumo — acompanhamento</title>
<link rel="stylesheet" href="estatico/prumo.css">
<style>
.pagina {{ max-width: 1100px; }}
.grade {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(220px,1fr)); gap:18px; }}
figure {{ margin:0; background:#fff; border:1px solid var(--linha); border-radius:16px;
  padding:10px; }}
figure img {{ width:100%; border-radius:10px; display:block; border:1px solid var(--linha); }}
figcaption {{ font-size:13px; color:var(--suave); margin-top:8px; }}
.vivas a {{ display:inline-block; margin:4px 8px 4px 0; }}
</style></head><body>
<header class="topo"><h1>Prumo — o que já dá para ver</h1>
<div class="sub">Gerado em {gerado} · commit {commit} · dados fictícios</div></header>
<div class="pagina">
<div class="caixa vivas"><b>Experimente no celular (modo demonstração, nada é salvo):</b><br>
<a href="demo/mesa-socio.html">No computador: sócia</a>
<a href="demo/mesa-controladoria.html">No computador: controladoria</a>
<a href="demo/mesa-secretaria.html">No computador: secretaria</a>
<a href="demo/mesa-operacional.html">No computador: advogado e estagiário</a>
<a href="demo/para-voce.html">Hoje (Nailton, advogado)</a>
<a href="demo/chegou.html">Chegou: publicações e recados</a>
<a href="demo/importar.html">Trazer ou levar dados</a>
<a href="demo/agenda-escritorio.html">Agenda do escritório</a>
<a href="demo/noticias.html">Notícias para clientes</a>
<a href="demo/fechar.html">Fechar o dia</a>
<a href="demo/pendencias.html">Para decidir</a>
<a href="demo/cliente.html">Página do cliente</a>
<a href="demo/envio.html">Envio de documentos pelo cliente</a>
<a href="demo/painel.html">Hoje (Ana, sócia)</a>
<a href="demo/mais-escritorio.html">Mais: números, equipe e ajustes (Ana)</a>
<a href="demo/lista.html">Lista com filtros</a>
<a href="demo/relatorio.html">Relatório da carteira</a>
<a href="demo/calendario.html">Agenda no calendário do celular</a>
<a href="demo/equipe.html">Equipe e convites</a>
<a href="demo/saida.html">Alguém saiu do escritório</a>
<a href="demo/agentes.html">Agentes de IA de fora</a>
<a href="demo/convite.html">Convite: ligar a IA</a></div>
<h2>Telas</h2>
<div class="grade">{cartoes}</div>
<p class="pe">As fotos são tiradas por <code>scripts/telas.py</code> num iPhone 13 emulado.</p>
</div></body></html>"""


if __name__ == "__main__":
    sys.exit(main())
