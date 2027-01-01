"""Transforma o texto da IA (Markdown simples) num .docx pronto para o advogado abrir no Word.

Com `PRUMO_MODELO_PECA` apontando para um .docx, usa o papel timbrado e os estilos do escritório.
Sem ele, aplica o costume forense: corpo 12, entrelinha 1,5, recuo na primeira linha, citação
recuada e menor.
"""

import io
import re
from pathlib import Path

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

_ENFASE = re.compile(r"(\*\*\*.+?\*\*\*|\*\*.+?\*\*|(?<!\w)\*[^*\s][^*]*\*(?!\w))")


def _trechos(paragrafo, texto: str) -> None:
    for parte in _ENFASE.split(texto):
        if not parte:
            continue
        marcas = 0
        while marcas < 3 and len(parte) > 2 and parte[0] == parte[-1] == "*":
            parte, marcas = parte[1:-1], marcas + 1
        trecho = paragrafo.add_run(parte)
        trecho.bold = marcas >= 2 or None
        trecho.italic = marcas in (1, 3) or None


def montar(texto: str, modelo: Path | None = None) -> io.BytesIO:
    d = docx.Document(str(modelo) if modelo else None)
    if not modelo:
        normal = d.styles["Normal"]
        normal.font.name, normal.font.size = "Arial", Pt(12)
        s = d.sections[0]
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.top_margin = s.left_margin = Cm(3)
        s.bottom_margin = s.right_margin = Cm(2)

    # Cada escritório pode ter estilos diferentes. Consulte uma vez por documento.
    nomes = {e.name for e in d.styles}

    def paragrafo(conteudo: str, recuo: float = 0, primeira: float = 0, estilo: str | None = None):
        p = d.add_paragraph(style=estilo if estilo in nomes else None)
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.space_after = Pt(8)
        if recuo:
            p.paragraph_format.left_indent = Cm(recuo)
        if primeira:
            p.paragraph_format.first_line_indent = Cm(primeira)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        _trechos(p, conteudo)
        return p

    for bloco in re.split(r"\n\s*\n", texto.replace("\r\n", "\n").strip()):
        corrido: list[str] = []

        def fechar(linhas: list[str]) -> None:
            if linhas:
                paragrafo(" ".join(linhas), primeira=2.5)
                linhas.clear()

        for linha in (x.strip() for x in bloco.split("\n")):
            if m := re.match(r"(#{1,6})\s+(.*)", linha):
                fechar(corrido)
                p = paragrafo("")
                p.paragraph_format.keep_with_next = True
                p.alignment = (
                    WD_ALIGN_PARAGRAPH.CENTER if len(m[1]) == 1 else WD_ALIGN_PARAGRAPH.LEFT
                )
                p.add_run(m[2].strip("* ")).bold = True
            elif m := re.match(r"[-*]\s+(.*)", linha):
                fechar(corrido)
                paragrafo(m[1], estilo="List Bullet")
            elif re.match(r"(\d+|[a-z])[.)]\s", linha):  # numeração do autor é mantida
                fechar(corrido)
                paragrafo(linha, recuo=1.25)
            elif linha.startswith(">"):
                fechar(corrido)
                p = paragrafo(linha.lstrip("> "), recuo=4)
                p.paragraph_format.line_spacing = 1
                for t in p.runs:
                    t.font.size = Pt(10)
            elif linha in ("---", "***"):
                fechar(corrido)
            elif linha:
                corrido.append(linha)
        fechar(corrido)
    saida = io.BytesIO()
    d.save(saida)
    saida.seek(0)
    return saida
