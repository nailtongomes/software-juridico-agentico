"""Publicações parecidas do próprio escritório e no que deram (R-140).

É precedente da casa, com os exemplos à vista, não previsão: mostra quantas foram, sem porcentagem.
Busca textual e comparação de palavras, sem IA.
"""

import json
import re
import sqlite3
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from pauta import db, fio
from pauta.acesso import Ator, clausula_visivel
from pauta.caderno import nota_visivel
from pauta.diario_leitor import sem_acento
from pauta.erros import Invalido

CANDIDATAS = 80
MAXIMO = 8
MINIMO = 0.25  # parte das palavras em comum: abaixo disso é coincidência
# aparecem em quase toda publicação e não dizem do que se trata
_VAZIAS = """
    processo processos autos numero vara civel federal tribunal justica juizo juiz comarca
    parte partes autor autora requerente requerido requerida reu advogado advogada
    advogados oab para pela pelo como esta este essa esse isso sobre entre desta deste
    nesta neste quando onde seus suas mais pelos pelas intimacao intimado intimada intimar
    intime intimem publique publica publicacao cumpra dias prazo termos conforme presente
    senhor senhora doutor ficam fica sendo data feito direito poder judiciario estado
    diario eletronico
"""
VAZIAS = frozenset(_VAZIAS.split())


def _palavras(texto: str) -> set[str]:
    return {
        p[:9]  # "procedente", "procedentes" e "procedência" contam como a mesma
        for p in re.findall(r"[a-z]{4,}", sem_acento(texto).lower())
        if p not in VAZIAS
    }


def parecidas(banco: Path, ator: Ator, nota_id: str) -> dict[str, Any]:
    with db.leitura(banco) as con:
        nota_visivel(con, ator, nota_id)
        base = fio.raiz(con, ator, nota_id)
        if not base or base["tipo"] != "publicacao":
            raise Invalido(
                "Só comparo publicações, ou o prazo e a tarefa que vieram de uma.", regra="R-140"
            )
        alvo = _palavras(base["campos"]["teor"])
        if len(alvo) < 3:
            return {"titulo": base["titulo"], "itens": [], "resumo": []}
        clausula, p = clausula_visivel(ator)
        consulta = " OR ".join(f'"{x}"*' for x in sorted(alvo)[:60])
        achadas = con.execute(
            "SELECT n.id, n.titulo, n.campos_json, c.titulo AS caso FROM nota_busca b "
            "JOIN nota n ON n.id = b.nota_id LEFT JOIN nota c ON c.id = n.caso_id "
            "WHERE nota_busca MATCH :consulta AND n.tipo = 'publicacao' AND n.id != :id "
            f"AND json_extract(n.campos_json, '$.destino') != 'nova' AND {clausula} "
            "ORDER BY bm25(nota_busca) LIMIT :n",
            {**p, "consulta": consulta, "id": base["id"], "n": CANDIDATAS},
        ).fetchall()
        pontos = []
        for x in achadas:
            c = json.loads(x["campos_json"])
            dela = _palavras(c["teor"])
            nota = len(alvo & dela) / len(alvo | dela)
            if nota >= MINIMO:
                pontos.append((nota, x, c))
        pontos.sort(key=lambda t: (-t[0], t[2]["data"]))
        itens = [_no_que_deu(con, ator, x, c) for _, x, c in pontos[:MAXIMO]]
    contas = Counter(i["virou"] for i in itens)
    return {"titulo": base["titulo"], "itens": itens, "resumo": contas.most_common()}


def _no_que_deu(
    con: sqlite3.Connection, ator: Ator, x: sqlite3.Row, c: dict[str, Any]
) -> dict[str, Any]:
    prazos, pecas, protocolo = [], [], None
    for passo in fio.fio(con, ator, x["id"])[1:]:
        if passo["tipo"] not in ("prazo", "documento"):
            continue
        campos = json.loads(nota_visivel(con, ator, passo["id"])["campos_json"])
        if passo["tipo"] == "prazo":
            prazos.append(campos["descricao"])
        elif campos["situacao"] == "recusado":
            continue
        elif campos.get("papel") == "comprovante":
            protocolo = max(protocolo or "", campos["protocolado_em"])
        elif campos.get("papel") == "entrega":
            pecas.append({"id": passo["id"], "titulo": passo["titulo"]})
    levou = (
        (date.fromisoformat(protocolo) - date.fromisoformat(c["data"])).days if protocolo else None
    )
    return {
        "id": x["id"],
        "data": c["data"],
        "caso": x["caso"],
        "virou": f"prazo de {prazos[0]}" if prazos else fio.DESTINO[c["destino"]],
        "motivo": c.get("motivo"),
        "levou": levou,
        "pecas": pecas[-2:],
        "trecho": " ".join(c["teor"].split())[:140],
    }
