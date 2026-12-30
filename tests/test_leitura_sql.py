"""Levar para outro sistema: SQL livre da IA de fora, sem alcançar o que não pode (R-366 a 369)."""

import csv
import io
import json
import re

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir, texto

from prumo import agentes, caderno, conexao, db, leitura_sql, levar, views
from prumo.config import Config
from prumo.erros import Invalido, NaoEncontrado, SemPermissao
from prumo.main import criar_app


@pytest.fixture
def site(esc: Escritorio) -> TestClient:
    return TestClient(criar_app(Config(banco=esc.banco, url_publica="http://127.0.0.1")))


@pytest.fixture
def cheio(esc: Escritorio) -> Escritorio:
    """Dois clientes, um caso sigiloso e uma nota particular."""
    b, ana = esc.banco, esc.ana
    esc.caso_completo()
    sol = caderno.registrar(b, ana, "cliente", {"nome": "Construtora Sol", "telefone": "+55 84 9"})
    campos = {"titulo": "Cobrança do Sol", "cliente": sol["id"], "outros": {"centro": "RN-7"}}
    caso = caderno.registrar(b, ana, "caso", campos)
    campos = {"numero": "0809999-11.2025.8.20.0001", "caso": caso["id"]}
    proc = caderno.registrar(b, ana, "processo", campos)
    with db.transacao(b) as con:
        con.execute(
            "INSERT INTO andamento (processo_id, chave, data, texto, fonte, trazido_em) "
            "VALUES (?, 'x', '2026-03-01', 'Conclusos', 'PJe', '2026-03-01T10:00:00+00:00')",
            (proc["id"],),
        )
    _, segredo, _ = esc.caso_completo(ana, sigiloso=True, titulo="SEGREDO da família")
    for nome, onde in (("Réu do Sol", caso), ("Parte SEGREDO", segredo), ("Perito solto", None)):
        c = caderno.registrar(b, ana, "contato", {"nome": nome, "papel": "parte_contraria"})
        if onde:
            caderno.vincular(b, ana, onde["id"], c["id"])
    tarefa = {"o_que": "Tarefa SEGREDO", "caso": segredo["id"], "quem": ana.pessoa_id}
    caderno.registrar(b, ana, "tarefa", tarefa)
    caderno.registrar(b, ana, "nota", {"titulo": "Diário SEGREDO"}, visibilidade="privado")
    caderno.registrar(b, esc.bruno, "nota", {"titulo": "Bruno SEGREDO"}, visibilidade="privado")
    esc.sol = sol
    return esc


def pedir(esc: Escritorio, cliente: str = "") -> str:
    return agentes.levar_para(esc.banco, esc.ana, "Projuris", cliente)["url"]


def sql(site: TestClient, base: str, consulta: str) -> list[list]:
    r = site.post(f"{base}/sql", json={"sql": consulta})
    assert r.status_code == 200, r.text
    return r.json()["linhas"]


def test_a_ia_monta_a_exportacao_no_formato_do_outro_sistema(cheio, site):
    tela = views.gerar(cheio.banco, cheio.ana, "importacao")["caminho"]
    assert "Levar para outro sistema" in site.get(tela).text
    r = site.post(f"{tela}/levar", json={"sistema": "https://app.exemplo.com.br", "cliente": ""})
    dito = r.json()["recado"]
    for cuidado in ("nunca passa por esta conversa", "o que já existe", "Com o meu ok", "SQL"):
        assert cuidado in dito
    assert len(dito) < 2_600 and r.headers["cache-control"] == "no-store"
    base = next(x for x in dito.split() if "/agente/" in x)

    guia = site.get(base).text
    assert "- `processo`: id, numero, caso" in guia and "Casos sigilosos que não estão" in guia
    assert "Trazer dados" not in guia and "/acompanhar" not in guia and len(guia) < 7_000
    html = site.get(base, headers={"accept": "text/html"}).text
    assert "Consultar em SQL" in html and "Mandar dados" not in html and "Levei tudo" in html

    consulta = (
        'SELECT p.numero AS "Processo", c.nome AS "Cliente", c.telefone AS "Fone", '
        "json_extract(k.outros, '$.centro') AS \"Centro\" FROM processo p "
        "JOIN caso k ON k.id = p.caso JOIN cliente c ON c.id = k.cliente ORDER BY c.nome"
    )
    r = site.post(f"{base}/sql", json={"sql": consulta, "formato": "csv"})
    assert r.headers["content-type"].startswith("text/csv") and r.content[:3] == b"\xef\xbb\xbf"
    linhas = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))
    # o telefone chega inteiro: "+55" não é fórmula
    assert linhas[:2] == [
        ["Processo", "Cliente", "Fone", "Centro"],
        ["0809999-11.2025.8.20.0001", "Construtora Sol", "+55 84 9", "RN-7"],
    ]
    assert sql(site, base, "SELECT texto FROM andamento") == [["Conclusos"]]


def test_todas_as_tabelas_do_guia_respondem(cheio, site):
    base = pedir(cheio)
    for linha in leitura_sql.esquema():
        tabela, cols = linha.removeprefix("- `").split("`: ")
        citadas = ", ".join(f'"{c}"' for c in cols.split(", "))
        sql(site, base, f"SELECT {citadas} FROM {tabela}")


def test_o_que_nao_pode_sair_nao_esta_la(cheio, site):
    base = pedir(cheio)
    tudo = "".join(
        json.dumps(sql(site, base, f"SELECT * FROM {t}"), ensure_ascii=False)
        for t in (*leitura_sql.TIPOS, *leitura_sql.OUTRAS)
    )
    assert "SEGREDO" not in tudo
    assert "Réu do Sol" in tudo and "Perito solto" in tudo and "Cobrança do Sol" in tudo
    # as tabelas do escritório não existem no banco provisório
    nomes = {x[0] for x in sql(site, base, "SELECT name FROM sqlite_master")}
    assert nomes == {*leitura_sql.TIPOS, *leitura_sql.OUTRAS}


@pytest.mark.parametrize(
    "ruim",
    [
        "DELETE FROM cliente",
        "UPDATE cliente SET nome = 'x'",
        "INSERT INTO cliente (nome) VALUES ('x')",
        "DROP TABLE cliente",
        "CREATE TABLE x (y)",
        "ATTACH DATABASE '/etc/passwd' AS x",
        "PRAGMA database_list",
        "SELECT * FROM pragma_database_list",
        "VACUUM INTO '/tmp/copia.db'",
        "SELECT load_extension('x')",
        "SELECT 1; SELECT 2",
        "BEGIN",
        "SELECT hash FROM token",
        "SELECT hash FROM link",
        "SELECT zeroblob(2000000)",
        "SELECT naoexiste FROM cliente",
        "-- nada",
        "",
    ],
)
def test_so_leitura(cheio, site, ruim):
    r = site.post(f"{pedir(cheio)}/sql", json={"sql": ruim})
    assert r.status_code == 422 and r.json()["mensagem"]
    assert caderno.ler(cheio.banco, cheio.ana, cheio.sol["id"])["campos"]["nome"] == (
        "Construtora Sol"
    )


def test_consulta_sem_fim_para_sozinha_e_resposta_grande_nao_e_cortada_calada(cheio, monkeypatch):
    sem_fim = "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) SELECT {} FROM n"
    monkeypatch.setattr(leitura_sql, "SEGUNDOS", 0.2)
    with db.leitura(cheio.banco) as con:
        with pytest.raises(Invalido, match="passou de"):
            leitura_sql.perguntar(con, cheio.ana, sem_fim.format("count(*)"))
        monkeypatch.setattr(leitura_sql, "SEGUNDOS", 5)
        monkeypatch.setattr(leitura_sql, "MAX_LINHAS", 50)
        with pytest.raises(Invalido, match="passa de 50 linhas"):
            leitura_sql.perguntar(con, cheio.ana, sem_fim.format("x"))
        d = leitura_sql.perguntar(con, cheio.ana, sem_fim.format("x") + " LIMIT 50")
    assert len(d["linhas"]) == 50


def test_no_sistema_de_um_cliente_so_vai_o_que_e_dele(cheio, site):
    r = agentes.levar_para(cheio.banco, cheio.ana, "Projuris", "construtora sol")
    base = r["url"]
    assert "só" in site.get(base).text and "do cliente Construtora Sol" in r["recado"]
    assert sql(site, base, "SELECT nome FROM cliente") == [["Construtora Sol"]]
    assert sql(site, base, "SELECT titulo FROM caso") == [["Cobrança do Sol"]]
    assert len(sql(site, base, "SELECT * FROM processo")) == 1
    assert sql(site, base, "SELECT nome FROM contato") == [["Réu do Sol"]]
    assert len(sql(site, base, "SELECT * FROM ligacao")) == 1
    assert sql(site, base, "SELECT count(*) FROM andamento") == [[1]]
    assert "sigilosos" not in site.get(base).text  # o sigiloso é de outro cliente

    # trocar a chave pela tela dos agentes não abre o resto do escritório
    outro = agentes.ligar(cheio.banco, cheio.ana, r["id"], ["levar"])["url"]
    assert sql(site, outro, "SELECT nome FROM cliente") == [["Construtora Sol"]]
    assert site.get(base).status_code == 404
    with pytest.raises(NaoEncontrado):
        pedir(cheio, "Cliente Que Não Existe")


def test_e_do_socio_e_os_outros_ficam_sabendo(cheio, site):
    with pytest.raises(SemPermissao):
        agentes.levar_para(cheio.banco, cheio.bruno, "Projuris")
    base = pedir(cheio)
    dito = " ".join(conexao.onde_estamos(cheio.banco, cheio.ana)["alertas"])
    assert "liberou os dados do escritório para uma IA levar a Projuris" in dito
    # o endereço de trazer não lê, e o de levar não manda
    trazer = agentes.trazer_de(cheio.banco, cheio.ana, "Projuris")["url"]
    assert site.post(f"{trazer}/sql", json={"sql": "SELECT 1"}).status_code == 403
    assert site.get(f"{base}/acompanhar").status_code == 403
    corpo = {"sistema": "x", "assunto": "clientes", "linhas": [{"cliente.nome": "Z"}]}
    assert site.post(f"{base}/dados", json=corpo).status_code == 403
    # fica escrito o que ela perguntou
    sql(site, base, "SELECT nome\nFROM cliente")
    with db.leitura(cheio.banco) as con:
        x = con.execute("SELECT recado FROM ia_uso WHERE acao = 'consultou'").fetchone()
    assert x["recado"] == "SELECT nome FROM cliente"


def test_a_volta_leva_so_o_que_mudou_e_o_que_parou_aparece(cheio, site):
    base = pedir(cheio)
    assert "Última vez" not in site.get(base).text
    site.post(f"{base}/visita", json={"situacao": "parou", "recado": "pediu a senha"})
    dito = " ".join(conexao.onde_estamos(cheio.banco, cheio.ana)["alertas"])
    assert "não conseguiu levar os dados para Projuris" in dito and "“pediu a senha”" in dito
    site.post(f"{base}/visita", json={"situacao": "feita", "recado": "tudo"})
    dito = " ".join(conexao.onde_estamos(cheio.banco, cheio.ana)["alertas"])
    assert "não conseguiu levar" not in dito
    with db.transacao(cheio.banco) as con:
        con.execute("UPDATE ia_uso SET dia = '2026-01-10'")
    assert "mudada_em >= '2026-01-10'" in site.get(base).text
    # quem leva só vai quando a pessoa pede: o silêncio não vira cobrança
    with db.transacao(cheio.banco) as con:
        con.execute(
            "INSERT INTO ia_uso (pessoa_id, quando, dia, acao) SELECT pessoa_id, quando, "
            "'2026-01-09', 'visitou' FROM ia_uso LIMIT 1"
        )
    dito = " ".join(conexao.onde_estamos(cheio.banco, cheio.ana)["alertas"])
    assert "Não chega notícia" not in dito

    tela = views.gerar(cheio.banco, cheio.ana, "importacao")["caminho"]
    assert "leva para lá" in site.get(tela).text
    (x,) = agentes.acompanhados(cheio.banco, cheio.ana)
    r = site.post(f"{tela}/parar", json={"ia": x["ia_id"]}).json()
    assert "nada mais vai para Projuris" in r["mensagem"]
    assert site.get(base).status_code == 404


async def test_pela_conversa(cheio):
    with servir(cheio) as url:
        async with Client(url, auth=cheio.tokens["ana"]) as ana:
            pede = {"sistema": "Projuris", "levar": "tudo"}
            dito = " ".join(texto(await ana.call_tool("importar", pede)).split())
            assert "Vai tudo do escritório" in dito and "/agente/" in dito
            pede["levar"] = "Construtora Sol"
            dito = " ".join(texto(await ana.call_tool("importar", pede)).split())
            assert "só o que é de Construtora Sol" in dito
            assert "Projuris (leva)" in texto(await ana.call_tool("importar"))


def test_celula_guarda_o_telefone_e_barra_a_formula():
    for bom in ("+55 84 99999-0000", "-12,50", "(84) 9"):
        assert levar.celula(bom) == bom
    for ruim in ("=1+1", "+SUM(A1)", "-cmd|' /C calc'!A0", "@x", "\tx"):
        assert levar.celula(ruim) == "'" + ruim


def test_o_exemplo_pronto_roda_como_foi_escrito(cheio, site):
    base = pedir(cheio)
    guia = site.get(base).text
    corpo = re.search(r"<<'FIM'\n(.*?)\nFIM", guia, re.S)[1]
    r = site.post(f"{base}/sql", content=corpo, headers={"content-type": "application/json"})
    assert r.status_code == 200, r.text
    assert "Processo;Cliente" in r.text and "Construtora Sol" in r.text


def test_pedido_torto_ouve_em_portugues(cheio, site):
    base, tipo = pedir(cheio), {"content-type": "application/json"}
    r = site.post(f"{base}/sql", content='{"sql": "SELECT 1 AS "x""}', headers=tipo)
    assert r.status_code == 422 and "O JSON não abriu" in r.json()["mensagem"]
    assert '\\"' in r.json()["proximo_passo"]
    assert "Faltou `sql`" in site.post(f"{base}/sql", json={}).json()["mensagem"]
    r = site.post(f"{base}/sql", json={"sql": ["segredo"]})
    assert "`sql` veio em formato" in r.json()["mensagem"] and "segredo" not in r.text
