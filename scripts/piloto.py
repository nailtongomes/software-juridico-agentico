"""uv run python scripts/piloto.py — ensaio HTTP em um escritório descartável."""

import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import uvicorn

from prumo import assentos, caderno, db, estacao, importacao, modelo, pessoas
from prumo.config import Config
from prumo.main import criar_app
from prumo.relogio import hoje


def piloto(banco: Path):
    socio = modelo.popular(banco)["nailton"]
    atlas = next(x["id"] for x in estacao.ler(banco, socio)["equipe"] if x["nome"] == "Atlas")
    chave = pessoas.criar_token(banco, atlas)
    with db.leitura(banco) as con:
        processo = next(
            p for p in assentos.sem_cadastro(con, socio, True) if p["cliente"] == "Pedro das Dunas"
        )
    trecho = "AUTOR: Pedro das Dunas"
    caderno.registrar(
        banco,
        socio,
        "publicacao",
        {"processo": processo["id"], "data": hoje().isoformat(), "teor": trecho},
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        link = assentos.ocupar(banco, socio, "cadastro", "Piloto", url_publica=url)["url"]
        app = criar_app(Config(banco=banco, url_publica=url))
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="error"))
        t = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        t.start()
        try:
            for _ in range(500):
                if server.started:
                    break
                time.sleep(0.02)
            else:
                raise RuntimeError("O servidor local não iniciou.")
            with httpx.Client(base_url=url, trust_env=False, timeout=15) as c:

                def consultar(_):
                    inicio = time.perf_counter()
                    r = c.get("/v1/fila", headers={"Authorization": f"Bearer {chave}"})
                    assert r.status_code == 200 and r.json()["fila"]
                    return 1000 * (time.perf_counter() - inicio)

                with ThreadPoolExecutor(10) as pool:
                    tempos = sorted(pool.map(consultar, range(100)))
                print(f"100 consultas em 10 threads com uma credencial. P95 {tempos[94]:.0f} ms.")
                guia = c.get(link).text
                assert trecho in guia and processo["numero"] in guia
                pedido = {
                    "linhas": [dict(processo=processo["numero"], polo="ativo", trecho=trecho)]
                }

                def enviar(_):
                    r = c.post(link + "/cadastro", json=pedido)
                    assert r.status_code == 200
                    return r.json()["sugestoes"]

                with ThreadPoolExecutor(8) as pool:
                    assert sum(pool.map(enviar, range(8))) == 1
                [lote] = importacao.listar(banco, socio)
                assert processo["numero"] not in c.get(link).text
                importacao.gravar(banco, socio, lote["id"])
                with db.leitura(banco) as con:
                    ficha = next(
                        p
                        for p in assentos.sem_cadastro(con, socio, True)
                        if p["id"] == processo["id"]
                    )
                    assert set(ficha["falta"]) == set(processo["falta"]) - {"polo"}
                print("8 envios, 1 lote. Após aprovação parcial, as lacunas voltaram à fila.")
        finally:
            server.should_exit = True
            t.join(10)


if __name__ == "__main__":
    with TemporaryDirectory() as pasta:
        piloto(Path(pasta) / "piloto.db")
