"""O passado de um processo cadastrado à mão, buscado no DJEN pelo número (R-495).

Quem chega pela OAB já vem com o histórico. O que a pessoa digita não tem nada: o diário é
perguntado uma vez, pelo número. O que ainda pode ter prazo cai em “Chegou”, como sempre; o resto
fica no histórico do processo. O DJEN não traz tudo, e não achar nada também se anota.
"""

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from prumo import achados, caderno, colunas, db, diario, diario_leitor, visitas
from prumo.acesso import Ator
from prumo.erros import Invalido
from prumo.pessoas import normalizar
from prumo.relogio import agora, hoje

ANOS = 5
POR_VEZ = 10
LEU = "leu o passado no diário"
LETRAS = 300
AVISO = (
    "Na próxima leitura do diário, o Prumo busca o passado deste processo pelo número. O DJEN não "
    "traz tudo: confira também no tribunal."
)


def faltam(con: sqlite3.Connection, limite: int = POR_VEZ) -> list[sqlite3.Row]:
    """Processos em andamento que não nasceram do diário. Sigiloso não se pergunta fora.

    Publicação que chegou depois do cadastro não conta: o que veio antes dela segue faltando."""
    return con.execute(
        "SELECT n.id, json_extract(n.campos_json, '$.numero') AS numero "
        "FROM nota n JOIN nota c ON c.id = n.caso_id "
        f"WHERE {visitas.ATIVOS} AND n.arquivada = 0 AND c.sigiloso = 0 "
        "AND n.visibilidade = 'escritorio' "
        "AND length(replace(replace(json_extract(n.campos_json, '$.numero'), '-', ''), '.', '')) "
        "= 20 AND NOT EXISTS (SELECT 1 FROM processo_achado a "
        "WHERE a.numero = json_extract(n.campos_json, '$.numero')) "
        "AND NOT EXISTS (SELECT 1 FROM nota b WHERE b.tipo = 'publicacao' "
        "AND b.rowid < n.rowid AND b.caso_id = n.caso_id "
        "AND json_extract(b.campos_json, '$.processo') = n.id) "
        "AND NOT EXISTS (SELECT 1 FROM evento e WHERE e.nota_id = n.id AND e.acao = ?) "
        "ORDER BY n.rowid DESC LIMIT ?",
        (LEU, limite),
    ).fetchall()


def janelas(con: sqlite3.Connection) -> list[dict[str, str]]:
    de = hoje() - timedelta(days=365 * ANOS)
    fixo = {"de": de.isoformat(), "ate": hoje().isoformat(), "tipo": "processo"}
    return [{"processo": colunas.digitos(x["numero"]), **fixo} for x in faltam(con)]


def receber(banco: Path, numero: str, itens: list[Any]) -> dict[str, Any]:
    """O que o diário tem deste número. Se algo falhar, nada fica marcado, e ele volta à fila."""
    numero = colunas.digitos(numero)
    with db.leitura(banco) as con:
        dele = next((x for x in faltam(con, -1) if colunas.digitos(x["numero"]) == numero), None)
        if not dele:
            raise Invalido("Este processo não espera a busca pelo número.")
        quem = diario.quem_registra(con)
    r: dict[str, Any] = {"novas": 0, "repetidas": 0, "falhas": []}
    corte, recentes, antigas = diario.comeco(None), [], []
    for item in itens:
        try:
            if diario_leitor.numero_do_item(item) != numero:
                continue
            dia = diario_leitor.dia_do_item(item)
            str(item["id"])
        except (KeyError, ValueError, TypeError, AttributeError):
            recentes.append((item, f"processo {dele['numero']}"))  # `guardar` põe para conferir
            continue
        if dia >= corte:
            recentes.append((item, f"processo {dele['numero']}"))
        else:
            antigas.append((dia, item))
    try:
        diario.guardar(banco, quem, recentes, r)
    except diario.Falhou as erro:
        r["falhas"].append(f"processo {dele['numero']}: {erro}.")
        return r
    with db.transacao(banco) as con:
        for dia, item in antigas:
            _no_historico(con, dele["id"], dia, item)
        achou = [i for _, i in sorted(antigas, key=lambda x: x[0])] + [
            i for i, _ in recentes if isinstance(i, dict) and i.get("id")
        ]
        preenchidos = _preencher(con, quem, dele["id"], achou[-1]) if achou else []
        dito = {"achadas": len(antigas) + len(recentes), "preencheu": preenchidos}
        caderno.evento(con, _do_diario(quem), LEU, dele["id"], None, dito)
    return r


def _do_diario(quem: Ator) -> Ator:
    return Ator(quem.pessoa_id, quem.nome, quem.papel, "total", "extensao", "diário (DJEN)")


def _no_historico(con: sqlite3.Connection, processo_id: str, dia: date, item: dict) -> None:
    texto = " ".join(diario_leitor.limpar(item.get("texto")).split())
    tipo = str(item.get("tipoComunicacao") or "Publicação").strip()
    curto = texto[:LETRAS] + ("…" if len(texto) > LETRAS else "")
    con.execute(
        "INSERT OR IGNORE INTO andamento (processo_id, chave, data, texto, fonte, trazido_em) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            processo_id,
            f"djen:{item['id']}",
            dia.isoformat(),
            f"{tipo}: {curto}",
            f"DJEN {item.get('siglaTribunal') or ''}".strip(),
            agora(),
        ),
    )


def _preencher(
    con: sqlite3.Connection, quem: Ator, processo_id: str, item: dict[str, Any]
) -> list[str]:
    """Só o que está vazio. O nome do cliente é da pessoa: aqui ele só diz de que lado está."""
    equipe = set(diario.alvos(con)["oabs"])
    try:
        p = achados.ler_processo(item, equipe, False)
    except (KeyError, ValueError, TypeError, AttributeError):
        return []
    linha = con.execute("SELECT * FROM nota WHERE id = ?", (processo_id,)).fetchone()
    caso = con.execute("SELECT * FROM nota WHERE id = ?", (linha["caso_id"],)).fetchone()
    cliente = con.execute(
        "SELECT titulo FROM nota WHERE id = ?", (json.loads(caso["campos_json"])["cliente"],)
    ).fetchone()["titulo"]
    lados: dict[str, list[str]] = {}
    do_cliente = ""
    for parte in filter(None, p["partes"].split("; ")):
        nome, _, letra = parte.rpartition(" (")
        lados.setdefault(letra[:1], []).append(nome)
        if normalizar(nome) == normalizar(cliente):
            do_cliente = letra[:1]
    outros = lados.get({"A": "P", "P": "A"}.get(do_cliente, ""), [])
    do_caso = {
        "polo": {"A": "ativo", "P": "passivo"}.get(do_cliente),
        "parte_contraria": outros[0] if len(outros) == 1 else None,
    }
    feitos = []
    for nota, novos in ((linha, {"orgao": p["orgao"], "classe": p["classe"]}), (caso, do_caso)):
        antes = json.loads(nota["campos_json"])
        mudar = {k: x for k, x in novos.items() if x and not antes.get(k)}
        if mudar:
            caderno.aplicar_mudanca(
                con, _do_diario(quem), nota, mudar, avisar=False, conferir_papel=False
            )
            feitos += mudar
    return feitos
