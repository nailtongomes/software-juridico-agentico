"""Troca o nome do produto em todo o repositório, nos textos e nos nomes técnicos.

uv run python scripts/nome.py Antigo Novo

Com a árvore limpa: confira o resultado na lista de mudanças antes de gravar. Nome feminino pede
revisão dos artigos ("o Antigo" vira "o Novo"). Depois: `uv lock`, `uv sync`, testes e fotos.
"""

import re
import subprocess
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def trocar(texto: str, antigo: str, novo: str) -> str:
    a, n = sem_acento(antigo), sem_acento(novo)
    # colado a outra palavra é identificador (ErroAntigo): não leva acento
    texto = re.sub(rf"(?<=\w){a}|{a}(?=\w)", n, texto)
    for de, para in ((antigo, novo), (a, n)):
        for jeito in (str, str.upper, str.lower):  # "#o-antigo-não-faz" é link, com acento
            texto = texto.replace(jeito(de), jeito(para))
    return texto


def main(antigo: str, novo: str) -> None:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=RAIZ, check=True, capture_output=True, text=True
        ).stdout

    if not re.fullmatch(r"[A-Za-z]+", sem_acento(novo)):
        raise SystemExit("O nome novo precisa ser uma palavra só, com letras.")
    if git("status", "--porcelain"):
        raise SystemExit("Há mudança não gravada. Grave antes, para poder desfazer.")
    a, n = sem_acento(antigo).lower(), sem_acento(novo).lower()
    arquivos = git("ls-files", "-z").strip("\0").split("\0")
    for nome in arquivos:
        try:
            texto = (RAIZ / nome).read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue  # imagem ou fonte
        if (mudado := trocar(texto, antigo, novo)) != texto:
            (RAIZ / nome).write_bytes(mudado.encode("utf-8"))
    for nome in arquivos:
        if (destino := nome.replace(a, n)) != nome:
            (RAIZ / destino).parent.mkdir(parents=True, exist_ok=True)
            git("mv", nome, destino)


if __name__ == "__main__":
    main(*sys.argv[1:3])
