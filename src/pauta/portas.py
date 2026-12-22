"""Portas para sistemas de fora (R-90, R-91). Contrato em docs/portas/executor_tribunal.md.

O executor vem buscar (não há endereço dele para configurar), com o token que o sócio gerou. O
token abre só esta porta: não lê casos, clientes nem agenda.
"""

import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, Header, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from pauta import documentos, protocolos
from pauta.config import Config
from pauta.erros import Invalido


class Andamento(BaseModel):
    texto: str = Field(max_length=300)


class Falha(BaseModel):
    motivo: str = Field(min_length=1, max_length=300, description="em português, para a pessoa")
    nao_saiu: bool = Field(description="true só com certeza de que nada foi enviado ao tribunal")


def _banco(request: Request) -> Path:
    return request.app.state.banco


def _extensao(
    request: Request, authorization: Annotated[str | None, Header()] = None
) -> dict[str, Any]:
    token = authorization or ""
    token = token[7:].strip() if token.lower().startswith("bearer ") else None
    return protocolos.autenticar(_banco(request), token)


Banco = Annotated[Path, Depends(_banco)]
Extensao = Annotated[dict[str, Any], Depends(_extensao)]


def rotas_da_porta(cfg: Config) -> APIRouter:
    r = APIRouter(prefix="/v1/portas/executor_tribunal", tags=["porta executor_tribunal/v1"])
    guarda = documentos.GuardaLocal(cfg.pasta_arquivos)

    @r.post("/reservar", summary="Reserva o próximo pedido (204: fila vazia)", response_model=None)
    def reservar(banco: Banco, ext: Extensao) -> dict[str, Any] | Response:
        return protocolos.reservar(banco, ext) or Response(status_code=204)

    @r.get("/em-andamento", summary="O que este executor reservou e não terminou")
    def em_andamento(banco: Banco, ext: Extensao) -> list[dict[str, Any]]:
        return protocolos.em_andamento(banco, ext)

    @r.get("/pedidos/{pedido}/arquivos/{doc}", summary="Baixa a peça ou um anexo")
    def arquivo(banco: Banco, ext: Extensao, pedido: str, doc: str) -> FileResponse:
        caminho, nome = protocolos.arquivo(banco, ext, guarda, pedido, doc)
        return FileResponse(caminho, filename=nome, headers={"Cache-Control": "no-store"})

    @r.post("/pedidos/{pedido}/andamento", summary="Conta à pessoa em que pé está")
    def andamento(banco: Banco, ext: Extensao, pedido: str, corpo: Andamento) -> dict[str, Any]:
        return protocolos.andamento(banco, ext, pedido, corpo.texto)

    @r.post("/pedidos/{pedido}/falha", summary="Não deu certo, ou não dá para saber")
    def falha(banco: Banco, ext: Extensao, pedido: str, corpo: Falha) -> dict[str, Any]:
        return protocolos.falhou(banco, ext, pedido, corpo.motivo, corpo.nao_saiu)

    @r.post("/pedidos/{pedido}/comprovante", summary="Entrega o comprovante e encerra o prazo")
    def comprovante(
        banco: Banco,
        ext: Extensao,
        pedido: str,
        arquivo: Annotated[UploadFile, File()],
        protocolado_em: Annotated[str, Form(description="ISO 8601 com fuso, a hora do tribunal")],
        numero: Annotated[str, Form(max_length=80)] = "",
    ) -> dict[str, Any]:
        with tempfile.TemporaryFile() as f:
            shutil.copyfileobj(arquivo.file, f)
            f.seek(0)
            return protocolos.comprovar(
                banco,
                ext,
                guarda,
                pedido,
                documentos.Arquivo(arquivo.filename or "comprovante.pdf", f),
                _dia(protocolado_em, cfg.fuso),
                numero,
            )

    return r


def _dia(texto: str, fuso: str) -> str:
    """O dia do protocolo em Brasília: 23h50 de lá não pode virar o dia seguinte daqui."""
    try:
        quando = datetime.fromisoformat(texto)
    except ValueError:
        raise Invalido("protocolado_em inválido.", "Use ISO 8601 com fuso.") from None
    if quando.tzinfo:
        quando = quando.astimezone(ZoneInfo(fuso))
    return quando.date().isoformat()
