"""A rede de advogados: perfil, busca e contato direto (R-428 a R-433)."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from test_escritorios import URL, Casa, mcp

from prumo import (
    caderno,
    db,
    escritorios,
    laboratorio,
    markdown,
    mestre,
    pessoas,
    predio,
    rede,
)
from prumo.config import Config
from prumo.erros import ErroPrumo, Invalido, NaoEncontrado, SemPermissao

PERFIL = {
    "oab": "RN 1234",
    "cidades": "natal - rn; Parnamirim/RN",
    "servicos": ["audiência", "despacho com o juiz"],
    "contato": "rita@silva.adv.br",
}


@pytest.fixture
def cfg(tmp_path) -> Config:
    return Config(escritorios=tmp_path / "e", url_publica=URL, _env_file=None)


@pytest.fixture
def dois(cfg) -> tuple[Casa, Casa]:
    return (
        Casa(cfg, "Silva Advogados", "Rita Silva", "Zenóbio Fragoso"),
        Casa(cfg, "Souza e Souza", "Hugo Souza", "Quitéria Bandeira"),
    )


@pytest.fixture
def site(cfg, dois):
    with TestClient(predio.criar(cfg), base_url=URL, follow_redirects=False) as cliente:
        yield cliente


def perfil(casa: Casa, ator=None, **campos):
    onde = {"central": casa.cfg.mestre, "escritorio": casa.cfg.escritorio, "url": URL}
    return rede.perfil(casa.banco, ator or casa.ator, campos, **onde)


def publicar(casa: Casa, ator=None, **mais):
    return perfil(casa, ator, **{**PERFIL, **mais, "confirmar": True})


def procurar(casa: Casa, texto="", **filtros):
    return rede.procurar(casa.banco, casa.ator, texto, filtros, central=casa.cfg.mestre, url=URL)


def tarefas(casa: Casa):
    achados = caderno.buscar(casa.banco, casa.ator, tipo="tarefa")["itens"]
    return [caderno.ler(casa.banco, casa.ator, x["id"]) for x in achados]


def colega(casa: Casa, nome: str, papel: str):
    p = pessoas.criar_pessoa(casa.banco, nome, papel, f"{nome.split()[0].lower()}@x.adv.br")
    return pessoas.autenticar(casa.banco, pessoas.criar_token(casa.banco, p["id"]), "ia")


def no_central(casa: Casa, sql: str, *p):
    with db.transacao(casa.cfg.mestre, sem_teto=True) as con:
        return con.execute(sql, p).fetchall()


# ---------------------------------------------------------------- o perfil


def test_mostra_antes_e_so_publica_com_o_ok(dois):
    rita, hugo = dois
    d = perfil(rita)
    assert d["estado"] == "rascunho" and d["nome"] == "Rita Silva"  # já vem o que a casa sabe
    assert {"servicos", "contato", "cidades"} <= set(d["falta"])
    assert "Pergunte à pessoa o que falta" in markdown.meu_perfil(d)
    d = perfil(rita, **PERFIL)
    assert d["estado"] == "rascunho" and not d["falta"]
    assert d["cidades"] == ["Natal/RN", "Parnamirim/RN"]
    dito = markdown.meu_perfil(d)
    assert "Ainda não publicado" in dito and "sem passar pelo Prumo" in dito
    assert not procurar(hugo)["itens"]
    d = publicar(rita)
    assert d["estado"] == "publicado" and d["link"].startswith(f"{URL}/rede/")
    (achado,) = procurar(hugo)["itens"]
    assert achado["nome"] == "Rita Silva"
    # muda só o que veio, e o link continua o mesmo
    d2 = perfil(rita, areas=["trabalhista"], confirmar=True)
    assert d2["servicos"] == PERFIL["servicos"] and d2["link"] == d["link"]
    assert perfil(rita, retirar=True)["estado"] == "retirado"
    assert not procurar(hugo)["itens"]


def test_o_que_o_perfil_nao_leva(dois):
    rita, _ = dois
    for ruim, dito in (
        ({"apresentacao": "Audiência por R$ 150"}, "preço"),
        ({"apresentacao": "faço por 200 reais"}, "preço"),
        ({"servicos": ["audiência a R$ 90"]}, "preço"),
        ({"apresentacao": "Veja https://site.com"}, "contato"),
        ({"apresentacao": "Atuei no caso de Zenóbio Fragoso"}, "Zenóbio Fragoso"),
        ({"apresentacao": "Processo 0801234-56.2025.8.20.0001"}, "número de processo"),
        ({"cidades": ["Natal"]}, "estado"),
        ({"cidades": ["Natal/XX"]}, "estado"),
        ({"estrelas": 5}, "estrelas"),
        ({"tipo": "banca"}, "De quem"),
        ({"contato": ""}, "contato"),
        ({"apresentacao": "x" * 401}, "400"),
    ):
        with pytest.raises(Invalido) as erro:
            publicar(rita, **ruim)
        assert dito in erro.value.como_texto(), ruim


def test_quem_publica(dois):
    rita, hugo = dois
    lia, bia = colega(rita, "Lia Prado", "advogado"), colega(rita, "Bia Reis", "secretaria")
    eva = colega(rita, "Eva Maia", "estagiario")
    assert publicar(rita, lia, oab="RN 99")["nome"] == "Lia Prado"
    for quem in (bia, eva):
        with pytest.raises(SemPermissao):
            publicar(rita, quem)
    with pytest.raises(SemPermissao, match="sócio"):
        publicar(rita, lia, tipo="escritorio")
    # a IA que só prepara mostra, e não publica (R-271)
    assert perfil(rita, replace(lia, escopo="prepara"), areas=["cível"])["estado"] == "rascunho"
    for ordem in ("confirmar", "retirar", "trocar_link"):
        with pytest.raises(SemPermissao):
            perfil(rita, replace(lia, escopo="prepara"), **{ordem: True})
    casa = publicar(rita, tipo="escritorio", oab="")
    assert casa["nome"] == "Silva Advogados" and casa["tipo_dito"] == "Escritório"
    # a casa tem um perfil só: virou equipe, é o mesmo
    assert publicar(rita, tipo="equipe", oab="")["id"] == casa["id"]
    assert len(procurar(hugo)["itens"]) == 2


def test_quem_saiu_some_e_o_da_casa_fica(dois):
    rita, hugo = dois
    lia = colega(rita, "Lia Prado", "advogado")
    publicar(rita, lia)
    publicar(rita, tipo="escritorio", oab="")
    with db.transacao(rita.banco) as con:
        con.execute("UPDATE pessoa SET ativo = 0 WHERE id = ?", (lia.pessoa_id,))
    assert [x["nome"] for x in procurar(hugo)["itens"]] == ["Silva Advogados"]
    # suspenso volta com o perfil; quem saiu, não fica nem no banco de quem hospeda
    aviso = rita.banco.parent / escritorios.SUSPENSO
    aviso.write_text("teste")
    rede.lembrar(rita.cfg.mestre)
    assert len(no_central(rita, "SELECT 1 FROM perfil")) == 2
    aviso.unlink()
    rede.lembrar(rita.cfg.mestre)
    assert len(no_central(rita, "SELECT 1 FROM perfil")) == 1


def test_escritorio_suspenso_ou_apagado_sai_da_rede(cfg, dois):
    rita, hugo = dois
    publicar(rita)
    escritorios.suspender(cfg, rita.codigo, "teste")
    assert not procurar(hugo)["itens"]
    (rita.banco.parent / escritorios.SUSPENSO).unlink()
    assert procurar(hugo)["itens"]
    mestre.esquecer(cfg.mestre, rita.codigo, rita.banco)
    assert not no_central(rita, "SELECT 1 FROM perfil")


# ---------------------------------------------------------------- procurar


def test_acha_pela_cidade_pelo_servico_e_por_video(dois):
    rita, hugo = dois
    lia = colega(rita, "Lia Prado", "advogado")
    publicar(rita)
    publicar(rita, lia, cidades=["PE"], servicos=["sustentação oral"], virtual=True)

    def nomes(texto="", **f):
        d = procurar(hugo, texto, **f)
        return {x["nome"] for x in d["itens"]}, d["exato"]

    so_rita, so_lia = ({"Rita Silva"}, True), ({"Lia Prado"}, True)
    assert nomes("audiência em Natal/RN") == so_rita
    assert nomes("quem faz audiências em parnamirim") == so_rita
    assert nomes(cidade="natal/rn", servico="despacho com o juiz") == so_rita
    assert nomes(cidade="Natal") == so_rita == nomes(uf="rn")
    assert nomes(cidade="Olinda/PE") == so_lia  # atende o estado inteiro
    assert nomes(virtual=True) == so_lia
    assert nomes(cidade="Natal/RN", virtual=True) == ({"Rita Silva", "Lia Prado"}, True)
    # ninguém na cidade: quem é do estado ou faz por vídeo, dizendo que não é exato
    achou, exato = nomes("audiência", cidade="Mossoró/RN")
    assert achou == {"Rita Silva"} and not exato
    assert nomes("perícia") == (set(), False)
    assert "Ninguém exatamente assim" in markdown.rede(procurar(hugo, cidade="Mossoró/RN"))
    assert "Ninguém na rede" in markdown.rede(procurar(hugo, "perícia"))
    with pytest.raises(Invalido, match="preco"):
        procurar(hugo, preco=100)


def test_laboratorio_e_escritorio_de_verdade_nao_se_veem(dois, monkeypatch):
    """Teste de IA não pode chegar a advogado de verdade, nem o contrário (R-433)."""
    rita, hugo = dois
    monkeypatch.setattr(laboratorio, "equipe", lambda banco: banco == rita.banco)
    publicar(rita)
    publicar(hugo, nome="Hugo Souza")
    assert [x["nome"] for x in procurar(rita)["itens"]] == ["Rita Silva"]
    assert [x["nome"] for x in procurar(hugo)["itens"]] == ["Hugo Souza"]


def test_a_ordem_e_sorteada_por_dia_e_nao_repete_entre_paginas(dois, monkeypatch):
    rita, hugo = dois
    with db.transacao(rita.banco) as con:
        con.execute("UPDATE plano SET pessoas = 30")
    gente = [colega(rita, f"Pessoa{i:02} Souto", "advogado") for i in range(23)]
    for p in gente:
        publicar(rita, p)

    def todos():
        r = []
        for pagina in (1, 2, 3):
            onde = {"central": hugo.cfg.mestre}
            d = rede.procurar(hugo.banco, hugo.ator, "audiência", {}, pagina, **onde)
            r += [x["nome"] for x in d["itens"]]
        assert not d["tem_mais"]
        return r

    hoje = todos()
    assert len(set(hoje)) == 23 and hoje != sorted(hoje) and hoje == todos()
    amanha = rede.hoje() + timedelta(days=1)
    monkeypatch.setattr(rede, "hoje", lambda: amanha)
    assert todos() != hoje


# ---------------------------------------------------------------- o link, sem conta


def test_pelo_link_a_pessoa_e_a_ia(site, dois):
    rita, hugo = dois
    caminho = publicar(rita, apresentacao="<b>dez anos</b>")["link"].removeprefix(URL)
    pagina = site.get(caminho, headers={"Accept": "text/html"})
    assert pagina.status_code == 200 and "Rita Silva" in pagina.text
    assert "&lt;b&gt;dez anos" in pagina.text and "Silva Advogados" not in pagina.text
    assert "noindex" in pagina.text
    guia = site.get(caminho)
    assert "OAB RN 1234" in guia.text and PERFIL["contato"] in guia.text
    assert site.post(caminho, json={"nome": "Caio", "texto": "oi"}).status_code in (404, 405)
    novo = perfil(rita, trocar_link=True)["link"].removeprefix(URL)
    assert novo != caminho and site.get(caminho).status_code == 404
    assert site.get(novo).status_code == 200
    assert "Este perfil não está mais" in site.get(caminho, headers={"Accept": "text/html"}).text


# ---------------------------------------------------------------- a tela


def test_a_tela(site, dois):
    rita, hugo = dois
    v = rita.link().removesuffix("/caixa")
    assert f"{v}/rede" in site.get(f"{v}/mais").text
    vazia = site.get(f"{v}/rede").text
    assert "Oferecer os meus serviços" in vazia and "O primeiro pode ser o seu" in vazia
    campos = {**PERFIL, "confirmar": True}
    r = site.post(f"{v}/rede/perfil", json={"campos": campos})
    assert r.json()["mensagem"] == "Publicado."
    assert "Copiar o meu link" in site.get(f"{v}/rede").text
    w = hugo.link().removesuffix("/caixa")
    lista = site.get(f"{w}/rede", params={"cidade": "Natal/RN", "servico": "audiência"}).text
    assert PERFIL["contato"] in lista and "ninguém paga para aparecer" in lista
    r = site.post(f"{v}/rede/mensagem", json={"campos": {}})
    assert r.status_code in (404, 405)  # a conversa é pelo contato, fora do Prumo (D-292)


# ---------------------------------------------------------------- a IA


def test_pela_ia(site, dois):
    rita, hugo = dois
    r = mcp(site, rita.token, "registrar", tipo="perfil", campos=PERFIL).text
    assert "Ainda não publicado" in r
    r = mcp(site, rita.token, "registrar", tipo="Perfil", campos={**PERFIL, "confirmar": True}).text
    assert "/rede/" in r and "Publicado" in r
    r = mcp(site, hugo.token, "buscar", tipo="perfil", texto="audiência em Natal/RN").text
    assert "o Prumo não indica" in r and PERFIL["contato"] in r
    assert "pelo contato do perfil" in mcp(site, rita.token, "tipos", tipo="rede").text


def test_sem_rede_diz_o_caminho(esc):
    """Num servidor de um escritório só, não há vizinhos: a recusa diz o que fazer (R-428)."""
    onde = {"central": None, "escritorio": "Lima"}
    for fazer in (
        lambda: rede.procurar(esc.banco, esc.ana, "x", central=None),
        lambda: rede.perfil(esc.banco, esc.ana, PERFIL, **onde),
        lambda: rede.pelo_link(None, "x"),
    ):
        with pytest.raises(Invalido, match="não está ligado à rede") as erro:
            fazer()
        assert "correspondentes que a casa já usou" in erro.value.como_texto()


# ---------------------------------------------------------------- todo dia


def test_pergunta_se_ainda_vale_e_sai_da_lista(dois):
    rita, hugo = dois
    publicar(rita)
    assert rede.lembrar(rita.cfg.mestre) == 0

    def envelhecer(dias):
        em = (datetime.fromisoformat(rede.agora()) - timedelta(days=dias)).isoformat()
        no_central(rita, "UPDATE perfil SET vale_desde = ?", em)

    envelhecer(84)
    robo = rede.Robo(rita.cfg.mestre, lambda _: None)
    robo.passo(datetime(2026, 12, 27, 8))
    assert not tarefas(rita)
    robo.passo(datetime(2026, 12, 27, 9))
    robo.feito = None
    robo.passo(datetime(2026, 12, 28, 9))
    (x,) = tarefas(rita)  # uma vez só
    assert "Continua valendo?" in x["corpo_md"] and x["campos"]["quem"] == rita.ator.pessoa_id
    assert procurar(hugo)["itens"]
    envelhecer(91)
    assert not procurar(hugo)["itens"]
    d = perfil(rita)
    assert d["estado"] == "vencido" and "Fora da lista desde" in markdown.meu_perfil(d)
    with pytest.raises(NaoEncontrado):
        rede.pelo_link(rita.cfg.mestre, d["link"].split("/")[-1])
    assert perfil(rita, confirmar=True)["estado"] == "publicado"
    assert procurar(hugo)["itens"]
    envelhecer(400)
    rede.lembrar(rita.cfg.mestre)
    assert not no_central(rita, "SELECT 1 FROM perfil")


def test_banco_de_quem_hospeda_de_versao_antiga_ganha_a_rede(tmp_path):
    caminho = tmp_path / "mestre.db"
    con = db.conectar(caminho)
    for esquema in (mestre.ESQUEMA, mestre.CONTAS):
        for comando in esquema.split(";"):
            con.execute(comando)
    con.execute("PRAGMA user_version = 2")
    con.close()
    assert "0 perfil(is)" in rede.frase(caminho)


def test_rede_quebrada_nao_diz_que_enviou(dois):
    rita, _ = dois
    rita.cfg.mestre.write_bytes(b"isto nao e um banco" * 500)
    with pytest.raises(ErroPrumo, match="fora do ar"):
        publicar(rita)
    # o escritório continua: só a rede parou
    assert caderno.buscar(rita.banco, rita.ator, texto="Zenóbio")["itens"]
