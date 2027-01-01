"""Entrada aberta: o que um coletor de fora traz do tribunal (R-334 a R-337)."""

import json

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient

from prumo import agentes, arrumacao, caderno, chegou, contexto, db, markdown
from prumo.config import Config
from prumo.main import criar_app

NOSSO = "0801234-56.2025.8.20.0001"
MOV = {"processo": NOSSO, "data": "2026-03-10T14:05", "texto": "Conclusos para decisão"}
PUB = {"processo": NOSSO, "disponibilizada_em": "11/03/2026", "teor": "Fale o autor em 15 dias."}


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-12")


@pytest.fixture
def porta(esc: Escritorio):
    """Manda para o endereço de um coletor que só traz do tribunal."""
    site = TestClient(criar_app(Config(banco=esc.banco, url_publica="http://127.0.0.1")))

    def ligar(*pode: str):
        dados = {"nome": f"Coletor {pode[0]}"}
        r = agentes.criar(esc.banco, esc.ana, dados, pode=list(pode))
        base = "/agente/" + r["url"].split("/agente/")[1].split("/")[0]

        def mandar(assunto: str, *linhas, espera: int = 200, sistema="PJe TJRN", **mais) -> dict:
            corpo = {"sistema": sistema, "assunto": assunto, "linhas": list(linhas), **mais}
            r = site.post(f"{base}/dados", json=corpo)
            assert r.status_code == espera, r.text
            return r.json()

        mandar.site, mandar.base = site, base
        return mandar

    return ligar


def contar(esc: Escritorio, tabela: str) -> int:
    with db.leitura(esc.banco) as con:
        return con.execute(f"SELECT count(*) FROM {tabela}").fetchone()[0]


def tres(r: dict) -> tuple[int, int, int]:
    return r["novos"], r["repetidos"], sum(x["quantos"] for x in r["fora"])


# ---------------------------------------------------------------- movimentações


def test_movimentacao_vira_historico_e_nao_vira_prazo(esc: Escritorio, porta):
    _, caso, processo = esc.caso_completo()
    mandar = porta("tribunal")
    notas = contar(esc, "nota")
    r = mandar("movimentacoes", {**MOV, "codigo": 7}, {**MOV, "data": "09/03/2026", "texto": "X"})
    assert tres(r) == (2, 0, 0) and r["para_conferir"] == 0 and contar(esc, "nota") == notas
    c = contexto.contexto(esc.banco, esc.bruno, caso["id"])
    dito = markdown.contexto(c)
    assert "10/03/2026: Conclusos para decisão (PJe TJRN)" in dito and "não conte prazo" in dito
    # o contexto para o cliente não leva o que ninguém leu
    fora = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, caso["id"], "cliente"))
    assert "Conclusos" not in fora
    assert contexto.contexto(esc.banco, esc.bruno, processo["id"])["no_tribunal"]["itens"]


def test_mandar_de_novo_nao_repete(esc: Escritorio, porta):
    esc.caso_completo()
    mandar = porta("tribunal")
    com, sem = {**MOV, "codigo": "7"}, MOV
    assert tres(mandar("movimentacoes", com)) == (1, 0, 0)
    assert tres(mandar("movimentacoes", com)) == (0, 1, 0)
    # o mesmo ato, agora sem o código, com outra hora ou por outro sistema
    assert tres(mandar("movimentacoes", sem)) == (0, 1, 0)
    assert tres(mandar("movimentacoes", {**sem, "data": "2026-03-10"})) == (0, 1, 0)
    assert tres(mandar("movimentacoes", {**com, "codigo": "z"}, sistema="Datalake")) == (0, 1, 0)
    # dois códigos na mesma origem são dois atos
    assert tres(mandar("movimentacoes", {**com, "codigo": "8"})) == (1, 0, 0)
    # veio antes sem código, e depois com
    outra = {**MOV, "texto": "Juntada de laudo"}
    assert tres(mandar("movimentacoes", outra, {**outra, "codigo": "9"})) == (1, 1, 0)


def test_um_item_torto_nao_leva_os_outros(esc: Escritorio, porta):
    esc.caso_completo()
    r = porta("tribunal")(
        "movimentacoes",
        MOV,
        {**MOV, "processo": "0809999-11.2025.8.20.0001"},
        {**MOV, "processo": "123"},
        {**MOV, "data": "ontem"},
        {**MOV, "data": "2030-01-01"},
        {"processo": NOSSO, "data": "2026-03-10"},
        {**MOV, "vara": "3ª"},
        {**MOV, "texto": "<p></p>"},
        {**MOV, "texto": {"a": 1}},
        {**MOV, "processo": "0809999-11.2025.8.20.0001", "texto": "Outra"},
    )
    assert tres(r) == (1, 0, 9)
    x = next(x for x in r["fora"] if "não está no Prumo" in x["motivo"])
    assert x["quantos"] == 2 and x["linhas"] == [2, 10] and "processos" in x["como"]
    assert "não entrou" in r["proximo_passo"]


def test_citacao_que_o_tribunal_registrou_vira_uma_pergunta(esc: Escritorio, porta):
    esc.caso_completo()
    mandar = porta("tribunal")
    r = mandar(
        "movimentacoes",
        {**MOV, "texto": "Expedição de citação eletrônica"},
        {**MOV, "texto": "Juntada de mandado cumprido"},
        {**MOV, "texto": "Intimação publicada no DJEN"},  # esta o diário já traz
        {**MOV, "texto": "Citado o réu", "data": "2025-01-10"},  # histórico antigo
    )
    assert (r["novos"], r["para_conferir"]) == (4, 1)
    with db.leitura(esc.banco) as con:
        (x,) = [x for x in chegou.pendentes(con, esc.bruno) if x["tipo"] == "chegada"]
    assert "citação eletrônica" in x["texto"] and "mandado cumprido" in x["texto"]
    assert "de quando conta o prazo" in x["texto"] and "DJEN" not in x["texto"]
    assert (
        mandar("movimentacoes", {**MOV, "texto": "Expedição de citação eletrônica"})[
            "para_conferir"
        ]
        == 0
    )


def test_caso_sigiloso_continua_so_de_quem_ve(esc: Escritorio, porta):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    porta("tribunal")("movimentacoes", {**MOV, "texto": "Citação expedida"})
    for quem, ve in ((esc.bruno, 1), (esc.carla, 0), (esc.eva, 0)):
        with db.leitura(esc.banco) as con:
            itens = [x for x in chegou.pendentes(con, quem) if "Citação" in (x["texto"] or "")]
        assert len(itens) == ve, quem.nome


# ---------------------------------------------------------------- publicações


def test_publicacao_cai_em_chegou_uma_vez(esc: Escritorio, porta):
    _, caso, _ = esc.caso_completo()
    mandar = porta("tribunal")
    assert tres(mandar("publicacoes", PUB, {**PUB, "processo": "0809999-11.2025.8.20.0001"})) == (
        2,
        0,
        0,
    )
    assert tres(mandar("publicacoes", PUB)) == (0, 1, 0)
    with db.leitura(esc.banco) as con:
        x = next(x for x in chegou.pendentes(con, esc.dora) if x["caso"])
        assert not con.execute("SELECT 1 FROM nota WHERE tipo = 'prazo'").fetchone()
    p = caderno.ler(esc.banco, esc.dora, x["id"])["campos"]
    assert p["data"] == "2026-03-12" and p["fonte"] == "PJe TJRN"
    assert "Coletor" in p["achada_por"]


def test_publicacao_antiga_nao_entra_na_fila(esc: Escritorio, porta):
    r = porta("tribunal")("publicacoes", {**PUB, "disponibilizada_em": "2025-12-01"})
    assert tres(r) == (0, 0, 1) and "movimentacoes" in r["fora"][0]["como"]


def test_o_que_o_diario_ja_leu_nao_repete(esc: Escritorio, porta):
    from test_diario import Falso, item, oab

    from prumo import diario

    oab(esc, esc.bruno, "RN 2002")
    diario.coletar(esc.banco, Falso({"2002": [item(4321)]}).cnj(), com_cadernos=False)
    igual = {**PUB, "processo": "0809999-11.2025.8.20.0001", "codigo": "4321"}
    assert tres(porta("tribunal")("publicacoes", igual, sistema="DJEN")) == (0, 1, 0)
    with db.leitura(esc.banco) as con:
        assert {x[0] for x in con.execute("SELECT via FROM origem_djen WHERE codigo='4321'")} == {
            "OAB RN 2002",
            "Coletor externo",
        }


# ---------------------------------------------------------------- processos novos


def test_processo_novo_vira_a_pergunta_do_radar(esc: Escritorio, porta):
    campos = {"nome": "Construtora Horizonte Ltda", "cpf_cnpj": "11.222.333/0001-81"}
    caderno.registrar(
        esc.banco, esc.bruno, "cliente", {**campos, "responsavel": esc.bruno.pessoa_id}
    )
    mandar = porta("tribunal")
    x = {
        "numero": "0807777-11.2026.8.20.5001",
        "cliente": "11222333000181",
        "classe": "Procedimento comum",
        "partes": [{"nome": "Fulana", "polo": "A"}, {"nome": "Construtora Horizonte"}],
        "ajuizado_em": "2026-03-02",
        "sigiloso": "não",
    }
    outro = {"numero": "0808888-11.2026.8.20.5001", "cliente": campos["cpf_cnpj"]}
    r = mandar("processos_novos", x, outro, {**x, "cliente": "Outra Empresa SA"})
    assert tres(r) == (2, 0, 1) and "Não achei este cliente" in r["fora"][0]["motivo"]
    assert tres(mandar("processos_novos", {**x, "cliente": "CONSTRUTORA HORIZONTE"})) == (0, 1, 0)
    with db.leitura(esc.banco) as con:
        (n,) = [x for x in chegou.pendentes(con, esc.bruno) if "0807777" in (x["texto"] or "")]
    assert "02/03/2026" in n["texto"] and "confira se é mesmo" not in n["conferir"]
    feito = chegou.triar(esc.banco, esc.bruno, n["id"], "caso")
    p = caderno.ler(esc.banco, esc.bruno, feito["processo"])["campos"]
    assert p["ajuizado_em"] == "2026-03-02" and feito["titulo"].startswith("Fulana x ")


# ---------------------------------------------------------------- a porta


def test_senha_de_tribunal_e_recusada_em_qualquer_lugar(esc: Escritorio, porta):
    esc.caso_completo()
    mandar = porta("tribunal", "dados")
    for nome in ("senha", "Senha do PJe", "accessToken", "cookie", "certificado_pfx"):
        r = mandar("movimentacoes", {**MOV, nome: "abc"}, MOV, espera=422)
        assert nome[:40] in r["mensagem"] and "abc" not in json.dumps(r)
    mandar("movimentacoes", MOV, espera=422, login={"password": "abc"})
    mandar("clientes", {"Nome": "Maria", "Senha INSS": "abc"}, espera=422)
    assert contar(esc, "andamento") == 0 and contar(esc, "importacao") == 0


def test_planilha_com_senha_entra_sem_ela(esc: Escritorio):
    from prumo import importacao

    tabela = "Nome,Senha INSS\nMaria Souza,abc123"
    r = importacao.transcrever(esc.banco, esc.ana, "Cadastro antigo", tabela)
    with db.leitura(esc.banco) as con:
        for tabela in ("importacao", "importacao_linha"):
            tudo = [tuple(x) for x in con.execute(f"SELECT * FROM {tabela}")]
            assert "abc123" not in repr(tudo) and tudo
        assert "Senha INSS" in repr([tuple(x) for x in con.execute("SELECT * FROM importacao")])
    assert r


def test_ensaio_responde_e_nao_grava(esc: Escritorio, porta):
    esc.caso_completo()
    mandar = porta("tribunal")
    notas = contar(esc, "nota")
    r = mandar("movimentacoes", {**MOV, "texto": "Citação expedida"}, MOV, MOV, ensaio=True)
    assert tres(r) == (2, 1, 0) and r["ensaio"] == "Nada foi gravado."
    assert contar(esc, "andamento") == 0 and contar(esc, "nota") == notas
    assert tres(mandar("movimentacoes", MOV)) == (1, 0, 0)


def test_cada_endereco_recebe_so_o_marcado(esc: Escritorio, porta):
    esc.caso_completo()
    so_dados, so_tribunal = porta("dados"), porta("tribunal")
    assert "Trazer do tribunal" in so_dados("movimentacoes", MOV, espera=403)["proximo_passo"]
    assert "Trazer dados" in so_tribunal("clientes", {"Nome": "M"}, espera=403)["proximo_passo"]
    so_dados("clientes", {"Nome": "M"}, espera=200, ensaio=True)
    so_tribunal("movimentacoes", espera=422)
    so_tribunal("movimentacoes", MOV, espera=422, sistema=" ")


def test_o_navegador_do_tribunal_consegue_entregar(esc: Escritorio, porta):
    esc.caso_completo()
    mandar = porta("tribunal")
    de_la = {"Origin": "https://pje.tjrn.jus.br"}
    r = mandar.site.options(
        f"{mandar.base}/dados", headers={**de_la, "Access-Control-Request-Method": "POST"}
    )
    assert r.status_code == 204 and r.headers["access-control-allow-origin"] == "*"
    assert "content-type" in r.headers["access-control-allow-headers"]
    corpo = {"sistema": "PJe", "assunto": "movimentacoes", "linhas": [MOV]}
    r = mandar.site.post(f"{mandar.base}/dados", json=corpo, headers=de_la)
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "*"
    # o erro também é lido por lá; o resto do endereço continua fechado
    r = mandar.site.post("/agente/nao-existe/dados", json=corpo, headers=de_la)
    assert r.status_code >= 400 and "access-control-allow-origin" in r.headers
    r = mandar.site.get(mandar.base, headers=de_la)
    assert "access-control-allow-origin" not in r.headers


def test_capa_salva_do_tribunal_sem_tabela(esc: Escritorio, porta):
    """A página de um processo, feita de <dl> e <div>, passa pela mesma conferência."""
    from test_capa import PJE_AUTOS as html

    assert "<table" not in html
    mandar = porta("dados")
    r = mandar.site.post(
        f"{mandar.base}/dados",
        data={"sistema": "PJe TJRN", "assunto": "processos"},
        files={"arquivo": ("capa.html", html.encode())},
    )
    assert r.status_code == 200, r.text
    with db.leitura(esc.banco) as con:
        x = tuple(con.execute("SELECT * FROM importacao_linha").fetchone())
    assert NOSSO in repr(x) and "1ª Vara Cível" in repr(x)


def test_o_guia_ensina_o_coletor(esc: Escritorio, porta):
    mandar = porta("tribunal")
    r = mandar.site.get(mandar.base)
    for trecho in ("movimentacoes", "processos_novos", "ensaio", "Senha", "receitas/coletor.md"):
        assert trecho in r.text, trecho


# ---------------------------------------------------------------- junto do resto


def test_juntar_processos_leva_o_historico_e_desfaz(esc: Escritorio):
    cliente, _, um = esc.caso_completo()
    campos = {"titulo": "O mesmo", "cliente": cliente["id"], "responsavel": esc.bruno.pessoa_id}
    outro = caderno.registrar(esc.banco, esc.bruno, "caso", campos)
    campos = {"numero": NOSSO, "caso": outro["id"]}
    dois = caderno.registrar(esc.banco, esc.bruno, "processo", campos)
    with db.transacao(esc.banco) as con:
        con.executemany(
            "INSERT INTO andamento (processo_id, chave, data, texto, fonte, trazido_em) "
            "VALUES (?, ?, '2026-03-10', ?, 'PJe', '2026-03-10')",
            [(um["id"], "a", "A"), (dois["id"], "a", "A"), (dois["id"], "b", "B")],
        )

    def onde() -> list:
        with db.leitura(esc.banco) as con:
            return [tuple(x) for x in con.execute("SELECT processo_id, texto FROM andamento")]

    antes = onde()
    pares = [[um["caso_id"], dois["caso_id"]], [um["id"], dois["id"]]]
    d = arrumacao.propor(esc.banco, esc.ana, juntar=pares)
    arrumacao.fazer(esc.banco, esc.ana, d["id"])
    assert {t for p, t in onde() if p == um["id"]} == {"A", "B"}
    arrumacao.desfazer(esc.banco, esc.ana, d["id"])
    assert onde() == antes


def test_movimentacao_conta_como_novidade_do_processo(esc: Escritorio, porta, monkeypatch):
    """Processo que anda no tribunal não está parado, mesmo sem ninguém escrever nele."""
    from prumo import gatilhos, silencio

    esc.caso_completo()
    monkeypatch.setenv("PRUMO_HOJE", "2027-03-12")
    r = gatilhos.entender("processo parado há 60 dias")

    def parados() -> list:
        with db.leitura(esc.banco) as con:
            return silencio.calados(con, r, "", esc.bruno)

    with db.transacao(esc.banco) as con:
        con.execute("UPDATE nota SET criada_em = '2026-03-01T10:00:00+00:00'")
    assert len(parados()) == 1
    porta("tribunal")("movimentacoes", {**MOV, "data": "2027-03-01"})
    assert parados() == []
