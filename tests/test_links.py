"""O arquivo mora no Drive do escritório; o Pauta sabe onde está e em que pé (R-167 a R-170)."""

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir, texto
from test_trabalho import campos, guarda, prazo_de, situacao, web  # noqa: F401

from pauta import caderno, conexao, contexto, documentos, markdown, trabalho, views
from pauta.erros import Conflito, Invalido, NaoEncontrado, SemPermissao

DRIVE = "https://docs.google.com/document/d/abc/edit"
PASTA = "https://drive.google.com/drive/folders/xyz"


def conferido(esc: Escritorio, **caso):
    c, prazo = prazo_de(esc, **caso)
    trabalho.conferir(esc.banco, esc.ana, prazo["id"], True)
    return c, prazo["id"]


def test_minuta_em_andamento_e_so_um_link(esc: Escritorio, guarda: documentos.Guarda):  # noqa: F811
    caso, prazo = conferido(esc)
    trabalho.pegar(esc.banco, esc.bruno, prazo)
    d = trabalho.pegar(esc.banco, esc.bruno, prazo, DRIVE)
    assert situacao(esc, prazo) == "em_elaboracao" and d["passo"] == "minuta sendo escrita"
    # qualquer pessoa da equipe acha
    visto = markdown.contexto(contexto.contexto(esc.banco, esc.carla, caso["id"]))
    assert DRIVE in visto
    # nada disso vai ao cliente
    ao_cliente = contexto.contexto(esc.banco, esc.bruno, caso["id"], "cliente")
    assert DRIVE not in markdown.contexto(ao_cliente)
    # pronta: não precisa repetir o link
    r = trabalho.entregar(esc.banco, esc.bruno, guarda, prazo)
    assert r["abrir"] == DRIVE and campos(esc, r["id"])["link"] == DRIVE
    assert campos(esc, r["id"])["arquivo"] == "Contestação"
    assert situacao(esc, prazo) == "em_elaboracao"  # só o comprovante encerra (R-05)


def test_link_perigoso_nao_entra(esc: Escritorio, guarda: documentos.Guarda):  # noqa: F811
    _, prazo = conferido(esc)
    for ruim in ("javascript:alert(1)", "C:\\\\peças\\\\x.docx", 'https://x.com/"onclick=1'):
        with pytest.raises(Invalido, match="https://"):
            trabalho.pegar(esc.banco, esc.bruno, prazo, ruim)
        with pytest.raises(Invalido, match="https://"):
            trabalho.entregar(esc.banco, esc.bruno, guarda, prazo, link=ruim)
    with pytest.raises(Invalido, match="Falta o que entregar"):
        trabalho.entregar(esc.banco, esc.bruno, guarda, prazo)


def test_entrega_sem_nada_cadastrado(esc: Escritorio, guarda: documentos.Guarda):  # noqa: F811
    caso, prazo = conferido(esc)
    with pytest.raises(Invalido, match="o que é"):
        trabalho.entregar(esc.banco, esc.bruno, guarda, caso["id"], link=DRIVE)
    r = trabalho.entregar(
        esc.banco, esc.bruno, guarda, "revisional fies", link=DRIVE, nome="Petição de juntada"
    )
    assert r["situacao"] == "feito" and "Contestação" in r["alertas"][0]
    assert campos(esc, r["trabalho"])["caso"] == caso["id"]
    assert situacao(esc, prazo) == "conferido"  # o prazo do caso continua correndo
    # a IA repetiu a chamada: não vira outra tarefa
    with pytest.raises(Conflito, match="já foi entregue"):
        trabalho.entregar(
            esc.banco, esc.bruno, guarda, caso["id"], link=DRIVE, nome="Petição de juntada"
        )
    with pytest.raises(NaoEncontrado):  # IA sem tarefa no caso nem sabe que ele existe
        trabalho.entregar(esc.banco, esc.robo, guarda, caso["id"], link=DRIVE, nome="Peça")
    with pytest.raises(Invalido, match="diga qual"):
        trabalho.entregar(
            esc.banco, esc.bruno, guarda, caso["id"], link=DRIVE, nome="x", comprovante=True
        )


def test_consultivo_fica_com_o_cliente(esc: Escritorio, guarda: documentos.Guarda):  # noqa: F811
    c = caderno.registrar(
        esc.banco,
        esc.ana,
        "cliente",
        {"nome": "Padaria Pão Quente Ltda", "responsavel": "Ana", "pasta": PASTA},
    )
    r = trabalho.entregar(
        esc.banco, esc.bruno, guarda, "Padaria Pao Quente Ltda", texto="# Parecer", nome="Parecer"
    )
    assert "Ana Lima vai conferir" in r["mensagem"]  # quem cuida do cliente
    t = caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": "Contrato", "quem": "Bruno", "cliente": c["id"]}
    )
    assert trabalho.pegar(esc.banco, esc.bruno, t["id"], DRIVE)["pasta"] == PASTA
    caderno.registrar(
        esc.banco,
        esc.bruno,
        "documento",
        {"arquivo": "Contrato de honorários", "link": DRIVE + "1", "cliente": c["id"]},
    )
    visto = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, "padaria"))
    for trecho in (PASTA, "Trabalho sem caso", DRIVE, "Contrato de honorários", DRIVE + "1"):
        assert trecho in visto
    assert PASTA not in markdown.contexto(
        contexto.contexto(esc.banco, esc.bruno, c["id"], "cliente")
    )


def test_modelo_da_casa_aparece_sozinho(esc: Escritorio):
    for titulo, categoria in (
        ("Modelo de contestação bancária", "modelo"),
        ("Modelo de divórcio consensual", "modelo"),
        ("Pasta de modelos", "pasta"),
    ):
        caderno.registrar(
            esc.banco,
            esc.ana,
            "conhecimento",
            {"titulo": titulo, "categoria": categoria, "link": PASTA},
        )
    _, prazo = conferido(esc)
    d = trabalho.pegar(esc.banco, esc.bruno, prazo)
    assert [m["titulo"] for m in d["modelos"]] == [
        "Modelo de contestação bancária",
        "Pasta de modelos",
    ]
    assert PASTA in markdown.trabalho(d)


def test_nome_no_lugar_do_id_e_na_duvida_pergunta(esc: Escritorio):
    cliente, caso, processo = esc.caso_completo()
    p = {"descricao": "Réplica", "processo": "08012345620258200001", "responsavel": "Bruno"}
    r = caderno.registrar(esc.banco, esc.dora, "prazo", {**p, "data_fatal": "2030-01-10"})
    assert campos(esc, r["id"])["processo"] == processo["id"]
    novo = {"titulo": "Outro", "responsavel": "Bruno"}
    r = caderno.registrar(esc.banco, esc.bruno, "caso", {**novo, "cliente": "joao da silva"})
    assert campos(esc, r["id"])["cliente"] == cliente["id"]
    with pytest.raises(Invalido, match="pode ser: João da Silva"):  # gravar não adivinha
        caderno.registrar(esc.banco, esc.bruno, "caso", {**novo, "cliente": "João"})
    caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "João da Silva"})
    with pytest.raises(Invalido, match=r"João da Silva \(cliente cli_.*; João da Silva"):
        caderno.registrar(esc.banco, esc.bruno, "caso", {**novo, "cliente": "João da Silva"})
    with pytest.raises(NaoEncontrado, match="não tem acesso"):
        caderno.registrar(esc.banco, esc.bruno, "caso", {**novo, "cliente": "Zuleica"})


def test_nome_de_caso_sigiloso_nao_vaza(esc: Escritorio):
    esc.caso_completo(sigiloso=True)
    with pytest.raises(NaoEncontrado, match="não tem acesso") as nome:
        contexto.contexto(esc.banco, esc.carla, "Revisional FIES")
    with pytest.raises(NaoEncontrado, match="não tem acesso") as inventado:
        contexto.contexto(esc.banco, esc.carla, "Caso Que Não Existe")
    assert str(nome.value).replace("Revisional FIES", "") == str(inventado.value).replace(
        "Caso Que Não Existe", ""
    )


def test_quem_trabalha_sozinho_nao_precisa_dizer_quem_controla(esc: Escritorio):
    caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "Maria"})
    r = conexao.registrar(
        esc.banco, esc.bruno, "caso", campos={"titulo": "Inventário", "cliente": "Maria"}
    )
    c = campos(esc, r["id"])
    assert c["responsavel"] == esc.bruno.pessoa_id
    assert c["controlador"] == esc.dora.pessoa_id  # a única da controladoria
    assert "Dora Melo" in " ".join(r["alertas"])
    with pytest.raises(SemPermissao):
        caderno.registrar(esc.banco, esc.eva, "caso", {"titulo": "X", "cliente": "Maria"})


def test_pela_tela_cola_o_link(esc: Escritorio, web: TestClient):  # noqa: F811
    _, prazo = conferido(esc)
    v = views.gerar(esc.banco, esc.bruno, "trabalho", {"trabalho": prazo}, 24)["caminho"]
    assert "Está escrevendo a peça?" in web.get(v).text
    r = web.post(v, data={"link": DRIVE, "rascunho": "1"})
    assert r.status_code == 200 and "já vê" in r.json()["mensagem"]
    pagina = web.get(v).text
    assert f'href="{DRIVE}"' in pagina and "Entregar a peça" in pagina
    assert web.post(v, data={"link": DRIVE}).status_code == 200
    r = web.post(v, data={"link": DRIVE + "/recibo", "comprovante": "1"}).json()
    assert r["situacao"] == "cumprido" and any("não abre links" in a for a in r["alertas"])
    assert web.post(v, data={}).status_code in (409, 422)


async def test_um_pedido_e_a_peca_volta_na_conversa(esc: Escritorio):
    """O percurso que se quer curto: cliente cadastrado, uma chamada. E recusa em português."""
    esc.caso_completo()
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:
            r = await bruno.call_tool(
                "entregar", {"id": "João da Silva", "nome": "Parecer", "texto": "# Parecer"}
            )
            assert "/arquivo/" in texto(r)
            with pytest.raises(ToolError) as e:
                await bruno.call_tool("contexto_do_caso", {"caso": "x"})
            recusa = str(e.value)
            assert "falta `id`" in recusa and "`caso` não existe aqui" in recusa
            assert "Aceita: id, para" in recusa and "http" not in recusa
            with pytest.raises(ToolError, match="Arquivo é tipo documento"):
                await bruno.call_tool("registrar", {"tipo": "procuração", "campos": {}})
