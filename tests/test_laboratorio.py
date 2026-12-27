"""O escritório de laboratório: limpa tudo, e nunca o de um cliente (R-350)."""

import json

import pytest
from fastmcp import Client
from test_escritorios import cfg  # noqa: F401
from test_mcp import servir, texto

from prumo import caderno, db, escritorios, laboratorio, pessoas
from prumo.acesso import Ator
from prumo.erros import Invalido, SemPermissao


@pytest.fixture
def lab(cfg):  # noqa: F811
    r = escritorios.criar(cfg, de_laboratorio=True)
    banco = cfg.escritorios / r["codigo"] / escritorios.BANCO
    return cfg, r, banco


def ana(banco, chave) -> Ator:
    return pessoas.autenticar(banco, chave, "ia")


def contar(banco) -> int:
    with db.leitura(banco) as con:
        return con.execute("SELECT count(*) FROM nota").fetchone()[0]


def test_recomecar_apaga_os_testes_e_guarda_as_conexoes(lab):
    _, r, banco = lab
    quem = ana(banco, r["conexoes"]["Ana Lima"])
    antes = contar(banco)
    caderno.registrar(banco, quem, "cliente", {"nome": "Lixo do teste"})
    estranho = pessoas.criar_pessoa(banco, "Zé do Teste", "advogado", "ze@exemplo.com")
    chave = pessoas.criar_token(banco, estranho["id"])
    with db.transacao(banco) as con:  # um teste desligou alguém
        con.execute("UPDATE pessoa SET ativo = 0 WHERE nome = 'Carla Dias'")

    dito = laboratorio.recomecar(banco, quem)["mensagem"]
    assert "não apaguei" in dito and "Ana Lima" in dito and contar(banco) == antes + 1

    laboratorio.recomecar(banco, quem, confirmar=True)
    assert contar(banco) == antes
    for nome, dela in r["conexoes"].items():
        assert ana(banco, dela).nome == nome
    with pytest.raises(Exception, match="não vale|inválid|venceu|revogad"):
        ana(banco, chave)
    with db.leitura(banco) as con:
        assert not con.execute("PRAGMA foreign_key_check").fetchall()
        assert con.execute("SELECT codigo FROM casa").fetchone()["codigo"] == r["codigo"]
    laboratorio.recomecar(banco, quem, confirmar=True)  # e de novo


def test_escritorio_de_verdade_recusa(esc):  # noqa: F811
    antes = contar(esc.banco)
    with pytest.raises(SemPermissao, match="Nada foi apagado"):
        laboratorio.recomecar(esc.banco, esc.ana, confirmar=True)
    assert contar(esc.banco) == antes


def test_a_ficha_copiada_para_outro_escritorio_nao_vale(lab):
    cfg, _, banco = lab  # noqa: F811
    outro = escritorios.criar(cfg, "Silva Advocacia", "Rui Silva")
    dele = cfg.escritorios / outro["codigo"] / escritorios.BANCO
    ficha = json.loads((banco.parent / laboratorio.FICHA).read_text())
    (dele.parent / laboratorio.FICHA).write_text(json.dumps(ficha))
    assert not laboratorio.equipe(dele)
    # nem com o código acertado à mão: a equipe não é a inventada
    ficha["codigo"] = outro["codigo"]
    (dele.parent / laboratorio.FICHA).write_text(json.dumps(ficha))
    assert not laboratorio.equipe(dele)


def test_so_na_criacao_e_so_o_socio(lab):
    cfg, r, banco = lab  # noqa: F811
    for errado in ({"socio": "Rui Silva"}, {"pacote": banco}):
        with pytest.raises(Invalido, match="laboratório"):
            escritorios.criar(cfg, de_laboratorio=True, **errado)
    with pytest.raises(SemPermissao, match="sócio"):
        laboratorio.recomecar(banco, ana(banco, r["conexoes"]["Carla Dias"]), confirmar=True)
    assert "laboratório" in escritorios.como_texto(escritorios.listar(cfg))


async def test_a_ferramenta_so_aparece_la(lab):
    cfg, r, _ = lab  # noqa: F811
    outro = escritorios.criar(cfg, "Silva Advocacia", "Rui Silva")
    dele = cfg.escritorios / outro["codigo"] / escritorios.BANCO
    with db.leitura(dele) as con:
        rui = con.execute("SELECT id FROM pessoa").fetchone()["id"]
    chave = pessoas.criar_token(dele, rui)
    with servir(None, cfg) as url:
        async with Client(url, auth=r["conexoes"]["Ana Lima"]) as c:
            assert "recomecar" in {f.name for f in await c.list_tools()}
            assert "não apaguei" in texto(await c.call_tool("recomecar"))
            assert "recomeçou" in texto(await c.call_tool("recomecar", {"confirmar": True}))
            assert "Ana Lima" in texto(await c.call_tool("onde_estamos"))  # a conexão segue
        async with Client(url, auth=chave) as c:
            assert "recomecar" not in {f.name for f in await c.list_tools()}
            with pytest.raises(Exception, match="Nada foi apagado"):
                await c.call_tool("recomecar", {"confirmar": True})


def test_endereco_inventado_nao_recebe_email():
    from prumo import correio
    from prumo.config import Config

    sem = Config(_env_file=None, email_servidor="smtp.invalido")  # nem chega a conectar
    assert "inventado" in correio.por_smtp(sem, "ana@demo.adv.br", "Oi", "Texto")
