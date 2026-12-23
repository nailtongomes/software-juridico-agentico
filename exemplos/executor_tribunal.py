"""Executor de exemplo da porta `executor_tribunal/v1` do Pauta.

Copie, escreva `baixar` e `protocolar` e rode ao lado do seu sistema:

    PAUTA_URL=https://pauta.seu-escritorio.adv.br PAUTA_CHAVE=porta_... python executor_tribunal.py

Só precisa de `httpx`. Os arquivos não passam pelo Pauta: ele manda o link de cada PDF, e o executor
baixa com o acesso que o escritório deu a ele no Drive. O comprovante volta do mesmo jeito: salve no
Drive e devolva o link, com o texto que está escrito nele.

O contrato está em docs/portas/executor_tribunal.md.
"""

import os
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

import httpx


@dataclass
class Recibo:
    link: str  # onde o comprovante ficou guardado, no Drive
    texto: str  # o que está escrito nele: o prazo só se encerra se trouxer o número do processo
    protocolado_em: str  # ISO 8601 com fuso: a hora que está no recibo
    numero: str = ""


class NaoSaiu(Exception):
    """Certeza de que nada foi enviado ao tribunal: credencial recusada, processo não achado…"""


Baixar = Callable[[str], bytes]
Protocolar = Callable[[dict[str, Any], list[tuple[str, bytes]]], Recibo]


def baixar(link: str) -> bytes:
    raise NaoSaiu("Este é só o exemplo: escreva aqui como baixar do Drive do escritório.")


def protocolar(pedido: dict[str, Any], arquivos: list[tuple[str, bytes]]) -> Recibo:
    raise NaoSaiu("Este é só o exemplo: escreva aqui a conversa com o tribunal.")


def passo(http: httpx.Client, trazer: Baixar, fazer: Protocolar) -> str | None:
    """Atende um pedido. Devolve a situação, ou None se a fila está vazia."""
    r = http.post("reservar").raise_for_status()
    if r.status_code == 204:
        return None
    pedido = r.json()
    base = f"pedidos/{pedido['id']}"
    try:
        arquivos = []
        for a in pedido["arquivos"]:
            dados = trazer(a["link"])
            # sem acesso, o Drive devolve a página de entrada, e ela não pode ir ao tribunal
            if not dados.startswith(b"%PDF-"):
                raise NaoSaiu(f"O link de {a['nome']} não abriu um PDF.")
            arquivos.append((a["nome"], dados))
    except NaoSaiu as motivo:
        return _falha(http, base, str(motivo), nao_saiu=True)
    except Exception:  # nada foi ao tribunal ainda
        return _falha(http, base, "Não consegui baixar os arquivos.", nao_saiu=True)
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
                json=asdict(recibo),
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
                situacao = passo(http, baixar, protocolar)
            except httpx.HTTPError as erro:
                print("sem resposta do Pauta:", type(erro).__name__, flush=True)
                situacao = None
            if situacao:
                print(situacao, flush=True)
            else:
                time.sleep(30)


if __name__ == "__main__":
    main()
