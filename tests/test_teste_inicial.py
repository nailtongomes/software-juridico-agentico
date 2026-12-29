"""O teste com até 50 contas: máquinas do diário, código do dia, teste cego por link, o caminho da
IA e o que melhorar (R-474 a R-482)."""

import json
import re
import threading
from datetime import date
from pathlib import Path

import httpx
import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_diario import Falso, item, oab
from test_esteira import prazos, publicar
from test_mcp import servir

from prumo import (
    caderno,
    chegou,
    cli,
    conferencia,
    contas,
    db,
    diario,
    diretrizes,
    ensaio,
    escritorios,
    laboratorio,
    maquina,
    maquinas,
    medidas,
    mestre,
    producao,
    rastro,
    rede,
    rodada,
    sorteio,
    trabalho,
    wiki,
)
from prumo.config import Config
from prumo.erros import Invalido, NaoEncontrado
from prumo.main import criar_app
from prumo.relogio import hoje

CHAVE = "chave-das-maquinas-do-teste"
CNJ = "https://cnj.exemplo"


@pytest.fixture(autouse=True)
def descansadas(monkeypatch):
    monkeypatch.setattr(maquinas.Revezar, "_descanso", {})
    monkeypatch.setattr(medidas, "_onde_guardar", [])


@pytest.fixture
def cfg(tmp_path) -> Config:
    c = Config(
        _env_file=None,
        escritorios=tmp_path / "todos",
        url_publica="https://prumo.example",
        contas=2,
        responsavel="N3 Wizards",
        contato="contato@example.com",
    )
    mestre.migrar(c.mestre)
    return c


# ---------------------------------------------------------------- máquinas (R-474, R-475)


class Rede:
    """A internet: cada máquina e o CNJ respondem o que o teste mandar."""

    def __init__(self, **status: int) -> None:
        self.status, self.pedidos = status, []

    def __call__(self, r: httpx.Request) -> httpx.Response:
        quem = r.url.host.split(".")[0]
        self.pedidos.append((quem, r))
        status = self.status.get(quem, 200)
        if status == 0:
            raise httpx.ConnectError("caiu")
        corpo = {"status": "success", "count": 0, "items": []}
        return httpx.Response(status, json=corpo if status == 200 else {})

    def quem(self) -> list[str]:
        return [q for q, _ in self.pedidos]


def com_maquinas(cfg: Config, falsa: Rede, quantas: int = 2) -> diario.Cnj:
    urls = ",".join(f"https://m{n}.example" for n in range(1, quantas + 1))
    dele = cfg.model_copy(update={"djen_url": CNJ, "maquinas": urls, "maquinas_chave": CHAVE})
    return diario.do_servidor(dele, httpx.MockTransport(falsa), lambda _: None)


def test_as_maquinas_se_revezam_e_o_servidor_nao_consulta(cfg):
    falsa = Rede()
    cnj = com_maquinas(cfg, falsa)
    for _ in range(4):
        assert cnj.por_oab("RN 1", hoje(), hoje()) == []
    assert sorted(falsa.quem()) == ["m1", "m1", "m2", "m2"]
    _, r = falsa.pedidos[0]
    assert r.headers["authorization"] == f"Bearer {CHAVE}" and r.url.path == maquina.CONSULTA
    assert maquina.endereco(r.url.raw_path.decode())  # o que o Prumo pede, a máquina aceita


@pytest.mark.parametrize("status", [0, 403, 429, 500, 401])
def test_a_que_falha_descansa_e_a_seguinte_atende(cfg, status):
    falsa = Rede(m1=status)
    cnj = com_maquinas(cfg, falsa)
    for _ in range(6):
        cnj.responde()
    assert falsa.quem().count("m1") == 1 and "cnj" not in falsa.quem()
    ditos = {(x["quem"], x["resultado"]) for x in maquinas.contas(cfg.mestre, "")}
    assert ("máquina 2", "serviu") in ditos and any(q == "máquina 1" for q, _ in ditos)
    assert "example" not in str(ditos)  # o endereço da máquina não vai para a medida


def test_sem_maquina_que_sirva_o_servidor_tenta_e_o_erro_e_o_de_sempre(cfg):
    falsa = Rede(m1=403, m2=0, cnj=403)
    cnj = com_maquinas(cfg, falsa)
    with pytest.raises(diario.Bloqueado):
        cnj.responde()
    assert falsa.quem()[-1] == "cnj"
    _, direto = falsa.pedidos[-1]
    assert "authorization" not in direto.headers  # a chave é das máquinas, e não do CNJ


def test_o_arquivo_do_caderno_nao_passa_pela_maquina(cfg, tmp_path):
    dia = date(2026, 3, 11)

    def responder(r: httpx.Request) -> httpx.Response:
        if r.url.host == "arquivos.exemplo":
            assert "authorization" not in r.headers
            return httpx.Response(200, content=b"zip")
        assert r.url.host == "m1.example"
        return httpx.Response(200, json={"url": "https://arquivos.exemplo/x"})

    arquivo = com_maquinas(cfg, responder, 1).caderno("TJRN", dia, tmp_path)
    assert arquivo.read_bytes() == b"zip"


@pytest.mark.parametrize("url", ["http://maquina.example.com", "ftp://x", "maquina:8200"])
def test_a_chave_nao_viaja_aberta(url):
    with pytest.raises(ValueError, match="https"):
        Config(_env_file=None, maquinas=url, maquinas_chave=CHAVE)


def test_na_rede_de_casa_vale_http_e_sem_chave_nao_vale():
    casa = "http://coletor:8200, http://192.168.0.7:8200/"
    c = Config(_env_file=None, maquinas=casa, maquinas_chave=CHAVE)
    assert c.maquinas == "http://coletor:8200,http://192.168.0.7:8200"
    with pytest.raises(ValueError, match="nova-chave"):
        Config(_env_file=None, maquinas="https://m.example")


@pytest.mark.parametrize(
    "caminho",
    [
        "/",
        "/api/v1/comunicacao",
        "/api/v1/comunicacao?url=https://outro",
        "/api/v1/comunicacao?numeroOab=1&url=x",
        "/api/v1/caderno/TJRN/2026-01-02/D/../../../x",
        "/api/v1/caderno/TJRN/2026-01-02/D%2f..",
        "//outro.example/api/v1/comunicacao?numeroOab=1",
        "https://outro.example/api/v1/comunicacao?numeroOab=1",
    ],
)
def test_a_maquina_nao_e_um_proxy(caminho):
    assert maquina.endereco(caminho) is None


@pytest.fixture
def ligada(monkeypatch):
    monkeypatch.setattr(maquina, "PAUSA", 0)
    servidor = maquina.servir(CHAVE, 0)
    t = threading.Thread(target=servidor.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{servidor.server_port}"
    servidor.shutdown()
    servidor.server_close()


def test_a_maquina_responde_o_que_o_cnj_disse_e_so_com_a_chave(ligada, monkeypatch, capsys):
    vistos = []

    def consultar(url):
        vistos.append(url)
        return 200, b'{"status": "success", "count": 0, "items": []}'

    monkeypatch.setattr(maquina, "consultar", consultar)
    busca = f"{ligada}/api/v1/comunicacao?numeroOab=99001&ufOab=RN"
    assert httpx.get(f"{ligada}/saude").json() == {"ok": True}
    assert httpx.get(busca).status_code == 401
    assert httpx.get(busca, headers={"Authorization": "Bearer outra"}).status_code == 401
    assert not vistos
    certo = {"Authorization": f"Bearer {CHAVE}"}
    assert httpx.get(busca, headers=certo).json()["status"] == "success"
    assert vistos == [f"{maquina.CNJ}/api/v1/comunicacao?numeroOab=99001&ufOab=RN"]
    assert httpx.get(f"{ligada}/outro", headers=certo).status_code == 404
    assert httpx.post(busca, headers=certo).status_code == 501
    assert "99001" not in capsys.readouterr().out  # a OAB não fica no registro da máquina
    assert maquinas.conferir(ligada, CHAVE) == ""
    assert maquinas.conferir(ligada, "errada") == "chave errada"


def test_a_maquina_roda_sozinha_so_com_o_python():
    fonte = Path(maquina.__file__).read_text("utf-8")
    assert not re.search(r"^(from|import) (prumo|httpx)", fonte, re.M)
    with pytest.raises(SystemExit, match="20 letras"):
        maquina.servir("curta")


def test_conferir_diz_de_cada_maquina(cfg):
    dele = cfg.model_copy(
        update={"maquinas": "https://m1.example,https://m2.example", "maquinas_chave": CHAVE}
    )
    um, dois = conferencia.das_maquinas(dele, httpx.MockTransport(Rede(m2=403)))
    assert um.situacao == "ok" and dois.situacao == "aviso" and "recusou" in dois.texto


# ---------------------------------------------------------------- o código do dia (R-476)


def test_o_codigo_muda_todo_dia_e_so_le(cfg, monkeypatch):
    site = TestClient(criar_app(cfg, com_mestre=True))
    assert site.get("/medidas").status_code == 404

    def ler(c, onde="/medidas"):
        return site.get(onde, headers={"Authorization": f"Bearer {c}"}).status_code

    monkeypatch.setattr(mestre, "agora", lambda: "2026-03-10T15:00:00+00:00")
    monkeypatch.setattr(mestre, "hoje", lambda: date(2026, 3, 10))
    ontem = mestre.codigo_do_dia(cfg.mestre)
    assert ler(ontem) == 200 and ler(ontem, "/medidas/testes") == 200
    assert mestre.codigo_do_dia(cfg.mestre) == ontem
    monkeypatch.setattr(mestre, "hoje", lambda: date(2026, 3, 11))
    monkeypatch.setattr(mestre, "agora", lambda: "2026-03-11T05:00:00+00:00")  # 2h da manhã
    assert ler(ontem) == 200
    monkeypatch.setattr(mestre, "agora", lambda: "2026-03-11T12:00:00+00:00")
    novo = mestre.codigo_do_dia(cfg.mestre)
    assert novo != ontem and ler(ontem) == 404 and ler(novo) == 200
    assert mestre.codigo_do_dia(cfg.mestre, trocar=True) != novo and ler(novo) == 404
    chave = mestre.nova_chave(cfg.mestre)
    assert ler(chave) == 404 and site.get(f"/mestre/{novo}").status_code == 404
    assert mestre.codigo_do_dia(cfg.mestre) in site.get(f"/mestre/{chave}").text


# ---------------------------------------------------------------- o caminho da IA (R-477)


async def test_de_escritorio_de_verdade_so_sai_a_ordem_das_ferramentas(esc: Escritorio):
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["ana"]) as ia:
            await ia.call_tool("buscar", {"texto": "Maria das Dores"})
            for nome, dados in (("buscar", {"Joaquim": 1}), ("apagar_Joaquim", {"Joaquim": 1})):
                with pytest.raises(Exception, match="."):
                    await ia.call_tool(nome, dados)
    um, dois, tres = rastro.ler(esc.banco)
    assert um["ferramenta"] == "buscar" and um["dados"] == ["texto"] and um["deu"] == "certa"
    assert dois["dados"] == ["(outro)"] and tres["ferramenta"] == "(outra)"
    dito = (esc.banco.parent / rastro.ARQUIVO).read_text()
    assert not re.search("Maria|Joaquim|Ana|resposta", dito)
    assert producao.de_um(esc.banco)["chamadas"] == [um, dois, tres]


def test_o_arquivo_do_caminho_nao_cresce_sem_fim(esc: Escritorio, monkeypatch):
    monkeypatch.setattr(rastro, "MAX_REAL", 2_000)
    for i in range(100):
        rastro.anotar(esc.banco, esc.ana, "buscar", {}, set(), True, "certa", "", i)
    assert (esc.banco.parent / rastro.ARQUIVO).stat().st_size < 2_500
    assert rastro.ler(esc.banco)[-1]["ms"] == 99


# ---------------------------------------------------------------- o teste cego (R-478 a R-480)


@pytest.mark.parametrize("semente", [f"s{i}" for i in range(40)])
def test_cada_sorteio_e_inteiro(semente):
    d = sorteio.sortear(semente, date(2026, 12, 29))
    assert d == sorteio.sortear(semente, date(2026, 12, 29))
    nomes = [v for k, v in d.items() if k.endswith("_nome")]
    assert len({n.split()[0] for n in nomes}) == len(nomes)  # ninguém se confunde com ninguém
    assert not [v for v in d.values() if isinstance(v, str) and re.search(r"[{}]", v)]
    texto = rodada._pedido(False, **d, ia="IA", url="U", link="L", chaves="C")
    assert not re.search(r"\{\w+\}", texto)
    itens = sorteio.publicacoes(semente, date(2026, 12, 29))
    assert {x["_o_que"] for x in itens} >= {n for n, _ in sorteio.UMA_DE_CADA}
    assert [x["data_disponibilizacao"] for x in itens] == sorted(
        x["data_disponibilizacao"] for x in itens
    )


def test_o_pedido_nao_muda_de_tema_nem_traz_resposta():
    texto = (Path(rodada.__file__).parent / "teste-cego.txt").read_text("utf-8")
    numeros = [int(n) for n in re.findall(r"^P(\d+)\.", texto, re.M)]
    assert numeros == [1, 2, 20, 21, 22, 3, 4, 5, *range(6, 20)]
    assert "certo quando" not in texto.lower()
    d = sorteio.sortear("x", date(2026, 12, 29))
    curto = rodada._pedido(True, **d, ia="IA", url="U", link="L", chaves="C")
    assert {int(n) for n in re.findall(r"^P(\d+)\.", curto, re.M)} == rodada.CURTA
    assert "PARTE 4" not in curto and "## Achados" in curto and "PARTE 1" in curto


def dentro(cfg: Config, codigo: str) -> Path:
    return cfg.escritorios / codigo / escritorios.BANCO


def nova_conta(cfg: Config, d: dict, quem: str = "livia") -> dict:
    p = contas.Pedido(f"Escritório de {d[quem]}", d[f"{quem}_nome"], d[f"{quem}_oab"], "", True)
    return contas.criar(cfg, p, "ia", na_fila=True)


@pytest.fixture
def teste(cfg):
    [x] = rodada.criar(cfg, ["Grok"])
    with db.leitura(cfg.mestre) as con:
        linha = con.execute("SELECT * FROM teste").fetchone()
    return x, sorteio.sortear(linha["semente"], rodada._desde(linha)), linha["codigo"]


def test_a_equipe_nasce_com_os_nomes_sorteados_e_nenhum_dos_de_sempre(cfg, teste):
    _, d, codigo = teste
    achados = set()
    antigos = re.compile(rf"\b({'|'.join(map(re.escape, d['trocas']))})\b")
    novos = set(" ".join(d["trocas"].values()).split())
    with db.leitura(dentro(cfg, codigo)) as con:
        for (tabela,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE '%busca_%'"
        ).fetchall():
            for linha in con.execute(f"SELECT * FROM {tabela}"):
                for v in tuple(linha):
                    if isinstance(v, str):
                        achados |= {a for a in antigos.findall(v) if a not in novos}
        assert con.execute("SELECT 1 FROM pessoa WHERE nome = ?", (d["ana_nome"],)).fetchone()
        busca = con.execute(
            "SELECT count(*) FROM nota_busca WHERE nota_busca MATCH ?", (d["obra"],)
        ).fetchone()[0]
    assert not achados and busca  # e a busca acha pelo nome novo


def test_o_teste_inteiro_pelo_endereco(cfg, teste):
    x, d, codigo = teste
    site = TestClient(criar_app(cfg, com_mestre=True))
    caminho = x["link"].removeprefix("https://prumo.example")
    texto = site.get(caminho).text
    assert d["ana_nome"] in texto and x["link"] in texto and "Bearer CHAVE" in texto
    # o escritório novo entra mesmo com a porta cheia, e não gasta vaga
    for i in range(cfg.contas):
        contas.criar(cfg, contas.Pedido("E", f"Pessoa Real{i}", f"RN {i + 1}", "", True))
    feito = nova_conta(cfg, d)
    assert feito["situacao"] == "criada" and contas.porta(cfg).vagas == 0
    banco = dentro(cfg, feito["codigo"])
    # e lê o diário inventado, sem sair do servidor
    with db.leitura(banco) as con:
        p = con.execute("SELECT * FROM pessoa").fetchone()
    ator = rodada_ator(p)
    dele = escritorios.config_de(cfg, feito["codigo"])
    r = diario.buscar(banco, ator, dele)
    assert r["novas"] >= 9 and not r["falhas"], r
    assert diario.buscar(banco, ator, dele)["novas"] == 0
    # o relatório volta pelo mesmo link
    assert site.post(caminho, content="curto").status_code == 422
    assert "Recebido" in site.post(caminho, content="## Ficha\n" + "x" * 300).text
    assert site.get("/teste/outra").status_code == 404
    codigo_hoje = {"Authorization": f"Bearer {mestre.codigo_do_dia(cfg.mestre)}"}
    dito = site.get("/medidas/testes/1", headers=codigo_hoje).json()
    assert dito["relatorio"].startswith("## Ficha") and len(dito["escritorios"]) == 2
    assert dito["publicacoes"][0]["_dias"] and "pedido" not in dito
    assert not re.search(r"prumo_\w{20}", json.dumps(dito))  # nenhuma chave
    lista = site.get("/medidas/testes", headers=codigo_hoje).json()
    assert lista[0]["entregou_em"] and lista[0]["lido_em"]
    # e nada disto entra na conta do que melhorar
    d_ = producao.de_todos(cfg)
    assert [e["laboratorio"] for e in d_["escritorios"]].count(True) == 2


def rodada_ator(p):
    from prumo.acesso import Ator

    return Ator(p["id"], p["nome"], p["papel"], "total", "ia")


def test_oab_de_teste_so_vale_para_quem_foi_sorteado(cfg, teste):
    for i in range(cfg.contas):
        contas.criar(cfg, contas.Pedido("E", f"Pessoa Real{i}", f"RN {i + 1}", "", True))
    with pytest.raises(Invalido, match="acabaram"):
        contas.criar(cfg, contas.Pedido("E", "Esperta Demais", "RN 990000", "", True))


def test_um_teste_nao_ve_a_rede_do_outro_nem_a_de_verdade(cfg, teste):
    _, d, equipe = teste
    livia, tadeu = nova_conta(cfg, d)["codigo"], nova_conta(cfg, d, "tadeu")["codigo"]
    [_] = rodada.criar(cfg, ["Muse"])
    grupos = {c: laboratorio.grupo(dentro(cfg, c)) for c in escritorios.codigos(cfg)}
    assert grupos[livia] == grupos[tadeu] == grupos[equipe] == 2
    assert sorted(set(grupos.values())) == [2, 3]
    assert "laboratorio.grupo" in Path(rede.__file__).read_text()


def test_limpar_so_apaga_o_que_e_do_teste(cfg, teste):
    _, d, equipe = teste
    real = contas.criar(cfg, contas.Pedido("De Verdade", "Pessoa Real", "RN 1", "", True))["codigo"]
    livia = nova_conta(cfg, d)["codigo"]
    # a marca copiada para a pasta de outro escritório não vale
    marca = dentro(cfg, livia).with_name(ensaio.FICHA)
    dentro(cfg, real).with_name(ensaio.FICHA).write_text(marca.read_text())
    assert not ensaio.ficha(dentro(cfg, real)) and laboratorio.grupo(dentro(cfg, real)) == 0
    assert "Nada foi apagado" in rodada.limpar(cfg)
    assert len(escritorios.codigos(cfg)) == 3
    rodada.limpar(cfg, confirmar=True)
    assert escritorios.codigos(cfg) == [real]
    assert rodada.listar(cfg)[0]["limpo_em"] and rodada.limpar(cfg) == "Não há teste para limpar."


def test_quem_recomeca_recebe_os_mesmos_nomes(cfg, teste):
    _, d, codigo = teste
    banco = dentro(cfg, codigo)
    with db.leitura(banco) as con:
        p = con.execute("SELECT * FROM pessoa WHERE papel = 'socio'").fetchone()
    laboratorio.recomecar(banco, rodada_ator(p), True)
    with db.leitura(banco) as con:
        nomes = {x["nome"] for x in con.execute("SELECT nome FROM pessoa")}
    assert d["ana_nome"] in nomes and "Ana Lima" not in nomes


def test_comandos_da_rodada(cfg, monkeypatch, capsys):
    monkeypatch.setattr(cli, "config", lambda: cfg)
    assert cli.main(["rodada", "--ias", "Grok, Muse", "--curta"]) == 0
    dito = capsys.readouterr().out
    assert dito.count("https://prumo.example/teste/") == 2
    assert cli.main(["rodada"]) == 0 and "ninguém abriu" in capsys.readouterr().out
    assert cli.main(["rodada", "--limpar"]) == 0 and "Nada foi" in capsys.readouterr().out
    assert cli.main(["medidas"]) == 0
    assert mestre.codigo_do_dia(cfg.mestre) in capsys.readouterr().out
    assert cli.main(["maquina", "--nova-chave"]) == 0
    assert "PRUMO_MAQUINAS_CHAVE=" in capsys.readouterr().out


# ---------------------------------------------------------------- aprender com o desfeito (R-481)


def test_o_que_o_escritorio_mais_desfaz_vem_com_aviso(esc: Escritorio, tmp_path):
    _, _, processo = esc.caso_completo(polo="ativo")
    textos = [f"SENTENÇA {i}. Julgo procedente o pedido." for i in range(4)]
    pubs = [publicar(esc, processo, t) for t in textos]
    chegou.validar(esc.banco, esc.dora, pubs[:3], "prazo")
    for p in prazos(esc):
        trabalho.conferir(esc.banco, esc.ana, p["id"], certo=False, motivo="Não cabe recurso.")
    chegou.validar(esc.banco, esc.dora, pubs[3:], "prazo")
    [x] = chegou.ver_esteira(esc.banco, esc.ana)["a_validar"]
    assert "3 de 4 como este foram desfeitos" in x["antes"]
    d = producao.de_todos(Config(banco=esc.banco, mestre=tmp_path / "m.db", _env_file=None))
    assert any("sentença ou acórdão" in m and "3 de 4" in m for m in d["melhorar"])


def test_data_trocada_conta_e_acerto_nao_vira_elogio(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    chegou.validar(esc.banco, esc.dora, [publicar(esc, processo)], "prazo")
    [p] = prazos(esc)
    v = caderno.ler(esc.banco, esc.ana, p["id"])["versao"]
    caderno.atualizar(
        esc.banco, esc.ana, p["id"], v, {"data_fatal": "2099-01-05", "motivo_da_data": "outra"}
    )
    with db.leitura(esc.banco) as con:
        assert medidas.acertos(con) == {medidas.SEM_DUVIDA: {"cadastrado": 1, "mudou": 1}}
    [x] = chegou.ver_esteira(esc.banco, esc.ana)["a_validar"]
    assert x["antes"] == ""


# ---------------------------------------------------------------- diretrizes (R-482)


async def test_a_diretriz_chega_a_todas_as_ias_e_sai_quando_vence(esc: Escritorio, tmp_path):
    do_mestre = tmp_path / "mestre.db"
    assuntos = tuple(wiki.ASSUNTOS)
    diretrizes.gravar(do_mestre, assuntos, "O Projudi pede certificado.", "", "TJMA", "ato 1/2026")
    diretrizes.gravar(do_mestre, assuntos, "Leia o texto inteiro.", "Publicações")
    velha = diretrizes.gravar(do_mestre, assuntos, "Já passou.", "geral", vale_ate=str(hoje()))
    with db.transacao(do_mestre) as con:
        con.execute("UPDATE diretriz SET vale_ate = '2020-01-01' WHERE n = ?", (velha["n"],))
    with servir(esc, Config(banco=esc.banco, mestre=do_mestre, _env_file=None)) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as ia:

            async def ler(nome):
                return (await ia.call_tool("tipos", {"tipo": nome})).content[0].text

            assert "certificado" in await ler("tj-ma")
            assert "certificado" in await ler("tjma") and "ato 1/2026" in await ler("TJMA")
            pagina = await ler("publicacoes")
            assert "Leia o texto inteiro" in pagina and "não ordem" in pagina.replace(
                "e não", "não"
            )
            assert "certificado" not in pagina
            todas = await ler("diretrizes")
            assert "certificado" in todas and "Já passou" not in todas
            assert "Leia o texto inteiro" in await ler("intimações")
            assert "Diretrizes" not in await ler("casa")
            assert "Nada registrado sobre TJSP" in await ler("tjsp")
            indice = (await ia.call_tool("tipos")).content[0].text
            assert "**diretrizes**" in indice


@pytest.mark.parametrize(
    "campos",
    [
        {"texto": ""},
        {"texto": "x" * 601},
        {"texto": "x", "assunto": "inventado"},
        {"texto": "x", "tribunal": "o de lá"},
        {"texto": "x", "vale_ate": "2020-01-01"},
        {"texto": "x", "desde": "ontem"},
    ],
)
def test_diretriz_torta_nao_entra(tmp_path, campos):
    with pytest.raises(Invalido):
        diretrizes.gravar(tmp_path / "m.db", tuple(wiki.ASSUNTOS), **campos)
    assert diretrizes.valendo(tmp_path / "m.db") == []


async def test_a_ia_de_quem_hospeda_escreve_e_tira(cfg):
    from prumo import porta_mestre

    async with Client(porta_mestre.criar_mcp(cfg)) as ia:

        async def chamar(nome, **dados):
            return (await ia.call_tool(nome, dados)).content[0].text

        assert "valendo" in await chamar("diretrizes", texto="Use o roteiro.", fonte="https://x")
        assert "1. Use o roteiro" in await chamar("diretrizes")
        site = TestClient(criar_app(cfg, com_mestre=True))
        assert "Use o roteiro" in site.get("/diretrizes").text
        assert "Tirada" in await chamar("diretrizes", tirar=1)
        assert "Nenhuma" in await chamar("diretrizes")
        assert "/teste/" in await chamar("rodada", ias=["Hermes"], curta=True)
        assert "Hermes" in await chamar("rodada")
    with pytest.raises(NaoEncontrado):
        diretrizes.tirar(cfg.mestre, 99)


def test_servidor_de_um_escritorio_so_nao_faz_rodada(esc: Escritorio, tmp_path):
    with pytest.raises(Invalido, match="de um só"):
        rodada.criar(Config(banco=esc.banco, mestre=tmp_path / "m.db", _env_file=None), ["Grok"])


def test_o_diario_de_verdade_segue_pelo_mesmo_caminho(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    dele = Config(banco=esc.banco, djen_url=CNJ, _env_file=None)
    cnj = diario.do_servidor(dele, httpx.MockTransport(Falso({"2002": [item(1)]})), lambda _: None)
    assert diario.coletar(esc.banco, cnj)["novas"] == 1
