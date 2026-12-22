"""Pauta e CNJ de mentira: ensaia num Windows o computador que lê o diário (ensaio_leitor.ps1)."""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORTA = int(sys.argv[1])
CASA = f"http://127.0.0.1:{PORTA}"
FONTE = Path(__file__).parents[2] / "src" / "pauta"
contas = {"entregar": 0, "falhou": 0}
JANELA = {"oab": "RN 2002", "de": "2026-03-10", "ate": "2026-03-12", "tipo": "dia"}
VAZIO = {"cadernos": [], "oabs": [], "sal": "", "processos": [], "textos": [], "padroes": []}


class Porta(BaseHTTPRequestHandler):
    def responder(self, corpo, tipo="application/json"):
        dados = corpo if isinstance(corpo, str) else json.dumps(corpo)
        self.send_response(200)
        self.send_header("Content-Type", f"{tipo}; charset=utf-8")
        self.end_headers()
        self.wfile.write(dados.encode())

    def do_GET(self):
        caminho = self.path.split("?")[0]
        if caminho.endswith("/instalar.ps1"):
            texto = (FONTE / "coletor.ps1").read_text(encoding="utf-8")
            self.responder(texto.replace("__PAUTA__", f"{CASA}/diario/x"), "text/plain")
        elif caminho.endswith("/coletor.py"):
            texto = (FONTE / "coletor.py").read_text(encoding="utf-8")
            texto = texto.replace("__PAUTA__", f"{CASA}/diario/x")
            texto = texto.replace("https://comunicaapi.pje.jus.br", CASA)
            self.responder(texto, "text/plain")
        elif caminho.endswith("/janelas"):
            self.responder({"janelas": [JANELA]})
        elif caminho.endswith("/cadernos"):
            self.responder(VAZIO)
        elif caminho.endswith("/comunicacao"):
            self.responder({"status": "success", "count": 0, "items": []})
        else:
            self.responder(contas)

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        contas[self.path.rsplit("/", 1)[1]] += 1
        self.responder({"novas": 0, "repetidas": 0, "falhas": []})

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("127.0.0.1", PORTA), Porta).serve_forever()
