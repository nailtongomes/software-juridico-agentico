"""O que quebra de verdade, quebrado de propósito: banco, disco, rede e o próprio servidor."""

import contextlib
import gzip
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient

from prumo import caderno, cli, conexao, copia, db, falhas, painel, socorro, views, vigia, vivo
from prumo.config import Config, config
from prumo.erros import BancoComDefeito, BancoOcupado, ErroPrumo, SemEspaco
from prumo.main import criar_app

NAVEGADOR = {"accept": "text/html"}


@pytest.fixture(autouse=True)
def sem_rastro():
    """Bancos suspeitos, rotinas e configuração valem para o processo todo: cada teste, os seus."""

    def limpar() -> None:
        for banco in db.com_defeito():
            db.liberar(banco)
        db.socorro_ja.clear()
        vivo._batidas.clear()
        config.cache_clear()

    limpar()
    yield
    limpar()


def juntar(banco: Path) -> None:
    with contextlib.closing(sqlite3.connect(banco)) as con:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def estragar(banco: Path, inteiro: bool = False) -> None:
    """Um setor ruim no meio do arquivo; `inteiro`, nem o começo se lê."""
    juntar(banco)
    tamanho = banco.stat().st_size
    with banco.open("rb+") as f:
        f.seek(0 if inteiro else 8192)
        f.write(b"\xa5" * (tamanho if inteiro else tamanho // 2))


def tarefa(esc: Escritorio, o_que: str) -> str:
    return caderno.registrar(esc.banco, esc.bruno, "tarefa", {"o_que": o_que})["id"]


def titulos(banco: Path) -> set[str]:
    with db.leitura(banco) as con:
        return {x[0] for x in con.execute("SELECT titulo FROM nota WHERE tipo = 'tarefa'")}


def envelhecer(copia_: Path, horas: float) -> None:
    dados = gzip.decompress(copia_.read_bytes())
    with gzip.GzipFile(copia_, "wb", mtime=time.time() - horas * 3600) as f:
        f.write(dados)


class Casa:
    """Com cópias, e contando a quem se avisou."""

    def __init__(self, esc: Escritorio, pasta: Path) -> None:
        self.esc, self.cfg = (
            esc,
            Config(banco=esc.banco, copias=pasta, aviso_url="https://a.exemplo"),
        )
        self.pasta, self.dito, self.fora = pasta, [], []
        self.quem = socorro.Socorrista(self.cfg, self.dito.append, self._enviar)

    def _enviar(self, _: str, texto: str) -> str:
        self.fora.append(texto)
        return ""


@pytest.fixture
def casa(esc: Escritorio, tmp_path: Path) -> Casa:
    tarefa(esc, "Ligar para o perito")
    c = Casa(esc, tmp_path / "copias")
    assert "erro" not in copia.fazer(esc.banco, c.pasta)
    return c


# ---------------------------------------------------------------- o banco


@pytest.mark.parametrize("inteiro", [False, True])
def test_banco_estragado_volta_da_copia_e_todos_sabem(casa: Casa, inteiro: bool):
    esc = casa.esc
    tarefa(esc, "Depois da cópia")
    estragar(esc.banco, inteiro)
    with pytest.raises(BancoComDefeito) as erro:
        for _ in range(3):
            caderno.buscar(esc.banco, esc.bruno, "perito")
            titulos(esc.banco)
    assert "defeito" in erro.value.mensagem and "dois minutos" in erro.value.como_texto()
    with pytest.raises(BancoComDefeito):  # nada se grava num banco que vai ser trocado
        tarefa(esc, "Sumiria na volta")
    assert db.socorro_ja.is_set()  # quem conserta acorda na hora
    casa.quem.passo()
    assert not db.com_defeito() and titulos(esc.banco) == {"Ligar para o perito"}
    guardado = list(esc.banco.parent.glob("prumo-com-defeito-*.db"))
    assert len(guardado) == 1 and guardado[0].stat().st_size  # o estragado não se apaga
    assert len(casa.fora) == 1 and "voltou a cópia" in casa.fora[0]
    assert "perito" not in casa.fora[0]  # passa por terceiros
    with db.leitura(esc.banco) as con:
        assert "precisa entrar de novo" in socorro.alertas(con)[0]
    for quem in (esc.bruno, esc.caio):
        assert any("prazos primeiro" in x for x in conexao.onde_estamos(esc.banco, quem)["alertas"])
    tarefa(esc, "E segue o trabalho")
    assert "E segue o trabalho" in titulos(esc.banco)


def test_o_que_estava_no_wal_do_banco_velho_nao_entra_no_novo(casa: Casa):
    esc = casa.esc
    estragar(esc.banco)
    Path(f"{esc.banco}-wal").write_bytes(b"\x01" * 5000)
    db.suspeitar(esc.banco, "teste")
    casa.quem.passo()
    assert titulos(esc.banco) == {"Ligar para o perito"}
    assert list(esc.banco.parent.glob("prumo-com-defeito-*.db-wal"))


def test_so_o_indice_estragou_nada_se_perde(casa: Casa):
    esc = casa.esc
    tarefa(esc, "Depois da cópia")
    with contextlib.closing(sqlite3.connect(esc.banco)) as con:
        con.execute("DELETE FROM nota_busca_data WHERE id > 10")
        con.commit()
    db.suspeitar(esc.banco, "teste")
    casa.quem.passo()
    assert not db.com_defeito() and "Depois da cópia" in titulos(esc.banco)
    assert "Nada se perdeu" in casa.fora[0]
    assert caderno.buscar(esc.banco, esc.bruno, "perito")
    assert not list(esc.banco.parent.glob("prumo-com-defeito-*"))


def test_alarme_falso_so_reabre_a_porta(casa: Casa):
    db.suspeitar(casa.esc.banco, "teste")
    casa.quem.passo()
    assert not db.com_defeito() and not casa.fora and len(titulos(casa.esc.banco)) == 1


def test_copia_velha_espera_uma_pessoa(casa: Casa):
    esc = casa.esc
    for x in copia.candidatas(casa.pasta):
        envelhecer(x, 30)
    estragar(esc.banco)
    db.suspeitar(esc.banco, "teste")
    casa.quem.passo()
    casa.quem.passo()
    assert db.com_defeito() and len(casa.fora) == 1 and "prumo socorrer" in casa.fora[0]
    r = socorro.socorrer(esc.banco, casa.pasta, forcar=True)  # quem cuida do servidor mandou
    assert r["feito"] == "copia" and titulos(esc.banco) == {"Ligar para o perito"}


def test_estragou_de_novo_no_mesmo_dia_e_o_disco(casa: Casa):
    esc = casa.esc
    for vez in range(3):
        estragar(esc.banco)
        db.suspeitar(esc.banco, "teste")
        time.sleep(1.1)  # o nome do guardado vai até o segundo
        casa.quem.passo()
        assert bool(db.com_defeito()) is (vez == 2)
    assert "disco do servidor" in casa.fora[-1]
    assert len(list(esc.banco.parent.glob("prumo-com-defeito-*.db"))) == 2


def test_copia_mais_nova_ruim_usa_a_anterior(casa: Casa):
    esc = casa.esc
    (casa.pasta / "hora-23.db.gz").write_bytes(gzip.compress(b"lixo" * 5000))
    estragar(esc.banco)
    db.suspeitar(esc.banco, "teste")
    casa.quem.passo()
    assert titulos(esc.banco) == {"Ligar para o perito"} and not db.com_defeito()


def test_sem_copia_diz_e_nao_mexe(esc: Escritorio, tmp_path: Path):
    c = Casa(esc, tmp_path / "vazia")
    estragar(esc.banco)
    antes = esc.banco.read_bytes()
    db.suspeitar(esc.banco, "teste")
    c.quem.passo()
    assert "não há cópia" in c.fora[0] and esc.banco.read_bytes() == antes


def test_o_que_se_cancelou_continua_cancelado_e_os_links_novos_valem(casa: Casa):
    esc = casa.esc
    velho = views.gerar(esc.banco, esc.eva, "caixa")["caminho"]
    copia.fazer(esc.banco, casa.pasta)
    novo = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ativo = 0 WHERE id = ?", (esc.caio.pessoa_id,))
        con.execute("UPDATE pessoa SET papel = 'advogado' WHERE id = ?", (esc.ana.pessoa_id,))
        con.execute(
            "UPDATE link SET revogado_em = '2026-01-01' WHERE pessoa_id = ?", (esc.eva.pessoa_id,)
        )
    juntar(esc.banco)
    # estraga só o miolo de uma tabela: o resto ainda se lê
    with contextlib.closing(sqlite3.connect(esc.banco)) as con:
        pagina = con.execute("SELECT rootpage FROM sqlite_master WHERE name = 'nota'").fetchone()[0]
        tamanho = con.execute("PRAGMA page_size").fetchone()[0]
    with esc.banco.open("rb+") as f:
        f.seek((pagina - 1) * tamanho)
        f.write(b"\xa5" * tamanho)
    db.suspeitar(esc.banco, "teste")
    casa.quem.passo()
    with db.leitura(esc.banco) as con:
        agora = {x["id"]: (x["papel"], x["ativo"]) for x in con.execute("SELECT * FROM pessoa")}
    assert agora[esc.caio.pessoa_id][1] == 0  # na cópia, ainda estava na equipe
    assert agora[esc.ana.pessoa_id][0] == "advogado"
    with TestClient(criar_app(casa.cfg)) as web:
        assert web.get(novo).status_code == 200 and web.get(velho).status_code == 404


def test_protocolo_a_caminho_nao_vai_duas_vezes_e_a_contagem_recomeca(casa: Casa):
    esc, passado = casa.esc, "2026-12-01T10:00:00+00:00"
    _, caso, processo = esc.caso_completo()
    with db.transacao(esc.banco) as con:
        for tabela, dados in {
            "protocolo": {
                "id": "p1",
                "trabalho_id": caso["id"],
                "processo_id": processo["id"],
                "arquivos": "[]",
                "pedido_por": esc.ana.pessoa_id,
                "situacao": "em_andamento",
                "criado_em": passado,
                "mudou_em": passado,
            },
            "espera": {
                "id": "e1",
                "ato": "equipe",
                "alvo": "x",
                "frase": "f",
                "fora": "f",
                "quem": "[]",
                "pedido_por": esc.ana.pessoa_id,
                "papel": "socio",
                "via": "ia",
                "criada_em": passado,
                "vale_em": "2026-12-03T10:00:00+00:00",
            },
        }.items():
            con.execute(
                f"INSERT INTO {tabela} ({', '.join(dados)}) VALUES ({', '.join('?' * len(dados))})",
                tuple(dados.values()),
            )
    copia.fazer(esc.banco, casa.pasta)
    estragar(esc.banco, inteiro=True)
    db.suspeitar(esc.banco, "teste")
    casa.quem.passo()
    with db.leitura(esc.banco) as con:
        p = con.execute("SELECT situacao, andamento FROM protocolo").fetchone()
        e = con.execute("SELECT criada_em, vale_em FROM espera").fetchone()
    assert p["situacao"] == "conferir" and "Confira no tribunal" in p["andamento"]
    inicio, fim = (datetime.fromisoformat(e[c]) for c in ("criada_em", "vale_em"))
    assert fim - inicio == timedelta(hours=48) and e["criada_em"] > passado


def test_banco_estragado_ao_ligar_sobe_e_se_explica(casa: Casa):
    esc = casa.esc
    for x in copia.candidatas(casa.pasta):
        x.unlink()
    estragar(esc.banco, inteiro=True)
    cfg = casa.cfg.model_copy(update={"aviso_url": ""})
    assert socorro.ao_subir(cfg, casa.dito.append) is False
    with TestClient(criar_app(casa.cfg), raise_server_exceptions=False) as web:
        r = web.get("/saude")
        assert r.status_code == 503 and r.json()["partes"] == ["banco"]
        r = web.get("/v/qualquer/caixa", headers=NAVEGADOR)
        assert r.status_code == 503 and "apresentou um defeito" in r.text


def test_banco_estragado_ao_ligar_com_copia_ja_sobe_bom(casa: Casa):
    estragar(casa.esc.banco, inteiro=True)
    cfg = casa.cfg.model_copy(update={"aviso_url": ""})
    assert socorro.ao_subir(cfg, casa.dito.append) is True
    assert titulos(casa.esc.banco) == {"Ligar para o perito"}


def test_comando_socorrer(casa: Casa, monkeypatch, capsys):
    monkeypatch.setenv("PRUMO_BANCO", str(casa.esc.banco))
    monkeypatch.setenv("PRUMO_COPIAS", str(casa.pasta))
    cli.app(["socorrer"], standalone_mode=False) if hasattr(cli, "app") else cli.main(["socorrer"])
    assert "Nada foi mudado" in capsys.readouterr().out


# ---------------------------------------------------------------- cópia de hora em hora


def test_copia_de_hora_em_hora_so_se_alguem_gravou(casa: Casa):
    esc, manha = casa.esc, datetime(2026, 12, 28, 9)
    robo = copia.Robo(esc.banco, casa.pasta, "00:00", lambda _: None)

    def horarias() -> list[str]:
        return sorted(x.name for x in casa.pasta.glob("hora-*.db.gz"))

    robo.passo(manha)
    robo.passo(manha)  # agora há pouco: nem olha
    assert not horarias()
    for x in copia.candidatas(casa.pasta):
        envelhecer(x, 2)
    tarefa(esc, "Mais uma")
    robo.passo(manha + timedelta(hours=2))
    assert horarias() == ["hora-11.db.gz"]
    for x in casa.pasta.glob("hora-*"):
        envelhecer(x, 1.5)
    robo.passo(manha + timedelta(hours=4))  # ninguém gravou
    assert horarias() == ["hora-11.db.gz"]
    novo = esc.banco.with_name("outro.db")
    copia.restaurar(novo, casa.pasta)
    assert "Mais uma" in titulos(novo)


# ---------------------------------------------------------------- disco


def test_disco_cheio_recusa_gravar_em_portugues_e_continua_lendo(esc: Escritorio, monkeypatch):
    tarefa(esc, "Ligar para o perito")
    juntar(esc.banco)
    monkeypatch.setattr(db, "livre", lambda _: 5 * db.MB)
    with pytest.raises(SemEspaco) as erro:
        tarefa(esc, "Não cabe")
    assert "acabou" in erro.value.mensagem
    de_verdade = db.conectar

    def sem_lugar(caminho, tipo=sqlite3.Connection, espera=db.ESPERA):
        raise sqlite3.OperationalError("disk I/O error")

    link = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]
    juntar(esc.banco)
    monkeypatch.setattr(db, "conectar", sem_lugar)
    assert titulos(esc.banco) == {"Ligar para o perito"}  # sem o arquivo auxiliar, lê assim mesmo
    with TestClient(criar_app(Config(banco=esc.banco, copias=esc.banco.parent))) as web:
        assert web.get(link).status_code == 200  # nem a anotação de quem abriu barra a tela
    assert vivo.saude(esc.banco)[1]["partes"] == ["disco"]
    monkeypatch.setattr(db, "conectar", de_verdade)


def test_disco_enchendo_avisa_antes(esc: Escritorio, monkeypatch):
    monkeypatch.setattr(db, "livre", lambda _: 300 * db.MB)
    codigo, dito = vivo.saude(esc.banco)
    assert codigo == 200 and dito["situacao"] == "atencao" and dito["partes"] == ["disco"]
    assert vigia.FRASES["disco"] in painel.ver(esc.banco, esc.ana)["alertas"]
    tarefa(esc, "Ainda cabe")


# ---------------------------------------------------------------- fila


def test_quem_so_le_nao_espera_quem_grava(esc: Escritorio, monkeypatch):
    with contextlib.closing(sqlite3.connect(esc.banco, isolation_level=None)) as preso:
        preso.execute("BEGIN IMMEDIATE")
        comeco = time.monotonic()
        with TestClient(criar_app(Config(banco=esc.banco))) as web:
            r = web.post(
                "/mcp/",
                headers={
                    "authorization": f"Bearer {esc.tokens['bruno']}",
                    "accept": "application/json, text/event-stream",
                },
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "onde_estamos", "arguments": {}},
                },
            )
        assert r.status_code == 200 and time.monotonic() - comeco < 5
        with pytest.raises(BancoOcupado) as erro, db.transacao(esc.banco, espera=0.1):
            pass
        assert "repita" in erro.value.como_texto()


# ---------------------------------------------------------------- saúde e reinício


def test_rotina_parada_aparece_na_saude(esc: Escritorio, monkeypatch):
    vivo.bater("diario")
    assert vivo.saude(esc.banco)[0] == 200
    vivo._batidas["diario"] -= vivo.PARADA + 1
    assert vivo.saude(esc.banco)[1]["partes"] == ["rotinas"]


def test_sentinela_reinicia_o_travado_e_poupa_quem_ainda_sobe():
    vezes, dito, responde = [], [], [False]
    s = vivo.Sentinela(lambda: responde[0], lambda: vezes.append(1), dito.append)
    for _ in range(10):
        s.passo()  # ainda subindo: atualizar um banco grande demora
    assert not vezes
    responde[0] = True
    s.passo()
    responde[0] = False
    for _ in range(vivo.SEGUIDAS - 1):
        s.passo()
    assert not vezes
    s.passo()
    assert vezes == [1] and "parou de responder" in dito[0]


# ---------------------------------------------------------------- configuração


def test_configuracao_errada_se_explica_de_uma_vez(monkeypatch, capsys):
    monkeypatch.setenv("PRUMO_ABERTOS", "muitos")
    monkeypatch.setenv("PRUMO_FUSO", "Brasil")
    with pytest.raises(ErroPrumo) as erro:
        config()
    dito = erro.value.como_texto()
    assert "PRUMO_ABERTOS" in dito and "PRUMO_FUSO" in dito and "America/Sao_Paulo" in dito
    assert "Input" not in dito and "validation" not in dito


# ---------------------------------------------------------------- erros e resposta perdida


@pytest.fixture
def web(esc: Escritorio):
    app = criar_app(Config(banco=esc.banco))
    app.contas = 0

    @app.post("/teste/soma")
    def soma(falha: bool = False):
        app.contas += 1
        time.sleep(0.2)
        if falha:
            raise RuntimeError("segredo interno")
        return {"vez": app.contas}

    # a rota de teste entra antes do MCP, que fica com o resto dos endereços
    app.router.routes.insert(0, app.router.routes.pop())
    with TestClient(app, raise_server_exceptions=False) as cliente:
        cliente.contador = app
        yield cliente


def test_defeito_vira_frase_com_codigo_e_o_codigo_esta_no_registro(web, caplog):
    for cabecalho in ({}, NAVEGADOR):
        r = web.post("/teste/soma?falha=1", headers=cabecalho)
        assert r.status_code == 500 and "Internal" not in r.text and "segredo" not in r.text
        assert "anotado com o código" in r.text
    codigo = web.post("/teste/soma?falha=1").json()["mensagem"].split("código ")[1][:6]
    assert codigo in caplog.text and "segredo interno" in caplog.text


def test_endereco_que_nao_existe_responde_em_portugues(web):
    r = web.get("/qualquer", headers=NAVEGADOR)
    assert r.status_code == 404 and "Esta página não existe" in r.text and "<html" in r.text
    r = web.get("/qualquer")
    assert r.status_code == 404 and "Not Found" not in r.text and r.json()["mensagem"]


def test_reenvio_com_o_mesmo_numero_nao_grava_duas_vezes(web):
    numero = {"x-pedido": "a" * 32}
    respostas = []
    fios = [
        threading.Thread(
            target=lambda: respostas.append(web.post("/teste/soma", headers=numero).json())
        )
        for _ in range(3)
    ]
    for f in fios:
        f.start()
    for f in fios:
        f.join()
    assert respostas == [{"vez": 1}] * 3 and web.contador.contas == 1
    assert web.post("/teste/soma", headers={"x-pedido": "b" * 32}).json() == {"vez": 2}
    assert web.post("/teste/soma").json() == {"vez": 3}  # sem número, cada um é um


def test_o_que_falhou_se_tenta_de_verdade(web):
    numero = {"x-pedido": "c" * 32}
    assert web.post("/teste/soma?falha=1", headers=numero).status_code == 500
    assert web.post("/teste/soma", headers=numero).json() == {"vez": 2}


def test_o_que_se_guarda_para_o_reenvio_tem_limite():
    u = falhas.UmaVez(None)
    u.QUANTAS = 3

    class Pronta:
        done = staticmethod(lambda: True)

    for n in range(10):
        u._varrer()
        u.feitas["/x", str(n)] = (time.monotonic(), Pronta())
    assert len(u.feitas) <= 3


def test_ferramenta_que_quebra_responde_em_portugues(esc: Escritorio, monkeypatch, caplog):
    from prumo import servidor_mcp

    dito = falhas.explicar(KeyError("campo"), "mcp buscar")
    assert "campo" not in dito.como_texto() and "código" in dito.como_texto()
    assert dito.codigo and servidor_mcp.Recusa(dito.como_texto(), dito.codigo)


# ---------------------------------------------------------------- o texto digitado


def test_rascunho_nao_se_guarda_de_caso_sigiloso(esc: Escritorio, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2027-03-03")
    for sigiloso in (False, True):
        _, caso, _ = esc.caso_completo(sigiloso=sigiloso)
        campos = {"caso": caso["id"], "ate_quando": "2027-03-03", "quem": esc.bruno.pessoa_id}
        nome = "Rever reservado" if sigiloso else "Rever comum"
        caderno.registrar(esc.banco, esc.bruno, "tarefa", {"o_que": nome, **campos})
    caminho = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]
    with TestClient(criar_app(Config(banco=esc.banco))) as web:
        pagina = web.get(caminho.rsplit("/", 1)[0] + "/fechar", headers=NAVEGADOR).text
    marcado = {
        "reservado" in x: "data-rascunho" in x.split(">")[0]
        for x in pagina.split('<article class="item"')[1:]
    }
    assert marcado == {False: True, True: False}
