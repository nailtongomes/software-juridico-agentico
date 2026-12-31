"""Ensaio local de migração. Só altera a cópia em memória. R-548."""

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from prumo import db, pessoas
from prumo.acesso import Ator, clausula_visivel
from prumo.relogio import hoje

# Partir de cada assunto e seguir referências estruturadas no sentido inverso.
# UNION encerra ciclos. Nunca subir pelo cliente, que pode ter assuntos distintos.
_RECONSTRUIR = """
WITH RECURSIVE caminho(id, assunto) AS (
    SELECT id,id FROM nota WHERE tipo='caso'
    UNION
    SELECT v.origem_id,c.assunto FROM caminho c JOIN vinculo v ON v.destino_id=c.id
    JOIN nota n ON n.id=v.origem_id
    WHERE v.automatico=1 AND v.rotulo IN ('caso','processo','origem','publicacao')
      AND n.tipo IN ('processo','publicacao','prazo','tarefa')
)
SELECT n.id,n.caso_id,MIN(c.assunto) AS previsto,COUNT(c.assunto) AS quantidade
FROM nota n LEFT JOIN caminho c ON n.id=c.id
WHERE n.tipo IN ('processo','publicacao','prazo','tarefa')
GROUP BY n.id
"""


def _visiveis(con, ator, dia):
    regra, params = clausula_visivel(ator, dia=dia)
    return {r[0] for r in con.execute(f"SELECT n.id FROM nota n WHERE {regra}", params)}


def comparar(banco: Path, dia: date | None = None) -> dict[str, int]:
    """Compara todas as notas ativas por perfil, sem imprimir dados do escritório."""
    dia = dia or hoje()
    with closing(sqlite3.connect(":memory:")) as con:
        with closing(sqlite3.connect(banco.resolve().as_uri() + "?mode=ro", uri=True)) as origem:
            origem.backup(con)
        con.row_factory = sqlite3.Row
        equipe = [Ator(p["id"], p["nome"], p["papel"]) for p in pessoas.listar(con)]
        # A origem pode ser uma cópia anterior à 42. Atualizar só a cópia em memória.
        versao = con.execute("PRAGMA user_version").fetchone()[0]
        if versao < 42:
            for numero, sql in db._migracoes():
                if versao < numero <= 42:
                    db._aplicar(con, numero, sql)
        con.execute("""CREATE TEMP VIEW politica_acesso AS
            SELECT id,sigiloso,json_extract(campos_json,'$.responsavel') AS responsavel,
                json_extract(campos_json,'$.controlador') AS controlador
            FROM nota WHERE tipo='caso'""")
        antes = [_visiveis(con, a, dia) for a in equipe]
        divergentes = con.execute("""SELECT count(*) FROM temp.politica_acesso t
            FULL JOIN main.politica_acesso p ON p.id=t.id
            WHERE t.id IS NULL OR p.id IS NULL OR p.sigiloso IS NOT t.sigiloso
            OR p.responsavel IS NOT t.responsavel
            OR p.controlador IS NOT t.controlador""").fetchone()[0]
        con.execute("DROP VIEW temp.politica_acesso")
        alterados = sum(len(_visiveis(con, a, dia) ^ v) for a, v in zip(equipe, antes, strict=True))
        linhas = con.execute(_RECONSTRUIR).fetchall()
        conflitos = sum(r["quantidade"] > 1 for r in linhas)
        mudancas = [
            (r["previsto"], r["id"])
            for r in linhas
            if r["quantidade"] <= 1 and r["previsto"] != r["caso_id"]
        ]
        con.executemany("UPDATE nota SET caso_id=? WHERE id=?", mudancas)
        ganhos = perdas = 0
        for ator, atual in zip(equipe, antes, strict=True):
            previsto = _visiveis(con, ator, dia)
            ganhos += len(previsto - atual)
            perdas += len(atual - previsto)
        return dict(
            perfis=len(equipe),
            registros=len(linhas),
            politicas_distintas=divergentes,
            leituras_distintas=alterados,
            ambiguos=conflitos,
            vinculos_distintos=len(mudancas),
            acessos_novos=ganhos,
            acessos_perdidos=perdas,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("banco", type=Path)
    resultado = comparar(parser.parse_args().banco)
    print(json.dumps(resultado))
    raise SystemExit(int(any(v for k, v in resultado.items() if k not in ("perfis", "registros"))))
