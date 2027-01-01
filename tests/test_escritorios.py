"""Vários escritórios num endereço: um banco para cada, e nada passa entre eles (R-289 a R-292)."""

import re
import shutil
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest
from conftest import ANTIGA, Escritorio, envelhecer_banco
from fastapi.testclient import TestClient
from test_primeiro_acesso import conectar, renovar

from prumo import (
    __version__,
    caderno,
    chamados,
    chaves,
    cli,
    conferencia,
    copia,
    correio,
    db,
    diario,
    escritorios,
    levar,
    limites,
    mestre,
    pessoas,
    predio,
    protocolos,
    relogio,
    rotinas,
    views,
)
from prumo.config import Config, config
from prumo.erros import Invalido, NaoEncontrado
from prumo.main import criar_app
from prumo.web import ENTRADA

URL = "http://localhost:8000"
FONTE = Path(chaves.__file__).parent
CABECA = {"Accept": "application/json, text/event-stream"}


@pytest.fixture
def cfg(tmp_path) -> Config:
    return Config(escritorios=tmp_path / "e", url_publica=URL, _env_file=None)


class Casa:
    """Um escritório com uma sócia e um cliente cujo nome só existe lá."""

    def __init__(self, cfg: Config, nome: str, socia: str, cliente: str) -> None:
        self.novo = escritorios.criar(cfg, nome, socia)
        self.codigo, self.cliente = self.novo["codigo"], cliente
        self.cfg = escritorios.config_de(cfg, self.codigo)
        self.banco = self.cfg.banco
        with db.leitura(self.banco) as con:
            (quem,) = pessoas.listar(con)
        self.token = pessoas.criar_token(self.banco, quem["id"])
        self.ator = pessoas.autenticar(self.banco, self.token, "ia")
        self.id = caderno.registrar(self.banco, self.ator, "cliente", {"nome": cliente})["id"]
        caso = {"titulo": f"Inventário {cliente}", "cliente": self.id, "responsavel": quem["id"]}
        caderno.registrar(self.banco, self.ator, "caso", caso)

    def link(self, modelo: str = "caixa") -> str:
        return views.gerar(self.banco, self.ator, modelo)["caminho"]


@pytest.fixture
def dois(cfg) -> tuple[Casa, Casa]:
    return (
        Casa(cfg, "Silva Advogados", "Rita Silva", "Zenóbio Fragoso"),
        Casa(cfg, "Souza e Souza", "Hugo Souza", "Quitéria Bandeira"),
    )


@pytest.fixture
def site(cfg, dois):
    app = predio.criar(cfg)
    with TestClient(app, base_url=URL, follow_redirects=False) as cliente:
        cliente.portaria = app.app
        yield cliente


def trocar(chave: str, de: Casa, para: Casa) -> str:
    assert f"{de.codigo}." in chave
    return chave.replace(f"{de.codigo}.", f"{para.codigo}.")


def mcp(site, token: str, ferramenta: str, **args):
    return site.post(
        "/mcp",
        headers={**CABECA, "Authorization": f"Bearer {token}"},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": ferramenta, "arguments": args},
        },
    )


# ---------------------------------------------------------------- a chave


def test_toda_chave_nasce_num_lugar_so():
    """Chave criada por fora não teria o código, e o link dela não abriria aqui."""
    livres = {"chaves.py", "ids.py", "mestre.py", "captura.py", "levar.py"}
    for x in FONTE.glob("*.py"):
        if x.name not in livres:
            assert not re.search(r"secrets\.(token|choice)", x.read_text()), x.name


def test_todo_endereco_com_chave_passa_pela_portaria(tmp_path):
    app = criar_app(Config(banco=tmp_path / "x.db", _env_file=None))
    dentro = [r for x in app.routes for r in getattr(x, "original_router", app).routes]
    com_chave = {
        r.path.split("/")[1]
        for r in dentro
        if re.match(r"/[\w-]+/\{(token|codigo)\}", getattr(r, "path", ""))
    }
    assert com_chave == predio.DE_LINK


def test_o_codigo_na_chave(dois):
    a, _ = dois
    assert chaves.escritorio(a.token) == a.codigo == chaves.escritorio(a.link().split("/")[2])
    with db.leitura(a.banco) as con:
        porta, codigo = chaves.nova(con, "porta_"), chaves.novo_codigo(con)
        guardados = [x["prefixo"] for x in con.execute("SELECT prefixo FROM token")]
    assert chaves.escritorio(porta) == a.codigo
    assert re.fullmatch(rf"{a.codigo.upper()}-\w{{5}}-\w{{5}}", codigo)
    assert chaves.escritorio_do_codigo(codigo.lower().replace("-", " ")) == a.codigo
    # o que se guarda para reconhecer é o sorteado, e não o código, igual em todas
    assert guardados == ["prumo_" + a.token.split(".")[1][:6]]
    for nada in ("", "prumo_abcdefgh", "../..", "k7p.abc", "K7PM.abc", "a0bc.x", "abcde.x"):
        assert chaves.escritorio(nada) == ""
    with pytest.raises(Invalido):  # num pedido para fora, a chave é barrada como as outras
        chamados.pedir(
            a.banco,
            a.ator,
            {"o_que": "Não conecta", "detalhes": f"Uso {a.token}", "tipo": "erro"},
            repo="",
            escritorio="Silva",
            destino=a.cfg.mestre,
        )


def test_num_servidor_de_um_so_a_chave_nao_muda(esc: Escritorio):
    assert "." not in esc.tokens["ana"]
    assert "." not in views.gerar(esc.banco, esc.ana, "caixa")["caminho"]


# ---------------------------------------------------------------- isolamento


def test_cada_um_ve_so_o_seu(site, dois):
    for eu, outro in (dois, dois[::-1]):
        r = mcp(site, eu.token, "buscar", texto="", tipo="cliente")
        assert r.status_code == 200 and eu.cliente in r.text and outro.cliente not in r.text
        assert outro.cliente not in mcp(site, eu.token, "abrir", id=outro.id).text
        lista = site.get(eu.link().replace("/caixa", "/lista?tipo=caso"))
        assert eu.cliente in lista.text and outro.cliente not in lista.text
        assert eu.cfg.escritorio in lista.text and outro.cfg.escritorio not in lista.text


def test_chave_com_o_codigo_de_outro_nao_abre_nada(site, dois):
    a, b = dois
    falsa = trocar(a.token, a, b)
    assert mcp(site, falsa, "onde_estamos").status_code == 401
    assert site.get("/v1/avisos", headers={"Authorization": f"Bearer {falsa}"}).status_code == 401
    for modelo in ("caixa", "equipe", "calendario", "diario", "arrumar"):
        certo = a.link(modelo)
        assert site.get(certo).status_code == 200, modelo
        r = site.get(trocar(certo, a, b))
        assert r.status_code == 404 and b.cfg.escritorio not in r.text, modelo
        assert site.get(certo.replace(f"{a.codigo}.", "")).status_code == 404


def test_codigo_que_nao_existe_responde_como_chave_que_nao_vale(site, dois):
    a, b = dois
    ruim = site.get(trocar(a.link(), a, b))
    nenhum = site.get(a.link().replace(f"{a.codigo}.", "zzzz."))
    assert (ruim.status_code, ruim.text) == (nenhum.status_code, nenhum.text)
    assert "zzzz" not in site.portaria.abertos and "zzzz" not in site.portaria.travas


def test_cancelar_link_e_desligar_pessoa_valem_so_no_proprio(site, dois):
    a, b = dois
    dele, dela = a.link(), b.link()
    assert site.post(dele.replace("/caixa", "/cancelar"), json={}).status_code == 200
    assert site.get(dele).status_code == 404 and site.get(dela).status_code == 200


def test_o_executor_de_um_nao_reserva_no_outro(site, dois):
    a, b = dois
    porta = protocolos.ligar(a.banco, a.ator, "Alfred")["token"]
    protocolos.ligar(b.banco, b.ator, "Alfred")
    onde = "/v1/portas/executor_tribunal/reservar"
    certo = site.post(onde, headers={"Authorization": f"Bearer {porta}"})
    falso = site.post(onde, headers={"Authorization": f"Bearer {trocar(porta, a, b)}"})
    assert (certo.status_code, falso.status_code) == (204, 401)


# ---------------------------------------------------------------- a IA se liga


def codigo_de(site, casa: Casa) -> str:
    caminho = urlsplit(casa.novo["convite"]).path
    assert casa.cfg.escritorio in site.get(caminho).text
    return site.post(f"{caminho}/codigo", json={"nivel": "total"}).json()["codigo"]


def test_login_pelo_endereco_comum_cai_no_escritorio_da_pessoa(site, dois, cfg):
    a, b = dois
    codigo = codigo_de(site, a)
    trocado = b.codigo.upper() + codigo[4:]
    assert conectar(site, trocado)["recusa"].status_code == 422  # o código de um não abre o outro
    c = conectar(site, codigo.lower())
    assert chaves.escritorio(c["access_token"]) == a.codigo
    assert a.cliente in mcp(site, c["access_token"], "buscar", tipo="cliente").text
    novo = renovar(site, c, c["refresh_token"]).json()
    assert mcp(site, novo["access_token"], "onde_estamos").status_code == 200
    assert renovar(site, c, trocar(novo["refresh_token"], a, b)).status_code in (400, 401)
    # o aplicativo só fica conhecido onde alguém o usou; na entrada, só o cadastro dele
    with db.leitura(b.banco) as con:
        assert not con.execute("SELECT 1 FROM app_ia").fetchone()
    with db.leitura(cfg.escritorios / escritorios.ENTRADA) as con:
        for tabela in ("pessoa", "token", "link", "codigo_acesso", "renovacao", "nota"):
            assert not con.execute(f"SELECT 1 FROM {tabela}").fetchone(), tabela
        assert [x["usado_em"] is None for x in con.execute("SELECT usado_em FROM app_ia")]
    fim = {"token": novo["access_token"], "client_id": c["client_id"]}
    assert site.post("/revoke", data=fim).status_code == 200
    assert mcp(site, novo["access_token"], "onde_estamos").status_code == 401


def test_o_aplicativo_volta_meses_depois_com_o_mesmo_cadastro(site, dois, cfg):
    c = conectar(site, codigo_de(site, dois[0]))
    banco = cfg.escritorios / escritorios.ENTRADA
    with db.transacao(banco) as con:
        con.execute("UPDATE app_ia SET criado_em = '2020-01-01T00:00:00+00:00'")
        con.execute(
            "INSERT INTO app_ia (id, dados, criado_em) VALUES ('nunca', '{}', '2020-01-01')"
        )
    conectar(site, "ABCDE-FGHJK")  # outro cadastro faz a faxina
    with db.leitura(banco) as con:
        ficam = {x["id"] for x in con.execute("SELECT id FROM app_ia")}
    assert c["client_id"] in ficam and "nunca" not in ficam


def test_ia_sem_tela_troca_o_codigo(site, dois):
    a, b = dois
    codigo = codigo_de(site, b)
    errado = site.post("/conectar", json={"codigo": a.codigo + codigo[4:]})
    assert errado.status_code == 422
    r = site.post("/conectar", json={"codigo": codigo, "programa": "Grok"}).json()
    assert r["mcp"] == f"{URL}/mcp" and b.cliente in mcp(site, r["token"], "buscar").text
    for ruim in ("[]", "{", '{"codigo": 5}', "x" * 70_000):
        r = site.post("/conectar", content=ruim, headers={"Content-Type": "application/json"})
        assert r.status_code == 422


def test_entrada_fixa_no_celular(site, dois):
    a, _ = dois
    r = site.post(a.link().replace("/caixa", "/manter"), json={})
    assert chaves.escritorio(site.cookies[ENTRADA]) == a.codigo
    volta = site.get("/")
    assert volta.status_code == 303 and volta.headers["location"] == r.json()["ir"]
    site.cookies.clear()
    assert site.get("/").status_code == 200


def test_o_que_e_de_todos_continua_no_ar(site):
    for caminho in ("/saude", "/llms.txt", "/receitas", "/estatico/comum.js", "/"):
        assert site.get(caminho).status_code == 200, caminho
    sem = site.post("/mcp", json={}, headers=CABECA)
    assert sem.status_code == 401 and "resource_metadata" in sem.headers["www-authenticate"]


# ---------------------------------------------------------------- um falha, os outros seguem


def estragar(banco: Path) -> None:
    for resto in ("-wal", "-shm"):
        Path(f"{banco}{resto}").unlink(missing_ok=True)
    banco.write_bytes(b"isto nao e um banco" * 500)


def test_banco_quebrado_nao_derruba_os_outros(cfg, dois, capsys):
    a, b = dois
    dele, dela = a.link(), b.link()
    estragar(b.banco)
    app = predio.criar(cfg)  # sobe mesmo assim
    assert b.codigo in capsys.readouterr().out
    with TestClient(app, base_url=URL) as site:
        r = site.get(dela)
        assert r.status_code == 503 and "apresentou um defeito" in r.text
        assert site.get(dele).status_code == 200 and site.get("/saude").status_code == 200
        d = escritorios.listar(cfg)
        assert d["com_falha"] == 1 and d["itens"][0]["codigo"] == b.codigo
        assert "apresentou um defeito" in escritorios.como_texto(
            d
        ) and "Silva" in escritorios.como_texto(d)


def test_quebrou_com_o_servidor_no_ar(cfg, dois):
    a, b = dois
    dele, dela = a.link(), b.link()
    with TestClient(predio.criar(cfg), base_url=URL, raise_server_exceptions=False) as site:
        assert site.get(dela).status_code == 200
        estragar(b.banco)
        assert site.get(dela).status_code >= 500
        assert site.get(dele).status_code == 200


def test_mestre_e_entrada_quebrados_nao_param_ninguem(cfg, dois, capsys):
    a, _ = dois
    cfg.mestre.write_bytes(b"lixo" * 2000)
    (cfg.escritorios / escritorios.ENTRADA).write_bytes(b"lixo" * 2000)
    with TestClient(predio.criar(cfg), base_url=URL, follow_redirects=False) as site:
        assert "banco mestre" in capsys.readouterr().out
        assert site.get(a.link()).status_code == 200
        assert conectar(site, codigo_de(site, a))["access_token"]  # a entrada recomeçou
        assert site.get("/mestre/abc").status_code == 404
    assert list(cfg.escritorios.glob("entrada-com-defeito-*.db"))


def test_atualizar_alcanca_todos_os_bancos(cfg, dois):
    a, b = dois
    for x in dois:
        with db.transacao(x.banco) as con:
            envelhecer_banco(con)
    with db.transacao(b.banco) as con:
        con.execute("DELETE FROM casa")
    falhas = escritorios.preparar(cfg)
    versoes = []
    for x in dois:
        with db.leitura(x.banco) as con:
            versoes.append(con.execute("PRAGMA user_version").fetchone()[0])
    assert versoes == [db.ultima_versao(), ANTIGA]
    assert a.codigo not in falhas
    assert list(escritorios.config_de(cfg, a.codigo).pasta_copias.glob("prumo-*.db.gz"))
    assert "outro escritório" in falhas[b.codigo]  # sem a ficha, não adivinha de quem é


def test_pasta_tirada_ou_posta_com_o_servidor_no_ar(site, dois, cfg):
    a, _ = dois
    link = a.link()
    assert site.get(link).status_code == 200 and a.codigo in site.portaria.abertos
    fora = cfg.escritorios.parent / "guardado"
    a.banco.parent.rename(fora)
    assert site.get(link).status_code == 404 and not a.banco.exists()  # não cria um vazio
    fora.rename(a.banco.parent)
    assert site.get(link).status_code == 200
    c = Casa(cfg, "Terceiro", "Nara Dias", "Olímpio Prata")
    assert site.get(c.link()).status_code == 200


def test_pasta_copiada_nao_vira_outro_escritorio(site, dois, cfg):
    a, _ = dois
    shutil.copytree(a.banco.parent, cfg.escritorios / "zzzz")
    with pytest.raises(Invalido, match="outro escritório"):
        escritorios.config_de(cfg, "zzzz")
    assert site.get(a.link().replace(a.codigo, "zzzz")).status_code == 503


def test_muita_gente_ao_mesmo_tempo_abre_um_app_so(site, dois):
    from concurrent.futures import ThreadPoolExecutor

    links = [x.link() for x in dois] * 6
    with ThreadPoolExecutor(12) as todos:
        assert {r.status_code for r in todos.map(site.get, links)} == {200}
    assert len(site.portaria.abertos) == 2


# ---------------------------------------------------------------- milhares deles (R-412)


def test_passou_do_teto_sai_quem_esta_parado_e_volta_sozinho(cfg, dois):
    a, b = dois
    app = predio.criar(cfg.model_copy(update={"abertos": 1}))
    with TestClient(app, base_url=URL, follow_redirects=False) as site:
        assert a.cliente in mcp(site, a.token, "buscar", texto=a.cliente).text
        assert b.cliente in mcp(site, b.token, "buscar", texto=b.cliente).text
        assert set(app.app.abertos) == {b.codigo}
        # a mesma chave continua valendo, sem ligar de novo, e nada de um passa ao outro
        r = mcp(site, a.token, "buscar", texto=a.cliente)
        assert r.status_code == 200 and a.cliente in r.text and b.cliente not in r.text
        assert set(app.app.abertos) == {a.codigo}
        app.app.abertos[a.codigo].em_curso = 1  # sendo atendido, não sai
        assert mcp(site, b.token, "onde_estamos").status_code == 200
        assert set(app.app.abertos) == {a.codigo, b.codigo}
        app.app.abertos[a.codigo].em_curso = 0


def test_sair_da_memoria_nao_devolve_as_tentativas_gastas(cfg, dois):
    a, b = dois
    app = predio.criar(cfg.model_copy(update={"abertos": 1}))
    with TestClient(app, base_url=URL) as site:
        site.get(a.link())
        antes = app.app.freios[a.codigo]
        site.get(b.link())
        site.get(a.link())
        assert app.app.freios[a.codigo] is antes


def test_subir_nao_espera_atualizar_todos_mas_a_visita_encontra_em_dia(cfg, dois):
    a, b = dois
    link = a.link()
    for x in dois:
        with db.transacao(x.banco) as con:
            envelhecer_banco(con)
    with TestClient(predio.criar(cfg), base_url=URL) as site:
        assert db.versao_escrita(b.banco) == ANTIGA
        assert site.get(link).status_code == 200
        assert db.em_dia(a.banco) and not db.em_dia(b.banco)
        rotinas.para_todos(cfg, rotinas.das_esperas)(
            datetime(2027, 3, 1, 9)
        )  # e o resto, aos poucos
        assert db.em_dia(b.banco)
    for x in dois:  # com a cópia de antes
        assert list(x.cfg.pasta_copias.glob("prumo-*.db.gz"))


def test_rotina_dorme_ate_o_banco_mudar(cfg, dois):
    a, b = dois
    vezes, volta = [], {a.codigo: rotinas.NADA, b.codigo: timedelta(minutes=5)}

    def criar(dele):
        codigo = dele.banco.parent.name
        return lambda _: vezes.append(codigo) or volta[codigo]

    passo, hora = rotinas.EmCada(cfg, criar).passo, datetime(2027, 3, 1, 9)
    for minuto in (0, 1, 4):
        passo(hora + timedelta(minutes=minuto))
    assert sorted(vezes) == sorted([a.codigo, b.codigo])
    passo(hora + timedelta(minutes=6))  # só quem pediu para ser lembrado
    assert vezes.count(b.codigo) == 2 and vezes.count(a.codigo) == 1
    caderno.registrar(a.banco, a.ator, "tarefa", {"o_que": "Ligar"})
    passo(hora + timedelta(minutes=7))
    assert vezes.count(a.codigo) == 2 and vezes.count(b.codigo) == 2


def test_contagem_aberta_e_aviso_ligado_nao_dormem(cfg, dois):
    a, _ = dois
    esperas, cartas = rotinas.das_esperas(a.cfg), rotinas.carteiro(a.cfg)
    momento = datetime(2027, 3, 1, 9)
    assert esperas(momento) == cartas(momento) == rotinas.NADA
    with db.transacao(a.banco) as con:
        con.execute(
            "INSERT INTO canal (pessoa_id, email, quando, pedido_em, confirmado_em) "
            "SELECT id, 'x@teste.adv.br', 'urgente', :q, :q FROM pessoa",
            {"q": "2027-01-01T00:00:00+00:00"},
        )
        con.execute(
            "INSERT INTO espera (id, ato, alvo, frase, fora, quem, pedido_por, papel, via, "
            "criada_em, vale_em) SELECT 'e1', 'dados', id, 'x', 'x', '[]', id, 'socio', 'tela', "
            "'2027-02-28T00:00:00+00:00', '2099-01-01T00:00:00+00:00' FROM pessoa"
        )
    assert cartas(momento) == correio.SEM_NOVIDADE and esperas(momento) is None


# ---------------------------------------------------------------- rotinas


def test_rotina_passa_em_cada_um_e_nao_para_no_que_falha(cfg, dois, capsys):
    a, b = dois
    estragar(a.banco)
    momento = datetime(2027, 3, 1, 3)
    for passo in rotinas.passos_da_copia(cfg):
        passo(momento)
        passo(momento)
    dito = capsys.readouterr().out
    assert dito.count(f"{a.codigo}:") == 1  # o mesmo erro não enche o registro
    assert list(b.cfg.pasta_copias.glob("prumo-*.db.gz"))
    assert not a.cfg.pasta_copias.exists()


def test_copias_separadas_e_a_marca_de_fora_vale_para_todos(cfg, dois, tmp_path):
    cfg = cfg.model_copy(update={"copias": tmp_path / "c"})
    mestre.migrar(cfg.mestre)
    for passo in rotinas.passos_da_copia(cfg):
        passo(datetime(2027, 3, 1, 3))
    assert {x.name for x in cfg.copias.iterdir() if x.is_dir()} == {x.codigo for x in dois}
    assert list(cfg.copias.glob("mestre-*.db"))
    assert escritorios.listar(cfg)["copias_so_aqui"]
    (cfg.copias / copia.MARCA_FORA).touch()
    for passo in rotinas.passos_da_copia(cfg):
        passo(datetime(2027, 3, 1, 4))
    assert not escritorios.listar(cfg)["copias_so_aqui"]


def test_todas_as_rotinas_aceitam_varios(cfg, dois, monkeypatch):
    monkeypatch.setattr(diario.Cnj, "responde", lambda _: None)
    for criar in (rotinas.carteiro, rotinas.dos_fluxos, rotinas.copiador, rotinas.leitor):
        passo = rotinas.para_todos(cfg, criar)
        if criar is not rotinas.leitor:  # este iria à rede
            passo(datetime(2027, 3, 1, 6))
            assert set(passo.__self__.passos) == {x.codigo for x in dois}
    with pytest.raises(Invalido, match="COPIA_HORA"):
        rotinas.para_todos(cfg.model_copy(update={"copia_hora": "duas"}), rotinas.copiador)


def test_o_aviso_a_quem_hospeda_so_leva_o_codigo(cfg, dois):
    a, b = dois
    cfg = cfg.model_copy(update={"aviso_url": "https://ntfy.exemplo/x"})
    foram = []
    z = escritorios.Zelador(cfg, lambda _: None, lambda url, t: foram.append(t) or "")
    z.passo(datetime(2027, 3, 1, 10))
    assert foram == []  # nada errado, nada sai
    estragar(b.banco)
    z.apos = None
    for hora in (3, 10, 11, 15):
        z.passo(datetime(2027, 3, 1, hora))
    assert len(foram) == 1 and f"1 de 2 pedem atenção: {b.codigo}" in foram[0]
    assert "Souza" not in foram[0]


# ---------------------------------------------------------------- quem hospeda


@pytest.fixture
def chave(cfg) -> str:
    return mestre.nova_chave(cfg.mestre)


def test_a_lista_de_quem_hospeda(site, dois, chave):
    a, b = dois
    html = site.get(f"/mestre/{chave}/escritorios").text
    assert "Silva Advogados" in html and "Souza e Souza" in html and a.codigo in html
    assert a.cliente not in html and b.cliente not in html
    assert site.get("/mestre/errada/escritorios").status_code == 404
    assert 'href="/mestre/' in site.get(f"/mestre/{chave}").text
    r = site.post(f"/mestre/{chave}/plano", json={"codigo": a.codigo, "plano": "assinatura"})
    assert "assinatura" in r.json()["mensagem"] and limites.plano(a.banco).nome == "assinatura"
    assert limites.plano(b.banco).nome == "teste"
    for ruim in ("../..", "zzzz", ""):
        r = site.post(f"/mestre/{chave}/plano", json={"codigo": ruim, "plano": "teste"})
        assert r.status_code == 404


def test_criar_pela_tela_ja_atende(site, chave, cfg):
    dados = {"escritorio": "Novo Escritório", "socio": "Íris Prado", "oab": "RN 1234"}
    r = site.post(f"/mestre/{chave}/escritorios", json=dados).json()
    assert r["convite"] in r["recado"]
    assert "Íris" in site.get(urlsplit(r["convite"]).path).text
    assert (
        site.post(
            f"/mestre/{chave}/escritorios", json={"escritorio": " ", "socio": "x"}
        ).status_code
        == 422
    )
    assert (
        site.post("/mestre/errada/escritorios", json=dados).status_code == 404
        and len(escritorios.codigos(cfg)) == 3
    )


def test_quem_hospeda_nao_faz_chave_de_escritorio_em_uso(site, dois, chave, cfg):
    novo = escritorios.criar(cfg, "Quarto", "Lia Reis")
    r = site.post(f"/mestre/{chave}/convite", json={"codigo": novo["codigo"]}).json()
    assert site.get(urlsplit(novo["convite"]).path).status_code == 404  # o perdido parou
    codigo = site.post(urlsplit(r["convite"]).path + "/codigo", json={"nivel": "total"}).json()
    assert site.post("/conectar", json=codigo).status_code == 200
    r = site.post(f"/mestre/{chave}/convite", json={"codigo": novo["codigo"]})
    assert r.status_code == 422 and "já está em uso" in r.json()["mensagem"]


def test_a_ia_de_quem_hospeda(site, dois, chave):
    def chamar(nome, **args):
        corpo = {"name": nome, "arguments": args}
        return site.post(
            f"/mestre/{chave}/mcp",
            headers=CABECA,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": corpo},
        ).text

    a, _ = dois
    lista = chamar("escritorios")
    assert "Silva Advogados" in lista and a.cliente not in lista and "/convite/" not in lista
    assert "plano teste" in chamar("mudar_plano", codigo=a.codigo, plano="teste", pessoas=3)
    assert limites.plano(a.banco).pessoas == 3


def test_o_pedido_diz_de_qual_escritorio_e_a_resposta_volta(site, dois, cfg):
    a, b = dois
    casa = {"repo": "", "escritorio": a.cfg.escritorio, "destino": a.cfg.mestre}
    d = chamados.pedir(
        a.banco, a.ator, {"o_que": "Filtro por vara", "detalhes": "Ajuda.", "tipo": "ideia"}, **casa
    )
    chamados.responder(a.banco, a.ator, d["id"], "Enviar", **casa)
    (x,) = mestre.ver(cfg.mestre)["itens"]
    assert x["escritorio"] == "Silva Advogados"
    mestre.responder(cfg.mestre, x["id"], "pronto", na_versao="1.2.0")
    for casa_, n in ((a, 1), (b, 0)):
        with db.leitura(casa_.banco) as con:
            feitos = con.execute("SELECT count(*) FROM chamado WHERE andamento = 'pronto'")
            assert feitos.fetchone()[0] == n


# ---------------------------------------------------------------- linha de comando e pacote


@pytest.fixture
def ambiente(cfg, monkeypatch):
    for nome in ("BANCO", "ESCRITORIO", "COPIAS", "COMANDO", "MESTRE"):  # o comando os muda
        monkeypatch.setenv(f"PRUMO_{nome}", "")
    monkeypatch.setenv("PRUMO_ESCRITORIOS", str(cfg.escritorios))
    monkeypatch.setenv("PRUMO_URL_PUBLICA", URL)

    def rodar(*args: str) -> int:
        monkeypatch.setenv("PRUMO_ESCRITORIOS", str(cfg.escritorios))
        monkeypatch.setenv("PRUMO_COPIAS", "")
        monkeypatch.setenv("PRUMO_COMANDO", "")
        config.cache_clear()
        return cli.main(list(args))

    yield rodar
    config.cache_clear()


def test_pelo_terminal(ambiente, cfg, capsys):
    assert ambiente("novo", "--escritorio", "Silva d'Ávila", "--socio", "Ana Silva") == 0
    dito = capsys.readouterr().out
    (codigo,) = escritorios.codigos(cfg)
    assert f"{URL}/convite/{codigo}." in dito and "Plano: teste" in dito
    assert ambiente("escritorios") == 0 and "Silva d'Ávila" in capsys.readouterr().out
    assert ambiente("--em", codigo, "equipe") == 0 and "Ana Silva" in capsys.readouterr().out
    assert ambiente("--em", codigo, "plano", "assinatura") == 0
    assert "Silva d'Ávila: plano assinatura" in capsys.readouterr().out
    assert ambiente("copiar") == 0 and f"{codigo}: prumo-" in capsys.readouterr().out
    assert ambiente("migrar") == 0 and "1 bancos prontos" in capsys.readouterr().out
    # sem dizer qual, nada é criado num banco que ninguém usa
    assert ambiente("equipe") == 1 and "--em" in capsys.readouterr().err
    assert ambiente("--em", "zzzz", "equipe") == 1 and "zzzz" in capsys.readouterr().err
    assert ambiente("--em", "../x", "restaurar") == 1


def test_volta_a_copia_de_um_escritorio_so(ambiente, cfg, dois, capsys):
    a, b = dois
    assert ambiente("copiar") == 0
    a.banco.rename(a.banco.with_name("com-defeito.db"))
    assert ambiente("--em", a.codigo, "restaurar") == 0
    assert escritorios.config_de(cfg, a.codigo).escritorio == "Silva Advogados"
    assert caderno.buscar(a.banco, a.ator, tipo="cliente")["itens"][0]["id"] == a.id


def test_vazio_no_env_nao_vira_a_pasta_atual(monkeypatch, cfg):
    for nome in ("ESCRITORIOS", "COPIAS", "MESTRE", "MODELO_PECA"):
        monkeypatch.setenv(f"PRUMO_{nome}", "")
    vazio = Config(_env_file=None)
    assert {vazio.escritorios, vazio.copias, vazio.mestre, vazio.modelo_peca} == {None}


def test_num_servidor_de_um_so(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("PRUMO_ESCRITORIOS", "")
    monkeypatch.setenv("PRUMO_BANCO", str(tmp_path / "x.db"))
    for args in (
        ["escritorios"],
        ["novo", "--escritorio", "A", "--socio", "B"],
        ["--em", "abcd", "equipe"],
    ):
        config.cache_clear()
        assert cli.main(args) == 1 and "um escritório só" in capsys.readouterr().err
    config.cache_clear()


def test_do_pacote_para_o_endereco_comum(esc: Escritorio, cfg, tmp_path):
    """Quem tinha servidor próprio, ou veio de outro endereço, chega com outro código."""
    esc.caso_completo()
    pacote = tmp_path / "p.zip"
    levar.pacote(esc.banco, pacote, esc.ana, "Lima & Costa")
    r = escritorios.criar(cfg, pacote=pacote)
    assert r["escritorio"] == "Lima & Costa" and r["socio"] == "Ana Lima"
    banco = escritorios.config_de(cfg, r["codigo"]).banco
    assert len(caderno.buscar(banco, esc.ana, tipo="caso")["itens"]) == 1
    assert limites.plano(banco).nome == "teste"
    ida = tmp_path / "ida.zip"
    levar.pacote(banco, ida, None, "Lima & Costa")
    outro = escritorios.criar(cfg, pacote=ida)
    assert outro["codigo"] != r["codigo"]  # o código não viaja com os dados
    assert chaves.escritorio(urlsplit(outro["convite"]).path.split("/")[2]) == outro["codigo"]


@pytest.mark.parametrize(
    "dados",
    [
        {"socio": ""},
        {"escritorio": " "},
        {"plano": "ouro"},
        {"pacote": Path("nao-existe.zip")},
    ],
)
def test_recusado_nao_deixa_nada(cfg, dados):
    with pytest.raises((Invalido, NaoEncontrado)):
        escritorios.criar(cfg, **{"escritorio": "Silva", "socio": "Ana", **dados})
    assert not cfg.escritorios.exists() or not list(cfg.escritorios.iterdir())


def test_conferir_diz_se_da_para_abrir(cfg, dois, monkeypatch):
    """Quem hospeda pergunta uma vez e lê o que falta, com o próximo passo (R-374)."""
    cf_ray: dict[str, str] = {"cf-ray": "1"}

    def porta(pedido: httpx.Request) -> httpx.Response:
        if pedido.url.path == "/saude":
            return httpx.Response(200, json={"versao": "1"}, headers=cf_ray)
        return httpx.Response(401, headers=cf_ray)

    def conferir(**mais) -> str:
        itens = conferencia.dos_escritorios(
            cfg.model_copy(update={"url_publica": "https://prumo.exemplo.com"} | mais),
            httpx.MockTransport(porta),
        )
        return conferencia.como_texto(itens) + "\n" + conferencia.resumo(itens)

    dito = conferir()
    for falta in (
        "As cópias ficam só neste servidor",
        "Ninguém ensaiou voltar uma cópia",
        "PRUMO_AVISO_URL",
        "PRUMO_EMAIL_",
        "PRUMO_ONDE",
        "PRUMO_RESPONSAVEL e PRUMO_CONTATO",
        "PRUMO_IP_DO_VISITANTE=CF-Connecting-IP",
        "Nada impede de usar",
    ):
        assert falta in dito
    assert f"Prumo {__version__}: Faltam" in dito

    monkeypatch.setattr(correio, "testar", lambda _: "")
    for casa in dois:
        with db.transacao(casa.banco) as con:
            con.execute(
                "INSERT INTO copia (quando, arquivo, tamanho, fora_em, ensaiada_em) "
                "VALUES (:q, 'x.db', 1, :q, :q)",
                {"q": relogio.agora()},
            )
    pronto = dict(
        aviso_url="https://ntfy.sh/x",
        email_servidor="smtp.exemplo.com",
        onde="São Paulo, Brasil",
        responsavel="N3W",
        contato="oi@exemplo.com",
        ip_do_visitante="CF-Connecting-IP",
    )
    dito = conferir(**pronto)
    assert dito.endswith("tudo pronto para abrir.") and "atenção" not in dito
    assert "São Paulo, Brasil" in dito
    assert "impedem de usar" in conferir(**pronto, url_publica="http://prumo.exemplo.com")


def test_abrir_e_rapido_o_bastante(site, dois):
    """A primeira visita depois de reiniciar monta o aplicativo: não pode parecer travado."""
    antes = time.monotonic()
    assert site.get(dois[0].link()).status_code == 200
    assert time.monotonic() - antes < 5


def test_as_medidas_juntam_todos_sem_dizer_quem_e_quem(cfg, dois, site):
    chave = mestre.codigo_do_dia(cfg.mestre)
    r = site.get("/medidas", headers={"Authorization": f"Bearer {chave}"})
    assert [x["n"] for x in r.json()["escritorios"]] == [1, 2]
    for casa in dois:
        assert casa.codigo not in r.text
    assert "Silva" not in r.text and "Souza" not in r.text


def test_timbre_e_fonte_nao_passam_entre_escritorios(cfg, dois):
    import docx

    from prumo import minuta

    a, b = dois
    timbre = a.banco.parent / "modelo.docx"
    modelo = docx.Document()
    modelo.sections[0].header.paragraphs[0].text = "Silva Advogados"
    modelo.styles["Normal"].font.name = "Cambria"
    modelo.save(timbre)
    servidor = cfg.model_copy(update={"modelo_peca": timbre})
    for casa, fonte, nome in (
        (a, "Cambria", "Silva Advogados"),
        (b, "Arial", ""),
        (a, "Cambria", "Silva Advogados"),
    ):
        perfil = escritorios.config_de(servidor, casa.codigo)
        doc = docx.Document(minuta.montar("Teste.\n\n- Anexo", perfil.modelo_peca))
        assert doc.styles["Normal"].font.name == fonte
        assert doc.sections[0].header.paragraphs[0].text == nome
        assert doc.paragraphs[-1].style.name == "List Bullet"
