"""IAs que trabalham sozinhas para o escritório (R-106, R-134 a R-136).

São membros da equipe com o papel `agente`: têm nome, uma pessoa que responde por elas e só veem os
casos das tarefas abertas que receberam. O Prumo não chama a IA: ela é que olha a fila, em horário
próprio. Por isso, IA parada com trabalho na fila vira alerta para quem responde por ela.
"""

import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from prumo import avisos, caderno, pessoas
from prumo.acesso import Ator
from prumo.erros import Invalido
from prumo.ids import novo_id
from prumo.pessoas import normalizar
from prumo.plural import conta
from prumo.relogio import agora, dizer_dia, dizer_passado, local

PARADA = timedelta(hours=24)
CAMPOS = {"id", "nome", "papel", "responsavel", "faz", "triagem"}

GUIA = {
    "nome": "IA do escritório",
    "pode": "Vê só os casos dos trabalhos que recebeu, enquanto estão abertos. Entrega o "
    "trabalho e "
    "uma pessoa confere. Não fala com cliente, não protocola e não encerra prazo.",
    "frases": ["Veja a sua fila no Prumo e faça o que estiver aberto"],
}


# Espera outra acabar (R-303): ainda não é a vez dela.
ESPERA_OUTRA = """EXISTS (SELECT 1 FROM nota a WHERE a.arquivada = 0
    AND a.id = json_extract(n.campos_json, '$.depois_de')
    AND json_extract(a.campos_json, '$.situacao') NOT IN
        ('feito', 'cumprido', 'dispensado', 'perdido'))"""

# O que a IA `n.quem` ainda tem a fazer. A tarefa que ela deixou aguardando por falta de informação
# volta à fila quando alguém responde nela; a que espera conferência, não.
NA_FILA = f"""n.tipo = 'tarefa' AND n.arquivada = 0 AND NOT {ESPERA_OUTRA} AND (
    json_extract(n.campos_json, '$.situacao') IN ('a_fazer', 'fazendo')
    OR (json_extract(n.campos_json, '$.situacao') = 'aguardando'
        AND NOT EXISTS (SELECT 1 FROM nota e WHERE e.tipo = 'documento' AND e.arquivada = 0
            AND json_extract(e.campos_json, '$.trabalho') = n.id
            AND json_extract(e.campos_json, '$.papel') = 'entrega'
            AND json_extract(e.campos_json, '$.situacao') = 'recebido')
        AND (SELECT c.dono_id FROM nota c WHERE c.tipo = 'comentario' AND c.arquivada = 0
            AND json_extract(c.campos_json, '$.sobre') = n.id
            ORDER BY c.criada_em DESC, c.rowid DESC LIMIT 1)
            != json_extract(n.campos_json, '$.quem')))"""


def e_ia(bruto: dict[str, Any]) -> bool:
    return normalizar(str(bruto.get("papel") or "")) in ("ia", "agente", "robo", "ia do escritorio")


def cadastrar(
    con: sqlite3.Connection,
    ator: Ator,
    bruto: dict[str, Any],
    confirmar: bool,
    chegando: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Inclui ou muda uma IA. Quem chama já conferiu que é um sócio.

    `chegando`: nome → papel de quem entra na equipe no mesmo pedido, ainda em ensaio."""
    if sobra := set(bruto) - CAMPOS:
        raise Invalido(
            f"Não conheço: {', '.join(sorted(sobra))}.",
            "Campos de uma IA: nome, papel, responsavel, faz, triagem.",
        )
    nome = " ".join(str(bruto.get("nome") or "").split())[:60]
    atual = con.execute(
        "SELECT p.id, p.nome, i.* FROM pessoa p LEFT JOIN ia i ON i.pessoa_id = p.id "
        "WHERE p.papel = 'agente' AND p.ativo = 1 AND (p.id = ? OR lower(p.nome) = lower(?))",
        (bruto.get("id"), nome),
    ).fetchone()
    nome = nome or (atual["nome"] if atual else "")
    if not nome:
        raise Invalido("Falta o nome da IA.", "Ex.: Analista de recursos.")
    if not atual and any(normalizar(p["nome"]) == normalizar(nome) for p in pessoas.listar(con)):
        raise Invalido(f"Já há uma pessoa chamada {nome}.", "Dê outro nome à IA.")
    quem = bruto.get("responsavel") or (atual["responsavel_id"] if atual else None)
    faz = " ".join(str(bruto.get("faz") or (atual["faz"] if atual else "") or "").split())[:300]
    if not quem:
        raise Invalido(f"Quem responde pela IA {nome}?", "Informe `responsavel`.", regra="R-134")
    if not faz:
        raise Invalido(f"O que a IA {nome} faz?", "Informe `faz`, em uma frase.")
    papel_novo = (chegando or {}).get(normalizar(str(quem)))
    if papel_novo:
        responsavel = Ator("", str(quem), papel_novo)
    else:
        responsavel = avisos.como_ator(con, pessoas.resolver(con, quem, ator.pessoa_id))
    if responsavel.papel in ("agente", "estagiario"):
        raise Invalido(
            f"{responsavel.nome} não pode responder por uma IA.",
            "Escolha um sócio, um advogado, a controladoria ou a secretaria.",
            regra="R-134",
        )
    novo = {
        "responsavel_id": responsavel.pessoa_id,
        "faz": faz,
        "triagem": int(bool(bruto.get("triagem", atual["triagem"] if atual else 0))),
    }
    ja = bool(atual and atual["pessoa_id"])
    mudou = not ja or any(atual[k] != v for k, v in novo.items())
    item = {
        "id": atual["id"] if atual else None,
        "nome": nome,
        "responsavel": responsavel.nome,
        "faz": faz,
        "triagem": bool(novo["triagem"]),
        "situacao": "nova" if not atual else "muda" if mudou else "igual",
    }
    if not confirmar or not mudou:
        return item
    if not atual:
        item["id"] = novo_id("pes")
        con.execute(
            "INSERT INTO pessoa (id, nome, papel, criada_em) VALUES (?, ?, 'agente', ?)",
            (item["id"], nome, agora()),
        )
    con.execute(
        "INSERT INTO ia (pessoa_id, responsavel_id, faz, triagem, criada_em) "
        "VALUES (:id, :responsavel_id, :faz, :triagem, :agora) ON CONFLICT (pessoa_id) DO UPDATE "
        "SET responsavel_id = :responsavel_id, faz = :faz, triagem = :triagem",
        {**novo, "id": item["id"], "agora": agora()},
    )
    caderno.evento(
        con, ator, "cadastrou uma IA", None, None, {"pessoa": item["id"], "nome": nome, **novo}
    )
    return item


def ficha(con: sqlite3.Connection, pessoa_id: str) -> dict[str, Any] | None:
    x = con.execute(
        "SELECT i.*, r.nome AS responsavel FROM ia i JOIN pessoa r ON r.id = i.responsavel_id "
        "WHERE i.pessoa_id = ? AND r.ativo = 1",
        (pessoa_id,),
    ).fetchone()
    return dict(x) if x else None


def listar(con: sqlite3.Connection) -> list[dict[str, Any]]:
    """Cada IA com a fila dela: o que falta fazer e o que espera uma pessoa conferir."""
    sua = "json_extract(n.campos_json, '$.quem') = p.id"
    return [
        dict(x)
        for x in con.execute(
            "SELECT p.id, p.nome, i.faz, i.triagem, i.responsavel_id, r.nome AS responsavel, "
            "(SELECT max(quando) FROM (SELECT ultimo_uso AS quando FROM token "
            "WHERE pessoa_id = p.id UNION ALL SELECT aberto_em FROM link WHERE pessoa_id = p.id "
            "AND modelo = 'agente')) AS uso, "
            f"(SELECT count(*) FROM nota n WHERE {sua} AND {NA_FILA}) AS fila, "
            f"(SELECT min(n.criada_em) FROM nota n WHERE {sua} AND {NA_FILA}) AS desde, "
            f"(SELECT count(*) FROM nota n WHERE {sua} AND n.tipo = 'tarefa' AND n.arquivada = 0 "
            f"AND json_extract(n.campos_json, '$.situacao') != 'feito' AND NOT ({NA_FILA})"
            ") AS com_pessoas, "
            # a que lia ou alimentava outro sistema e já não pode entrar (R-372)
            "coalesce((SELECT json_extract(l.parametros, '$.sistema') IS NOT NULL AND "
            "(l.revogado_em IS NOT NULL OR l.expira_em < :agora) FROM link l "
            "WHERE l.pessoa_id = p.id AND l.modelo = 'agente' "
            "ORDER BY l.criado_em DESC, l.rowid DESC LIMIT 1), 0) AS fechada "
            "FROM pessoa p JOIN ia i ON i.pessoa_id = p.id "
            "JOIN pessoa r ON r.id = i.responsavel_id "
            "WHERE p.ativo = 1 ORDER BY p.nome",
            {"agora": agora()},
        )
    ]


def em_servico(con: sqlite3.Connection) -> list[dict[str, Any]]:
    """As que a equipe vê. A de um sistema já fechado só ocuparia lugar: o cartão dela está em
    “Trazer ou levar dados”. Com trabalho no nome, continua à vista."""
    return [x for x in listar(con) if not x["fechada"] or x["fila"] or x["com_pessoas"]]


def como_vai(x: dict[str, Any]) -> str:
    """Uma linha para quem responde por ela: o que espera a pessoa vem antes do resto."""
    partes = []
    if n := x["com_pessoas"]:
        partes.append(f"{n} esperando você conferir")
    partes.append(f"{conta(x['fila'], 'trabalho')} na fila" if x["fila"] else "nada na fila")
    partes.append(
        f"apareceu {dizer_passado(local(x['uso']))}" if x["uso"] else "ainda não apareceu"
    )
    return " · ".join(partes)


def na_fila(con: sqlite3.Connection, pessoa_id: str, *, item: str | None = None) -> set[str]:
    filtro = "n.id = ? AND " if item is not None else ""
    return {
        x["id"]
        for x in con.execute(
            "SELECT n.id FROM nota n "
            f"WHERE {filtro}json_extract(n.campos_json, '$.quem') = ? AND {NA_FILA}",
            (item, pessoa_id) if item is not None else (pessoa_id,),
        )
    }


def _velho(quando: str | None) -> bool:
    if not quando:
        return True
    d = datetime.fromisoformat(quando)
    return (d if d.tzinfo else d.replace(tzinfo=UTC)) < datetime.fromisoformat(agora()) - PARADA


def sem_contato(agente: dict[str, Any]) -> bool:
    return _velho(agente["uso"]) and _velho(agente["desde"])


def alertas(con: sqlite3.Connection, ator: Ator, todas: bool = False) -> list[str]:
    """IA que não aparece há um dia, com trabalho esperando (R-136)."""
    r = []
    for x in listar(con):
        if not (todas or x["responsavel_id"] == ator.pessoa_id) or not x["fila"]:
            continue
        if not sem_contato(x):
            continue
        visto = f"desde {dizer_dia(local(x['uso'])[:10])}" if x["uso"] else "ainda"
        quantas = "1 trabalho" if x["fila"] == 1 else f"{x['fila']} trabalhos"
        r.append(
            f"A IA {x['nome']} não aparece {visto}, com {quantas} na fila. Ligue-a de novo ou "
            "passe o trabalho a outra pessoa."
        )
    return r


def especialista_cadastro(con: sqlite3.Connection, ator: Ator, assunto: str) -> str | None:
    """Só a especialidade expressa autoriza encaminhar um relato sem vínculo."""
    especialidade = f"cadastro automático de {assunto}s"
    candidatas = [
        x["id"]
        for x in con.execute(
            """SELECT p.id, i.faz FROM pessoa p JOIN ia i ON i.pessoa_id=p.id
            WHERE i.responsavel_id=? AND p.ativo=1 AND p.papel='agente'
            AND EXISTS (SELECT 1 FROM token t WHERE t.pessoa_id=p.id
                AND t.revogado_em IS NULL AND t.escopo='total'
                AND (t.expira_em IS NULL OR t.expira_em > ?))""",
            (ator.pessoa_id, agora()),
        )
        if x["faz"].casefold() == especialidade
    ]
    return candidatas[0] if len(candidatas) == 1 else None
