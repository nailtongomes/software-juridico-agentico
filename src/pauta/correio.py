"""Avisos que vão até a pessoa: e-mail para ela e lista estável para a IA dela (R-199 a R-201).

Cada um liga o próprio e-mail e confirma o endereço; nada sai antes disso. O e-mail diz o que fazer
e até quando, e mais nada: sem cliente, sem caso e sem link pessoal, porque passa por fora do Pauta.

Pode ir duas vezes se o servidor cair no meio do envio; perder calado, não: a falha aparece para a
pessoa, para os sócios e em `pauta conferir`, e o envio é tentado de novo.
"""

import hashlib
import re
import secrets
import smtplib
import sqlite3
import ssl
from collections.abc import Callable
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from pauta import avisos, caderno, conexao, contagem, db
from pauta.acesso import Ator
from pauta.config import Config
from pauta.erros import Invalido, NaoEncontrado, SemPermissao
from pauta.relogio import agora, hoje

DAS, ATE = 7, 21  # antes e depois disso, o aviso espera a manhã
URGENTES = ("contestado", "data_do_diario", "perdido", "protocolo_falhou", "protocolo_conferir")
ENDERECO = re.compile(r"[^@\s<>,;\"]+@[^@\s<>,;\"]+\.[^@\s<>,;\".]+")
VALE = timedelta(hours=48)
ENTRE_PEDIDOS = timedelta(minutes=5)
ENTRE_NOVIDADES = timedelta(hours=1)  # em "tudo", o que não é urgente vai junto
LOCAIS = ("localhost", "127.0.0.1")
SEM_SERVIDOR = "o servidor do Pauta está sem e-mail configurado"

Enviar = Callable[[Config, str, str, str], str]


# ---------------------------------------------------------------- o que avisar


def pendencias(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """O que pede a atenção da pessoa agora, só do que ela pode ver. `chave` não muda enquanto o
    assunto for o mesmo: quem consulta sabe o que já tratou."""
    return [*_prazos(con, ator), *_novidades(con, ator)]


def _prazos(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """Vencidos, de hoje e do próximo dia útil: de quem faz, de quem cobre e de quem controla."""
    dia = hoje()
    c = conexao.campo
    achados = conexao.notas(
        con,
        ator,
        f"n.tipo = 'prazo' AND {conexao.PRAZO_ABERTO} AND {c('data_fatal')} <= :ate AND ("
        f"{c('responsavel')} = :eu "
        "OR EXISTS (SELECT 1 FROM nota c WHERE c.id = n.caso_id "
        "AND json_extract(c.campos_json, '$.controlador') = :eu) "
        "OR EXISTS (SELECT 1 FROM nota a WHERE a.tipo = 'ausencia' AND a.arquivada = 0 "
        "AND json_extract(a.campos_json, '$.cobre') = :eu "
        f"AND json_extract(a.campos_json, '$.pessoa') = {c('responsavel')} "
        "AND :dia BETWEEN json_extract(a.campos_json, '$.inicio') "
        "AND json_extract(a.campos_json, '$.fim')))",
        {"ate": _proximo_util(con, dia).isoformat(), "dia": dia.isoformat()},
        c("data_fatal"),
        50,
    )
    r = []
    for n in achados:
        fatal = date.fromisoformat(n["campos"]["data_fatal"])
        br = f"{fatal:%d/%m}"
        if fatal < dia:
            # vencido e sem comprovante: uma vez por dia, até alguém resolver
            fase, frase = f"vencido:{dia}", f"Venceu em {br} e está sem comprovante"
        elif fatal == dia:
            fase, frase = "hoje", f"Vence hoje, {br}"
        else:
            fase, frase = "vespera", f"Vence no próximo dia útil, {br}"
        r.append(_item(con, n, f"prazo:{n['id']}:{fatal}:{fase}", frase, True))
    return r


def _novidades(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    return [
        _item(con, n, f"aviso:{n['aviso']}:{n['quando']}", n["frase"], n["motivo"] in URGENTES)
        for n in avisos.novos(con, ator, 50)
    ]


def _item(
    con: sqlite3.Connection, n: dict[str, Any], chave: str, frase: str, urgente: bool
) -> dict[str, Any]:
    x = con.execute(
        "SELECT n.tipo, n.visibilidade, coalesce(c.sigiloso, 0) AS sigiloso FROM nota n "
        "LEFT JOIN nota c ON c.id = n.caso_id WHERE n.id = ?",
        (n["id"],),
    ).fetchone()
    c = n["campos"]
    # o título de caso e de cliente é nome de gente: não vai no e-mail
    o_que = c.get("descricao") if x["tipo"] == "prazo" else c.get("o_que")
    return {
        "chave": chave,
        "urgente": urgente,
        "frase": frase,
        "id": n["id"],
        "tipo": x["tipo"],
        "titulo": n["titulo"],
        "_fora": "" if x["sigiloso"] or x["visibilidade"] == "privado" else (o_que or ""),
    }


def _proximo_util(con: sqlite3.Connection, dia: date) -> date:
    feriados = contagem.feriados_de(con, None)
    dia += timedelta(days=1)
    while contagem.nao_util(dia, feriados):
        dia += timedelta(days=1)
    return dia


def para_agente(banco: Path, ator: Ator) -> dict[str, Any]:
    """Para a IA da pessoa consultar de tempos em tempos e agir só no que é novo (R-201)."""
    with db.leitura(banco) as con:
        itens = pendencias(con, ator)
    return {
        "agora": agora(),
        "avisos": [{k: v for k, v in x.items() if not k.startswith("_")} for x in itens],
    }


# ---------------------------------------------------------------- ligar, confirmar e desligar


def situacao(banco: Path, ator: Ator) -> dict[str, Any]:
    with db.leitura(banco) as con:
        r = _situacao(con, ator.pessoa_id)
        if not r["ligado"]:  # o endereço do cadastro já vem sugerido
            x = con.execute("SELECT email FROM pessoa WHERE id = ?", (ator.pessoa_id,)).fetchone()
            r["email"] = x["email"] or ""
    return r


def _situacao(con: sqlite3.Connection, pessoa_id: str) -> dict[str, Any]:
    x = con.execute("SELECT * FROM canal WHERE pessoa_id = ?", (pessoa_id,)).fetchone()
    if not x:
        return {"ligado": False}
    return {
        "ligado": True,
        "email": x["email"],
        "quando": x["quando"],
        "confirmado": bool(x["confirmado_em"]),
        "erro": x["erro"],
    }


def configurar(
    banco: Path,
    ator: Ator,
    cfg: Config,
    email: str = "",
    quando: str | None = None,
    enviar: Enviar | None = None,
) -> dict[str, Any]:
    """Liga, muda ou desliga os avisos da própria pessoa. Sem nada: como está."""
    if ator.papel == "agente" or ator.escopo != "total":
        raise SemPermissao("Aviso por e-mail é de uma pessoa da equipe.", regra="R-199")
    email = email.strip()
    if not email and not quando:
        return situacao(banco, ator)
    if quando == "nunca":
        with db.transacao(banco) as con:
            con.execute("DELETE FROM canal WHERE pessoa_id = ?", (ator.pessoa_id,))
            caderno.evento(con, ator, "desligou os avisos por e-mail", None)
        return {"ligado": False, "mensagem": "Desligado. Os avisos continuam na sua lista."}
    if not cfg.email_servidor:
        raise Invalido(
            f"Ainda não dá para avisar por e-mail: {SEM_SERVIDOR}.",
            "Peça a quem cuida do servidor (docs/entrada-no-ar.md, “E-mail”).",
        )
    with db.transacao(banco) as con:
        antes = con.execute("SELECT * FROM canal WHERE pessoa_id = ?", (ator.pessoa_id,)).fetchone()
        if not email:
            cadastro = con.execute("SELECT email FROM pessoa WHERE id = ?", (ator.pessoa_id,))
            email = antes["email"] if antes else (cadastro.fetchone()["email"] or "")
        if not ENDERECO.fullmatch(email) or len(email) > 200:
            raise Invalido("Falta um e-mail válido.", "Ex.: ana@escritorio.adv.br")
        quando = quando or (antes["quando"] if antes else "urgente")
        if antes and antes["email"] == email and antes["confirmado_em"]:
            con.execute("UPDATE canal SET quando = ? WHERE pessoa_id = ?", (quando, ator.pessoa_id))
            caderno.evento(con, ator, "mudou os avisos por e-mail", None, None, {"quando": quando})
            return {**_situacao(con, ator.pessoa_id), "mensagem": "Mudado."}
        if antes and _ha_pouco(antes["pedido_em"]):
            raise Invalido(
                "Acabei de mandar um e-mail de confirmação.",
                "Procure também no spam. Dá para pedir outro em 5 minutos.",
                regra="R-199",
            )
        codigo = secrets.token_urlsafe(24)
        con.execute(
            "INSERT INTO canal (pessoa_id, email, quando, codigo, pedido_em) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT (pessoa_id) DO UPDATE SET email = excluded.email, "
            "quando = excluded.quando, codigo = excluded.codigo, pedido_em = excluded.pedido_em, "
            "confirmado_em = NULL, falhas = 0, erro = NULL, tentar_em = NULL",
            (ator.pessoa_id, email, quando, _hash(codigo), agora()),
        )
        caderno.evento(con, ator, "ligou os avisos por e-mail", None, None, {"quando": quando})
    erro = (enviar or por_smtp)(
        cfg,
        email,
        "Confirme seu e-mail no Pauta",
        f"{ator.nome} pediu para receber aqui os avisos do Pauta, {cfg.escritorio}.\n\n"
        f"Foi você? Abra e confirme:\n{cfg.url_publica.rstrip('/')}/avisos/{codigo}\n\n"
        "O link vale 48 horas. Não foi você? Ignore: nada mais será enviado.",
    )
    if erro:
        with db.transacao(banco) as con:  # nada pela metade: volta ao que era
            _voltar(con, ator.pessoa_id, antes)
        raise Invalido(f"O e-mail de confirmação não saiu: {erro}.", "Confira o endereço.")
    return {
        **situacao(banco, ator),
        "mensagem": f"Mandei um e-mail para {email}. Abra e toque em confirmar; sem isso, nenhum "
        "aviso sai.",
    }


def _voltar(con: sqlite3.Connection, pessoa_id: str, antes: sqlite3.Row | None) -> None:
    con.execute("DELETE FROM canal WHERE pessoa_id = ?", (pessoa_id,))
    if antes:
        con.execute(
            f"INSERT INTO canal ({', '.join(antes.keys())}) VALUES "
            f"({', '.join('?' * len(antes.keys()))})",
            tuple(antes),
        )


def _hash(codigo: str) -> str:
    return hashlib.sha256(codigo.encode()).hexdigest()


def _ha_pouco(quando: str, tempo: timedelta = ENTRE_PEDIDOS) -> bool:
    return datetime.fromisoformat(agora()) - datetime.fromisoformat(quando) < tempo


def _do_codigo(con: sqlite3.Connection, codigo: str) -> sqlite3.Row:
    x = con.execute(
        "SELECT c.*, p.nome FROM canal c JOIN pessoa p ON p.id = c.pessoa_id AND p.ativo = 1 "
        "WHERE c.codigo = ?",
        (_hash(codigo),),
    ).fetchone()
    if not x or not (x["confirmado_em"] or _ha_pouco(x["pedido_em"], VALE)):
        raise NaoEncontrado(
            "Este link não vale mais.", "Peça outro: diga à sua IA “me avise por e-mail”."
        )
    return x


def ver_codigo(banco: Path, codigo: str) -> dict[str, Any]:
    """Só olhar não confirma: antivírus de e-mail abre os links sozinho."""
    with db.leitura(banco) as con:
        x = _do_codigo(con, codigo)
    return {"nome": x["nome"], "email": x["email"], "confirmado": bool(x["confirmado_em"])}


def confirmar(banco: Path, codigo: str) -> dict[str, Any]:
    with db.transacao(banco) as con:
        x = _do_codigo(con, codigo)
        if not x["confirmado_em"]:
            con.execute(
                "UPDATE canal SET confirmado_em = ? WHERE pessoa_id = ?", (agora(), x["pessoa_id"])
            )
    return {"nome": x["nome"], "email": x["email"], "confirmado": True}


# ---------------------------------------------------------------- mandar


def _servidor(cfg: Config) -> tuple[str, int]:
    casa, _, porta = cfg.email_servidor.strip().partition(":")
    if not casa or not (porta or "587").isdigit():
        raise Invalido("PAUTA_EMAIL_SERVIDOR deve ser como smtp.exemplo.com:587.")
    return casa, int(porta or 587)


def _de(cfg: Config) -> str:
    de = cfg.email_de.strip() or cfg.email_usuario.strip()
    if not ENDERECO.fullmatch(de):
        raise Invalido("Falta PAUTA_EMAIL_DE: o endereço que aparece como remetente.")
    return de


def _conectar(cfg: Config) -> smtplib.SMTP:
    """Com senha ou dado do escritório, só com TLS e certificado conferido."""
    casa, porta = _servidor(cfg)
    seguro = ssl.create_default_context()
    if porta == 465:
        s: smtplib.SMTP = smtplib.SMTP_SSL(casa, porta, timeout=20, context=seguro)
    else:
        s = smtplib.SMTP(casa, porta, timeout=20)
    try:
        if porta != 465 and casa not in LOCAIS:
            s.starttls(context=seguro)
        if cfg.email_usuario:
            s.login(cfg.email_usuario, cfg.email_senha)
    except BaseException:
        s.close()
        raise
    return s


def _tentar(fazer: Callable[[], None]) -> str:
    """O erro em português, sem o que o servidor respondeu: pode trazer endereço ou senha."""
    try:
        fazer()
    except Invalido as erro:
        return erro.mensagem
    except smtplib.SMTPAuthenticationError:
        return "o servidor de e-mail recusou o usuário ou a senha"
    except smtplib.SMTPRecipientsRefused:
        return "o servidor de e-mail recusou o destinatário"
    except smtplib.SMTPNotSupportedError:
        return "o servidor de e-mail não aceita conexão segura"
    except ssl.SSLError:
        return "o servidor de e-mail não tem certificado válido"
    except smtplib.SMTPException as erro:
        return f"o servidor de e-mail recusou o envio ({type(erro).__name__})"
    except OSError as erro:
        return f"o servidor de e-mail não respondeu ({type(erro).__name__})"
    return ""


def por_smtp(cfg: Config, para: str, assunto: str, texto: str) -> str:
    """Devolve o erro; vazio: o servidor de e-mail aceitou."""

    def fazer() -> None:
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = _de(cfg), para, assunto
        m["Auto-Submitted"] = "auto-generated"  # férias automáticas não respondem
        m.set_content(texto)
        with _conectar(cfg) as s:
            s.send_message(m)

    return _tentar(fazer)


def testar(cfg: Config) -> str:
    """Conecta e entra, sem mandar nada."""

    def fazer() -> None:
        _de(cfg)
        with _conectar(cfg) as s:
            s.noop()

    return _tentar(fazer)


def escrever(cfg: Config, itens: list[dict[str, Any]]) -> tuple[str, str]:
    urgentes = sum(x["urgente"] for x in itens)
    if urgentes:
        assunto = (
            "Pauta: 1 aviso urgente" if urgentes == 1 else f"Pauta: {urgentes} avisos urgentes"
        )
    else:
        assunto = "Pauta: novidades para você"
    itens = sorted(itens, key=lambda x: not x["urgente"])
    linhas = [f"- {x['frase']}" + (f": {x['_fora']}" if x["_fora"] else "") for x in itens]
    return assunto, "\n".join(
        [
            f"{cfg.escritorio}",
            "",
            *linhas,
            "",
            "Para ver de que caso é e resolver, pergunte à sua IA o que tem para você, ou abra a "
            "sua lista no Pauta.",
            "",
            "Você pediu estes avisos. Para parar, diga à sua IA: “pare os avisos por e-mail”.",
        ]
    )


class Carteiro:
    """Um passo por minuto. Cada aviso vai uma vez; se não sai, tenta de novo e conta a falha."""

    def __init__(
        self,
        banco: Path,
        cfg: Config,
        dizer: Callable[[str], None] = print,
        enviar: Enviar | None = None,
    ) -> None:
        self.banco, self.cfg, self.dizer = banco, cfg, dizer
        self.enviar = enviar or por_smtp

    def passo(self, momento: datetime) -> None:
        if not DAS <= momento.hour < ATE:
            return
        with db.leitura(self.banco) as con:
            canais = con.execute(
                "SELECT c.* FROM canal c JOIN pessoa p ON p.id = c.pessoa_id AND p.ativo = 1 "
                "WHERE c.confirmado_em IS NOT NULL AND coalesce(c.tentar_em, '') <= ?",
                (agora(),),
            ).fetchall()
        for canal in canais:
            try:
                self._entregar(canal)
            except Exception as erro:  # o de uma pessoa não pode calar o das outras
                self._falhou(canal, f"erro no Pauta ({type(erro).__name__})")

    def _entregar(self, canal: sqlite3.Row) -> None:
        eu = canal["pessoa_id"]
        with db.leitura(self.banco) as con:
            ator = avisos.como_ator(con, eu)
            if not ator:
                return
            ja = {
                x["chave"]: x["enviado_em"]
                for x in con.execute("SELECT * FROM aviso_enviado WHERE pessoa_id = ?", (eu,))
            }
            itens = [x for x in pendencias(con, ator) if x["chave"] not in ja]
        if canal["quando"] == "urgente":
            itens = [x for x in itens if x["urgente"]]
        elif not any(x["urgente"] for x in itens) and _ha_pouco(
            max(ja.values(), default="2000-01-01T00:00:00+00:00"), ENTRE_NOVIDADES
        ):
            return
        if not itens:
            return
        if not self.cfg.email_servidor:
            return self._falhou(canal, SEM_SERVIDOR)
        if erro := self.enviar(self.cfg, canal["email"], *escrever(self.cfg, itens)):
            return self._falhou(canal, erro)
        with db.transacao(self.banco) as con:
            con.executemany(
                "INSERT OR REPLACE INTO aviso_enviado VALUES (?, ?, ?)",
                [(eu, x["chave"], agora()) for x in itens],
            )
            con.execute(
                "UPDATE canal SET falhas = 0, erro = NULL, tentar_em = NULL WHERE pessoa_id = ?",
                (eu,),
            )
        self.dizer(f"e-mail: {len(itens)} aviso(s)")

    def _falhou(self, canal: sqlite3.Row, erro: str) -> None:
        espera = timedelta(minutes=min(5 * 2 ** canal["falhas"], 240))
        volta = (datetime.fromisoformat(agora()) + espera).isoformat(timespec="seconds")
        with db.transacao(self.banco) as con:
            con.execute(
                "UPDATE canal SET falhas = falhas + 1, erro = ?, tentar_em = ? WHERE pessoa_id = ?",
                (erro, volta, canal["pessoa_id"]),
            )
        self.dizer(f"e-mail: {erro}")


# ---------------------------------------------------------------- quando não sai (R-200)


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Quem conta com o e-mail precisa saber que ele parou; os sócios, de todos."""
    r = []
    for x in con.execute(
        "SELECT c.*, p.nome FROM canal c JOIN pessoa p ON p.id = c.pessoa_id AND p.ativo = 1"
    ):
        meu = x["pessoa_id"] == ator.pessoa_id
        if x["erro"] and (meu or ator.papel == "socio"):
            de = "Seus avisos" if meu else f"Os avisos de {x['nome']}"
            r.append(f"{de} por e-mail não estão saindo: {x['erro']}. Veja a lista no Pauta.")
        elif meu and not x["confirmado_em"]:
            r.append(
                f"Falta confirmar o e-mail {x['email']}: abra a mensagem do Pauta e toque em "
                "confirmar. Sem isso, nenhum aviso sai."
            )
    return r


def parados(con: sqlite3.Connection) -> tuple[int, int]:
    """(quantos ligaram o e-mail, quantos estão com falha)."""
    x = con.execute("SELECT count(*) AS n, count(erro) AS ruins FROM canal").fetchone()
    return x["n"], x["ruins"]
