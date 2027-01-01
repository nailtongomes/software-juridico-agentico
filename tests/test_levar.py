"""Levar os dados embora, abrir em outro lugar e criar escritório (R-234 a R-237)."""

import csv
import io
import json
import re
import sqlite3
import threading
import tomllib
import zipfile
from pathlib import Path

import pytest
from conftest import Escritorio, soltar_historico
from fastapi.testclient import TestClient

from prumo import (
    agentes,
    caderno,
    conexao,
    config,
    convites,
    db,
    levar,
    pessoas,
    protocolos,
    views,
)
from prumo.config import Config
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.main import criar_app

RAIZ = Path(__file__).parent.parent


@pytest.fixture
def site(esc: Escritorio) -> TestClient:
    return TestClient(criar_app(Config(banco=esc.banco, url_publica="http://127.0.0.1")))


@pytest.fixture(autouse=True)
def ambiente(monkeypatch):
    """`--pasta` escreve no ambiente: cada teste devolve o que achou."""
    for nome in (
        "PRUMO_ESCRITORIO",
        "PRUMO_URL_PUBLICA",
        "PRUMO_BANCO",
        "PRUMO_COPIAS",
        "PRUMO_COMANDO",
    ):
        monkeypatch.setenv(nome, "x")
        monkeypatch.delenv(nome)
    config.config.cache_clear()
    yield
    config.config.cache_clear()


def baixar(esc: Escritorio, site: TestClient, quem=None):
    tela = views.gerar(esc.banco, quem or esc.ana, "equipe")["caminho"]
    return site.post(f"{tela}/levar")


def abrir_zip(conteudo: bytes) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(conteudo))


def test_o_socio_baixa_e_outro_prumo_abre(esc: Escritorio, site: TestClient, tmp_path):
    esc.caso_completo(sigiloso=True)
    r = baixar(esc, site)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert re.search(r'filename="prumo-\d{4}-\d\d-\d\d\.zip"', r.headers["content-disposition"])
    assert not list(esc.banco.parent.glob(".levando-*"))  # nada fica no servidor

    z = abrir_zip(r.content)
    assert {"LEIA-ME.txt", "pacote.json", "prumo.db"} <= set(z.namelist())
    casos = csv.DictReader(
        io.StringIO(z.read("planilhas/caso.csv").decode("utf-8-sig")), delimiter=";"
    )
    assert [x["cliente"] for x in casos] == ["João da Silva"]
    leia = z.read("LEIA-ME.txt").decode("utf-8-sig")
    assert re.search(r"Gerado em \d\d/\d\d/\d{4} por Ana Lima", leia)
    assert "sigilosos" in leia and "particulares" not in leia

    pacote, novo = tmp_path / "p.zip", tmp_path / "outro" / "prumo.db"
    pacote.write_bytes(r.content)
    levar.abrir(novo, pacote)
    assert caderno.buscar(novo, esc.ana, tipo="caso")["itens"]
    assert conexao.onde_estamos(novo, esc.bruno)["eu"]["nome"] == "Bruno Costa"
    with pytest.raises(Invalido, match="Já existe um banco"):
        levar.abrir(novo, pacote)


def test_so_socio(esc: Escritorio, tmp_path):
    for quem in (esc.bruno, esc.dora, esc.eva, esc.caio, esc.robo):
        with pytest.raises(SemPermissao):
            levar.pacote(esc.banco, tmp_path / "x.zip", quem)
    assert not list(tmp_path.glob("*.zip"))


def test_todo_socio_fica_sabendo(esc: Escritorio, site: TestClient):
    baixar(esc, site)
    [aviso] = [a for a in conexao.onde_estamos(esc.banco, esc.ana)["alertas"] if "baixou" in a]
    assert aviso.startswith("Ana Lima baixou todos os dados") and "tela Equipe" in aviso
    assert not any("baixou" in a for a in conexao.onde_estamos(esc.banco, esc.bruno)["alertas"])
    with db.transacao(esc.banco) as con:
        soltar_historico(con)
        con.execute(
            "UPDATE evento SET quando = '2020-01-01T10:00:00+00:00' WHERE acao = ?", (levar.LEVOU,)
        )
    assert not any("baixou" in a for a in conexao.onde_estamos(esc.banco, esc.ana)["alertas"])


def test_chaves_nao_viajam(esc: Escritorio, site: TestClient, tmp_path):
    token = pessoas.criar_token(esc.banco, esc.bruno.pessoa_id)
    convite = convites.convidar(esc.banco, esc.ana, esc.carla.pessoa_id)["url"]
    agente = agentes.ligar(esc.banco, esc.ana, esc.robo.pessoa_id, ["dados"])["url"]
    porta = protocolos.ligar(esc.banco, esc.ana, "Robô do tribunal")["token"]
    with db.transacao(esc.banco) as con:
        con.execute(
            "INSERT INTO canal (pessoa_id, email, codigo, pedido_em) VALUES (?, 'a@x.br', ?, '')",
            (esc.ana.pessoa_id, convites.sha(token + "x")),
        )
    pacote = baixar(esc, site).content
    z = abrir_zip(pacote)
    tudo = b"".join(z.read(n) for n in z.namelist())
    for segredo in (token, porta, convite.rsplit("/", 1)[1], agente.rsplit("/", 1)[1]):
        assert segredo.encode() not in tudo
        assert convites.sha(segredo).encode() not in tudo
        assert segredo[:8].encode() not in tudo.replace(b"prumo_", b"")
    assert convites.sha(token + "x").encode() not in tudo
    assert pessoas.autenticar(esc.banco, token, "api")  # no lugar em uso, tudo segue valendo
    assert protocolos.equipe_ve(esc.banco)


def test_tabela_nova_com_chave_precisa_entrar_na_lista(esc: Escritorio):
    with db.leitura(esc.banco) as con:
        tabelas = [
            x["name"] for x in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
        ]
        # Identificadores dos atos, sem poder de acesso. Outros campos continuam sob teste.
        codigos_de_publicacao = {("publicacao_externa", "codigo"), ("origem_djen", "codigo")}
        com_chave = {
            t
            for t in tabelas
            for c in con.execute(f'PRAGMA table_info("{t}")')
            if (t, c["name"]) not in codigos_de_publicacao
            and re.search(r"hash|token|senha|segredo|^codigo$", c["name"])
        }
    assert com_chave <= {
        *levar.CHAVES,
        *levar.DO_SERVIDOR,
        "extensao",
        "canal",
    }


def test_nota_particular_do_colega_fica_e_o_pacote_avisa(esc: Escritorio, site, tmp_path):
    segredo = "Conversa delicada sobre minha saúde"
    minha = caderno.registrar(
        esc.banco,
        esc.ana,
        "nota",
        {"titulo": "Lembrete da Ana"},
        corpo_md="só meu",
        visibilidade="privado",
    )
    dele = caderno.registrar(
        esc.banco, esc.bruno, "nota", {"titulo": segredo}, corpo_md=segredo, visibilidade="privado"
    )
    aberta = caderno.registrar(
        esc.banco, esc.bruno, "nota", {"titulo": "Aberta"}, corpo_md="para todos"
    )
    caderno.vincular(esc.banco, esc.bruno, dele["id"], aberta["id"])
    z = abrir_zip(baixar(esc, site).content)
    assert all(segredo.encode() not in z.read(n) for n in z.namelist())
    assert "1 de Bruno Costa" in z.read("LEIA-ME.txt").decode("utf-8-sig")
    assert {x["id"] for x in json.loads(z.read("json/nota.json"))} == {minha["id"], aberta["id"]}
    z.extract("prumo.db", tmp_path / "fora")
    assert caderno.ler(tmp_path / "fora" / "prumo.db", esc.ana, minha["id"])["corpo_md"] == "só meu"
    # no lugar em uso, continua com quem escreveu
    assert caderno.ler(esc.banco, esc.bruno, dele["id"])["corpo_md"] == segredo

    # quem cuida do servidor leva tudo
    r = levar.pacote(esc.banco, tmp_path / "tudo.zip")
    assert r["particulares_de_fora"] == {}
    assert segredo in zipfile.ZipFile(tmp_path / "tudo.zip").read("json/nota.json").decode()


def test_integro_com_gente_escrevendo(esc: Escritorio, tmp_path):
    parar, erros = threading.Event(), []

    def escrever() -> None:
        i = 0
        while not parar.is_set():
            i += 1
            try:
                caderno.registrar(
                    esc.banco, esc.bruno, "nota", {"titulo": f"Nota {i}"}, corpo_md="x" * 2_000
                )
            except Exception as erro:
                erros.append(erro)

    fio = threading.Thread(target=escrever)
    fio.start()
    try:
        for i in range(4):
            levar.pacote(esc.banco, tmp_path / f"{i}.zip", esc.ana)
    finally:
        parar.set()
        fio.join()
    assert not erros
    quantas = []
    for i in range(4):
        pasta = tmp_path / str(i)
        z = zipfile.ZipFile(tmp_path / f"{i}.zip")
        z.extract("prumo.db", pasta)
        con = sqlite3.connect(pasta / "prumo.db")
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        no_banco = con.execute("SELECT count(*) FROM nota WHERE tipo = 'nota'").fetchone()[0]
        con.close()
        # planilha, JSON e banco contam a mesma história
        no_json = len(json.loads(z.read("json/nota.json"))) if no_banco else 0
        assert no_banco == no_json == json.loads(z.read("pacote.json"))["contas"].get("nota", 0)
        quantas.append(no_banco)
    assert quantas[-1] > quantas[0]


def test_um_por_vez_e_sem_sobras(esc: Escritorio, tmp_path, monkeypatch):
    with levar._um_por_vez, pytest.raises(Conflito):
        levar.pacote(esc.banco, tmp_path / "x.zip", esc.ana)

    def quebrar(*_a):
        raise OSError("disco cheio")

    monkeypatch.setattr(levar, "_montar", quebrar)
    with pytest.raises(Invalido, match="disco cheio"):
        levar.baixar(esc.banco, esc.ana, "x")
    assert not list(esc.banco.parent.glob(".levando-*"))
    assert not any("baixou" in a for a in conexao.onde_estamos(esc.banco, esc.ana)["alertas"])


@pytest.mark.parametrize("defeito", ["nada", "outro zip", "cortado", "versão nova"])
def test_pacote_ruim_nao_deixa_banco(esc: Escritorio, tmp_path, defeito: str):
    pacote, novo = tmp_path / "p.zip", tmp_path / "novo" / "prumo.db"
    if defeito == "outro zip":
        with zipfile.ZipFile(pacote, "w") as z:
            z.writestr("a.txt", "a")
    elif defeito != "nada":
        levar.pacote(esc.banco, pacote, esc.ana)
        if defeito == "cortado":
            pacote.write_bytes(pacote.read_bytes()[:-3_000])
        else:
            zipfile.ZipFile(pacote).extract("prumo.db", tmp_path / "v")
            con = sqlite3.connect(tmp_path / "v" / "prumo.db")
            con.execute("PRAGMA user_version = 9999")
            con.close()
            with zipfile.ZipFile(pacote, "w") as z:
                z.writestr("pacote.json", json.dumps({"formato": levar.FORMATO}))
                z.write(tmp_path / "v" / "prumo.db", "prumo.db")
    with pytest.raises(Invalido):
        levar.abrir(novo, pacote)
    assert not novo.exists() and not list(novo.parent.glob(".abrindo*"))


# ---------------------------------------------------------------- só o que se usa


def test_toda_dependencia_tem_uso():
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text())["project"]
    codigo = "\n".join(x.read_text() for x in (RAIZ / "src").rglob("*.py"))
    modulo = {"google-re2": "re2", "python-docx": "docx"}
    por_dentro = {"defusedxml", "python-multipart", "tzdata"}  # o porquê está no pyproject
    for x in projeto["dependencies"]:
        nome = re.match(r"[\w-]+", x)[0]
        if nome not in por_dentro:
            m = modulo.get(nome, nome.replace("-", "_"))
            assert re.search(rf"^\s*(import|from) {m}\b", codigo, re.M), nome
