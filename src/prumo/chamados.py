"""O pedido a quem faz o Prumo: o que não funcionou ou faz falta (R-166, R-287).

Fica guardado aqui e só sai com o ok da pessoa, depois de ela ver o texto exato. Nada de cliente,
processo, senha ou link vai junto. Com `PRUMO_MESTRE`, chega a quem hospeda, com o nome de quem
pediu e do escritório, e a resposta volta. Sem ele, vai para o GitHub do projeto, que é público:
aí nem o nome de colega sai. Com `PRUMO_CHAMADOS_TOKEN`, o servidor abre a issue; sem ele, a pessoa
abre um link já preenchido.
"""

import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

import httpx

from prumo import __version__, db, mestre, pessoas
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.catalogo import igual
from prumo.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from prumo.ids import novo_id
from prumo.pessoas import normalizar
from prumo.relogio import agora, hoje

TIPOS = {"erro": "Erro", "ideia": "Ideia", "receita": "Receita"}
MAX_POR_DIA = 10  # do escritório inteiro: uma IA em laço não enche o repositório
MAX_TITULO, MAX_TEXTO = 100, 3_000
MESTRE = "mestre"
ENVIANDO = timedelta(minutes=5)
GITHUB = "https://api.github.com"
NOMES = ("cliente", "contato", "lead", "caso")
SEGREDOS = (
    (re.compile(r"\d{7}-?\d{2}\.?\d{4}\.?\d\.?\d{2}\.?\d{4}"), "número de processo"),
    (re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), "CPF ou telefone"),
    (re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"), "CNPJ"),
    (re.compile(r"[\w.+-]+@[\w-]+\.\w+"), "e-mail"),
    (re.compile(r"\(?\b\d{2}\)?\s?9?\d{4}[-\s]?\d{4}\b"), "telefone"),
    (
        re.compile(
            r"(?i)\b(?:prumo|porta)_[\w.-]{6,}|\bgh[pousr]_\w+|\bgithub_pat_\w+|\bsk-[\w-]{12,}"
        ),
        "senha",
    ),
    (re.compile(r"(?i)https?://\S+"), "link"),
)
# sem parâmetro: ali poderia ir o nome ou o número que se procurou
_SITE_PUBLICO = re.compile(
    r"(?i)https://(?:[\w-]+\.)+(?:jus|gov|leg)\.br(?:/[\w./-]*)?(?![\w/?@:]|\.\w)"
)


def achar_nome(
    con: sqlite3.Connection, ator: Ator, texto: str, escritorio: str | None = None
) -> str | None:
    """Nome de cliente ou parte que a pessoa conhece e deixou passar.

    Com `escritorio`, o texto vai para fora: nome de colega e da casa também não pode."""
    alvo = f" {re.sub(r'[^a-z0-9]+', ' ', normalizar(texto))} "
    clausula, p = clausula_visivel(ator)
    marcas = ", ".join(f"'{t}'" for t in NOMES)
    nomes = [
        x["titulo"]
        for x in con.execute(
            f"SELECT n.titulo FROM nota n WHERE n.tipo IN ({marcas}) AND {clausula}", p
        )
    ]
    if escritorio is not None:
        nomes += [x["nome"] for x in pessoas.listar(con)] + [escritorio]
    for nome in nomes:
        limpo = re.sub(r"[^a-z0-9]+", " ", normalizar(nome or "")).strip()
        # uma palavra só (“Banco”) é comum demais para acusar
        if len(limpo) >= 8 and " " in limpo and f" {limpo} " in alvo:
            return nome
    return None


def _conferir(
    con: sqlite3.Connection, ator: Ator, texto: str, escritorio: str | None, tipo: str = ""
) -> None:
    """`escritorio` vazio: vai a quem hospeda, que já sabe de quem é o pedido."""
    onde = "O pedido fica público" if escritorio is not None else "O pedido sai do escritório"
    for padrao, o_que in SEGREDOS:
        # a receita precisa dizer o endereço público que o script consulta
        olhar = _SITE_PUBLICO.sub("", texto) if (tipo, o_que) == ("receita", "link") else texto
        if achado := padrao.search(olhar):
            raise Invalido(
                f"O texto tem {o_que}: “{achado.group()[:40]}”.",
                f"{onde}. Descreva sem identificar ninguém e tente de novo.",
                regra="R-166",
            )
    if nome := achar_nome(con, ator, texto, escritorio):
        raise Invalido(
            f"O texto cita “{nome}”.",
            f"{onde}. Troque por “um cliente”, “um colega” e tente de novo.",
            regra="R-166",
        )


def _publico(tipo: str, titulo: str, texto: str, papel: str) -> tuple[str, str]:
    """O que sai, letra por letra. O @ perde o efeito: no GitHub chamaria um desconhecido."""
    corpo = f"{texto}\n\n---\nEnviado pelo Prumo {__version__}, por alguém da equipe ({papel})."
    return f"[{TIPOS[tipo]}] {titulo}".replace("@", "(a)"), corpo.replace("@", "(a)")


def _link(repo: str, titulo: str, corpo: str) -> str:
    dados = urlencode({"title": titulo, "body": corpo}, quote_via=quote)
    return f"https://github.com/{repo}/issues/new?{dados}"


def pedir(
    banco: Path, ator: Ator, campos: dict[str, Any], detalhes: str = "", **casa: Any
) -> dict[str, Any]:
    """Como a pessoa fala: uma frase ou um relato. O título sai do começo."""
    o_que = " ".join(str(campos.get("o_que") or "").split())
    dentro = campos.get("detalhes") or campos.get("corpo_md") or ""
    texto = detalhes.strip() or str(dentro).strip()
    if not o_que:
        o_que = " ".join(texto.split())
    titulo = re.split(r"(?<=[.!?])\s", o_que)[0].rstrip(".")
    if len(titulo) > MAX_TITULO:
        titulo = titulo[: MAX_TITULO - 1].rsplit(" ", 1)[0] + "…"
    if o_que.rstrip(".") != titulo and o_que not in " ".join(texto.split()):
        texto = f"{o_que}\n\n{texto}".strip()
    return abrir(banco, ator, campos.get("tipo") or "ideia", titulo, texto or o_que, **casa)


def abrir(
    banco: Path,
    ator: Ator,
    tipo: str,
    titulo: str,
    texto: str,
    *,
    repo: str,
    escritorio: str,
    destino: Path | None = None,
) -> dict[str, Any]:
    """Guarda e mostra o que iria. Não envia nada: por isso, quem só prepara também pode."""
    if ator.papel == "agente":
        raise SemPermissao(
            "Quem pede a quem faz o Prumo é uma pessoa.",
            "Registre uma pendencia para a pessoa que responde por você, com o que faltou.",
            regra="R-166",
        )
    if ator.escopo == "leitura":
        exigir_decisao(ator)
    titulo, texto = " ".join((titulo or "").split()), (texto or "").strip()
    if tipo not in TIPOS:
        raise Invalido(f"`tipo` deve ser um destes: {', '.join(TIPOS)}.")
    if not titulo or not texto:
        raise Invalido(
            "Falta o título ou o texto.",
            "Diga o que a pessoa tentou, o que aconteceu, a mensagem de erro e o que ela esperava.",
        )
    if len(titulo) > MAX_TITULO or len(texto) > MAX_TEXTO:
        raise Invalido(f"O título vai até {MAX_TITULO} letras, e o texto, até {MAX_TEXTO}.")
    with db.transacao(banco) as con:
        _conferir(con, ator, f"{titulo}\n{texto}", None if destino else escritorio, tipo)
        ja = con.execute(
            "SELECT id FROM chamado WHERE titulo = ? AND pessoa_id = ? AND enviado_em IS NULL",
            (titulo, ator.pessoa_id),
        ).fetchone()
        ident = ja["id"] if ja else novo_id("cha")
        con.execute(
            "INSERT INTO chamado (id, pessoa_id, tipo, titulo, texto, criado_em) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET tipo = excluded.tipo, "
            "texto = excluded.texto, criado_em = excluded.criado_em",
            (ident, ator.pessoa_id, tipo, titulo, texto, agora()),
        )
    return {
        "id": ident,
        **como_sai(ator, tipo, titulo, texto, repo=repo, escritorio=escritorio, destino=destino),
    }


def como_sai(
    ator: Ator,
    tipo: str,
    titulo: str,
    texto: str,
    *,
    repo: str,
    escritorio: str,
    destino: Path | None = None,
) -> dict[str, str]:
    """O que a pessoa precisa ler antes de mandar. `repo` vazio: não fica público."""
    if destino:
        assinatura = f"De {ator.nome} ({ator.papel}), {escritorio}, Prumo {__version__}."
        return {
            "titulo": f"[{TIPOS[tipo]}] {titulo}",
            "corpo": f"{texto}\n\n{assinatura}",
            "repo": "",
        }
    titulo, corpo = _publico(tipo, titulo, texto, ator.papel)
    return {"titulo": titulo, "corpo": corpo, "repo": repo}


def responder(
    banco: Path, ator: Ator, ident: str, resposta: str, *, token: str = "", **casa: Any
) -> dict[str, Any]:
    """A pessoa leu o texto: manda ou não manda."""
    dito = igual(resposta).strip(".!")
    if dito in ("enviar", "sim", "ok", "pode_enviar", "manda", "mandar"):
        return {"pedido": enviar(banco, ator, ident, token=token, **casa)}
    if dito in ("nao_enviar", "nao"):
        return desistir(banco, ator, ident)
    raise Invalido(
        "Sobre este pedido, a resposta é `enviar` ou `não enviar`.",
        "Para mudar o texto, registre de novo com o mesmo começo.",
        regra="R-166",
    )


def desistir(banco: Path, ator: Ator, ident: str) -> dict[str, Any]:
    """A pessoa viu o texto e não quer mandar."""
    exigir_decisao(ator)
    with db.transacao(banco) as con:
        cur = con.execute(
            "DELETE FROM chamado WHERE id = ? AND pessoa_id = ? AND enviado_em IS NULL",
            (ident, ator.pessoa_id),
        )
    if not cur.rowcount:
        raise NaoEncontrado("Não achei este rascunho.", "Se já foi enviado, não dá para recolher.")
    return {"id": ident, "mensagem": "Não enviei, e o rascunho saiu da lista."}


def enviar(
    banco: Path,
    ator: Ator,
    ident: str,
    *,
    repo: str,
    token: str,
    escritorio: str,
    destino: Path | None = None,
    transporte: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Com o ok da pessoa. Se o GitHub não aceitar, devolve o link para ela abrir à mão."""
    if ator.papel == "agente":
        raise SemPermissao(
            "Quem envia o pedido é uma pessoa.", "Mostre o texto ao responsável.", regra="R-166"
        )
    exigir_decisao(ator)
    with db.transacao(banco) as con:
        x = con.execute(
            "SELECT * FROM chamado WHERE id = ? AND pessoa_id = ?", (ident, ator.pessoa_id)
        ).fetchone()
        if not x:
            raise NaoEncontrado("Não achei este pedido.", "Escreva de novo, com o que faltou.")
        if x["url"] or (x["destino"] == MESTRE and x["enviado_em"]):
            return {"url": x["url"], "enviado": True}
        recente = datetime.fromisoformat(agora()) - ENVIANDO
        if token and x["enviado_em"] and datetime.fromisoformat(x["enviado_em"]) > recente:
            raise Conflito("Este pedido está sendo enviado.", "Espere cinco minutos e confira.")
        # o cadastro pode ter mudado desde o rascunho
        _conferir(
            con, ator, f"{x['titulo']}\n{x['texto']}", None if destino else escritorio, x["tipo"]
        )
        n = con.execute(
            "SELECT count(*) AS n FROM chamado WHERE enviado_em >= ?", (hoje().isoformat(),)
        ).fetchone()["n"]
        if n >= MAX_POR_DIA:
            raise Invalido(f"Já foram {MAX_POR_DIA} pedidos hoje.", "Este fica guardado: amanhã.")
        # marca antes de sair: dois pedidos ao mesmo tempo não viram duas issues
        con.execute(
            "UPDATE chamado SET enviado_em = ?, destino = ? WHERE id = ?",
            (agora(), MESTRE if destino else "github", ident),
        )
    if destino:
        return _ao_mestre(banco, ator, x, destino, escritorio)
    titulo, corpo = _publico(x["tipo"], x["titulo"], x["texto"], ator.papel)
    url, erro = _criar_issue(repo, token, titulo, corpo, transporte) if token else (None, None)
    with db.transacao(banco) as con:
        con.execute(
            "UPDATE chamado SET url = ?, erro = ?, enviado_em = CASE WHEN ? THEN NULL "
            "ELSE enviado_em END WHERE id = ?",
            (url, erro, erro is not None, ident),
        )
    if url:
        return {"url": url, "enviado": True}
    return {"url": _link(repo, titulo, corpo), "enviado": False, "erro": erro}


def _ao_mestre(
    banco: Path, ator: Ator, x: sqlite3.Row, destino: Path, escritorio: str
) -> dict[str, Any]:
    dados = {
        "chamado": x["id"],
        "pessoa": ator.nome,
        "papel": ator.papel,
        "versao": __version__,
        **{c: x[c] for c in ("tipo", "titulo", "texto")},
    }
    erro = None
    try:
        mestre.receber(destino, banco, escritorio, dados)
    except (sqlite3.Error, OSError) as falha:
        erro = f"não consegui guardar ({type(falha).__name__})"
    with db.transacao(banco) as con:
        con.execute(
            "UPDATE chamado SET erro = ?, enviado_em = CASE WHEN ? THEN NULL ELSE enviado_em END "
            "WHERE id = ?",
            (erro, erro is not None, x["id"]),
        )
    return {"url": None, "enviado": not erro, "erro": erro}


def _criar_issue(
    repo: str, token: str, titulo: str, corpo: str, transporte: httpx.BaseTransport | None
) -> tuple[str | None, str | None]:
    try:
        with httpx.Client(transport=transporte, timeout=15) as http:
            r = http.post(
                f"{GITHUB}/repos/{repo}/issues",
                json={"title": titulo, "body": corpo},
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                },
            )
        if r.status_code == 201:
            return str(r.json()["html_url"]), None
        return None, f"o GitHub respondeu {r.status_code}"
    except (httpx.HTTPError, ValueError, KeyError) as erro:
        return None, f"o GitHub não respondeu ({type(erro).__name__})"


def listar(banco: Path, ator: Ator) -> list[dict[str, Any]]:
    """Os da pessoa; o sócio vê os da casa."""
    with db.leitura(banco) as con:
        return [
            dict(x)
            for x in con.execute(
                "SELECT c.*, p.nome AS quem FROM chamado c JOIN pessoa p ON p.id = c.pessoa_id "
                "WHERE :todos OR c.pessoa_id = :eu ORDER BY c.criado_em DESC LIMIT 20",
                {"todos": ator.papel == "socio", "eu": ator.pessoa_id},
            )
        ]


def respostas(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """O que quem faz o Prumo respondeu e a pessoa ainda não viu."""
    return [
        dict(x)
        for x in con.execute(
            "SELECT * FROM chamado WHERE pessoa_id = ? AND respondido_em IS NOT NULL "
            "AND visto_em IS NULL ORDER BY respondido_em DESC LIMIT 5",
            (ator.pessoa_id,),
        )
    ]


def situacao(x: dict[str, Any]) -> str:
    """No que deu o pedido, em uma frase."""
    if x["andamento"]:
        na = f", na versão {x['na_versao']}" if x["na_versao"] else ""
        porque = f": {x['resposta']}" if x["resposta"] else ""
        dito = {"vou_fazer": "vai ser feito", "nao_vou": "não vai ser feito", "pronto": "pronto"}
        return f"{dito[x['andamento']]}{na}{porque}"
    if x["erro"]:
        return f"NÃO SAIU: {x['erro']}"
    if x["destino"] == MESTRE:
        return "enviado, esperando resposta"
    if x["url"]:
        return f"enviado: {x['url']}"
    return "falta criar no GitHub, pelo link" if x["enviado_em"] else "rascunho, não enviado"
