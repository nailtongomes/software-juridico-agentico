"""Semana 4: pegar, ler, entregar, conferir e encerrar (R-01 a R-05, R-105 a R-108)."""

import io
from datetime import timedelta

import docx
import httpx
import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir, texto

from prumo import caderno, conexao, db, minuta, trabalho, views
from prumo.config import Config
from prumo.erros import Conflito, EstadoProtegido, Invalido, NaoEncontrado, SemPermissao
from prumo.main import criar_app
from prumo.relogio import hoje

NUMERO = "0801234-56.2025.8.20.0001"


@pytest.fixture
def web(esc: Escritorio):
    with TestClient(criar_app(Config(banco=esc.banco, escritorio="Teste"))) as c:
        yield c


def prazo_de(esc: Escritorio, responsavel="Bruno", quem=None, dias=10, **caso):
    _, c, p = esc.caso_completo(**caso)
    r = caderno.registrar(
        esc.banco,
        quem or esc.dora,
        "prazo",
        {
            "descricao": "Contestação",
            "processo": p["id"],
            "responsavel": responsavel,
            "data_fatal": (hoje() + timedelta(days=dias)).isoformat(),
        },
    )
    return c, r


def tarefa_de(esc: Escritorio, quem: str, dono=None):
    _, c, _ = esc.caso_completo()
    return c, caderno.registrar(
        esc.banco, dono or esc.dora, "tarefa", {"o_que": "Minutar", "quem": quem, "caso": c["id"]}
    )


DRIVE = "https://drive.google.com/file/d/"
RECIBO = {"link": DRIVE + "recibo", "texto": f"Protocolo do processo {NUMERO}"}


def campos(esc: Escritorio, nota_id: str) -> dict:
    return caderno.ler(esc.banco, esc.ana, nota_id)["campos"]


def situacao(esc: Escritorio, nota_id: str) -> str:
    return campos(esc, nota_id)["situacao"]


# ---------------------------------------------------------------- o critério da semana


async def test_prazo_do_comeco_ao_fim_so_pelo_chat(esc: Escritorio):
    caso, prazo = prazo_de(esc)
    contrato = {"arquivo": "Contrato", "link": DRIVE + "contrato", "caso": caso["id"]}
    doc = caderno.registrar(esc.banco, esc.eva, "documento", contrato)
    with servir(esc) as url:
        async with (
            Client(url, auth=esc.tokens["bruno"]) as bruno,
            Client(url, auth=esc.tokens["ana"]) as ana,
        ):
            assert "falta conferir (`conferir`)" in texto(await bruno.call_tool("onde_estamos"))
            await bruno.call_tool("conferir", {"id": prazo["id"], "certo": True})

            pego = texto(await bruno.call_tool("pegar_trabalho", {"id": prazo["id"]}))
            assert doc["id"] in pego and "Revisional FIES" in pego and DRIVE + "contrato" in pego
            assert situacao(esc, prazo["id"]) == "em_elaboracao"

            peca = {"id": prazo["id"], "texto": "# CONTESTAÇÃO\n\nOs juros são de 3,4%."}
            r = await bruno.call_tool("entregar", {**peca, "revisor": "Ana"})
            peca_id = r.structured_content["id"]
            assert situacao(esc, prazo["id"]) == "minuta_em_revisao"

            assert peca_id in texto(await ana.call_tool("onde_estamos"))
            assert "3,4%" in texto(await ana.call_tool("ler", {"id": peca_id}))
            await ana.call_tool("conferir", {"id": peca_id, "certo": True})
            assert "aprovado, falta protocolar" in texto(await bruno.call_tool("onde_estamos"))

            # a IA sem MCP recebe um endereço e manda o link do comprovante por ele
            v = await bruno.call_tool("link_da_tela", {"tela": "trabalho", "de": prazo["id"]})
            endereco = url.replace("/mcp", "") + "/trabalho/"
            endereco += v.structured_content["url"].rsplit("/", 1)[1]
            async with httpx.AsyncClient(trust_env=False) as http:
                r = await http.post(endereco, json={"comprovante": True, **RECIBO})
            assert r.status_code == 200 and "alertas" not in r.json()
            assert situacao(esc, prazo["id"]) == "cumprido"
            assert (
                "cumpriu o prazo"
                in conexao.onde_estamos(esc.banco, esc.dora)["novidades"][0]["frase"]
            )


# ---------------------------------------------------------------- o arquivo fica no Drive (R-198)


def test_word_no_modelo_do_escritorio(tmp_path):
    d = docx.Document()
    d.sections[0].header.paragraphs[0].text = "Escritório Teste Advogados"
    d.save(tmp_path / "timbre.docx")
    feito = docx.Document(minuta.montar("Texto.\n\n- item", tmp_path / "timbre.docx"))
    assert feito.sections[0].header.paragraphs[0].text == "Escritório Teste Advogados"


def test_word_da_minuta_respeita_sigilo_e_deixa_rastro(esc: Escritorio, tmp_path):
    _, prazo = prazo_de(esc, quem=esc.bruno, sigiloso=True)
    r = trabalho.entregar(esc.banco, esc.bruno, prazo["id"], texto="# Peça\n\nPeça **sigilosa**.")
    for quem in (esc.carla, esc.robo):
        with pytest.raises(NaoEncontrado):
            trabalho.word(esc.banco, quem, r["id"])
        with pytest.raises(NaoEncontrado):
            trabalho.link_do_word(esc.banco, quem, r["id"])
        with pytest.raises(NaoEncontrado):
            trabalho.pegar(esc.banco, quem, prazo["id"])
    trabalho.word(esc.banco, esc.ana, r["id"])
    with db.leitura(esc.banco) as con:
        rastro = con.execute(
            "SELECT pessoa_id FROM evento WHERE acao = 'baixou' AND nota_id = ?", (r["id"],)
        ).fetchall()
    assert [x["pessoa_id"] for x in rastro] == [esc.ana.pessoa_id]
    # nada vira arquivo no servidor: só o banco
    assert {x.name.split("-")[0] for x in tmp_path.iterdir()} <= {"prumo.db"}


def test_entregue_nao_muda_por_baixo(esc: Escritorio):
    """Quem aprovou, aprovou aquele link e aquele texto: correção é outra entrega (R-105)."""
    _, prazo = prazo_de(esc)
    r = trabalho.entregar(esc.banco, esc.bruno, prazo["id"], texto="# Peça\n\nPeça.")
    d = caderno.ler(esc.banco, esc.bruno, r["id"])
    for mudanca in ({"campos": {"link": DRIVE + "outro"}}, {"corpo_md": "Outra."}):
        with pytest.raises(Invalido, match="não muda depois"):
            caderno.atualizar(esc.banco, esc.bruno, d["id"], d["versao"], **mudanca)
    # o que não é entrega continua editável
    solto = caderno.registrar(esc.banco, esc.bruno, "documento", {"arquivo": "a.pdf"})
    caderno.atualizar(esc.banco, esc.bruno, solto["id"], 1, {"link": DRIVE + "a"})
    for campo in ({"trabalho": prazo["id"]}, {"papel": "entrega"}):
        with pytest.raises(EstadoProtegido):
            caderno.atualizar(esc.banco, esc.bruno, solto["id"], 2, campo)


# ---------------------------------------------------------------- data do prazo (R-02, R-03)


def test_data_interna_padrao(esc: Escritorio):
    _, p, proc = esc.caso_completo()
    r = caderno.registrar(
        esc.banco,
        esc.dora,
        "prazo",
        {
            "descricao": "Recurso",
            "processo": proc["id"],
            "responsavel": "Bruno",
            "data_fatal": "2027-02-01",  # segunda-feira
        },
    )
    assert campos(esc, r["id"])["data_interna"] == "2027-01-28"
    with pytest.raises(Invalido):
        caderno.atualizar(esc.banco, esc.dora, r["id"], 1, {"data_interna": "2027-02-02"})


def test_quem_pos_a_data_nao_confere(esc: Escritorio):
    _, prazo = prazo_de(esc)
    with pytest.raises(SemPermissao, match="própria conta"):
        trabalho.conferir(esc.banco, esc.dora, prazo["id"], True)
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.carla, prazo["id"], True)
    trabalho.conferir(esc.banco, esc.bruno, prazo["id"], True)
    assert situacao(esc, prazo["id"]) == "conferido"
    # mudou a data: a conferência cai, e agora é Bruno quem não pode conferir
    nova = (hoje() + timedelta(days=20)).isoformat()
    muda = {"data_fatal": nova, "causa_da_data": "conta_refeita"}
    r = caderno.atualizar(esc.banco, esc.bruno, prazo["id"], 2, muda)
    assert situacao(esc, prazo["id"]) == "cadastrado" and r["alertas"]
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.bruno, prazo["id"], True)
    trabalho.conferir(esc.banco, esc.dora, prazo["id"], True)


def test_data_contestada_volta_a_quem_cadastrou(esc: Escritorio):
    _, prazo = prazo_de(esc)
    with pytest.raises(Invalido):
        trabalho.conferir(esc.banco, esc.bruno, prazo["id"], False)
    trabalho.conferir(esc.banco, esc.bruno, prazo["id"], False, "Contou o feriado.")
    n = conexao.onde_estamos(esc.banco, esc.dora)["novidades"]
    assert "viu erro na data" in n[0]["frase"] and "feriado" in n[0]["trecho"]
    assert situacao(esc, prazo["id"]) == "cadastrado"


# ---------------------------------------------------------------- entrega e conferência (R-04)


def test_correcao_e_nova_versao(esc: Escritorio):
    _, prazo = prazo_de(esc)
    trabalho.conferir(esc.banco, esc.bruno, prazo["id"], True)
    v1 = trabalho.entregar(
        esc.banco, esc.bruno, prazo["id"], texto="# Peça\n\nUm.", revisor="Ana Lima"
    )
    with pytest.raises(SemPermissao, match="próprio trabalho"):
        trabalho.conferir(esc.banco, esc.bruno, v1["id"], True)
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.eva, v1["id"], True)
    trabalho.conferir(esc.banco, esc.ana, v1["id"], False, "Falta a justiça gratuita.")
    meu = conexao.onde_estamos(esc.banco, esc.bruno)["meus_prazos"][0]
    assert "justiça gratuita" in meu["passo"] and not meu["esperando"]
    v2 = trabalho.entregar(
        esc.banco, esc.bruno, prazo["id"], texto="# Peça\n\nDois.", revisor="Ana"
    )
    assert v2["arquivo"] == "Contestação (v2).docx"
    with pytest.raises(Conflito):
        trabalho.conferir(esc.banco, esc.ana, v1["id"], True)
    trabalho.conferir(esc.banco, esc.ana, v2["id"], True)
    assert situacao(esc, prazo["id"]) == "em_elaboracao"  # aprovado não é protocolado
    with pytest.raises(Invalido):
        trabalho.entregar(esc.banco, esc.bruno, prazo["id"], texto="# x", revisor="Bruno")


def test_revisor_precisa_ver_o_caso(esc: Escritorio):
    _, prazo = prazo_de(esc, quem=esc.bruno, sigiloso=True)
    for quem in ("Carla", "Agente do Escritório"):
        with pytest.raises(Invalido):
            trabalho.entregar(esc.banco, esc.bruno, prazo["id"], texto="# x", revisor=quem)


def test_minuta_sem_data_conferida_nao_esconde_a_pendencia(esc: Escritorio):
    _, prazo = prazo_de(esc)
    trabalho.entregar(esc.banco, esc.bruno, prazo["id"], texto="# x", revisor="Ana")
    assert situacao(esc, prazo["id"]) == "cadastrado"
    assert conexao.onde_estamos(esc.banco, esc.bruno)["para_conferir"][0]["id"] == prazo["id"]


# ---------------------------------------------------------------- comprovante (R-05)


def test_prazo_so_se_cumpre_com_comprovante(esc: Escritorio):
    _, prazo = prazo_de(esc)
    enviar = lambda quem, **k: trabalho.entregar(  # noqa: E731
        esc.banco, quem, prazo["id"], comprovante=True, **k
    )
    with pytest.raises(EstadoProtegido):
        caderno.atualizar(esc.banco, esc.bruno, prazo["id"], 1, {"situacao": "cumprido"})
    with pytest.raises(Invalido, match="link do comprovante"):
        enviar(esc.bruno, texto="Protocolei.")
    with pytest.raises(SemPermissao):
        enviar(esc.carla, **RECIBO)
    with pytest.raises(Invalido, match="futuro"):
        enviar(esc.bruno, **RECIBO, protocolado_em=(hoje() + timedelta(days=1)).isoformat())
    with pytest.raises(Invalido):
        enviar(esc.bruno, link="javascript:alert(1)")
    r = enviar(esc.bruno, link="https://tribunal.example/recibo/1")
    assert situacao(esc, prazo["id"]) == "cumprido"
    assert "sem que outra pessoa conferisse" in r["alertas"][0]
    assert "não abre links" in r["alertas"][-1]  # sem o texto, quem confere é a pessoa
    with pytest.raises(Conflito):
        enviar(esc.bruno, **RECIBO)
    # recusado o comprovante, o prazo reabre como estava
    trabalho.conferir(esc.banco, esc.dora, r["id"], False, "É de outro caso.")
    assert situacao(esc, prazo["id"]) == "cadastrado"


def test_comprovante_estranho_avisa(esc: Escritorio):
    _, prazo = prazo_de(esc, dias=-1)
    r = trabalho.entregar(
        esc.banco,
        esc.bruno,
        prazo["id"],
        comprovante=True,
        link=DRIVE + "r",
        texto="Processo 0009999-11.2024.8.20.0001",
    )
    assert any("outro número" in a for a in r["alertas"])
    assert any("depois da data fatal" in a for a in r["alertas"])


def test_encerrar_sem_protocolo(esc: Escritorio):
    _, prazo = prazo_de(esc)
    with pytest.raises(Invalido):
        trabalho.encerrar_prazo(esc.banco, esc.bruno, prazo["id"], "perdido", " ")
    with pytest.raises(SemPermissao):
        trabalho.encerrar_prazo(esc.banco, esc.carla, prazo["id"], "dispensado", "Acordo.")
    trabalho.encerrar_prazo(esc.banco, esc.bruno, prazo["id"], "perdido", "Não vi.")
    assert "prazo perdido" in conexao.onde_estamos(esc.banco, esc.ana)["novidades"][0]["frase"]
    with pytest.raises(SemPermissao):
        trabalho.encerrar_prazo(esc.banco, esc.bruno, prazo["id"], "reaberto", "Engano.")
    trabalho.encerrar_prazo(esc.banco, esc.dora, prazo["id"], "reaberto", "Era outro processo.")
    assert situacao(esc, prazo["id"]) == "cadastrado"


# ---------------------------------------------------------------- IA que trabalha (R-106)


def test_ia_entrega_mas_nao_encerra(esc: Escritorio):
    caso, tarefa = tarefa_de(esc, "Agente do Escritório")
    with pytest.raises(SemPermissao):
        caderno.atualizar(esc.banco, esc.robo, tarefa["id"], 1, {"situacao": "feito"})
    with pytest.raises(SemPermissao):
        conexao.concluir_tarefa(esc.banco, esc.robo, tarefa["id"])
    trabalho.pegar(esc.banco, esc.robo, tarefa["id"])
    with pytest.raises(SemPermissao):
        trabalho.entregar(esc.banco, esc.robo, tarefa["id"], comprovante=True, **RECIBO)
    r = trabalho.entregar(esc.banco, esc.robo, tarefa["id"], texto="Minuta.")
    assert situacao(esc, tarefa["id"]) == "aguardando"
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.robo, r["id"], True)
    # a peça da IA vai a quem responde pelo caso, não a quem pediu
    assert conexao.onde_estamos(esc.banco, esc.bruno)["para_conferir"][0]["id"] == r["id"]
    trabalho.conferir(esc.banco, esc.bruno, r["id"], True)
    assert situacao(esc, tarefa["id"]) == "feito"


def test_ia_so_le_onde_tem_tarefa(esc: Escritorio):
    _, prazo = prazo_de(esc)
    r = trabalho.entregar(esc.banco, esc.bruno, prazo["id"], texto="# Peça\n\nPeça.")
    with pytest.raises(NaoEncontrado):  # nem a ficha do caso, nem o prazo, nem a peça
        trabalho.word(esc.banco, esc.robo, r["id"])
    with pytest.raises(NaoEncontrado):
        trabalho.pegar(esc.banco, esc.robo, prazo["id"])


async def test_ia_do_escritorio_recusada_pelo_mcp(esc: Escritorio):
    _, prazo = prazo_de(esc)
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["robo"]) as robo:
            with pytest.raises(ToolError, match="R-106"):
                await robo.call_tool("conferir", {"id": prazo["id"], "certo": True})


def test_estagiario_faz_e_advogado_confere(esc: Escritorio):
    with pytest.raises(Invalido, match="não enxergaria"):  # fora da equipe, nunca veria a tarefa
        tarefa_de(esc, "Caio", dono=esc.bruno)
    _, c, _ = esc.caso_completo(participantes=[esc.caio.pessoa_id])
    tarefa = caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": "Minutar", "quem": "Caio", "caso": c["id"]}
    )
    trabalho.pegar(esc.banco, esc.caio, tarefa["id"])
    r = trabalho.entregar(esc.banco, esc.caio, tarefa["id"], texto="Minuta.")
    assert "Bruno Costa vai conferir" in r["mensagem"]
    trabalho.conferir(esc.banco, esc.bruno, r["id"], False, "Refazer o item 2.")
    assert situacao(esc, tarefa["id"]) == "fazendo"


# ---------------------------------------------------------------- telas


def _link(esc, quem, modelo, **p) -> str:
    return views.gerar(esc.banco, quem, modelo, p)["url"]


def test_tela_do_trabalho(esc: Escritorio, web):
    _, prazo = prazo_de(esc)
    outra = trabalho.entregar(
        esc.banco, esc.carla, tarefa_de(esc, "Carla")[1]["id"], texto="Outro caso."
    )
    link = _link(esc, esc.bruno, "trabalho", trabalho=prazo["id"])
    html = web.get(link).text
    assert "Encerrar com este comprovante" in html and "Contestação" in html
    r = web.post(link, json={"texto": "# Peça\n\nminuta"})
    assert r.status_code == 200, r.text
    r2 = web.get(f"{link}/arquivo/{r.json()['id']}")
    feito = docx.Document(io.BytesIO(r2.content))  # o Word nasce na hora de baixar
    assert [p.text for p in feito.paragraphs if p.text] == ["Peça", "minuta"]
    assert r2.headers["content-disposition"].startswith("attachment")
    assert r2.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in r2.headers["cache-control"]
    # o link é de um trabalho só
    assert web.get(f"{link}/arquivo/{outra['id']}").status_code == 404
    assert web.get(link.replace("/trabalho/", "/v/") + "/caixa").status_code >= 400

    r = web.post(link, json={"comprovante": True, **RECIBO})
    assert situacao(esc, prazo["id"]) == "cumprido"
    assert DRIVE + "recibo" in web.get(link).text
    assert web.post(link + "/engano", json={"id": r.json()["id"]}).status_code == 200
    assert situacao(esc, prazo["id"]) == "cadastrado"
    assert web.post(link, json={"link": "javascript:alert(1)"}).status_code == 422
    # arquivo não entra: não há onde guardar
    assert web.post(link, files={"arquivo": ("a.pdf", b"%PDF")}).status_code == 422


def test_conferir_pela_caixa(esc: Escritorio, web):
    _, prazo = prazo_de(esc)
    link = _link(esc, esc.bruno, "caixa")
    base = link.removesuffix("/caixa")
    assert "Sim, a data está certa" in web.get(link).text
    assert web.get(f"{base}/trabalho/{prazo['id']}").status_code == 200
    r = web.post(f"{base}/conferir", json={"id": prazo["id"], "certo": True})
    assert r.status_code == 200 and situacao(esc, prazo["id"]) == "conferido"
    assert "Sim, a data está certa" not in web.get(link).text


def test_link_do_word_e_curto(esc: Escritorio, web):
    _, prazo = prazo_de(esc)
    r = trabalho.entregar(esc.banco, esc.bruno, prazo["id"], texto="# Peça\n\nPeça.")
    link = trabalho.link_do_word(esc.banco, esc.bruno, r["id"])
    assert [web.get(link).status_code for _ in range(6)] == [200] * 5 + [404]
