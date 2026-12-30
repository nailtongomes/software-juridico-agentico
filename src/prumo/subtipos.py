"""Tudo o que tem data para cumprir é prazo: processual ou interno (R-505, D-340).

Quem fala com o Prumo, pessoa ou IA, só conhece "prazo". Por dentro os dois são notas diferentes
(`prazo` e `tarefa`), porque terminam de jeitos diferentes: o processual, com o comprovante ou a
dispensa; o interno, com "já fiz". A tradução mora aqui, e em nenhum outro lugar.
"""

import re
from typing import Any

from prumo import catalogo
from prumo.erros import Invalido

PROCESSUAL, INTERNO = "prazo", "tarefa"
NOMES = {PROCESSUAL: "prazo processual", INTERNO: "prazo interno"}
# o assunto na porta de dados, que tem nome no plural
_NO_PLURAL = {"prazos_processuais": "prazos", "prazos_internos": "tarefas", "internos": "tarefas"}
_SUBTIPO = {
    **dict.fromkeys(("processual", "prazo_processual", "judicial", "fatal"), PROCESSUAL),
    **dict.fromkeys(("interno", "prazo_interno", "tarefa", "administrativo"), INTERNO),
}
_SO_DO_PROCESSO = ("data_fatal", "dias", "a_partir_de")
# o que se protocola: chamado de interno, ficaria sem a data do tribunal e sem o comprovante
_PECA = re.compile(
    r"\b(contest|replica|recurs|recorr|apela|agravo|embargo|contrarraz|impugna|manifesta|quesito"
    r"|memoria(l|is)\b|alegacoes finais|emendar)"
)
QUAL = (
    "Corre no tribunal: `subtipo` processual, com `processo` e `data_fatal`. Não sabe a data? "
    "Mande `dias` e `a_partir_de`: o Prumo conta. É só do escritório: `subtipo` interno, com "
    "`ate_quando` e `quem`. Na dúvida, é processual."
)


def dito(tipo: str) -> str:
    """O nome que a pessoa e a IA leem."""
    return NOMES.get(tipo, tipo)


def guardado(tipo: str) -> str:
    """O nome do banco: "prazo interno" é `tarefa`. O resto volta como veio."""
    return _SUBTIPO.get(catalogo.igual(tipo), tipo) if isinstance(tipo, str) else tipo


def assunto(nome: str) -> str:
    return _NO_PLURAL.get(catalogo.igual(nome), nome) if isinstance(nome, str) else nome


def da_busca(
    tipo: str, filtros: dict[str, Any] | None
) -> tuple[tuple[str, ...], dict[str, Any] | None]:
    """ "prazo" sozinho são os dois; com o subtipo, um só."""
    filtros = dict(filtros or {})
    pedido = filtros.pop("subtipo", None)
    if catalogo.igual(tipo) in ("prazo", "prazos"):
        return ((_qual(pedido),) if pedido else (PROCESSUAL, INTERNO)), filtros
    return (guardado(tipo),), filtros


def _qual(pedido: Any) -> str:
    achado = _SUBTIPO.get(catalogo.igual(str(pedido)))
    if not achado:
        raise Invalido(f"Não há prazo '{str(pedido)[:40]}'.", QUAL, regra="R-505")
    return achado


def ao_registrar(
    tipo: str, campos: dict[str, Any] | None, titulo: str | None
) -> tuple[str, dict[str, Any] | None, str]:
    """O tipo e os campos como o banco guarda, e o que dizer se o Prumo escolheu sozinho."""
    if (de_nome := guardado(tipo)) != tipo and de_nome in NOMES:
        campos = {**(campos or {}), "subtipo": de_nome if de_nome == INTERNO else "processual"}
    elif catalogo.igual(tipo) not in ("prazo", "prazos"):
        return tipo, campos, ""
    c = {k: v for k, v in (campos or {}).items() if v not in (None, "")}
    pedido = c.pop("subtipo", None)
    o_que = str(titulo or c.get("descricao") or c.get("o_que") or "")
    e_peca = bool(_PECA.search(catalogo.igual(o_que).replace("_", " ")))
    corre = [x for x in _SO_DO_PROCESSO if x in c]
    if pedido:
        qual = _qual(pedido)
    elif corre or c.get("publicacao"):
        qual = PROCESSUAL
    elif c.get("processo") or e_peca:  # pode ser do tribunal: ninguém supõe que não
        raise Invalido("Este prazo é processual ou interno?", QUAL, regra="R-505")
    else:
        qual = INTERNO
    if qual == PROCESSUAL:
        return PROCESSUAL, _com_nomes(c, {"o_que": "descricao", "quem": "responsavel"}), ""
    if corre:
        raise Invalido(
            f"Prazo interno não tem {' nem '.join(f'`{x}`' for x in corre)}.",
            "A data dele vai em `ate_quando`. Se é o prazo do processo, `subtipo` processual.",
            regra="R-505",
        )
    avisa = ""
    if e_peca and c.get("processo"):
        avisa = (
            "Entrou como prazo interno, que não controla a data do tribunal. O prazo do processo "
            "tem de estar na agenda: confira."
        )
    elif not pedido:
        avisa = "Entrou como prazo interno: não corre no tribunal. Se corre, diga de que processo."
    return INTERNO, _do_interno(c), avisa


def destino_dito(destino: Any) -> Any:
    """Na triagem o destino é `prazo` ou `interno`; `tarefa` e "prazo interno" dizem o mesmo."""
    achado = _SUBTIPO.get(catalogo.igual(destino)) if isinstance(destino, str) else None
    return {PROCESSUAL: "prazo", INTERNO: "interno"}.get(achado, destino)


def do_destino(destino: str, campos: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """O destino e os campos como o banco guarda."""
    c = dict(campos)
    pedido = c.pop("subtipo", None)
    destino = guardado(destino)
    if destino == PROCESSUAL and pedido:
        destino = _qual(pedido)
    return destino, _do_interno(c) if destino == INTERNO else c


def _do_interno(c: dict[str, Any]) -> dict[str, Any]:
    nomes = {"descricao": "o_que", "responsavel": "quem", "data": "ate_quando"}
    return _com_nomes(c, {**nomes, "publicacao": "origem"})


def _com_nomes(c: dict[str, Any], nomes: dict[str, str]) -> dict[str, Any]:
    """`descricao` e `o_que` dizem o mesmo: vale o do subtipo, se ele ainda não veio."""
    r = dict(c)
    for veio, certo in nomes.items():
        if veio in r and certo not in r:
            r[certo] = r.pop(veio)
    return r


def ao_mudar(tipo: str, campos: dict[str, Any] | None) -> dict[str, Any] | None:
    """Um subtipo não vira o outro: bastaria isso para encerrar uma contestação com "já fiz"."""
    if tipo not in NOMES or not campos:
        return campos
    c = dict(campos)
    if "subtipo" in c and _qual(c.pop("subtipo")) != tipo:
        if tipo == PROCESSUAL:
            raise Invalido(
                "Prazo processual não vira interno.",
                "Ele se encerra com o comprovante, ou com `encerrar`, e o motivo. Entrou por "
                "engano: `decidir` desfazer.",
                regra="R-506",
            )
        raise Invalido(
            "Prazo interno não vira processual: falta contar a data.",
            "Registre o processual, com `processo` e `dias` ou `data_fatal`, e conclua este.",
            regra="R-506",
        )
    return _do_interno(c) if tipo == INTERNO else c
