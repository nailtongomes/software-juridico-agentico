"""Validação e apresentação dos passos declarados pelo escritório. Sem gravação."""

import re
import sqlite3
from typing import Any

from prumo import avisos, contagem, ias, pessoas
from prumo.acesso import Ator
from prumo.erros import Invalido, SemPermissao

DA_EQUIPE = ("socio", "controladoria")  # os demais criam só para si, por data
MAX_PASSOS = 12
# quanto se tem para fazer, se ninguém disser
DIAS = {"data": 0, "silencio": 3, "caso": 5, "prazo": 2, "publicacao": 2}
DO_PASSO = {
    *("o_que", "instrucoes", "quem", "dias", "antes_do_fatal", "prazo", "corridos"),
    *("em_dobro", "depois"),
}
CONTROLADOR = "controlador"
_RESPONSAVEL = {"responsavel", "o responsavel", "responsavel pelo caso", "o responsavel pelo caso"}
_CONTROLADOR = {CONTROLADOR, "quem controla", "controlador do caso", "quem controla o caso"}


def abreviar(letras: int, texto: str) -> str:
    """O título inteiro, ou cortado entre palavras: no meio delas, parece defeito."""
    texto = " ".join(texto.split())
    if len(texto) <= letras:
        return texto
    return texto[: letras - 1].rsplit(" ", 1)[0].rstrip(",.;:") + "…"


def linhas_de(texto: str) -> list[str]:
    limpas = (re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", x).strip() for x in texto.splitlines())
    return [x[:200] for x in limpas if x]


# ---------------------------------------------------------------- os passos


def preparar(
    con: sqlite3.Connection,
    ator: Ator,
    r: dict[str, Any],
    passos: list[dict[str, Any]] | None,
    instrucoes: str,
    quem: str | None,
    dias: int | None,
    nome: str,
) -> list[dict[str, Any]]:
    """Os passos como ficam guardados: quem já é o id, e o que não se disse fica de fora."""
    if not passos:
        linhas = linhas_de(instrucoes)
        if not linhas:
            raise Invalido("Falta o que fazer.", "Escreva em `instrucoes`, ou mande os `passos`.")
        if r["tipo"] == "caso":  # uma lista: cada linha é uma tarefa
            passos = [{"o_que": x} for x in linhas]
        else:
            passos = [{"o_que": nome, "instrucoes": "" if instrucoes == nome else instrucoes}]
    if len(passos) > MAX_PASSOS:
        raise Invalido(f"São mais de {MAX_PASSOS} passos.", "Junte os parecidos.")
    certos: list[dict[str, Any]] = []
    for n, bruto in enumerate(passos, 1):
        if not isinstance(bruto, (dict, str)):
            raise Invalido(f"Passo {n}: informe um texto ou objeto.")
        p = {"o_que": bruto} if isinstance(bruto, str) else dict(bruto)
        if estranhos := set(p) - DO_PASSO:
            raise Invalido(
                f"Passo {n}: não conheço {', '.join(sorted(estranhos))}.",
                f"Cada passo aceita: {', '.join(sorted(DO_PASSO))}.",
            )
        # Zero é uma escolha explícita de dia. Em Python, 0 == False.
        p = {k: v for k, v in p.items() if v is not None and v != ""}
        for campo in ("prazo", "corridos", "em_dobro", "depois"):
            if campo in p and not isinstance(p[campo], bool):
                raise Invalido(f"Passo {n}: use true ou false em `{campo}`.")
            if p.get(campo) is False:
                del p[campo]
        for campo in ("o_que", "instrucoes", "quem"):
            if campo in p and not isinstance(p[campo], str):
                raise Invalido(f"Passo {n}: informe texto em `{campo}`.")
        if not str(p.get("o_que") or "").strip():
            raise Invalido(f"Passo {n}: falta `o_que`.")
        p["o_que"] = abreviar(200, str(p["o_que"]))
        if not p.get("prazo") and "antes_do_fatal" not in p:
            p.setdefault("dias", DIAS[r["tipo"]] if dias is None else dias)
        _conferir_passo(n, p, r, certos)
        if escolhido := _de_quem(con, ator, r, p.get("quem") or quem):
            p["quem"] = escolhido
        else:
            p.pop("quem", None)
        if p.get("prazo") and p.get("quem") and _papel(con, p["quem"]) == "agente":
            raise Invalido(
                f"Passo {n}: prazo fica com uma pessoa.",
                "Dê à IA um prazo interno, como a minuta.",
                regra="R-06",
            )
        certos.append(p)
    return certos


def _conferir_passo(n: int, p: dict[str, Any], r: dict[str, Any], antes: list[Any]) -> None:
    for campo, teto in (("dias", 60), ("antes_do_fatal", 30)):
        v = p.get(campo, 0)
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= teto:
            raise Invalido(f"Passo {n}: `{campo}` vai de 0 a {teto} dias.")
    if len(p.get("instrucoes") or "") > 4_000:
        raise Invalido(f"Passo {n}: ficou longo demais.", "Instruções até 4.000 letras.")
    if p.get("prazo"):
        if r["tipo"] != "publicacao":
            raise Invalido(
                f"Passo {n}: prazo só nasce de publicação, que diz quando ele começa.",
                "Nos outros gatilhos, use um prazo interno com `dias`.",
                regra="R-304",
            )
        if "antes_do_fatal" in p or p.get("depois"):
            raise Invalido(f"Passo {n}: o prazo não espera outro passo nem conta para trás.")
        return
    if p.get("corridos") or p.get("em_dobro"):
        raise Invalido(f"Passo {n}: `corridos` e `em_dobro` são de passo com `prazo`.")
    if "antes_do_fatal" in p and r["tipo"] != "prazo" and not any(x.get("prazo") for x in antes):
        raise Invalido(
            f"Passo {n}: antes de qual prazo?",
            "`antes_do_fatal` pede um passo anterior com `prazo`, ou `quando` de prazo novo.",
        )
    if p.get("depois") and not any(not x.get("prazo") for x in antes):
        raise Invalido(f"Passo {n}: `depois` espera um prazo interno que venha antes dele.")


def _de_quem(con: sqlite3.Connection, ator: Ator, r: dict[str, Any], quem: Any) -> str | None:
    """O id de quem faz, `controlador`, ou None: o responsável pelo caso."""
    dito = pessoas.normalizar(str(quem or ""))
    papel = dito in _CONTROLADOR or dito in _RESPONSAVEL
    if r["tipo"] == "data":
        if papel:
            raise Invalido("Por data, não há caso.", "Diga o nome de quem faz.")
        if not quem:
            return ator.pessoa_id
    if papel or not quem:
        return CONTROLADOR if dito in _CONTROLADOR else None
    faz = avisos.como_ator(con, pessoas.resolver(con, str(quem), ator.pessoa_id))
    if faz.pessoa_id != ator.pessoa_id and ator.papel not in DA_EQUIPE:
        raise SemPermissao(
            "Você cria fluxo para si. Para um colega, é a controladoria ou um sócio.",
            "Deixe `quem` vazio, ou peça a um deles.",
            regra="R-274",
        )
    if faz.papel == "agente" and not ias.ficha(con, faz.pessoa_id):
        raise Invalido(f"Ninguém responde pela IA {faz.nome}.", regra="R-134")
    return faz.pessoa_id


def _papel(con: sqlite3.Connection, pessoa_id: str) -> str:
    x = con.execute("SELECT papel FROM pessoa WHERE id = ?", (pessoa_id,)).fetchone()
    return x["papel"] if x else ""


def quem_confere(
    con: sqlite3.Connection, ator: Ator, quem: str | None, passos: list[dict[str, Any]]
) -> Ator | None:
    if not quem:
        return None
    confere = avisos.como_ator(con, pessoas.resolver(con, quem, ator.pessoa_id))
    if confere.papel == "agente":
        raise Invalido("Quem confere é uma pessoa.", regra="R-106")
    if any(p.get("quem") == confere.pessoa_id for p in passos):
        raise Invalido(
            "Quem faz não confere o próprio trabalho.",
            "Deixe `quem_confere` vazio: confere o responsável pelo caso.",
            regra="R-04",
        )
    return confere


def legiveis(con: sqlite3.Connection, passos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Para a pessoa ler: nome no lugar do id e o prazo por extenso."""
    nomes, r = pessoas.nomes(con), []
    for p in passos:
        quem = p.get("quem")
        de = {None: "o responsável pelo caso", CONTROLADOR: "quem controla o caso"}
        r.append(
            {
                "o_que": p["o_que"],
                "instrucoes": p.get("instrucoes") or "",
                "quem": de.get(quem) or nomes.get(quem, "alguém que saiu"),
                "ate": _dizer_ate(p),
                "prazo": bool(p.get("prazo")),
                "depois": bool(p.get("depois")),
            }
        )
    return r


def _dizer_ate(p: dict[str, Any]) -> str:
    if p.get("prazo"):
        if not p.get("dias"):
            return "prazo com os dias que o texto trouxer"
        return f"prazo de {contagem.dizer_leitura(p['dias'], p.get('corridos'), p.get('em_dobro'))}"
    if n := p.get("antes_do_fatal"):
        return f"{n} dia{'s' * (n > 1)} úte{'is' if n > 1 else 'l'} antes do fatal".replace(
            "útel", "útil"
        )
    if "antes_do_fatal" in p:
        return "no dia do fatal"
    n = p["dias"]
    return f"em {n} dia{'s' * (n > 1)}" if n else "no mesmo dia"
