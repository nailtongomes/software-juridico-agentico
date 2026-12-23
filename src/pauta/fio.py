"""O fio de um trabalho: o que chegou → o que se fez → o que saiu, com a prova.

Não há tabela própria: os passos já se ligam pelos campos `publicacao`, `origem`, `trabalho` e
`arquivo`, que viram vínculos automáticos. De qualquer passo se chega a todos os outros.
"""

import json
import sqlite3
from typing import Any

from pauta import pessoas
from pauta.acesso import Ator, clausula_visivel
from pauta.relogio import dizer_dia

LIGA = "('publicacao', 'origem', 'trabalho')"
MAX_PASSOS = 40


def _nota(con: sqlite3.Connection, ator: Ator, nota_id: str) -> dict[str, Any] | None:
    clausula, p = clausula_visivel(ator)
    x = con.execute(
        f"SELECT n.id, n.tipo, n.titulo, n.dono_id, n.campos_json, n.criada_em FROM nota n "
        f"WHERE n.id = :id AND {clausula}",
        {**p, "id": nota_id},
    ).fetchone()
    return {**dict(x), "campos": json.loads(x["campos_json"])} if x else None


def _anterior(con: sqlite3.Connection, nota_id: str) -> str | None:
    x = con.execute(
        f"SELECT destino_id AS id FROM vinculo WHERE origem_id = :id AND automatico = 1 "
        f"AND rotulo IN {LIGA} "
        "UNION SELECT v.origem_id FROM vinculo v JOIN nota n ON n.id = v.origem_id "
        "WHERE v.destino_id = :id AND v.automatico = 1 AND v.rotulo = 'arquivo' "
        "AND n.tipo = 'chegada' LIMIT 1",
        {"id": nota_id},
    ).fetchone()
    return x["id"] if x else None


def raiz(con: sqlite3.Connection, ator: Ator, nota_id: str) -> dict[str, Any] | None:
    """O começo do fio, até onde a pessoa pode ver."""
    atual, vistos = _nota(con, ator, nota_id), set()
    while atual and atual["id"] not in vistos:
        vistos.add(atual["id"])
        acima = _anterior(con, atual["id"])
        anterior = _nota(con, ator, acima) if acima else None
        if not anterior:
            break
        atual = anterior
    return atual


def _br(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}"


DESTINO = {
    "nova": "sem destino ainda",
    "virou_prazo": "virou prazo",
    "virou_tarefa_ou_compromisso": "virou trabalho",
    "ciencia_sem_providencia": "só ciência",
    "descartada": "descartada",
    "guardada": "guardada no caso",
    "virou_trabalho": "virou trabalho",
}


def frase(n: dict[str, Any], quem: dict[str, str]) -> str:
    c, tipo = n["campos"], n["tipo"]
    motivo = f" ({c['motivo']})" if c.get("motivo") else ""
    if tipo == "publicacao":
        return f"publicada em {_br(c['data'])}, {DESTINO[c['destino']]}{motivo}"
    if tipo == "chegada":
        return f"chegou em {_br(n['criada_em'])}, {DESTINO[c['situacao']]}{motivo}"
    if tipo == "prazo":
        fim = c["situacao"] in ("cumprido", "dispensado", "perdido")
        estado = c["situacao"] if fim else f"vence {dizer_dia(c['data_fatal'])}"
        return f"{quem.get(c['responsavel'], '')}, {estado}"
    if tipo == "tarefa":
        return f"{quem.get(c.get('quem'), 'sem responsável')}, {c['situacao'].replace('_', ' ')}"
    if tipo == "pedido":
        return f"pedido a {quem.get(c['para'], '')}, {c['situacao']}" + (
            f": {c['resposta']}" if c.get("resposta") else ""
        )
    if tipo == "compromisso":
        return f"{quem.get(c['dono'], '')}, {_br(c['quando'])}"
    if tipo == "documento":
        if c.get("papel") == "comprovante":
            texto = f"comprovante, protocolo em {_br(c['protocolado_em'])}"
        else:
            texto = f"feito por {quem.get(n['dono_id'], '')}"
        return texto + (", recusado" if c["situacao"] == "recusado" else "") + motivo
    return ""


def fio(con: sqlite3.Connection, ator: Ator, nota_id: str) -> list[dict[str, Any]]:
    """Todos os passos, do começo ao fim. Vazio quando a nota não faz parte de um fio."""
    comeco = raiz(con, ator, nota_id)
    if not comeco:
        return []
    quem = pessoas.nomes(con)
    passos: list[dict[str, Any]] = []
    fila, vistos = [(comeco, 0)], {comeco["id"]}
    while fila and len(passos) < MAX_PASSOS:
        n, nivel = fila.pop(0)
        passos.append(
            {
                "id": n["id"],
                "tipo": n["tipo"],
                "titulo": n["titulo"],
                "frase": frase(n, quem),
                "nivel": nivel,
            }
        )
        filhos = con.execute(
            f"SELECT v.origem_id AS id FROM vinculo v WHERE v.destino_id = :id "
            f"AND v.automatico = 1 AND v.rotulo IN {LIGA} ORDER BY v.criado_em, v.rowid",
            {"id": n["id"]},
        ).fetchall()
        seguintes = [
            (x, nivel + 1)
            for f in filhos
            if f["id"] not in vistos and (x := _nota(con, ator, f["id"]))
        ]
        vistos |= {x["id"] for x, _ in seguintes}
        fila = seguintes + fila  # cada trabalho vem com as próprias entregas logo abaixo
    return passos if len(passos) > 1 else []
