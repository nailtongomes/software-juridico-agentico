"""Montar o escritório pela conversa: equipe, jeito da casa, carteira e publicações.

A IA conduz, o sócio decide. Este módulo diz o que falta e guarda a equipe; o acesso de cada
pessoa é o convite (`convites`), que só a pessoa abre.
"""

import re
import sqlite3
from pathlib import Path
from typing import Any

from pauta import caderno, contratos, convites, db, glossario, ias, pessoas
from pauta.acesso import Ator
from pauta.erros import Invalido
from pauta.ids import novo_id
from pauta.pessoas import normalizar
from pauta.relogio import agora

# O que cada papel vê e faz, e as primeiras frases para experimentar. Um texto só para o
# convite, a tela do sócio e a IA.
PAPEIS: dict[str, dict[str, Any]] = {
    "socio": {
        "nome": "Sócio(a)",
        "pode": "Vê tudo, inclusive os casos sigilosos, e cuida da equipe e da importação.",
        "frases": ["O que tem para mim?", "Me ajuda a montar o escritório", "Me manda a agenda"],
    },
    "advogado": {
        "nome": "Advogado(a)",
        "pode": "Vê os casos do escritório, menos os sigilosos de que não participa. "
        "Cuida dos próprios casos, prazos e agenda.",
        "frases": ["O que tem para mim?", "Quais prazos vencem esta semana?", "Me manda a agenda"],
    },
    "controladoria": {
        "nome": "Controladoria",
        "pode": "Dá destino às publicações, cadastra e confere prazos e distribui o trabalho.",
        "frases": [
            "O que chegou e está sem destino?",
            "Quais prazos falta conferir?",
            "Me manda a agenda do escritório",
        ],
    },
    "secretaria": {
        "nome": "Secretaria",
        "pode": "Cadastra clientes, registra o que chega, marca compromissos e pede documentos.",
        "frases": [
            "Cadastra um cliente novo",
            "Chegou um recado de um cliente",
            "Me manda a agenda do escritório",
        ],
    },
    "estagiario": {
        "nome": "Estagiário(a)",
        "pode": "Vê só os casos em que foi incluído e as tarefas que recebeu.",
        "frases": ["O que tem para mim?", "Me mostra o caso desta tarefa", "Terminei a tarefa"],
    },
}
SINONIMOS = {
    "soci": "socio",
    "advog": "advogado",
    "associad": "advogado",
    "control": "controladoria",
    "secret": "secretaria",
    "recep": "secretaria",
    "estagi": "estagiario",
}
UFS = frozenset(
    ("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO").split()  # noqa: SIM905
)
ETAPAS = {
    "equipe": "Equipe: quem trabalha aí, o papel e a OAB de cada um, e quem controla os prazos",
    "termos": "Jeito da casa: como o escritório chama as coisas",
    "carteira": "Carteira: clientes, processos e prazos que já existem",
    "modelos": "Modelos e contratos de honorários: onde ficam no Drive",
    "publicacoes": "Publicações: o DJEN lido todo dia, pela OAB e pelos cadernos dos tribunais",
}


def guia(papel: str) -> dict[str, Any]:
    return ias.GUIA if papel == "agente" else PAPEIS[papel]


def _papel(texto: Any) -> str:
    t = normalizar(str(texto or ""))
    for comeco, papel in SINONIMOS.items():
        if t.startswith(comeco):
            return papel
    raise Invalido(
        f"Não conheço o papel '{texto}'." if t else "Falta o papel.",
        "Papéis: " + ", ".join(PAPEIS) + "; ou ia.",
        regra="R-120",
    )


def ler_oab(texto: Any) -> str | None:
    """'OAB/RN 1.234', '1234-RN' ou 'RN1234' → 'RN 1234'."""
    if not (t := str(texto or "").upper().strip()):
        return None
    ufs = [u for u in re.findall(r"(?<![A-Z])[A-Z]{2}(?![A-Z])", t) if u in UFS]
    numeros = re.findall(r"\d+", re.sub(r"(?<=\d)\.(?=\d{3})", "", t))
    if len(set(ufs)) != 1 or len(numeros) != 1:
        raise Invalido(f"Não entendi a OAB '{texto}'.", "Escreva o estado e o número: RN 1234.")
    return f"{ufs[0]} {int(numeros[0])}"


def _achar(con: sqlite3.Connection, item: dict[str, Any]) -> sqlite3.Row | None:
    """Pessoa já cadastrada: pelo id, pelo e-mail ou pelo nome igual. Parecido não serve."""
    todas = con.execute(
        "SELECT id, nome, email, oab, papel FROM pessoa WHERE ativo = 1 AND papel != 'agente'"
    ).fetchall()
    email = str(item.get("email") or "").strip().lower()
    for x in todas:
        if x["id"] == item.get("id") or (email and x["email"] == email):
            return x
    iguais = [x for x in todas if normalizar(x["nome"]) == normalizar(str(item.get("nome") or ""))]
    if len(iguais) > 1:
        raise Invalido(f"Há mais de uma pessoa chamada {item.get('nome')}.", "Envie o e-mail.")
    # mesmo nome com outro e-mail é outra pessoa
    if iguais and email and iguais[0]["email"] and iguais[0]["email"] != email:
        return None
    return iguais[0] if iguais else None


def montar_equipe(
    banco: Path, ator: Ator, equipe: list[dict[str, Any]], confirmar: bool = False
) -> dict[str, Any]:
    """Cadastra e muda papéis. Sem `confirmar`, só mostra como ficaria (R-120)."""
    convites.exigir_socio(ator)
    if not equipe or len(equipe) > 30:
        raise Invalido("Envie de 1 a 30 pessoas por vez.")
    itens: list[dict[str, Any]] = []
    das_ias = [x for x in equipe if ias.e_ia(x)]
    equipe = [x for x in equipe if not ias.e_ia(x)]
    with db.transacao(banco) as con:
        vistos: set[str] = set()
        for bruto in equipe:
            sobra = set(bruto) - {"id", "nome", "papel", "email", "oab"}
            if sobra:
                raise Invalido(
                    f"Não conheço: {', '.join(sorted(sobra))}.", "Campos: nome, papel, email, oab."
                )
            atual = _achar(con, bruto)
            nome = " ".join(str(bruto.get("nome") or (atual["nome"] if atual else "")).split())
            if not nome:
                raise Invalido("Falta o nome de uma pessoa.")
            chave = atual["id"] if atual else normalizar(nome)
            if chave in vistos:
                raise Invalido(f"{nome} aparece duas vezes.", "Diferencie pelo nome completo.")
            vistos.add(chave)
            novo = {
                "nome": nome,
                "papel": _papel(bruto.get("papel"))
                if bruto.get("papel") or not atual
                else atual["papel"],
                "email": str(bruto.get("email") or "").strip().lower()
                or (atual["email"] if atual else None),
                "oab": ler_oab(bruto.get("oab")) or (atual["oab"] if atual else None),
            }
            if novo["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", novo["email"]):
                raise Invalido(f"O e-mail de {nome} parece errado: {novo['email']}.")
            mudou = [k for k, v in novo.items() if atual and atual[k] != v]
            itens.append(
                {
                    **novo,
                    "id": atual["id"] if atual else None,
                    "situacao": "muda" if mudou else "igual" if atual else "nova",
                    "antes": {k: atual[k] for k in mudou} if atual else {},
                }
            )
        depois = {x["id"]: x["papel"] for x in pessoas.listar(con) if x["papel"] != "agente"}
        depois |= {x["id"] or f"nova {i}": x["papel"] for i, x in enumerate(itens)}
        if "socio" not in depois.values():
            raise Invalido("O escritório precisa de pelo menos um sócio.", regra="R-120")
        if confirmar:
            for x in itens:
                _guardar(con, ator, x)
        # depois das pessoas: quem responde pela IA pode estar entrando agora
        chegando = {normalizar(x["nome"]): x["papel"] for x in itens if not x["id"]}
        prontas = [ias.cadastrar(con, ator, x, confirmar, chegando) for x in das_ias]
    return {
        "itens": itens,
        "ias": prontas,
        "alertas": _alertas(itens, list(depois.values())),
        "confirmado": confirmar,
    }


def _guardar(con: sqlite3.Connection, ator: Ator, x: dict[str, Any]) -> None:
    if x["situacao"] == "igual":
        return
    dono = con.execute(
        "SELECT ativo FROM pessoa WHERE email = ? AND id IS NOT ?", (x["email"], x["id"])
    ).fetchone()
    if dono:
        raise Invalido(f"O e-mail {x['email']} já é de outra pessoa.")
    dados = {k: x[k] for k in ("nome", "papel", "email", "oab")}
    if x["situacao"] == "nova":
        x["id"] = novo_id("pes")
        con.execute(
            "INSERT INTO pessoa (id, nome, email, oab, papel, criada_em) "
            "VALUES (:id, :nome, :email, :oab, :papel, :agora)",
            {**dados, "id": x["id"], "agora": agora()},
        )
        caderno.evento(con, ator, "incluiu na equipe", None, None, {"pessoa": x["id"], **dados})
        return
    con.execute(
        "UPDATE pessoa SET nome = :nome, papel = :papel, email = :email, oab = :oab WHERE id = :id",
        {**dados, "id": x["id"]},
    )
    novo = {"pessoa": x["id"], **{k: dados[k] for k in x["antes"]}}
    caderno.evento(con, ator, "mudou na equipe", None, x["antes"], novo)


def _alertas(itens: list[dict[str, Any]], papeis: list[str]) -> list[str]:
    r = []
    socios = [x["nome"] for x in itens if x["papel"] == "socio" and x["situacao"] != "igual"]
    if socios:
        r.append(
            f"{', '.join(socios)}: sócio vê até os casos sigilosos e mexe na equipe. Confirme."
        )
    sem_oab = [x["nome"] for x in itens if x["papel"] in ("socio", "advogado") and not x["oab"]]
    if sem_oab:
        r.append(f"Sem OAB não dá para buscar as publicações de {', '.join(sem_oab)}.")
    if len(papeis) == 1:
        r.append("Com uma pessoa só, ninguém confere as datas dos prazos: redobre a atenção.")
    elif "controladoria" not in papeis:
        r.append("Ninguém na controladoria: diga em cada caso quem controla os prazos.")
    return r


def situacao(banco: Path, ator: Ator) -> dict[str, Any]:
    """Em que pé está a montagem."""
    convites.exigir_socio(ator)
    with db.leitura(banco) as con:
        return _situacao(con, ator)


def _situacao(con: sqlite3.Connection, ator: Ator) -> dict[str, Any]:
    gente = [p for p in pessoas.listar(con) if p["papel"] != "agente"]
    ligados = convites.conectados(con)
    fora = [p["nome"] for p in gente if p["id"] not in ligados]
    pulou = {
        x["acao"].removeprefix("pulou a etapa ")
        for x in con.execute("SELECT DISTINCT acao FROM evento WHERE acao LIKE 'pulou a etapa %'")
    }

    def quantos(tipo: str) -> int:
        return con.execute(
            "SELECT count(*) AS n FROM nota WHERE tipo = ? AND arquivada = 0", (tipo,)
        ).fetchone()["n"]

    lidas = con.execute(
        "SELECT count(*) AS n FROM diario_fonte WHERE lida_em IS NOT NULL"
    ).fetchone()["n"]
    casa = contratos.modelos(con, ator)
    ha = f"{len(casa['itens'])} guardados"
    if casa["faltam"]:
        ha += f"; falta: {', '.join(casa['faltam'])}"
    termos, processos = quantos("termo"), quantos("processo")
    equipe = f"{len(gente)} na equipe"
    if fora:
        equipe += f"; falta conectar: {', '.join(fora)}"
    pronto = {
        "equipe": (len(gente) > 1 and not fora, equipe),
        "termos": (termos > 0, f"{termos} guardados"),
        "carteira": (processos > 0, f"{processos} processos"),
        "modelos": (bool(casa["itens"]), ha),
        "publicacoes": (lidas > 0, f"{lidas} fontes lidas"),
    }
    return {
        "etapas": [
            {
                "id": k,
                "titulo": titulo,
                "pronta": pronto[k][0],
                "pulada": k in pulou,
                "detalhe": pronto[k][1],
            }
            for k, titulo in ETAPAS.items()
        ],
        "equipe": gente,
    }


def falta(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """As etapas em aberto, para a abertura da conversa do sócio."""
    return [e["id"] for e in _situacao(con, ator)["etapas"] if not e["pronta"] and not e["pulada"]]


def pular(banco: Path, ator: Ator, etapa: str) -> None:
    convites.exigir_socio(ator)
    if etapa not in ETAPAS:
        raise Invalido(f"Não existe a etapa '{etapa}'.", f"Etapas: {', '.join(ETAPAS)}.")
    with db.transacao(banco) as con:
        caderno.evento(con, ator, f"pulou a etapa {etapa}", None)


def primeira_vez(con: sqlite3.Connection, ator: Ator) -> bool:
    """A pessoa nunca fez nada além de conectar: a IA dá as boas-vindas."""
    return not con.execute(
        "SELECT 1 FROM evento WHERE pessoa_id = ? AND acao != 'conectou a IA' "
        "AND via != 'extensao' LIMIT 1",
        (ator.pessoa_id,),
    ).fetchone()


def termos(con: sqlite3.Connection) -> list[str]:
    return glossario.dizer(glossario.do_escritorio(con))
