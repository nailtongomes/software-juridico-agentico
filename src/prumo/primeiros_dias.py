"""O primeiro dia, em cinco prazos internos: diário, sistema atual, planilha, equipe e IAs (R-512).

São prazos comuns, no nome do sócio que entrou: ele aprende a lista do dia usando a lista do dia.
A ordem mora aqui, e não na cabeça da IA: `onde_estamos` conduz só o próximo. Cada um se encerra
sozinho quando o que ele pede aparece no Prumo, passa para quem entrar na equipe, e quem não
precisa dele encerra.
"""

import json
import re
import sqlite3
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from prumo import caderno, colunas, comandos, convites, db, pessoas, recados
from prumo.acesso import Ator, exigir_decisao
from prumo.contagem import nao_util
from prumo.erros import Conflito, SemPermissao
from prumo.relogio import hoje

DE = "primeiros dias: "  # na origem da nota: é como se reconhece o prazo depois
GUIA = (
    "https://github.com/nailtongomes/software-juridico-agentico/blob/main/docs/primeiro-dia/"
    "README.md"
)
AUXILIAR = ("secretaria", "controladoria")
PARA_AUXILIAR = ("sistema", "planilha")  # quem cuida do cadastro prepara; o sócio dá o ok

# chave, dias a contar de hoje, o que fazer, como
PASSOS = (
    (
        "publicacoes",
        0,
        "Ler o diário e dar destino às publicações",
        "Diga à sua IA: “pega as publicações que chegaram”. Ela lê o diário pela sua OAB, pergunta "
        "quem é cliente e põe os prazos na agenda. Encerra sozinho quando nenhuma publicação "
        "estiver sem destino.",
    ),
    (
        "sistema",
        2,
        "Trazer os dados do sistema que você já usa, ou do tribunal",
        "Diga à sua IA: “traz os dados do” e o nome do sistema. O pedido pronto, para qualquer IA "
        "que usa navegador, está no passo a passo. Encerra sozinho quando a importação for "
        "gravada. Não usa nenhum? Toque em “Já fiz”.",
    ),
    (
        "planilha",
        3,
        "Trazer a sua planilha de clientes e processos",
        "Serve a sua, do jeito que está, ou o modelo que está no passo a passo. Encerra sozinho "
        "quando ela for gravada. Não tem planilha? Toque em “Já fiz”.",
    ),
    (
        "equipe",
        4,
        "Chamar a sua equipe",
        "Só o nome, a função e o e-mail: sai um link para cada um. Encerra sozinho quando a "
        "primeira pessoa entrar. Trabalha só? Toque em “Já fiz”.",
    ),
    (
        "ias",
        7,
        "Escolher as IAs que trabalham com você",
        "Em Equipe › Agentes de IA, dê um assento a uma IA: Cadastro ou Tribunal. Encerra sozinho "
        "quando um deles estiver ocupado. Não vai usar? Toque em “Já fiz”.",
    ),
)
CHAVES = tuple(p[0] for p in PASSOS)


@dataclass(frozen=True)
class Passo:
    id: str
    chave: str
    titulo: str
    feito: bool
    quem: str
    ate: str


def _dia(daqui: int) -> date:
    dia = hoje() + timedelta(days=daqui)
    while nao_util(dia, []):
        dia += timedelta(days=1)
    return dia


def _prumo(ator: Ator) -> Ator:
    """Quem cria, adia e encerra é o Prumo: não conta como ato da pessoa."""
    return replace(ator, escopo="total", via="extensao")


def criar(con: sqlite3.Connection, ator: Ator) -> None:
    """Uma vez só, quando o sócio entra pela primeira vez num escritório ainda vazio."""
    if ator.papel != "socio" or con.execute("SELECT 1 FROM nota LIMIT 1").fetchone():
        return
    for chave, dias, o_que, como in PASSOS:
        campos = {"o_que": o_que, "quem": ator.pessoa_id, "ate_quando": _dia(dias).isoformat()}
        caderno.registrar_em(
            con,
            _prumo(ator),
            "tarefa",
            campos,
            corpo_md=f"{como}\n\nPasso a passo: {GUIA}#{chave}",
            origem=DE + chave,
            avisar=False,
        )


def _linhas(con: sqlite3.Connection) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT * FROM nota WHERE tipo = 'tarefa' AND origem LIKE ? ORDER BY rowid", (f"{DE}%",)
    ).fetchall()


def ver(con: sqlite3.Connection) -> dict[str, Passo]:
    """Os cinco, na ordem. Vazio em quem abriu a conta antes de eles existirem."""
    r = {}
    for x in _linhas(con):
        c, chave = json.loads(x["campos_json"]), x["origem"].removeprefix(DE)
        if chave in CHAVES:
            feito = bool(x["arquivada"]) or c.get("situacao") == "feito"
            r[chave] = Passo(
                x["id"], chave, x["titulo"], feito, c.get("quem") or "", c.get("ate_quando") or ""
            )
    return r


def cartoes(con: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """O que a tela mostra de cada passo ainda aberto: o número, como fazer e o passo a passo."""
    como = {p[0]: p[3] for p in PASSOS}
    return {
        p.id: {
            "n": n,
            "de": len(PASSOS),
            "comando": comandos.PRIMEIROS[p.chave],
            "como": re.sub(r"^Diga à sua IA: .*?”[^.]*\. ", "", como[p.chave]),  # vem no comando
            "guia": f"{GUIA}#{p.chave}",
        }
        for n, p in enumerate(ver(con).values(), 1)
        if not p.feito
    }


# ---------------------------------------------------------------- encerrar sozinho


def _diario_em_dia(con: sqlite3.Connection) -> bool:
    """Leu e não sobrou nenhuma. Conta todas, também a que o sócio não vê: o passo é da casa."""
    if not con.execute("SELECT 1 FROM diario_fonte WHERE lida_em IS NOT NULL").fetchone():
        return False
    return not con.execute(
        "SELECT 1 FROM nota WHERE tipo = 'publicacao' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.destino') = 'nova' LIMIT 1"
    ).fetchone()


def _gravou(con: sqlite3.Connection, de_planilha: bool) -> bool:
    """O nome dado ao que veio diz o passo. O que o próprio Prumo trouxe do diário não conta."""
    return any(
        ("planilha" in x["sistema"] or "lista" in x["sistema"]) == de_planilha
        for x in con.execute(
            "SELECT sistema FROM importacao WHERE situacao = 'gravada' AND sistema != 'djen' "
            "AND arquivo != ?",
            (colunas.SUGESTOES,),
        )
    )


def entraram(con: sqlite3.Connection) -> set[str]:
    """Quem já usou o convite ou tem uma IA ligada. Cadastrado que nunca entrou não conta."""
    usados = con.execute(
        "SELECT DISTINCT pessoa_id FROM link WHERE modelo = 'convite' "
        "AND json_extract(parametros, '$.usado') = 1"
    )
    return {x["pessoa_id"] for x in usados} | set(convites.conectados(con))


def _alguem_entrou(con: sqlite3.Connection) -> bool:
    gente = {p["id"] for p in pessoas.listar(con) if p["papel"] != "agente"}
    return len(gente & entraram(con)) > 1


def ocupados(con: sqlite3.Connection) -> list[str]:
    """As IAs que estão num assento."""
    return [
        x["nome"]
        for x in con.execute(
            "SELECT DISTINCT p.nome FROM link l JOIN pessoa p ON p.id = l.pessoa_id "
            "WHERE l.modelo = 'agente' AND p.ativo = 1 AND l.revogado_em IS NULL "
            "AND json_extract(l.parametros, '$.assento') IS NOT NULL ORDER BY p.nome"
        )
    ]


ACONTECEU = {
    "publicacoes": _diario_em_dia,
    "sistema": lambda con: _gravou(con, False),
    "planilha": lambda con: _gravou(con, True),
    "equipe": _alguem_entrou,
    "ias": lambda con: bool(ocupados(con)),
}


def acertar(banco: Path, ator: Ator) -> None:
    """Encerra os que já aconteceram. Só escreve se houver o que encerrar."""
    with db.leitura(banco) as con:
        meus = {
            k: p
            for k, p in ver(con).items()
            if not p.feito and (ator.papel == "socio" or p.quem == ator.pessoa_id)
        }
        feitos = {k for k in meus if ACONTECEU[k](con)}
    if not feitos:
        return
    with db.transacao(banco) as con:
        for x in _linhas(con):
            c = json.loads(x["campos_json"])
            aberto = not x["arquivada"] and c.get("situacao") != "feito"
            if aberto and x["origem"].removeprefix(DE) in feitos:
                caderno.aplicar_mudanca(con, _prumo(ator), x, {"situacao": "feito"})


def adiar(con: sqlite3.Connection, ator: Ator, chave: str, dias: int, de_vez: bool) -> None:
    """“Agora não” muda a data do prazo; na segunda vez, ele se encerra (R-186)."""
    for x in _linhas(con):
        if x["origem"] == DE + chave and not x["arquivada"]:
            muda = {"situacao": "feito"} if de_vez else {"ate_quando": _dia(dias).isoformat()}
            caderno.aplicar_mudanca(con, _prumo(ator), x, muda)


# ---------------------------------------------------------------- passar para quem entrou


def e_passo(nota: sqlite3.Row) -> bool:
    return (nota["origem"] or "").startswith(DE)


def passar(banco: Path, ator: Ator, nota_id: str, para: str) -> dict[str, Any]:
    """Só a quem já entrou: na lista de quem ainda não abre o Prumo, o passo sumiria (R-513)."""
    exigir_decisao(ator)
    with db.transacao(banco) as con:
        nota = caderno.nota_visivel(con, ator, nota_id)
        quem, nomes = pessoas.resolver(con, para, ator.pessoa_id), pessoas.nomes(con)
        if ator.papel != "socio" and json.loads(nota["campos_json"]).get("quem") != ator.pessoa_id:
            raise SemPermissao("Quem passa é quem está com ele, ou um sócio.", regra="R-88")
        if quem not in entraram(con):
            raise Conflito(
                f"{nomes[quem]} ainda não entrou no Prumo.",
                "O prazo continua com você. Quando a pessoa entrar, eu aviso, e aí é só passar.",
                regra="R-513",
            )
        caderno.aplicar_mudanca(con, ator, nota, {"quem": quem}, liberar=("quem",))
    return {"id": nota_id, "mensagem": f"“{nota['titulo']}” agora é com {nomes[quem]}."}


def ao_entrar(con: sqlite3.Connection, pessoa_id: str) -> None:
    """Chegou quem cuida do cadastro: o sócio fica sabendo do que já pode passar (R-513)."""
    p = con.execute("SELECT nome, papel FROM pessoa WHERE id = ?", (pessoa_id,)).fetchone()
    if p["papel"] not in AUXILIAR:
        return
    abertos = [x for k, x in ver(con).items() if k in PARA_AUXILIAR and not x.feito]
    socios = {x["id"] for x in pessoas.listar(con) if x["papel"] == "socio"}
    for dono in {x.quem for x in abertos} & socios:
        quais = " e ".join(f"“{x.titulo}”" for x in abertos if x.quem == dono)
        recados.avisar(
            con,
            None,
            dono,
            f"{p['nome']} entrou no Prumo e pode cuidar de {quais}: prepara tudo, e o ok final é "
            f"seu. Quer passar? Diga à sua IA: “passa os dados para {p['nome'].split()[0]}”.",
        )
