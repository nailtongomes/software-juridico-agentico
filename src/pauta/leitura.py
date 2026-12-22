"""Lê um arquivo para a IA, página a página: texto quando há texto, imagem quando não.

PDF escaneado e foto não passam por OCR: a página vai como imagem e a IA lê.

Arquivo de cliente não é confiável. Por isso `ler_pagina` roda este módulo num processo separado,
com teto de memória, de CPU e de tempo: um PDF malformado derruba só o leitor, nunca o servidor.
"""

import base64
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, BinaryIO

from pauta.erros import Invalido

TEXTO = (".txt", ".csv")
IMAGEM = (".jpg", ".jpeg", ".png", ".webp")
LEGIVEIS = (".pdf", ".docx", *TEXTO, *IMAGEM)
MAX_TEXTO = 12_000  # por chamada: cabe no limite de resposta das IAs
MAX_IMAGENS = 2
LADO_IMAGEM = 1600  # pontos: letra miúda de contrato continua legível
SEGUNDOS = 30
MEMORIA = 1024 * 1024 * 1024
_vagas = threading.Semaphore(2)  # numa VPS pequena, dois leitores por vez


def ler_pagina(caminho: Path, pagina: int = 1) -> dict[str, Any]:
    """{total, texto, imagens (JPEG em base64), proxima} a partir de `pagina`."""
    if caminho.suffix.lower() not in LEGIVEIS:
        raise Invalido(
            f"Não leio {caminho.suffix or 'este tipo de arquivo'} por aqui.",
            'Peça o endereço para baixar com como="link".',
        )
    return isolado(
        "pauta.leitura",
        caminho,
        str(max(1, pagina)),
        dica='Peça o endereço para baixar com como="link" ou peça outra cópia à pessoa.',
    )


def texto_de(nome: str, conteudo: BinaryIO) -> str:
    """O texto de um arquivo ainda não guardado; vazio se não dá para ler."""
    with tempfile.TemporaryDirectory(prefix="pauta-") as pasta:
        caminho = Path(pasta) / f"arquivo{Path(nome).suffix.lower()}"
        with caminho.open("wb") as f:
            shutil.copyfileobj(conteudo, f)
        try:
            return ler_pagina(caminho)["texto"]
        except Invalido:
            return ""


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


# ---------------------------------------------------------------- dentro do processo isolado


def _jpeg(imagem: Any) -> str:
    from PIL import ImageOps

    imagem = ImageOps.exif_transpose(imagem).convert("RGB")  # foto de celular vem deitada
    imagem.thumbnail((LADO_IMAGEM, LADO_IMAGEM))
    saida = io.BytesIO()
    imagem.save(saida, "JPEG", quality=75, optimize=True)
    return base64.b64encode(saida.getvalue()).decode()


def _pdf(caminho: str, pagina: int) -> dict[str, Any]:
    import pypdfium2

    pdf = pypdfium2.PdfDocument(caminho)
    total = len(pdf)
    if pagina > total:
        return {"erro": f"O arquivo tem {total} página(s)."}
    texto, imagens = "", []
    i = pagina
    while i <= total:
        folha = pdf[i - 1]
        conteudo = folha.get_textpage().get_text_bounded().strip()
        if len(conteudo) < 20:  # sem camada de texto: escaneada
            if texto or len(imagens) == MAX_IMAGENS:
                break
            maior = max(folha.get_size())
            imagens.append(_jpeg(folha.render(scale=min(LADO_IMAGEM / maior, 3)).to_pil()))
        else:
            if imagens or (texto and len(texto) + len(conteudo) > MAX_TEXTO):
                break
            texto += f"[página {i}]\n{conteudo[: MAX_TEXTO * 2]}\n\n"
        i += 1
    return {
        "total": total,
        "texto": texto.strip(),
        "imagens": imagens,
        "proxima": i if i <= total else None,
    }


def _docx(caminho: str) -> str:
    import docx
    from docx.table import Table

    partes = []
    for bloco in docx.Document(caminho).iter_inner_content():
        if isinstance(bloco, Table):
            partes += [" | ".join(c.text.strip() for c in linha.cells) for linha in bloco.rows]
        else:
            partes.append(bloco.text)
    return "\n".join(partes)


def decodificar(bruto: bytes) -> str:
    try:
        return bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        return bruto.decode("cp1252", errors="replace")  # exportação de sistema antigo


def _em_paginas(texto: str, pagina: int) -> dict[str, Any]:
    total = max(1, -(-len(texto) // MAX_TEXTO))
    if pagina > total:
        return {"erro": f"O arquivo tem {total} parte(s)."}
    return {
        "total": total,
        "texto": texto[(pagina - 1) * MAX_TEXTO : pagina * MAX_TEXTO],
        "imagens": [],
        "proxima": pagina + 1 if pagina < total else None,
    }


def limitar(segundos: int = SEGUNDOS) -> None:
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORIA, MEMORIA))
        resource.setrlimit(resource.RLIMIT_CPU, (segundos, segundos))
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))  # o leitor não grava nada
    except (ImportError, ValueError):  # Windows não tem; fica o limite de tempo
        pass


def _principal(caminho: str, pagina: int) -> dict[str, Any]:
    extensao = Path(caminho).suffix.lower()
    if extensao == ".pdf":
        return _pdf(caminho, pagina)
    if extensao == ".docx":
        return _em_paginas(_docx(caminho), pagina)
    if extensao in IMAGEM:
        from PIL import Image

        return {"total": 1, "texto": "", "imagens": [_jpeg(Image.open(caminho))], "proxima": None}
    return _em_paginas(decodificar(Path(caminho).read_bytes()), pagina)


if __name__ == "__main__":
    limitar()
    sys.stdout.write(json.dumps(_principal(sys.argv[1], int(sys.argv[2]))))
