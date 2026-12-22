"""Semana 9: protocolo por extensão, calendário, cópias, painel e um dia inteiro de escritório."""

import csv
import gzip
import importlib.util
import io
import json
import os
import sqlite3
import sys
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir, texto
from test_trabalho import NUMERO, arq, prazo_de, situacao

from pauta import (
    caderno,
    calendario,
    chegou,
    cli,
    conexao,
    copia,
    db,
    documentos,
    painel,
    protocolos,
    trabalho,
    views,
)
from pauta.config import Config
from pauta.erros import Conflito, Invalido, NaoAutenticado, SemPermissao
from pauta.main import criar_app
from pauta.relogio import hoje

PORTA = "/v1/portas/executor_tribunal"


@pytest.fixture
def guarda(esc: Escritorio) -> documentos.GuardaLocal:
    return documentos.GuardaLocal(Config(banco=esc.banco).pasta_arquivos)


@pytest.fixture
def web(esc: Escritorio):
    with TestClient(criar_app(Config(banco=esc.banco, escritorio="Teste"))) as c:
        yield c


def pdf(texto: str) -> bytes:
    """Um PDF de uma linha, que o leitor de verdade consegue ler."""
    pagina = f"BT /F1 12 Tf 40 700 Td ({texto}) Tj ET".encode("latin-1")
    objetos = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(pagina), pagina),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    saida, onde = b"%PDF-1.4\n", []
    for i, o in enumerate(objetos, 1):
        onde.append(len(saida))
        saida += b"%d 0 obj%s\nendobj\n" % (i, o)
    xref = len(saida)
    saida += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % x for x in onde)
    return saida + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % xref


def peca(nome="contestacao.pdf", texto="Peca") -> documentos.Arquivo:
    return documentos.Arquivo(nome, io.BytesIO(pdf(texto)))


def com_oab(esc: Escritorio, *quem) -> None:
    with db.transacao(esc.banco) as con:
        for i, p in enumerate(quem):
            con.execute("UPDATE pessoa SET oab = ? WHERE id = ?", (f"RN {100 + i}", p.pessoa_id))


@pytest.fixture
def pronto(esc: Escritorio, guarda):
    """Executor ligado e um prazo do Bruno com a peça em PDF."""
    com_oab(esc, esc.bruno, esc.ana)
    token = protocolos.ligar(esc.banco, esc.ana, "Robô do Tribunal")["token"]
    caso, prazo = prazo_de(esc, dias=5)
    trabalho.conferir(esc.banco, esc.bruno, prazo["id"], True)
    trabalho.entregar(esc.banco, esc.bruno, guarda, prazo["id"], arquivo=peca())
    return caso, prazo, {"Authorization": f"Bearer {token}"}


def pedir(esc, guarda, prazo, quem=None, **kw):
    return protocolos.pedir(
        esc.banco, quem or esc.bruno, guarda, prazo["id"], **{"confirmar": True, **kw}
    )


def comprovar(web, chave, pedido, conteudo: bytes, nome="recibo.pdf", quando=None):
    return web.post(
        f"{PORTA}/pedidos/{pedido}/comprovante",
        headers=chave,
        files={"arquivo": (nome, conteudo)},
        data={"protocolado_em": quando or datetime.now().astimezone().isoformat(), "numero": "77"},
    )


def motivos(esc, quem) -> set[str]:
    return {n["motivo"] for n in conexao.onde_estamos(esc.banco, quem)["novidades"]}


# ---------------------------------------------------------------- porta de protocolo


def test_protocolo_de_ponta_a_ponta(esc: Escritorio, guarda, web, pronto):
    _, prazo, chave = pronto
    antes = protocolos.pedir(esc.banco, esc.bruno, guarda, prazo["id"])
    assert antes["processo"] == NUMERO and "OAB RN 100" in antes["assina"]
    assert web.post(f"{PORTA}/reservar", headers=chave).status_code == 204  # só mostrou
    pedir(esc, guarda, prazo)
    with pytest.raises(Conflito, match="Já há um pedido"):
        pedir(esc, guarda, prazo)

    p = web.post(f"{PORTA}/reservar", headers=chave).json()
    assert p["processo"]["numero"] == NUMERO and p["assina"]["oab"] == "RN 100"
    assert web.post(f"{PORTA}/reservar", headers=chave).status_code == 204  # é de um só
    assert [x["id"] for x in web.get(f"{PORTA}/em-andamento", headers=chave).json()] == [p["id"]]
    a = p["arquivos"][0]
    baixado = web.get(f"{PORTA}/pedidos/{p['id']}/arquivos/{a['id']}", headers=chave).content
    assert baixado.startswith(b"%PDF-") and len(baixado) == a["tamanho"]
    with pytest.raises(Conflito, match="já começou"):
        protocolos.resolver(esc.banco, esc.bruno, prazo["id"])

    recibo = pdf(f"Protocolo do processo {NUMERO}")
    r = comprovar(web, chave, p["id"], recibo)
    assert r.json()["situacao"] == "protocolado", r.text
    assert situacao(esc, prazo["id"]) == "cumprido"
    assert comprovar(web, chave, p["id"], recibo).json() == {"situacao": "protocolado"}  # repetir
    ficha = trabalho.ficha(esc.banco, esc.bruno, prazo["id"])
    assert [e["papel"] for e in ficha["entregas"]] == ["comprovante", "entrega"]
    assert "protocolado" in motivos(esc, esc.bruno) and "protocolado" in motivos(esc, esc.dora)
    with db.leitura(esc.banco) as con:
        vias = {x["via"] for x in con.execute("SELECT via FROM evento WHERE acao = 'cumpriu'")}
    assert vias == {"extensao"}


@pytest.mark.parametrize(
    ("conteudo", "diz"),
    [
        (pdf("Protocolo do processo 0809999-11.2025.8.20.0001"), "não traz o número"),
        (b"\x89PNG lixo", "não consegui ler"),
    ],
)
def test_comprovante_duvidoso_nao_encerra(esc: Escritorio, guarda, web, pronto, conteudo, diz):
    _, prazo, chave = pronto
    pedir(esc, guarda, prazo)
    p = web.post(f"{PORTA}/reservar", headers=chave).json()
    r = comprovar(web, chave, p["id"], conteudo, "recibo.pdf" if b"PDF" in conteudo else "r.png")
    assert r.json()["situacao"] == "conferir" and diz in r.json()["motivo"]
    assert situacao(esc, prazo["id"]) != "cumprido"
    assert any("tribunal" in a for a in conexao.onde_estamos(esc.banco, esc.dora)["alertas"])
    # a pessoa olha o arquivo guardado, confere e encerra à mão
    assert len(trabalho.ficha(esc.banco, esc.bruno, prazo["id"])["entregas"]) == 2
    trabalho.entregar(esc.banco, esc.bruno, guarda, prazo["id"], comprovante=True, arquivo=arq())
    assert situacao(esc, prazo["id"]) == "cumprido"
    assert not any("protocolo" in a for a in conexao.onde_estamos(esc.banco, esc.dora)["alertas"])


def test_falha_e_duvida_nunca_repetem_sozinhas(esc: Escritorio, guarda, web, pronto):
    _, prazo, chave = pronto
    pedir(esc, guarda, prazo)
    p = web.post(f"{PORTA}/reservar", headers=chave).json()
    url = f"{PORTA}/pedidos/{p['id']}/falha"
    web.post(url, headers=chave, json={"motivo": "O site caiu no envio.", "nao_saiu": False})
    assert web.post(f"{PORTA}/reservar", headers=chave).status_code == 204
    with pytest.raises(Conflito, match="Confira no site"):
        pedir(esc, guarda, prazo)
    protocolos.resolver(esc.banco, esc.bruno, prazo["id"])  # conferiu: não saiu
    pedir(esc, guarda, prazo)
    p = web.post(f"{PORTA}/reservar", headers=chave).json()
    url = f"{PORTA}/pedidos/{p['id']}/falha"
    web.post(url, headers=chave, json={"motivo": "Certificado vencido.", "nao_saiu": True})
    assert "protocolo_falhou" in motivos(esc, esc.bruno)
    assert situacao(esc, prazo["id"]) != "cumprido"


def test_o_que_mudou_na_fila_nao_sai(esc: Escritorio, guarda, web, pronto):
    _, prazo, chave = pronto
    pedir(esc, guarda, prazo)  # e a peça ganha outra versão
    trabalho.entregar(esc.banco, esc.bruno, guarda, prazo["id"], arquivo=peca(texto="Nova"))
    assert web.post(f"{PORTA}/reservar", headers=chave).status_code == 204
    assert "protocolo_falhou" in motivos(esc, esc.bruno)
    pedir(esc, guarda, prazo)  # e a pessoa protocola à mão antes
    trabalho.entregar(esc.banco, esc.bruno, guarda, prazo["id"], comprovante=True, arquivo=arq())
    assert web.post(f"{PORTA}/reservar", headers=chave).status_code == 204


def test_protocolou_a_mao_durante_o_automatico(esc: Escritorio, guarda, web, pronto):
    _, prazo, chave = pronto
    pedir(esc, guarda, prazo)
    p = web.post(f"{PORTA}/reservar", headers=chave).json()
    r = trabalho.entregar(
        esc.banco, esc.bruno, guarda, prazo["id"], comprovante=True, arquivo=arq()
    )
    assert "duas vezes" in r["alertas"][0]
    r = comprovar(web, chave, p["id"], pdf(f"Processo {NUMERO}")).json()
    assert r["situacao"] == "conferir" and "já está encerrado" in r["motivo"]


def test_quem_pode_mandar_e_o_que(esc: Escritorio, guarda, pronto):
    _, prazo, _ = pronto
    for quem in (esc.robo, esc.caio, esc.dora, esc.eva, esc.carla):
        with pytest.raises(SemPermissao):
            pedir(esc, guarda, prazo, quem)
    trabalho.entregar(esc.banco, esc.bruno, guarda, prazo["id"], texto="# Peça")
    with pytest.raises(Invalido, match="não é PDF"):
        pedir(esc, guarda, prazo)
    trabalho.entregar(esc.banco, esc.carla, guarda, prazo["id"], arquivo=peca())
    with pytest.raises(Invalido, match="não foi aprovada"):
        pedir(esc, guarda, prazo)


def test_chave_da_porta_so_abre_a_porta(esc: Escritorio, web, guarda, pronto):
    _, prazo, chave = pronto
    assert web.get("/v1/notas", headers=chave).status_code in (401, 404)
    assert web.get("/v1/onde-estamos", headers=chave).status_code in (401, 404)
    bruno = {"Authorization": f"Bearer {esc.tokens['bruno']}"}
    assert web.post(f"{PORTA}/reservar", headers=bruno).status_code == 401
    assert web.post(f"{PORTA}/reservar").status_code == 401
    pedir(esc, guarda, prazo)
    with pytest.raises(SemPermissao):
        protocolos.desligar(esc.banco, esc.bruno)
    protocolos.desligar(esc.banco, esc.ana)
    assert web.post(f"{PORTA}/reservar", headers=chave).status_code == 401
    with pytest.raises(NaoAutenticado):
        protocolos.autenticar(esc.banco, chave["Authorization"][7:])
    with db.leitura(esc.banco) as con:
        assert protocolos.situacao(con, prazo["id"])["situacao"] == "cancelado"


def test_protocolo_parado_alerta(esc: Escritorio, guarda, pronto):
    _, prazo, _ = pronto
    pedir(esc, guarda, prazo)
    assert not any(
        "ainda não saiu" in a for a in conexao.onde_estamos(esc.banco, esc.bruno)["alertas"]
    )
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE protocolo SET mudou_em = '2026-01-01T00:00:00+00:00'")
    for quem in (esc.bruno, esc.dora, esc.ana):
        assert any("à mão" in a for a in conexao.onde_estamos(esc.banco, quem)["alertas"])
    assert not any("ainda não" in a for a in conexao.onde_estamos(esc.banco, esc.carla)["alertas"])


def test_noite_em_brasilia_nao_vira_amanha(esc: Escritorio, guarda, web, pronto):
    _, prazo, chave = pronto
    pedir(esc, guarda, prazo)
    p = web.post(f"{PORTA}/reservar", headers=chave).json()
    ontem = datetime.combine(hoje() - timedelta(days=1), datetime.min.time(), ZoneInfo("UTC"))
    quando = (ontem + timedelta(hours=26)).isoformat()  # 02h UTC de hoje: ontem, 23h, aqui
    assert comprovar(web, chave, p["id"], pdf(NUMERO), quando=quando).status_code == 200
    e = trabalho.ficha(esc.banco, esc.bruno, prazo["id"])["entregas"][0]
    assert e["protocolado_em"] == (hoje() - timedelta(days=1)).isoformat()


async def test_ferramenta_so_existe_com_executor(esc: Escritorio, guarda, pronto):
    _, prazo, _ = pronto
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:
            assert "protocolar" in {f.name for f in await bruno.list_tools()}
            r = await bruno.call_tool("protocolar", {"id": prazo["id"]})
            assert r.structured_content["confirmado"] is False
        async with Client(url, auth=esc.tokens["dora"]) as dora:
            assert "protocolar" not in {f.name for f in await dora.list_tools()}


def test_tela_mostra_e_envia_o_protocolo(esc: Escritorio, guarda, web, pronto):
    _, prazo, _ = pronto
    v = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"].removesuffix("/caixa")
    t = f"{v}/trabalho/{prazo['id']}"
    assert "Mandar protocolar por Robô do Tribunal" in web.get(t).text
    assert web.post(f"{t}/protocolar", json={}).json()["processo"] == NUMERO
    web.post(f"{t}/protocolar", json={"confirmar": True})
    assert "Na fila para protocolar" in web.get(t).text
    assert (
        "Nada foi enviado"
        in web.post(f"{t}/protocolar", json={"desistir": True}).json()["mensagem"]
    )
    e = views.gerar(esc.banco, esc.ana, "equipe")["caminho"]
    assert "Robô do Tribunal" in web.get(e).text
    web.post(f"{e}/executor", json={"desligar": True})
    assert "porta_" in web.post(f"{e}/executor", json={"nome": "Outro"}).json()["token"]


def test_executor_de_exemplo(esc: Escritorio, guarda, web, pronto):
    """O contrato em docs/portas/executor_tribunal.md, pelo exemplo que os outros copiam."""
    raiz = Path(__file__).parent.parent
    spec = importlib.util.spec_from_file_location("ex", raiz / "exemplos" / "executor_tribunal.py")
    ex = importlib.util.module_from_spec(spec)
    sys.modules["ex"] = ex  # o dataclass procura o módulo dele
    spec.loader.exec_module(ex)
    _, prazo, chave = pronto
    web.headers.update(chave)
    web.base_url = web.base_url.join(f"{PORTA}/")

    def cai(pedido, arquivos):
        raise RuntimeError

    def funciona(pedido, arquivos):
        assert arquivos[0][1].startswith(b"%PDF-")
        agora = datetime.now().astimezone().isoformat()
        return ex.Recibo(pdf(f"Recibo {pedido['processo']['numero']}"), "recibo.pdf", agora, "9")

    assert ex.passo(web, funciona) is None
    pedir(esc, guarda, prazo)
    assert ex.passo(web, ex.protocolar) == "falhou"
    pedir(esc, guarda, prazo)
    assert ex.passo(web, cai) == "conferir"
    protocolos.resolver(esc.banco, esc.bruno, prazo["id"])
    pedir(esc, guarda, prazo)
    assert ex.passo(web, funciona) == "protocolado"
    assert situacao(esc, prazo["id"]) == "cumprido"


# ---------------------------------------------------------------- calendário


def test_calendario(esc: Escritorio, web, monkeypatch):
    caso, prazo = prazo_de(esc, dias=6)
    _, secreto, _ = esc.caso_completo(sigiloso=True)
    amanha = (hoje() + timedelta(days=1)).isoformat()
    base = {"quando": f"{amanha}T09:30", "duracao_min": 30, "dono": esc.bruno.pessoa_id}
    c = caderno.registrar(
        esc.banco, esc.bruno, "compromisso",
        {"o_que": "Reunião; João, " + "ação " * 30, "local": "Sala 2", "caso": caso["id"], **base},
    )  # fmt: skip
    caderno.registrar(
        esc.banco, esc.bruno, "compromisso",
        {"o_que": "Oitiva da Fulana", "tipo": "audiencia", "caso": secreto["id"], **base},
    )  # fmt: skip
    caderno.registrar(
        esc.banco,
        esc.carla,
        "compromisso",
        {**base, "o_que": "Da Carla", "dono": esc.carla.pessoa_id},
    )
    link = calendario.criar(esc.banco, esc.bruno)["caminho"]
    r = web.get(f"{link}/agenda.ics")
    assert r.headers["content-type"].startswith("text/calendar")
    linhas = r.content.split(b"\r\n")
    assert all(len(x) <= 75 for x in linhas) and b"\n" not in b"".join(linhas)
    ics = r.text.replace("\r\n ", "")
    inicio = datetime.fromisoformat(f"{amanha}T09:30").replace(tzinfo=ZoneInfo("America/Sao_Paulo"))
    assert f"DTSTART:{inicio.astimezone(ZoneInfo('UTC')):%Y%m%dT%H%M%SZ}" in ics
    assert "Reunião\\; João\\, ação" in ics and f"UID:{c['id']}@pauta" in ics
    assert "Audiência (sigiloso)" in ics and "Fulana" not in ics and "Da Carla" not in ics
    fatal = (hoje() + timedelta(days=6)).strftime("%Y%m%d")
    assert f"DTSTART;VALUE=DATE:{fatal}" in ics and "PRAZO FATAL: Contestação (data a conf" in ics
    assert ics.count("BEGIN:VEVENT") == ics.count("END:VEVENT")

    pagina = web.get(link).text
    assert "webcal://" in pagina and "calendar.google.com" in pagina
    novo = web.post(f"{link}/trocar").json()["ir"]
    assert web.get(f"{link}/agenda.ics").status_code == 404  # o que vazou parou
    assert web.get(f"{novo}/agenda.ics").status_code == 200
    assert web.post(f"{novo}/trabalho").status_code in (404, 405)
    with pytest.raises(SemPermissao):
        calendario.criar(esc.banco, esc.robo)


# ---------------------------------------------------------------- cópias


@pytest.fixture
def com_arquivo(esc: Escritorio, guarda):
    _, prazo = prazo_de(esc)
    trabalho.entregar(esc.banco, esc.bruno, guarda, prazo["id"], arquivo=peca())
    return prazo


def test_copia_volta_inteira(esc: Escritorio, tmp_path, com_arquivo):
    arquivos, destino = esc.banco.parent / "arquivos", tmp_path / "copias"
    r = copia.fazer(esc.banco, arquivos, destino)
    assert "erro" not in r and r["novos"] == 1
    assert copia.fazer(esc.banco, arquivos, destino)["novos"] == 0  # só o que falta
    assert not [x for x in destino.rglob("*") if x.name.startswith(".")]

    outro = tmp_path / "outro"
    v = copia.restaurar(outro / "pauta.db", outro / "arquivos", destino)
    assert v["arquivos"] == 1 and v["faltam"] == 0
    assert caderno.ler(outro / "pauta.db", esc.ana, com_arquivo["id"])["campos"]
    doc = trabalho.ficha(outro / "pauta.db", esc.bruno, com_arquivo["id"])["entregas"][0]
    g = documentos.GuardaLocal(outro / "arquivos")
    caminho, _ = trabalho.caminho_do_arquivo(outro / "pauta.db", esc.bruno, g, doc["id"])
    assert caminho.read_bytes().startswith(b"%PDF-")
    with pytest.raises(Invalido, match="Já existe um banco"):
        copia.restaurar(esc.banco, arquivos, destino)


def test_copia_estragada_nao_passa(esc: Escritorio, tmp_path, com_arquivo):
    arquivos, destino = esc.banco.parent / "arquivos", tmp_path / "copias"
    gz = destino / copia.fazer(esc.banco, arquivos, destino)["arquivo"]
    gz.write_bytes(gz.read_bytes()[:-2000])
    with pytest.raises(Invalido, match="não abre"):
        copia.restaurar(tmp_path / "x" / "pauta.db", tmp_path / "x" / "arquivos", destino)
    assert not (tmp_path / "x" / "pauta.db").exists()
    next(x for x in arquivos.rglob("*") if x.is_file()).unlink()
    for x in (destino / "arquivos").rglob("*"):
        if x.is_file():
            x.unlink()
    assert "sumiram" in copia.fazer(esc.banco, arquivos, destino)["erro"]


def test_poda_guarda_dias_semanas_e_meses(tmp_path):
    inicio = hoje() - timedelta(days=500)
    for i in range(501):
        (tmp_path / f"pauta-{(inicio + timedelta(days=i)).isoformat()}.db.gz").touch()
    (tmp_path / "pauta-importante.txt").touch()
    copia._podar(tmp_path)
    ficaram = sorted(x.name for x in tmp_path.iterdir())
    assert "pauta-importante.txt" in ficaram and 25 <= len(ficaram) <= 36
    for i in range(14):
        assert f"pauta-{(hoje() - timedelta(days=i)).isoformat()}.db.gz" in ficaram
    copia._podar(tmp_path)
    assert sorted(x.name for x in tmp_path.iterdir()) == ficaram


def test_copia_atrasada_alerta_e_o_robo_faz(esc: Escritorio, tmp_path, com_arquivo):
    alertas = lambda quem: " ".join(conexao.onde_estamos(esc.banco, quem)["alertas"])  # noqa: E731
    assert "Cópia de segurança" not in alertas(esc.ana)  # escritório novo: ainda vem
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE evento SET quando = '2026-01-01T00:00:00+00:00' WHERE id = 1")
    assert "nenhuma vez" in alertas(esc.ana) and "nenhuma vez" in alertas(esc.dora)
    assert "Cópia de segurança" not in alertas(esc.bruno)
    destino, ditos = tmp_path / "copias", []
    robo = copia.Robo(esc.banco, esc.banco.parent / "arquivos", destino, "02:00", ditos.append)
    meia_noite = datetime.now(ZoneInfo("America/Sao_Paulo")).replace(hour=0, minute=30)
    robo.passo(meia_noite)  # a primeira não espera a hora
    robo.passo(meia_noite + timedelta(hours=3))  # e uma por dia basta
    assert len(ditos) == 1 and "Cópia de segurança" not in alertas(esc.ana)
    fora = lambda: " ".join(painel.ver(esc.banco, esc.ana)["alertas"])  # noqa: E731
    assert "só neste servidor" in fora()
    (destino / copia.MARCA_FORA).touch()
    robo.passo(meia_noite + timedelta(hours=4))
    assert "só neste servidor" not in fora()
    # a marca parou de andar há dias: o envio quebrou
    velho = time.time() - 5 * 86400
    os.utime(destino / copia.MARCA_FORA, (velho, velho))
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE copia SET fora_em = NULL")
    robo.passo(meia_noite + timedelta(hours=5))
    assert "só neste servidor" in fora()


def test_exportar_leva_tudo(esc: Escritorio, tmp_path, com_arquivo):
    caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "=HYPERLINK(1)"})
    destino = tmp_path / "tudo.zip"
    assert cli.main(["--banco", str(esc.banco), "exportar", "--para", str(destino)]) == 0
    with zipfile.ZipFile(destino) as z:
        nomes = z.namelist()
        assert {"equipe.json", "json/prazo.json", "planilhas/cliente.csv"} <= set(nomes)
        assert any(n.startswith("arquivos/") for n in nomes)
        linhas = list(
            csv.reader(
                io.StringIO(z.read("planilhas/cliente.csv").decode("utf-8-sig")), delimiter=";"
            )
        )
        assert any("'=HYPERLINK(1)" in x for x in linhas) and not any(
            "=HYPERLINK(1)" in x for x in linhas
        )
        assert "Bruno Costa" in z.read("planilhas/prazo.csv").decode()
        with db.leitura(esc.banco) as con:
            total = con.execute("SELECT count(*) AS n FROM nota").fetchone()["n"]
        notas = [x for n in nomes if n.startswith("json/") for x in json.loads(z.read(n))]
        assert sum("campos" in x for x in notas) == total
        assert "token" not in " ".join(nomes)
    assert cli.main(["--banco", str(esc.banco), "exportar", "--para", str(destino)]) == 1


def test_copiar_e_restaurar_pela_linha_de_comando(esc: Escritorio, tmp_path, monkeypatch, capsys):
    from pauta import config

    monkeypatch.setenv("PAUTA_BANCO", str(esc.banco))
    monkeypatch.setenv("PAUTA_COPIAS", str(tmp_path / "copias"))
    monkeypatch.setenv("PAUTA_ARQUIVOS", str(tmp_path / "arq"))
    config.config.cache_clear()
    try:
        assert cli.main(["copiar"]) == 0
        assert cli.main(["restaurar"]) == 1  # não passa por cima
        assert cli.main(["--banco", str(tmp_path / "novo.db"), "restaurar"]) == 0
    finally:
        config.config.cache_clear()
    assert "Já existe um banco" in capsys.readouterr().err
    gz = next((tmp_path / "copias").glob("*.gz"))
    (tmp_path / "aberto.db").write_bytes(gzip.decompress(gz.read_bytes()))
    con = sqlite3.connect(tmp_path / "aberto.db")
    assert con.execute("SELECT count(*) FROM pessoa").fetchone()[0] == 7


# ---------------------------------------------------------------- painel


def test_painel(esc: Escritorio, web, guarda):
    _, prazo = prazo_de(esc, dias=1)
    painel_de = lambda quem=esc.ana: painel.ver(esc.banco, quem)  # noqa: E731
    g = {x["titulo"]: x["itens"] for x in painel_de()["atencao"]}
    item = g["Vence em até 3 dias úteis"][0]
    assert (
        item["quem"] == "Bruno Costa" and item["falta"] == "data sem conferência; sem peça pronta"
    )
    trabalho.conferir(esc.banco, esc.bruno, prazo["id"], True)
    trabalho.entregar(esc.banco, esc.bruno, guarda, prazo["id"], arquivo=peca())
    g = {x["titulo"]: x["itens"] for x in painel_de()["atencao"]}
    assert g["Vence em até 3 dias úteis"][0]["falta"] == "falta protocolar"
    bruno = next(p for p in painel_de()["carga"] if p["nome"] == "Bruno Costa")
    assert bruno["prazos"] == 1
    trabalho.entregar(esc.banco, esc.bruno, guarda, prazo["id"], comprovante=True, arquivo=arq())
    n = {x["nome"]: x for x in painel_de(esc.dora)["semana"]}
    assert n["Prazos cumpridos"]["valor"] == "1" and "1 antes" in n["Prazos cumpridos"]["nota"]
    assert not painel_de()["atencao"]
    with pytest.raises(SemPermissao):
        painel_de(esc.bruno)
    v = views.gerar(esc.banco, esc.ana, "caixa")["caminho"].removesuffix("/caixa")
    assert "Nada parado agora" in web.get(f"{v}/painel").text and "Painel" in web.get(v).text
    v = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"].removesuffix("/caixa")
    assert web.get(f"{v}/painel").status_code == 403 and "/painel" not in web.get(v).text


def test_painel_mostra_publicacao_esquecida(esc: Escritorio):
    esc.caso_completo()
    pub = chegou.registrar_publicacao(
        esc.banco, esc.dora, {"data": hoje().isoformat(), "teor": f"{NUMERO} Intime-se."}
    )
    assert not painel.ver(esc.banco, esc.ana)["atencao"]
    antes = (datetime.now(ZoneInfo("UTC")) - timedelta(days=3)).isoformat(timespec="seconds")
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE nota SET criada_em = ? WHERE id = ?", (antes, pub["id"]))
    grupo = painel.ver(esc.banco, esc.ana)["atencao"][0]
    assert "sem destino" in grupo["titulo"] and grupo["itens"][0]["quando"] == "chegou há 3 dias"


def test_painel_nao_conta_o_sigiloso_a_controladoria_de_fora(esc: Escritorio):
    prazo_de(esc, quem=esc.bruno, dias=1, sigiloso=True, controlador=esc.ana.pessoa_id)
    visto = {q.nome: len(painel.ver(esc.banco, q)["atencao"]) for q in (esc.ana, esc.dora)}
    with db.leitura(esc.banco) as con:
        from pauta import avisos

        prazo = con.execute("SELECT id FROM nota WHERE tipo = 'prazo'").fetchone()["id"]
        assert visto["Dora Melo"] == int(avisos.enxerga(con, esc.dora.pessoa_id, prazo))
        assert visto["Ana Lima"] == int(avisos.enxerga(con, esc.ana.pessoa_id, prazo))


# ---------------------------------------------------------------- o critério da semana


async def test_um_dia_inteiro_no_sistema(esc: Escritorio, tmp_path):
    """Da publicação da manhã à cópia da noite, cada um pela própria IA ou pela tela."""
    com_oab(esc, esc.bruno)
    _, caso, _ = esc.caso_completo()
    chave = {"Authorization": "Bearer " + protocolos.ligar(esc.banco, esc.ana, "Robô")["token"]}
    app = criar_app(Config(banco=esc.banco, escritorio="Teste"))
    with servir(esc) as url, TestClient(app) as web:
        ia = lambda quem: Client(url, auth=esc.tokens[quem])  # noqa: E731

        # 8h: a controladoria dá destino à publicação
        ontem = hoje() - timedelta(days=1)
        async with ia("dora") as dora:
            pub = (
                await dora.call_tool(
                    "registrar",
                    {
                        "tipo": "publicacao",
                        "campos": {
                            "data": ontem.isoformat(),
                            "teor": f"Processo {NUMERO}. Intime-se para réplica em 15 dias.",
                        },
                    },
                )
            ).structured_content
            await dora.call_tool(
                "triar",
                {
                    "id": pub["id"],
                    "destino": "prazo",
                    "campos": {"descricao": "Réplica", "dias": 15},
                },
            )
            assert "Publicações com destino: 1 de 1" in texto(await dora.call_tool("painel"))

        # 9h: o advogado vê, confere a data e pede documento ao cliente
        async with ia("bruno") as bruno:
            caixa = texto(await bruno.call_tool("onde_estamos"))
            assert "Réplica" in caixa
            with db.leitura(esc.banco) as con:
                prazo = con.execute("SELECT id FROM nota WHERE tipo = 'prazo'").fetchone()["id"]
            await bruno.call_tool("conferir", {"id": prazo, "certo": True})
            await bruno.call_tool("pegar_trabalho", {"id": prazo})
            envio = await bruno.call_tool(
                "gerar_view", {"modelo": "envio_documentos", "id": caso["id"]}
            )
            await bruno.call_tool(
                "registrar",
                {
                    "tipo": "tarefa",
                    "campos": {
                        "o_que": "Minutar a réplica",
                        "quem": "Agente do Escritório",
                        "caso": caso["id"],
                    },
                },
            )
        enviado = web.post(
            envio.structured_content["caminho"], files={"arquivos": ("extrato.pdf", pdf("Extrato"))}
        )
        assert enviado.status_code == 200, enviado.text

        # 11h: a IA do escritório minuta; o Bruno aprova
        async with ia("robo") as robo:
            assert "Minutar a réplica" in texto(await robo.call_tool("onde_estamos"))
            with db.leitura(esc.banco) as con:
                tarefa = con.execute(
                    "SELECT id FROM nota WHERE tipo = 'tarefa' AND titulo LIKE '%Minutar%'"
                ).fetchone()["id"]
            minuta = await robo.call_tool(
                "entregar", {"id": tarefa, "texto": "# Réplica\n\nTexto."}
            )
        async with ia("bruno") as bruno:
            await bruno.call_tool(
                "conferir", {"id": minuta.structured_content["id"], "certo": True}
            )

        # 15h: o PDF final sobe pela tela, e o Bruno manda protocolar
        v = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"].removesuffix("/caixa")
        t = f"{v}/trabalho/{prazo}"
        assert web.post(t, files={"arquivo": ("replica.pdf", pdf("Réplica"))}).status_code == 200
        async with ia("bruno") as bruno:
            r = await bruno.call_tool("protocolar", {"id": prazo})
            assert r.structured_content["arquivos"] == ["replica.pdf"]
            await bruno.call_tool("protocolar", {"id": prazo, "confirmar": True})
        p = web.post(f"{PORTA}/reservar", headers=chave).json()
        assert (
            comprovar(web, chave, p["id"], pdf(f"Recibo {NUMERO}")).json()["situacao"]
            == "protocolado"
        )

        # 18h: a sócia olha o painel, o calendário responde e o dia fecha
        async with ia("ana") as ana:
            visto = texto(await ana.call_tool("painel"))
            assert "Prazos cumpridos: 1" in visto and "Publicações com destino: 1 de 1" in visto
            assert "aprovadas de primeira: 1 de 1" in visto
        agenda = calendario.criar(esc.banco, esc.bruno)["caminho"]
        assert "BEGIN:VCALENDAR" in web.get(f"{agenda}/agenda.ics").text

    assert situacao(esc, prazo) == "cumprido"
    with db.leitura(esc.banco) as con:
        assert not chegou.pendentes(con, esc.dora)
    # do comprovante se volta à publicação
    fio = trabalho.ficha(esc.banco, esc.bruno, prazo)
    assert "réplica em 15 dias" in fio["origem"]["texto"]
    # 2h da manhã: a cópia tem o dia inteiro
    r = copia.fazer(esc.banco, esc.banco.parent / "arquivos", tmp_path / "copias")
    assert "erro" not in r
    outro = tmp_path / "volta"
    copia.restaurar(outro / "pauta.db", outro / "arquivos", tmp_path / "copias")
    assert caderno.ler(outro / "pauta.db", esc.bruno, prazo)["campos"]["situacao"] == "cumprido"
