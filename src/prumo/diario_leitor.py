"""Acha o que é do escritório dentro de um caderno do DJEN (zip com JSON).

Roda sem IA e em processo isolado (`leitura.isolado`): o caderno de um tribunal grande tem dezenas
de milhares de comunicações. As expressões usam o RE2, de tempo linear: um padrão mal escrito fica
sem resultado, mas não trava a leitura do dia.
"""

import html
import json
import re
import sys
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import re2

from prumo.leitura import limitar

SEGUNDOS = 600
MAX_ARQUIVO = 400_000_000  # um JSON dentro do zip, já descompactado
MAX_TOTAL = 4_000_000_000
MAX_POR_PADRAO = 40  # por caderno: acima disso o padrão está amplo demais
_QUEBRA = re.compile(r"(?i)<br\s*/?>|</(?:p|div|tr|li|h\d)>")
_MUDO = re.compile(r"(?is)<(style|script)\b.*?</\1>")
_TAG = re.compile(r"<[^<>]+>")


def limpar(texto: Any) -> str:
    """HTML do tribunal → texto, com as quebras de parágrafo."""
    t = _MUDO.sub(" ", str(texto or ""))
    t = html.unescape(_TAG.sub(" ", _QUEBRA.sub("\n", t)))
    linhas = (" ".join(x.split()) for x in t.splitlines())
    return "\n".join(x for x in linhas if x)


def sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def compilar(padrao: str) -> Any:
    opcoes = re2.Options()
    opcoes.case_sensitive = False
    opcoes.log_errors = False
    return re2.compile(padrao, opcoes)


def padrao_da_oab(oab: str) -> str:
    """'RN 1234' → acha 'OAB/RN 1.234', 'OAB 1234/RN', 'OAB: RN001234'…"""
    uf, numero = oab.split()
    n = "".join(
        d + (r"\.?" if (len(numero) - i - 1) % 3 == 0 and i < len(numero) - 1 else "")
        for i, d in enumerate(numero)
    )
    return rf"\bOAB\W{{0,5}}(?:{uf}\D{{0,6}}0*{n}\b|(?:n\W{{0,3}})?0*{n}\W{{0,4}}{uf}\b)"


def numero_do_item(item: dict[str, Any]) -> str:
    bruto = item.get("numeroprocessocommascara") or item.get("numero_processo") or ""
    return re.sub(r"\D", "", str(bruto))


def dia_do_item(item: dict[str, Any]) -> date:
    """AAAA-MM-DD, com ou sem hora, ou DD/MM/AAAA. Outro formato ninguém adivinha: ValueError."""
    texto = str(item["data_disponibilizacao"]).strip()[:10]
    if m := re.fullmatch(r"(\d\d)/(\d\d)/(\d{4})", texto):
        return date(int(m[3]), int(m[2]), int(m[1]))
    return date.fromisoformat(texto)


def oabs_do_item(item: dict[str, Any]) -> list[str]:
    r = []
    for a in item.get("destinatarioadvogados") or []:
        adv = (a or {}).get("advogado") or {}
        numero = re.sub(r"\D", "", str(adv.get("numero_oab") or ""))
        if numero and adv.get("uf_oab"):
            r.append(f"{str(adv['uf_oab']).strip().upper()} {int(numero)}")
    return r


def nome_normalizado(valor: str) -> str:
    return " ".join(re.findall("[a-z0-9]+", sem_acento(valor).lower()))


class Peneira:
    def __init__(self, alvos: dict[str, Any]) -> None:
        self.advogados = {nome_normalizado(n): n for n in alvos.get("advogados", [])}
        self.oabs = set(alvos["oabs"])
        self.processos = set(alvos["processos"])
        self.no_texto = [(f"OAB {o} no texto", compilar(padrao_da_oab(o))) for o in alvos["oabs"]]
        self.padroes = [(p["nome"], compilar(p["padrao"])) for p in alvos["padroes"]]
        self.achados: Counter[str] = Counter()

    def motivo(self, item: dict[str, Any]) -> str | None:
        return next(iter(self.motivos(item)), None)

    def motivos(self, item: dict[str, Any]) -> list[str]:
        """Preserva a ordem da evidência mais forte e guarda as demais coincidências."""
        motivos = []
        for oab in oabs_do_item(item):
            if oab in self.oabs:
                motivos.append(f"OAB {oab}")
        if numero_do_item(item) in self.processos:
            motivos.append("processo da carteira")
        texto = limpar(item.get("texto"))
        for nome, expressao in self.no_texto:
            if expressao.search(texto):
                motivos.append(nome)
        if self.advogados:
            for a in item.get("destinatarioadvogados") or []:
                nome = ((a or {}).get("advogado") or {}).get("nome")
                if nome and (alvo := self.advogados.get(nome_normalizado(str(nome)))):
                    motivos.append(f"advogado {alvo}")
            inteiro = f" {nome_normalizado(texto)} "
            for chave, alvo in self.advogados.items():
                if f" {chave} " in inteiro:
                    motivos.append(f"nome no texto · {alvo}")
        simples = None
        for nome, expressao in self.padroes:
            simples = simples if simples is not None else sem_acento(texto)
            if expressao.search(texto) or expressao.search(simples):
                self.achados[nome] += 1
                if self.achados[nome] <= MAX_POR_PADRAO:
                    motivos.append(f"busca “{nome}”")
        return list(dict.fromkeys(motivos))


def _paginas(caminho: Path) -> Iterator[Any]:
    if not zipfile.is_zipfile(caminho):
        yield json.loads(caminho.read_bytes())
        return
    total = 0
    with zipfile.ZipFile(caminho) as z:
        for info in sorted(z.infolist(), key=lambda i: i.filename):
            if not info.filename.lower().endswith(".json"):
                continue
            total += info.file_size
            if info.file_size > MAX_ARQUIVO or total > MAX_TOTAL:
                raise ValueError("caderno grande demais")
            with z.open(info) as f:
                yield json.loads(f.read(MAX_ARQUIVO))


def peneirar(caminho: Path, alvos: dict[str, Any]) -> dict[str, Any]:
    peneira = Peneira(alvos)
    lidos, itens, estranhos = 0, [], 0
    for pagina in _paginas(caminho):
        dados = pagina.get("items") if isinstance(pagina, dict) else pagina
        if not isinstance(dados, list):
            return {"erro": "O caderno veio num formato que não conheço."}
        for item in dados:
            lidos += 1
            try:
                motivo = peneira.motivos(item)
            except (AttributeError, TypeError, ValueError):
                estranhos += 1  # um item torto não esconde os outros milhares (R-279)
                continue
            if motivo:
                itens.append({"item": item, "motivo": motivo})
    if estranhos * 2 > lidos:
        return {"erro": "O caderno veio num formato que não conheço."}
    demais = [n for n, q in peneira.achados.items() if q > MAX_POR_PADRAO]
    return {"lidos": lidos, "itens": itens, "amplos": demais, "estranhos": estranhos}


if __name__ == "__main__":
    limitar(SEGUNDOS)
    alvos = json.loads(Path(sys.argv[2]).read_text())
    sys.stdout.write(json.dumps(peneirar(Path(sys.argv[1]), alvos)))
