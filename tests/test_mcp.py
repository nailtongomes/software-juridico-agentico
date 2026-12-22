"""MCP por HTTP de verdade: uvicorn numa thread e o cliente do FastMCP, com o token da pessoa."""

import contextlib
import json
import socket
import threading
import time

import pytest
import uvicorn
from conftest import Escritorio
from fastmcp import Client
from fastmcp.exceptions import ToolError

from pauta.config import Config
from pauta.main import criar_app

FERRAMENTAS = {
    "onde_estamos",
    "contexto_do_caso",
    "linha_do_tempo",
    "agenda",
    "mover_compromisso",
    "gerar_view",
    "tipos",
    "equipe",
    "buscar",
    "ler",
    "registrar",
    "atualizar",
    "vincular",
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
        assert nomes == FERRAMENTAS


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
        assert "Bruno Costa via ia: registrou" in ficha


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
    assert "R-92" in str(erro.value) and "conferir_prazo" in str(erro.value)


async def test_sem_token_ou_token_invalido(esc: Escritorio, url: str):
    async with Client(url, auth="pauta_invalido") as intruso:
        with pytest.raises(ToolError) as erro:
            await intruso.call_tool("onde_estamos")
    assert "Token inválido" in str(erro.value)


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
        view = await ana.call_tool("gerar_view", {"modelo": "agenda", "pessoa": "escritorio"})
        assert "/v/" in view.structured_content["url"]
        envio = await ana.call_tool(
            "gerar_view", {"modelo": "envio_documentos", "cliente_ou_caso": caso["id"]}
        )
        assert "/enviar/" in envio.structured_content["url"]
        resumo = texto(
            await ana.call_tool("contexto_do_caso", {"id": caso["id"], "para": "cliente"})
        )
        assert "Revisional FIES" in resumo and "linguagem simples" in resumo
        assert "Linha do tempo" in texto(await ana.call_tool("linha_do_tempo", {"id": caso["id"]}))
        assert "Agenda" in texto(await ana.call_tool("agenda", {"pessoa": "escritorio"}))
