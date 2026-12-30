"""Radar: processos novos contra os clientes, achados pelo nome no diário ou trazidos de fora.

Cada achado vira algo que chegou e espera destino (R-10): abrir o caso, ou descartar com o motivo.
O número fica guardado, para ninguém responder duas vezes. Achar no diário não é citação, e o Prumo
diz isso em todo lugar: o prazo da defesa conta de outro dia (R-330 a R-333).
"""

import json
import re
import sqlite3
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from prumo import avisos, caderno, contagem, diario_leitor, pessoas, vigiados
from prumo.acesso import Ator
from prumo.erros import Conflito, Invalido, JaExiste
from prumo.relogio import agora, hoje

UM_A_UM = 20  # por cliente, de uma vez; o resto vem numa lista só
NA_LISTA = 100
CITACAO = (
    "Isto não é a citação, e não diz se ela já aconteceu. Pergunte ao cliente e olhe o Domicílio "
    "Judicial Eletrônico: o prazo da defesa conta da citação, e não desta data."
)
PELO_NOME = "Achado pelo nome: confira se é mesmo este cliente. "
SEGREDO = re.compile(r"(?i)segredo\s+de\s+justi[çc]a")


def amplo(n: int) -> str:
    return f"o nome é comum demais ({n} publicações). Deixe-o mais completo no `radar` do cliente"


# ---------------------------------------------------------------- o que o diário trouxe


def do_diario(
    itens: Iterable[Any], busca: str, equipe: set[str]
) -> tuple[list[dict[str, Any]], list[Any]]:
    """Os processos, um de cada, em que o nome aparece como réu ou sem dizer o lado. Os de um
    advogado da casa já chegam pela OAB dele. Devolve também o que não deu para ler."""
    r: dict[str, dict[str, Any]] = {}
    estranhos = []
    for item in itens:
        try:
            numero = diario_leitor.numero_do_item(item)
            dia = diario_leitor.dia_do_item(item).isoformat()
            partes = [
                (str(d.get("nome") or "").strip(), str(d.get("polo") or "").strip().upper()[:1])
                for d in item.get("destinatarios") or []
            ]
            nossa = set(diario_leitor.oabs_do_item(item)) & equipe
        except (AttributeError, KeyError, TypeError, ValueError):
            estranhos.append(item)
            continue
        if not any(nome for nome, _ in partes):  # veio por um nome: sem nome, o formato mudou
            estranhos.append(item)
            continue
        lados = {polo for nome, polo in partes if vigiados.aparece(busca, nome)}
        if not lados or lados == {"A"} or nossa:
            continue
        if len(numero) != 20:
            estranhos.append(item)
            continue
        texto = f"{item.get('texto') or ''} {item.get('nomeClasse') or ''}"
        novo = {
            "numero": numero,
            "dia": dia,
            "orgao": _onde(item.get("siglaTribunal"), item.get("nomeOrgao")),
            "classe": str(item.get("nomeClasse") or "").strip(),
            "sigiloso": bool(SEGREDO.search(diario_leitor.limpar(texto))),
            "partes": "; ".join(
                n + {"A": " (autor)", "P": " (réu)"}.get(p, "") for n, p in partes[:8] if n
            ),
        }
        antes = r.get(numero)
        if antes:  # a primeira publicação é a que mais perto está do começo
            novo["dia"] = min(novo["dia"], antes["dia"])
            novo["partes"] = max(novo["partes"], antes["partes"], key=len)
            novo["sigiloso"] |= antes["sigiloso"]
        r[numero] = novo
    return list(r.values()), estranhos


def _onde(*partes: Any) -> str:
    return " · ".join(p for x in partes if (p := str(x or "").strip()))


def com_pontos(numero: str) -> str:
    n = numero
    return f"{n[:7]}-{n[7:9]}.{n[9:13]}.{n[13]}.{n[14:16]}.{n[16:]}"


# ---------------------------------------------------------------- virar pergunta


def descobrir(
    con: sqlite3.Connection,
    ator: Ator,
    cliente_id: str,
    achados: list[dict[str, Any]],
    fonte: str,
    pelo_nome: bool = True,
) -> dict[str, int]:
    """Guarda os que ninguém viu ainda. Os recentes vêm um a um; os antigos, e o que passar de
    `UM_A_UM`, numa lista só: ligar o radar não pode encher a caixa de ninguém (R-331)."""
    carteira = {
        re.sub(r"\D", "", x["numero"] or "")
        for x in con.execute(
            "SELECT json_extract(campos_json, '$.numero') AS numero FROM nota "
            "WHERE tipo = 'processo' AND arquivada = 0"
        )
    }
    vistos = {
        x["numero"]
        for x in con.execute("SELECT numero FROM radar WHERE cliente_id = ?", (cliente_id,))
    }
    r = {"novos": 0, "em_lista": 0, "repetidos": 0}
    um_a_um, lista = [], []
    restrito = _restrito(con, cliente_id)
    for x in achados:
        if x["numero"] in vistos or x["numero"] in carteira:
            r["repetidos"] += 1
            continue
        vistos.add(x["numero"])
        recente = int(x["numero"][9:13]) >= hoje().year - 1
        (um_a_um if recente and len(um_a_um) < UM_A_UM else lista).append(x)
    cliente = con.execute("SELECT * FROM nota WHERE id = ?", (cliente_id,)).fetchone()
    c = json.loads(cliente["campos_json"])
    for x in um_a_um:
        dito = _dizer(c["nome"], x)
        nota = _chegou(con, ator, c, dito, fonte, pelo_nome, restrito, cliente_id, x)
        _anotar(con, [x], cliente_id, nota)
    if lista:
        nota = _chegou(
            con, ator, c, _dizer_lista(c["nome"], lista), fonte, pelo_nome, restrito, cliente_id
        )
        _anotar(con, lista, cliente_id, nota)
    return {**r, "novos": len(um_a_um), "em_lista": len(lista)}


def _anotar(con: sqlite3.Connection, achados: list[Any], cliente_id: str, nota_id: str) -> None:
    con.executemany(
        "INSERT INTO radar VALUES (?, ?, ?, ?)",
        [(x["numero"], cliente_id, nota_id, agora()) for x in achados],
    )


def _dizer(cliente: str, x: dict[str, Any]) -> str:
    detalhes = ", ".join(filter(None, (x.get("classe"), x.get("orgao"))))
    texto = (
        f"Processo que não está no Prumo e cita {cliente.rstrip('.')}: {com_pontos(x['numero'])}"
    )
    texto += f", {detalhes}." if detalhes else "."
    if x.get("partes"):
        texto += f" Partes: {x['partes']}."
    if x.get("dia"):
        texto += f" Saiu no diário em {contagem.dizer(x['dia'])}."
    if x.get("ajuizado_em"):
        texto += f" Ajuizado em {contagem.dizer(x['ajuizado_em'])}."
    return texto


def _dizer_lista(cliente: str, lista: list[dict[str, Any]]) -> str:
    n = len(lista)
    linhas = [
        f"{com_pontos(x['numero'])} {' · '.join(filter(None, (x.get('classe'), x.get('orgao'))))}"
        for x in lista[:NA_LISTA]
    ]
    if n > NA_LISTA:
        linhas.append(f"e mais {n - NA_LISTA}")
    quantos = "Mais 1 processo cita" if n == 1 else f"Mais {n} processos citam"
    return (
        f"{quantos} {cliente} e não {'está' if n == 1 else 'estão'} no Prumo. São mais antigos, "
        "ou vieram muitos de uma vez. Algum é de vocês? Traga pelo número, em “Trazer ou levar "
        "dados”.\n\n" + "\n".join(linhas)
    )


def _chegou(
    con: sqlite3.Connection,
    ator: Ator,
    cliente: dict[str, Any],
    resumo: str,
    fonte: str,
    pelo_nome: bool,
    restrito: bool,
    cliente_id: str,
    achado: dict[str, Any] | None = None,
) -> str:
    """Quem decide é quem cuida do cliente; sem ninguém, a triagem do escritório."""
    campos: dict[str, Any] = {
        "resumo": resumo,
        "de": f"Radar: {fonte}"[:200],
        "conferir": (PELO_NOME if pelo_nome else "") + CITACAO,
    }
    sigiloso = restrito or bool(achado and achado.get("sigiloso"))
    if achado:
        dados = {k: v for k, v in achado.items() if v not in (None, "", False)}
        campos["processo_novo"] = {**dados, "cliente": cliente_id}
    dono = quem_cuida(con, cliente_id, cliente) or (_um_socio(con) if sigiloso else None)
    # de segredo de justiça, só quem cuida do cliente vê: o caso ainda não existe para proteger
    r = caderno.registrar_em(
        con, ator, "chegada", campos, visibilidade="privado" if sigiloso else "escritorio"
    )
    if dono:
        con.execute("UPDATE nota SET dono_id = ? WHERE id = ?", (dono, r["id"]))
        avisos.avisar(con, ator, dono, "radar", r["id"])
    return r["id"]


def quem_cuida(con: sqlite3.Connection, cliente_id: str, cliente: dict[str, Any]) -> str | None:
    """O responsável do cadastro ou, sem ele, quem responde por mais casos ativos do cliente."""
    if cliente.get("responsavel"):
        return cliente["responsavel"]
    x = con.execute(
        "SELECT json_extract(n.campos_json, '$.responsavel') AS quem FROM nota n "
        "JOIN pessoa p ON p.id = json_extract(n.campos_json, '$.responsavel') AND p.ativo = 1 "
        "WHERE n.tipo = 'caso' AND n.arquivada = 0 "
        "AND json_extract(n.campos_json, '$.cliente') = ? "
        "AND json_extract(n.campos_json, '$.situacao') = 'ativo' "
        "GROUP BY quem ORDER BY count(*) DESC, max(n.rowid) DESC LIMIT 1",
        (cliente_id,),
    ).fetchone()
    return x["quem"] if x else None


def _restrito(con: sqlite3.Connection, cliente_id: str) -> bool:
    """Todos os casos dele são sigilosos: nem o nome pode aparecer para o resto da equipe."""
    x = con.execute(
        "SELECT count(*) AS n, sum(sigiloso) AS s FROM nota WHERE tipo = 'caso' "
        "AND arquivada = 0 AND json_extract(campos_json, '$.cliente') = ?",
        (cliente_id,),
    ).fetchone()
    return bool(x["n"]) and x["n"] == x["s"]


def _um_socio(con: sqlite3.Connection) -> str | None:
    return next((p["id"] for p in pessoas.listar(con) if p["papel"] == "socio"), None)


# ---------------------------------------------------------------- é nosso: abrir o caso


DO_CASO = ("titulo", "responsavel", "controlador", "participantes", "area", "polo", "sigiloso")
DO_PROCESSO = ("orgao", "classe", "assunto", "ajuizado_em", "valor_da_causa")


def habilitar(
    con: sqlite3.Connection, ator: Ator, chegada: dict[str, Any], campos: dict[str, Any]
) -> dict[str, Any]:
    """Caso, processo e a tarefa de conferir a citação, de uma vez (R-332)."""
    if estranhos := set(campos) - {*DO_CASO, *DO_PROCESSO, "cliente", "numero"}:
        raise Invalido(
            f"Não conheço: {', '.join(sorted(estranhos))}.",
            f"Para abrir o caso: cliente, numero, {', '.join(DO_CASO)}.",
        )
    achado = chegada.get("processo_novo") or {}
    numero = _numero(campos.get("numero") or achado.get("numero"), chegada["resumo"])
    if ja := con.execute(
        "SELECT id, caso_id FROM nota WHERE tipo = 'processo' AND arquivada = 0 AND "
        "replace(replace(json_extract(campos_json, '$.numero'), '-', ''), '.', '') = ?",
        (numero,),
    ).fetchone():
        ve = avisos.enxerga(con, ator.pessoa_id, ja["id"])
        raise JaExiste(
            "Este processo já está no Prumo" + (f": {ja['id']}." if ve else ", num caso restrito."),
            "`triar` com guardar, no caso dele." if ve else "Fale com um sócio.",
            regra="R-332",
        )
    quem = campos.get("cliente") or achado.get("cliente")
    if not quem:
        raise Invalido("De qual cliente?", "Mande `cliente` em `campos`.")
    cliente = caderno.achar(con, ator, quem, ("cliente",))
    dele = json.loads(cliente["campos_json"])
    do_caso = {k: campos[k] for k in DO_CASO if k in campos}
    do_caso.setdefault("polo", "passivo")
    do_caso.setdefault("titulo", _titulo(dele["nome"], achado, numero))
    if responsavel := quem_cuida(con, cliente["id"], dele):
        do_caso.setdefault("responsavel", responsavel)
    if achado.get("sigiloso"):
        do_caso["sigiloso"] = True
    caso = caderno.registrar_em(
        con, ator, "caso", {**do_caso, "cliente": cliente["id"]}, servico=False
    )
    do_processo = {k: v for k in DO_PROCESSO if (v := campos.get(k) or achado.get(k))}
    processo = caderno.registrar_em(
        con,
        ator,
        "processo",
        {**do_processo, "numero": com_pontos(numero), "caso": caso["id"]},
        servico=False,
    )
    responsavel = json.loads(
        con.execute("SELECT campos_json FROM nota WHERE id = ?", (caso["id"],)).fetchone()[0]
    )["responsavel"]
    r = {
        "id": caso["id"],
        "titulo": caso["titulo"],
        "processo": processo["id"],
        "mensagem": f"Caso aberto: {caso['titulo']}, processo {com_pontos(numero)}.",
        "alertas": [*caso.get("alertas", []), *processo.get("alertas", [])],
    }
    if do_caso["polo"] == "passivo":
        tarefa = caderno.registrar_em(
            con,
            ator,
            "tarefa",
            {
                "o_que": f"Conferir se {dele['nome']} já foi citado e abrir o prazo da defesa",
                "quem": responsavel,
                "caso": caso["id"],
                "ate_quando": _proximo_util().isoformat(),
            },
            corpo_md=CITACAO,
        )
        r["tarefa"] = tarefa["id"]
        r["mensagem"] += f" {CITACAO} Ficou um prazo interno para isso, até o próximo dia útil."
    return r


def sugerir(con: sqlite3.Connection, achado: dict[str, Any]) -> dict[str, Any]:
    """O que a tela já preenche: quem lê só confirma."""
    x = con.execute("SELECT campos_json FROM nota WHERE id = ?", (achado["cliente"],)).fetchone()
    c = json.loads(x["campos_json"])
    return {
        "titulo": _titulo(c["nome"], achado, achado["numero"]),
        "cliente": c["nome"],
        "responsavel": quem_cuida(con, achado["cliente"], c),
    }


def _numero(dito: Any, resumo: str) -> str:
    numeros = {re.sub(r"\D", "", n) for n in contagem.CNJ.findall(str(dito or "") or resumo)}
    if len(numeros) != 1:
        raise Invalido(
            "Qual é o número do processo?",
            "Mande `numero` em `campos`. Sem processo ainda, `registrar` o caso e use guardar.",
            regra="R-332",
        )
    return numeros.pop()


def _titulo(cliente: str, achado: dict[str, Any], numero: str) -> str:
    """ "Maria Silva x Construtora Atlântico": como a página do tribunal mostra."""
    outro = next(
        (
            n.removesuffix(" (autor)")
            for n in (achado.get("partes") or "").split("; ")
            if n.endswith(" (autor)")
        ),
        "",
    )
    return f"{outro} x {cliente}"[:120] if outro else f"{cliente}, processo {com_pontos(numero)}"


def _proximo_util() -> date:
    d = hoje() + timedelta(days=1)
    while contagem.nao_util(d, []):
        d += timedelta(days=1)
    return d


def exigir_chegada(tipo: str) -> None:
    if tipo != "chegada":
        raise Conflito(
            "Só o que chegou vira caso.",
            "Publicação: registre o processo, ou `triar` com o `processo` dela.",
        )
