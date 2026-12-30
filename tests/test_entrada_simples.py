"""Entrar sem pensar demais: convite, conta, etiquetas e primeiras tarefas (R-488 a R-490)."""

from urllib.parse import urlsplit

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from test_contas import EU, cfg, mcp, site  # noqa: F401

from prumo import caderno as cad
from prumo import (
    conexao,
    consultas,
    convites,
    db,
    escritorio,
    escritorios,
    etiquetas,
    minimo,
    pessoas,
    primeiros_dias,
    views,
)
from prumo.acesso import Ator
from prumo.config import Config
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.main import criar_app


@pytest.fixture
def telas(esc: Escritorio):
    with TestClient(criar_app(Config(banco=esc.banco, url_publica="https://prumo.example"))) as c:
        yield c


def link(esc, quem, modelo) -> str:
    return views.gerar(esc.banco, quem, modelo)["caminho"]


# ---------------------------------------------------------------- convidar


def test_convidar_e_nome_e_funcao(esc: Escritorio, telas):
    base = link(esc, esc.ana, "equipe")
    pagina = telas.get(base).text
    assert pagina.index("Convidar alguém") < pagina.index("Quem está na equipe")
    r = telas.post(f"{base}/incluir", json={"nome": "Maria  Alves", "papel": "estagiario"}).json()
    assert r["nome"] == "Maria Alves" and r["funcao"].startswith("Estagi")
    convite = telas.get(urlsplit(r["url"]).path).text
    assert "Olá, Maria" in convite and "como esta IA vai trabalhar" not in convite
    codigo = telas.post(urlsplit(r["url"]).path + "/codigo", json={}).json()["codigo"]
    token = telas.post("/conectar", json={"codigo": codigo}).json()["token"]
    ator = pessoas.autenticar(esc.banco, token, "ia")
    assert (ator.papel, ator.escopo) == ("estagiario", "total")
    de_novo = telas.post(f"{base}/incluir", json={"nome": "maria alves", "papel": "socio"})
    assert de_novo.status_code == 409 and "já está na equipe" in de_novo.text


def test_a_funcao_muda_depois_e_so_socio_convida(esc: Escritorio, telas):
    base = link(esc, esc.ana, "equipe")
    r = telas.post(f"{base}/funcao", json={"id": esc.caio.pessoa_id, "papel": "advogado"})
    assert "Advogado" in r.json()["mensagem"]
    with db.leitura(esc.banco) as con:
        assert {p["id"]: p["papel"] for p in pessoas.listar(con)}[esc.caio.pessoa_id] == "advogado"
    with pytest.raises(SemPermissao):
        escritorio.incluir(esc.banco, esc.bruno, "Rita Luz", "advogado", "X", "http://x")
    with pytest.raises(Invalido):
        escritorio.incluir(esc.banco, esc.ana, "Rita Luz", "chefe", "X", "http://x")


def test_no_servidor_proprio_o_nome_vem_da_configuracao(esc: Escritorio, telas):
    base = link(esc, esc.ana, "equipe")
    assert 'id="nome-da-casa"' not in telas.get(base).text
    assert telas.post(f"{base}/nome", json={"nome": "Outro"}).status_code == 409


# ---------------------------------------------------------------- criar a conta


def test_conta_sem_o_nome_do_escritorio(site, cfg):  # noqa: F811
    dados = {"nome": EU["nome"], "oab": EU["oab"], "termos": "1"}
    r = site.post("/conta", data=dados)
    assert r.status_code == 303, r.text
    (c,) = escritorios.codigos(cfg)
    dele = escritorios.config_de(cfg, c)
    assert dele.escritorio == f"Escritório de {EU['nome']}"
    convite = urlsplit(r.headers["location"]).path
    token = site.post(f"{convite}/token", json={}).json()["token"]
    ana = pessoas.autenticar(dele.banco, token, "ia")
    base = views.gerar(dele.banco, ana, "equipe")["caminho"]
    assert 'id="nome-da-casa"' in site.get(base).text
    assert site.post(f"{base}/nome", json={"nome": "Prado e Filhas"}).status_code == 200
    assert "Prado e Filhas" in site.get(base).text  # na hora, sem reiniciar
    assert escritorios.config_de(cfg, c).escritorio == "Prado e Filhas"


# ---------------------------------------------------------------- as primeiras tarefas


def abrir_conta(site, cfg) -> tuple:  # noqa: F811
    r = site.post("/conta", data={**EU, "termos": "1"})
    convite = urlsplit(r.headers["location"]).path
    (c,) = escritorios.codigos(cfg)
    banco = escritorios.config_de(cfg, c).banco
    return banco, site, convite


def test_a_conta_nova_ja_tem_o_que_fazer(site, cfg):  # noqa: F811
    banco, _, convite = abrir_conta(site, cfg)
    with db.leitura(banco) as con:
        assert not con.execute("SELECT 1 FROM nota").fetchone()  # só quando a pessoa entra
    token = site.post(f"{convite}/token", json={}).json()["token"]
    dito = mcp(site, token, "onde_estamos").text
    assert "Conferir os processos que o diário trouxe" in dito
    assert "Primeira conversa" in dito  # quem criou foi o Prumo, e não a pessoa
    eu = pessoas.autenticar(banco, token, "ia")
    d = conexao.onde_estamos(banco, eu)
    assert len(d["minhas_tarefas"]) == len(primeiros_dias.TAREFAS)
    datas = [t["data"] for t in d["minhas_tarefas"]]
    assert datas == sorted(datas) and all(datas)

    # a que já aconteceu se encerra sozinha; a que não, continua
    escritorio.incluir(banco, eu, "Rita Luz", "secretaria", "X", "http://x")
    abertas = [t["titulo"] for t in conexao.onde_estamos(banco, eu)["minhas_tarefas"]]
    assert "Convidar sócios e auxiliares" not in abertas and len(abertas) == 4

    # trocar de aparelho não traz tudo de volta
    with db.transacao(banco) as con:
        primeiros_dias.criar(con, eu)
    assert len(conexao.onde_estamos(banco, eu)["minhas_tarefas"]) == 4


def test_o_acervo_completo_encerra_a_tarefa(esc: Escritorio):
    with db.transacao(esc.banco) as con:
        primeiros_dias.criar(con, esc.ana)
    with db.transacao(esc.banco) as con:
        primeiros_dias.criar(con, esc.ana)
        assert con.execute("SELECT count(*) AS n FROM nota").fetchone()["n"] == 5

    def abertas() -> set[str]:
        d = conexao.onde_estamos(esc.banco, esc.ana)
        return {t["titulo"] for t in d["minhas_tarefas"]}

    _, caso, _ = esc.caso_completo()
    assert "Conferir os processos que o diário trouxe" in abertas()
    assert "Dizer quem é cliente e o que não acompanhar" not in abertas()
    cad.atualizar(
        esc.banco, esc.ana, caso["id"], caso["versao"],
        {"polo": "ativo", "parte_contraria": "Banco Azul"},
    )  # fmt: skip
    assert "Conferir os processos que o diário trouxe" not in abertas()


# ---------------------------------------------------------------- etiquetas


def casos(esc, quem: Ator, **filtro) -> list[dict]:
    with db.leitura(esc.banco) as con:
        f = consultas.conferir(con, quem, {"tipo": "caso", **filtro})
        return consultas.rodar(con, quem, f)["itens"]


def test_o_caso_diz_quem_e_quem_e_o_que_falta(esc: Escritorio, telas):
    esc.caso_completo(polo="passivo", parte_contraria="Banco Azul")
    (x,) = casos(esc, esc.bruno)
    assert x["lados"]["cliente"] == "João da Silva" and x["lados"]["lado"] == "réu"
    assert [c["texto"] for c in x["lados"]["chips"]] == ["cliente é réu"]
    esc.caso_completo(polo="ativo")
    assert len(casos(esc, esc.bruno, falta="parte_contraria")) == 1
    assert len(casos(esc, esc.bruno, falta="algo")) == 1
    assert len(casos(esc, esc.bruno, polo="passivo")) == 1
    assert not casos(esc, esc.bruno, origem="djen")
    with pytest.raises(Invalido):
        casos(esc, esc.bruno, polo="esquerdo")
    with pytest.raises(Invalido), db.leitura(esc.banco) as con:
        consultas.conferir(con, esc.bruno, {"tipo": "prazo", "polo": "ativo"})
    base = link(esc, esc.bruno, "caixa").removesuffix("/caixa")
    pagina = telas.get(f"{base}/lista?tipo=caso&falta=algo").text
    assert "Cliente: <strong>João da Silva</strong>" in pagina and "cliente é autor" in pagina
    assert "falta a parte contrária" in pagina and "falta algo no cadastro ✕" in pagina


def test_consulta_sem_processo_nao_tem_o_que_faltar(esc: Escritorio):
    cliente = cad.registrar(esc.banco, esc.bruno, "cliente", {"nome": "Rita Luz"})
    campos = {"titulo": "Contrato social", "cliente": cliente["id"]}
    campos |= {"responsavel": esc.bruno.pessoa_id, "controlador": esc.dora.pessoa_id}
    cad.registrar(esc.banco, esc.bruno, "caso", campos)
    assert not casos(esc, esc.bruno, falta="algo") and len(casos(esc, esc.bruno)) == 1


def test_cliente_a_identificar_e_uma_pergunta_so(esc: Escritorio):
    cliente = cad.registrar(esc.banco, esc.ana, "cliente", {"nome": minimo.A_IDENTIFICAR})
    campos = {"titulo": "A x B", "cliente": cliente["id"]}
    campos |= {"responsavel": esc.ana.pessoa_id, "controlador": esc.dora.pessoa_id}
    caso = cad.registrar(esc.banco, esc.ana, "caso", campos)
    processo = {"numero": "0801234-56.2025.8.20.0001", "caso": caso["id"]}
    cad.registrar(esc.banco, esc.ana, "processo", processo)
    (x,) = casos(esc, esc.ana, falta="cliente")
    assert [c["texto"] for c in x["lados"]["chips"] if c.get("falta")] == ["falta quem é o cliente"]
    assert x["lados"]["cliente"] == ""


def test_sigiloso_nao_entra_na_conta_de_quem_nao_ve(esc: Escritorio):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    with db.leitura(esc.banco) as con:
        assert not any(etiquetas.acervo(con, esc.carla).values())
        assert not etiquetas.dos_casos(con, esc.carla, [caso["id"]])
        do_bruno = etiquetas.acervo(con, esc.bruno)
        assert (do_bruno["casos"], do_bruno["incompletos"]) == (1, 1)


# ---------------------------------------------------------------- a lista do dia


def test_minhas_ias_so_para_quem_responde(esc: Escritorio, telas):
    dela = [p for p in (esc.ana, esc.bruno) if conexao.onde_estamos(esc.banco, p)["minhas_ias"]]
    for quem in (esc.ana, esc.bruno):
        pagina = telas.get(link(esc, quem, "caixa")).text
        assert (">Minhas IAs<" in pagina) == (quem in dela)
        assert pagina.index(">Vence logo") < pagina.index(">Decidir agora")


def test_so_o_convite_limita_a_ia(esc: Escritorio):
    c = convites.convidar(esc.banco, esc.ana, "Bruno", escopo="prepara", url_publica="http://x")
    token = convites.token_direto(esc.banco, c["url"].rsplit("/", 1)[1])
    assert pessoas.autenticar(esc.banco, token, "ia").escopo == "prepara"
    with pytest.raises(Conflito):
        escritorio.incluir(esc.banco, esc.ana, "Bruno Costa", "advogado", "X", "http://x")
