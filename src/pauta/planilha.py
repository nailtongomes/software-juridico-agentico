"""Lê CSV e Excel exportados de outro sistema: cabeçalho e linhas, tudo como texto.

Arquivo de fora não é confiável: a leitura roda no processo isolado de `leitura.isolado`.
Datas do Excel saem em AAAA-MM-DD. Número que o Excel já arredondou não tem conserto: sai como
está, e a importação recusa a linha.
"""

import csv
import io
import json
import sys
import tempfile
from datetime import date, datetime, time
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, BinaryIO, NamedTuple

from pauta import capa
from pauta.erros import Invalido
from pauta.leitura import decodificar, isolado, limitar

EXTENSOES = (".csv", ".txt", ".xlsx", ".html", ".htm")
MAX_LINHAS = 5_000  # por arquivo: a gravação cabe em uma transação curta
MAX_COLUNAS = 80
MAX_CELULA = 4_000
MAX_TOTAL = 20_000_000


MAX_ARQUIVO = 25 * 1024 * 1024


class Planilha(NamedTuple):
    nome: str
    conteudo: BinaryIO


def abrir(p: Planilha) -> dict[str, Any]:
    """Lê num arquivo temporário, que some ao fim: a planilha não fica no servidor (R-198)."""
    dados = p.conteudo.read(MAX_ARQUIVO + 1)
    if len(dados) > MAX_ARQUIVO:
        raise Invalido(f"'{p.nome}' passa de 25 MB.", "Divida a planilha em partes.")
    with tempfile.TemporaryDirectory(prefix="pauta-") as pasta:
        caminho = Path(pasta) / f"planilha{Path(p.nome).suffix.lower()}"
        caminho.write_bytes(dados)
        return ler(caminho)


def ler(caminho: Path) -> dict[str, Any]:
    """{colunas, linhas: [[numero, [valores]]], avisos}."""
    extensao = caminho.suffix.lower()
    if extensao == ".xls":
        raise Invalido(
            "Este é um Excel antigo (.xls).",
            "Abra no Excel, escolha “Salvar como” e o tipo “Pasta de Trabalho do Excel (.xlsx)”.",
        )
    if extensao not in EXTENSOES:
        raise Invalido(
            "Para importar, preciso de uma planilha ou de uma página salva.",
            "Exporte em Excel (.xlsx) ou CSV, ou salve a página do site em .html.",
        )
    return isolado(
        "pauta.planilha",
        caminho,
        dica="Abra o arquivo, salve de novo como .xlsx, sem senha, e envie outra vez.",
    )


# ---------------------------------------------------------------- dentro do processo isolado


def _texto(valor: Any) -> str:
    if valor is None:
        return ""
    if isinstance(valor, datetime):
        tem_hora = valor.time() != time(0)
        return valor.isoformat(timespec="minutes") if tem_hora else valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, bool):
        return "sim" if valor else "não"
    if isinstance(valor, float):
        if abs(valor) >= 1e15:
            return repr(valor)  # passou de 15 dígitos: o Excel já perdeu o final
        return str(int(valor)) if valor.is_integer() else repr(valor)
    if isinstance(valor, int) and abs(valor) >= 10**15:
        return repr(float(valor))
    return str(valor).strip()[:MAX_CELULA]


def _do_csv(caminho: str) -> list[list[str]]:
    texto = decodificar(Path(caminho).read_bytes())
    amostra = "\n".join(texto.splitlines()[:30])
    # o separador que mais aparece fora de aspas; ";" é o padrão do Excel em português
    contagem = {
        s: sum(len(x) - 1 for x in csv.reader(io.StringIO(amostra), delimiter=s)) for s in ";\t,|"
    }
    separador = max(contagem, key=lambda s: contagem[s])
    csv.field_size_limit(1_000_000)
    return [[_texto(v) for v in x] for x in csv.reader(io.StringIO(texto), delimiter=separador)]


def _do_excel(caminho: str) -> tuple[list[list[str]], list[str]]:
    import openpyxl

    livro = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
    folhas = []
    for folha in livro.worksheets:
        folha.reset_dimensions()  # há sistema que declara o tamanho errado
        linhas = []
        for x in folha.iter_rows(values_only=True, max_col=MAX_COLUNAS + 1):
            linhas.append([_texto(v) for v in x])
            if len(linhas) > MAX_LINHAS + 100:
                break
        if any(any(x) for x in linhas):
            folhas.append((folha.title, linhas))
    if not folhas:
        return [], []
    nome, linhas = max(folhas, key=lambda f: len(f[1]))
    outras = [n for n, _ in folhas if n != nome]
    avisos = []
    if outras:
        avisos.append(
            f"O arquivo tem outras abas ({', '.join(outras[:5])}). Li só a maior, “{nome}”. "
            "Se precisar das outras, salve cada uma em um arquivo."
        )
    return linhas, avisos


class _Tabelas(HTMLParser):
    """Todas as tabelas da página, inclusive as de dentro de outras (comum em sites de tribunal)."""

    MUDO = ("script", "style", "noscript", "template", "select")

    def __init__(self) -> None:
        super().__init__()
        self.prontas: list[list[list[str]]] = []
        self.abertas: list[dict[str, Any]] = []
        self.mudo = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.MUDO:
            self.mudo += 1
        elif tag == "table":
            self.abertas.append({"linhas": [], "celula": None})
        elif not self.abertas:
            return
        elif tag == "tr":
            self._fechar()
            self.abertas[-1]["linhas"].append([])
        elif tag in ("td", "th"):
            self._fechar()
            pedida = dict(attrs).get("colspan") or ""
            largura = min(int(pedida), MAX_COLUNAS) if pedida.isdecimal() else 1
            self.abertas[-1].update(celula=[], vazias=largura - 1)
        elif tag in ("br", "p", "div", "li"):
            self.handle_data(" ")

    def _fechar(self) -> None:
        t = self.abertas[-1]
        if t["celula"] is not None:
            if not t["linhas"]:
                t["linhas"].append([])
            texto = _texto(" ".join("".join(t["celula"]).split()))
            t["linhas"][-1] += [texto, *[""] * max(0, t["vazias"])]
            t["celula"] = None

    def handle_endtag(self, tag: str) -> None:
        if tag in self.MUDO:
            self.mudo = max(0, self.mudo - 1)
        elif not self.abertas:
            return
        elif tag in ("td", "th", "tr"):
            self._fechar()
        elif tag == "table":
            self._fechar()
            self.prontas.append(self.abertas.pop()["linhas"])

    def handle_data(self, data: str) -> None:
        # a célula de fora não repete o texto da tabela de dentro
        if self.abertas and not self.mudo and self.abertas[-1]["celula"] is not None:
            self.abertas[-1]["celula"].append(data)


def _da_pagina(caminho: str) -> dict[str, Any]:
    pagina = decodificar(Path(caminho).read_bytes())
    if achada := capa.ler(pagina):
        return achada
    leitor = _Tabelas()
    leitor.feed(pagina)
    leitor.close()

    def tamanho(t: list[list[str]]) -> int:  # moldura de layout tem uma coluna só
        return sum(1 for x in t if sum(1 for v in x if v) > 1)

    maior = max(leitor.prontas, key=tamanho, default=[])
    if tamanho(maior) < 2:
        return {
            "erro": "Não achei uma lista nem a capa de um processo nesta página. Mande um print "
            "ou o conteúdo dela na conversa com a sua IA: ela transcreve e traz para cá."
        }
    aviso = (
        "Li só o que a página mostrava. Se a lista tem outras páginas, salve e envie cada uma: o "
        "que já entrou não duplica."
    )
    return _tabela(maior, [aviso])


def _tabela(linhas: list[list[str]], avisos: list[str]) -> dict[str, Any]:
    cheias = [sum(1 for v in x if v) for x in linhas[:20]]
    if not cheias or max(cheias) < 1:
        return {"erro": "O arquivo está vazio."}
    # relatório costuma ter título e filtros antes: o cabeçalho é a primeira linha quase cheia
    topo = next(i for i, n in enumerate(cheias) if n >= max(cheias) * 0.7)
    largura = max((i + 1 for x in linhas for i, v in enumerate(x) if v), default=0)
    if largura > MAX_COLUNAS:
        return {"erro": f"O arquivo tem mais de {MAX_COLUNAS} colunas. Exporte só as que importam."}
    colunas: list[str] = []
    for i in range(largura):
        nome = " ".join((linhas[topo][i] if i < len(linhas[topo]) else "").split())[:80]
        nome = nome or f"Coluna {i + 1}"
        repetidas = sum(1 for c in colunas if c == nome or c.startswith(f"{nome} ("))
        colunas.append(f"{nome} ({repetidas + 1})" if repetidas else nome)
    dados = [
        [topo + 2 + i, (x + [""] * largura)[:largura]]
        for i, x in enumerate(linhas[topo + 1 :])
        if any(x)
    ]
    if not dados:
        return {"erro": "Só achei o cabeçalho: o arquivo não tem linhas para importar."}
    if len(dados) > MAX_LINHAS:
        return {
            "erro": f"O arquivo passa de {MAX_LINHAS} linhas. Divida em partes (por ano, por "
            "exemplo) e envie uma de cada vez."
        }
    if sum(len(v) for _, x in dados for v in x) > MAX_TOTAL:
        return {"erro": "O arquivo tem texto demais. Tire as colunas de histórico e tente de novo."}
    return {"colunas": colunas, "linhas": dados, "avisos": avisos}


def _principal(caminho: str) -> dict[str, Any]:
    if caminho.lower().endswith(".xlsx"):
        return _tabela(*_do_excel(caminho))
    if caminho.lower().endswith((".html", ".htm")):
        return _da_pagina(caminho)
    return _tabela(_do_csv(caminho), [])


if __name__ == "__main__":
    limitar()
    sys.stdout.write(json.dumps(_principal(sys.argv[1])))
