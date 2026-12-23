"""MCP por HTTP de verdade: uvicorn numa thread e o cliente do FastMCP, com o token da pessoa."""

import contextlib
import json
import re
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from conftest import Escritorio
from fastmcp import Client
from fastmcp.exceptions import ToolError

from pauta import scripts
from pauta.config import Config
from pauta.main import criar_app
from pauta.servidor_mcp import SO_DE

FERRAMENTAS = {
    "chamado",
    "montar_escritorio",
    "diario",
    "importar",
    "roteiros",
    "triar",
    "contar_prazo",
    "pegar_trabalho",
    "entregar",
    "conferir",
    "encerrar_prazo",
    "quem_sabe",
    "marcar_visto",
    "responder_pedido",
    "passar",
    "onde_estamos",
    "contexto_do_caso",
    "linha_do_tempo",
    "agenda",
    "mover_compromisso",
    "link_da_tela",
    "link_para_cliente",
    "avisos",
    "diario_pelo_computador",
    "buscar_publicacoes",
    "processos_do_diario",
    "vigiar_termo",
    "salvar_roteiro",
    "ajustar_importacao",
    "propor_arrumacao",
    "decidir",
    "tipos",
    "equipe",
    "buscar",
    "ler",
    "registrar",
    "atualizar",
    "vincular",
    "painel",
    "protocolar",
    "arrumar",
    "scripts",
}


@contextlib.contextmanager
def servir(esc: Escritorio):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    app = criar_app(Config(banco=esc.banco, escritorio="Escritório Teste"))
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    limite = time.time() + 10
    while not srv.started:
        if time.time() > limite:
            raise RuntimeError("servidor não subiu")
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{porta}/mcp"
    finally:
        srv.should_exit = True
        thread.join(timeout=10)


@pytest.fixture
def url(esc: Escritorio):
    with servir(esc) as endereco:
        yield endereco


def texto(resultado) -> str:
    return resultado.content[0].text


async def test_ferramentas_do_nucleo(esc: Escritorio, url: str):
    async with Client(url, auth=esc.tokens["bruno"]) as cliente:
        nomes = {f.name for f in await cliente.list_tools()}
        de_outros = {f for f, papeis in SO_DE.items() if "advogado" not in papeis}
        # sem executor ligado e sem scripts liberados, as duas nem aparecem
        assert nomes == FERRAMENTAS - de_outros - {"protocolar", "scripts"}
        # some da lista, e o serviço recusa mesmo assim
        with pytest.raises(ToolError, match="sócio"):
            await cliente.call_tool("montar_escritorio")
    async with Client(url, auth=esc.tokens["ana"]) as ana:
        assert {f.name for f in await ana.list_tools()} == FERRAMENTAS - {
            "protocolar",
            "scripts",
        }
        guia = texto(await ana.call_tool("montar_escritorio"))
        assert "Como conduzir" in guia and "prazo.data_fatal" in guia
        lista = [{"nome": "Maria Alves", "papel": "secretária"}]
        r = texto(await ana.call_tool("montar_escritorio", {"equipe": lista}))
        assert "Nada foi gravado" in r
        r = texto(await ana.call_tool("montar_escritorio", {"equipe": lista, "confirmar": True}))
        assert "/equipe/" in r and "pauta_" not in r  # o acesso não passa pela conversa
        r = await ana.call_tool(
            "importar",
            {"sistema": "print", "tabela": "Nome;CPF\nJoão da Silva;\n"},
        )
        assert "confira" in texto(r)


async def test_conversa_do_advogado_e_da_socia(esc: Escritorio, url: str):
    async with Client(url, auth=esc.tokens["bruno"]) as bruno:
        inicio = texto(await bruno.call_tool("onde_estamos"))
        assert "Bruno Costa" in inicio and "advogado" in inicio

        cliente = (
            await bruno.call_tool(
                "registrar", {"tipo": "cliente", "campos": {"nome": "João da Silva"}}
            )
        ).structured_content
        caso = (
            await bruno.call_tool(
                "registrar",
                {
                    "tipo": "caso",
                    "campos": {
                        "titulo": "Revisional FIES",
                        "cliente": cliente["id"],
                        "responsavel": "Bruno",
                        "controlador": "Dora Melo",
                    },
                },
            )
        ).structured_content
        await bruno.call_tool(
            "registrar",
            {
                "tipo": "processo",
                "campos": {"numero": "0801234-56.2025.8.20.0001", "caso": caso["id"]},
            },
        )

    async with Client(url, auth=esc.tokens["ana"]) as ana:
        achado = texto(await ana.call_tool("buscar", {"texto": "revisional"}))
        assert caso["id"] in achado
        ficha = texto(await ana.call_tool("ler", {"id": caso["id"]}))
        assert "Revisional FIES" in ficha and "versao=1" in ficha
        assert re.search(r"Bruno Costa via ia · conexão pauta_[\w-]+: registrou", ficha)


async def test_estado_protegido_explicado_para_a_ia(esc: Escritorio, url: str):
    _, _, processo = esc.caso_completo()
    async with Client(url, auth=esc.tokens["dora"]) as dora:
        prazo = (
            await dora.call_tool(
                "registrar",
                {
                    "tipo": "prazo",
                    "campos": {
                        "descricao": "Contestação",
                        "processo": processo["id"],
                        "responsavel": "Bruno",
                        "data_fatal": "2027-01-15",
                    },
                },
            )
        ).structured_content
        with pytest.raises(ToolError) as erro:
            await dora.call_tool(
                "atualizar", {"id": prazo["id"], "versao": 1, "campos": {"situacao": "cumprido"}}
            )
    assert "R-92" in str(erro.value) and "conferir" in str(erro.value)


async def test_sem_token_ou_token_invalido(esc: Escritorio, url: str):
    """Recusa na porta, com 401: é o que faz o aplicativo abrir a tela de login."""
    for cabecalho in ({}, {"Authorization": "Bearer pauta_invalido"}):
        r = httpx.post(url, json={}, headers=cabecalho)
        assert r.status_code == 401 and "resource_metadata" in r.headers["www-authenticate"]


async def test_tipos_e_equipe(esc: Escritorio, url: str):
    async with Client(url, auth=esc.tokens["eva"]) as eva:
        prazo = texto(await eva.call_tool("tipos", {"tipo": "prazo"}))
        assert "data_fatal**" in prazo and "protegidos" in prazo
        assert "Dora Melo" in texto(await eva.call_tool("equipe"))
        with pytest.raises(ToolError) as erro:
            await eva.call_tool("tipos", {"tipo": "planeta"})
    assert "Tipos disponíveis" in str(erro.value)


async def test_resultado_estruturado_do_registro(esc: Escritorio, url: str):
    async with Client(url, auth=esc.tokens["ana"]) as ana:
        r = await ana.call_tool("registrar", {"tipo": "nota", "campos": {"titulo": "Ata"}})
    assert r.structured_content["versao"] == 1
    assert json.loads(texto(r))["tipo"] == "nota"


async def test_dia_a_dia_pela_ia(esc: Escritorio, url: str):
    _, caso, _ = esc.caso_completo()
    async with Client(url, auth=esc.tokens["ana"]) as ana:
        view = await ana.call_tool("link_da_tela", {"tela": "agenda", "de": "escritorio"})
        assert "/v/" in view.structured_content["url"]
        envio = await ana.call_tool("link_para_cliente", {"id": caso["id"]})
        assert "/enviar/" in envio.structured_content["url"]
        resumo = texto(
            await ana.call_tool("contexto_do_caso", {"id": caso["id"], "para": "cliente"})
        )
        assert "Revisional FIES" in resumo and "linguagem simples" in resumo
        assert "Linha do tempo" in texto(await ana.call_tool("linha_do_tempo", {"id": caso["id"]}))
        assert "Agenda" in texto(await ana.call_tool("agenda", {"pessoa": "escritorio"}))


async def test_mcp_enxuto(esc: Escritorio, url: str):
    """A lista de ferramentas entra em toda conversa: tem teto. E texto não vai duplicado."""
    for quem in (esc.ana, esc.bruno):  # o pior caso: com scripts
        scripts.liberar(esc.banco, esc.ana, quem.pessoa_id, True)
    for quem, teto in (("bruno", 10_000), ("ana", 12_000)):
        async with Client(url, auth=esc.tokens[quem]) as cliente:
            # o que o modelo lê: nome, descrição e parâmetros
            tamanho = sum(
                len(json.dumps([f.name, f.description, f.input_schema], ensure_ascii=False))
                for f in await cliente.list_tools()
            )
        assert tamanho < teto, f"{quem}: {tamanho} caracteres"
    async with Client(url, auth=esc.tokens["bruno"]) as bruno:
        ferramentas = await bruno.list_tools()
        assert all(f.title for f in ferramentas)  # há IA que ignora ferramenta sem título
        r = await bruno.call_tool("onde_estamos")
        assert r.structured_content is None
        # as instruções só citam ferramentas que existem
        from pauta.servidor_mcp import INSTRUCOES

        citadas = set(re.findall(r"`([a-z_]+)`", INSTRUCOES)) - {
            "versao",
            "desde",
            "alertas",
            "dias",
            "id_externo",
            "id",
            "nome",
            "link",
            "texto",
            "cliente",
            "pasta",
            "parecida_com",
            "noticias",
            "enviada_em",
            "casos",
            "abrange",
        }
        assert citadas <= FERRAMENTAS


async def test_passagem_pela_ia(esc: Escritorio, url: str):
    _, caso, _ = esc.caso_completo()
    async with Client(url, auth=esc.tokens["bruno"]) as bruno:
        nota = {
            "quadro": "em perícia",
            "pendencias": "quesitos",
            "riscos": "nenhum",
            "proximos_passos": "ligar para o perito",
        }
        r = await bruno.call_tool("passar", {"item": caso["id"], "para": "Carla", **nota})
        await bruno.call_tool("passar", {"confirmar": r.structured_content["id"]})
    async with Client(url, auth=esc.tokens["carla"]) as carla:
        assert "Bruno passou para você" in texto(await carla.call_tool("onde_estamos"))
        dossie = texto(await carla.call_tool("contexto_do_caso", {"id": caso["id"]}))
        assert "ligar para o perito" in dossie
        assert "Carla Dias" in texto(await carla.call_tool("quem_sabe", {"assunto": "FIES"}))
        await carla.call_tool("marcar_visto")
        assert "passou para você" not in texto(await carla.call_tool("onde_estamos"))


async def test_noticia_ao_cliente_pela_ia(esc: Escritorio, url: str):
    """O ciclo inteiro com as ferramentas que já existiam, pelo nome do cliente."""
    cliente, _, _ = esc.caso_completo()
    async with Client(url, auth=esc.tokens["bruno"]) as bruno:

        async def chamar(ferramenta: str, **p):
            return (await bruno.call_tool(ferramenta, p)).structured_content

        mensal = {"noticias": "mensal"}
        await chamar("atualizar", id=cliente["id"], versao=1, campos=mensal)
        caixa = texto(await bruno.call_tool("onde_estamos"))
        assert "Notícias a escrever" in caixa and "ainda não recebeu nenhuma" in caixa
        campos = {"cliente": "João da Silva", "texto": "A perícia foi marcada."}
        n = await chamar("registrar", tipo="noticia", campos=campos)
        assert "A perícia foi marcada." in texto(await bruno.call_tool("onde_estamos"))
        r = await chamar("conferir", id=n["id"], certo=True)
        assert "/cliente/" in r["link"] and r["link"] in r["recado"]
        outro = await chamar("link_para_cliente", para="noticias", id="João da Silva")
        assert "/cliente/" in outro["link"]
        assert "falta mandar" in texto(await bruno.call_tool("onde_estamos"))
