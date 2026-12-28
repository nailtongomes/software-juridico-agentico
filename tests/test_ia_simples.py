"""O que um modelo pequeno errou no teste cego, e que era do Prumo (R-434 a R-436)."""

import json
from datetime import timedelta

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir

from prumo import (
    agenda,
    caderno,
    catalogo,
    conexao,
    escritorio,
    fluxos,
    importacao,
    markdown,
    noticias,
    pendencias,
    trabalho,
    wiki,
)
from prumo.config import Config
from prumo.erros import Conflito, Invalido
from prumo.main import criar_app
from prumo.relogio import hoje


def dia(n: int) -> str:
    return (hoje() + timedelta(days=n)).isoformat()


def novo_prazo(esc, processo, **mais) -> str:
    campos = {"descricao": "Réplica", "processo": processo["id"], "responsavel": "Bruno Costa"}
    return caderno.registrar(
        esc.banco, esc.dora, "prazo", {**campos, "data_fatal": dia(20), **mais}
    )["id"]


# ---------------------------------------------------------------- o que se lê não engana (R-434)


def test_prazo_conferido_nao_parece_cumprido(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = novo_prazo(esc, processo)
    assert "ainda não foi conferida" in markdown.nota(caderno.ler(esc.banco, esc.bruno, p))
    trabalho.conferir(esc.banco, esc.bruno, p, True)
    dito = markdown.nota(caderno.ler(esc.banco, esc.bruno, p))
    assert "só a data foi conferida. O prazo segue ABERTO até o comprovante" in dito


def test_perdido_so_depois_de_perguntar(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = novo_prazo(esc, processo)
    r = trabalho.encerrar(esc.banco, esc.bruno, p, "perdido", "venceu")
    assert r["situacao"] == "cadastrado" and r["mensagem"].startswith("Nada foi gravado")
    assert "foi cumprido e falta o comprovante?" in r["mensagem"]
    assert caderno.ler(esc.banco, esc.bruno, p)["campos"]["situacao"] == "cadastrado"
    trabalho.encerrar(esc.banco, esc.bruno, p, "perdido", "Não vi.", confirmar=True)
    assert caderno.ler(esc.banco, esc.bruno, p)["campos"]["situacao"] == "perdido"
    with pytest.raises(Conflito):  # já encerrado: a pergunta não faz sentido
        trabalho.encerrar(esc.banco, esc.bruno, p, "perdido", "x")


def test_planilha_diz_primeiro_e_pelo_nome_o_prazo_vencido(esc: Escritorio):
    vencido = f"{hoje() - timedelta(days=5):%d/%m/%Y}"
    texto = (
        "Cliente;Processo;Contrário;Prazo;Data fatal\n"
        f"Vale Verde;0801207-69.2026.8.20.5106;Banco Modelo;Contestação;{vencido}\n"
    )
    r = importacao.transcrever(esc.banco, esc.ana, "", texto)
    quem = {"responsavel": esc.bruno.pessoa_id}
    r = importacao.ajustar(esc.banco, esc.ana, r["id"], None, quem)
    dito = markdown.importacao(r)
    antes, _ = dito.split("## Colunas")
    assert "**Diga à pessoa antes de tudo:** 1 prazo com a data fatal já vencida" in antes
    assert "Contestação" in antes and vencido in antes and "Banco Modelo" in antes
    assert "já vencida" not in dito.split("Alertas:")[-1] or "Alertas:" not in dito


@pytest.mark.parametrize("dias, avisa", [(15, False), (30, True)])
def test_dias_que_nao_estao_na_publicacao(esc: Escritorio, dias: int, avisa: bool):
    _, _, processo = esc.caso_completo()
    teor = "Manifestem-se as partes sobre o laudo pericial no prazo de 15 dias."
    pub = conexao.registrar(
        esc.banco,
        esc.dora,
        "publicacao",
        campos={"processo": processo["id"], "data": hoje().isoformat(), "teor": teor},
    )
    campos = {"descricao": "Laudo", "processo": processo["id"], "responsavel": "Bruno Costa"}
    r = conexao.registrar(
        esc.banco,
        esc.dora,
        "prazo",
        campos={**campos, "publicacao": pub["id"], "dias": dias},
    )
    ditos = " ".join(r.get("alertas", []))
    assert ("A publicação fala em 15 dias, e este prazo foi contado com 30" in ditos) is avisa


def test_link_nao_e_envio(esc: Escritorio):
    cliente, _, _ = esc.caso_completo()
    r = noticias.link_do_cliente(esc.banco, esc.ana, cliente["id"], "https://x")
    assert next(iter(r)) == "aviso" and r["aviso"].startswith("Nada foi enviado")


def test_fluxo_diz_o_que_nao_faz(esc: Escritorio):
    r = fluxos.salvar(esc.banco, esc.ana, "toda segunda", "Ver a equipe", confirmar=True)
    assert "não manda e-mail nem mensagem" in markdown.ensaio_do_fluxo(r)


def test_pergunta_interna_nao_passa_por_pedido_ao_prumo(esc: Escritorio):
    r = pendencias.abrir(esc.banco, esc.ana, titulo="Pedir aviso no WhatsApp a quem faz o Prumo")
    assert "Fica só no escritório" in r["mensagem"] and "para='prumo'" in r["mensagem"]
    r = pendencias.abrir(esc.banco, esc.ana, titulo="O ofício é de qual contrato?")
    assert "Fica só" not in r["mensagem"]


def test_agenda_mostra_o_caso(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    campos = {"o_que": "Audiência às 10h", "quando": f"{dia(3)}T10:00", "caso": caso["id"]}
    caderno.registrar(esc.banco, esc.bruno, "compromisso", campos)
    dito = markdown.agenda(agenda.listar(esc.banco, esc.bruno))
    assert f"Audiência às 10h [outro] · {caso['titulo']}" in dito


# ---------------------------------------------------------------- o que a IA já disse (R-435)


def test_titulo_e_texto_soltos_vao_para_o_campo(esc: Escritorio):
    cliente, _, processo = esc.caso_completo()
    r = conexao.registrar(
        esc.banco, esc.bruno, "caso", titulo="Revisional", campos={"cliente": cliente["id"]}
    )
    assert caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]["titulo"] == "Revisional"
    r = conexao.registrar(esc.banco, esc.ana, "lead", titulo="Tadeu Lins")
    assert caderno.ler(esc.banco, esc.ana, r["id"])["campos"]["nome"] == "Tadeu Lins"
    r = conexao.registrar(
        esc.banco,
        esc.dora,
        "publicacao",
        titulo="Laudo",
        corpo_md="Manifestem-se em 15 dias.",
        campos={"data": hoje().isoformat(), "processo": processo["id"]},
    )
    lida = caderno.ler(esc.banco, esc.dora, r["id"])
    assert lida["campos"]["teor"] == "Manifestem-se em 15 dias." and not lida["corpo_md"]
    r = conexao.registrar(
        esc.banco, esc.ana, "orientacao", campos={"titulo": "Conflito", "texto": "Confira antes."}
    )
    assert caderno.ler(esc.banco, esc.ana, r["id"])["campos"]["assunto"] == "conflito"


def test_o_que_veio_no_lugar_certo_nao_muda():
    certo = {"titulo": "A", "cliente": "c"}
    assert catalogo.aproveitar("caso", certo, "B", "x") == (certo, "B", "x")
    # opção fechada não se adivinha pelo título
    campos, _, _ = catalogo.aproveitar("risco", {}, "possivel", "")
    assert campos == {}
    # não cabe no campo: fica onde estava, e a recusa explica
    campos, titulo, _ = catalogo.aproveitar("orientacao", {}, "x" * 60, "")
    assert "assunto" not in campos and titulo == "x" * 60


def test_acesso_de_quem_ja_tem_pelo_papel_nao_recusa(esc: Escritorio):
    r = escritorio.montar_equipe(
        esc.banco,
        esc.ana,
        [
            {"nome": "Hélio Moura", "papel": "sócio", "acesso": "todos"},
            {"nome": "Bia Fontes", "papel": "estagiária", "acesso": "WhatsApp"},
        ],
    )
    ditos = [a for a in r["alertas"] if "vem do papel" in a]
    assert len(ditos) == 2 and "Vê tudo" in ditos[0]
    # pedir o contrário do papel é decisão, e não engano
    for papel, acesso in (("estagiário", "todos"), ("sócio", "dele")):
        with pytest.raises(Invalido, match="vem do papel"):
            escritorio.montar_equipe(
                esc.banco, esc.ana, [{"nome": "Rui Sá", "papel": papel, "acesso": acesso}]
            )
    with pytest.raises(Invalido, match="Não entendi o acesso"):
        escritorio.montar_equipe(
            esc.banco, esc.ana, [{"nome": "Rui Sá", "papel": "advogado", "acesso": "sim"}]
        )


def test_pagina_inicial_em_texto_e_o_guia_da_ia(banco):
    with TestClient(criar_app(Config(banco=str(banco), url_publica="https://x"))) as c:
        r = c.get("/", headers={"accept": "text/plain, application/json, */*;q=0.1"})
        assert r.text == c.get("/llms.txt").text and r.headers["vary"] == "Accept"
        for aceita in ("*/*", "text/html,application/xhtml+xml", "text/html, text/plain"):
            assert "<!doctype html>" in c.get("/", headers={"accept": aceita}).text.lower()


def test_as_frases_levam_a_paginas_que_existem(esc: Escritorio):
    dito = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.ana), "Lima")
    assert wiki.FRASES in dito
    for trecho in wiki.FRASES.split("; "):
        assert wiki.ler(esc.banco, esc.ana, trecho.split("→ ")[1])


def test_o_pedido_da_pessoa_vem_antes_do_passo(esc: Escritorio):
    dito = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.ana), "Lima")
    assert "A pessoa pediu outra coisa? Faça primeiro o que ela pediu." in dito


# ---------------------------------------------------------------- a recusa mostra como (R-436)


def test_recusa_traz_o_que_falta_pronto_para_preencher(esc: Escritorio):
    with pytest.raises(Invalido) as erro:
        conexao.registrar(esc.banco, esc.bruno, "compromisso", campos={"local": "Natal"})
    passo = erro.value.proximo_passo
    exemplo = passo[passo.index("{") : passo.index("}") + 1]
    assert json.loads(exemplo) == {"o_que": "...", "quando": "AAAA-MM-DDTHH:MM"}


async def test_pelo_mcp_o_titulo_solto_basta(esc: Escritorio):
    cliente, _, _ = esc.caso_completo()
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            r = await c.call_tool(
                "registrar",
                {"tipo": "caso", "titulo": "Revisional", "campos": {"cliente": cliente["id"]}},
            )
            assert "Revisional" in r.content[0].text
            with pytest.raises(ToolError, match="dentro de `campos`"):
                await c.call_tool(
                    "registrar", {"tipo": "tarefa", "campos": {"quem": "Bruno Costa"}}
                )
