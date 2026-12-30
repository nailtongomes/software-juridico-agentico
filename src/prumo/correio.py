"""E-mails que vão até a pessoa: avisos, alarme de fim de dia e resumo da manhã (R-199 a R-211).

Cada um liga o próprio e-mail e confirma o endereço; nada sai antes disso. O e-mail diz o que fazer
e até quando, e mais nada: sem cliente e sem caso, porque passa por fora do Prumo. Só o resumo da
manhã, que a pessoa pede à parte, leva um link que abre a lista dela por 24 horas.

Pode ir duas vezes se o servidor cair no meio do envio; perder calado, não: a falha aparece para a
pessoa, para os sócios e em `prumo conferir`, e o envio é tentado de novo.
"""

import hashlib
import json
import re
import smtplib
import sqlite3
import ssl
from collections.abc import Callable
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from prumo import (
    avisos,
    caderno,
    chaves,
    conexao,
    contagem,
    convites,
    db,
    diario,
    espera,
    esteira,
    novidades,
    pessoas,
    recados,
    views,
)
from prumo.acesso import Ator, exigir_decisao
from prumo.config import Config
from prumo.erros import Invalido, NaoEncontrado, SemPermissao
from prumo.relogio import DIAS, agora, dizer_dia, hoje

DAS, ATE = 7, 21  # antes e depois disso, o aviso espera a manhã
# um colega espera: vai mesmo a quem só quer o urgente, sem chamar de urgente
DIRETOS = (
    *("pedido", "pedido_atendido", "pedido_devolvido", "pedido_recusado"),
    *("pendencia", "pendencia_decidida"),
)
ENDERECO = re.compile(r"[^@\s<>,;\"]+@[^@\s<>,;\"]+\.[^@\s<>,;\".]+")
NO_EMAIL = 8  # itens do boletim
VALE = timedelta(hours=48)
ENTRE_PEDIDOS = timedelta(minutes=5)
ESPERA_MAXIMA = 30  # minutos entre tentativas: o alarme das 17h não pode esperar a noite
ENTRE_NOVIDADES = timedelta(hours=1)  # em "tudo", o que não é urgente vai junto
LOCAIS = ("localhost", "127.0.0.1")
PARAR = "Você pediu estes avisos. Para parar, diga à sua IA: “pare os avisos por e-mail”."
RECUSOU_DESTINO = "o servidor de e-mail recusou o destinatário"
SEM_SERVIDOR = "o servidor do Prumo está sem e-mail configurado"

Enviar = Callable[[Config, str, str, str], str]
HORA = re.compile(r"([01]?\d|2[0-3])[:h]([0-5]\d)")


def ler_hora(texto: str, de: int, ate: int) -> str:
    """'8:30' ou '8h30' → '08:30'. Vazio: não é hora, ou fica fora do que o Prumo manda."""
    m = HORA.fullmatch(texto.strip())
    return f"{int(m[1]):02d}:{m[2]}" if m and de <= int(m[1]) < ate else ""


def ler_alarme(texto: str) -> str | None:
    if texto.strip().lower() in ("", "nenhum"):
        return None
    hora = ler_hora(texto, DAS, ATE)
    if not hora:
        raise Invalido(f"PRUMO_ALARME deve ser uma hora entre {DAS:02d}:00 e {ATE - 1}:59.")
    return hora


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
        return {"ligado": False, "resumo": None}
    return {
        "ligado": True,
        "email": x["email"],
        "quando": x["quando"],
        "resumo": x["resumo"],
        "confirmado": bool(x["confirmado_em"]),
        "erro": x["erro"],
    }


def configurar(
    banco: Path,
    ator: Ator,
    cfg: Config,
    email: str = "",
    quando: str | None = None,
    resumo: str = "",
    enviar: Enviar | None = None,
) -> dict[str, Any]:
    """Liga, muda ou desliga os avisos da própria pessoa. Sem nada: como está.

    `resumo`: a hora do resumo da manhã, "segunda 08:00" para vir só na segunda, ou "nunca"."""
    if ator.papel == "agente":
        raise SemPermissao("Aviso por e-mail é de uma pessoa da equipe.", regra="R-199")
    exigir_decisao(ator)
    email, resumo = email.strip(), resumo.strip().lower()
    if not email and not quando and not resumo:
        return situacao(banco, ator)
    hora = _ler_resumo(resumo)
    if resumo not in ("", "nunca") and not hora:
        raise Invalido(
            "A hora do resumo vai de 05:00 a 19:59, todo dia útil ou só na segunda.",
            "Ex.: 08:30, segunda 08:00 ou nunca.",
        )
    if quando == "nunca":
        with db.transacao(banco) as con:
            con.execute("DELETE FROM canal WHERE pessoa_id = ?", (ator.pessoa_id,))
            caderno.evento(con, ator, "desligou os avisos por e-mail", None)
        return {
            "ligado": False,
            "mensagem": "Desligado, inclusive o alarme de prazo no fim do dia. Os avisos continuam "
            "na sua lista.",
        }
    if not cfg.email_servidor:
        return {  # não é erro de quem pediu, e insistir não adianta (R-445)
            "ligado": False,
            "mensagem": f"Não liguei: {SEM_SERVIDOR}. Diga isso à pessoa e não tente de novo. A "
            "lista do dia continua aqui e na tela. Quem cuida do servidor resolve pelo guia "
            "docs/entrada-no-ar.md, “E-mail”.",
        }
    with db.transacao(banco) as con:
        antes = con.execute("SELECT * FROM canal WHERE pessoa_id = ?", (ator.pessoa_id,)).fetchone()
        if not email:
            cadastro = con.execute("SELECT email FROM pessoa WHERE id = ?", (ator.pessoa_id,))
            email = antes["email"] if antes else (cadastro.fetchone()["email"] or "")
        if not ENDERECO.fullmatch(email) or len(email) > 200:
            raise Invalido("Falta um e-mail válido.", "Ex.: ana@escritorio.adv.br")
        quando = quando or (antes["quando"] if antes else "urgente")
        novo = {"quando": quando, "resumo": hora or (antes["resumo"] if antes else None)}
        if resumo == "nunca":
            novo["resumo"] = None
        avisa = f" {_do_resumo(novo['resumo'])}" if hora else ""
        if (
            antes
            and antes["email"] == email
            and (antes["confirmado_em"] or _ha_pouco(antes["pedido_em"]))
        ):
            con.execute(
                "UPDATE canal SET quando = ?, resumo = ? WHERE pessoa_id = ?",
                (novo["quando"], novo["resumo"], ator.pessoa_id),
            )
            caderno.evento(con, ator, "mudou os avisos por e-mail", None, None, novo)
            falta = "" if antes["confirmado_em"] else f" Falta confirmar o e-mail {email}."
            return {
                **_situacao(con, ator.pessoa_id),
                "mensagem": f"Mudado.{avisa}{falta}",
            }
        if antes and _ha_pouco(antes["pedido_em"]):
            raise Invalido(
                "Acabei de mandar um e-mail de confirmação.",
                "Procure também no spam. Dá para pedir outro em 5 minutos.",
                regra="R-199",
            )
        codigo = chaves.nova(con)
        dela = convites.entrou_por(con, ator.pessoa_id, email.lower())
        con.execute(
            "INSERT INTO canal (pessoa_id, email, quando, resumo, codigo, pedido_em) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (pessoa_id) DO UPDATE SET "
            "email = excluded.email, quando = excluded.quando, resumo = excluded.resumo, "
            "codigo = excluded.codigo, pedido_em = excluded.pedido_em, "
            "confirmado_em = NULL, falhas = 0, erro = NULL, tentar_em = NULL",
            (ator.pessoa_id, email, quando, novo["resumo"], _hash(codigo), agora()),
        )
        caderno.evento(con, ator, "ligou os avisos por e-mail", None, None, novo)
        if antes and antes["confirmado_em"] and antes["email"] != email:
            recados.avisar(
                con,
                ator,
                ator.pessoa_id,
                "Os seus avisos do Prumo passaram a ir para outro e-mail. Foi você? Então está "
                "tudo certo.",
                para_email=antes["email"],
                volta=json.dumps({"avisos": antes["email"]}),
                volta_ate=espera.ate(con),
                so_email=True,
                a_mim=True,
            )
        if dela:  # o convite já provou que o endereço é da pessoa (R-256)
            con.execute(
                "UPDATE canal SET confirmado_em = ? WHERE pessoa_id = ?", (agora(), ator.pessoa_id)
            )
            return {
                **_situacao(con, ator.pessoa_id),
                "mensagem": f"Ligado em {email}, o e-mail do seu convite.{avisa}",
            }
    erro = (enviar or por_smtp)(
        cfg,
        email,
        "Confirme seu e-mail no Prumo",
        f"{ator.nome} pediu para receber aqui os avisos do Prumo, {cfg.escritorio}.\n\n"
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
        f"aviso sai.{avisa}",
    }


SEGUNDA = "segunda "


def _ler_resumo(dito: str) -> str:
    """'8h30' → '08:30'; 'segunda cedo' → 'segunda 08:00'. Vazio: não entendi (R-406)."""
    so_segunda = re.match(r"(?:toda |só |so )*segundas?(?:-feira)?\b[ ,]*(?:às |as |cedo)?", dito)
    if not so_segunda:
        return ler_hora(dito, 5, 20)
    resto = dito[so_segunda.end() :].strip()
    hora = ler_hora(resto, 5, 20) if resto else "08:00"
    return SEGUNDA + hora if hora else ""


def _do_resumo(hora: str) -> str:
    dias = (
        "toda segunda, com quem está com o quê na equipe" if SEGUNDA in hora else "nos dias úteis"
    )
    hora = hora.removeprefix(SEGUNDA)
    return (
        f"O resumo sai às {hora}, {dias}; se já passou da hora, o de hoje sai logo. Ele "
        "leva um link que abre a sua lista por 24 horas: não encaminhe esse e-mail."
    )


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
        raise Invalido("PRUMO_EMAIL_SERVIDOR deve ser como smtp.exemplo.com:587.")
    return casa, int(porta or 587)


def _de(cfg: Config) -> str:
    de = cfg.email_de.strip() or cfg.email_usuario.strip()
    if not ENDERECO.fullmatch(de):
        raise Invalido("Falta PRUMO_EMAIL_DE: o endereço que aparece como remetente.")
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
        return RECUSOU_DESTINO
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
    if para.endswith(diario.DEMO):  # num laboratório em produção, iria a um estranho (R-350)
        return "o endereço é inventado, da demonstração"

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
    alarmes = sum(x["chave"].endswith(":alarme") for x in itens)
    urgentes = sum(x["urgente"] for x in itens)
    if alarmes:
        assunto = (
            "Prumo: um prazo vence HOJE e está sem comprovante"
            if alarmes == 1
            else f"Prumo: {alarmes} prazos vencem HOJE e estão sem comprovante"
        )
    elif urgentes:
        assunto = (
            "Prumo: 1 aviso urgente" if urgentes == 1 else f"Prumo: {urgentes} avisos urgentes"
        )
    else:
        assunto = "Prumo: novidades para você"
    itens = sorted(itens, key=lambda x: (not x["chave"].endswith(":alarme"), not x["urgente"]))
    linhas = [
        f"- {x.get('_carta') or x['frase']}" + (f": {x['_fora']}" if x["_fora"] else "")
        for x in itens
    ]
    if alarmes:
        linhas += ["", "Já protocolou? Entregue o comprovante no Prumo e este alarme não volta."]
    return assunto, "\n".join(
        [
            f"{cfg.escritorio}",
            "",
            *linhas,
            "",
            "Para ver de que caso é e resolver, pergunte à sua IA o que tem para você, ou abra a "
            "sua lista no Prumo.",
            "",
            PARAR,
        ]
    )


def escrever_resumo(
    con: sqlite3.Connection, cfg: Config, d: dict[str, Any], link: str
) -> tuple[str, str]:
    """O dia da pessoa, a partir da mesma lista que ela vê no Prumo (R-211)."""

    def linha(x: dict[str, Any], quando: str) -> str:
        return f"- {quando}: {novidades.dizivel(con, x['id']) or 'reservado, veja na lista'}"

    limite = (hoje() + timedelta(days=7)).isoformat()
    partes: list[str] = []

    def secao(titulo: str, linhas: list[str]) -> None:
        if linhas:
            partes.extend([titulo, *linhas, ""])

    lista = d["dia"]
    secao(  # quem só lê o e-mail também precisa saber (R-456, R-457)
        "ATENÇÃO",
        [
            f"- {a}"
            for a in (
                *esteira.alarme(d["chegou"], d["a_validar"], fora=True),
                *(x for x in esteira.alertas(con) if x in d["alertas"]),
            )
        ],
    )
    secao(  # os mesmos três blocos da conversa e da tela (R-439)
        "VENCE, até daqui a 7 dias",
        [
            linha(x, f"possível fatal {x['quando']}")
            + (f" (trabalhar nele: {dizer_dia(x['interna'])})" if x["interna"] != x["data"] else "")
            for x in d["meus_prazos"]
            if min(x["data"], x["interna"]) <= limite
        ]
        + [linha(x, x["quando"]) for x in d["minhas_tarefas"]]
        # o nome do compromisso costuma ser o do cliente: aqui vai só a hora
        + ([f"- agenda de hoje: {', '.join(x['hora'] for x in d['hoje'])}"] if d["hoje"] else []),
    )
    contas = {"chegou e falta destino": len(d["chegou"]), "para conferir": len(d["para_conferir"])}
    contas["outros assuntos"] = sum(
        f["tipo"] not in ("chegou", "conferir", "pedido", "tarefa") for f in lista["espera"]
    )
    secao(
        "ESPERA VOCÊ",
        [linha(x, f"pedido de {x['de'].split()[0]}, {x['quando']}") for x in d["pedidos_para_mim"]]
        + [f"- {frase}: {n}" for frase, n in contas.items() if n],
    )
    secao(
        "A EQUIPE, nos próximos 7 dias",
        [
            f"- {x['nome']}: {x['semana']} (processuais {x['prazos']}, internos {x['tarefas']}, "
            f"compromissos {x['compromissos']})"
            + "".join(f". {y}" for y in (x["fora"], x["aviso"]) if y)
            for x in d["semana_da_equipe"]
        ],
    )
    secao(*_do_boletim(con, d["boletim"]))
    if not partes:
        partes = ["Nada com o seu nome por agora.", ""]
    dia = hoje()
    return f"Prumo: seu dia, {DIAS[dia.weekday()]}, {dia:%d/%m}", "\n".join(
        [
            f"{cfg.escritorio}",
            "",
            *partes,
            "Abra a lista completa e resolva por ela:",
            link,
            "",
            "O link é só seu e vale 24 horas: quem o tiver entra na sua lista. Não encaminhe este "
            "e-mail.",
            "",
            "Para mudar a hora ou parar, diga à sua IA: “pare o resumo da manhã”.",
        ]
    )


def _do_boletim(con: sqlite3.Connection, b: dict[str, Any] | None) -> tuple[str, list[str]]:
    """O que entrou e saiu ontem. Só o que se pode dizer por e-mail: sem caso e sem cliente."""
    if not b:
        return "", []
    meus = [i for i in (b["eu"]["itens"] if b["eu"] else []) if i["de_outro"]]
    linhas = []
    for i in meus[:NO_EMAIL]:
        # o nome do compromisso costuma ser o do cliente
        dito = novidades.dizivel(con, i["id"]) if i["id"] and i["tipo"] != "compromisso" else ""
        nome = i["o_que"].split(":")[0]
        linhas.append(
            f"- {i['movimento']}: {nome}{f': {dito}' if dito else ', veja na lista'} "
            f"(registrou: {i['por']})"
        )
    if len(meus) > NO_EMAIL:
        linhas.append(f"- e mais {len(meus) - NO_EMAIL} no seu nome")
    ditos = [("você", b["meu"])] if b["meu"] else []
    ditos += [(p["nome"], p["dito"]) for p in b["equipe"]]
    linhas += [f"- {nome}: {dito}" for nome, dito in ditos]
    return f"BOLETIM DE {b['titulo'].upper()}: o que entrou e o que saiu", linhas


def escrever_carta(cfg: Config, x: sqlite3.Row, volta: str) -> tuple[str, str]:
    """Curta, sem caso e sem cliente. O que muda de uma para outra é a frase."""
    linhas = [cfg.escritorio, "", x["fora"] or x["texto"], ""]
    if volta:
        linhas += [
            "Não foi você, ou não foi combinado? Abra este link e toque no botão: param todas as "
            "chaves do seu nome e você entra de novo, com uma só sua.",
            volta,
            "",
            f"O link é só seu e vale até {espera.dizer_quando(x['volta_ate'])}. Não encaminhe.",
            "",
        ]
    linhas.append(
        "O Prumo manda este e-mail a quem está no cadastro da equipe sempre que mexem no acesso ou "
        "pedem uma mudança grande."
    )
    return "Prumo: mexeram no seu acesso" if volta else "Prumo: uma mudança grande foi pedida", (
        "\n".join(linhas)
    )


def _mais_tarde(falhas: int) -> str:
    tempo = timedelta(minutes=min(5 * 2 ** min(falhas, 9), ESPERA_MAXIMA))
    return (datetime.fromisoformat(agora()) + tempo).isoformat(timespec="seconds")


SEM_NOVIDADE = timedelta(minutes=5)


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
        self.alarme = ler_alarme(cfg.alarme)

    def passo(self, momento: datetime) -> timedelta | None:
        """Devolve de quanto em quanto vale olhar de novo, se ninguém gravar nada (R-412)."""
        if not self._ha_a_quem():
            return timedelta.max
        self._passo(momento)
        return SEM_NOVIDADE

    def _ha_a_quem(self) -> bool:
        with db.leitura(self.banco) as con:
            return bool(
                con.execute(
                    "SELECT EXISTS (SELECT 1 FROM canal WHERE confirmado_em IS NOT NULL) OR EXISTS "
                    "(SELECT 1 FROM recado WHERE para_email IS NOT NULL AND enviado_em IS NULL)"
                ).fetchone()[0]
            )

    def _passo(self, momento: datetime) -> None:
        self._das_cartas()
        if momento.hour >= ATE:
            return
        for parte in (self._resumir, self._avisar):
            with db.leitura(self.banco) as con:  # lê de novo: a parte anterior pode ter falhado
                canais = con.execute(
                    "SELECT c.* FROM canal c JOIN pessoa p ON p.id = c.pessoa_id AND p.ativo = 1 "
                    "WHERE c.confirmado_em IS NOT NULL AND coalesce(c.tentar_em, '') <= ?",
                    (agora(),),
                ).fetchall()
            for canal in canais:
                try:
                    parte(canal, momento)
                except Exception as erro:  # o de uma pessoa não pode calar o das outras
                    self._falhou(canal, f"erro no Prumo ({type(erro).__name__})")

    def _das_cartas(self) -> None:
        """Quem mexeu no acesso, e a mudança que está contando: vai ao e-mail do cadastro, ligado ou
        não, a qualquer hora em que o carteiro anda. Passou de dois dias, já não ajuda (R-391)."""
        if not self.cfg.email_servidor:
            return
        desde = (datetime.fromisoformat(agora()) - VALE).isoformat(timespec="seconds")
        with db.leitura(self.banco) as con:
            cartas = con.execute(
                "SELECT r.*, p.nome FROM recado r JOIN pessoa p ON p.id = r.pessoa_id "
                "AND p.ativo = 1 WHERE r.para_email IS NOT NULL AND r.enviado_em IS NULL "
                "AND r.quando > ? AND coalesce(r.tentar_em, '') <= ? ORDER BY r.quando LIMIT 50",
                (desde, agora()),
            ).fetchall()
        for x in cartas:
            volta = self._link_de_volta(x) if x["volta"] is not None else ""
            erro = self.enviar(self.cfg, x["para_email"], *escrever_carta(self.cfg, x, volta))
            with db.transacao(self.banco, sem_teto=True) as con:
                if not erro:
                    con.execute("UPDATE recado SET enviado_em = ? WHERE id = ?", (agora(), x["id"]))
                    continue
                con.execute(
                    "UPDATE recado SET falhas = falhas + 1, tentar_em = ? WHERE id = ?",
                    (_mais_tarde(x["falhas"]), x["id"]),
                )
            self.dizer(f"e-mail: {erro}")
            if erro != RECUSOU_DESTINO:
                return  # senha, conexão, cota: seria igual para todos
        if cartas:
            self.dizer(f"e-mail: {len(cartas)} aviso(s) de acesso ou de mudança grande")

    def _link_de_volta(self, x: sqlite3.Row) -> str:
        with db.transacao(self.banco, sem_teto=True) as con:
            token = chaves.nova(con)
            con.execute(  # tentou de novo: o de antes ninguém recebeu
                "UPDATE link SET revogado_em = ? WHERE modelo = 'volta' "
                "AND json_extract(parametros, '$.recado') = ?",
                (agora(), x["id"]),
            )
            con.execute(
                "INSERT INTO link (hash, prefixo, modelo, pessoa_id, escopo, parametros, "
                "criado_em, expira_em) VALUES (?, ?, 'volta', ?, 'total', ?, ?, ?)",
                (
                    *(_hash(token), chaves.comeco(token), x["pessoa_id"]),
                    *(json.dumps({"recado": x["id"]}), agora(), x["volta_ate"]),
                ),
            )
        return self.cfg.url_publica.rstrip("/") + views.MODELOS["volta"].format(token=token)

    def _ja_foi(self, con: sqlite3.Connection, pessoa_id: str) -> dict[str, str]:
        achados = con.execute("SELECT * FROM aviso_enviado WHERE pessoa_id = ?", (pessoa_id,))
        return {x["chave"]: x["enviado_em"] for x in achados}

    def _resumir(self, canal: sqlite3.Row, momento: datetime) -> None:
        """Uma vez por dia útil, a partir da hora que a pessoa escolheu."""
        quando = canal["resumo"] or ""
        if not quando or f"{momento:%H:%M}" < quando.removeprefix(SEGUNDA):
            return
        if quando.startswith(SEGUNDA) and hoje().weekday():
            return
        chave = f"resumo:{hoje()}"
        with db.leitura(self.banco) as con:
            ator = avisos.como_ator(con, canal["pessoa_id"])
            if chave in self._ja_foi(con, canal["pessoa_id"]):
                return
            if not ator or contagem.nao_util(hoje(), contagem.feriados_de(con, None)):
                return
        if not self.cfg.email_servidor:
            return self._falhou(canal, SEM_SERVIDOR)
        dados = conexao.onde_estamos(self.banco, ator)
        link = views.gerar(self.banco, ator, "caixa", None, 24, None, self.cfg.url_publica)
        with db.leitura(self.banco) as con:
            escrito = escrever_resumo(con, self.cfg, dados, link["url"])
        if self._mandar(canal, escrito, [chave]):
            self.dizer("e-mail: resumo da manhã")
        else:  # link que ninguém recebeu não fica valendo
            views.revogar(self.banco, ator, link["prefixo"])

    def _avisar(self, canal: sqlite3.Row, momento: datetime) -> None:
        if momento.hour < DAS:
            return
        eu = canal["pessoa_id"]
        soa = self.alarme is not None and f"{momento:%H:%M}" >= self.alarme
        with db.leitura(self.banco) as con:
            ator = avisos.como_ator(con, eu)
            if not ator:
                return
            ja = self._ja_foi(con, eu)
            alarmes = novidades.alarmes(con, ator) if soa else []
            itens = [x for x in novidades.pendencias(con, ator) if x["chave"] not in ja]
        alarmes = [x for x in alarmes if x["chave"] not in ja]
        if canal["quando"] == "urgente":
            itens = [x for x in itens if x["urgente"] or x.get("_motivo") in DIRETOS]
        elif not any(x["urgente"] for x in (*itens, *alarmes)) and _ha_pouco(
            max(ja.values(), default="2000-01-01T00:00:00+00:00"), ENTRE_NOVIDADES
        ):
            return
        if not itens and not alarmes:
            return
        if not self.cfg.email_servidor:
            return self._falhou(canal, SEM_SERVIDOR)
        soando = {x["id"] for x in alarmes}  # "vence hoje" não vai duas vezes no mesmo e-mail
        no_texto = [x for x in itens if x["id"] not in soando or not x["chave"].startswith("prazo")]
        chaves = [x["chave"] for x in (*alarmes, *itens)]
        if self._mandar(canal, escrever(self.cfg, [*alarmes, *no_texto]), chaves):
            self._anotar_alarme(ator, soando)
            self.dizer(f"e-mail: {len(chaves)} aviso(s)")

    def _anotar_alarme(self, ator: Ator, prazos: set[str]) -> None:
        """No histórico do prazo: quem foi avisado, e a que horas."""
        with db.transacao(self.banco) as con:
            for p in sorted(prazos):
                con.execute(
                    "INSERT INTO evento (quando, via, acao, nota_id) VALUES (?, 'e-mail', ?, ?)",
                    (agora(), f"mandou o alarme de fim de dia a {ator.nome}", p),
                )

    def _mandar(self, canal: sqlite3.Row, escrito: tuple[str, str], chaves: list[str]) -> bool:
        if erro := self.enviar(self.cfg, canal["email"], *escrito):
            self._falhou(canal, erro)
            return False
        eu = canal["pessoa_id"]
        with db.transacao(self.banco) as con:
            con.executemany(
                "INSERT OR REPLACE INTO aviso_enviado VALUES (?, ?, ?)",
                [(eu, c, agora()) for c in chaves],
            )
            con.execute(
                "UPDATE canal SET falhas = 0, erro = NULL, tentar_em = NULL WHERE pessoa_id = ?",
                (eu,),
            )
        return True

    def _falhou(self, canal: sqlite3.Row, erro: str) -> None:
        volta = _mais_tarde(canal["falhas"])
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
            r.append(f"{de} por e-mail não estão saindo: {x['erro']}. Veja a lista no Prumo.")
        elif meu and not x["confirmado_em"]:
            r.append(
                f"Falta confirmar o e-mail {x['email']}: abra a mensagem do Prumo e toque em "
                "confirmar. Sem isso, nenhum aviso sai."
            )
    r += _cartas_paradas(con, ator)
    if ator.papel in ("socio", "controladoria"):
        r += [
            f"{nome} tem prazo que vence hoje e não recebe aviso por e-mail. Avise de outro jeito."
            for nome in _sem_alarme(con, ator)
        ]
    return r


def _cartas_paradas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """O aviso de acesso ou de mudança grande que não saiu em uma hora (R-391)."""
    if ator.papel != "socio":
        return []
    momento = datetime.fromisoformat(agora())
    de, ate = ((momento - x).isoformat(timespec="seconds") for x in (VALE, timedelta(hours=1)))
    return [
        f"O e-mail que avisa {x['nome']} de uma mudança no acesso ou no escritório não saiu. Avise "
        "de outro jeito."
        for x in con.execute(
            "SELECT DISTINCT p.nome FROM recado r JOIN pessoa p ON p.id = r.pessoa_id "
            "AND p.ativo = 1 WHERE r.para_email IS NOT NULL AND r.enviado_em IS NULL "
            "AND r.quando > ? AND r.quando <= ? AND r.pessoa_id != ?",
            (de, ate, ator.pessoa_id),
        )
    ]


def recebem(con: sqlite3.Connection) -> set[str]:
    """Quem já confirmou o endereço."""
    return {
        x["pessoa_id"]
        for x in con.execute("SELECT pessoa_id FROM canal WHERE confirmado_em IS NOT NULL")
    }


def _sem_alarme(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Quem faz ou controla um prazo de hoje e não vai receber o alarme (R-210). Só onde o e-mail
    já é usado: sem ele, o prazo do dia continua nos alertas de sempre."""
    com = recebem(con)
    if not com:
        return []
    onde = f"n.tipo = 'prazo' AND {conexao.PRAZO_ABERTO} AND {conexao.campo('data_fatal')} = :dia"
    faltam: dict[str, None] = {}
    for n in conexao.notas(con, ator, onde, {"dia": hoje().isoformat()}, limite=200):
        faltam[n["campos"]["responsavel"]] = None
        if n["caso_id"]:
            caso = con.execute(
                "SELECT json_extract(campos_json, '$.controlador') AS c FROM nota WHERE id = ?",
                (n["caso_id"],),
            ).fetchone()
            if caso["c"]:
                faltam[caso["c"]] = None
    nomes = pessoas.nomes(con)
    return [nomes.get(p, "").split()[0] for p in faltam if p not in {*com, ator.pessoa_id}]


def parados(con: sqlite3.Connection) -> tuple[int, int]:
    """(quantos ligaram o e-mail, quantos estão com falha)."""
    x = con.execute("SELECT count(*) AS n, count(erro) AS ruins FROM canal").fetchone()
    return x["n"], x["ruins"]
