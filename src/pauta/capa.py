"""A capa de um processo, na página salva do tribunal, vira linha de importação (R-281).

Roda no processo isolado da planilha: página de fora não é confiável. Não conhece cada tribunal:
procura rótulos comuns ("Classe judicial", "Órgão julgador") ao lado do valor, e os poucos nomes
internos do eproc e do e-SAJ. O que não reconhece fica de fora; nada vira prazo.
"""

import re
from html.parser import HTMLParser
from typing import Any, NamedTuple

from pauta.colunas import chave
from pauta.pessoas import normalizar

CNJ = re.compile(r"\d{7}-?\d{2}\.?\d{4}\.?\d\.?\d{2}\.?\d{4}")
# o primeiro nome da lista que aparecer na página é o que vale
ROTULOS = {
    "numero": (
        *("numero processo", "numero do processo", "n do processo", "no do processo", "processo"),
        *("processo n", "processo no", "numero", "numero unificado", "numero cnj", "autos"),
    ),
    "classe": ("classe judicial", "classe processual", "classe da acao", "classe"),
    "assunto": ("assuntos", "assunto", "assunto principal"),
    "orgao": ("orgao julgador", "vara", "juizo", "orgao", "unidade judiciaria"),
    "foro": ("foro", "comarca", "jurisdicao", "secao judiciaria", "subsecao judiciaria"),
    "data": (
        *("data da distribuicao", "data de distribuicao", "data do ajuizamento", "distribuicao"),
        *("distribuido em", "data da autuacao", "data de autuacao", "autuacao"),
        "ultima distribuicao",
    ),
    "valor": ("valor da causa", "valor da acao"),
    "sigilo": ("segredo de justica", "nivel de sigilo do processo", "nivel de sigilo", "sigilo"),
}
DE_QUE = {rotulo: campo for campo, nomes in ROTULOS.items() for rotulo in nomes}
POR_ID = {
    "txtNumProcesso": "numero",
    "txtClasse": "classe",
    "txtOrgaoJulgador": "orgao",
    "txtAutuacao": "data",
    "fldAssuntos": "assunto",
    "numeroProcesso": "numero",
    "classeProcesso": "classe",
    "assuntoProcesso": "assunto",
    "varaProcesso": "orgao",
    "foroProcesso": "foro",
    "dataHoraDistribuicaoProcesso": "data",
    "valorAcaoProcesso": "valor",
}
COLUNAS = {
    "numero": "Número do processo",
    "cliente": "Nome do cliente",
    "orgao": "Órgão julgador",
    "classe": "Classe",
    "assunto": "Assunto",
    "data": "Data da distribuição",
    "sigilo": "Segredo de justiça",
    "sistema": "Sistema",
    "partes": "Partes",
    "valor": "Valor da causa",
    "quando": "Distribuição, como está na página",
}
ATIVO = (
    r"autora?|requerentes?|reqtes?|exequentes?|exeqtes?|impetrantes?|imptes?|reclamantes?|"
    r"embargantes?|embgtes?|agravantes?|apelantes?|recorrentes?|polo ativo"
)
PASSIVO = (
    r"re|reus?|requerid[oa]s?|reqd[oa]s?|executad[oa]s?|exectd[oa]s?|impetrad[oa]s?|"
    r"reclamad[oa]s?|embargad[oa]s?|agravad[oa]s?|apelad[oa]s?|recorrid[oa]s?|polo passivo"
)
_PAPEL = re.compile(rf"(?:{ATIVO}|{PASSIVO}|interessad[oa]|terceir[oa] interessad[oa])")
_PARTE = re.compile(r"^(.{2,150}?)(?:\s+-\s+(?:CPF|CNPJ):?\s*[\d./-]+)?\s*\(([^()]{2,40})\)$")
_MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]

VAZIAS = {"br", "img", "input", "hr", "meta", "link", "area", "base", "col", "source", "wbr"}
MUDAS = {"script", "style", "noscript", "template", "select", "textarea", "title"}
# não separam o texto em dois: "<b>Classe</b>:" é um rótulo só
CORRIDAS = {"b", "strong", "i", "em", "u", "font", "small", "a", "abbr", "sup"}
FECHA = {"dt": ("dt", "dd"), "dd": ("dt", "dd"), "td": ("td", "th"), "th": ("td", "th")}
FECHA |= {"tr": ("td", "th", "tr"), "li": ("li",)}
PARA_EM = {"table", "dl", "ul", "ol"}


class Bloco(NamedTuple):
    texto: str
    linha: int  # a <tr> em que está, ou 0
    valor: int  # o <dd> em que está, ou 0
    ident: str  # id conhecido que o contém
    parte: str | None  # eproc: papel escrito no próprio nome


class _Pagina(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.blocos: list[Bloco] = []
        self.abertas: list[tuple[str, int, dict[str, str | None]]] = []
        self.texto: list[str] = []
        self.n = self.mudo = 0

    def _soltar(self) -> None:
        texto = " ".join("".join(self.texto).split())
        self.texto = []
        if not texto:
            return
        linha = valor = 0
        ident, parte = "", None
        for tag, n, a in self.abertas:  # vence o mais de dentro
            if tag == "table":
                linha = 0
            linha = n if tag == "tr" else linha
            valor = n if tag == "dd" else valor
            ident = str(a.get("id")) if a.get("id") in POR_ID else ident
            if "infraNomeParte" in (a.get("class") or ""):
                parte = a.get("data-parte") or ""
        self.blocos.append(Bloco(texto[:4_000], linha, valor, ident, parte))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in MUDAS:
            self.mudo += 1
        if self.mudo:
            return
        if tag not in CORRIDAS:
            self._soltar()
        if tag in VAZIAS:
            return
        for i in range(len(self.abertas) - 1, -1, -1):  # <td> sem </td> é comum
            outra = self.abertas[i][0]
            if outra in FECHA.get(tag, ()):
                del self.abertas[i:]
            elif outra in PARA_EM or tag not in FECHA:
                break
        self.n += 1
        self.abertas.append((tag, self.n, dict(attrs)))

    def handle_endtag(self, tag: str) -> None:
        if tag in MUDAS:
            self.mudo = max(0, self.mudo - 1)
            return
        if self.mudo or tag in VAZIAS:
            return
        if tag not in CORRIDAS:
            self._soltar()
        for i in range(len(self.abertas) - 1, -1, -1):
            if self.abertas[i][0] == tag:
                del self.abertas[i:]
                return
            if self.abertas[i][0] == "table":
                return

    def handle_data(self, data: str) -> None:
        if not self.mudo:
            self.texto.append(data)


def ler(pagina: str) -> dict[str, Any] | None:
    """{colunas, linhas, avisos}, ou None se a página não é a capa de um processo."""
    p = _Pagina()
    p.feed(pagina)
    p.close()
    p._soltar()
    fichas = _fichas(p.blocos)
    if not fichas:
        return None
    if len(fichas) == 1:
        fichas[0]["partes"] = _partes(p.blocos)
    avisos = [
        "Li a capa, não as movimentações: prazo só nasce de publicação ou de quem o registra.",
        "Processo novo: diga quem é o cliente (a página mostra as partes, não de que lado vocês "
        "estão) e quem fica responsável.",
    ]
    sistema = _sistema(pagina)
    linhas = []
    for f in fichas:
        linha, recados = _arrumar(f, sistema)
        avisos += [r for r in recados if r not in avisos]
        linhas.append(linha)
    usadas = [c for c in COLUNAS if c in ("numero", "cliente") or any(x.get(c) for x in linhas)]
    return {
        "colunas": [COLUNAS[c] for c in usadas],
        "linhas": [[i, [x.get(c, "") for c in usadas]] for i, x in enumerate(linhas, 1)],
        "avisos": avisos,
    }


def _fichas(blocos: list[Bloco]) -> list[dict[str, str]]:
    """Uma por processo. Número rotulado abre outra ficha: há lista que vem em cartões."""
    fichas: list[dict[str, Any]] = [{}]
    for campo, posicao, valor in _pares(blocos):
        if campo == "numero":
            achado = CNJ.search(valor)
            if not achado:
                continue
            numero = re.sub(r"\D", "", achado[0])
            if fichas[-1].get("numero", numero) != numero:
                fichas.append({})
            fichas[-1]["numero"] = numero
        elif posicao < fichas[-1].get(campo, (99, ""))[0]:
            fichas[-1][campo] = (posicao, valor)
    if len(fichas) == 1 and "numero" not in fichas[0]:
        # os autos do PJe mostram o número no alto, sem rótulo
        soltos = [m[0] for b in blocos if (m := CNJ.match(b.texto)) and len(b.texto) < 60]
        if soltos and len(fichas[0]) >= 2:
            fichas[0]["numero"] = re.sub(r"\D", "", soltos[0])
    prontas = [f for f in fichas if "numero" in f and len(f) >= 3]
    return [{c: v if c == "numero" else v[1] for c, v in f.items()} for f in prontas]


def _pares(blocos: list[Bloco]) -> list[tuple[str, int, str]]:
    """(campo, posição do rótulo na lista dele, valor), na ordem da página."""
    r = []
    vistos: set[str] = set()
    for i, b in enumerate(blocos):
        if b.ident and b.ident not in vistos:
            vistos.add(b.ident)
            dela = [x.texto for x in blocos[i:] if x.ident == b.ident]
            r.append((POR_ID[b.ident], 0, _juntar(dela)))
            continue
        rotulo, _, junto = b.texto.partition(":")
        campo = DE_QUE.get(chave(rotulo)) if len(rotulo) < 60 else None
        if not campo:
            continue
        posicao = ROTULOS[campo].index(chave(rotulo))
        seguinte = blocos[i + 1] if i + 1 < len(blocos) else None
        if junto.strip():
            r.append((campo, posicao, junto.strip()))
        elif campo == "sigilo" and (not seguinte or not _sim_ou_nao(seguinte.texto)):
            r.append((campo, posicao, "?"))  # só a etiqueta "Segredo de justiça", sem dizer mais
        elif seguinte and seguinte.linha == b.linha and not _e_rotulo(seguinte.texto):
            if seguinte.valor:
                dela = [x.texto for x in blocos[i + 1 :] if x.valor == seguinte.valor]
                r.append((campo, posicao, _juntar(dela)))
            else:
                r.append((campo, posicao, seguinte.texto))
    return r


def _e_rotulo(texto: str) -> bool:
    return texto.endswith(":") or chave(texto) in DE_QUE


def _juntar(textos: list[str]) -> str:
    fora = {"codigo", "descricao", "principal", "sim", "nao", "assuntos", ""}
    if len(textos) == 1:
        return textos[0]
    uteis = [t for t in textos if chave(t) not in fora and not chave(t).isdigit()]
    return "; ".join(dict.fromkeys(uteis))


def _sim_ou_nao(texto: str) -> str:
    t = normalizar(texto)
    if re.match(r"nao\b|sem sigilo|publico|nivel 0", t) or "nivel 0" in t:
        return "Não"
    if re.match(r"sim\b|segredo|sigilos", t) or re.search(r"nivel [1-9]", t):
        return "Sim"
    return ""


def _sistema(pagina: str) -> str:
    if "txtNumProcesso" in pagina or "infraEventoDescricao" in pagina:
        return "eproc"
    if 'id="classeProcesso"' in pagina or 'id="varaProcesso"' in pagina:
        return "e-SAJ"
    if "propertyView" in pagina or "texto-movimento" in pagina or "/pje" in pagina.lower():
        return "PJe"
    return ""


def _partes(blocos: list[Bloco]) -> str:
    """ "Maria (autor); Empresa (réu)". O CPF fica na página: aqui só ajuda a dizer quem é quem."""
    r = []
    for i, b in enumerate(blocos):
        antes = blocos[i - 1] if i else None
        if b.parte is not None:
            r.append((b.texto, b.parte.lower()))
        elif (m := _PARTE.match(b.texto)) and _PAPEL.fullmatch(normalizar(m[2])):
            r.append((m[1], m[2].lower()))
        elif antes and antes.texto.endswith(":") and antes.linha == b.linha:
            papel = antes.texto.rstrip(": ")
            if _PAPEL.fullmatch(normalizar(papel).rstrip(".")):
                r.append((b.texto, papel.lower()))
    return "; ".join(dict.fromkeys(f"{n} ({p})" if p else n for n, p in r))[:2_000]


def _arrumar(f: dict[str, str], sistema: str) -> tuple[dict[str, str], list[str]]:
    x, recados = {**f, "sistema": sistema}, []
    n = f["numero"]
    x["numero"] = f"{n[:7]}-{n[7:9]}.{n[9:13]}.{n[13]}.{n[14:16]}.{n[16:]}"
    for campo in ("classe", "assunto"):  # "(7)" é o código do CNJ
        x[campo] = re.sub(r"\s*\(\d+\)", "", f.get(campo, ""))
    foro = f.get("foro", "")
    if foro and normalizar(foro) not in normalizar(f.get("orgao", "")):
        x["orgao"] = ", ".join(filter(None, (f.get("orgao"), foro)))
    if f.get("data"):
        x["data"] = _data(f["data"])
        if not x["data"]:
            x["quando"] = f["data"]
    if "sigilo" in f:
        x["sigilo"] = _sim_ou_nao(f["sigilo"])
        if not x["sigilo"]:
            x["sigilo"] = "Sim"
            recados.append(
                "A página fala em segredo de justiça, sem dizer se vale para este processo. Na "
                "dúvida, entra como sigiloso: só a equipe do caso e os sócios veem. Confira."
            )
    return x, recados


def _data(texto: str) -> str:
    if m := re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", texto):
        return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    m = re.match(r"(\d{1,2}) (?:de )?([a-z]{3})\w*\.? (?:de )?(\d{4})", normalizar(texto))
    if m and m[2] in _MESES:
        return f"{m[3]}-{_MESES.index(m[2]) + 1:02d}-{int(m[1]):02d}"
    return texto[:10] if re.match(r"\d{4}-\d\d-\d\d", texto) else ""
