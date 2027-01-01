"""Links das views: a IA gera, a pessoa (ou o cliente) abre no navegador do celular.

O link é uma chave de acesso (R-98): aleatório, guardado como hash, com validade, revogável e
preso ao modelo. As ações feitas pelo link valem em nome de quem o gerou, com as permissões
dela, e ficam registradas com a via "link".
"""

import contextlib
import hashlib
import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from prumo import chaves, db, diario
from prumo.acesso import Ator, exigir_decisao
from prumo.caderno import achar, nota_visivel
from prumo.erros import Invalido, NaoEncontrado, SemEspaco, SemPermissao
from prumo.relogio import agora

MODELOS = {
    "agenda": "/v/{token}",
    "caixa": "/v/{token}/caixa",  # também abre a agenda da própria pessoa
    "chegou": "/v/{token}/chegou",  # o mesmo link pessoal da caixa, aberto nesta aba
    "pendencias": "/v/{token}/pendencias",  # idem
    "importacao": "/v/{token}/importar",  # idem; só o sócio abre
    "painel": "/v/{token}/painel",  # o computador: o escritório numa página (R-522)
    "calendario": "/calendario/{token}",  # assinar a agenda no celular
    "envio_documentos": "/enviar/{token}",
    "cliente": "/cliente/{token}",  # a página do cliente: notícias, documentos e dúvidas
    "trabalho": "/trabalho/{token}",  # um prazo ou tarefa: baixar o material e entregar
    "arquivo": "/arquivo/{token}",  # um arquivo só, por pouco tempo
    "convite": "/convite/{token}",  # o primeiro acesso de uma pessoa (nasce em `convites`)
    "diario": "/diario/{token}",  # ler o DJEN por um aparelho do escritório
    "arrumar": "/arrumar/{token}",  # cadastros repetidos: a pessoa decide na tela
    "equipe": "/equipe/{token}",  # sócio convida e tira acesso; não abre com o link pessoal
    "volta": "/volta/{token}",  # "não fui eu", pelo e-mail antigo (nasce em `correio`)
    "fora": "/fora/{token}",  # trabalho da pessoa levado a outra IA (nasce em `fora`)
    "agente": "/agente/{token}",  # uma IA de fora trabalha por aqui (nasce em `agentes`)
}

# o que a pessoa abre para si. "Cancela meus links" corta estes; o calendário e o computador que
# lê o diário parariam em silêncio, e os de cliente estão com outra gente (R-225)
DA_PESSOA = (
    *("caixa", "painel", "agenda", "chegou", "pendencias", "importacao"),
    *("trabalho", "fora", "arquivo", "arrumar", "equipe"),
)
MAX_ENVIOS = 20  # por link: um link vazado não enche a lista de ninguém


COMO_ENVIAR = (
    "A pessoa abre e cola o link do arquivo. Uma IA com acesso à internet envia por POST, em JSON, "
    "no mesmo endereço: `link`; `comprovante` true e `texto` (o que ele diz), se for o protocolo."
)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def quem_recebe(con: sqlite3.Connection, ator: Ator, alvo: str) -> sqlite3.Row:
    nota = achar(con, ator, alvo, ("cliente", "caso"))
    if nota["tipo"] not in ("cliente", "caso"):
        raise Invalido(f"{alvo} não é cliente nem caso.")
    return nota


def gerar(
    banco: Path,
    ator: Ator,
    modelo: str,
    parametros: dict[str, Any] | None = None,
    validade_horas: int = 24,
    max_usos: int | None = None,
    url_publica: str = "",
) -> dict[str, Any]:
    if modelo not in MODELOS:
        raise Invalido(f"Não existe a view '{modelo}'.", f"Views: {', '.join(MODELOS)}.")
    parametros = dict(parametros or {})
    if modelo == "convite":
        raise Invalido("Convite se cria na tela da equipe.", regra="R-121")
    if modelo == "volta":
        raise Invalido("Este link só vai pelo e-mail da pessoa.", regra="R-391")
    if modelo == "agente":
        raise Invalido("Endereço de IA se cria na tela Agentes de IA.", regra="R-227")
    if modelo == "fora" and not parametros.get("itens"):
        raise Invalido("Falta dizer o que vai.", "Use `link_da_tela` fora.", regra="R-423")
    if modelo == "equipe" and ator.papel != "socio":
        raise SemPermissao("Só um sócio cuida da equipe.", "Peça a um sócio.", regra="R-120")
    if modelo == "arrumar" and ator.papel == "agente":
        raise SemPermissao("Quem cuida disto é uma pessoa da equipe.", regra="R-155")
    if modelo in ("equipe", "arrumar", "envio_documentos", "cliente"):
        exigir_decisao(ator)
    if modelo == "diario":
        diario.exigir_papel(ator)
    if modelo in ("envio_documentos", "cliente"):
        if ator.papel not in ("socio", "advogado", "secretaria"):
            raise SemPermissao(
                "Quem manda link ao cliente é um advogado, um sócio ou a secretaria.", regra="R-98"
            )
        alvo = parametros.pop("caso", None) or parametros.pop("cliente", None)
        if not alvo:
            raise Invalido(
                "Este link precisa de um `cliente` ou de um `caso`.",
                "Mande o nome ou o id dele.",
            )
        with db.leitura(banco) as con:
            nota = quem_recebe(con, ator, alvo)
            if modelo == "cliente":
                do_caso = json.loads(nota["campos_json"]).get("cliente")
                parametros = {"cliente": do_caso if nota["tipo"] == "caso" else nota["id"]}
            elif nota["tipo"] == "caso":
                parametros["caso"] = nota["id"]
                parametros["cliente"] = json.loads(nota["campos_json"]).get("cliente")
            else:
                parametros[nota["tipo"]] = nota["id"]
            parametros["titulo"] = nota["titulo"]
        max_usos = max_usos or MAX_ENVIOS
    if modelo == "trabalho":
        with db.leitura(banco) as con:
            nota = nota_visivel(con, ator, parametros.get("trabalho") or "")
        if nota["tipo"] not in ("prazo", "tarefa"):
            raise Invalido("O link de trabalho é de um prazo.")
        max_usos = max_usos or MAX_ENVIOS
    # o do diário pode ficar numa tarefa agendada; vencido, o alerta de diário não lido avisa.
    # o do calendário não vence: pararia em silêncio. A pessoa troca quando quiser (R-145)
    teto = 24 * {"diario": 90, "calendario": 3650, "cliente": 120}.get(modelo, 30)
    # o do cliente cobre alguns meses: cada notícia leva um novo
    fixo = modelo in ("calendario", "cliente")
    validade_horas = teto if fixo else max(1, min(int(validade_horas), teto))
    if modelo == "calendario" and ator.papel == "agente":
        raise SemPermissao("Calendário é de pessoa.", regra="R-145")
    if modelo in ("caixa", "painel") and ator.papel == "agente":
        raise SemPermissao("O painel é de pessoa.", "O seu trabalho está em `onde_estamos`.")
    expira = datetime.now(UTC) + timedelta(hours=validade_horas)
    with db.transacao(banco, sem_teto=True) as con:
        token = _guardar_link(con, ator, modelo, parametros, expira, max_usos)
    caminho = MODELOS[modelo].format(token=token)
    return {
        "modelo": modelo,
        "url": url_publica.rstrip("/") + caminho,
        "caminho": caminho,
        "expira_em": expira.isoformat(timespec="seconds"),
        "prefixo": chaves.comeco(token),
        **({"envio": COMO_ENVIAR} if modelo == "trabalho" else {}),
    }


def _guardar_link(
    con: sqlite3.Connection,
    ator: Ator,
    modelo: str,
    parametros: dict[str, Any],
    expira: datetime,
    max_usos: int | None,
) -> str:
    token = chaves.nova(con)
    con.execute(
        "INSERT INTO link (hash, prefixo, modelo, pessoa_id, escopo, parametros, criado_em, "
        "expira_em, max_usos) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            _hash(token),
            chaves.comeco(token),
            modelo,
            ator.pessoa_id,
            ator.escopo,
            json.dumps(parametros, ensure_ascii=False),
            agora(),
            expira.isoformat(timespec="seconds"),
            max_usos,
        ),
    )
    return token


def caixa_pessoal_em(con: sqlite3.Connection, ator: Ator) -> str:
    if ator.papel == "agente" or ator.escopo != "total":
        raise SemPermissao("A entrada pelo navegador exige um convite pessoal completo.")
    token = _guardar_link(con, ator, "caixa", {}, datetime.now(UTC) + timedelta(hours=24), None)
    return MODELOS["caixa"].format(token=token)


# a entrada fixa: vence sem uso, e de tempos em tempos a pessoa confirma que o aparelho é dela
FIXA_SEM_USO, FIXA_AO_TODO = timedelta(days=30), timedelta(days=90)


def manter(banco: Path, token: str, ator: Ator, url_publica: str = "") -> dict[str, Any]:
    """Um link novo só para este aparelho: o que passou pela conversa vence no dia dele (R-282)."""
    if entrada(banco, token, ator)["fixa"]:
        raise Invalido("Este aparelho já entra direto.")
    horas = int(FIXA_SEM_USO.total_seconds() // 3600)
    return gerar(banco, ator, "caixa", {"fixa": True}, horas, None, url_publica)


def entrada(banco: Path, token: str, ator: Ator) -> dict[str, Any]:
    """Como a pessoa está entrando, e em quantos aparelhos o Prumo fica aberto."""
    with db.leitura(banco) as con:
        este = con.execute(
            "SELECT parametros, expira_em FROM link WHERE hash = ?", (_hash(token),)
        ).fetchone()
        aparelhos = con.execute(
            "SELECT count(*) AS n FROM link WHERE pessoa_id = ? AND modelo = 'caixa' "
            "AND revogado_em IS NULL AND expira_em > ? AND json_extract(parametros, '$.fixa')",
            (ator.pessoa_id, agora()),
        ).fetchone()["n"]
    fixa = bool(este and json.loads(este["parametros"]).get("fixa"))
    return {"fixa": fixa, "ate": este["expira_em"] if este else "", "aparelhos": aparelhos}


def sair(banco: Path, token: str) -> None:
    """Só este aparelho. "Cancelar os meus links" corta todos."""
    with db.transacao(banco) as con:
        con.execute(
            "UPDATE link SET revogado_em = ? WHERE hash = ? AND modelo = 'caixa' "
            "AND revogado_em IS NULL AND json_extract(parametros, '$.fixa')",
            (agora(), _hash(token)),
        )


def abrir(banco: Path, token: str, *modelos: str) -> tuple[Ator, dict[str, Any]]:
    """Confere o link e devolve quem o gerou (como ator, via 'link') e os parâmetros."""
    with db.leitura(banco) as con:
        return abrir_em(con, token, *modelos)


def abrir_em(con: sqlite3.Connection, token: str, *modelos: str) -> tuple[Ator, dict[str, Any]]:
    linha = con.execute(
        "SELECT l.*, p.nome, p.papel, p.ativo FROM link l JOIN pessoa p ON p.id = l.pessoa_id "
        "WHERE l.hash = ?",
        (_hash(token),),
    ).fetchone()
    invalido = NaoEncontrado(
        "Este link não vale mais (expirou, foi revogado ou nunca existiu).",
        "Peça um link novo a quem enviou.",
    )
    if not linha or linha["modelo"] not in modelos or linha["revogado_em"] or not linha["ativo"]:
        raise invalido
    if datetime.fromisoformat(linha["expira_em"]) < datetime.now(UTC):
        raise invalido
    if linha["max_usos"] is not None and linha["usos"] >= linha["max_usos"]:
        raise invalido
    ator = Ator(linha["pessoa_id"], linha["nome"], linha["papel"], linha["escopo"], "link")
    return ator, {**json.loads(linha["parametros"]), "_modelo": linha["modelo"]}


def contar_uso(banco: Path, token: str) -> None:
    with db.transacao(banco) as con:
        con.execute("UPDATE link SET usos = usos + 1 WHERE hash = ?", (_hash(token),))


def renovar(banco: Path, token: str, horas: int = 24 * 90) -> None:
    """O link do computador que lê o diário vale enquanto ele lê: vencer sozinho seria falha
    calada (R-163). Parou de usar por 90 dias, vence."""
    fim = (datetime.now(UTC) + timedelta(hours=horas)).isoformat(timespec="seconds")
    with db.transacao(banco) as con:
        con.execute(
            "UPDATE link SET expira_em = ? WHERE hash = ? AND modelo = 'diario' "
            "AND revogado_em IS NULL",
            (fim, _hash(token)),
        )


def revogar(banco: Path, ator: Ator, prefixo: str) -> int:
    with db.transacao(banco) as con:
        filtro = "" if ator.papel == "socio" else "AND pessoa_id = :eu"
        cur = con.execute(
            f"UPDATE link SET revogado_em = :agora WHERE prefixo = :p AND revogado_em IS NULL "
            f"AND modelo != 'volta' "
            f"{filtro}",
            {"agora": agora(), "p": prefixo, "eu": ator.pessoa_id},
        )
        return cur.rowcount


def cancelar(banco: Path, ator: Ator) -> dict[str, Any]:
    """Corta de uma vez os links de tela da própria pessoa: perdeu o celular, mandou errado."""
    with db.transacao(banco) as con:
        n = con.execute(
            "UPDATE link SET revogado_em = :agora WHERE pessoa_id = :eu AND revogado_em IS NULL "
            "AND expira_em > :agora AND modelo IN (SELECT value FROM json_each(:modelos))",
            {"agora": agora(), "eu": ator.pessoa_id, "modelos": json.dumps(DA_PESSOA)},
        ).rowcount
    dito = {0: "Não havia link valendo.", 1: "1 link cancelado: não abre mais."}
    return {
        "cancelados": n,
        "mensagem": dito.get(n, f"{n} links cancelados: não abrem mais.")
        + " Continuam valendo o do calendário e os mandados a clientes.",
    }


def anotar_abertura(banco: Path, token: str) -> None:
    """Para a semana dizer quantas pessoas abriram o painel; só a contagem aparece (R-226).
    A entrada fixa ganha mais 30 dias, até 90 desde que a pessoa a ligou (R-282)."""
    with (
        contextlib.suppress(sqlite3.Error, SemEspaco),  # abrir a tela importa mais que contar
        db.transacao(banco, sem_teto=True, espera=db.ANOTACAO) as con,
    ):
        x = con.execute(
            "UPDATE link SET aberto_em = ? WHERE hash = ? RETURNING criado_em, parametros",
            (agora(), _hash(token)),
        ).fetchone()
        if x and json.loads(x["parametros"]).get("fixa"):
            fim = min(
                datetime.now(UTC) + FIXA_SEM_USO,
                datetime.fromisoformat(x["criado_em"]) + FIXA_AO_TODO,
            )
            con.execute(
                "UPDATE link SET expira_em = ? WHERE hash = ?",
                (fim.isoformat(timespec="seconds"), _hash(token)),
            )


def expira_em(banco: Path, token: str) -> str:
    with db.leitura(banco) as con:
        linha = con.execute("SELECT expira_em FROM link WHERE hash = ?", (_hash(token),)).fetchone()
    return linha["expira_em"] if linha else agora()
