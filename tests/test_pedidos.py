"""Pedido do começo ao fim (R-208) e o que mudou desde a última consulta (R-209)."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir, texto

from prumo import caderno, conexao, db, markdown, novidades, pedidos, pessoas, trabalho, views
from prumo.config import Config
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.main import criar_app
from prumo.relogio import agora

QUARTA, QUINTA = "2026-03-11", "2026-03-12"
DRIVE = "https://drive.google.com/file/d/"


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", QUARTA)


def pedir(esc, quem=None, **campos):
    campos = {"o_que": "Revisar a minuta", "para": "Carla", **campos}
    return conexao.registrar(esc.banco, quem or esc.bruno, "pedido", campos=campos)["id"]


def um_prazo(esc, fatal=QUINTA, **caso):
    _, c, p = esc.caso_completo(**caso)
    dados = {"descricao": "Contestação", "processo": p["id"], "data_fatal": fatal}
    dados["responsavel"] = "Bruno"
    return c["id"], caderno.registrar(esc.banco, esc.bruno, "prazo", dados)["id"]


def frases(r):
    return [x["frase"] for x in r["avisos"]]


# ---------------------------------------------------------------- pedir, fazer por fora, concluir


async def test_ciclo_completo_com_dois_agentes(esc: Escritorio):
    """Bruno pede pela IA dele; Carla faz por fora e conclui pela dela."""
    claude = pessoas.criar_token(esc.banco, esc.bruno.pessoa_id, nome="Claude")
    chatgpt = pessoas.criar_token(esc.banco, esc.carla.pessoa_id, nome="ChatGPT")
    _, prazo = um_prazo(esc)
    with servir(esc) as url:
        async with Client(url, auth=claude) as bruno, Client(url, auth=chatgpt) as carla:
            pedido = {"o_que": "Revisar a minuta", "para": "Carla", "origem": prazo}
            pedido |= {"ate_quando": QUINTA, "id_externo": "rotina-1", "link": DRIVE + "minuta"}
            envio = {"tipo": "pedido", "campos": pedido}
            i = re.search(r"ped_\w+", texto(await bruno.call_tool("registrar", envio)))[0]
            with pytest.raises(ToolError, match=f"já está feito.*{i}"):  # a IA tentou de novo
                await bruno.call_tool("registrar", envio)

            novo = texto(await carla.call_tool("onde_estamos", {"desde": "2026-01-01"}))
            assert "Bruno pediu algo a você" in novo and "Claude" in novo and i in novo
            lista = texto(await carla.call_tool("onde_estamos"))
            assert "Pedidos de colegas" in lista and f"sobre: Prazo: Contestação `{prazo}`" in lista
            assert lista.count(i) == 1  # na lista de pedidos, e não outra vez em novidades

            pegou = texto(await carla.call_tool("pegar_trabalho", {"id": i}))
            assert "Pedido de Bruno Costa" in pegou and DRIVE + "minuta" in pegou
            assert "Revisional FIES" in pegou and prazo in pegou
            with pytest.raises(ToolError, match="Falta o que foi feito.*link.*resumo"):
                await carla.call_tool("entregar", {"id": i})
            pronto = {"id": i, "link": DRIVE + "revisada", "texto": "Ajustei as preliminares."}
            fim = texto(await carla.call_tool("entregar", pronto))
            assert "O prazo continua aberto até o comprovante" in fim

            volta = texto(await bruno.call_tool("onde_estamos", {"desde": "2026-01-01"}))
            for x in ("Carla fez o que você pediu", "ChatGPT", DRIVE + "revisada", "preliminares"):
                assert x in volta
            assert DRIVE + "revisada" in texto(await bruno.call_tool("onde_estamos"))
    # o pedido aparece no fio do prazo, e o prazo não se encerrou com ele
    lido = markdown.nota(caderno.ler(esc.banco, esc.bruno, prazo))
    assert "pedido a Carla Dias, atendido: Ajustei as preliminares." in lido
    assert caderno.ler(esc.banco, esc.bruno, prazo)["campos"]["situacao"] != "cumprido"


def test_entrega_com_link_ou_com_resumo(esc: Escritorio):
    so_link, so_resumo, pelo_pegar = (pedir(esc, o_que=f"Pedido {i}") for i in range(3))
    assert "abrir" in trabalho.entregar(esc.banco, esc.carla, so_link, link=DRIVE + "a")
    trabalho.entregar(esc.banco, esc.carla, so_resumo, texto="Liguei: a perícia é dia 20.")
    # o link anotado ao pegar vale na entrega, como na minuta de um prazo
    trabalho.pegar(esc.banco, esc.carla, pelo_pegar, DRIVE + "b")
    trabalho.entregar(esc.banco, esc.carla, pelo_pegar)
    assert caderno.ler(esc.banco, esc.bruno, pelo_pegar)["campos"]["entrega"] == DRIVE + "b"
    with pytest.raises(Conflito, match="já terminou"):
        trabalho.pegar(esc.banco, esc.carla, so_link)
    with pytest.raises(Invalido, match="longa demais"):
        trabalho.entregar(esc.banco, esc.carla, pedir(esc), texto="a" * 4001)


def test_cada_um_no_seu_papel(esc: Escritorio):
    i = pedir(esc)
    for outro in (esc.dora, esc.bruno, esc.ana):  # nem quem pediu, nem o sócio, responde por ela
        with pytest.raises(SemPermissao, match="Carla"):
            trabalho.pegar(esc.banco, outro, i)
        with pytest.raises(SemPermissao, match="Carla"):
            trabalho.entregar(esc.banco, outro, i, texto="feito")
    with pytest.raises(Invalido, match="comprovante encerra um prazo"):
        trabalho.entregar(esc.banco, esc.carla, i, link=DRIVE + "c", comprovante=True)
    with pytest.raises(Invalido, match="IA não responde pedido"):
        pedir(esc, para=esc.robo.pessoa_id)
    so_le = type(esc.carla)(esc.carla.pessoa_id, "Carla Dias", "advogado", "leitura")
    with pytest.raises(SemPermissao, match="só de leitura"):
        trabalho.entregar(esc.banco, so_le, i, texto="feito")
    # o mesmo código, vindo de outra pessoa, é outro pedido
    pedir(esc, id_externo="1")
    pedir(esc, esc.dora, id_externo="1")


def test_pedido_sobre_o_que_a_pessoa_nao_pode_ver(esc: Escritorio):
    _, sigiloso = um_prazo(esc, sigiloso=True)
    with pytest.raises(SemPermissao, match="não tem acesso a isto"):
        pedir(esc, origem=sigiloso)
    outro = esc.caso_completo()[1]["id"]
    _, prazo = um_prazo(esc)
    with pytest.raises(Invalido, match="outro caso"):
        pedir(esc, origem=prazo, caso=outro)
    with pytest.raises(Invalido, match="trata de um prazo"):
        pedir(esc, origem=outro)


def test_cancelado_antes_de_ver_nao_deixa_rastro_velho(esc: Escritorio):
    i = pedir(esc)
    pedidos.responder(esc.banco, esc.bruno, i, "cancelado")
    [n] = conexao.onde_estamos(esc.banco, esc.carla)["novidades"]
    assert n["frase"] == "Bruno cancelou o pedido"


def test_pela_tela_com_link(esc: Escritorio):
    _, prazo = um_prazo(esc)
    i = pedir(esc, origem=prazo)
    base = views.gerar(esc.banco, esc.carla, "caixa")["caminho"]
    with TestClient(criar_app(Config(banco=esc.banco))) as web:
        pagina = web.get(base).text
        assert "Sobre: Prazo: Contestação" in pagina and "Link do arquivo, se houver" in pagina
        r = web.post(
            base.removesuffix("/caixa") + "/responder",
            json={"id": i, "situacao": "atendido", "resposta": "", "link": DRIVE + "tela"},
        )
        assert r.status_code == 200, r.text
        dele = web.get(views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]).text
        assert "Abrir o que foi feito" in dele and DRIVE + "tela" in dele


# ---------------------------------------------------------------- entrega e tarefa pronta


def test_quem_confere_e_quem_passou_a_tarefa_ficam_sabendo(esc: Escritorio):
    t = {"o_que": "Minutar acordo", "quem": "Bruno"}
    dada = caderno.registrar(esc.banco, esc.dora, "tarefa", t)["id"]
    trabalho.entregar(esc.banco, esc.bruno, dada, link=DRIVE + "x")
    r = novidades.consultar(esc.banco, esc.dora)
    assert frases(r) == ["Bruno terminou: falta você conferir"]
    d = conexao.onde_estamos(esc.banco, esc.dora)
    assert len(d["para_conferir"]) == 1 and d["novidades"] == []
    trabalho.conferir(esc.banco, esc.dora, r["avisos"][0]["id"], True)
    assert novidades.consultar(esc.banco, esc.dora)["avisos"] == []

    simples = caderno.registrar(esc.banco, esc.dora, "tarefa", {**t, "o_que": "Ligar"})["id"]
    conexao.concluir_tarefa(esc.banco, esc.bruno, simples)
    assert frases(novidades.consultar(esc.banco, esc.dora)) == [
        "Ficou pronto o prazo interno que você passou"
    ]


# ---------------------------------------------------------------- o que mudou (R-209)


def test_cursor_traz_so_o_novo_em_ordem(esc: Escritorio):
    pedir(esc)
    a = novidades.consultar(esc.banco, esc.carla)
    assert len(a["avisos"]) == 1
    b = novidades.consultar(esc.banco, esc.carla, a["cursor"])
    assert b["avisos"] == [] and b["cursor"]
    caderno.registrar(esc.banco, esc.dora, "tarefa", {"o_que": "Um", "quem": "Carla"})
    conexao.marcar_visto(esc.banco, esc.carla)  # viu na tela: a IA dela ainda não sabia
    pedir(esc, o_que="Dois")
    c = novidades.consultar(esc.banco, esc.carla, b["cursor"])
    assert [x["titulo"] for x in c["avisos"]] == ["Um", "Dois"]
    assert {x["quem"] for x in c["avisos"]} == {"Dora Melo", "Bruno Costa"}
    assert novidades.consultar(esc.banco, esc.carla, c["cursor"])["avisos"] == []


def test_assunto_que_se_repete_volta_como_novo(esc: Escritorio):
    """O aviso é regravado no mesmo lugar: sem posição própria, a segunda vez se perderia."""
    cp = {"o_que": "Reunião", "quando": f"{QUINTA}T10:00", "dono": "Carla"}
    i = caderno.registrar(esc.banco, esc.eva, "compromisso", cp)["id"]
    from prumo import agenda

    agenda.mover(esc.banco, esc.eva, i, quando=f"{QUINTA}T11:00")
    c = novidades.consultar(esc.banco, esc.carla)["cursor"]
    agenda.mover(esc.banco, esc.eva, i, quando=f"{QUINTA}T15:00")
    assert frases(novidades.consultar(esc.banco, esc.carla, c)) == ["Eva mudou o horário"]


def test_muita_coisa_vem_em_partes_sem_perder(esc: Escritorio, monkeypatch):
    monkeypatch.setattr(novidades, "LIMITE", 3)
    inicio = novidades.consultar(esc.banco, esc.carla)["cursor"]
    for n in range(7):
        pedir(esc, o_que=f"Pedido {n}")
    for desde in (inicio, ""):  # também na primeira vez, sem cursor
        r, vistos = novidades.consultar(esc.banco, esc.carla, desde), []
        while True:
            vistos += [x["titulo"] for x in r["avisos"]]
            if "tem_mais" not in r:
                break
            r = novidades.consultar(esc.banco, esc.carla, r["cursor"])
        assert vistos == [f"Pedido {n}" for n in range(7)]


def test_prazo_fica_urgente_com_o_passar_do_dia(esc: Escritorio, monkeypatch):
    _, prazo = um_prazo(esc, "2026-03-13")
    c = novidades.consultar(esc.banco, esc.bruno)["cursor"]
    assert novidades.consultar(esc.banco, esc.bruno, c)["avisos"] == []
    monkeypatch.setenv("PRUMO_HOJE", QUINTA)  # ninguém mexeu em nada: o tempo passou
    r = novidades.consultar(esc.banco, esc.bruno, c)
    assert frases(r) == ["Vence no próximo dia útil, 13/03"]
    r = novidades.consultar(esc.banco, esc.bruno, r["cursor"])
    assert r["avisos"] == []  # uma vez por dia
    # no mesmo dia, só volta se alguém mexer nele
    v = caderno.ler(esc.banco, esc.dora, prazo)["versao"]
    caderno.atualizar(esc.banco, esc.dora, prazo, v, {"data_fatal": QUINTA})
    assert "Vence hoje, 12/03" in frases(novidades.consultar(esc.banco, esc.bruno, r["cursor"]))


def test_cursor_de_outro_ou_estragado(esc: Escritorio):
    pedir(esc)
    dela = novidades.consultar(esc.banco, esc.carla)["cursor"]
    with pytest.raises(Invalido, match="não é desta pessoa"):
        novidades.consultar(esc.banco, esc.bruno, dela)
    with pytest.raises(Invalido, match="não é desta pessoa"):
        novidades.consultar(esc.banco, esc.carla, "0" + dela)
    for ruim in ("abc", "1.2.3", "2026-13-40"):
        with pytest.raises(Invalido, match="Não entendi"):
            novidades.consultar(esc.banco, esc.carla, ruim)
    # o servidor voltou de uma cópia: calar o que é novo seria pior que recusar
    with db.transacao(esc.banco) as con:
        con.execute("DELETE FROM aviso")
    with pytest.raises(Invalido, match="depois do que há aqui"):
        novidades.consultar(esc.banco, esc.carla, dela)


def test_desde_uma_data(esc: Escritorio):
    pedir(esc)
    antes = (datetime.fromisoformat(agora()) - timedelta(minutes=5)).isoformat()
    depois = (datetime.fromisoformat(agora()) + timedelta(minutes=5)).isoformat()
    assert len(novidades.consultar(esc.banco, esc.carla, antes)["avisos"]) == 1
    assert len(novidades.consultar(esc.banco, esc.carla, QUARTA)["avisos"]) == 1
    assert novidades.consultar(esc.banco, esc.carla, depois)["avisos"] == []


def test_nao_traz_o_que_a_pessoa_deixou_de_ver(esc: Escritorio):
    c = novidades.consultar(esc.banco, esc.carla)["cursor"]
    caso, _ = um_prazo(esc)
    caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": "Segredo", "quem": "Carla", "caso": caso}
    )
    assert len(novidades.consultar(esc.banco, esc.carla, c)["avisos"]) == 1
    v = caderno.ler(esc.banco, esc.bruno, caso)["versao"]
    caderno.atualizar(esc.banco, esc.bruno, caso, v, {"sigiloso": True, "participantes": []})
    r = novidades.consultar(esc.banco, esc.carla, c)
    assert "Segredo" not in str(r)


def test_dois_agentes_ao_mesmo_tempo(esc: Escritorio):
    """Cada um lê em laço enquanto os dois se escrevem: ninguém perde nem recebe em dobro."""
    pares = {"bruno": (esc.bruno, "Carla"), "carla": (esc.carla, "Bruno")}

    def agente(nome: str) -> list[str]:
        eu, outro = pares[nome]
        cursor, li = "", []
        for n in range(12):
            pedir(esc, eu, o_que=f"{nome} {n}", para=outro)
            r = novidades.consultar(esc.banco, eu, cursor)
            cursor = r["cursor"]
            li += [x["titulo"] for x in r["avisos"]]
        return [*li, cursor]

    with ThreadPoolExecutor(2) as filas:
        feitos = dict(zip(pares, filas.map(agente, pares), strict=True))
    for nome, de in (("bruno", "carla"), ("carla", "bruno")):
        *li, cursor = feitos[nome]
        resto = novidades.consultar(esc.banco, pares[nome][0], cursor)["avisos"]
        assert li + [x["titulo"] for x in resto] == [f"{de} {n}" for n in range(12)]


def test_pela_api(esc: Escritorio):
    pedir(esc)
    dono = {"Authorization": f"Bearer {esc.tokens['carla']}"}
    with TestClient(criar_app(Config(banco=esc.banco))) as web:
        r = web.get("/v1/avisos", headers=dono).json()
        assert len(r["avisos"]) == 1
        de_novo = web.get("/v1/avisos", params={"desde": r["cursor"]}, headers=dono).json()
        assert de_novo["avisos"] == []
        ruim = web.get("/v1/avisos", params={"desde": "xis"}, headers=dono)
        assert ruim.status_code in (400, 422) and "Não entendi" in ruim.text
