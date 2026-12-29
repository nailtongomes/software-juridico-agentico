"""Consulta o DJEN por este computador, a pedido do Prumo (R-474, R-475).

O CNJ recusa servidores de hospedagem. Deixe este programa numa máquina que ele atenda, e o Prumo
encaminha a consulta para cá. Um arquivo só, e só o Python (3.9 ou mais novo), sem instalar nada:

    PRUMO_MAQUINAS_CHAVE=... python maquina.py --porta 8200

Responde no mesmo caminho do CNJ, com a resposta dele sem mexer. Quem não tem a chave não passa, e
com ela só se chega à consulta de comunicações e ao endereço do caderno do dia: isto não é um
proxy. O registro diz o caminho e o resultado, nunca a OAB nem o nome consultado.
"""

import argparse
import hmac
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CNJ = "https://comunicaapi.pje.jus.br"
CONSULTA = "/api/v1/comunicacao"
CADERNO = re.compile(r"/api/v1/caderno/[A-Z0-9]{2,8}/\d{4}-\d{2}-\d{2}/[DE]")
PARAMETROS = {
    *("numeroOab", "ufOab", "nomeParte", "numeroProcesso", "siglaTribunal"),
    *("dataDisponibilizacaoInicio", "dataDisponibilizacaoFim", "itensPorPagina", "pagina"),
}
PAUSA = 1.0  # segundos entre consultas: o serviço é público e tem limite por endereço
MAXIMO = 30_000_000  # bytes de uma resposta
ESPERA = 60


class SemDesvio(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kw):
        return None  # a resposta do CNJ não escolhe aonde esta máquina vai


_abrir = urllib.request.build_opener(SemDesvio).open
_vez = threading.Lock()


def endereco(pedido):
    """O endereço no CNJ, ou None se não é o que esta máquina faz."""
    caminho, _, busca = pedido.partition("?")
    if CADERNO.fullmatch(caminho):
        return CNJ + caminho
    if caminho != CONSULTA:
        return None
    campos = urllib.parse.parse_qsl(busca)
    if not campos or any(nome not in PARAMETROS or len(v) > 200 for nome, v in campos):
        return None
    return CNJ + caminho + "?" + urllib.parse.urlencode(campos)


def consultar(url):
    """(código, corpo). Uma por vez, com folga: o limite do CNJ é por endereço de internet."""
    pedido = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": "prumo"}
    )
    with _vez:
        try:
            with _abrir(pedido, timeout=ESPERA) as r:
                corpo = r.read(MAXIMO + 1)
                return (r.status, corpo) if len(corpo) <= MAXIMO else (502, b"")
        except urllib.error.HTTPError as erro:
            return erro.code, b""
        except OSError:
            return 504, b""
        finally:
            time.sleep(PAUSA)


class Atende(BaseHTTPRequestHandler):
    chave = ""
    timeout = 120
    server_version, sys_version = "prumo-maquina", ""

    def do_GET(self):
        if self.path == "/saude":
            return self.dizer(200, {"ok": True})
        veio = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if not hmac.compare_digest(veio.encode(), self.chave.encode()):
            return self.dizer(401, {"erro": "Chave errada."})
        url = endereco(self.path)
        if not url:
            return self.dizer(404, {"erro": "Esta máquina só consulta o DJEN."})
        codigo, corpo = consultar(url)
        return self.dizer(codigo, corpo)

    def dizer(self, codigo, corpo):
        if not isinstance(corpo, bytes):
            corpo = json.dumps(corpo, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def log_request(self, code="-", size="-"):
        print(time.strftime("%d/%m %H:%M:%S"), self.path.partition("?")[0], code, flush=True)

    def log_message(self, *_args):
        return


def servir(chave, porta=8200, host="127.0.0.1"):
    if len(chave) < 20:
        raise SystemExit(
            "Falta a chave, com 20 letras ou mais, em PRUMO_MAQUINAS_CHAVE. A mesma vai no .env do "
            "Prumo. Para criar uma: prumo maquina --nova-chave"
        )
    dela = type("Dela", (Atende,), {"chave": chave})
    servidor = ThreadingHTTPServer((host, porta), dela)
    servidor.daemon_threads = True
    print(f"Consultando o DJEN para o Prumo em http://{host}:{servidor.server_port}", flush=True)
    return servidor


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Consulta o DJEN a pedido do Prumo.")
    p.add_argument("--porta", type=int, default=8200)
    p.add_argument("--host", default="127.0.0.1")
    a = p.parse_args()
    servir(os.environ.get("PRUMO_MAQUINAS_CHAVE", "").strip(), a.porta, a.host).serve_forever()
