"""Quem ficou calado: cliente sem notícia e processo parado (R-275)."""

import sqlite3
from datetime import timedelta
from typing import Any

from prumo.acesso import Ator, clausula_visivel
from prumo.relogio import hoje

_FEITA = (  # a tarefa deste fluxo, sobre este alvo: feita conta como notícia; aberta, espera
    "(SELECT max(CASE WHEN json_extract(t.campos_json, '$.situacao') = 'feito' "
    "THEN t.atualizada_em ELSE '9999' END) FROM fluxo_item v JOIN nota t ON t.id = v.nota_id "
    "WHERE v.fluxo_id = :fluxo AND t.arquivada = 0 AND substr(v.chave, 1, length({0})) = {0})"
)


def calados(
    con: sqlite3.Connection, r: dict[str, Any], fluxo_id: str, ator: Ator | None = None
) -> list[dict[str, Any]]:
    """Clientes sem notícia ou processos parados, do mais antigo ao mais novo.

    `ator`: na prévia, só o que a pessoa vê. No dia, o robô olha tudo e a tarefa nasce no caso."""
    clausula, p = clausula_visivel(ator) if ator else ("n.arquivada = 0", {})
    corte = (hoje() - timedelta(days=r["n"])).isoformat()
    if r["sobre"] == "cliente":
        sql = (
            "SELECT k.id, k.titulo, n.id AS caso, n.sigiloso, "
            "json_extract(n.campos_json, '$.responsavel') AS responsavel, "
            "max(n.criada_em, coalesce((SELECT max(json_extract(m.campos_json, "
            "'$.enviada_em')) FROM nota m WHERE m.tipo = 'noticia' AND m.arquivada = 0 AND "
            "json_extract(m.campos_json, '$.cliente') = k.id), ''), "
            f"coalesce({_FEITA.format('k.id')}, '')) AS ultima "
            "FROM nota n JOIN nota k ON k.id = json_extract(n.campos_json, '$.cliente') "
            "WHERE n.tipo = 'caso' AND k.arquivada = 0 "
            f"AND json_extract(n.campos_json, '$.situacao') = 'ativo' AND {clausula} "
            "ORDER BY n.sigiloso, n.rowid DESC"
        )
    else:
        sql = (
            "SELECT n.id, n.titulo || ' · ' || c.titulo AS titulo, c.id AS caso, c.sigiloso, "
            "json_extract(c.campos_json, '$.responsavel') AS responsavel, "
            "max(n.criada_em, coalesce((SELECT max(b.criada_em) FROM nota b WHERE "
            "b.caso_id = c.id AND b.tipo IN ('publicacao', 'prazo', 'documento', 'chegada') "
            "AND coalesce(json_extract(b.campos_json, '$.processo'), n.id) = n.id), ''), "
            "coalesce(json_extract(n.campos_json, '$.conferido_em'), ''), "
            "coalesce((SELECT max(a.data) FROM andamento a WHERE a.processo_id = n.id), ''), "
            f"coalesce({_FEITA.format('n.id')}, '')) AS ultima "
            "FROM nota n JOIN nota c ON c.id = n.caso_id WHERE n.tipo = 'processo' "
            "AND json_extract(n.campos_json, '$.situacao') = 'ativo' "
            "AND json_extract(c.campos_json, '$.situacao') = 'ativo' "
            "AND coalesce(json_extract(n.campos_json, '$.proxima_revisao'), '') < :hoje "
            "AND NOT EXISTS (SELECT 1 FROM nota z WHERE z.tipo = 'prazo' AND z.arquivada = 0 "
            "AND json_extract(z.campos_json, '$.processo') = n.id AND "
            "json_extract(z.campos_json, '$.situacao') NOT IN ('cumprido', 'dispensado', "
            f"'perdido')) AND {clausula}"
        )
    linhas = con.execute(sql, {**p, "fluxo": fluxo_id, "hoje": hoje().isoformat()})
    achados: dict[str, dict[str, Any]] = {}
    for (
        x
    ) in linhas:  # cliente com vários casos é um só: vale a notícia mais nova, no caso mais novo
        a = achados.setdefault(x["id"], {**dict(x), "ultima": ""})
        a["ultima"] = max(a["ultima"], x["ultima"][:10])
    return sorted((x for x in achados.values() if x["ultima"] <= corte), key=lambda x: x["ultima"])
