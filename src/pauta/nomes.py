"""Troca de nomes no que sai para uma IA de fora (R-229).

"João da Silva" vira "[Cliente 1]", e a entrega volta com o nome certo. Só conhece quem está
cadastrado; número de processo, CPF, CNPJ, telefone, e-mail e endereço de arquivo saem pelo
formato. Nome solto no texto pode escapar: por isso a pessoa vê antes o que a IA recebe.
"""

import re
import unicodedata

from pauta.pessoas import normalizar

FORMATOS = (
    ("Link", re.compile(r"https?://[^\s<>\"')\]]+")),
    ("E-mail", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("Processo", re.compile(r"(?<!\d)\d{7}-?\d{2}\.?\d{4}\.?\d\.?\d{2}\.?\d{4}(?!\d)")),
    (
        "CNPJ",
        re.compile(r"(?<![\w/])[0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}/[0-9A-Z]{4}-\d{2}(?!\d)"),
    ),
    ("CNPJ", re.compile(r"(?<!\d)\d{14}(?!\d)")),
    ("CPF", re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")),
    ("Telefone", re.compile(r"(?<![\d(])\(?\d{2}\)?[ -]?9?\d{4}[ -]\d{4}(?!\d)")),
)
SO_NUMERO = ("Processo", "CNPJ", "CPF", "Telefone")
CATEGORIAS = ("Cliente", "Parte", *dict.fromkeys(c for c, _ in FORMATOS))
_ROTULO = re.compile(rf"\[({'|'.join(CATEGORIAS)}) (\d+)\]", re.IGNORECASE)
_SEM_COLCHETE = re.compile(rf"(?<!\[)\b({'|'.join(CATEGORIAS)}) (\d+)\b(?!\])")
_LIGA = {"da", "de", "do", "das", "dos", "e"}
_EMPRESA = {"ltda", "sa", "s", "a", "me", "epp", "eireli", "cia"}
# palavra de nome que, sozinha, não identifica ninguém
_COMUM = {
    *("banco", "empresa", "companhia", "comercio", "servicos", "industria", "sociedade", "grupo"),
    *("brasil", "brasileira", "nacional", "federal", "estado", "municipio", "prefeitura", "uniao"),
    *("cliente", "parte", "processo", "instituto", "associacao", "condominio", "filho", "junior"),
    *("neto", "santa", "santo", "seguros", "seguradora", "previdencia", "social", "publica"),
}


def _liso(texto: str) -> str:
    """Sem acento e em minúsculas, letra por letra: a posição continua a mesma."""
    return "".join((unicodedata.normalize("NFD", c)[0].lower() or c)[0] for c in texto)


def _padrao(partes: list[str]) -> re.Pattern[str]:
    entre = r"\W+(?:(?:d[aeo]s?|e)\W+)?"
    return re.compile(rf"(?<!\w){entre.join(map(re.escape, partes))}(?!\w)")


def _formas(nome: str, curto: bool) -> list[re.Pattern[str]]:
    """Do mais completo ao mais curto. `curto`: título e recado, onde se escreve só o sobrenome."""
    todas = re.findall(r"\w+", _liso(nome))
    partes = [p for p in todas if p not in _LIGA]
    if not partes or len("".join(partes)) < 4:
        return []
    sem_tipo = list(partes)
    while len(sem_tipo) > 1 and sem_tipo[-1] in _EMPRESA:
        sem_tipo.pop()
    empresa = len(sem_tipo) < len(partes)
    listas = [partes, sem_tipo] if len(sem_tipo) > 1 or not empresa else [partes]
    if len(sem_tipo) > 2 and not empresa:
        listas.append([sem_tipo[0], sem_tipo[-1]])
    if curto:
        listas += [[p] for p in sem_tipo if len(p) >= 4 and p not in _COMUM]
    return [_padrao(x) for x in listas if len(x) > 1 or x[0] not in _COMUM]


class Trocas:
    """Rótulo → valor. O mesmo valor tem sempre o mesmo rótulo dentro da tarefa."""

    def __init__(self, ja: dict[str, str] | None = None) -> None:
        self.de: dict[str, str] = dict(ja or {})

    def rotulo(self, categoria: str, valor: str) -> str:
        def chave(texto: str) -> str:
            so = re.sub(r"[^0-9A-Za-z]", "", texto).lower()
            return so if categoria in SO_NUMERO else normalizar(texto)

        da_vez = [k for k in self.de if k.startswith(f"[{categoria} ")]
        achado = next((k for k in da_vez if chave(self.de[k]) == chave(valor)), None)
        if not achado:
            achado = f"[{categoria} {len(da_vez) + 1}]"
            self.de[achado] = valor
        return achado

    def esconder(self, texto: str | None, nomes: list[tuple[str, str]], curto: bool = False) -> str:
        """`nomes`: (categoria, nome) de quem está no caso."""
        texto = unicodedata.normalize("NFC", texto or "")
        for categoria, padrao in FORMATOS:
            texto = padrao.sub(lambda m, c=categoria: self.rotulo(c, m[0]), texto)
        for categoria, nome in sorted(nomes, key=lambda x: -len(x[1])):
            for padrao in _formas(nome, curto):
                achados = list(padrao.finditer(_liso(texto)))
                for m in reversed(achados):
                    texto = texto[: m.start()] + self.rotulo(categoria, nome) + texto[m.end() :]
        return texto

    def devolver(self, texto: str) -> tuple[str, list[str]]:
        """(com os nomes de volta, os rótulos que não deu para trocar)."""
        sobraram: list[str] = []
        por_chave = {k.lower(): v for k, v in self.de.items()}

        def trocar(m: re.Match[str]) -> str:
            valor = por_chave.get(m[0].lower())
            if valor is None:
                sobraram.append(m[0])
            return valor or m[0]

        pronto = _ROTULO.sub(trocar, texto)
        # sem os colchetes, "Processo 1" pode ser texto comum: não troca, mas avisa
        sobraram += [
            m[0] for m in _SEM_COLCHETE.finditer(texto) if f"[{m[0]}]".lower() in por_chave
        ]
        return pronto, list(dict.fromkeys(sobraram))
