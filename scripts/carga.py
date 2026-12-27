"""Teste de carga: milhares de escritórios inventados num contêiner só. Nunca numa pasta de verdade.

uv run python scripts/carga.py montar carga/e --escritorios 10000
uv run python scripts/carga.py dia --escritorios 10000 --conversas 1 --segundos 60
uv run python scripts/carga.py ritmo --escritorios 100 --chamadas 20 --segundos 15

`dia` imita o uso: a cada segundo, tantos advogados sorteados abrem uma conversa de oito chamadas,
uma a cada cinco segundos. `ritmo` sorteia chamadas soltas entre poucos escritórios, já na memória.
Como subir o contêiner: docs/varios-escritorios.md, "Dez mil num contêiner só".
"""

import argparse
import asyncio
import hashlib
import random
import shutil
import sqlite3
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from pathlib import Path

import httpx

from temis import caderno, db, pessoas
from temis.acesso import Ator
from temis.relogio import agora, hoje

LETRAS = "abcdefghjkmnpqrstuvwxyz23456789"
ABRIR = ("onde_estamos", {})
SEGUINTES = [
    ABRIR,
    ("buscar", {"texto": "cobrança"}),
    ("agenda", {}),
    ("registrar", {"tipo": "tarefa", "campos": {"o_que": "Ligar ao cliente"}}),
]
PESOS = (5, 3, 1, 1)


def codigo(n: int) -> str:
    letras = ""
    for _ in range(4):
        letras += LETRAS[n % len(LETRAS)]
        n //= len(LETRAS)
    return letras


def modelo(pasta: Path, casos: int = 40) -> Path:
    """Um advogado sozinho, com 40 casos, 15 prazos e 20 tarefas."""
    banco = pasta / "modelo.db"
    banco.unlink(missing_ok=True)
    db.migrar(banco)
    ana = pessoas.criar_pessoa(banco, "Ana Teste", "socio", None, None)["id"]
    ator = Ator(ana, "Ana Teste", "socio", "total", "ia")

    def reg(tipo: str, **campos: str) -> str:
        return caderno.registrar(banco, ator, tipo, campos)["id"]

    def em(dias: int) -> str:
        return (hoje() + timedelta(days=dias)).isoformat()

    for n in range(casos):
        cliente = reg("cliente", nome=f"Cliente {n} da Silva")
        caso = reg("caso", titulo=f"Ação {n} de cobrança", cliente=cliente, responsavel=ana)
        digito = 98 - int(f"{n + 1:07d}2025820000100") % 97
        processo = reg("processo", numero=f"{n + 1:07d}-{digito:02d}.2025.8.20.0001", caso=caso)
        if n < 15:
            campos = {"descricao": f"Contestação {n}", "data_fatal": em(30 + n)}
            reg("prazo", processo=processo, responsavel=ana, **campos)
        if n < 20:
            reg("tarefa", o_que=f"Pedir documentos {n}", quem=ana, caso=caso, ate_quando=em(20 + n))
    pessoas.criar_token(banco, ana)
    con = sqlite3.connect(banco)
    con.execute(
        "INSERT INTO casa (unico, codigo, nome, criada_em) VALUES (1, '', '', ?)", (agora(),)
    )
    con.commit()
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    return banco


def copiar(dados: tuple[Path, Path, int, int]) -> None:
    de, onde, comeco, fim = dados
    for n in range(comeco, fim):
        c = codigo(n)
        (onde / c).mkdir()
        shutil.copyfile(de, onde / c / "temis.db")
        con = sqlite3.connect(onde / c / "temis.db")
        con.execute("PRAGMA synchronous = OFF")
        con.execute("UPDATE casa SET codigo = ?, nome = ?", (c, f"Escritório {n}"))
        chave = hashlib.sha256(f"temis_{c}.carga".encode()).hexdigest()
        con.execute("UPDATE token SET hash = ?", (chave,))
        con.commit()
        con.close()


def montar(onde: Path, quantos: int) -> None:
    if onde.exists() and any(onde.iterdir()):
        raise SystemExit(f"{onde} não está vazia. Escolha outra pasta: esta pode ser de verdade.")
    onde.mkdir(parents=True, exist_ok=True)
    de, comeco = modelo(onde.parent), time.time()
    with ProcessPoolExecutor() as todos:
        partes = [(de, onde, n, min(n + 250, quantos)) for n in range(0, quantos, 250)]
        list(todos.map(copiar, partes))
    print(f"{quantos} escritórios em {time.time() - comeco:.0f} s, em {onde}")


class Cliente:
    def __init__(self, url: str, http: httpx.AsyncClient) -> None:
        self.url, self.http = url, http
        self.feitas: dict[str, list[tuple[float, str]]] = {"primeira": [], "seguintes": []}

    async def chamar(self, n: int, qual: tuple[str, dict], onde: str = "seguintes") -> None:
        ferramenta, args = qual
        comeco = time.perf_counter()
        try:
            r = await self.http.post(
                f"{self.url}/mcp",
                headers={
                    "Authorization": f"Bearer temis_{codigo(n)}.carga",
                    "Accept": "application/json, text/event-stream",
                },
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": ferramenta, "arguments": args},
                },
            )
            certo = r.status_code == 200 and '"isError":true' not in r.text
            erro = "" if certo else f"{r.status_code} {r.text[:100]}"
        except httpx.HTTPError as falha:
            erro = type(falha).__name__
        self.feitas[onde].append((time.perf_counter() - comeco, erro))

    async def conversa(self, n: int, ate: float) -> None:
        await self.chamar(n, ABRIR, "primeira")
        for _ in range(7):
            await asyncio.sleep(random.uniform(3, 7))
            if time.time() > ate:
                return
            await self.chamar(n, random.choices(SEGUINTES, PESOS)[0])

    def contar(self, levou: float) -> None:
        for nome, feitas in self.feitas.items():
            if feitas:
                t = sorted(x for x, _ in feitas)
                erros = [e for _, e in feitas if e]
                print(
                    f"{nome}: {len(t)} chamadas, {len(t) / levou:.0f} por segundo; "
                    f"a do meio {t[len(t) // 2]:.2f} s, 5% acima de {t[int(len(t) * 0.95)]:.2f} s, "
                    f"a pior {t[-1]:.2f} s; {len(erros)} erros {sorted(set(erros))[:3]}"
                )


async def carregar(args: argparse.Namespace) -> None:
    limites = httpx.Limits(max_connections=500)
    async with httpx.AsyncClient(timeout=60, limits=limites, trust_env=False) as http:
        cliente, comeco, postas = Cliente(args.url, http), time.time(), []
        fim = comeco + args.segundos
        while time.time() < fim:
            n = random.randrange(args.escritorios)
            um = args.fazer == "ritmo"
            vai = cliente.chamar(n, random.choices(SEGUINTES, PESOS)[0]) if um else None
            postas.append(asyncio.create_task(vai or cliente.conversa(n, fim)))
            await asyncio.sleep(random.expovariate(args.chamadas if um else args.conversas))
        await asyncio.gather(*postas)
        cliente.contar(time.time() - comeco)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("fazer", choices=("montar", "dia", "ritmo"))
    p.add_argument("onde", nargs="?", type=Path)
    p.add_argument("--escritorios", type=int, default=10_000)
    p.add_argument("--url", default="http://127.0.0.1:8000")
    p.add_argument("--conversas", type=float, default=1, help="novas por segundo")
    p.add_argument("--chamadas", type=float, default=20, help="por segundo, no `ritmo`")
    p.add_argument("--segundos", type=float, default=60)
    a = p.parse_args()
    if a.fazer != "montar":
        asyncio.run(carregar(a))
    elif a.onde:
        montar(a.onde, a.escritorios)
    else:
        p.error("diga em que pasta montar")
