"""O caminho que a IA fez, chamada por chamada (R-477).

No escritório do teste cego, tudo: é inventado, e é isso que se avalia. Nos outros, só a ordem das
ferramentas, os nomes dos parâmetros, se deu certo e quanto levou; o que foi escrito e o que foi
respondido não entram. Fica num arquivo na pasta do escritório, e não no banco nem nas cópias.
"""

import hashlib
import json
import threading
from pathlib import Path
from typing import Any

from prumo import ensaio
from prumo.acesso import Ator
from prumo.relogio import agora

ARQUIVO = "chamadas.jsonl"
MAX_REAL, MAX_TESTE = 200_000, 8_000_000  # bytes do arquivo
RESPOSTA = 4_000  # letras de cada resposta, no teste
_trava = threading.Lock()


def anotar(
    banco: Path,
    quem: Ator,
    ferramenta: str,
    dados: dict[str, Any],
    conhecidos: set[str],
    existe: bool,
    resultado: str,
    resposta: str,
    ms: int,
) -> None:
    linha: dict[str, Any] = {"em": agora(), "ferramenta": ferramenta, "deu": resultado, "ms": ms}
    if teste := bool(ensaio.ficha(banco)):
        linha |= {"quem": quem.nome, "dados": dados, "resposta": resposta[:RESPOSTA]}
    else:
        if not existe:  # a IA inventou a ferramenta: o nome veio de fora
            linha["ferramenta"] = "(outra)"
        # pessoas diferentes se distinguem sem se saber quem são
        linha["quem"] = hashlib.sha256(quem.pessoa_id.encode()).hexdigest()[:4]
        linha["dados"] = sorted(k if k in conhecidos else "(outro)" for k in dados)
    texto = json.dumps(linha, ensure_ascii=False, default=str) + "\n"
    caminho = Path(banco).parent / ARQUIVO
    with _trava:
        tamanho = caminho.stat().st_size if caminho.exists() else 0
        if teste and tamanho > MAX_TESTE:
            return
        if not teste and tamanho > MAX_REAL:  # fica a metade mais nova
            guardadas = caminho.read_text("utf-8").splitlines(keepends=True)
            caminho.write_text("".join(guardadas[len(guardadas) // 2 :]), "utf-8")
        with caminho.open("a", encoding="utf-8") as f:
            f.write(texto)


def ler(banco: Path, ultimas: int = 0) -> list[dict[str, Any]]:
    try:
        linhas = (Path(banco).parent / ARQUIVO).read_text("utf-8").splitlines()
    except FileNotFoundError:
        return []
    r = []
    for x in linhas[-ultimas:]:
        try:
            r.append(json.loads(x))
        except ValueError:  # o servidor caiu no meio da linha
            continue
    return r
