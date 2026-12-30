"""Primeiro acesso: equipe, convite, login da IA, glossário e dados de print ou página (R-120+)."""

import base64
import hashlib
import re
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient

from prumo import conexao, convites, db, escritorio, importacao, markdown, oauth, pessoas, views
from prumo.cli import main as cli
from prumo.config import Config
from prumo.erros import ErroPrumo, Invalido, NaoAutenticado, NaoEncontrado, SemPermissao
from prumo.main import criar_app

CLAUDE = "https://claude.ai/api/mcp/auth_callback"
VERIFICADOR = "v" * 50
DESAFIO = (
    base64.urlsafe_b64encode(hashlib.sha256(VERIFICADOR.encode()).digest()).rstrip(b"=").decode()
)


@pytest.fixture
def site(esc: Escritorio):
    cfg = Config(banco=esc.banco, escritorio="Lima Advogados", url_publica="http://localhost:8000")
    with TestClient(
        criar_app(cfg), base_url="http://localhost:8000", follow_redirects=False
    ) as cliente:
        yield cliente


def convite_de(esc: Escritorio, nome: str) -> str:
    c = convites.convidar(esc.banco, esc.ana, nome, url_publica="http://localhost:8000")
    return urlsplit(c["url"]).path


def comecar_login(site: TestClient, volta: str = CLAUDE) -> tuple[str, str]:
    """O aplicativo se cadastra e pede para entrar: (cadastro dele, tela que a pessoa vê)."""
    app = site.post(
        "/register",
        json={
            "client_name": "Claude",
            "redirect_uris": [volta],
            "token_endpoint_auth_method": "none",
        },
    )
    assert app.status_code == 201, app.text
    ident = app.json()["client_id"]
    r = site.get(
        "/authorize",
        params={
            "client_id": ident,
            "redirect_uri": volta,
            "response_type": "code",
            "code_challenge": DESAFIO,
            "code_challenge_method": "S256",
            "state": "abc",
        },
    )
    assert r.status_code == 302, r.text
    return ident, urlsplit(r.headers["location"]).path


def conectar(site: TestClient, codigo: str, volta: str = CLAUDE) -> dict:
    ident, tela = comecar_login(site, volta)
    pagina = site.get(tela)
    assert "Conectar o Claude" in pagina.text
    r = site.post(tela, data={"codigo": codigo})
    if r.status_code != 303:
        return {"recusa": r}
    return terminar_login(site, ident, r, volta)


def terminar_login(site: TestClient, ident: str, r, volta: str = CLAUDE) -> dict:
    q = parse_qs(urlsplit(r.headers["location"]).query)
    assert r.headers["location"].startswith(volta) and q["state"] == ["abc"]
    troca = {
        "grant_type": "authorization_code",
        "client_id": ident,
        "code": q["code"][0],
        "redirect_uri": volta,
        "code_verifier": VERIFICADOR,
    }
    t = site.post("/token", data=troca)
    assert t.status_code == 200, t.text
    assert site.post("/token", data=troca).status_code == 401  # o código vale uma vez
    return {**t.json(), "client_id": ident}


def renovar(site: TestClient, c: dict, token: str) -> httpx.Response:
    return site.post(
        "/token",
        data={"grant_type": "refresh_token", "client_id": c["client_id"], "refresh_token": token},
    )


# ---------------------------------------------------------------- convite e login


def test_do_convite_a_ia_conectada(esc: Escritorio, site: TestClient):
    caminho = convite_de(esc, "Bruno")
    pagina = site.get(caminho)
    assert "Olá, Bruno" in pagina.text and "http://localhost:8000/mcp" in pagina.text
    assert "frame-ancestors" in pagina.headers["content-security-policy"]
    site.get(caminho)  # a prévia do WhatsApp não gasta o convite

    codigo = site.post(f"{caminho}/codigo", json={"nivel": "total"}).json()["codigo"]
    c = conectar(site, codigo.lower().replace("-", " "))  # como a pessoa digitar
    ator = pessoas.autenticar(esc.banco, c["access_token"], "ia")
    assert (ator.nome, ator.papel, ator.escopo) == ("Bruno Costa", "advogado", "total")

    # nem o código nem o convite servem de novo
    assert site.get(caminho).status_code == 404
    assert conectar(site, codigo)["recusa"].status_code == 422
    bruno = next(p for p in convites.equipe(esc.banco, esc.ana) if p["nome"] == "Bruno Costa")
    assert "Claude" in bruno["apps"]
    with db.leitura(esc.banco) as con:
        guardado = str(
            [tuple(x) for t in ("token", "renovacao") for x in con.execute(f"SELECT * FROM {t}")]
        )
    assert c["access_token"] not in guardado and c["refresh_token"] not in guardado


def test_sem_login_o_app_descobre_onde_entrar(site: TestClient):
    r = site.post("/mcp", json={}, headers={"Accept": "application/json, text/event-stream"})
    assert r.status_code == 401
    onde = re.search(r'resource_metadata="([^"]+)"', r.headers["www-authenticate"]).group(1)
    recurso = site.get(urlsplit(onde).path).json()
    assert recurso["resource"] == "http://localhost:8000/mcp"
    meta = site.get("/.well-known/oauth-authorization-server").json()
    assert meta["registration_endpoint"].endswith("/register")
    assert meta["code_challenge_methods_supported"] == ["S256"]


def test_codigo_novo_vence_o_anterior_e_errado_nao_passa(esc: Escritorio, site: TestClient):
    caminho = convite_de(esc, "Carla")
    velho = site.post(f"{caminho}/codigo", json={"nivel": "total"}).json()["codigo"]
    novo = site.post(f"{caminho}/codigo", json={"nivel": "total"}).json()["codigo"]
    r = conectar(site, velho)["recusa"]
    assert r.status_code == 422 and "não vale" in r.text
    assert conectar(site, novo)["access_token"]


def test_qualquer_ia_pede_e_a_pessoa_confere_o_endereco(site: TestClient, esc: Escritorio):
    for ruim in (
        "http://claude.ai/cb",  # sem cifra
        "javascript://x/%0aalert(1)",
        "data:text/html,x",
        "https://claude.ai@golpe.com/cb",
    ):
        r = site.post(
            "/register", json={"redirect_uris": [ruim], "token_endpoint_auth_method": "none"}
        )
        assert r.status_code == 400, ruim
    for boa in ("https://grok.com/cb", "http://127.0.0.1:3333/cb", "cursor://anysphere/cb"):
        assert oauth._permitido(boa)
    # quem se diz Claude, mas não é, aparece com o endereço de verdade
    for volta, onde in (
        ("https://claude.ai.golpe.com/cb", "claude.ai.golpe.com"),
        ("http://localhost:3333/cb", "um programa neste computador"),
    ):
        app = site.post(
            "/register",
            json={
                "client_name": "Claude",
                "redirect_uris": [volta],
                "token_endpoint_auth_method": "none",
            },
        ).json()
        r = site.get(
            "/authorize",
            params={
                "client_id": app["client_id"],
                "redirect_uri": volta,
                "response_type": "code",
                "code_challenge": DESAFIO,
                "code_challenge_method": "S256",
            },
        )
        pagina = site.get(urlsplit(r.headers["location"]).path).text
        assert "Confira antes" in pagina and f"<b>{onde}</b>" in pagina
        assert "Conectar o Claude</h1>" not in pagina


def test_ia_se_conecta_sozinha_com_o_codigo_da_pessoa(esc: Escritorio, site: TestClient):
    caminho = convite_de(esc, "Bruno")
    r = site.post(f"{caminho}/codigo", json={"nivel": "total"}).json()
    assert r["codigo"] in r["recado"] and "/conectar" in r["recado"]
    pedido = {"codigo": r["codigo"], "programa": "Hermes"}
    c = site.post("/conectar", json=pedido)
    assert c.status_code == 200 and c.headers["cache-control"] == "no-store"
    assert pessoas.autenticar(esc.banco, c.json()["token"], "ia").nome == "Bruno Costa"
    # uma vez só, e o convite se encerra junto
    assert site.post("/conectar", json=pedido).status_code == 422
    assert site.post(f"{caminho}/codigo", json={"nivel": "total"}).status_code == 404
    assert "Hermes" in next(
        p["apps"] for p in convites.equipe(esc.banco, esc.ana) if p["nome"] == "Bruno Costa"
    )
    convites.tirar_acesso(esc.banco, esc.ana, "Bruno")
    with pytest.raises(NaoAutenticado):
        pessoas.autenticar(esc.banco, c.json()["token"], "ia")


def test_renovacao_troca_o_token_e_copia_derruba(esc: Escritorio, site: TestClient):
    caminho = convite_de(esc, "Bruno")
    c = conectar(site, site.post(f"{caminho}/codigo", json={"nivel": "total"}).json()["codigo"])
    d = renovar(site, c, c["refresh_token"]).json()
    assert pessoas.autenticar(esc.banco, d["access_token"], "ia").nome == "Bruno Costa"
    # a resposta se perdeu na rede: tentar de novo logo em seguida funciona
    assert renovar(site, c, c["refresh_token"]).status_code == 200
    with db.transacao(esc.banco) as con:
        con.execute(
            "UPDATE renovacao SET trocada_em = '2020-01-01T00:00:00+00:00' "
            "WHERE trocada_em IS NOT NULL"
        )
    assert renovar(site, c, c["refresh_token"]).status_code == 401
    with pytest.raises(NaoAutenticado):
        pessoas.autenticar(esc.banco, d["access_token"], "ia")
    assert renovar(site, c, d["refresh_token"]).status_code == 401


def test_acesso_vencido_nao_entra(esc: Escritorio, site: TestClient):
    caminho = convite_de(esc, "Bruno")
    c = conectar(site, site.post(f"{caminho}/codigo", json={"nivel": "total"}).json()["codigo"])
    with db.transacao(esc.banco) as con:
        con.execute(
            "UPDATE token SET expira_em = '2020-01-01T00:00:00+00:00' WHERE expira_em IS NOT NULL"
        )
    with pytest.raises(NaoAutenticado):
        pessoas.autenticar(esc.banco, c["access_token"], "ia")
    assert renovar(site, c, c["refresh_token"]).status_code == 200


def test_tirar_acesso_derruba_tudo(esc: Escritorio, site: TestClient):
    caminho = convite_de(esc, "Bruno")
    c = conectar(site, site.post(f"{caminho}/codigo", json={"nivel": "total"}).json()["codigo"])
    outro = convite_de(esc, "Bruno")
    link = views.gerar(esc.banco, esc.bruno, "caixa")["caminho"]
    tela = views.gerar(esc.banco, esc.ana, "equipe", validade_horas=8)["caminho"]
    assert "Bruno Costa" in site.get(tela).text
    r = site.post(f"{tela}/tirar", json={"id": esc.bruno.pessoa_id})
    assert "não entra mais" in r.json()["mensagem"]
    for token in (c["access_token"], esc.tokens["bruno"]):
        with pytest.raises(NaoAutenticado):
            pessoas.autenticar(esc.banco, token, "ia")
    assert renovar(site, c, c["refresh_token"]).status_code == 401
    assert site.get(outro).status_code == site.get(link).status_code == 404
    with pytest.raises(Invalido):
        convites.tirar_acesso(esc.banco, esc.ana, "Ana")


def test_tela_da_equipe_convida(esc: Escritorio, site: TestClient):
    tela = views.gerar(esc.banco, esc.ana, "equipe")["caminho"]
    pagina = site.get(tela).text
    assert "data-permissoes" in pagina and "inclusive os casos sigilosos" in pagina
    assert "Quero adicionar uma IA" in pagina and "Copiar pedido" in pagina
    r = site.post(f"{tela}/convidar", json={"id": esc.eva.pessoa_id}).json()
    assert "Eva" in r["mensagem"] and r["url"] in r["mensagem"]
    assert r["whatsapp"].startswith("https://wa.me/?text=Oi")
    assert site.get(urlsplit(r["url"]).path).status_code == 200
    # o link da caixa, que circula mais, não abre a equipe
    pessoal = views.gerar(esc.banco, esc.ana, "caixa")["caminho"].split("/")[2]
    assert site.get(f"/equipe/{pessoal}").status_code == 404
    for quem in (esc.bruno, esc.dora):
        with pytest.raises(SemPermissao):
            views.gerar(esc.banco, quem, "equipe")
        with pytest.raises(SemPermissao):
            convites.convidar(esc.banco, quem, "Eva")
    with pytest.raises(Invalido):
        views.gerar(esc.banco, esc.ana, "convite")


def test_token_para_programa_sem_login(esc: Escritorio, site: TestClient):
    caminho = convite_de(esc, "Dora")
    token = site.post(f"{caminho}/token", json={"nivel": "total"}).json()["token"]
    assert pessoas.autenticar(esc.banco, token, "ia").nome == "Dora Melo"
    assert site.post(f"{caminho}/token", json={"nivel": "total"}).status_code == 404


# ---------------------------------------------------------------- equipe pela conversa


def test_montar_a_equipe_mostra_antes_e_grava_depois(esc: Escritorio):
    lista = [
        {"nome": "Maria Alves", "papel": "Estagiária", "email": "maria@teste.adv.br"},
        {"nome": "bruno costa", "papel": "sócio", "oab": "OAB/RN 2.002"},
        {"nome": "Carla Dias"},
    ]
    d = escritorio.montar_equipe(esc.banco, esc.ana, lista)
    assert [x["situacao"] for x in d["itens"]] == ["nova", "muda", "igual"]
    assert any("sigilosos" in a for a in d["alertas"])
    with db.leitura(esc.banco) as con:
        assert len(pessoas.listar(con)) == 7  # nada gravado
    escritorio.montar_equipe(esc.banco, esc.ana, lista, confirmar=True)
    with db.leitura(esc.banco) as con:
        gente = {p["nome"].lower(): p for p in pessoas.listar(con)}
    assert gente["maria alves"]["papel"] == "estagiario"
    assert (gente["bruno costa"]["papel"], gente["bruno costa"]["oab"]) == ("socio", "RN 2002")
    assert gente["bruno costa"]["id"] == esc.bruno.pessoa_id
    # repetir não duplica
    d = escritorio.montar_equipe(esc.banco, esc.ana, lista, confirmar=True)
    assert {x["situacao"] for x in d["itens"]} == {"igual"}


@pytest.mark.parametrize(
    "lista",
    [
        [{"nome": "Ana Lima", "papel": "advogado"}],  # ficaria sem sócio
        [{"nome": "Zeca", "papel": "agente"}],
        [{"nome": "Zeca"}],
        [{"nome": "Zeca", "papel": "advogado", "oab": "12345"}],
        [{"nome": "Zeca", "papel": "advogado", "senha": "x"}],
        [{"nome": "Zeca", "papel": "advogado"}, {"nome": "zeca", "papel": "advogado"}],
        [{"nome": "Zeca", "papel": "advogado", "email": "zeca"}],
        [],
    ],
)
def test_equipe_recusa_o_que_nao_entende(esc: Escritorio, lista: list):
    with pytest.raises(Invalido):
        escritorio.montar_equipe(esc.banco, esc.ana, lista, confirmar=True)
    with db.leitura(esc.banco) as con:
        assert len(pessoas.listar(con)) == 7


def test_so_socio_monta(esc: Escritorio):
    for quem in (esc.bruno, esc.dora, esc.robo):
        with pytest.raises(SemPermissao):
            escritorio.montar_equipe(esc.banco, quem, [{"nome": "X", "papel": "socio"}], True)
        with pytest.raises(SemPermissao):
            escritorio.situacao(esc.banco, quem)


def test_oab_como_se_escreve():
    for t in ("RN 1234", "OAB/RN 1.234", "1234-RN", "rn1234", "OAB RN nº 01234"):
        assert escritorio.ler_oab(t) == "RN 1234", t
    assert escritorio.ler_oab("") is None


def test_o_que_falta_montar(esc: Escritorio):
    abertura = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.ana), "Lima")
    assert "Passo de agora (1 de 5): Seus processos" in abertura and "Primeira" in abertura
    d = escritorio.situacao(esc.banco, esc.ana)
    assert [e["id"] for e in d["etapas"] if e["pronta"]] == ["equipe"]
    conexao.registrar(
        esc.banco, esc.ana, "termo", campos={"termo": "push", "significa": "publicação do DJEN"}
    )
    escritorio.pular(esc.banco, esc.ana, "ferramentas")
    escritorio.pular(esc.banco, esc.ana, "rotinas")
    for etapa in ("sistema", "planilha", "ias"):
        escritorio.pular(esc.banco, esc.ana, etapa)
    escritorio.pular(esc.banco, esc.ana, "publicacoes")
    escritorio.pular(esc.banco, esc.ana, "modelos")
    escritorio.pular(esc.banco, esc.ana, "pastas")
    escritorio.pular(esc.banco, esc.ana, "copia")
    d = conexao.onde_estamos(esc.banco, esc.ana)
    assert d["montagem"] == [] and not d["primeira_vez"]
    # a palavra da casa chega à IA de todos; a montagem, só à do sócio
    bruno = conexao.onde_estamos(esc.banco, esc.bruno)
    assert "push" in markdown.onde_estamos(bruno, "Lima") and bruno["montagem"] == []


def test_termo_privado_nao_vai_para_os_outros(esc: Escritorio):
    conexao.registrar(
        esc.banco,
        esc.bruno,
        "termo",
        campos={"termo": "abacaxi", "significa": "caso difícil"},
        visibilidade="privado",
    )
    assert conexao.onde_estamos(esc.banco, esc.carla)["termos"] == []


# ---------------------------------------------------------------- print e página salva


def test_print_transcrito_passa_pela_conferencia(esc: Escritorio):
    tabela = (
        "Processo;Cliente;Advogado\n"
        "0801234-56.2025.8.20.0001;João da Silva;Bruno Costa\n"
        "0801234-65.2025.8.20.0001;Maria Souza;Bruno Costa\n"
    )
    d = importacao.transcrever(esc.banco, esc.ana, "print do PJe", tabela)
    assert d["resultado"]["linhas"] == 2 and d["situacao"] == "espera"
    assert any("confira" in a for a in d["avisos"])
    # dígito trocado na leitura entra, com o alerta e a pergunta a quem responde (R-403)
    assert d["resultado"]["entram"] == 2
    assert any("dígito que não confere" in a["texto"] for a in d["resultado"]["alertas"])
    with pytest.raises(SemPermissao):
        importacao.transcrever(esc.banco, esc.bruno, "print", tabela)
    with pytest.raises(Invalido):
        importacao.transcrever(esc.banco, esc.ana, "print", " ")


def test_pagina_salva_do_tribunal(esc: Escritorio, tmp_path):
    from prumo import planilha

    pagina = """<html><head><style>td{}</style><script>var x="<td>não</td>"</script></head><body>
    <table><tr><td><h1>Painel</h1>
      <table><thead><tr><th>Processo</th><th>Cliente</th><th>Advogado</th></tr></thead><tbody>
        <tr><td><a href="#">0801234-56.2025.8.20.0001</a></td><td>João<br>da Silva</td>
            <td>Bruno Costa</td></tr>
        <tr><td colspan="2">sem número</td><td>Bruno Costa</td></tr>
      </tbody></table></td></tr></table></body></html>"""
    import io

    arq = planilha.Planilha("painel.html", io.BytesIO(pagina.encode()))
    d = importacao.trazer(esc.banco, esc.ana, "PJe", arq)
    assert [c["nome"] for c in d["colunas"]] == ["Processo", "Cliente", "Advogado"]
    assert d["resultado"]["linhas"] == 2
    assert "João da Silva" in d["colunas"][1]["exemplos"]
    vazia = planilha.Planilha("x.html", io.BytesIO(b"<div>nada</div>"))
    with pytest.raises(Invalido, match="print"):
        importacao.trazer(esc.banco, esc.ana, "PJe", vazia)


# ---------------------------------------------------------------- começar do zero


def test_comecar_pela_linha_de_comando(tmp_path, capsys):
    banco = str(tmp_path / "novo.db")
    assert cli(["--banco", banco, "comecar", "--nome", "Ana Lima", "--oab", "RN 1"]) == 0
    assert "/convite/" in capsys.readouterr().out
    assert cli(["--banco", banco, "comecar", "--nome", "Outra"]) == 1
    assert "já tem sócio" in capsys.readouterr().err
    assert cli(["--banco", banco, "convite", "--pessoa", "ana"]) == 0


def test_tela_de_conexao_vencida(esc: Escritorio, site: TestClient):
    assert site.get("/entrar/nada").status_code == 404
    with pytest.raises(NaoEncontrado):
        oauth.quem_pede(esc.banco, "nada")
    assert issubclass(NaoEncontrado, ErroPrumo)
