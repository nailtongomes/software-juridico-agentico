"""Nome de parte como o tribunal manda: com numeração, papel grudado e acento em minúscula (R-483).

Limpa só a forma. Quem é cliente, quem é a outra parte e quem não é nenhum dos dois: `achados`.
"""

import re

from prumo.pessoas import normalizar

_NUMERO = re.compile(r"^\s*\d{1,3}\s*[.)-]\s*(?=[^\W\d_])")
_PAPEL = (
    r"(?:POLO\s+(?:ATIVO|PASSIVO)|AUTORA?|AUTORES|EXEQUENTE|REQUERENTE|RECLAMANTE|IMPETRANTE|"
    r"EMBARGANTE|APELANTE|AGRAVANTE|RECORRENTE|PROMOVENTE|DEMANDANTE|EXECUTAD[OA]|REQUERID[OA]|"
    r"RECLAMAD[OA]|IMPETRAD[OA]|EMBARGAD[OA]|APELAD[OA]|AGRAVAD[OA]|RECORRID[OA]|PROMOVID[OA]|"
    r"DEMANDAD[OA]|R[ÉE]US?|R[ÉE]|INTERESSAD[OA]|LITISCONSORTE|ASSISTENTE|TERCEIR[OA]\s+INTERESSAD[OA]|"
    r"ADVOGAD[OA])S?(?:\(A?S?\))?"
)
_NO_FIM = re.compile(rf"\s*[(\[]\s*{_PAPEL}(?:\s*/\s*{_PAPEL})*\s*[)\]]\s*$", re.I)
_NO_COMECO = re.compile(rf"^\s*{_PAPEL}\s*:\s*", re.I)

_ACUSA = re.compile(
    r"\bministerio publico\b|\bpromotoria\b|\bprocuradoria (?:geral de|da) justica\b"
)
_DEFENDE = re.compile(
    r"\bdefensoria publica\b|\bdefensora? publica?o?\b|^(?:advocacia|procuradoria)\b|"
    r"\badvocacia geral d[aoe]\b"
)


def acertar_caixa(texto: str) -> str:
    """'CONSTRUçõES' → 'CONSTRUÇÕES': só o acento veio em minúscula."""
    sem = [c for c in texto if c.isalpha()]
    simples = [c for c in sem if c.isascii()]
    if len(simples) > 1 and all(c.isupper() for c in simples) and any(c.islower() for c in sem):
        return texto.upper()
    return texto


def limpar(nome: str | None) -> str:
    n = " ".join(str(nome or "").split())
    for _ in range(3):  # "1. AUTOR: FULANO (AGRAVANTE)"
        antes = n
        n = _NO_FIM.sub("", _NO_COMECO.sub("", _NUMERO.sub("", n))).strip(" ;,-")
        if n == antes:
            break
    return acertar_caixa(n)


def separar(partes: str | None) -> list[tuple[str, str]]:
    """'FULANO (A); BANCO (P)' → [(nome limpo, polo)], cada nome uma vez."""
    r: dict[str, tuple[str, str]] = {}
    for x in filter(None, (partes or "").split("; ")):
        m = re.fullmatch(r"(.*?)(?: \((\w{1,3})\))?", x, re.S)
        nome, polo = limpar(m[1]), m[2] or ""
        if nome:
            r.setdefault(normalizar(nome), (nome, polo))
    return list(r.values())


def juntar(partes: list[tuple[str, str]]) -> str:
    return "; ".join(f"{n} ({p})" if p else n for n, p in partes)


def acusa(nome: str) -> bool:
    """Ministério Público: pode ser a outra parte, nunca o cliente."""
    return bool(_ACUSA.search(normalizar(nome).replace("-", " ")))


def orgao_que_advoga(nome: str) -> bool:
    """Ministério Público, Defensoria, procuradoria: atuam no processo, e não são cliente."""
    return acusa(nome) or bool(_DEFENDE.search(normalizar(nome).replace("-", " ")))
