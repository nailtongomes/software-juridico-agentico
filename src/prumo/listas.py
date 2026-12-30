"""Listas fechadas: opções certas onde se escrevia livre (R-517 a R-521).

O padrão nasce no código; quem hospeda acrescenta ou tira, no banco mestre; cada escritório
acrescenta as suas, como nota do tipo `termo` com `lista`. A IA escolhe entre as três somadas.
O que já estava gravado, ou veio de importação, nunca se perde nem se recusa: aparece em `arrumar`.
"""

import contextlib
import json
import sqlite3
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from prumo import db
from prumo.acesso import Ator, exigir_decisao
from prumo.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from prumo.pessoas import normalizar
from prumo.relogio import agora

MAX_ITENS, MAX_LETRAS = 60, 60
QUEM_ACRESCENTA = ("socio", "controladoria")
GUARDA = 60  # segundos que o padrão do banco mestre fica na memória


@dataclass(frozen=True)
class Lista:
    nome: str
    plural: str
    campos: tuple[tuple[str, str], ...]
    opcoes: tuple[str, ...]
    fixas: tuple[str, ...] = ()  # o código depende delas: ninguém tira
    outros_nomes: dict[str, str] = field(default_factory=dict)


LISTAS = {
    "area": Lista(
        "área do direito",
        "Áreas do direito",
        (("caso", "area"), ("conhecimento", "area")),
        (
            *("Administrativo", "Ambiental", "Bancário", "Cível", "Consumidor", "Criminal"),
            *("Digital", "Eleitoral", "Empresarial", "Família e sucessões", "Fazenda Pública"),
            *("Imobiliário", "Médico e saúde", "Previdenciário", "Propriedade intelectual"),
            *("Trabalhista", "Tributário"),
        ),
        outros_nomes={
            **dict.fromkeys(("civil", "direito civil"), "Cível"),
            **dict.fromkeys(("penal", "crime"), "Criminal"),
            **dict.fromkeys(("trabalho", "direito do trabalho"), "Trabalhista"),
            **dict.fromkeys(("familia", "sucessoes", "sucessorio"), "Família e sucessões"),
            **dict.fromkeys(("previdencia", "inss"), "Previdenciário"),
            **dict.fromkeys(("fiscal", "tributaria"), "Tributário"),
            **dict.fromkeys(("saude", "medico", "direito medico"), "Médico e saúde"),
            "direito do consumidor": "Consumidor",
        },
    ),
    "sistema": Lista(
        "sistema do processo",
        "Sistemas de processo",
        (("processo", "sistema"),),
        (
            *("PJe", "eproc", "e-SAJ", "Projudi", "SEEU", "SEI", "Creta", "Tucujuris"),
            *("e-CAC", "Meu INSS", "Físico"),
        ),
        outros_nomes={"esaj": "e-SAJ", "saj": "e-SAJ", "e-proc": "eproc", "papel": "Físico"},
    ),
    "compromisso": Lista(
        "tipo de compromisso",
        "Tipos de compromisso",
        (("compromisso", "tipo"),),
        (
            *("audiencia", "pericia", "reuniao", "atendimento"),
            *("Julgamento", "Sustentação oral", "Diligência", "Despacho", "outro"),
        ),
        fixas=("audiencia", "pericia", "reuniao", "atendimento", "outro"),
    ),
    "contato": Lista(
        "papel do contato",
        "Papéis de contato",
        (("contato", "papel"),),
        (
            *("parte_contraria", "terceiro", "testemunha", "advogado_contrario", "correspondente"),
            *("perito", "assistente_tecnico", "outro"),
        ),
        fixas=(
            *("parte_contraria", "terceiro", "testemunha", "advogado_contrario", "correspondente"),
            *("perito", "assistente_tecnico", "outro"),
        ),
    ),
}
DO_CAMPO = {campo: lista for lista, x in LISTAS.items() for campo in x.campos}
ROTULOS = {
    "audiencia": "audiência",
    "pericia": "perícia",
    "reuniao": "reunião",
    "parte_contraria": "parte contrária",
    "advogado_contrario": "advogado contrário",
    "assistente_tecnico": "assistente técnico",
}


def rotulo(item: str) -> str:
    return ROTULOS.get(item, item)


def _chave(texto: Any) -> str:
    return " ".join(normalizar(str(texto)).replace("_", " ").split())


# ---------------------------------------------------------------- o padrão, de quem hospeda

_mestre: Path | None = None
_lido: tuple[float, dict[str, dict[str, bool]]] | None = None


def ligar(caminho: Path | None) -> None:
    """De onde vem o que quem hospeda mudou. Sem banco mestre, vale o padrão do código."""
    global _mestre, _lido
    _mestre, _lido = caminho, None


def _mudancas(caminho: Path | None) -> dict[str, dict[str, bool]]:
    """{lista: {item: entrou}}. Sem o banco mestre, o escritório segue com o padrão do código."""
    r: dict[str, dict[str, bool]] = {}
    if caminho and caminho.exists():
        with contextlib.suppress(sqlite3.Error), db.leitura(caminho) as con:
            for x in con.execute("SELECT lista, item, entrou FROM padrao ORDER BY criado_em, item"):
                r.setdefault(x["lista"], {})[x["item"]] = bool(x["entrou"])
    return r


def _somar(lista: str, mudou: dict[str, bool]) -> list[str]:
    x = LISTAS[lista]
    itens = [i for i in x.opcoes if mudou.get(i, True) or i in x.fixas]
    return itens + [i for i, entrou in mudou.items() if entrou and i not in itens]


def padrao(lista: str) -> list[str]:
    global _lido
    if _lido is None or time.monotonic() - _lido[0] > GUARDA:
        _lido = (time.monotonic(), _mudancas(_mestre))
    return _somar(lista, _lido[1].get(lista, {}))


def do_mestre(caminho: Path) -> list[dict[str, Any]]:
    mudou = _mudancas(caminho)
    return [
        {
            "lista": n,
            "nome": x.plural,
            "itens": [
                {"item": i, "rotulo": rotulo(i), "fixa": i in x.fixas}
                for i in _somar(n, mudou.get(n, {}))
            ],
            "tiradas": [i for i in x.opcoes if not mudou.get(n, {}).get(i, True)],
        }
        for n, x in LISTAS.items()
    ]


def _qual(lista: str) -> str:
    n = _chave(lista)
    achada = next((k for k, x in LISTAS.items() if n in (k, _chave(x.nome), _chave(x.plural))), "")
    if not achada:
        raise Invalido(f"Não há lista “{str(lista)[:40]}”.", f"Listas: {', '.join(LISTAS)}.")
    return achada


def _limpo(item: Any) -> str:
    texto = " ".join(str(item or "").split())
    if not texto or len(texto) > MAX_LETRAS:
        raise Invalido(f"Cada opção tem de 1 a {MAX_LETRAS} letras.", regra="R-519")
    return texto


def mudar_padrao(caminho: Path, lista: str, item: str, tirar: bool = False) -> dict[str, Any]:
    """Vale para todos os escritórios, no máximo em um minuto. O que já foi gravado fica (R-518)."""
    global _lido
    lista, item = _qual(lista), _limpo(item)
    x = LISTAS[lista]
    from prumo import mestre  # ele importa o caderno, que importa este

    mestre.migrar(caminho)
    with db.transacao(caminho, sem_teto=True) as con:
        mudou = {
            y["item"]: bool(y["entrou"])
            for y in con.execute("SELECT item, entrou FROM padrao WHERE lista = ?", (lista,))
        }
        valendo = _somar(lista, mudou)
        achada = next((i for i in valendo if _chave(i) == _chave(item)), None)
        if tirar:
            if not achada:
                raise NaoEncontrado(f"“{item}” não está em {x.plural}.")
            if achada in x.fixas:
                raise Invalido(f"“{rotulo(achada)}” não sai: o Prumo depende dela.", regra="R-518")
        else:
            if achada:
                raise Conflito(f"“{rotulo(achada)}” já está em {x.plural}.")
            if len(valendo) >= MAX_ITENS:
                raise Invalido(f"{x.plural} já tem {MAX_ITENS} opções.", "Tire as sem uso.")
            achada = next((i for i in x.opcoes if _chave(i) == _chave(item)), item)
        con.execute("DELETE FROM padrao WHERE lista = ? AND item = ?", (lista, achada))
        if (achada in x.opcoes) == tirar:  # o que só desfaz a mudança de antes não se guarda
            con.execute(
                "INSERT INTO padrao (lista, item, entrou, criado_em) VALUES (?, ?, ?, ?)",
                (lista, achada, int(not tirar), agora()),
            )
    _lido = None
    fez = (
        "saiu. O que já foi gravado com ela fica como está"
        if tirar
        else "entrou, e vale para todos os escritórios"
    )
    return {"mensagem": f"{x.plural}: “{rotulo(achada)}” {fez}."}


def como_texto(listas: list[dict[str, Any]]) -> str:
    linhas = []
    for x in listas:
        linhas.append(f"- {x['lista']} ({x['nome']}): {', '.join(i['item'] for i in x['itens'])}")
        if x["tiradas"]:
            linhas.append(f"  tiradas por você: {', '.join(x['tiradas'])}")
    return "\n".join(linhas)


# ---------------------------------------------------------------- as do escritório


def da_casa(con: sqlite3.Connection, lista: str) -> list[dict[str, Any]]:
    """O que o escritório acrescentou. `igual_a`: é só outro nome de uma opção que já há."""
    return [
        {"id": x["id"], "item": c["termo"], "igual_a": c.get("no_prumo")}
        for x in con.execute(
            "SELECT id, campos_json FROM nota WHERE tipo = 'termo' AND arquivada = 0 "
            "AND visibilidade = 'escritorio' AND json_extract(campos_json, '$.lista') = ? "
            "ORDER BY criada_em, id",
            (lista,),
        )
        for c in [json.loads(x["campos_json"])]
    ]


def opcoes(con: sqlite3.Connection, lista: str) -> list[str]:
    itens = padrao(lista)
    ja = {_chave(i) for i in itens}
    novas = [x["item"] for x in da_casa(con, lista) if not x["igual_a"]]
    return itens + [i for i in novas if _chave(i) not in ja]


def _acha(con: sqlite3.Connection, lista: str, valor: str) -> str | None:
    """A opção que isto quer dizer: a mesma palavra, ou outro nome dela."""
    certas = {_chave(i): i for i in opcoes(con, lista)}
    dito = _chave(valor)
    outros = {_chave(k): v for k, v in LISTAS[lista].outros_nomes.items()}
    outros |= {_chave(x["item"]): x["igual_a"] for x in da_casa(con, lista) if x["igual_a"]}
    return certas.get(dito) or certas.get(_chave(outros.get(dito, "")))


def do_tipo(con: sqlite3.Connection, tipo: str) -> dict[str, list[str]]:
    return {campo: opcoes(con, n) for (t, campo), n in DO_CAMPO.items() if t == tipo}


def encaixar(
    con: sqlite3.Connection, ator: Ator, tipo: str, campos: dict[str, Any], fechada: bool
) -> tuple[dict[str, Any], list[str]]:
    """O valor escrito como está na lista. Fora dela: recusa com as opções; na carga de dados
    (`fechada=False`) entra como veio, e `arrumar` mostra (R-517, R-520)."""
    avisos, novos = [], dict(campos)
    for (t, campo), lista in DO_CAMPO.items():
        valor = campos.get(campo)
        if t != tipo or not isinstance(valor, str) or not valor.strip():
            continue
        x = LISTAS[lista]
        if certa := _acha(con, lista, valor):
            novos[campo] = certa
            if _chave(certa) != _chave(valor):
                avisos.append(f"“{valor}” ficou como “{rotulo(certa)}”, da lista.")
        elif fechada or x.fixas:
            quer = json.dumps({"termo": valor[:MAX_LETRAS], "lista": lista}, ensure_ascii=False)
            nova = (
                f"É nova mesmo? Com o ok da pessoa, `registrar` tipo termo, campos {quer}."
                if ator.papel in QUEM_ACRESCENTA
                else "Quem acrescenta à lista é um sócio ou a controladoria."
            )
            sem = "" if x.fixas else f" Nenhuma serve: grave sem `{campo}` e diga à pessoa."
            raise Invalido(
                f"“{valor[:60]}” não está na lista: {x.nome}.",
                f"Escolha: {', '.join(opcoes(con, lista))}.{sem} {nova}",
                regra="R-517",
            )
    return novos, avisos


def preparar(campos: dict[str, Any], visibilidade: str) -> dict[str, Any]:
    """O termo que é opção de lista não precisa explicar o que significa."""
    if not campos.get("lista"):
        return campos
    if visibilidade == "privado":
        raise Invalido("A opção vale para a equipe toda.", "Registre sem `visibilidade`.")
    dito = f"o mesmo que {campos['no_prumo']}" if campos.get("no_prumo") else "opção da lista"
    return {**campos, "significa": campos.get("significa") or dito}


def conferir(
    con: sqlite3.Connection, ator: Ator, campos: dict[str, Any], antigos: dict[str, Any] | None
) -> None:
    """Quem acrescenta, e se já não havia (R-519)."""
    chaves = ("lista", "termo", "no_prumo")
    antes = antigos or {}
    if not (campos.get("lista") or antes.get("lista")):
        return
    if antigos and all(antes.get(c) == campos.get(c) for c in chaves):
        return
    if ator.papel not in QUEM_ACRESCENTA:
        raise SemPermissao(
            "Quem muda as listas do escritório é um sócio ou a controladoria.",
            "Peça a um deles, com o motivo.",
            regra="R-519",
        )
    exigir_decisao(ator)
    lista = campos.get("lista")
    if not lista:
        return
    item = campos["termo"] = _limpo(campos["termo"])
    outros = [x for x in da_casa(con, lista) if _chave(x["item"]) != _chave(antes.get("termo", ""))]
    ja = {_chave(i): i for i in [*padrao(lista), *(x["item"] for x in outros)]}
    if _chave(item) in ja:
        raise Conflito(f"“{rotulo(ja[_chave(item)])}” já está na lista.", regra="R-519")
    if campos.get("no_prumo"):
        certa = _acha(con, lista, campos["no_prumo"])
        if not certa:
            raise Invalido(
                f"“{campos['no_prumo'][:60]}” não está na lista.",
                f"`no_prumo` é uma destas: {', '.join(opcoes(con, lista))}. Opção nova: sem ele.",
                regra="R-519",
            )
        campos["no_prumo"] = certa
    if len(outros) >= MAX_ITENS:
        raise Invalido(f"O escritório já acrescentou {MAX_ITENS} aqui.", "Tire as sem uso.")


def ver(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    return [
        {
            "lista": n,
            "nome": x.plural,
            "padrao": [rotulo(i) for i in padrao(n)],
            "da_casa": da_casa(con, n),
        }
        for n, x in LISTAS.items()
    ]


def fora(con: sqlite3.Connection, notas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """O que veio de importação, ou saiu da lista depois, e pede uma escolha (R-520)."""
    r = []
    for (tipo, campo), lista in DO_CAMPO.items():
        certas = set(opcoes(con, lista))
        conta = Counter(
            v
            for n in notas
            if n["tipo"] == tipo and (v := n["campos"].get(campo)) and v not in certas
        )
        if conta:
            r.append({"campo": f"{tipo}.{campo}", "valores": conta.most_common(12)})
    return r
