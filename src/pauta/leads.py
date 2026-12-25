"""Possível cliente que fecha: vira cliente e caso sem perder de onde veio (R-51, R-212, R-213)."""

import json
import re
import sqlite3
from typing import Any

from pauta.acesso import Ator, clausula_visivel
from pauta.pessoas import normalizar

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def emails(texto: str | None) -> list[str]:
    return [e.lower().rstrip(".") for e in EMAIL.findall(texto or "")]


def remetente(texto: str | None) -> str:
    """O endereço de quem mandou. O nome antes dele é livre: "ana@x.com" <golpe@y.com> é golpe."""
    texto = (texto or "").strip()
    if m := re.search(r"<([^<>]*)>\s*$", texto):
        texto = m[1]
    achados = emails(texto)
    return achados[0] if len(achados) == 1 else ""


def telefone(texto: str | None) -> str | None:
    """O telefone que está num contato escrito à mão ("84 99999-0000, ana@x.com")."""
    m = re.search(r"\+?\(?\d[\d\s().-]{7,}\d", EMAIL.sub(" ", texto or ""))
    return " ".join(m[0].split()) if m else None


def origem(con: sqlite3.Connection, ator: Ator, lead_id: str | None) -> dict[str, Any] | None:
    """O possível cliente, se a pessoa pode ver."""
    clausula, p = clausula_visivel(ator)
    x = con.execute(
        f"SELECT n.id, n.titulo, n.campos_json FROM nota n WHERE n.id = :id AND {clausula}",
        {**p, "id": lead_id},
    ).fetchone()
    return {"id": x["id"], "titulo": x["titulo"], **json.loads(x["campos_json"])} if x else None


def herdar(con: sqlite3.Connection, ator: Ator, tipo: str, campos: dict[str, Any]) -> list[str]:
    """Completa o cliente ou o caso com o que já se sabia. O que a pessoa informou vale mais."""
    if tipo == "caso" and not campos.get("lead_origem") and campos.get("cliente"):
        outro = con.execute(
            "SELECT 1 FROM nota WHERE tipo = 'caso' AND arquivada = 0 "
            "AND json_extract(campos_json, '$.cliente') = ?",
            (campos["cliente"],),
        ).fetchone()
        do_cliente = con.execute(
            "SELECT json_extract(campos_json, '$.lead_origem') AS l FROM nota WHERE id = ?",
            (campos["cliente"],),
        ).fetchone()
        # o primeiro caso nasce da mesma conversa; os seguintes, só se alguém disser
        if not outro and do_cliente and do_cliente["l"] and origem(con, ator, do_cliente["l"]):
            campos["lead_origem"] = do_cliente["l"]
    ditos = []
    if tipo == "cliente" and not campos.get("lead_origem"):
        ditos = _pelo_nome(con, ator, campos)
    lead = origem(con, ator, campos.get("lead_origem"))
    if not lead:
        return []
    if tipo == "cliente":
        achado = {
            "email": next(iter(emails(lead.get("contato"))), None),
            "telefone": telefone(lead.get("contato")),
            "responsavel": lead.get("responsavel"),
            "pasta": lead.get("pasta"),
        }
        for campo, valor in achado.items():
            if valor and not campos.get(campo):
                campos[campo] = valor
        return ditos
    # quem acompanhava a conversa segue no caso; no sigiloso, só entra quem for escolhido
    quem = [lead.get("responsavel"), *lead.get("participantes", [])]
    ja = {campos.get("responsavel"), None}
    gente = [p for p in dict.fromkeys(quem) if p not in ja]
    if "participantes" in campos or not gente:
        return []
    if campos.get("sigiloso"):
        return [
            "Caso sigiloso: quem acompanhava o possível cliente não entrou. Inclua quem deve ver "
            "em `participantes`."
        ]
    campos["participantes"] = gente
    return []


def _pelo_nome(con: sqlite3.Connection, ator: Ator, campos: dict[str, Any]) -> list[str]:
    """ "Ele fechou": o nome inteiro é o de uma conversa aberta, e só de uma (R-283)."""
    nome = normalizar(campos.get("nome") or "")
    if len(nome.split()) < 2:
        return []
    clausula, p = clausula_visivel(ator)
    iguais = [
        x
        for x in con.execute(
            f"SELECT n.id, n.titulo FROM nota n WHERE n.tipo = 'lead' AND {clausula} "
            "AND json_extract(n.campos_json, '$.etapa') NOT IN ('virou_cliente', 'perdido')",
            p,
        )
        if normalizar(x["titulo"]) == nome
    ]
    if len(iguais) != 1:
        return []
    campos["lead_origem"] = iguais[0]["id"]
    return [
        f"Já havia uma conversa com {iguais[0]['titulo']} ({iguais[0]['id']}): trouxe o contato de "
        "lá e a dei por fechada. É outra pessoa com o mesmo nome? Tire com `atualizar`, "
        "lead_origem vazio."
    ]


def documentos_soltos(con: sqlite3.Connection, lead_id: str) -> list[str]:
    """Os que vieram antes do fechamento e ainda não são de cliente nenhum."""
    return [
        x["id"]
        for x in con.execute(
            "SELECT id FROM nota WHERE tipo = 'documento' AND arquivada = 0 "
            "AND json_extract(campos_json, '$.lead') = ? "
            "AND json_extract(campos_json, '$.cliente') IS NULL AND caso_id IS NULL",
            (lead_id,),
        )
    ]
