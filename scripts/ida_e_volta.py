"""Uma versão publicada, a de agora e a publicada de novo, no mesmo banco, sem perder nada.

uv run python scripts/ida_e_volta.py            # contra a última etiqueta
uv run python scripts/ida_e_volta.py v2.60.0    # contra uma escolhida

Cada versão roda o próprio servidor, no próprio ambiente, e a conversa é pela API, como faria um
escritório. Prova a promessa de docs/entrada-no-ar.md: “voltar à versão anterior. Os dados ficam”.
"""

import contextlib
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
SEMPRE = ("/equipe", "/notas?tipo=prazo", "/notas?tipo=processo")
NOVAS = ("/triagem", "/fila", "/fechamento")  # a versão antiga pode ainda não ter


def ultima_etiqueta() -> str:
    """A maior já publicada que não seja a deste código."""
    etiquetas = subprocess.check_output(["git", "tag", "-l", "v*"], cwd=RAIZ, text=True).split()
    aqui = re.search(r'^version = "(.+)"', (RAIZ / "pyproject.toml").read_text(), re.M)
    numeros = [tuple(map(int, e[1:].split("."))) for e in etiquetas if e.count(".") == 2]
    antes = [n for n in numeros if n < tuple(map(int, aqui[1].split(".")))]
    if not antes:
        raise SystemExit("Nenhuma versão anterior. Traga as etiquetas: git fetch --tags")
    return "v" + ".".join(map(str, max(antes)))


def ambiente(banco: Path) -> dict[str, str]:
    limpo = {k: v for k, v in os.environ.items() if not k.startswith(("PRUMO_", "VIRTUAL_ENV"))}
    return limpo | {"PRUMO_BANCO": str(banco)}


@contextlib.contextmanager
def no_ar(pasta: Path, banco: Path) -> Iterator[str]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    with tempfile.TemporaryFile("w+") as dito:
        servidor = subprocess.Popen(
            [pasta / ".venv/bin/prumo", "servir", "--porta", str(porta)],
            cwd=banco.parent,
            env=ambiente(banco),
            stdout=dito,
            stderr=dito,
        )
        try:
            for _ in range(120):
                with contextlib.suppress(OSError):
                    urllib.request.urlopen(f"http://127.0.0.1:{porta}/saude", timeout=5).read()
                    break
                if servidor.poll() is not None:
                    break
                time.sleep(0.25)
            else:
                servidor.terminate()
            if servidor.poll() is not None:
                dito.seek(0)
                raise SystemExit(f"{pasta.name} não subiu:\n{dito.read()[-3000:]}")
            yield f"http://127.0.0.1:{porta}/v1"
        finally:
            servidor.terminate()
            servidor.wait(20)


def pedir(endereco: str, token: str, corpo: dict[str, Any] | None = None) -> Any:
    pedido = urllib.request.Request(
        endereco,
        data=json.dumps(corpo).encode() if corpo else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as erro:
        raise SystemExit(f"{endereco} respondeu {erro.code}: {erro.read()[:600]!r}") from None


def retrato(banco: Path) -> dict[str, tuple[str, str]]:
    """Tudo o que o escritório escreveu: cada nota, com o tipo e os campos."""
    with contextlib.closing(sqlite3.connect(banco)) as con:
        erros = con.execute("PRAGMA integrity_check").fetchone()[0]
        if erros != "ok":
            raise SystemExit(f"O banco estragou: {erros}")
        return {i: (t, c) for i, t, c in con.execute("SELECT id, tipo, campos_json FROM nota")}


def usar(quem: str, pasta: Path, banco: Path, token: str) -> None:
    """Sobe, confere que nada sumiu nem mudou, abre o principal e grava um prazo."""
    antes = retrato(banco)
    with no_ar(pasta, banco) as v1:
        agora = retrato(banco)
        if perdidas := [i for i, n in antes.items() if agora.get(i) != n]:
            raise SystemExit(f"{quem}: {len(perdidas)} notas sumiram ou mudaram: {perdidas[:5]}")
        for tela in SEMPRE + (NOVAS if pasta == RAIZ else ()):
            pedir(v1 + tela, token)
        processo = next(i for i, (t, _) in antes.items() if t == "processo")
        campos = {
            "descricao": f"Escrito pela {quem}",
            "processo": processo,
            "responsavel": "Ana",
            "data_fatal": (date.today() + timedelta(days=90)).isoformat(),
        }
        novo = pedir(f"{v1}/notas", token, {"tipo": "prazo", "campos": campos})
        lido = pedir(f"{v1}/notas/{novo['id']}", token)
        if lido["campos"]["descricao"] != campos["descricao"]:
            raise SystemExit(f"{quem}: gravou uma coisa e leu outra")
    print(f"ok  {quem}: {len(antes)} notas inteiras, telas abertas, prazo gravado")


def main() -> int:
    etiqueta = sys.argv[1] if len(sys.argv) > 1 else ultima_etiqueta()
    with tempfile.TemporaryDirectory(prefix="prumo-ida-") as tmp:
        antiga, banco = Path(tmp) / etiqueta, Path(tmp) / "casa" / "prumo.db"
        banco.parent.mkdir()
        git = ["git", "-C", str(RAIZ), "worktree"]
        subprocess.run([*git, "add", "-q", "--detach", str(antiga), etiqueta], check=True)
        try:
            limpo = ambiente(banco)
            subprocess.run(
                ["uv", "sync", "-q", "--frozen", "--no-dev"], cwd=antiga, env=limpo, check=True
            )
            dito = subprocess.check_output(
                [antiga / ".venv/bin/prumo", "demo"], cwd=banco.parent, env=limpo, text=True
            )
            token = re.search(r"^Ana .*socio.* (prumo_\S+)$", dito, re.M)[1]
            for vez, pasta in (("ida", RAIZ), ("volta", antiga), ("ida de novo", RAIZ)):
                quem = f"{'versão nova' if pasta == RAIZ else etiqueta} ({vez})"
                usar(quem, pasta, banco, token)
        finally:
            subprocess.run([*git, "remove", "--force", str(antiga)], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
