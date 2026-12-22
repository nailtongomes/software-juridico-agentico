"""Executor de exemplo da porta `executor_tribunal/v1` do Pauta.

Copie, escreva `protocolar` e rode ao lado do seu sistema:

    PAUTA_URL=https://pauta.seu-escritorio.adv.br PAUTA_CHAVE=porta_... python executor_tribunal.py

Só precisa de `httpx`. O contrato está em docs/portas/executor_tribunal.md.
"""

import hashlib
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass
class Recibo:
    arquivo: bytes
    nome: str
    protocolado_em: str  # ISO 8601 com fuso: a hora que está no recibo
    numero: str = ""


class NaoSaiu(Exception):
    """Certeza de que nada foi enviado ao tribunal: credencial recusada, processo não achado…"""


Protocolar = Callable[[dict[str, Any], list[tuple[str, bytes]]], Recibo]


def protocolar(pedido: dict[str, Any], arquivos: list[tuple[str, bytes]]) -> Recibo:
    raise NaoSaiu("Este é só o exemplo: escreva aqui a conversa com o tribunal.")


def passo(http: httpx.Client, fazer: Protocolar) -> str | None:
    """Atende um pedido. Devolve a situação, ou None se a fila está vazia."""
    r = http.post("reservar").raise_for_status()
    if r.status_code == 204:
        return None
    pedido = r.json()
    base = f"pedidos/{pedido['id']}"
    try:
        arquivos = []
        for a in pedido["arquivos"]:
            dados = http.get(f"{base}/arquivos/{a['id']}").raise_for_status().content
            if hashlib.sha256(dados).hexdigest() != a["sha256"]:
                raise NaoSaiu(f"O arquivo {a['nome']} chegou incompleto.")
            arquivos.append((a["nome"], dados))
    except httpx.HTTPError:
        return _falha(http, base, "Não consegui baixar os arquivos.", nao_saiu=True)
    except NaoSaiu as motivo:
        return _falha(http, base, str(motivo), nao_saiu=True)
    try:
        recibo = fazer(pedido, arquivos)
    except NaoSaiu as motivo:
        return _falha(http, base, str(motivo), nao_saiu=True)
    except Exception:  # caiu no meio: pode ter saído, e quem descobre é uma pessoa
        return _falha(http, base, "Caiu durante o envio.", nao_saiu=False)
    for espera in (0, 5, 30, 120):  # repetir a entrega do recibo é seguro; repetir o envio, não
        time.sleep(espera)
        try:
            r = http.post(
                f"{base}/comprovante",
                files={"arquivo": (recibo.nome, recibo.arquivo)},
                data={"protocolado_em": recibo.protocolado_em, "numero": recibo.numero},
            )
            return r.raise_for_status().json()["situacao"]
        except httpx.HTTPError:
            continue
    return "conferir"  # sem resposta do Pauta: ele alerta a equipe depois de uma hora


def _falha(http: httpx.Client, base: str, motivo: str, nao_saiu: bool) -> str:
    r = http.post(f"{base}/falha", json={"motivo": motivo[:300], "nao_saiu": nao_saiu})
    return r.raise_for_status().json()["situacao"]


def main() -> None:
    with httpx.Client(
        base_url=os.environ["PAUTA_URL"].rstrip("/") + "/v1/portas/executor_tribunal/",
        headers={"Authorization": f"Bearer {os.environ['PAUTA_CHAVE']}"},
        timeout=60,
    ) as http:
        for p in http.get("em-andamento").raise_for_status().json():
            # reservado antes de cair: não refaz, pede conferência
            _falha(http, f"pedidos/{p['id']}", "O sistema reiniciou no meio do envio.", False)
        while True:
            try:
                situacao = passo(http, protocolar)
            except httpx.HTTPError as erro:
                print("sem resposta do Pauta:", type(erro).__name__, flush=True)
                situacao = None
            if situacao:
                print(situacao, flush=True)
            else:
                time.sleep(30)


if __name__ == "__main__":
    main()
