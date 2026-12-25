"""Documentos: o Pauta anota o endereço; o arquivo fica no Drive do escritório (R-198).

O cliente manda pela pasta que o escritório indicou em `pasta_envio` (do caso ou dele) e avisa por
aqui o que mandou. Cada aviso cria um `documento` (situação "recebido") e uma tarefa de conferência
para o responsável (R-82).
"""

import json
import sqlite3
from pathlib import Path
from typing import Any

from pauta import caderno, db, remessas, views
from pauta.acesso import Ator, clausula_visivel
from pauta.erros import Invalido
from pauta.relogio import hoje


def quem_cuida(con: sqlite3.Connection, ator: Ator, cliente_id: str) -> str | None:
    """Quem responde ao cliente: o responsável por ele ou por um caso ativo dele, se ainda está
    na equipe."""
    clausula, p = clausula_visivel(ator)
    achado = con.execute(
        "SELECT p.id FROM nota n JOIN pessoa p ON p.ativo = 1 "
        "AND p.id = json_extract(n.campos_json, '$.responsavel') "
        f"WHERE {clausula} AND (n.id = :c OR (n.tipo = 'caso' "
        "AND json_extract(n.campos_json, '$.cliente') = :c "
        "AND json_extract(n.campos_json, '$.situacao') = 'ativo')) "
        "ORDER BY n.id != :c, n.atualizada_em DESC LIMIT 1",
        {**p, "c": cliente_id},
    ).fetchone()
    return achado["id"] if achado else None


def onde_mandar(con: sqlite3.Connection, ator: Ator, parametros: dict[str, Any]) -> str | None:
    """A pasta em que o cliente deposita: a do caso; sem ela, a do cliente."""
    cliente = parametros.get("cliente") or parametros.get("lead")
    if caso := parametros.get("caso"):
        c = json.loads(caderno.nota_visivel(con, ator, caso)["campos_json"])
        if c.get("pasta_envio"):
            return c["pasta_envio"]
        cliente = c.get("cliente")
    if not cliente:
        return None
    # quem gerou o link vê o caso; o cadastro do cliente, talvez não (estagiário)
    x = con.execute(
        "SELECT json_extract(campos_json, '$.pasta_envio') AS p FROM nota WHERE id = ?", (cliente,)
    ).fetchone()
    return x["p"] if x else None


def link_de_envio(
    banco: Path, ator: Ator, alvo: str, pedido: str = "", horas: int = 168, url_publica: str = ""
) -> dict[str, Any]:
    """O link que vai ao cliente. Sem pasta de envio, quem gerou fica sabendo e o que fazer."""
    dados = {"caso": alvo, **({"pedido": pedido} if pedido else {})}
    r = views.gerar(banco, ator, "envio_documentos", dados, horas, None, url_publica)
    with db.leitura(banco) as con:
        nota = views.quem_recebe(con, ator, alvo)
        pasta = onde_mandar(con, ator, {nota["tipo"]: nota["id"]})
        email = _por_email(con, nota["id"])
    pediu = f": {pedido}" if pedido else ""
    r["mensagem"] = f"Olá! Precisamos de documentos seus{pediu}. Mande por aqui: {r['url']}"
    if email:
        r["email"] = email
        r["mensagem"] += (
            f"\nSe preferir e-mail, escreva para {email['para']} com {email['codigo']} no assunto."
        )
    if not pasta and not email:
        r["alertas"] = [
            "Ainda não há pasta para ele mandar os arquivos: a página vai pedir que use o WhatsApp "
            "ou o e-mail. Para receber por ela, crie uma pasta no Drive em que só ele possa pôr "
            "arquivos (no OneDrive e no Dropbox, “Solicitar arquivos”) e anote em `pasta_envio` do "
            "caso ou do cliente. O link já enviado passa a mostrar a pasta. Ou receba por e-mail: "
            "um sócio anota `email_documentos` no tipo organizacao, ou na tela Equipe."
        ]
    return r


def _por_email(con: sqlite3.Connection, nota_id: str | None) -> dict[str, str] | None:
    """O código é de um caso. Do cliente, só quando ele tem um só: senão, qual seria?"""
    casos = con.execute(
        "SELECT id FROM nota WHERE tipo = 'caso' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.cliente') = ? "
        "AND json_extract(campos_json, '$.situacao') = 'ativo'",
        (nota_id,),
    ).fetchall()
    return remessas.como_mandar(con, casos[0]["id"] if len(casos) == 1 else nota_id)


def pagina(banco: Path, ator: Ator, parametros: dict[str, Any]) -> dict[str, Any]:
    """O que a página de envio mostra. A pasta é lida na hora: trocou no cadastro, vale já."""
    with db.leitura(banco) as con:
        pasta = onde_mandar(con, ator, parametros)
        alvo = parametros.get("caso") or parametros.get("lead") or parametros.get("cliente")
        email = _por_email(con, alvo)
    return {
        "email": email,
        "titulo": parametros.get("titulo", ""),
        "pedido": parametros.get("pedido"),
        "pasta": pasta,
    }


def receber(
    banco: Path,
    ator: Ator,
    parametros: dict[str, Any],
    enviado_por: str,
    o_que: str,
    link: str = "",
) -> dict[str, Any]:
    """O cliente avisa o que mandou. `ator` é quem gerou o link (via 'link')."""
    remetente = (enviado_por or "").strip()[:120] or "cliente (não informado)"
    o_que, link = o_que.strip()[:2000], link.strip()
    if not o_que:
        raise Invalido("Escreva o que você mandou.", "Ex.: RG e comprovante de residência.")
    cliente_id, caso_id = parametros.get("cliente"), parametros.get("caso")
    lead_id = parametros.get("lead")
    curto = " ".join(o_que.split())
    curto = curto if len(curto) <= 90 else curto[:90].rsplit(" ", 1)[0] + "…"

    with db.transacao(banco) as con:
        responsavel = ator.pessoa_id
        if caso_id:
            caso = caderno.nota_visivel(con, ator, caso_id)
            responsavel = json.loads(caso["campos_json"]).get("responsavel") or responsavel
        elif cliente_id:
            caderno.nota_visivel(con, ator, cliente_id)
            responsavel = quem_cuida(con, ator, cliente_id) or responsavel
        elif lead_id:
            lead = caderno.nota_visivel(con, ator, lead_id)
            responsavel = json.loads(lead["campos_json"]).get("responsavel") or responsavel
        pasta = onde_mandar(con, ator, parametros)
        origem = f"{ator.pessoa_id} via link (enviado por: {remetente})"
        campos = {
            "arquivo": curto,
            "cliente": cliente_id,
            "caso": caso_id,
            "lead": lead_id,
            "link": link or pasta,
            "enviado_por": remetente,
            "mensagem": o_que,
        }
        doc = caderno.registrar_em(con, ator, "documento", campos, origem=origem)
        onde = link or pasta or "por WhatsApp ou e-mail: não há pasta de envio anotada"
        tarefa = caderno.registrar_em(
            con,
            ator,
            "tarefa",
            {
                "o_que": f"Conferir o que {remetente} mandou: “{curto}”",
                "quem": responsavel,
                "ate_quando": hoje().isoformat(),
                "caso": caso_id,
                "cliente": None if caso_id else cliente_id,
            },
            corpo_md=f"Recado: {o_que}\n\nOnde está: {onde}\n\n- {doc['titulo']} (`{doc['id']}`)",
            origem=origem,
        )
        con.execute(
            "INSERT OR IGNORE INTO vinculo (origem_id, destino_id, rotulo, automatico, "
            "criado_por, criado_em) VALUES (?, ?, 'conferir', 0, ?, datetime('now'))",
            (tarefa["id"], doc["id"], ator.pessoa_id),
        )
    return {
        "documento": doc["id"],
        "tarefa": tarefa["id"],
        "mensagem": "O escritório foi avisado. Obrigado!",
    }
