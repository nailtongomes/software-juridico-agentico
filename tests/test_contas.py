"""A conta que a própria pessoa cria, a cota, a lista de espera e a suspensão (R-293 a R-296)."""

import shutil
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from test_escritorios import CABECA, URL, mcp
from test_primeiro_acesso import comecar_login, terminar_login

from prumo import (
    conferencia,
    contas,
    convites,
    db,
    escritorios,
    limites,
    mestre,
    pessoas,
    predio,
    rotinas,
)
from prumo.config import Config
from prumo.erros import Conflito, Invalido
from prumo.main import criar_app

EU = {"escritorio": "Prado Advocacia", "nome": "Íris Prado", "oab": "OAB/RN 1.234", "email": ""}
OUTRO = {"escritorio": "Reis e Reis", "nome": "Lia Reis", "oab": "", "email": "Lia@Reis.example"}


@pytest.fixture
def cfg(tmp_path) -> Config:
    return Config(
        escritorios=tmp_path / "e",
        url_publica=URL,
        contas=3,
        responsavel="Exemplo Ltda.",
        contato="fale@prumo.example",
        _env_file=None,
    )


@pytest.fixture
def site(cfg):
    with TestClient(predio.criar(cfg), base_url=URL, follow_redirects=False) as cliente:
        yield cliente


def pedido(dados=EU, **mais) -> contas.Pedido:
    return contas.Pedido(**{**dados, "aceita_termos": True, **mais})


def encher(cfg, n: int = 3) -> list[dict]:
    return [
        contas.criar(cfg, pedido(nome=f"Pessoa Número{i}", oab=f"SP {i + 1}")) for i in range(n)
    ]


def no_mestre(cfg, sql: str, *valores):
    with db.transacao(cfg.mestre) as con:
        return [dict(x) for x in con.execute(sql, valores)]


# ---------------------------------------------------------------- a página


def test_a_pagina_de_lancamento(site, cfg):
    html = site.get("/").text
    assert "3 de 3" in html and "/llms.txt" in html and "Exemplo Ltda. " in html
    assert "noindex" not in html  # quem procura precisa achar
    for caminho in ("lancamento.css", "lancamento.png", "fontes/besley.woff2"):
        assert site.get(f"/estatico/{caminho}").status_code == 200, caminho
    termos = site.get("/termos").text
    assert "Exemplo Ltda." in termos and "fale@prumo.example" in termos
    encher(cfg, 2)
    assert "Resta <b>1 de 3" in site.get("/").text
    encher(cfg)
    assert "lista de espera" in site.get("/").text


@pytest.mark.parametrize("falta", ["contas", "responsavel", "contato"])
def test_sem_dizer_quem_hospeda_ninguem_cria_conta(cfg, falta):
    fechado = cfg.model_copy(update={falta: 0 if falta == "contas" else " "})
    with TestClient(predio.criar(fechado), base_url=URL, follow_redirects=False) as site:
        assert "só por convite" in site.get("/").text and "/conta" not in site.get("/").text
        assert "Criar a conta" not in site.get("/llms.txt").text
        r = site.post("/contas", json=EU)
        assert r.status_code == 422 and not escritorios.codigos(cfg)
        assert "Criar a conta" not in site.get(comecar_login(site)[1]).text
    itens = conferencia.como_texto(
        [x for x in conferencia.dos_escritorios(fechado) if "conta" in x.texto]
    )
    assert ("Ninguém consegue criar conta" in itens) == (falta != "contas")


def test_num_servidor_de_um_escritorio_nada_muda(tmp_path):
    cfg = Config(banco=tmp_path / "x.db", contas=100, responsavel="X", contato="y", _env_file=None)
    with TestClient(criar_app(cfg)) as site:
        assert "Para ver o seu dia" in site.get("/").text
        assert site.get("/conta").status_code == 404 and site.get("/termos").status_code == 404


# ---------------------------------------------------------------- criar


def test_pela_tela_ate_a_ia_ligada(site, cfg):
    tela = site.get("/conta", params=EU).text  # o link que a IA preenche
    assert 'value="Prado Advocacia"' in tela and 'value="OAB/RN 1.234"' in tela
    assert "checked" not in tela  # os termos, só a pessoa aceita
    r = site.post("/conta", data=EU)
    assert r.status_code == 422 and "aceitar os termos" in r.text and "Íris Prado" in r.text
    r = site.post("/conta", data={**EU, "termos": "1"})
    assert r.status_code == 303
    pagina = site.get(r.headers["location"]).text
    assert "A conta está pronta" in pagina and "Olá, Íris" in pagina
    convite = urlsplit(r.headers["location"]).path
    codigo = site.post(f"{convite}/codigo", json={"nivel": "total"}).json()["codigo"]
    token = site.post("/conectar", json={"codigo": codigo}).json()["token"]
    assert "Prado Advocacia" in mcp(site, token, "onde_estamos").text
    (c,) = escritorios.codigos(cfg)
    dele = escritorios.config_de(cfg, c)
    assert limites.plano(dele.banco).nome == "teste"
    with db.leitura(dele.banco) as con:
        (p,) = pessoas.listar(con)
    assert (p["papel"], p["oab"]) == ("socio", "RN 1234")
    (x,) = no_mestre(cfg, "SELECT * FROM conta")
    assert (x["estado"], x["codigo"], x["termos"]) == ("criada", c, contas.TERMOS)


def pela_ia(site, dados):
    """Como a IA faz: pede, lê os termos à pessoa e manda de novo com o código."""
    codigo = site.post("/contas", json=dados).json()["confirmacao"]
    return site.post("/contas", json={**dados, "confirmacao": codigo})


def test_pela_ia(site, cfg):
    guia = site.get("/llms.txt").text
    assert f"POST? {URL}/contas" in guia and "restam 3 de 3" in guia
    # a primeira vez só traz o que ler à pessoa, mesmo que a IA diga que ela aceita (R-405)
    sem = site.post("/contas", json={**EU, "aceita_termos": True}).json()
    assert sem["situacao"] == "confirmar" and not escritorios.codigos(cfg)
    assert "Nada foi criado" in sem["mensagem"] and "Você aceita?" in sem["leia_para_a_pessoa"][-1]
    outro = {**OUTRO, "confirmacao": sem["confirmacao"]}  # o código de um não serve a outro
    assert site.post("/contas", json=outro).json()["situacao"] == "confirmar"
    r = pela_ia(site, EU).json()
    assert r["situacao"] == "criada" and "convite" in r["proximo_passo"]
    codigo = site.post(urlsplit(r["convite"]).path + "/codigo", json={"nivel": "prepara"}).json()
    assert f"{URL}/conectar" in codigo["recado"]
    assert site.post("/conectar", json={"codigo": codigo["codigo"]}).status_code == 200


def test_no_meio_do_login_da_ia(site, cfg):
    ident, tela = comecar_login(site)
    html = site.get(tela).text
    ir = f"/conta?pedido={tela.rsplit('/', 1)[1]}"
    assert ir in html
    assert "Claude</b> já fica ligado" in site.get(ir).text
    dados = {**EU, "termos": "1", "pedido": tela.rsplit("/", 1)[1]}
    r = site.post("/conta", data=dados)
    assert r.status_code == 422 and "como a IA vai trabalhar" in r.text
    assert not escritorios.codigos(cfg)  # não cria pela metade
    r = site.post("/conta", data={**dados, "nivel": "total"})
    c = terminar_login(site, ident, r)
    assert "Prado Advocacia" in mcp(site, c["access_token"], "onde_estamos").text
    # o pedido já foi usado: recarregar não cria outra
    assert site.post("/conta", data={**dados, "nivel": "total"}).status_code == 404
    assert len(escritorios.codigos(cfg)) == 1


def test_login_com_endereco_desconhecido_avisa_antes_de_criar(site):
    _, tela = comecar_login(site, "https://golpe.example/volta")
    html = site.get(f"/conta?pedido={tela.rsplit('/', 1)[1]}").text
    assert "golpe.example" in html and "Só continue se foi você" in html


@pytest.mark.parametrize(
    "mudanca",
    [
        {"escritorio": " "},
        {"nome": "Íris"},
        {"oab": ""},
        {"oab": "1234"},
        {"email": "sem-arroba"},
        {"email": "a@b.example\nBcc: x@y.example"},
        {"aceita_termos": False},
    ],
)
def test_faltou_ou_veio_errado(cfg, mudanca):
    with pytest.raises(Invalido):
        contas.criar(cfg, pedido(**mudanca))
    assert not escritorios.codigos(cfg)


# ---------------------------------------------------------------- a mesma pessoa


def test_perdeu_o_link_antes_de_entrar(site, cfg):
    um = contas.criar(cfg, pedido())
    dois = contas.criar(cfg, pedido(oab="rn1234", nome="iris prado", escritorio="Outro nome"))
    assert dois["codigo"] == um["codigo"] and dois["escritorio"] == "Prado Advocacia"
    assert site.get(urlsplit(um["convite"]).path).status_code == 404
    assert site.get(urlsplit(dois["convite"]).path).status_code == 200
    with pytest.raises(Conflito):  # sabe a OAB, mas não é a pessoa
        contas.criar(cfg, pedido(nome="Zé Curioso"))


def test_escritorio_em_uso_nao_se_reabre_pela_oab(cfg):
    um = contas.criar(cfg, pedido())
    banco = escritorios.config_de(cfg, um["codigo"]).banco
    codigo = convites.novo_codigo(banco, um["convite"].rsplit("/", 1)[1], "total")
    convites.trocar_codigo(banco, codigo)
    # meses parado: a faxina leva as chaves, e o escritório continua sendo de quem é
    with db.transacao(banco) as con:
        for tabela in ("token", "link"):
            con.execute(f"DELETE FROM {tabela}")
    with pytest.raises(Conflito) as erro:
        contas.criar(cfg, pedido())
    assert "fale@prumo.example" in erro.value.proximo_passo
    with pytest.raises(Invalido):
        escritorios.convite_de_novo(cfg, um["codigo"])
    assert escritorios.listar(cfg)["itens"][0]["comecou"]


# ---------------------------------------------------------------- a cota


def test_acabou_a_cota_e_a_lista_de_espera(site, cfg):
    encher(cfg)
    r = site.post("/conta", data={**EU, "termos": "1"})
    assert r.status_code == 422 and "Deixe o seu e-mail" in r.text
    r = site.post("/conta", data={**OUTRO, "termos": "1"})
    assert r.status_code == 200 and "lugar 1" in r.text and "lia@reis.example" in r.text
    assert contas.criar(cfg, pedido(OUTRO))["lugar"] == 1  # pedir de novo não muda o lugar
    assert contas.criar(cfg, pedido(email="iris@prado.example"))["lugar"] == 2
    assert len(escritorios.codigos(cfg)) == 3
    assert "acabaram" in site.get("/llms.txt").text


def test_cem_pedidos_ao_mesmo_tempo_nao_passam_da_cota(cfg):
    mestre.migrar(cfg.mestre)

    def um(i: int) -> str:
        p = pedido(nome=f"Pessoa Número{i}", oab="", email=f"p{i}@x.example")
        return contas.criar(cfg, p)["situacao"]

    with ThreadPoolExecutor(8) as todos:
        deu = list(todos.map(um, range(20)))
    assert deu.count("criada") == 3 == len(escritorios.codigos(cfg)) and deu.count("espera") == 17


def test_robo_vai_para_a_lista(site, cfg, monkeypatch):
    monkeypatch.setattr(contas, "POR_ENDERECO", 2)
    for i in range(3):
        p = {"escritorio": "E", "nome": "Nome Certo", "email": f"p{i}@x.example"}
        r = pela_ia(site, p).json()
        assert r["situacao"] == ("criada" if i < 2 else "espera")
    monkeypatch.setattr(contas, "POR_HORA", 1)
    assert contas.criar(cfg, pedido(OUTRO))["situacao"] == "espera"


def test_atras_do_proxy_ninguem_vai_para_a_lista_por_engano(cfg):
    """R-301: todos chegam com o endereço do proxy; vale só o limite de todos juntos."""
    porteiro = contas.Porteiro()
    for de in ("172.18.0.2", "189.6.1.1"):
        for _ in range(contas.POR_ENDERECO):
            porteiro.contar(de)
    assert porteiro.cabe("172.18.0.2") and not porteiro.cabe("189.6.1.1")


def test_falhou_no_meio_devolve_a_vaga_e_o_lugar(cfg, monkeypatch):
    mestre.migrar(cfg.mestre)

    def quebra(*_, **__):
        raise sqlite3.OperationalError("disco cheio")

    with monkeypatch.context() as m:
        m.setattr(escritorios, "criar", quebra)
        with pytest.raises(sqlite3.OperationalError):
            contas.criar(cfg, pedido())
    assert contas.porta(cfg).vagas == 3
    encher(cfg)
    contas.criar(cfg, pedido(OUTRO))
    (x,) = contas.listar(cfg)["espera"]
    with monkeypatch.context() as m:
        m.setattr(escritorios, "criar", quebra)
        with pytest.raises(sqlite3.OperationalError):
            contas.liberar(cfg, x["id"])
    assert [y["id"] for y in contas.listar(cfg)["espera"]] == [x["id"]]
    # o servidor caiu no meio: quem ficou preso se solta sozinho
    velho = "2020-01-01T00:00:00+00:00"
    no_mestre(cfg, "UPDATE conta SET estado = 'criando', comecou_em = ?, liberada_em = ? "
                   "WHERE id = ?", velho, velho, x["id"])  # fmt: skip
    assert contas.criar(cfg, pedido(OUTRO))["lugar"] == 1


# ---------------------------------------------------------------- quem hospeda


@pytest.fixture
def chave(cfg) -> str:
    return mestre.nova_chave(cfg.mestre)


def test_liberar_da_lista(site, cfg, chave):
    encher(cfg)
    contas.criar(cfg, pedido(OUTRO))
    html = site.get(f"/mestre/{chave}/escritorios").text
    assert "Lia Reis" in html and "0 de 3" in html
    (x,) = contas.listar(cfg)["espera"]
    assert site.post("/mestre/errada/liberar", json={"id": x["id"]}).status_code == 404
    r = site.post(f"/mestre/{chave}/liberar", json={"id": x["id"]}).json()
    assert "Mande você o convite" in r["mensagem"] and r["convite"] in r["recado"]
    assert "Olá, Lia" in site.get(urlsplit(r["convite"]).path).text
    assert site.post(f"/mestre/{chave}/liberar", json={"id": x["id"]}).status_code == 404


def test_tirar_da_lista_apaga_o_cadastro(site, cfg, chave):
    encher(cfg)
    contas.criar(cfg, pedido(OUTRO))
    (x,) = contas.listar(cfg)["espera"]
    assert site.post(f"/mestre/{chave}/tirar-da-espera", json={"id": x["id"]}).status_code == 200
    assert not no_mestre(cfg, "SELECT 1 FROM conta WHERE email IS NOT NULL")


def test_com_email_o_convite_vai_sozinho(cfg):
    com = cfg.model_copy(update={"email_servidor": "smtp.example"})
    foram = []
    contas.criar(com, pedido(OUTRO), enviar=lambda *a: foram.append(a[1:]) or "")
    ((para, assunto, texto),) = foram
    assert para == "lia@reis.example" and "/convite/" in texto and "\n" not in assunto
    encher(cfg, 2)
    contas.criar(com, pedido(email="iris@prado.example"))
    (x,) = contas.listar(cfg)["espera"]
    r = contas.liberar(com, x["id"], lambda *_: "a senha não vale")
    assert "Mande você" in r["mensagem"] and "a senha não vale" in r["mensagem"]


def test_suspender_e_voltar(site, cfg, chave, capsys):
    um = contas.criar(cfg, pedido())
    codigo = site.post(urlsplit(um["convite"]).path + "/codigo", json={"nivel": "total"}).json()
    token = site.post("/conectar", json=codigo).json()["token"]
    corpo = {"codigo": um["codigo"], "motivo": ""}
    assert site.post(f"/mestre/{chave}/suspender", json=corpo).status_code == 422
    corpo["motivo"] = "OAB de outra pessoa"
    assert site.post(f"/mestre/{chave}/suspender", json=corpo).status_code == 200
    r = mcp(site, token, "onde_estamos")
    assert r.status_code == 403 and "OAB de outra pessoa" in r.text and "fale@prumo" in r.text
    assert contas.porta(cfg).vagas == 3  # a vaga volta
    assert "Suspenso" in site.get(f"/mestre/{chave}/escritorios").text
    with pytest.raises(Conflito):  # criar de novo não contorna
        contas.criar(cfg, pedido())
    andou = []
    for todos in (False, True):  # só a cópia segue
        rotinas.EmCada(cfg, lambda c: lambda _, c=c: andou.append(c), todos).passo(datetime.now())
    assert len(andou) == 1
    assert site.post(f"/mestre/{chave}/reativar", json=corpo).status_code == 200
    assert mcp(site, token, "onde_estamos").status_code == 200
    r = site.post(f"/mestre/{chave}/suspender", json={"codigo": "../..", "motivo": "x"})
    assert r.status_code == 404


def test_a_ia_de_quem_hospeda_sabe_das_vagas(site, cfg, chave):
    encher(cfg, 1)
    corpo = {"name": "escritorios", "arguments": {}}
    r = site.post(
        f"/mestre/{chave}/mcp",
        headers=CABECA,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": corpo},
    ).text
    assert "restam 2 de 3" in r and "Pessoa Número0" not in r


# ---------------------------------------------------------------- quando quebra


def test_cadastro_quebrado_nao_derruba_a_pagina_nem_os_escritorios(cfg, capsys):
    um = contas.criar(cfg, pedido())
    for resto in ("-wal", "-shm"):
        Path(f"{cfg.mestre}{resto}").unlink(missing_ok=True)
    cfg.mestre.write_bytes(b"isto nao e um banco" * 500)
    with TestClient(predio.criar(cfg), base_url=URL, follow_redirects=False) as site:
        assert "cadastro está fora do ar" in site.get("/").text
        assert "cadastro está fora do ar" in site.get("/conta").text
        r = site.post("/contas", json=OUTRO)
        assert r.status_code == 409 and "Não dá para criar contas agora" in r.json()["mensagem"]
        assert site.get(urlsplit(um["convite"]).path).status_code == 200
    assert "o banco mestre não abriu" in capsys.readouterr().out


def test_banco_mestre_de_antes_ganha_o_cadastro(tmp_path):
    velho = tmp_path / "m.db"
    con = db.conectar(velho)
    for comando in mestre.ESQUEMA.split(";"):
        con.execute(comando)
    con.execute("PRAGMA user_version = 1")
    con.close()
    copia = shutil.copy(velho, tmp_path / "n.db")
    for _ in range(2):
        mestre.migrar(Path(copia))
    with db.leitura(Path(copia)) as con:
        assert con.execute("SELECT count(*) AS n FROM conta").fetchone()["n"] == 0
