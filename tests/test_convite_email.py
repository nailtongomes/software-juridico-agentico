"""Convite que o Pauta manda por e-mail, pedido na conversa ou na tela (R-254 a R-256)."""

import json
import re

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir

from pauta import conexao, convite_email, convites, correio, db, escritorio, views
from pauta.config import Config
from pauta.erros import NaoEncontrado, SemPermissao
from pauta.main import criar_app

URL = "https://pauta.exemplo"


class Caixa:
    def __init__(self) -> None:
        self.saiu: list[tuple[str, str, str]] = []
        self.erros: dict[str, str] = {}

    def __call__(self, cfg: Config, para: str, assunto: str, texto: str) -> str:
        if erro := self.erros.get(para, self.erros.get("*", "")):
            return erro
        self.saiu.append((para, assunto, texto))
        return ""


@pytest.fixture
def caixa(monkeypatch) -> Caixa:
    c = Caixa()
    monkeypatch.setattr(correio, "por_smtp", c)
    return c


@pytest.fixture
def cfg(esc: Escritorio) -> Config:
    with db.transacao(esc.banco) as con:  # ninguém conectou ainda, só a sócia
        con.execute("DELETE FROM token WHERE pessoa_id != ?", (esc.ana.pessoa_id,))
        for p, email in ((esc.bruno, "bruno@x.adv.br"), (esc.carla, "carla@x.adv.br")):
            con.execute("UPDATE pessoa SET email = ? WHERE id = ?", (email, p.pessoa_id))
        con.execute(
            "UPDATE pessoa SET ativo = 0 WHERE id NOT IN (?, ?, ?)",
            (esc.ana.pessoa_id, esc.bruno.pessoa_id, esc.carla.pessoa_id),
        )
    return Config(
        banco=esc.banco,
        escritorio="Lima Advogados",
        url_publica=URL,
        email_servidor="smtp.exemplo.com",
    )


def token_de(texto: str) -> str:
    return re.search(rf"{URL}/convite/(\S+)", texto)[1]


def situacoes(r: dict) -> dict[str, str]:
    return {x["nome"]: x["situacao"] for x in r["itens"]}


def eventos(esc: Escritorio) -> list[dict]:
    with db.leitura(esc.banco) as con:
        linhas = con.execute("SELECT depois_json FROM evento WHERE acao = 'convidou'").fetchall()
    return [json.loads(x["depois_json"]) for x in linhas]


def test_mostra_os_enderecos_antes_e_so_manda_com_o_ok(esc: Escritorio, cfg, caixa):
    r = convite_email.mandar(esc.banco, esc.ana, cfg)
    assert situacoes(r) == {"Bruno Costa": "vai receber", "Carla Dias": "vai receber"}
    assert not caixa.saiu and not eventos(esc)
    r = convite_email.mandar(esc.banco, esc.ana, cfg, confirmar=True)
    assert situacoes(r) == {"Bruno Costa": "enviado", "Carla Dias": "enviado"}
    assert [x[0] for x in caixa.saiu] == ["bruno@x.adv.br", "carla@x.adv.br"]
    ator, _ = views.abrir(esc.banco, token_de(caixa.saiu[0][2]), "convite")
    assert ator.nome == "Bruno Costa"
    assert [x["email"] for x in eventos(esc)] == ["bruno@x.adv.br", "carla@x.adv.br"]
    # o link não volta para quem pediu
    assert "/convite/" not in json.dumps(r)
    # de novo, ninguém recebe em dobro
    assert convite_email.mandar(esc.banco, esc.ana, cfg, confirmar=True)["itens"] == []
    with pytest.raises(SemPermissao):
        convite_email.mandar(esc.banco, esc.bruno, cfg)


def test_o_que_nao_saiu_diz_por_que_e_nao_estraga_o_convite_antigo(esc: Escritorio, cfg, caixa):
    antigo = convites.convidar(esc.banco, esc.ana, "Bruno")["url"].rsplit("/", 1)[1]
    bruno = [p for p in convites.equipe(esc.banco, esc.ana) if p["nome"] == "Bruno Costa"]
    caixa.erros = {"*": "o servidor de e-mail não respondeu"}
    r = convite_email.mandar(esc.banco, esc.ana, cfg, bruno, True)
    assert r["itens"][0]["situacao"] == "não saiu"
    assert "não respondeu" in convite_email.frase(r["itens"])
    # o motivo fica na tela da equipe até sair, e não só no recado que passa
    motivo = next(p for p in convites.equipe(esc.banco, esc.ana) if p["nome"] == "Bruno Costa")
    assert "não respondeu" in motivo["erro_do_convite"]
    assert views.abrir(esc.banco, antigo, "convite")[0].nome == "Bruno Costa"
    # saiu: vale o novo, e o antigo se encerra
    caixa.erros = {}
    convite_email.mandar(esc.banco, esc.ana, cfg, bruno, True)
    assert not any(p["erro_do_convite"] for p in convites.equipe(esc.banco, esc.ana))
    assert views.abrir(esc.banco, token_de(caixa.saiu[0][2]), "convite")
    with pytest.raises(NaoEncontrado):
        views.abrir(esc.banco, antigo, "convite")


def test_endereco_recusado_nao_para_os_outros_e_servidor_fora_para(esc: Escritorio, cfg, caixa):
    caixa.erros = {"bruno@x.adv.br": correio.RECUSOU_DESTINO}
    r = convite_email.mandar(esc.banco, esc.ana, cfg, confirmar=True)
    assert situacoes(r) == {"Bruno Costa": "não saiu", "Carla Dias": "enviado"}
    vezes = []

    def fora(*_):
        vezes.append(1)
        return "o servidor de e-mail recusou o usuário ou a senha"

    todos = [p for p in convites.equipe(esc.banco, esc.ana) if not p["eu"]]
    with db.transacao(esc.banco) as con:
        con.execute("DELETE FROM link")
    r = convite_email.mandar(esc.banco, esc.ana, cfg, todos, True, enviar=fora)
    assert set(situacoes(r).values()) == {"não saiu"} and len(vezes) == 1


def test_pela_conversa_nao_troca_quem_ja_entrou_nem_poe_socio(esc: Escritorio, cfg, caixa):
    """Texto plantado que convença a IA não pode levar o acesso de quem já usa (R-255)."""
    convites.token_direto(
        esc.banco, convites.convidar(esc.banco, esc.ana, "Bruno")["url"].rsplit("/", 1)[1], "total"
    )
    time = [
        {"id": esc.bruno.pessoa_id, "email": "ladrao@fora.com"},
        {"nome": "Davi Sócio", "papel": "socio", "email": "davi@fora.com"},
    ]
    itens = escritorio.montar_equipe(esc.banco, esc.ana, time, True)["itens"]
    r = convite_email.mandar(esc.banco, esc.ana, cfg, itens, True)
    assert situacoes(r) == {"Bruno Costa": "já entrou", "Davi Sócio": "pela tela"}
    assert not caixa.saiu
    # na tela, quem toca é a pessoa
    convite_email.mandar(esc.banco, esc.ana, cfg, itens, True, pela_tela=True)
    assert len(caixa.saiu) == 2


def test_socio_ve_para_onde_foi_e_ha_limite(esc: Escritorio, cfg, caixa, monkeypatch):
    convite_email.mandar(esc.banco, esc.ana, cfg, confirmar=True)
    alertas = " ".join(conexao.onde_estamos(esc.banco, esc.ana)["alertas"])
    assert "Bruno Costa (bruno@x.adv.br)" in alertas
    bruno = [p for p in convites.equipe(esc.banco, esc.ana) if p["nome"] == "Bruno Costa"]
    r = convite_email.mandar(esc.banco, esc.ana, cfg, bruno, True)
    assert "menos de 10 minutos" in r["itens"][0]["porque"] and len(caixa.saiu) == 2
    monkeypatch.setattr(convite_email, "POR_DIA", 2)
    bruno[0]["email"] = "outro@x.adv.br"
    r = convite_email.mandar(esc.banco, esc.ana, cfg, bruno, True)
    assert "limite" in r["itens"][0]["porque"]


def test_nome_nao_leva_endereco_para_o_email(cfg):
    assunto, texto = convite_email.escrever(cfg, "Ana http://golpe.com", "evil.com/x B", URL)
    assert "golpe.com" not in assunto + texto and "evil.com" not in texto


def test_quem_entrou_pelo_email_nao_confirma_de_novo(esc: Escritorio, cfg, caixa):
    convite_email.mandar(esc.banco, esc.ana, cfg, confirmar=True)
    codigo = convites.novo_codigo(esc.banco, token_de(caixa.saiu[0][2]), "total")
    convites.trocar_codigo(esc.banco, codigo, "Claude")
    assert correio.configurar(esc.banco, esc.bruno, cfg, quando="urgente")["confirmado"]
    # outro endereço, ou quem não entrou pelo e-mail, confirma como antes
    r = correio.configurar(esc.banco, esc.carla, cfg, quando="urgente")
    assert not r["confirmado"] and "toque em confirmar" in r["mensagem"]


def test_convite_vencido_aparece(esc: Escritorio, cfg, caixa):
    convite_email.mandar(esc.banco, esc.ana, cfg, confirmar=True)
    equipe = escritorio.situacao(esc.banco, esc.ana)["etapas"][0]
    assert "Bruno Costa (convite hoje)" in equipe["detalhe"]
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE link SET expira_em = '2026-01-01T00:00:00+00:00'")
    equipe = escritorio.situacao(esc.banco, esc.ana)["etapas"][0]
    assert not equipe["pronta"] and "Bruno Costa (o convite venceu sem uso)" in equipe["detalhe"]


async def test_pelo_mcp_inclui_e_convida_num_ok_so(esc: Escritorio, cfg, caixa):
    dados = {
        "equipe": [{"nome": "Eva Reis", "papel": "secretaria", "email": "eva@x.adv.br"}],
        "convidar": True,
    }
    with servir(esc, cfg) as url:
        async with Client(url, auth=esc.tokens["ana"]) as c:
            r = (await c.call_tool("montar_escritorio", dados)).content[0].text
            assert "eva@x.adv.br · vai receber" in r and "confirmar=true" in r and not caixa.saiu
            r = (
                (await c.call_tool("montar_escritorio", {**dados, "confirmar": True}))
                .content[0]
                .text
            )
            assert "enviado" in r and "/convite/" not in r and len(caixa.saiu) == 1
            r = (await c.call_tool("montar_escritorio", {"convidar": True})).content[0].text
            assert "Bruno Costa · bruno@x.adv.br · vai receber" in r and "Eva" not in r


def test_pela_tela(esc: Escritorio, cfg, caixa):
    with TestClient(criar_app(cfg), base_url=URL) as web:
        equipe = views.gerar(esc.banco, esc.ana, "equipe")["caminho"]
        assert "Enviar os 2 convites por e-mail" in web.get(equipe).text
        r = web.post(f"{equipe}/por-email", json={}).json()
        assert r["mensagem"] == "Convite enviado a Bruno Costa, Carla Dias."
        pagina = web.get(equipe).text
        assert "Convite enviado hoje para bruno@x.adv.br" in pagina
        assert "convites por e-mail</button>" not in pagina


def test_sem_servidor_de_email_continua_a_tela(esc: Escritorio, cfg):
    sem = cfg.model_copy(update={"email_servidor": ""})
    assert convite_email.mandar(esc.banco, esc.ana, sem, confirmar=True)["sem_servidor"]
    with TestClient(criar_app(sem), base_url=URL) as web:
        assert (
            "por e-mail</button>"
            not in web.get(views.gerar(esc.banco, esc.ana, "equipe")["caminho"]).text
        )
