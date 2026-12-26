"""Radar: processos novos contra os clientes, da busca pelo nome à triagem (R-330 a R-333)."""

import json

import httpx
import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from test_diario import Falso, item, oab

from pauta import (
    avisos,
    caderno,
    captura,
    chegou,
    coletor,
    conexao,
    contexto,
    db,
    diario,
    markdown,
    radar,
    views,
    vigiados,
)
from pauta.config import Config
from pauta.erros import Invalido, JaExiste
from pauta.main import criar_app

NOVO = "0807777-11.2026.8.20.5001"
NOME = "CONSTRUTORA HORIZONTE"
REU = [{"nome": "Fulana de Tal", "polo": "A"}, {"nome": "Construtora Horizonte Ltda.", "polo": "P"}]


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-12")


class PorNome(Falso):
    """O CNJ de mentira, que também responde pelo nome da parte."""

    def __init__(self, itens=(), total=None, **mais):
        super().__init__(**mais)
        self.itens, self.total = list(itens), total

    def __call__(self, r: httpx.Request) -> httpx.Response:
        if self.status != 200 or "nomeParte" not in r.url.params:
            return super().__call__(r)
        self.pedidos.append(r)
        q = r.url.params
        de, ate = q["dataDisponibilizacaoInicio"], q["dataDisponibilizacaoFim"]
        itens = [x for x in self.itens if de <= x["data_disponibilizacao"] <= ate]
        total = len(itens) if self.total is None else self.total
        return httpx.Response(200, json={"status": "success", "count": total, "items": itens})


def cliente(esc: Escritorio, quem=None, *nomes: str, **mais) -> str:
    nomes = nomes or ("Construtora Horizonte Ltda",)
    campos = {"nome": nomes[0], "radar": list(nomes), "responsavel": esc.bruno.pessoa_id, **mais}
    return caderno.registrar(esc.banco, quem or esc.bruno, "cliente", campos)["id"]


def novo(ident=1, **mais) -> dict:
    padrao = {"numero": NOVO, "oabs": [], "destinatarios": REU, "nomeClasse": "Procedimento comum"}
    return item(ident, "Cite-se o réu.", **{**padrao, **mais})


def ler(esc: Escritorio, *itens, **mais) -> dict:
    return diario.coletar(esc.banco, PorNome(itens, **mais).cnj(), tribunais="NENHUM")


def chegadas(esc: Escritorio, quem) -> list[dict]:
    with db.leitura(esc.banco) as con:
        return [x for x in chegou.pendentes(con, quem) if x["tipo"] == "chegada"]


# ---------------------------------------------------------------- a busca


def test_o_nome_como_o_tribunal_escreve():
    assert vigiados.nome_de_busca("Construtora Horizonte Ltda. - ME") == NOME
    assert vigiados.nome_de_busca("Pão & Mel S/A").startswith("PAO")
    assert vigiados.aparece(NOME, "CONSTRUTORA HORIZONTE LTDA EPP")
    assert not vigiados.aparece(NOME, "Construtora Horizontes")


def test_acha_uma_vez_e_diz_que_nao_e_citacao(esc: Escritorio):
    quem = cliente(esc)
    r = ler(esc, novo(1), novo(2), novo(3, numero="0808888-11.2026.8.20.5001"))
    assert r["novas"] == 0 and r["processos"] == 2 and r["falhas"] == []
    itens = chegadas(esc, esc.bruno)
    assert len(itens) == 2 and all(x["meu"] for x in itens)
    x = next(x for x in itens if NOVO in x["texto"])
    assert "Construtora Horizonte Ltda" in x["texto"] and "Fulana de Tal (autor)" in x["texto"]
    assert "não é a citação" in x["conferir"] and "confira se é mesmo" in x["conferir"]
    assert x["processo_novo"]["cliente"] == quem
    # de novo, nada; e a leitura fica marcada até hoje
    assert ler(esc, novo(1))["processos"] == 0 and len(chegadas(esc, esc.bruno)) == 2
    with db.leitura(esc.banco) as con:
        assert captura.janelas(con) == []
        assert {x["motivo"] for x in avisos.novos(con, esc.bruno)} == {"radar"}
    dito = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.bruno), "Escritório")
    assert "processo novo? `triar`" in dito


@pytest.mark.parametrize(
    "muda",
    [
        {"destinatarios": [{"nome": "Construtora Horizonte Ltda", "polo": "A"}]},  # é o autor
        {"destinatarios": [{"nome": "Construtora Horizontina", "polo": "P"}]},  # é outro
        {"oabs": [("2002", "RN")]},  # já é nosso: chega pela OAB
    ],
)
def test_o_que_nao_e_novo_contra_o_cliente(esc: Escritorio, muda):
    oab(esc, esc.bruno, "RN 2002")
    cliente(esc)
    ler(esc, novo(1, **muda))
    assert chegadas(esc, esc.bruno) == []


def test_o_que_ja_esta_na_carteira_nao_pergunta(esc: Escritorio):
    cliente(esc)
    esc.caso_completo()
    ler(esc, novo(1, numero="0801234-56.2025.8.20.0001"))
    assert chegadas(esc, esc.bruno) == []


def test_ligar_o_radar_nao_enche_a_caixa(esc: Escritorio):
    cliente(esc)
    novos = [novo(i, numero=f"08{i:05d}-11.2026.8.20.5001") for i in range(30)]
    antigos = [novo(100 + i, numero=f"09{i:05d}-11.2019.8.20.5001") for i in range(5)]
    ler(esc, *novos, *antigos)
    itens = chegadas(esc, esc.bruno)
    assert len(itens) == radar.UM_A_UM + 1
    lista = next(x for x in itens if not x["processo_novo"])
    assert "Mais 15 processos" in lista["texto"] and "0900000-11.2019.8.20.5001" in lista["texto"]


def test_nome_comum_demais_avisa_e_nao_finge_que_leu(esc: Escritorio):
    cliente(esc, None, "Maria da Silva")
    r = ler(esc, total=5_000)
    assert "processos" not in r and chegadas(esc, esc.bruno) == []
    alertas = conexao.onde_estamos(esc.banco, esc.ana)["alertas"]
    assert any("MARIA DA SILVA" in a and "5000" in a and "comum demais" in a for a in alertas)
    with db.leitura(esc.banco) as con:
        assert captura.janelas(con)  # continua por ler
    with pytest.raises(Invalido, match="curto demais"):
        cliente(esc, None, "ABC")


def test_o_que_falha_aparece(esc: Escritorio):
    cliente(esc)
    ler(esc, status=403)
    alertas = " ".join(conexao.onde_estamos(esc.banco, esc.ana)["alertas"])
    assert "radar de processos novos está parado" in alertas
    # formato que mudou: falha; um item torto entre bons: alguém confere
    r = ler(esc, *({"data_disponibilizacao": "2026-03-11", "id": i} for i in range(9)))
    assert "não conheço" in " ".join(r["falhas"])
    torto = {"id": 9, "data_disponibilizacao": "2026-03-11", "destinatarios": ["x"]}
    ler(esc, novo(1), novo(2, numero="0808888-11.2026.8.20.5001"), torto)
    assert any("não conseguiu ler" in x["texto"] for x in chegadas(esc, esc.dora))
    # saiu do radar: o alerta some
    with db.leitura(esc.banco) as con:
        c = con.execute("SELECT id, versao FROM nota WHERE tipo = 'cliente'").fetchone()
    caderno.atualizar(esc.banco, esc.bruno, c["id"], c["versao"], {"radar": None})
    oab(esc, esc.bruno, "RN 2002")
    ler(esc)
    with db.leitura(esc.banco) as con:
        assert not con.execute("SELECT 1 FROM diario_fonte WHERE chave LIKE 'radar%'").fetchone()


def test_segredo_so_quem_cuida_do_cliente_ve(esc: Escritorio):
    cliente(esc)
    ler(esc, item(1, "Segredo de justiça.", numero=NOVO, oabs=[], destinatarios=REU))
    (x,) = chegadas(esc, esc.bruno)
    assert chegadas(esc, esc.dora) == [] and chegadas(esc, esc.carla) == []
    r = chegou.triar(esc.banco, esc.bruno, x["id"], "caso")
    assert caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]["sigiloso"] is True
    # cliente que só tem caso sigiloso: nem o nome dele aparece para os outros
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE nota SET sigiloso = 1 WHERE tipo = 'caso'")
    ler(esc, novo(2, numero="0808888-11.2026.8.20.5001"))
    assert len(chegadas(esc, esc.bruno)) == 1 and chegadas(esc, esc.dora) == []


# ---------------------------------------------------------------- pelo computador do escritório


def test_pelo_computador_e_pelo_navegador(esc: Escritorio, monkeypatch):
    cliente(esc)
    app = TestClient(criar_app(Config(banco=esc.banco, url_publica="http://127.0.0.1")))
    t = views.gerar(esc.banco, esc.ana, "diario", None, 24, None, "http://127.0.0.1")["url"]
    base = t.removeprefix("http://127.0.0.1")
    falso = PorNome([novo(1)])
    vistos = []

    def pedir(url, corpo=None):
        if url.startswith("/"):
            r = app.post(base + url, json=corpo) if corpo else app.get(base + url)
            assert r.status_code == 200, r.text
            return r.json()
        vistos.append(url)
        return json.loads(falso(httpx.Request("GET", url)).content)

    monkeypatch.setattr(coletor, "PAUTA", "")
    monkeypatch.setattr(coletor, "pedir", pedir)
    monkeypatch.setattr(coletor.time, "sleep", lambda s: None)
    coletor.pelas_oabs()
    # 45 dias, de semana em semana, sem buraco
    assert "nomeParte=CONSTRUTORA+HORIZONTE" in vistos[0] and 7 <= len(vistos) <= 12
    assert len(chegadas(esc, esc.bruno)) == 1
    assert app.get(f"{base}/janelas").json()["janelas"] == []
    # nome comum demais: para na primeira página e avisa
    falso.total = 9_000
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-13")
    coletor.pelas_oabs()
    assert any("comum demais" in a for a in conexao.onde_estamos(esc.banco, esc.ana)["alertas"])
    corpo = {"nome": "OUTRA", "de": "2026-03-10", "ate": "2026-03-11", "itens": [], "total": 0}
    assert app.post(f"{base}/entregar", json=corpo).status_code == 422
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-14")
    app.post(f"{base}/falhou", json={"motivo": "sem internet"})
    with db.leitura(esc.banco) as con:
        x = con.execute("SELECT erro FROM diario_fonte WHERE chave LIKE 'radar%'").fetchone()
    assert "sem internet" in x["erro"]


# ---------------------------------------------------------------- é nosso, ou não é


def test_e_nosso_abre_tudo_de_uma_vez(esc: Escritorio):
    quem = cliente(esc)
    ler(esc, novo(1))
    (x,) = chegadas(esc, esc.bruno)
    r = chegou.triar(esc.banco, esc.bruno, x["id"], "caso")
    assert "Fulana de Tal x Construtora Horizonte" in r["titulo"]
    assert "não é a citação" in r["mensagem"] and r["origem"] == x["id"]
    c = caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]
    assert (c["polo"], c["cliente"], c["responsavel"]) == ("passivo", quem, esc.bruno.pessoa_id)
    p = caderno.ler(esc.banco, esc.bruno, r["processo"])["campos"]
    assert p["numero"] == NOVO and p["classe"] == "Procedimento comum"
    t = caderno.ler(esc.banco, esc.bruno, r["tarefa"])["campos"]
    assert "já foi citado" in t["o_que"] and t["ate_quando"] == "2026-03-13"
    assert chegadas(esc, esc.bruno) == []
    assert contexto.contexto(esc.banco, esc.bruno, r["id"])["processos"][0]["numero"] == NOVO
    assert ler(esc, novo(1))["processos"] == 0


def test_sem_responsavel_no_cadastro_vale_quem_cuida_dos_casos(esc: Escritorio):
    quem = cliente(esc, None, "Construtora Horizonte", responsavel=None)
    campos = {"titulo": "Obra", "cliente": quem, "responsavel": esc.carla.pessoa_id}
    caderno.registrar(esc.banco, esc.carla, "caso", campos)
    ler(esc, novo(1))
    (x,) = (y for y in chegadas(esc, esc.carla) if y["meu"])
    assert not any(y["meu"] for y in chegadas(esc, esc.bruno))
    r = chegou.triar(esc.banco, esc.ana, x["id"], "caso")
    c = caderno.ler(esc.banco, esc.ana, r["id"])["campos"]
    assert c["responsavel"] == esc.carla.pessoa_id


def test_nao_e_nosso_guarda_o_motivo_e_nao_volta(esc: Escritorio):
    cliente(esc)
    ler(esc, novo(1))
    (x,) = chegadas(esc, esc.bruno)
    with pytest.raises(Invalido):
        chegou.triar(esc.banco, esc.bruno, x["id"], "descartar")
    chegou.triar(esc.banco, esc.bruno, x["id"], "descartar", motivo="Outro escritório cuida")
    ler(esc, novo(1), novo(2))
    assert chegadas(esc, esc.bruno) == []


def test_ja_cadastrado_por_outro_caminho(esc: Escritorio):
    cliente(esc)
    ler(esc, novo(1))
    (x,) = chegadas(esc, esc.bruno)
    _, caso, _ = esc.caso_completo()
    campos = {"numero": NOVO, "caso": caso["id"]}
    caderno.registrar(esc.banco, esc.bruno, "processo", campos)
    with pytest.raises(JaExiste):
        chegou.triar(esc.banco, esc.bruno, x["id"], "caso")


def test_citacao_que_o_cliente_mandou_tambem_abre_caso(esc: Escritorio):
    c = cliente(esc, None, "Construtora Horizonte", radar=None)
    r = chegou.guardar(esc.banco, esc.bruno, f"Recebi uma citação do processo {NOVO}")
    with pytest.raises(Invalido, match="qual cliente"):
        chegou.triar(esc.banco, esc.bruno, r["id"], "caso")
    feito = chegou.triar(esc.banco, esc.bruno, r["id"], "caso", {"cliente": c, "titulo": "Obra"})
    assert feito["titulo"] == "Obra" and feito["tarefa"]
    r = chegou.guardar(esc.banco, esc.bruno, "Fui processado")
    with pytest.raises(Invalido, match="número"):
        chegou.triar(esc.banco, esc.bruno, r["id"], "caso", {"cliente": c})


def test_ia_que_trabalha_sozinha_so_sugere(esc: Escritorio):
    cliente(esc)
    ler(esc, novo(1))
    (x,) = chegadas(esc, esc.bruno)
    with db.leitura(esc.banco) as con:
        ve = avisos.enxerga(con, esc.robo.pessoa_id, x["id"])
    if ve:
        chegou.triar(esc.banco, esc.robo, x["id"], "caso")
    assert len(chegadas(esc, esc.bruno)) == 1


def test_a_tela(esc: Escritorio):
    cliente(esc)
    ler(esc, novo(1))
    app = TestClient(criar_app(Config(banco=esc.banco, url_publica="http://127.0.0.1")))
    url = views.gerar(esc.banco, esc.bruno, "chegou")["caminho"].removesuffix("/chegou")
    html = app.get(f"{url}/chegou").text
    assert "Processo novo contra Construtora Horizonte Ltda?" in html
    assert "É nosso: abrir o caso" in html and "Tem prazo" not in html
    assert "Fulana de Tal x Construtora Horizonte Ltda" in html
    (x,) = chegadas(esc, esc.bruno)
    corpo = {"id": x["id"], "destino": "caso", "campos": {"titulo": "Caso Fulana"}, "motivo": ""}
    r = app.post(f"{url}/triar", json=corpo)
    assert r.status_code == 200 and "Caso Fulana" in r.json()["titulo"]
