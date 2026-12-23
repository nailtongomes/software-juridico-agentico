"""Lê arquivo de fora num processo separado, com teto de memória, de CPU e de tempo.

Um arquivo malformado derruba só o leitor, nunca o servidor. Quem lê o documento do cliente é a IA
de cada pessoa, no Drive (R-198): aqui passam só as planilhas da importação e o caderno do diário.
"""

import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from pauta.erros import Invalido

SEGUNDOS = 30
MEMORIA = 1024 * 1024 * 1024
_vagas = threading.Semaphore(2)  # numa VPS pequena, dois leitores por vez


def isolado(
    modulo: str, caminho: Path, *args: str, dica: str, segundos: int = SEGUNDOS
) -> dict[str, Any]:
    """Roda `modulo` num processo separado e devolve o JSON que ele escreveu."""
    with _vagas:
        try:
            r = subprocess.run(
                [sys.executable, "-I", "-m", modulo, str(caminho), *args],
                capture_output=True,
                timeout=segundos,
                env={"LANG": "C.UTF-8"},
                check=False,
            )
        except subprocess.TimeoutExpired:
            r = None
    if r is None or r.returncode != 0:
        raise Invalido(
            "Não consegui ler este arquivo: pode estar corrompido, com senha ou grande demais.",
            dica,
        )
    dados = json.loads(r.stdout)
    if "erro" in dados:
        raise Invalido(dados["erro"])
    return dados


def decodificar(bruto: bytes) -> str:
    try:
        return bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        return bruto.decode("cp1252", errors="replace")  # exportação de sistema antigo


def limitar(segundos: int = SEGUNDOS) -> None:
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORIA, MEMORIA))
        resource.setrlimit(resource.RLIMIT_CPU, (segundos, segundos))
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))  # o leitor não grava nada
    except (ImportError, ValueError):  # Windows não tem; fica o limite de tempo
        pass
