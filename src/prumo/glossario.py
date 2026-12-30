"""Palavras de outros sistemas e do foro → como o Prumo chama. Ajuda a IA a não perguntar o óbvio.

O que é próprio de um escritório não entra aqui: vira nota do tipo `termo` (R-124).
"""

import json
import sqlite3
from typing import Any

COMUNS = (
    ("push, andamento, movimentação", "o que o tribunal registrou; vira publicacao só se intima"),
    ("intimação, expediente, comunicação do DJEN, recorte", "publicacao"),
    ("disponibilização", "publicacao.disponibilizada_em; a publicação é o dia útil seguinte"),
    ("pasta, dossiê, ação, demanda", "caso (o processo no tribunal fica dentro dele)"),
    ("CNJ, NPU, número único", "processo.numero"),
    ("fatal, vencimento, data limite", "prazo.data_fatal"),
    ("data de segurança, deixar pronto até", "prazo.data_interna"),
    ("providência, atividade, pendência, to-do, workflow, tarefa", "prazo interno"),
    ("pauta de audiências, perícia, reunião", "compromisso"),
    ("cliente em prospecção, consulta", "prazo interno: retornar, com o contato"),
    ("parte contrária, testemunha, perito, correspondente", "contato, com o `papel`"),
    ("baixar, dar baixa, cumprir prazo", "entregar o comprovante; é ele que encerra"),
    ("substabelecer, redistribuir", "passar"),
    ("GED, procuração, peça, anexo", "documento com o `link` do Drive"),
    ("honorários, contrato com o cliente, proposta aceita", "documento, com o `link` do Drive"),
    ("tese, modelo, banco de petições, minutário", "conhecimento, com `link`"),
)
MAX_TERMOS = 15  # vão na abertura da conversa de todos: cada um custa


def do_escritorio(con: sqlite3.Connection) -> list[dict[str, Any]]:
    """Os termos da casa. São da equipe inteira, por isso só os visíveis a todos."""
    return [
        json.loads(x["campos_json"])
        for x in con.execute(
            "SELECT campos_json FROM nota WHERE tipo = 'termo' AND arquivada = 0 "
            "AND visibilidade = 'escritorio' AND caso_id IS NULL "
            "AND json_extract(campos_json, '$.lista') IS NULL "
            "ORDER BY atualizada_em DESC, id LIMIT ?",
            (MAX_TERMOS,),
        )
    ]


def dizer(termos: list[dict[str, Any]]) -> list[str]:
    return [
        f"“{t['termo'][:60]}”: {t['significa'][:160]}"
        + (f" → {t['no_prumo'][:80]}" if t.get("no_prumo") else "")
        for t in termos
    ]
