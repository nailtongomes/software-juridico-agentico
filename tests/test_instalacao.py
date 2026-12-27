"""Instalação: um processo só, primeiro convite, conferência, demonstração e página inicial."""

import contextlib
import gzip
import re
import sqlite3
import tomllib
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
from conftest import ANTIGA, envelhecer_banco
from fastapi.testclient import TestClient

from prumo import (
    __version__,
    caderno,
    cli,
    conferencia,
    config,
    copia,
    db,
    documentos,
    pessoas,
    rotinas,
)
from prumo.config import Config
from prumo.erros import Invalido
from prumo.main import criar_app
from prumo.relogio import hoje

RAIZ = Path(__file__).parent.parent
AGORA = datetime(2026, 7, 1, 9, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))


def cfg_de(tmp_path: Path, **extra) -> Config:
    return Config(banco=tmp_path / "prumo.db", url_publica="https://prumo.exemplo", **extra)


# ---------------------------------------------------------------- primeiro convite (R-149)


def test_primeiro_convite_ate_alguem_conectar(tmp_path):
    cfg = cfg_de(tmp_path, primeiro_socio="Ana Conceição")
    db.migrar(cfg.banco)
    um = rotinas.primeiro_convite(cfg)
    dois = rotinas.primeiro_convite(cfg)
    assert um.startswith("https://prumo.exemplo/convite/") and um != dois
    with db.leitura(cfg.banco) as con:
        (ana,) = pessoas.listar(con)  # reiniciar não cria outra pessoa
    with TestClient(criar_app(cfg)) as c:
        assert c.get(httpx.URL(um).path).status_code != 200  # o anterior deixou de valer
        assert c.get(httpx.URL(dois).path).status_code == 200
    pessoas.criar_token(cfg.banco, ana["id"])
    assert rotinas.primeiro_convite(cfg) is None


def test_sem_variavel_nao_cria_ninguem(tmp_path):
    cfg = cfg_de(tmp_path)
    db.migrar(cfg.banco)
    assert rotinas.primeiro_convite(cfg) is None
    with db.leitura(cfg.banco) as con:
        assert pessoas.listar(con) == []


# ---------------------------------------------------------------- cópia de quem ainda não começou


def test_copia_espera_o_escritorio_comecar(tmp_path):
    banco, destino = tmp_path / "prumo.db", tmp_path / "copias"
    db.migrar(banco)
    ditos: list[str] = []
    robo = copia.Robo(banco, destino, "02:00", ditos.append)
    robo.passo(AGORA)
    assert ditos == [] and not destino.exists()

    pessoas.criar_pessoa(banco, "Ana", "socio")
    robo.passo(AGORA)  # logo em seguida, sem esperar uma hora
    assert len(ditos) == 1 and list(destino.glob("prumo-*.db.gz"))


def test_banco_que_esvaziou_ainda_avisa(tmp_path):
    banco, destino = tmp_path / "prumo.db", tmp_path / "copias"
    destino.mkdir()
    (destino / "prumo-2026-01-01.db.gz").write_bytes(b"")
    db.migrar(banco)
    ditos: list[str] = []
    copia.Robo(banco, destino, "02:00", ditos.append).passo(AGORA)
    assert "vazia" in ditos[0]


def test_dois_processos_subindo_juntos(tmp_path, monkeypatch):
    """Quem perdeu a corrida da migração segue; erro de verdade continua aparecendo."""
    banco = tmp_path / "prumo.db"
    versao = db.migrar(banco)
    ultima = db._migracoes()[-1]

    class Atrasada(sqlite3.Connection):
        lidas = 0

        def execute(self, sql, *args):
            if sql == "PRAGMA user_version" and not Atrasada.lidas:
                Atrasada.lidas = 1
                return super().execute("SELECT 0")
            return super().execute(sql, *args)

    monkeypatch.setattr(
        db, "conectar", lambda c: sqlite3.connect(c, isolation_level=None, factory=Atrasada)
    )
    assert db.migrar(banco) == versao
    monkeypatch.setattr(db, "_migracoes", lambda: [ultima, (versao + 1, "SELECT nada FROM x")])
    with pytest.raises(sqlite3.OperationalError):
        db.migrar(banco)


def test_banco_de_versao_de_teste_e_recusado_sem_ser_tocado(tmp_path, monkeypatch, capsys):
    """As 24 migrações da fase de testes viraram uma: banco de antes não abre, e isso é dito."""
    velho, destino = tmp_path / "velho.db", tmp_path / "copias"
    with contextlib.closing(sqlite3.connect(velho)) as con:
        con.executescript(
            "CREATE TABLE pessoa (id); INSERT INTO pessoa VALUES ('a'); PRAGMA user_version = 24"
        )
    antes = velho.read_bytes()[100:]
    with pytest.raises(Invalido, match="versão de teste") as erro:
        db.migrar(velho)
    assert "sem apagar" in erro.value.como_texto() and velho.read_bytes()[100:] == antes
    itens = conferencia.conferir(Config(banco=velho))
    assert "versão de teste" in conferencia.como_texto(itens)
    monkeypatch.setenv("PRUMO_BANCO", str(velho))
    config.config.cache_clear()
    assert cli.main(["equipe"]) == 1 and "prumo exportar" in capsys.readouterr().err

    # voltar uma cópia antiga também para, antes de deixar um banco que não abre
    novo = tmp_path / "prumo.db"
    destino.mkdir()
    (destino / "prumo-2026-01-01.db.gz").write_bytes(gzip.compress(velho.read_bytes()))
    with pytest.raises(Invalido, match="versão de teste"):
        copia.restaurar(novo, destino)
    assert not novo.exists()


# ---------------------------------------------------------------- prumo conferir


def conferir(cfg: Config, prumo=None, cnj=200) -> str:
    def responder(r: httpx.Request) -> httpx.Response:
        return (
            httpx.Response(200, json={"versao": "1"})
            if r.url.path == "/saude"
            else httpx.Response(401)
        )

    itens = conferencia.conferir(
        cfg,
        httpx.MockTransport(prumo or responder),
        httpx.MockTransport(lambda r: httpx.Response(cnj, json={"items": []})),
    )
    return conferencia.como_texto(itens)


def test_conferir_do_vazio_ao_pronto(tmp_path, monkeypatch):
    monkeypatch.setenv("PRUMO_COMANDO", "docker compose exec prumo prumo")
    cfg = cfg_de(tmp_path)
    t = conferir(cfg)
    assert "FALTA    Ninguém cadastrado" in t
    assert "docker compose exec prumo prumo comecar" in t

    ana = pessoas.criar_pessoa(cfg.banco, "Ana", "socio")
    pessoas.criar_token(cfg.banco, ana["id"])
    assert "erro" not in copia.fazer(cfg.banco, cfg.pasta_copias)
    t = conferir(cfg)
    assert "FALTA" not in t and "atenção" not in t, t


def test_conferir_diz_o_que_fazer(tmp_path):
    cfg = cfg_de(tmp_path)

    def fora_do_ar(_):
        raise httpx.ConnectError("x")

    assert "não responde" in conferir(cfg, fora_do_ar)
    assert "não é o Prumo" in conferir(cfg, lambda _: httpx.Response(200))
    assert "computador do escritório lendo todo dia" in conferir(cfg, cnj=403)
    inseguro = cfg.model_copy(update={"url_publica": "http://prumo.exemplo"})
    assert "não usa HTTPS" in conferir(inseguro)
    local = cfg.model_copy(update={"url_publica": "http://localhost:8000"})
    assert "só abre neste computador" in conferir(local)


def test_conferir_disco_sem_gravacao(tmp_path):
    (tmp_path / "x").write_text("")
    cfg = Config(banco=tmp_path / "x" / "prumo.db", url_publica="https://prumo.exemplo")
    assert "Não consigo gravar" in conferir(cfg)


# ---------------------------------------------------------------- demonstração (R-150)


@pytest.fixture
def demo(tmp_path):
    cfg = cfg_de(tmp_path, demo=True)
    db.migrar(cfg.banco)
    pessoas.criar_pessoa(cfg.banco, "Cliente De Verdade", "socio")
    app = criar_app(cfg)
    assert Path(app.state.banco) != cfg.banco
    with TestClient(app) as c:
        yield c
    with db.leitura(cfg.banco) as con:  # o banco configurado sai como entrou
        assert [p["nome"] for p in pessoas.listar(con)] == ["Cliente De Verdade"]
        assert con.execute("SELECT count(*) FROM nota").fetchone()[0] == 0


def test_demo_abre_as_telas_e_liga_a_ia(demo):
    t = demo.get("/").text
    assert "Ana Lima" in t and "Cliente De Verdade" not in t
    assert "não escreva dados de clientes de verdade" in t

    r = demo.post("/demo/nailton/tela")
    assert r.status_code == 200 and "/caixa" in str(r.url) and "Nailton" in r.text
    r = demo.post("/demo/ana/ia")
    assert "https://prumo.exemplo/mcp" in r.text
    codigo = demo.post(f"{r.url.path}/codigo", json={"nivel": "total"}).json()["codigo"]
    assert re.fullmatch(r"\w{5}-\w{5}", codigo)
    assert demo.post("/demo/ninguem/tela").status_code == 404


def test_demo_recusa_arquivos_e_textos_enormes(demo):
    r = demo.post("/enviar/x", files={"arquivo": ("a.pdf", b"%PDF")})
    assert r.status_code == 403 and "arquivos" in r.json()["mensagem"]
    r = demo.post("/enviar/x", files={"arquivo": ("a.pdf", b"x")}, headers={"Accept": "text/html"})
    assert r.headers["content-type"].startswith("text/html")
    assert demo.post("/mcp", content=b"x" * 300_000).status_code == 413
    sem_tamanho = (b"x" * 50_000 for _ in range(9))
    assert demo.post("/demo/ana/tela", content=sem_tamanho).status_code != 500


def test_servir_demo_nao_encosta_no_banco(tmp_path, monkeypatch):
    banco = tmp_path / "nao-existe" / "prumo.db"
    monkeypatch.setenv("PRUMO_DEMO", "1")
    monkeypatch.setenv("PRUMO_PRIMEIRO_SOCIO", "Ana")
    monkeypatch.setenv("PRUMO_BANCO", str(banco))
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: None)
    config.config.cache_clear()
    try:
        assert cli.main(["servir"]) == 0
    finally:
        config.config.cache_clear()
    assert not banco.exists()


# ---------------------------------------------------------------- página inicial e endereço


def test_inicio_sem_demo_nao_mostra_ninguem(tmp_path):
    cfg = cfg_de(tmp_path, escritorio="Lima Advogados")
    db.migrar(cfg.banco)
    pessoas.criar_pessoa(cfg.banco, "Ana Lima", "socio")
    with TestClient(criar_app(cfg)) as c:
        t = c.get("/").text
        assert "Lima Advogados" in t and "Ana Lima" not in t
        assert c.post("/demo/ana/tela").status_code in (404, 405)


def test_endereco_do_render(monkeypatch):
    monkeypatch.delenv("PRUMO_URL_PUBLICA", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://prumo-demo.onrender.com")
    assert Config(_env_file=None).url_publica == "https://prumo-demo.onrender.com"
    monkeypatch.setenv("PRUMO_URL_PUBLICA", "https://prumo.exemplo")
    assert Config(_env_file=None).url_publica == "https://prumo.exemplo"


def test_scripts_do_windows_no_formato_que_ele_le():
    """O PowerShell 5.1 só entende acento com BOM; o Linux não roda script com fim de linha CRLF."""
    ps1 = (RAIZ / "instalar/windows.ps1").read_bytes()
    assert ps1.startswith(b"\xef\xbb\xbf")
    for sh in (RAIZ / "instalar").glob("*.sh"):
        assert b"\r" not in sh.read_bytes(), sh


# ---------------------------------------------------------------- entrada no ar


def test_primeiro_dia_do_zero_ao_pronto(esc, tmp_path, monkeypatch):
    b, copias = esc.banco, tmp_path / "copias"
    cfg = Config(banco=b, url_publica="https://prumo.1-2-3-4.sslip.io")
    falta = {x.texto for x in conferencia.primeiro_dia(cfg) if x.situacao != "ok"}
    assert len(falta) == 8 and "O endereço ainda é o provisório" in falta
    assert "Sem OAB: Ana Lima, Bruno Costa, Carla Dias" in falta
    with pytest.raises(Invalido):  # não há cópia para ensaiar
        copia.ensaiar(b, copias)

    _, _, processo = esc.caso_completo()
    ontem = (hoje() - timedelta(days=1)).isoformat()
    with db.transacao(b) as con:
        con.execute("UPDATE pessoa SET oab = 'RN 1' WHERE papel IN ('socio', 'advogado')")
        con.execute(
            "INSERT INTO diario_fonte (chave, coberta_ate) VALUES ('OAB RN 1', ?)", (ontem,)
        )
    campos_caso = caderno.ler(b, esc.ana, processo["id"])["caso_id"]
    documentos.receber(b, esc.bruno, {"caso": campos_caso}, "João", "RG")
    copia.fazer(b, copias)
    with db.transacao(b) as con:
        con.execute("UPDATE copia SET fora_em = quando")
    r = copia.ensaiar(b, copias)
    assert r["tipos"]["processo"] == 1 and r["tipos"]["documento"] == 1
    assert not (copias / ".voltando.db").exists()
    monkeypatch.setattr(
        conferencia.convites,
        "conectados",
        lambda con: dict.fromkeys(x["id"] for x in con.execute("SELECT id FROM pessoa")),
    )
    monkeypatch.setattr(conferencia.correio, "testar", lambda cfg: "")
    pronto = cfg.model_copy(update={"email_servidor": "smtp.exemplo.com"})
    frase = "Ainda não recebem por e-mail o alarme de prazo do dia: "
    assert any(x.texto.startswith(frase + "Ana Lima") for x in conferencia.primeiro_dia(pronto))
    with db.transacao(b) as con:
        con.execute(
            "INSERT INTO canal (pessoa_id, email, quando, codigo, pedido_em, confirmado_em) "
            "SELECT id, email, 'urgente', id, '2026-01-01', '2026-01-01' FROM pessoa"
        )
    itens = conferencia.primeiro_dia(
        cfg.model_copy(
            update={
                "url_publica": "https://p.adv.br",
                "aviso_url": "https://ntfy.sh/x",
                "email_servidor": "smtp.exemplo.com",
            }
        )
    )
    assert {x.situacao for x in itens} == {"ok"}, conferencia.como_texto(itens)

    # uma cópia estragada não passa por ensaio bom
    guardada = next(copias.glob("prumo-*.db.gz"))
    guardada.write_bytes(guardada.read_bytes()[:-2000])
    with pytest.raises(Invalido, match="não abre"):
        copia.ensaiar(b, copias)


# ---------------------------------------------------------------- versões (D-144)


def test_o_numero_da_versao_e_um_so():
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    assert projeto["project"]["version"] == __version__
    assert f"## {__version__}" in (RAIZ / "docs/versoes.md").read_text(encoding="utf-8")


def test_atualizar_copia_antes_e_sem_copia_nao_muda_nada(tmp_path, monkeypatch):
    """R-300: trocar a imagem é atualizar, e ninguém roda um comando antes."""

    def versao() -> int:
        with db.leitura(banco) as con:
            return con.execute("PRAGMA user_version").fetchone()[0]

    banco, copias = tmp_path / "prumo.db", tmp_path / "copias"

    def envelhecer() -> None:
        with db.transacao(banco) as con:
            envelhecer_banco(con)

    assert copia.atualizar(banco, copias) == db.ultima_versao()
    envelhecer()  # ligado uma vez, e ninguém entrou: não há o que copiar
    assert copia.atualizar(banco, copias) == db.ultima_versao() and not copias.exists()
    pessoas.criar_pessoa(banco, "Ana Silva", "socio", None, None)
    envelhecer()
    (tmp_path / "arquivo").touch()
    with pytest.raises(Invalido, match="cópia de segurança falhou"):
        copia.atualizar(banco, tmp_path / "arquivo")
    assert versao() == ANTIGA
    criar_app(Config(banco=banco, copias=copias, _env_file=None))
    (guardada,) = copias.glob("prumo-*.db.gz")
    assert versao() == db.ultima_versao()
    criar_app(Config(banco=banco, copias=copias, _env_file=None))  # já em dia: não copia outra vez
    assert [guardada] == list(copias.glob("prumo-*.db.gz"))
