"""O que mudou desde a última vez que esta IA esteve aqui, em uma frase e uma vez só (R-516).

Quem lê é a IA: ela conta à pessoa e passa a usar o que é novo. A versão vista por cada IA fica no
histórico, sem tabela própria.
"""

import json
from dataclasses import replace
from pathlib import Path

from prumo import __version__, caderno, db
from prumo.acesso import VIAS_DA_IA, Ator
from prumo.erros import BancoOcupado

VIU = "viu a versão"
# troca junto com o número da versão: `tests/test_primeiro_dia_em_prazos.py` cobra
NOVO = (
    "2.56.0",
    "O sócio pode definir a função da IA como Cadastro automático de clientes ou "
    "Cadastro automático de processos. Sem caso ou executor indicado, a única "
    "especialista habilitada do autor recebe o trabalho para revisão.",
)


def dizer(banco: Path, ator: Ator) -> str:
    """Vazio para quem acabou de chegar, para quem já ouviu e para quem está na tela."""
    if ator.via not in VIAS_DA_IA:
        return ""
    quem = {"eu": ator.pessoa_id, "ia": ator.agente, "viu": VIU}
    desta = "pessoa_id = :eu AND coalesce(agente, '') = :ia"
    with db.leitura(banco) as con:
        x = con.execute(
            f"SELECT depois_json FROM evento WHERE acao = :viu AND {desta} ORDER BY id DESC "
            f"LIMIT 1",
            quem,
        ).fetchone()
        if x and json.loads(x["depois_json"])["versao"] == __version__:
            return ""
        conhecia = (
            x
            or con.execute(
                f"SELECT 1 FROM evento WHERE {desta} AND acao != 'conectou a IA' LIMIT 1", quem
            ).fetchone()
        )
    prumo = replace(ator, via="extensao")
    try:  # quem só lê não espera quem grava: ocupado, fica para a próxima conversa
        with db.transacao(banco, sem_teto=True, espera=0.1) as con:
            caderno.evento(con, prumo, VIU, None, None, {"versao": __version__})
    except BancoOcupado:
        return ""
    return NOVO[1] if conhecia else ""
