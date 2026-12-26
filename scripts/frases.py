"""A IA acha a ferramenta certa? Pedidos do dia a dia num escritório fictício e descartável (D-127).

Cada frase de `frases.json` roda no Têmis de verdade, com o banco da demonstração. Conta como acerto
a ferramenta esperada, com os parâmetros esperados, ter dado certo em até 6 passos. Nada sai para
fora além das frases e dos dados inventados.

Com um modelo gratuito, no próprio computador (Ollama):
    ollama pull qwen3
    uv run python scripts/frases.py --modelo qwen3

Com um serviço pago que fale o formato chat/completions, a chave vai na variável FRASES_CHAVE:
    uv run python scripts/frases.py --url https://endereco-do-servico/v1 --modelo nome-do-modelo
"""

import argparse
import asyncio
import contextlib
import json
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
import threading
import time
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from fastmcp import Client
from fastmcp.exceptions import ToolError

from temis import db, demonstracao, servidor_mcp
from temis.config import Config
from temis.main import criar_app
from temis.relogio import DIAS, hoje

FRASES = Path(__file__).with_name("frases.json")
PASSOS = 6
SEGUE = "Sim, pode seguir com o que você tem."  # a pessoa responde uma vez; depois, a IA se vira
MAX_RESPOSTA = 6_000  # o que volta de cada ferramenta: cabe no contexto de um modelo pequeno
META = 90

Mensagem = dict[str, Any]
Modelo = Callable[[list[Mensagem], list[dict[str, Any]]], Awaitable[Mensagem]]


def modelo_por_http(url: str, nome: str, chave: str, temperatura: float | None) -> Modelo:
    cabecalho = {"Authorization": f"Bearer {chave}"} if chave else {}
    extra = {} if temperatura is None else {"temperature": temperatura}

    async def responder(mensagens: list[Mensagem], ferramentas: list[dict[str, Any]]) -> Mensagem:
        corpo = {"model": nome, "messages": mensagens, "tools": ferramentas, **extra}
        async with httpx.AsyncClient(timeout=600) as http:
            r = await http.post(
                f"{url.rstrip('/')}/chat/completions", json=corpo, headers=cabecalho
            )
        if r.is_error:
            raise SystemExit(f"O modelo recusou ({r.status_code}): {r.text[:300]}")
        return r.json()["choices"][0]["message"]

    return responder


@contextlib.contextmanager
def servir(banco: Path) -> Iterator[str]:
    """Um Têmis só para esta frase, sem e-mail, sem pedido a quem o faz e sem ir ao CNJ."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    cfg = Config(
        banco=banco,
        escritorio="N3W Advocacia",
        djen_url="http://127.0.0.1:9",
        email_servidor="",
        chamados_token="",
        aviso_url="",
        rotinas=False,
    )
    srv = uvicorn.Server(
        uvicorn.Config(criar_app(cfg), host="127.0.0.1", port=porta, log_level="critical")
    )
    fio = threading.Thread(target=srv.run, daemon=True)
    fio.start()
    while not srv.started:
        if not fio.is_alive():
            raise SystemExit("O Têmis de teste não subiu.")
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{porta}/mcp"
    finally:
        srv.should_exit = True
        fio.join(timeout=5)


def serve(caso: dict[str, Any], nome: str, dados: dict[str, Any]) -> bool:
    """É a chamada esperada? `true` pede o parâmetro; texto ou lista, um destes valores."""
    esperadas = caso["espera"] if isinstance(caso["espera"], list) else [caso["espera"]]
    if nome not in esperadas:
        return False
    for campo, quer in caso.get("com", {}).items():
        veio = dados.get(campo)
        if quer is True:
            certo = bool(veio)
        elif isinstance(veio, dict):  # `campos` precisa trazer este
            certo = quer in veio
        else:
            certo = veio in (quer if isinstance(quer, list) else [quer])
        if not certo:
            return False
    return True


async def conversar(caso: dict[str, Any], url: str, token: str, modelo: Modelo) -> dict[str, Any]:
    """Uma frase, do pedido até a ferramenta certa ou o fim dos passos."""
    caminho: list[dict[str, Any]] = []
    acertou = respondeu = False
    async with Client(url, auth=token) as cliente:
        ferramentas = [
            {
                "type": "function",
                "function": {
                    "name": f.name,
                    "description": f.description,
                    "parameters": f.input_schema,
                },
            }
            for f in await cliente.list_tools()
        ]
        hoje_e = f"Hoje é {DIAS[hoje().weekday()]}, {hoje().isoformat()}."
        mensagens: list[Mensagem] = [
            {"role": "system", "content": f"{servidor_mcp.INSTRUCOES}\n\n{hoje_e}"},
            {"role": "user", "content": caso["diga"]},
        ]
        for _ in range(PASSOS):
            r = await modelo(mensagens, ferramentas)
            pedidos = r.get("tool_calls") or []
            mensagens.append(
                {"role": "assistant", "content": r.get("content") or "", "tool_calls": pedidos}
                if pedidos
                else {"role": "assistant", "content": r.get("content") or "(sem resposta)"}
            )
            if not pedidos:
                if respondeu:
                    break
                respondeu = True
                mensagens.append({"role": "user", "content": SEGUE})
                continue
            for p in pedidos:
                nome, dados, erro, volta = await _chamar(cliente, p["function"])
                caminho.append({"ferramenta": nome, "dados": dados, "erro": erro})
                mensagens.append(
                    {"role": "tool", "tool_call_id": p.get("id", ""), "content": volta}
                )
                if not erro and serve(caso, nome, dados):
                    acertou = True
                    break
            if acertou:
                break
    return {
        "diga": caso["diga"],
        "quem": caso["quem"],
        "espera": caso["espera"],
        "acertou": acertou,
        "recusas": sum(bool(c["erro"]) for c in caminho),
        "caminho": caminho,
        "fim": "" if acertou else mensagens[-1]["content"][:300],
    }


async def _chamar(cliente: Client, funcao: dict[str, Any]) -> tuple[str, dict, str, str]:
    nome, dados = funcao["name"], funcao.get("arguments") or "{}"
    try:
        dados = json.loads(dados) if isinstance(dados, str) else dados
        if not isinstance(dados, dict):
            raise ValueError
    except ValueError:
        return nome, {}, "parâmetros que não são JSON", "Os parâmetros não vieram em JSON."
    try:
        r = await cliente.call_tool(nome, dados)
    except ToolError as erro:
        return nome, dados, str(erro)[:300], str(erro)
    volta = "\n".join(c.text for c in r.content if hasattr(c, "text"))
    if len(volta) > MAX_RESPOSTA:
        volta = volta[:MAX_RESPOSTA] + "\n(cortado aqui)"
    return nome, dados, "", volta


async def ensaiar(
    casos: list[dict[str, Any]], modelo: Modelo, avisar: Callable[[str], None] = print
) -> list[dict[str, Any]]:
    resultados = []
    with tempfile.TemporaryDirectory(prefix="temis-frases-") as pasta:
        molde = Path(pasta) / "molde.db"
        db.migrar(molde)
        gente, tokens = demonstracao.criar_equipe(molde)
        demonstracao.popular(molde, gente)
        with contextlib.closing(sqlite3.connect(molde)) as con:  # o arquivo sozinho basta
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        for n, caso in enumerate(casos, 1):
            banco = Path(pasta) / f"{n}.db"
            shutil.copy(molde, banco)
            with servir(banco) as url:
                r = await conversar(caso, url, tokens[caso["quem"]], modelo)
            resultados.append(r)
            passos = " > ".join(
                c["ferramenta"] + (" (recusada)" if c["erro"] else "") for c in r["caminho"]
            )
            avisar(f"{'certo ' if r['acertou'] else 'ERRADO'} {caso['diga'][:58]:58} {passos}")
    return resultados


def placar(resultados: list[dict[str, Any]]) -> dict[str, Any]:
    n, chamadas = len(resultados), sum(len(r["caminho"]) for r in resultados)
    certas = sum(r["acertou"] for r in resultados)
    recusas = sum(r["recusas"] for r in resultados)
    return {
        "frases": n,
        "certas": certas,
        "acerto": round(100 * certas / n, 1) if n else 0.0,
        "chamadas": chamadas,
        "por_frase": round(chamadas / n, 1) if n else 0.0,
        "recusadas": round(100 * recusas / chamadas, 1) if chamadas else 0.0,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--url", default="http://localhost:11434/v1", help="padrão: o Ollama")
    p.add_argument("--modelo", required=True)
    p.add_argument("--temperatura", type=float, help="0 repete melhor; há serviço que não aceita")
    p.add_argument("--frases", type=Path, default=FRASES)
    p.add_argument("--salvar", type=Path, help="o caminho de cada frase, em JSON")
    args = p.parse_args(argv)
    casos = json.loads(args.frases.read_text(encoding="utf-8"))
    chave = os.environ.get("FRASES_CHAVE", "")
    modelo = modelo_por_http(args.url, args.modelo, chave, args.temperatura)
    try:
        resultados = asyncio.run(ensaiar(casos, modelo))
    except httpx.HTTPError as erro:
        print(f"Não falei com o modelo em {args.url}: {erro!r}", file=sys.stderr)
        return 2
    g = placar(resultados)
    print(
        f"\n{g['certas']} de {g['frases']} certas ({g['acerto']}%; meta: {META}%). "
        f"{g['por_frase']} chamadas por frase, {g['recusadas']}% recusadas."
    )
    if args.salvar:
        dados = {"modelo": args.modelo, "placar": g, "frases": resultados}
        args.salvar.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if g["acerto"] >= META else 1


if __name__ == "__main__":
    sys.exit(main())
