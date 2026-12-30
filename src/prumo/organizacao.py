"""O padrão da casa para pastas e nomes de arquivo (R-195 e R-196).

O arquivo mora no Drive de quem trabalha: o Prumo diz como ele deve se chamar, e a IA da pessoa
aponta o que saiu do padrão. Ninguém move nem renomeia nada sem a pessoa pedir.
"""

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from prumo import db
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.relogio import hoje

# o que cada variável vira no exemplo que a equipe lê
EXEMPLO = {
    "data": "2026-03-10",
    "peca": "Contestação",
    "cliente": "João da Silva",
    "caso": "Revisional FIES",
    "processo": "0801234-75.2025.8.20.0001",
    "versao": "v1",
}
_VARIAVEL = re.compile(r"\{([^{}]*)\}")
_PROIBIDOS = re.compile(r'[\\/:*?"<>|]+')


def conferir(
    con: sqlite3.Connection, ator: Ator, campos: dict[str, Any], antigos: dict[str, Any] | None
) -> None:
    if ator.papel != "socio":
        raise SemPermissao(
            "Quem decide o padrão de pastas e nomes é um sócio.",
            "Deixe a sugestão em um comentário sobre ele.",
            regra="R-195",
        )
    tem = [c for c in ("pasta", "arquivo") if campos.get(c)]
    so_isto = campos.get("email_documentos") or campos.get("telas") or antigos is not None
    if len(tem) == 1 or (not tem and not so_isto):
        raise Invalido(
            "Falta dizer o padrão: a pasta e o nome do arquivo andam juntos.",
            "Ex.: `pasta` {cliente}/{caso} e `arquivo` {data} {peca} - {cliente}.",
            regra="R-195",
        )
    for campo in tem:
        for v in _VARIAVEL.findall(campos[campo]):
            if v not in EXEMPLO or (campo == "pasta" and v in ("data", "peca", "versao")):
                aceitas = ("cliente", "caso", "processo") if campo == "pasta" else EXEMPLO
                raise Invalido(
                    f"Não conheço {{{v}}} em `{campo}`.",
                    "Use: " + ", ".join(f"{{{x}}}" for x in aceitas) + ".",
                    regra="R-195",
                )
    if tem and not _VARIAVEL.search(campos["arquivo"]):
        raise Invalido(
            "Assim todo arquivo teria o mesmo nome.", "Ex.: {data} {peca} - {cliente}.", "R-195"
        )
    if antigos is None and (ja := con.execute(_VIVA).fetchone()):
        raise Conflito(
            "A casa já tem um padrão, e ele é um só.",
            f"Para mudar, `atualizar` {ja['id']}.",
            regra="R-195",
        )


_VIVA = "SELECT id FROM nota WHERE tipo = 'organizacao' AND arquivada = 0"


def da_casa(con: sqlite3.Connection, ator: Ator) -> dict[str, Any] | None:
    clausula, p = clausula_visivel(ator)
    x = con.execute(
        "SELECT n.id, n.campos_json, n.corpo_md FROM nota n "
        f"WHERE n.tipo = 'organizacao' AND {clausula}",
        p,
    ).fetchone()
    casa = json.loads(x["campos_json"]) if x else {}
    return {"id": x["id"], "obs": x["corpo_md"], **casa} if casa.get("arquivo") else None


def email_documentos(con: sqlite3.Connection) -> str | None:
    """Onde o escritório recebe documentos de clientes, se um sócio disse (R-216)."""
    x = con.execute(
        "SELECT json_extract(campos_json, '$.email_documentos') AS e FROM nota "
        "WHERE tipo = 'organizacao' AND arquivada = 0"
    ).fetchone()
    return x["e"] if x else None


def telas(con: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """O que um sócio ajustou nas telas de cada perfil (R-526). Igual para quem quer que leia."""
    x = con.execute(
        "SELECT json_extract(campos_json, '$.telas') AS t FROM nota "
        "WHERE tipo = 'organizacao' AND arquivada = 0"
    ).fetchone()
    return json.loads(x["t"]) if x and x["t"] else {}


def cliente_ve(con: sqlite3.Connection, o_que: str) -> bool:
    return o_que not in telas(con).get("cliente", {}).get("tirar", [])


def tem_nome_proprio(con: sqlite3.Connection) -> bool:
    """No servidor de vários, o nome mora no banco de cada um. No próprio, na configuração."""
    return con.execute("SELECT 1 FROM casa").fetchone() is not None


def mudar_nome(banco: Path, ator: Ator, nome: str) -> str:
    """Quem abriu a conta sem dizer o nome do escritório diz depois (R-293)."""
    if ator.papel != "socio":
        raise SemPermissao("Quem muda o nome do escritório é um sócio.", regra="R-293")
    exigir_decisao(ator)
    nome = " ".join(nome.split())[:80]
    if not nome:
        raise Invalido("Falta o nome do escritório.")
    with db.transacao(banco) as con:
        if not con.execute("UPDATE casa SET nome = ?", (nome,)).rowcount:
            raise Conflito(
                "O nome deste escritório fica na configuração do servidor.",
                "Peça a quem cuida dele para mudar PRUMO_ESCRITORIO.",
            )
    return nome


def preencher(modelo: str, valores: dict[str, str | None]) -> str:
    """Troca as variáveis. A que falta sai junto com o traço que a separava."""

    def um(m: re.Match[str]) -> str:
        return _PROIBIDOS.sub(" ", valores.get(m[1]) or "\0").strip()

    pedacos = []
    for parte in modelo.split("/"):
        texto = _VARIAVEL.sub(um, parte)
        texto = re.sub(r"[\s\-–—_.,(\[]*\0[)\]]*", "", texto)
        texto = " ".join(re.sub(r"^[\s\-–—_.,]+", "", texto).split())
        if texto:
            pedacos.append(texto)
    return "/".join(pedacos)


def exemplo(campos: dict[str, Any]) -> str:
    """O padrão como a pessoa vai vê-lo no Drive: o modelo com chaves não diz nada a ela."""
    if not campos.get("arquivo"):
        if not campos.get("email_documentos"):
            return "Telas do escritório"
        return f"Documentos por e-mail: {campos['email_documentos']}"
    pasta, arquivo = (preencher(campos[c], EXEMPLO) for c in ("pasta", "arquivo"))
    dentro = f"/{campos['subpastas'][0]}" if campos.get("subpastas") else ""
    return f"Pastas e nomes: {pasta}{dentro}/{arquivo}"


def para(
    con: sqlite3.Connection,
    ator: Ator,
    linha: sqlite3.Row,
    peca: str,
    cliente_id: str | None = None,
    versao: int = 1,
) -> dict[str, Any] | None:
    """Como se chamam o arquivo e a pasta deste trabalho. Só com nomes que a pessoa pode ver."""
    casa = da_casa(con, ator)
    if not casa:
        return None
    clausula, p = clausula_visivel(ator)

    def titulo(nota_id: str | None) -> sqlite3.Row | None:
        return con.execute(
            f"SELECT n.titulo, n.campos_json FROM nota n WHERE n.id = :id AND {clausula}",
            {**p, "id": nota_id},
        ).fetchone()

    caso = titulo(linha["caso_id"])
    if caso and not cliente_id:
        cliente_id = json.loads(caso["campos_json"]).get("cliente")
    cliente = titulo(cliente_id)
    processo = titulo(json.loads(linha["campos_json"]).get("processo"))
    valores = {
        "data": hoje().isoformat(),
        "peca": peca,
        "versao": f"v{versao}",
        "caso": caso and caso["titulo"],
        "cliente": cliente and cliente["titulo"],
        "processo": processo and processo["titulo"],
    }
    nome = preencher(casa["arquivo"], valores)[:150].strip()
    if versao > 1 and "{versao}" not in casa["arquivo"]:
        nome += f" v{versao}"  # corrigida não pode se chamar como a anterior
    return {
        "arquivo": nome,
        "pasta": preencher(casa["pasta"], valores),
        "subpastas": casa.get("subpastas", []),
        "obs": casa["obs"],
    }
