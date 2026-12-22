"""Semana 5: o que chegou, com destino, e o fio completo (R-10 a R-12, R-110 a R-113)."""

import io

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir, texto

from pauta import caderno, chegou, conexao, db, documentos, escritorio, fio, trabalho, views
from pauta.config import Config
from pauta.erros import Conflito, EstadoProtegido, Invalido, NaoEncontrado, SemPermissao
from pauta.main import criar_app

NUMERO = "0801234-56.2025.8.20.0001"


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-10")


@pytest.fixture
def guarda(esc: Escritorio) -> documentos.GuardaLocal:
    return documentos.GuardaLocal(Config(banco=esc.banco).pasta_arquivos)


@pytest.fixture
def web(esc: Escritorio):
    with TestClient(criar_app(Config(banco=esc.banco, escritorio="Teste"))) as c:
        yield c


def publicar(esc: Escritorio, teor=f"Processo {NUMERO}. Intime-se o autor.", quem=None, **campos):
    r = conexao.registrar(
        esc.banco,
        quem or esc.dora,
        "publicacao",
        campos={"data": "2026-03-10", "teor": teor, **campos},
    )
    _chegou_em(esc, r["id"], "2026-03-10T15:00:00+00:00")
    return r


def _chegou_em(esc: Escritorio, nota_id: str, quando: str) -> None:
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE nota SET criada_em = ? WHERE id = ?", (quando, nota_id))


def campos(esc: Escritorio, nota_id: str, quem=None) -> dict:
    return caderno.ler(esc.banco, quem or esc.ana, nota_id)["campos"]


def pendentes_de(esc: Escritorio, quem) -> list[str]:
    return [x["id"] for x in conexao.onde_estamos(esc.banco, quem)["chegou"]]


# ---------------------------------------------------------------- o critério da semana


async def test_da_publicacao_ao_comprovante_e_de_volta(esc: Escritorio, guarda):
    _, caso, processo = esc.caso_completo()
    with servir(esc) as url:
        async with (
            Client(url, auth=esc.tokens["dora"]) as dora,
            Client(url, auth=esc.tokens["bruno"]) as bruno,
        ):
            r = await dora.call_tool(
                "registrar",
                {
                    "tipo": "publicacao",
                    "campos": {"data": "2026-03-10", "teor": f"Autos {NUMERO}. Conteste-se."},
                },
            )
            pub = r.structured_content["id"]
            assert pub in texto(await dora.call_tool("onde_estamos"))
            r = await dora.call_tool(
                "triar",
                {
                    "id": pub,
                    "destino": "prazo",
                    "campos": {"descricao": "Contestação", "dias": 15},
                },
            )
            prazo = r.structured_content["id"]
            assert r.structured_content["data_fatal"] == "2026-03-31"
            assert pub not in texto(await dora.call_tool("onde_estamos"))

            # Bruno confere vendo a conta, e trabalha vendo a publicação
            assert "15 dias úteis" in texto(await bruno.call_tool("onde_estamos"))
            await bruno.call_tool("conferir", {"id": prazo, "certo": True})
            assert "Conteste-se" in texto(await bruno.call_tool("pegar_trabalho", {"id": prazo}))
            r = await bruno.call_tool(
                "entregar",
                {"id": prazo, "comprovante": True, "link": "https://tribunal.example/recibo"},
            )
            comprovante = r.structured_content["id"]

            # do comprovante se chega à publicação, e vice-versa
            assert pub in texto(await bruno.call_tool("ler", {"id": comprovante}))
            ida = texto(await bruno.call_tool("ler", {"id": pub}))
            assert comprovante in ida and "cumprido" in ida
    with db.leitura(esc.banco) as con:
        por_onde = [
            [x["id"] for x in fio.fio(con, esc.bruno, i)] for i in (pub, prazo, comprovante)
        ]
    assert por_onde == [[pub, prazo, comprovante]] * 3


# ---------------------------------------------------------------- publicação


def test_acha_o_processo_pelo_numero(esc: Escritorio):
    _, caso, processo = esc.caso_completo()
    r = publicar(esc, "Autos 08012345620258200001: vista ao autor.")
    assert campos(esc, r["id"])["processo"] == processo["id"] and r["caso_id"] == caso["id"]
    r = publicar(esc, "Processo 0009999-11.2024.8.20.0001. Outra parte.")
    assert "Não achei o processo" in r["alertas"][0]


def test_repetida_e_recusada_mas_na_duvida_entra(esc: Escritorio):
    esc.caso_completo()
    publicar(esc)
    with pytest.raises(Conflito, match="já foi registrada"):
        publicar(esc, f"PROCESSO {NUMERO} -  Intime-se o autor")
    publicar(esc, data="2026-03-11")
    # textos curtos sem número podem ser de processos diferentes: perder um é pior que repetir
    publicar(esc, "Intime-se.")
    publicar(esc, "Intime-se.")


def test_data_da_disponibilizacao(esc: Escritorio):
    r = conexao.registrar(
        esc.banco,
        esc.dora,
        "publicacao",
        campos={"disponibilizada_em": "2026-03-13", "teor": "Vista."},
    )
    assert campos(esc, r["id"])["data"] == "2026-03-16"


def test_de_caso_sigiloso_nao_se_perde(esc: Escritorio):
    """Quem registra não vê o caso: a equipe recebe, e ninguém descarta por engano (R-111)."""
    _, caso, processo = esc.caso_completo(sigiloso=True)
    r = publicar(esc)
    assert "restrito" in r["alertas"][0] and "Revisional" not in str(r)
    assert pendentes_de(esc, esc.dora) == []
    with pytest.raises(NaoEncontrado):
        caderno.ler(esc.banco, esc.dora, r["id"])
    assert pendentes_de(esc, esc.bruno) == [r["id"]]
    assert campos(esc, r["id"], esc.bruno)["processo"] == processo["id"]
    feito = chegou.triar(
        esc.banco, esc.bruno, r["id"], "prazo", {"descricao": "Manifestação", "dias": 5}
    )
    assert caderno.ler(esc.banco, esc.bruno, feito["id"])["caso_id"] == caso["id"]


def test_quem_deve_dar_destino_e_quando_vira_alerta(esc: Escritorio):
    esc.caso_completo()
    r = publicar(esc)
    assert pendentes_de(esc, esc.dora) == [r["id"]]
    assert pendentes_de(esc, esc.bruno) == [] == pendentes_de(esc, esc.ana)
    _chegou_em(esc, r["id"], "2026-03-09T15:00:00+00:00")  # ficou de um dia para o outro
    for quem in (esc.dora, esc.bruno, esc.ana):
        assert pendentes_de(esc, quem) == [r["id"]]
    assert "ontem" in conexao.onde_estamos(esc.banco, esc.ana)["chegou"][0]["atraso"]
    assert pendentes_de(esc, esc.carla) == []


def test_destino_exige_o_que_a_regra_pede(esc: Escritorio):
    esc.caso_completo()
    r = publicar(esc)
    with pytest.raises(EstadoProtegido):
        caderno.atualizar(esc.banco, esc.dora, r["id"], 1, {"destino": "descartada"})
    for destino in ("ciencia", "descartar"):
        with pytest.raises(Invalido, match="motivo"):
            chegou.triar(esc.banco, esc.dora, r["id"], destino)
    with pytest.raises(Invalido):
        chegou.triar(esc.banco, esc.dora, r["id"], "guardar")
    with pytest.raises(SemPermissao):
        chegou.triar(esc.banco, esc.eva, r["id"], "ciencia", motivo="x")
    # falhou ao criar o prazo: a publicação continua sem destino
    with pytest.raises(Invalido):
        chegou.triar(esc.banco, esc.dora, r["id"], "prazo", {"descricao": "X", "dias": 0})
    assert campos(esc, r["id"])["destino"] == "nova"
    chegou.triar(esc.banco, esc.dora, r["id"], "ciencia", motivo="Só junta documento.")
    assert campos(esc, r["id"])["destino"] == "ciencia_sem_providencia"
    # mudou de ideia: ciência ainda pode virar prazo; prazo não vira descarte
    chegou.triar(esc.banco, esc.dora, r["id"], "prazo", {"descricao": "X", "dias": 5})
    chegou.triar(esc.banco, esc.dora, r["id"], "tarefa", {"o_que": "Avisar o cliente"})
    assert campos(esc, r["id"])["destino"] == "virou_prazo"
    with pytest.raises(Conflito):
        chegou.triar(esc.banco, esc.dora, r["id"], "descartar", motivo="Engano.")
    with db.leitura(esc.banco) as con:
        assert len(fio.fio(con, esc.dora, r["id"])) == 3


def test_prazo_exige_processo(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    r = publicar(esc, "Vista à parte autora.")
    with pytest.raises(Invalido, match="qual processo"):
        chegou.triar(esc.banco, esc.dora, r["id"], "prazo", {"descricao": "X", "dias": 5})
    feito = chegou.triar(
        esc.banco,
        esc.dora,
        r["id"],
        "prazo",
        {"descricao": "X", "dias": 5, "processo": processo["id"]},
    )
    assert campos(esc, r["id"])["processo"] == processo["id"]
    assert campos(esc, feito["id"])["responsavel"] == esc.bruno.pessoa_id


# ---------------------------------------------------------------- avulsos


def test_avulso_vai_para_o_caso_com_o_arquivo(esc: Escritorio, guarda):
    cliente, caso, _ = esc.caso_completo()
    r = chegou.guardar(
        esc.banco,
        esc.eva,
        guarda,
        "João mandou o boleto",
        "João, WhatsApp",
        documentos.Arquivo("boleto.txt", io.BytesIO(b"R$ 100")),
    )
    doc = campos(esc, r["id"])["arquivo"]
    assert r["id"] in pendentes_de(esc, esc.eva) and r["id"] in pendentes_de(esc, esc.dora)
    with pytest.raises(Invalido, match="onde"):
        chegou.triar(esc.banco, esc.eva, r["id"], "guardar")
    chegou.triar(esc.banco, esc.eva, r["id"], "guardar", {"caso": caso["id"]})
    c = campos(esc, doc)
    assert (c["caso"], c["cliente"]) == (caso["id"], cliente["id"])
    assert c["situacao"] == "conferido"
    assert pendentes_de(esc, esc.eva) == []
    with db.leitura(esc.banco) as con:  # do arquivo também se chega ao começo
        assert fio.raiz(con, esc.ana, doc)["id"] == r["id"]


def test_avulso_vira_tarefa_e_guarda_o_fio(esc: Escritorio, guarda):
    _, caso, _ = esc.caso_completo()
    r = chegou.guardar(esc.banco, esc.eva, guarda, "Cliente quer saber do acordo")
    t = chegou.triar(
        esc.banco, esc.eva, r["id"], "tarefa", {"o_que": "Responder", "caso": caso["id"]}
    )
    c = campos(esc, t["id"])
    assert c["quem"] == esc.bruno.pessoa_id and c["origem"] == r["id"]
    ficha = trabalho.ficha(esc.banco, esc.bruno, t["id"])
    assert ficha["origem"]["texto"] == "Cliente quer saber do acordo"


def test_ia_do_escritorio_so_sugere(esc: Escritorio, guarda):
    _, caso, _ = esc.caso_completo()
    r = chegou.guardar(esc.banco, esc.eva, guarda, "Boleto do João")
    with pytest.raises(NaoEncontrado):  # sem a triagem ligada, não vê o que chega
        chegou.triar(esc.banco, esc.robo, r["id"], "guardar", {}, "Chute.")
    ia = {"nome": esc.robo.nome, "papel": "ia", "triagem": True}
    escritorio.montar_equipe(esc.banco, esc.ana, [ia], confirmar=True)
    assert [x["id"] for x in conexao.onde_estamos(esc.banco, esc.robo)["chegou"]] == [r["id"]]
    chegou.triar(
        esc.banco, esc.robo, r["id"], "guardar", {"caso": caso["id"]}, "O nome bate com o cliente."
    )
    c = campos(esc, r["id"])
    assert c["situacao"] == "nova" and c["caso_sugerido"] == caso["id"]
    assert "nome bate" in c["sugestao"]
    # sugestão não põe o item no caso: só a pessoa põe
    assert caderno.ler(esc.banco, esc.ana, r["id"])["caso_id"] is None


# ---------------------------------------------------------------- tela


def test_tela_chegou(esc: Escritorio, web):
    _, caso, processo = esc.caso_completo()
    pub = publicar(esc, f"Processo {NUMERO}. <script>alert(1)</script> Conteste-se.")
    link = views.gerar(esc.banco, esc.dora, "chegou")["url"]
    base = link.removesuffix("/chegou")
    html = web.get(link).text
    assert "1 item espera destino" in html and "<script>alert" not in html
    assert "Chegou 1 item sem destino" in web.get(base + "/caixa").text

    campos_prazo = {"descricao": "Contestação", "dias": 15}
    r = web.post(base + "/contar", json={"id": pub["id"], "campos": campos_prazo})
    assert r.json()["dia"] == "terça, 31/03/2026"
    assert campos(esc, pub["id"])["destino"] == "nova"  # só mostrou a conta
    r = web.post(
        base + "/triar", json={"id": pub["id"], "destino": "prazo", "campos": campos_prazo}
    )
    assert "terça, 31/03/2026" in r.json()["mensagem"]
    html = web.get(link).text
    assert "Tudo tem destino" in html and "No que deu" in html and "Virou prazo" in html

    r = web.post(link, data={"resumo": "", "de": "João"}, files={"arquivo": ("foto.txt", b"oi")})
    assert r.status_code == 200 and "foto.txt" in web.get(link).text
    assert web.post(link, data={"resumo": " "}).status_code == 422
    # o link da agenda não abre o que chegou
    da_agenda = views.gerar(esc.banco, esc.dora, "agenda", {"pessoa": "eu"})["url"]
    assert web.get(da_agenda + "/chegou").status_code == 404
