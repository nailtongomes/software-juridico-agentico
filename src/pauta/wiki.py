"""A wiki da IA: como conduzir cada assunto do escritório (R-218 a R-220).

As páginas vêm com o Pauta, em `paginas/*.md`, e mudam com a versão. O que o escritório acrescenta
é nota do tipo `orientacao`, no banco: atualizar o Pauta não a toca. A IA lê uma página por vez,
só quando o assunto aparece.
"""

import json
import re
import sqlite3
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

from pauta import catalogo, db
from pauta.acesso import Ator, clausula_visivel
from pauta.diario_leitor import sem_acento
from pauta.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from pauta.relogio import local

# a ordem em que a IA vê a lista; os passos da montagem (`guia-…`) ficam fora dela
ASSUNTOS = (
    "rotina",
    "painel",
    "publicacoes",
    "trabalho",
    "colegas",
    "clientes",
    "email",
    "drive",
    "comecar",
    "base",
    "agentes",
    "automatizar",
    "receitas",
    "casa",
    "levar",
    "fontes",
    "limites",
    "faltou",
)
GUIA = "guia-"
RECEITA = "receita-"  # problema que se repete, com script sugerido: lista na página `receitas`
QUEM_ESCREVE = ("socio", "controladoria")
_NOME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# quem pede os campos de um tipo costuma estar no meio destes assuntos
DO_TIPO = {
    "publicacao": "publicacoes",
    "prazo": "publicacoes",
    "compromisso": "rotina",
    "tarefa": "trabalho",
    "documento": "trabalho",
    "pedido": "colegas",
    "passagem": "colegas",
    "ausencia": "colegas",
    "lead": "clientes",
    "cliente": "clientes",
    "caso": "clientes",
    "noticia": "clientes",
    "chegada": "email",
    "contrato": "drive",
    "conhecimento": "drive",
    "organizacao": "drive",
    "termo": "casa",
    "orientacao": "casa",
}


@lru_cache
def paginas() -> dict[str, str]:
    """As páginas que vêm com esta versão do Pauta, receitas incluídas."""
    return {
        antes + p.name.removesuffix(".md"): p.read_text(encoding="utf-8").strip()
        for pasta, antes in (("paginas", ""), ("receitas", RECEITA))
        for p in sorted((resources.files("pauta") / pasta).iterdir(), key=lambda p: p.name)
        if p.name.endswith(".md")
    }


def receitas() -> list[str]:
    return [x for x in paginas() if x.startswith(RECEITA)]


def script(nome: str) -> str:
    """O script sugerido numa receita, letra por letra como está na página (R-264)."""
    achado = re.search(r"```python\n(.*?)```", paginas().get(nome, ""), re.DOTALL)
    if not nome.startswith(RECEITA) or not achado:
        raise NaoEncontrado("Não há receita com este nome.", "A lista está em /receitas")
    return achado[1]


def quando(nome: str) -> str:
    """O que a pessoa costuma dizer quando o assunto é este."""
    linha = next((x for x in paginas()[nome].splitlines() if x.startswith("> ")), "")
    return linha.removeprefix("> ")


def arrumar_nome(texto: str) -> str:
    """'Publicações' e 'publicacoes' são o mesmo assunto."""
    return re.sub(r"[\s_-]+", "-", sem_acento(texto).lower().strip()).strip("-")


def da_casa(con: sqlite3.Connection, ator: Ator, assunto: str = "") -> list[dict[str, Any]]:
    """O que o escritório escreveu, de um assunto ou de todos. Sem texto, foi retirada."""
    clausula, p = clausula_visivel(ator)
    linhas = con.execute(
        "SELECT n.id, n.versao, n.atualizada_em, n.campos_json FROM nota n "
        "WHERE n.tipo = 'orientacao' AND n.arquivada = 0 "
        "AND json_extract(n.campos_json, '$.texto') IS NOT NULL "
        "AND (:assunto = '' OR json_extract(n.campos_json, '$.assunto') = :assunto) "
        f"AND {clausula} ORDER BY json_extract(n.campos_json, '$.assunto')",
        {**p, "assunto": assunto},
    ).fetchall()
    return [
        {
            **json.loads(x["campos_json"]),
            "id": x["id"],
            "versao": x["versao"],
            "em": local(x["atualizada_em"])[:10],
        }
        for x in linhas
    ]


def ler(banco: Path, ator: Ator, nome: str | None = None) -> dict[str, Any]:
    """Sem nome, a lista. Com nome: os campos de um tipo ou a página de um assunto."""
    with db.leitura(banco) as con:
        if not nome or not nome.strip():
            return {"lista": True, "casa": da_casa(con, ator)}
        nome = arrumar_nome(nome)
        if nome in catalogo.tipos():
            return {"tipo": nome, "assunto": DO_TIPO.get(nome)}
        casa = da_casa(con, ator, nome)
        if nome not in paginas() and not casa:
            tipo, _ = catalogo.qual(nome)
            if tipo in catalogo.tipos():
                return {"tipo": tipo, "assunto": DO_TIPO.get(tipo)}
            if RECEITA + nome in paginas():
                return ler(banco, ator, RECEITA + nome)
            proprios = [x["assunto"] for x in da_casa(con, ator) if x["assunto"] not in ASSUNTOS]
            raise Invalido(
                f"Não há tipo nem assunto chamado '{nome[:60]}'.",
                f"Tipos disponíveis: {', '.join(catalogo.tipos())}. "
                f"Assuntos: {', '.join((*ASSUNTOS, *proprios))}. "
                "Se nenhum serve, `faltou` diz o que fazer.",
                regra="R-218",
            )
        muda = ator.papel in QUEM_ESCREVE and ator.escopo == "total"
        return {
            "pagina": nome,
            "texto": paginas().get(nome, ""),
            "casa": casa,
            "da_casa": _receitas_da_casa(con, ator) if nome == "receitas" else [],
            "pode_mudar": muda,
        }


# ---------------------------------------------------------------- o que a casa escreve


def conferir(
    con: sqlite3.Connection, ator: Ator, campos: dict[str, Any], antigos: dict[str, Any] | None
) -> None:
    """Quem escreve, o nome do assunto e uma página por assunto (R-219)."""
    if ator.papel not in QUEM_ESCREVE:
        raise SemPermissao(
            "Quem escreve as regras da casa é um sócio ou a controladoria.",
            "Deixe a sugestão em um pedido a um deles.",
            regra="R-219",
        )
    nome = campos["assunto"] = arrumar_nome(campos["assunto"])
    if nome in catalogo.tipos():
        perto = DO_TIPO.get(nome)
        raise Invalido(
            f"'{nome}' é um tipo de nota, não um assunto.",
            f"Use o assunto '{perto}'." if perto else f"Assuntos: {', '.join(ASSUNTOS)}.",
            regra="R-219",
        )
    if not _NOME.fullmatch(nome) or nome.startswith(GUIA):
        raise Invalido(
            "O assunto é um nome curto, só com letras e números.",
            f"Use um destes: {', '.join(ASSUNTOS)}; ou crie um, como 'atendimento-inss'.",
            regra="R-219",
        )
    if antigos is None and not campos.get("texto"):
        raise Invalido("Falta o `texto` da regra.", regra="R-219")
    if antigos and antigos["assunto"] == nome:
        return
    ja = con.execute(
        "SELECT id, versao FROM nota WHERE tipo = 'orientacao' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.assunto') = ?",
        (nome,),
    ).fetchone()
    if ja:
        raise Conflito(
            f"A casa já tem uma página sobre '{nome}'.",
            f"Leia com `tipos` {nome} e junte ao texto dela: `atualizar` {ja['id']}, "
            f"versao {ja['versao']}.",
            regra="R-219",
        )


def assuntos_da_casa(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Só os nomes, para a abertura da conversa."""
    return [x["assunto"] for x in da_casa(con, ator)]


def _receitas_da_casa(con: sqlite3.Connection, ator: Ator) -> list[str]:
    nomes = assuntos_da_casa(con, ator)
    return [x for x in nomes if x.startswith(RECEITA) and x not in paginas()]


def texto(nome: str) -> str:
    return paginas()[nome]
