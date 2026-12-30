"""A pessoa cria a conta do próprio escritório, sozinha ou pela IA dela (R-293 a R-296).

As primeiras entram na hora; acabou a cota, a pessoa entra na lista de espera, e quem hospeda
libera. O cadastro fica no banco mestre: nome, OAB ou e-mail e o escritório. Nada do que há dentro
dele.
"""

import re
import sqlite3
import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, NamedTuple

from prumo import convite_email, convites, correio, db, escritorios, mestre, rodada
from prumo.config import Config
from prumo.convite_email import so_nome
from prumo.erros import Conflito, Invalido, NaoEncontrado
from prumo.escritorio import ler_oab
from prumo.guarita import da_casa
from prumo.ids import novo_id
from prumo.pessoas import normalizar
from prumo.relogio import agora, hoje, local

TERMOS = "2026-12-29"  # mudou o texto de telas/termos.html? Mude a data
POR_ENDERECO = 5  # contas por dia, de um mesmo endereço de internet
POR_HORA = 30  # de todos juntos: acima disto é robô, e o resto espera na lista
PRESA = timedelta(minutes=5)  # o servidor caiu no meio de criar
EMAIL = re.compile(r"[^@\s<>,;:\"']+@[^@\s<>,;:\"']+\.[^@\s<>,;:\"'.]+")
SEM_CADASTRO = "O cadastro está fora do ar, e quem cuida do servidor precisa ver."


@dataclass(frozen=True)
class Pedido:
    escritorio: str
    nome: str
    oab: str = ""
    email: str = ""
    aceita_termos: bool = False


class Porteiro:
    """Quantas contas cada endereço criou hoje. Na memória: o endereço de ninguém é gravado."""

    def __init__(self) -> None:
        self._trava, self._dia, self._contas = threading.Lock(), hoje(), Counter[str]()

    def cabe(self, de: str) -> bool:
        if da_casa(de):  # todos parecem um só: fica o limite por hora, que vale para todos juntos
            return True
        with self._trava:
            if self._dia != hoje():
                self._dia, self._contas = hoje(), Counter()
            return self._contas[de] < POR_ENDERECO

    def contar(self, de: str) -> None:
        with self._trava:
            self._contas[de] += 1


def falta(cfg: Config) -> list[str]:
    """O que impede de abrir contas ao público. Sem dizer quem hospeda, os termos não valem."""
    if not cfg.contas:
        return []
    return [
        nome
        for nome, valor in (
            ("PRUMO_ESCRITORIOS", cfg.escritorios),
            ("PRUMO_RESPONSAVEL", cfg.responsavel.strip()),
            ("PRUMO_CONTATO", cfg.contato.strip()),
        )
        if not valor
    ]


def abertas(cfg: Config) -> bool:
    return bool(cfg.contas) and not falta(cfg)


class Porta(NamedTuple):
    aberta: bool
    vagas: int
    quebrada: bool = False


def porta(cfg: Config) -> Porta:
    """O que mostrar a quem chega. Sem o banco mestre não há cadastro, mas a página abre (R-291)."""
    if not abertas(cfg):
        return Porta(False, 0)
    try:
        mestre.migrar(cfg.mestre)
        with db.leitura(cfg.mestre) as con:
            return Porta(True, _vagas(cfg, con))
    except (sqlite3.Error, OSError) as erro:
        print(f"contas novas: o banco mestre não abriu: {erro}", flush=True)
        return Porta(False, 0, quebrada=True)


def _vagas(cfg: Config, con: sqlite3.Connection) -> int:
    """Escritório suspenso devolve a vaga: robô que encheu a fila não fecha a porta. A conta do
    teste cego não gasta nenhuma (R-479)."""
    usadas = [
        x["codigo"]
        for x in con.execute("SELECT codigo FROM conta WHERE estado != 'espera' AND teste IS NULL")
    ]
    return max(0, cfg.contas - sum(not c or not escritorios.suspenso(cfg, c) for c in usadas))


def ler(p: Pedido) -> dict[str, str | None]:
    escritorio, nome = (" ".join(x.split()) for x in (p.escritorio, p.nome))
    email = p.email.strip().lower()
    if len(nome.split()) < 2:
        raise Invalido("Falta o seu nome completo.", "É o nome que a equipe vai ver.")
    if email and not EMAIL.fullmatch(email):
        raise Invalido(f"O e-mail '{email[:60]}' não parece certo.", "Confira e tente de novo.")
    oab = ler_oab(p.oab)
    if not (oab or email):
        raise Invalido("Falta a sua OAB ou o seu e-mail.", "Um dos dois já basta.")
    if not p.aceita_termos:
        raise Invalido(
            "Falta aceitar os termos.",
            "A pessoa precisa lê-los em /termos antes. Não aceite por ela.",
        )
    escritorio = escritorio or f"Escritório de {nome}"  # muda depois, em Equipe
    return {"escritorio": escritorio[:80], "nome": nome[:120], "oab": oab, "email": email or None}


def criar(
    cfg: Config,
    p: Pedido,
    por: str = "tela",
    na_fila: bool = False,
    enviar: correio.Enviar | None = None,
) -> dict[str, Any]:
    """Conta criada, com o convite da própria pessoa, ou lugar na lista de espera.

    `na_fila`: entra na lista mesmo com vaga (contas demais do mesmo endereço)."""
    if not abertas(cfg):
        raise Invalido("Este Prumo não está criando contas.", "Peça um convite ao escritório.")
    dados = ler(p)
    if porta(cfg).quebrada:
        raise Conflito("Não dá para criar contas agora.", f"{SEM_CADASTRO} Fale com {cfg.contato}.")
    with db.transacao(cfg.mestre, sem_teto=True) as con:
        _soltar(con, (datetime.fromisoformat(agora()) - PRESA).isoformat(timespec="seconds"))
        ja = _ja_tem(con, dados)
        if not ja:
            teste = rodada.da_oab(con, dados["oab"])
            espera = not teste and (na_fila or not _vagas(cfg, con) or _demais(con))
            if espera and not dados["email"]:
                raise Invalido(
                    "As contas liberadas acabaram por enquanto.",
                    "Deixe o seu e-mail para entrar na lista de espera.",
                )
            ident = novo_id("cta")
            con.execute(
                "INSERT INTO conta (id, nome, escritorio, oab, email, estado, por, termos, "
                "pediu_em, comecou_em, teste) VALUES (:id, :nome, :escritorio, :oab, :email, "
                ":estado, :por, :termos, :agora, :agora, :teste)",
                {
                    **dados,
                    "id": ident,
                    "estado": "espera" if espera else "criando",
                    "por": por,
                    "termos": TERMOS,
                    "agora": agora(),
                    "teste": teste["n"] if teste else None,
                },
            )
    if ja:
        return _de_volta(cfg, dados, ja, enviar)
    if espera:
        return _na_espera(cfg, ident)
    return _abrir(cfg, ident, dados, enviar, teste)


def _soltar(con: sqlite3.Connection, antes: str, ident: str = "") -> None:
    """Não deu para criar: quem veio da lista volta ao mesmo lugar, e quem acabou de pedir pede de
    novo."""
    quais = "estado = 'criando' AND comecou_em <= ? AND ? IN ('', id)"
    con.execute(f"DELETE FROM conta WHERE {quais} AND liberada_em IS NULL", (antes, ident))
    con.execute(
        f"UPDATE conta SET estado = 'espera', liberada_em = NULL WHERE {quais}", (antes, ident)
    )


def _ja_tem(con: sqlite3.Connection, dados: dict[str, str | None]) -> dict[str, Any] | None:
    x = con.execute(
        "SELECT * FROM conta WHERE oab = :oab OR email = :email ORDER BY pediu_em LIMIT 1", dados
    ).fetchone()
    return dict(x) if x else None


def _demais(con: sqlite3.Connection) -> bool:
    limite = (datetime.fromisoformat(agora()) - timedelta(hours=1)).isoformat(timespec="seconds")
    n = con.execute(
        "SELECT count(*) AS n FROM conta WHERE pediu_em >= ? AND teste IS NULL", (limite,)
    ).fetchone()
    return n["n"] >= POR_HORA


def voltar(
    cfg: Config, oab: str, email: str, enviar: correio.Enviar | None = None
) -> dict[str, Any]:
    """A IA perdeu a ligação e não tem mais a chave guardada (R-515)."""
    dados = {"oab": ler_oab(oab), "email": email.strip().lower() or None}
    if not any(dados.values()):
        raise Invalido("Diga a OAB ou o e-mail de quem abriu a conta.")
    ja = None
    if cfg.contas and cfg.mestre and cfg.mestre.exists():
        with db.leitura(cfg.mestre) as con:
            ja = _ja_tem(con, dados)
    if not ja or ja["estado"] != "criada":
        raise NaoEncontrado(
            "Não achei conta aberta com esta OAB ou este e-mail.",
            "Quem entrou por convite de um colega pede outro a um sócio, na tela Equipe.",
        )
    return _para_o_email(cfg, ja, enviar)


def _para_o_email(cfg: Config, ja: dict[str, Any], enviar: correio.Enviar | None) -> dict[str, Any]:
    try:
        erro = convite_email.de_novo(escritorios.config_de(cfg, ja["codigo"]), ja, enviar)
    except (Invalido, NaoEncontrado):
        erro = "o escritório não está no ar"
    if erro:
        raise Conflito(
            f"Esta conta já existe e está em uso, e não deu para mandar um link novo: {erro}.",
            "Tem uma IA ainda ligada? Peça a ela o link da tela Equipe. Há outro sócio? Ele "
            f"convida de novo. Senão, fale com {cfg.contato}.",
            regra="R-515",
        )
    return {
        "situacao": "no_email",
        "mensagem": "Esta conta já existe e está em uso. Um link novo foi para o e-mail do "
        "cadastro dela.",
        "proximo_passo": "Peça à pessoa que abra o e-mail (veja também o spam) e siga a página. "
        "Não peça o link na conversa e não crie outra conta.",
    }


def _de_volta(
    cfg: Config,
    dados: dict[str, str | None],
    ja: dict[str, Any],
    enviar: correio.Enviar | None = None,
) -> dict[str, Any]:
    """A mesma pessoa perdeu o link antes de entrar: sai outro. Escritório em uso não se reabre
    na conversa: quem soubesse a OAB de alguém entraria nos casos dele. O link vai ao e-mail."""
    mesma = normalizar(ja["nome"]) == normalizar(dados["nome"])
    if mesma and ja["estado"] == "espera":
        return _na_espera(cfg, ja["id"])
    if ja["estado"] == "criando":  # tocou duas vezes no botão
        raise Conflito("Esta conta está sendo criada agora.", "Espere um instante e tente de novo.")
    if mesma and ja["estado"] == "criada":
        try:
            r = escritorios.convite_de_novo(cfg, ja["codigo"])
            return _pronta(cfg, ja["codigo"], ja["escritorio"], r["convite"], nova=False)
        except (Invalido, NaoEncontrado):
            return _para_o_email(cfg, ja, enviar)
    raise Conflito(
        "Já existe uma conta com esta OAB ou este e-mail.",
        "Se é sua, confira o nome: tem de ser o do cadastro. Quem entrou por convite pede outro a "
        f"um sócio. Se não é, fale com {cfg.contato}.",
    )


def _na_espera(cfg: Config, ident: str) -> dict[str, Any]:
    with db.leitura(cfg.mestre) as con:
        n = con.execute(
            "SELECT count(*) AS n FROM conta WHERE estado = 'espera' AND rowid <= "
            "(SELECT rowid FROM conta WHERE id = ?)",
            (ident,),
        ).fetchone()["n"]
        email = con.execute("SELECT email FROM conta WHERE id = ?", (ident,)).fetchone()["email"]
    return {
        "situacao": "espera",
        "lugar": n,
        "email": email,
        "mensagem": f"Você está na lista de espera: lugar {n}. O convite vai para {email}.",
    }


def _abrir(
    cfg: Config,
    ident: str,
    dados: dict[str, Any],
    enviar: correio.Enviar | None = None,
    teste: sqlite3.Row | None = None,
) -> dict[str, Any]:
    try:
        novo = escritorios.criar(
            cfg, dados["escritorio"], dados["nome"], dados["email"], dados["oab"]
        )
        if teste:
            rodada.marcar(cfg, novo["codigo"], teste)
    except BaseException:
        with db.transacao(cfg.mestre, sem_teto=True) as con:
            _soltar(con, agora(), ident)
        raise
    with db.transacao(cfg.mestre, sem_teto=True) as con:
        con.execute(
            "UPDATE conta SET estado = 'criada', codigo = ? WHERE id = ?", (novo["codigo"], ident)
        )
    r = _pronta(cfg, novo["codigo"], novo["escritorio"], novo["convite"])
    r["recado"] = novo["recado"]
    manda = dados["email"] and not teste  # o do teste cego é inventado: seria o de outra pessoa
    r["erro_no_email"] = _mandar(cfg, dados, novo["convite"], enviar) if manda else ""
    return r


def _pronta(
    cfg: Config, codigo: str, escritorio: str, convite: str, nova: bool = True
) -> dict[str, Any]:
    return {
        "situacao": "criada",
        "codigo": codigo,
        "escritorio": escritorio,
        "convite": convite,
        "mensagem": f"A conta de {escritorio} está pronta."
        if nova
        else f"A conta de {escritorio} já existia, sem uso. Este é um convite novo.",
    }


def _mandar(cfg: Config, dados: dict[str, Any], convite: str, enviar: correio.Enviar | None) -> str:
    """Uma cópia do convite por e-mail. Devolve o erro; vazio também quando saiu."""
    if not cfg.email_servidor:
        return correio.SEM_SERVIDOR
    texto = (
        f"Oi, {so_nome(dados['nome']).split()[0]}!\n\n"
        "A conta do seu escritório no Prumo está pronta. Abra este link no aparelho em que você "
        f"usa a sua IA. A página mostra o passo a passo:\n{convite}\n\n"
        "O link é só seu e vale 7 dias. Não encaminhe: quem abrir entra como você.\n"
        f"Não foi você que pediu? Escreva para {cfg.contato}."
    )
    return (enviar or correio.por_smtp)(cfg, dados["email"], "A sua conta no Prumo", texto)


def codigo_para_o_login(cfg: Config, conta: dict[str, Any]) -> str:
    """Quem criou a conta no meio do login da IA não precisa copiar código nenhum."""
    dele = escritorios.config_de(cfg, conta["codigo"])
    return convites.novo_codigo(dele.banco, conta["convite"].rsplit("/", 1)[1])


# ---------------------------------------------------------------- quem hospeda


def listar(cfg: Config) -> dict[str, Any]:
    if not cfg.contas or not cfg.escritorios:
        return {"limite": 0, "vagas": 0, "espera": [], "falta": falta(cfg)}
    mestre.migrar(cfg.mestre)
    with db.leitura(cfg.mestre) as con:
        espera = [
            dict(x)
            for x in con.execute("SELECT * FROM conta WHERE estado = 'espera' ORDER BY rowid")
        ]
        return {
            "limite": cfg.contas,
            "vagas": _vagas(cfg, con) if not falta(cfg) else 0,
            "espera": espera,
            "falta": falta(cfg),
        }


def aceites(cfg: Config) -> dict[str, dict[str, Any]]:
    """Por escritório: quem aceitou os termos, quando e qual versão. Criado por quem hospeda não
    tem aceite: ninguém passou pela página (R-342)."""
    if not cfg.mestre or not cfg.mestre.exists():
        return {}
    try:
        mestre.migrar(cfg.mestre)
        with db.leitura(cfg.mestre) as con:
            return {
                x["codigo"]: {
                    **dict(x),
                    "em": local(x["pediu_em"])[:10],
                    "atual": x["termos"] == TERMOS,
                }
                for x in con.execute(
                    "SELECT codigo, nome, termos, pediu_em, por FROM conta WHERE codigo IS NOT NULL"
                )
            }
    except sqlite3.Error as erro:  # sem ele, a lista de escritórios ainda serve (R-291)
        print(f"termos aceitos: o banco mestre não abriu: {erro}", flush=True)
        return {}


def frase(d: dict[str, Any]) -> str:
    if d["falta"]:
        return f"Ninguém consegue criar conta: falta preencher {' e '.join(d['falta'])}."
    n = len(d["espera"])
    fila = f" Na lista de espera: {n}." if n else ""
    return f"Contas criadas pelo público: restam {d['vagas']} de {d['limite']}.{fila}"


def liberar(cfg: Config, ident: str, enviar: Callable[..., str] | None = None) -> dict[str, Any]:
    """Tira da lista de espera. A cota não vale aqui: é uma escolha de quem hospeda."""
    with db.transacao(cfg.mestre, sem_teto=True) as con:
        x = con.execute(
            "SELECT * FROM conta WHERE id = ? AND estado = 'espera'", (ident,)
        ).fetchone()
        if not x:
            raise NaoEncontrado("Essa pessoa não está mais na lista de espera.")
        con.execute(
            "UPDATE conta SET estado = 'criando', liberada_em = ?, comecou_em = ? WHERE id = ?",
            (agora(), agora(), ident),
        )
    r = _abrir(cfg, ident, dict(x), enviar)
    foi = not r["erro_no_email"]
    r["mensagem"] = (
        f"{x['escritorio']} está pronto, e o convite foi para {x['email']}."
        if foi
        else f"{x['escritorio']} está pronto. Mande você o convite para {x['email']}: "
        f"{r['erro_no_email']}."
    )
    return r


def tirar_da_espera(cfg: Config, ident: str) -> dict[str, Any]:
    with db.transacao(cfg.mestre, sem_teto=True) as con:
        cur = con.execute("DELETE FROM conta WHERE id = ? AND estado = 'espera'", (ident,))
    if not cur.rowcount:
        raise NaoEncontrado("Essa pessoa não está mais na lista de espera.")
    return {"mensagem": "Saiu da lista, e o que ela preencheu foi apagado."}
