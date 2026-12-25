"""Captura que não falha: histórico de 5 anos, plano B fora do servidor e robô (R-130 a R-133)."""

import json
import subprocess
import sys
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest
from conftest import Escritorio
from test_diario import HOJE, NOSSO, Falso, dia, item, oab, publicacoes, zipado  # noqa: F401
from test_mcp import servir

from pauta import caderno, captura, conexao, db, diario, importacao, views
from pauta.config import Config
from pauta.erros import Conflito, Invalido, SemPermissao

ANTIGO = "2024-11-05"


@pytest.fixture
def no_ar(esc: Escritorio):
    with servir(esc) as endereco:
        yield endereco


def janelas(esc: Escritorio) -> list[dict]:
    with db.leitura(esc.banco) as con:
        return captura.janelas(con)


# ---------------------------------------------------------------- histórico


def test_historico_cobre_cinco_anos_sem_buraco(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    captura.pedir_historico(esc.banco, esc.ana)
    with db.leitura(esc.banco) as con:
        x = con.execute("SELECT de, ate FROM diario_historico ORDER BY de").fetchall()
    dias = [tuple(datetime.fromisoformat(d) for d in linha) for linha in x]
    assert dias[0][0] <= datetime(2021, 3, 12)
    assert all(a[1] + timedelta(days=1) == b[0] for a, b in zip(dias, dias[1:], strict=False))
    # emenda com o dia a dia
    diaria = janelas(esc)[0]
    assert diaria["tipo"] == "dia"
    assert dias[-1][1] + timedelta(days=1) == datetime.fromisoformat(diaria["de"])
    # pedir de novo não refaz; OAB nova entra sozinha
    assert captura.pedir_historico(esc.banco, esc.ana)["novas"] == []
    oab(esc, esc.carla, "RN 3003")
    assert captura.pedir_historico(esc.banco, esc.ana)["novas"] == ["RN 3003"]


def test_historico_acha_processos_sem_encher_a_caixa(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    captura.pedir_historico(esc.banco, esc.ana)
    alvo = next(j for j in _todas(esc) if j["de"] <= ANTIGO <= j["ate"])
    dois = [{"nome": "JOSÉ", "polo": "A"}, {"nome": "BANCO", "polo": "P"}]
    itens = [
        item(1, numero=NOSSO, data_disponibilizacao=ANTIGO),
        item(2, numero=NOSSO, data_disponibilizacao=ANTIGO, destinatarios=dois),
        item(3, "Tramita em segredo de justiça.", data_disponibilizacao=ANTIGO, destinatarios=dois),
        {"id": 4},
    ]
    corpo = {k: alvo[k] for k in ("oab", "de", "ate")}
    r = captura.receber(esc.banco, esc.dora, **corpo, itens=itens, total=4)
    assert r["novas"] == 3 and publicacoes(esc) == []
    r = captura.receber(esc.banco, esc.dora, **corpo, itens=itens, total=4)
    assert r["novas"] == 0
    d = captura.processos(esc.banco, esc.dora)
    assert (d["processos"], d["ativos"], d["sem_cliente"], d["estranhas"]) == (2, 2, 1, 1)
    assert d["restritos"] == 1 and d["quem"] == []  # em segredo de justiça: só o sócio
    d = captura.processos(esc.banco, esc.ana)
    assert {p["nome"] for p in d["quem"]} < {"JOSÉ", "BANCO"} and len(d["quem"]) == 1

    # vira importação comum: o de cliente certo entra, o duvidoso espera a pessoa
    imp = captura.trazer_processos(esc.banco, esc.ana)
    mapa = {c["nome"]: c["destino"] for c in imp["colunas"]}
    assert mapa["Número do processo"] == "processo.numero"
    assert mapa["Nome do cliente"] == "cliente.nome"
    assert mapa["Órgão julgador"] == "processo.orgao"
    assert mapa["Segredo de justiça"] == "caso.sigiloso"
    assert mapa["Advogado responsável"] == "caso.responsavel"
    if imp["faltam"]:
        importacao.ajustar(esc.banco, esc.ana, imp["id"], None, {"controlador": esc.dora.pessoa_id})
    importacao.gravar(esc.banco, esc.ana, imp["id"])
    with db.leitura(esc.banco) as con:
        nomes = [x["titulo"] for x in con.execute("SELECT titulo FROM nota WHERE tipo = 'cliente'")]
        numeros = [
            x["titulo"] for x in con.execute("SELECT titulo FROM nota WHERE tipo = 'processo'")
        ]
    assert nomes == ["MARIA DE TESTE"] and numeros == [NOSSO]
    with pytest.raises(SemPermissao):
        captura.trazer_processos(esc.banco, esc.dora)


def _todas(esc: Escritorio) -> list[dict]:
    with db.leitura(esc.banco) as con:
        return [dict(x) for x in con.execute("SELECT * FROM diario_historico")]


# ---------------------------------------------------------------- entrega por fora do servidor


def test_entrega_vale_como_leitura_e_tira_o_alerta(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    diario.coletar(esc.banco, Falso(status=403).cnj())
    alerta = conexao.onde_estamos(esc.banco, esc.ana)["alertas"][0]
    assert "computador" in alerta and "comunica.pje.jus.br" in alerta
    j = janelas(esc)[0]
    corpo = {k: j[k] for k in ("oab", "de", "ate")}
    with pytest.raises(Invalido, match="3 publicações e chegaram 1"):
        captura.receber(esc.banco, esc.dora, **corpo, itens=[item(1)], total=3)
    assert janelas(esc) == [j]  # incompleta: continua pendente
    r = captura.receber(esc.banco, esc.dora, **corpo, itens=[item(1)], total=1)
    assert r["novas"] == 1 and janelas(esc) == []
    assert not conexao.onde_estamos(esc.banco, esc.ana)["alertas"]


def test_entrega_recusa_o_que_nao_e_do_escritorio(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    certo = {"oab": "RN 2002", "de": "2026-03-01", "ate": "2026-03-12", "itens": [], "total": 0}
    for muda in ({"oab": "SP 9"}, {"ate": "2026-03-13"}, {"de": "ontem"}):
        with pytest.raises(Invalido):
            captura.receber(esc.banco, esc.dora, **{**certo, **muda})
    for quem in (esc.bruno, esc.eva, esc.robo):
        with pytest.raises(SemPermissao):
            captura.receber(esc.banco, quem, **certo)
        with pytest.raises(SemPermissao):
            views.gerar(esc.banco, quem, "diario")


def test_buraco_na_entrega_nao_avanca(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    diario.cobrir(esc.banco, "OAB RN 2002", HOJE - timedelta(days=9))
    captura.receber(esc.banco, esc.dora, "RN 2002", "2026-03-10", "2026-03-12", [], 0)
    assert janelas(esc)[0]["de"] == "2026-03-01"


@pytest.fixture
def cnj_local():
    """Um CNJ de mentira numa porta desta máquina."""
    respostas: dict = {"status": 200, "itens": {}, "cadernos": {}, "pedidos": []}

    class Porta(BaseHTTPRequestHandler):
        def do_GET(self):
            if "/caderno/" in self.path:
                return self.caderno()
            q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
            respostas["pedidos"].append(q)
            todos = [
                x
                for x in respostas["itens"].get(q["numeroOab"], [])
                if q["dataDisponibilizacaoInicio"]
                <= x["data_disponibilizacao"]
                <= q["dataDisponibilizacaoFim"]
            ]
            ini = (int(q["pagina"]) - 1) * 100
            corpo = {"status": "success", "count": len(todos), "items": todos[ini : ini + 100]}
            self.send_response(respostas["status"])
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(corpo).encode())

        def caderno(self):
            if self.path.endswith(".zip"):
                corpo = respostas["cadernos"][self.path.rsplit("/", 1)[1][:-4]]
            else:
                chave = "-".join(self.path.split("/")[-3:-1]).replace("-", "_", 1)
                if chave not in respostas["cadernos"]:
                    self.send_error(404)
                    return
                url = respostas["url"].replace("comunicacao", f"caderno/{chave}.zip")
                corpo = json.dumps({"url": url}).encode()
            self.send_response(respostas["status"])
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *a):
            pass

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Porta)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    respostas["url"] = f"http://127.0.0.1:{servidor.server_port}/api/v1/comunicacao"
    yield respostas
    servidor.shutdown()


def _rodar_coletor(esc: Escritorio, mcp: str, cnj: str, tmp_path) -> subprocess.CompletedProcess:
    import httpx

    caminho = views.gerar(esc.banco, esc.dora, "diario")["caminho"]
    base = mcp.removesuffix("/mcp")
    texto = httpx.get(f"{base}{caminho}/coletor.py").text
    assert f'{caminho}"' in texto and "__PAUTA__" not in texto
    publico = texto[texto.index("PAUTA = ") :].split("\n", 1)[0]
    texto = texto.replace(publico, f'PAUTA = "{base}{caminho}"')
    texto = texto.replace("https://comunicaapi.pje.jus.br/api/v1/comunicacao", cnj)
    texto = texto.replace("time.sleep(1)", "time.sleep(0)")
    arquivo = tmp_path / "coletor.py"
    arquivo.write_text(texto)
    return subprocess.run(
        [sys.executable, "-I", str(arquivo)], capture_output=True, text=True, timeout=50
    )


def test_coletor_no_computador_do_advogado(esc: Escritorio, no_ar: str, cnj_local, tmp_path):
    """O script de verdade, baixado do Pauta e rodado em outro processo."""
    oab(esc, esc.bruno, "RN 2002")
    captura.pedir_historico(esc.banco, esc.ana)
    cnj_local["itens"]["2002"] = [
        *(item(i, f"Intimação de número {i}, com texto próprio.") for i in range(120)),
        item(900, numero=NOSSO, data_disponibilizacao=ANTIGO),
    ]
    r = _rodar_coletor(esc, no_ar, cnj_local["url"], tmp_path)
    assert r.returncode == 0, r.stderr
    assert "121 publicações novas" in r.stdout
    assert janelas(esc) == [] and len(publicacoes(esc)) == 120
    assert captura.processos(esc.banco, esc.ana)["processos"] == 2  # o antigo e o de agora


def test_coletor_recusado_explica(esc: Escritorio, no_ar: str, cnj_local, tmp_path):
    oab(esc, esc.bruno, "RN 2002")
    cnj_local["status"] = 403
    r = _rodar_coletor(esc, no_ar, cnj_local["url"], tmp_path)
    assert r.returncode == 1 and "VPN" in r.stderr and "Traceback" not in r.stderr
    assert janelas(esc)
    # e o Pauta fica sabendo na hora, sem esperar o dia seguinte (R-162)
    alerta = conexao.onde_estamos(esc.banco, esc.ana)["alertas"][0]
    assert "o computador de Dora não conseguiu" in alerta and "VPN" in alerta


def test_coletor_le_os_cadernos_sem_revelar_processo(esc: Escritorio, no_ar, cnj_local, tmp_path):
    """A segunda busca também sai do computador: o servidor recusado nunca a faria."""
    oab(esc, esc.bruno, "RN 2002")
    esc.caso_completo(sigiloso=True)
    diario.vigiar(esc.banco, esc.dora, "Sol", r"construtora\s+sol\b", "CONSTRUTORA SOL")
    ninguem = [("9", "SP")]
    cnj_local["cadernos"]["TJRN_2026-03-11"] = zipado(
        [item(1, numero=NOSSO, oabs=ninguem), item(2, "Nada nosso.", oabs=ninguem)],
        [
            item(3, "Advogado: Bruno (OAB/RN nº 2.002). Vista.", oabs=[]),
            item(4, "<p>Cite-se a Construtóra <b>Sol</b> S/A.</p>", oabs=ninguem),
        ],
    )
    diario.coletar(esc.banco, Falso(status=403).cnj())
    with db.leitura(esc.banco) as con:
        assert "cadernos dos tribunais também não" in diario.alertas(con)[0]
        assert len(diario.alertas(con)) == 1  # um alerta por causa, não um por fonte
        enviado = captura.procura(con)
    assert enviado["cadernos"][0] == {"tribunal": "TJRN", "dia": "2026-03-11"}
    assert "".join(c for c in NOSSO if c.isdigit()) not in json.dumps(enviado)
    # quem lê só pela OAB, pelo navegador, ainda é lembrado da segunda busca
    captura.receber(esc.banco, esc.dora, "RN 2002", "2026-01-26", "2026-03-12", [], 0)
    with db.leitura(esc.banco) as con:
        assert "caderno inteiro de TJRN" in diario.alertas(con)[0]
    r = _rodar_coletor(esc, no_ar, cnj_local["url"], tmp_path)
    assert r.returncode == 0, r.stderr
    assert "Caderno TJRN de 2026-03-11: 3 novas" in r.stdout
    assert {p["achada_por"] for p in publicacoes(esc)} == {
        "processo da carteira",
        "OAB RN 2002 no texto",
        "busca “Sol”",
    }
    d = diario.situacao(esc.banco, esc.ana)
    assert d["alertas"] == [] and d["entrega"]["nome"] == esc.dora.nome
    # o de hoje ainda não saiu: segue pendente, sem alarme
    with db.leitura(esc.banco) as con:
        assert captura.cadernos(con) == [{"tribunal": "TJRN", "dia": "2026-03-12"}]


def test_dois_computadores_ao_mesmo_tempo_nao_repetem(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    itens = [item(i, "O mesmo despacho em todos.") for i in range(20)]
    for i, x in enumerate(itens):
        x["numeroprocessocommascara"] = f"08{i:05d}-11.2025.8.20.0001"
    r: list[dict] = []

    def entregar():
        r.append(
            captura.receber(esc.banco, esc.dora, "RN 2002", "2026-03-10", "2026-03-12", itens, 20)
        )

    juntos = [threading.Thread(target=entregar) for _ in range(3)]
    for t in juntos:
        t.start()
    for t in juntos:
        t.join()
    assert sum(x["novas"] for x in r) == 20 == len(publicacoes(esc))


def test_caderno_recusa_o_que_nao_e_da_casa_e_nao_pula_dia(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    esc.caso_completo()
    diario.cobrir(esc.banco, "caderno TJRN", HOJE - timedelta(days=3))  # segunda
    for quem, certo in ((esc.bruno, SemPermissao), (esc.dora, Invalido)):
        with pytest.raises(certo):
            captura.receber_caderno(esc.banco, quem, "TJSP", "2026-03-11", [])
    captura.receber_caderno(esc.banco, esc.dora, "TJRN", "2026-03-11", [])
    with db.leitura(esc.banco) as con:
        assert [x["dia"] for x in captura.cadernos(con)][0] == "2026-03-10"
    r = captura.receber_caderno(esc.banco, esc.dora, "TJRN", "2026-03-10", [{"texto": 1}, 7])
    assert r["conferir"] == 1 and not r["falhas"]  # vai para “Chegou” e o dia conta como lido
    assert diario.situacao(esc.banco, esc.ana)["fontes"][-1]["coberta_ate"] == "2026-03-10"
    captura.receber_caderno(esc.banco, esc.dora, "TJRN", "2026-03-10", [], publicado=False)
    fonte = next(f for f in diario.situacao(esc.banco, esc.ana)["fontes"] if "TJRN" in f["chave"])
    assert fonte["coberta_ate"] == "2026-03-10" and "sem caderno em 10/03" in fonte["aviso"]


def test_link_do_computador_vale_enquanto_e_usado(esc: Escritorio, no_ar: str):
    import httpx

    base = no_ar.removesuffix("/mcp")
    pessoal = views.gerar(esc.banco, esc.dora, "caixa")["caminho"].split("/")[2]
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET oab = 'RN 2002' WHERE id = ?", (esc.bruno.pessoa_id,))
    # do link pessoal dá para buscar pelo navegador, mas o que fica no computador é outro
    assert httpx.get(f"{base}/diario/{pessoal}").status_code == 200
    assert httpx.get(f"{base}/diario/{pessoal}/coletor.py").status_code == 404
    comando = httpx.post(f"{base}/diario/{pessoal}/preparar").json()["comando"]
    token = comando.split("/diario/")[1].split("/")[0]
    assert token != pessoal and pessoal not in comando
    texto = httpx.get(f"{base}/diario/{token}/instalar.ps1").text
    assert f"/diario/{token}'" in texto and "Register-ScheduledTask" in texto
    quase = (datetime.now(UTC) + timedelta(hours=1)).isoformat(timespec="seconds")
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE link SET expira_em = ?", (quase,))
    for t in (token, pessoal):
        httpx.get(f"{base}/diario/{t}/janelas").raise_for_status()
    assert views.expira_em(esc.banco, token) > quase == views.expira_em(esc.banco, pessoal)
    pagina = httpx.get(f"{base}/v/{pessoal}/caixa").text
    assert f"/diario/{pessoal}" not in pagina  # nada parado: sem botão
    diario.coletar(esc.banco, Falso(status=403).cnj())
    assert f"/diario/{pessoal}" in httpx.get(f"{base}/v/{pessoal}/caixa").text


async def test_pelo_mcp(esc: Escritorio, no_ar: str):
    from fastmcp import Client

    oab(esc, esc.bruno, "RN 2002")
    async with Client(no_ar, auth=esc.tokens["ana"]) as ana:
        texto = (await ana.call_tool("diario", {"ler": "cinco_anos"})).content[0].text
        assert "Na fila" in texto
        texto = (await ana.call_tool("diario", {"ler": "pelo_computador"})).content[0].text
        assert "/coletor.py" in texto and "com o ok" in texto.lower()
        assert "Histórico" in (await ana.call_tool("diario", {})).content[0].text


# ---------------------------------------------------------------- o robô


def test_robo_le_uma_vez_por_dia_e_insiste_quando_falha(esc: Escritorio, monkeypatch):
    oab(esc, esc.bruno, "RN 2002")
    falso = Falso()
    ditos: list[str] = []
    robo = captura.Robo(esc.banco, falso.cnj(), "07:00", "nenhum", ditos.append)
    inicio = datetime(2026, 3, 12, 15, 0)
    robo.passo(inicio)  # ao ligar
    for minutos in range(1, 600, 30):
        robo.passo(inicio + timedelta(minutes=minutos))
    assert len(falso.pedidos) == 1
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-13")
    falso.status = 500
    manha = datetime(2026, 3, 13, 7, 0)
    robo.passo(manha)
    tentativas = len(falso.pedidos)
    robo.passo(manha + timedelta(minutes=30))
    assert len(falso.pedidos) == tentativas  # espera uma hora
    falso.status = 200
    robo.passo(manha + timedelta(minutes=61))
    robo.passo(manha + timedelta(minutes=200))
    assert len(falso.pedidos) == tentativas + 1


def test_robo_recusado_nao_insiste_e_a_falha_aparece(esc: Escritorio, monkeypatch):
    oab(esc, esc.bruno, "RN 2002")
    captura.pedir_historico(esc.banco, esc.ana)
    falso = Falso(status=403)
    robo = captura.Robo(esc.banco, falso.cnj(), "07:00", "nenhum", lambda m: None)
    for horas in range(12):
        robo.passo(datetime(2026, 3, 12, 8, 0) + timedelta(hours=horas))
    assert len(falso.pedidos) == 2  # uma vez o dia, uma vez o histórico
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-17")
    with db.leitura(esc.banco) as con:
        assert any("últimos 5 anos parou" in a for a in diario.alertas(con))


def test_erro_inesperado_do_robo_vira_alerta_e_some(esc: Escritorio):
    ditos: list[str] = []
    robo = captura.Robo(esc.banco, Falso().cnj(), "07:00", "nenhum", ditos.append)
    inicio = datetime(2026, 3, 12, 8, 0)
    robo.passo(inicio)  # ninguém tem OAB: antes só aparecia no registro do servidor
    alerta = conexao.onde_estamos(esc.banco, esc.ana)["alertas"][0]
    assert "não rodou" in alerta and "OAB" in alerta and "OAB" in ditos[0]
    oab(esc, esc.bruno, "RN 2002")
    robo.passo(inicio + timedelta(hours=2))
    assert not conexao.onde_estamos(esc.banco, esc.ana)["alertas"]


def test_robo_anda_com_o_historico_e_retoma(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    captura.pedir_historico(esc.banco, esc.ana)
    falso = Falso()
    robo = captura.Robo(esc.banco, falso.cnj(), "07:00", "nenhum", lambda m: None)
    momento = datetime(2026, 3, 12, 8, 0)
    for i in range(4):
        robo.passo(momento + timedelta(minutes=i))
    assert janelas(esc) == []
    with pytest.raises(Invalido):
        captura.Robo(esc.banco, falso.cnj(), "meio-dia", "")


def test_uma_vez_por_dia_e_o_padrao():
    assert Config().diario_horas == "07:00"


# ---------------------------------------------------------------- e-mail, agenda e Drive


def test_o_mesmo_evento_nao_entra_duas_vezes(esc: Escritorio):
    campos = {
        "o_que": "Reunião",
        "quando": "2026-03-20T10:00",
        "dono": esc.bruno.pessoa_id,
        "id_externo": "agenda:abc",
    }
    caderno.registrar(esc.banco, esc.bruno, "compromisso", campos)
    with pytest.raises(Conflito, match="já foi trazido"):
        caderno.registrar(esc.banco, esc.bruno, "compromisso", campos)
    # a mesma reunião na agenda de outra pessoa é outro compromisso
    caderno.registrar(esc.banco, esc.carla, "compromisso", {**campos, "dono": esc.carla.pessoa_id})
    email = {"resumo": "Cliente mandou o contrato", "id_externo": "email:1"}
    caderno.registrar(esc.banco, esc.bruno, "chegada", email)
    with pytest.raises(Conflito):
        caderno.registrar(esc.banco, esc.dora, "chegada", email)
