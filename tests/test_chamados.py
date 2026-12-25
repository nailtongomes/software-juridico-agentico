"""O pedido que vai ao GitHub é público: mostra antes e não leva dado de ninguém (R-166)."""

import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from conftest import Escritorio
from test_mcp import servir

from pauta import chamados
from pauta.erros import Invalido, NaoEncontrado, SemPermissao

CASA = {"repo": "casa/pauta", "escritorio": "Lima Advocacia"}


def abrir(esc: Escritorio, quem=None, titulo="Agenda não abre", texto="Toquei e deu erro 500."):
    return chamados.abrir(esc.banco, quem or esc.bruno, "erro", titulo, texto, **CASA)


class GitHub:
    def __init__(self, status=201):
        self.status, self.pedidos = status, []

    def __call__(self, r: httpx.Request) -> httpx.Response:
        self.pedidos.append(r)
        return httpx.Response(
            self.status, json={"html_url": "https://github.com/casa/pauta/issues/1"}
        )


def enviar(esc, ident, github=None, token="t", quem=None):
    return chamados.enviar(
        esc.banco,
        quem or esc.bruno,
        ident,
        token=token,
        transporte=httpx.MockTransport(github or GitHub()),
        **CASA,
    )


@pytest.mark.parametrize(
    ("texto", "diz"),
    [
        ("O processo 0801234-56.2025.8.20.0001 sumiu", "número de processo"),
        ("Cliente de CPF 123.456.789-09", "CPF"),
        ("Empresa 12.345.678/0001-90", "CNPJ"),
        ("Escrevam para maria@exemplo.com", "e-mail"),
        ("Liguem no (84) 99999-1234", "telefone"),
        ("Abri https://pauta.exemplo/v/abc", "link"),
        ("Meu acesso é pauta_AbCdEf123", "senha"),
        ("O caso do JOAO da  Silva não abre", "João da Silva"),
        ("A Carla Dias não consegue entrar", "Carla Dias"),
        ("Aqui no Lima Advocacia não abre", "Lima Advocacia"),
    ],
)
def test_recusa_o_que_identifica_alguem(esc: Escritorio, texto, diz):
    esc.caso_completo()
    with pytest.raises(Invalido, match=diz):
        abrir(esc, texto=texto)
    with pytest.raises(Invalido):
        abrir(esc, titulo=texto[:90])
    assert chamados.listar(esc.banco, esc.ana) == []


def test_so_envia_o_que_foi_mostrado_e_uma_vez(esc: Escritorio):
    d = abrir(esc, texto="Falei com @fulano e deu erro 500.")
    github = GitHub()
    assert enviar(esc, d["id"], github)["enviado"]
    corpo = json.loads(github.pedidos[0].content)
    assert (corpo["title"], corpo["body"]) == (d["titulo"], d["corpo"])
    assert "@" not in corpo["body"] and "Bruno" not in corpo["body"]  # @ chamaria um estranho
    assert enviar(esc, d["id"], github)["url"].endswith("/issues/1")
    assert len(github.pedidos) == 1


def test_github_fora_devolve_o_link_e_fica_registrado(esc: Escritorio):
    d = abrir(esc)
    r = enviar(esc, d["id"], GitHub(500))
    assert not r["enviado"] and "500" in r["erro"]
    q = parse_qs(urlparse(r["url"]).query)
    assert q["title"] == [d["titulo"]] and q["body"] == [d["corpo"]]
    assert chamados.listar(esc.banco, esc.ana)[0]["erro"]
    assert enviar(esc, d["id"])["enviado"]  # dá para tentar de novo
    # sem token no servidor, é sempre pelo link
    outro = abrir(esc, titulo="Outra coisa")
    github = GitHub()
    assert not enviar(esc, outro["id"], github, token="")["enviado"] and github.pedidos == []


def test_quem_pode(esc: Escritorio):
    d = abrir(esc)
    with pytest.raises(NaoEncontrado):
        enviar(esc, d["id"], quem=esc.carla)
    assert chamados.listar(esc.banco, esc.carla) == []
    with pytest.raises(SemPermissao):
        abrir(esc, esc.robo)
    for i in range(chamados.MAX_POR_DIA):
        enviar(esc, abrir(esc, titulo=f"Erro {i}")["id"])
    with pytest.raises(Invalido, match="hoje"):
        enviar(esc, d["id"])


async def test_pela_ia(esc: Escritorio):
    from fastmcp import Client

    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:

            async def pedir(ferramenta="pendencias", **p):
                return (await bruno.call_tool(ferramenta, p)).content[0].text

            c = {
                "para": "pauta",
                "o_que": "Cor na agenda",
                "detalhes": "Por área.",
                "tipo": "ideia",
            }
            r = json.loads(await pedir("registrar", tipo="pendencia", campos=c))
            texto, ident = r["mensagem"], r["id"]
            assert "Ainda não enviado" in texto and "[Ideia] Cor na agenda" in texto
            assert "rascunho, não enviado" in await pedir()
            assert "issues/new?title=" in await pedir(id=ident, resposta="enviar")
            assert "falta criar no GitHub" in await pedir()
            fontes = await pedir("tipos", tipo="fontes")
            assert "DJEN" in fontes and "Domicílio" in fontes and "DataJud" in fontes
            assert "fontes" in await pedir("tipos")
