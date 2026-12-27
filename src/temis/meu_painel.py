"""O painel de cada pessoa: a página inicial, em blocos prontos, na ordem que ela quiser (R-222).

Cada papel tem um padrão que serve sem mexer em nada. O banco guarda só o que a pessoa mudou:
bloco novo, numa versão nova do Têmis, aparece também para quem já ajustou. A IA escolhe entre
blocos e filtros; nunca escreve código de tela.
"""

import json
import sqlite3
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from temis import consultas, db, painel, relatorios
from temis.acesso import Ator, exigir_decisao
from temis.consultas import EU, TODOS, VENCIDOS
from temis.erros import ErroTemis, Invalido, NaoEncontrado, SemPermissao
from temis.pessoas import normalizar
from temis.relogio import agora, hoje

NO_BLOCO = 5  # o bloco mostra o começo e diz quantos são; a lista inteira abre à parte
MAX_FIXADAS = 8


@dataclass(frozen=True)
class Bloco:
    nome: str
    fixo: str = ""  # por que não sai da página; pode mudar de lugar
    papeis: tuple[str, ...] = ()  # vazio: todos


BLOCOS = {
    "numeros": Bloco("Números"),
    "esperando": Bloco("Esperando você", "é o que os outros esperam da pessoa"),
    "boletim": Bloco("Boletim do dia anterior"),
    "parado": Bloco("O que parou no escritório", papeis=painel.PAPEIS),
    "prazos": Bloco("Seus prazos", "prazo escondido é prazo perdido"),
    "agenda": Bloco("Agenda"),
    "carga": Bloco("Quem está com o quê", papeis=painel.PAPEIS),
    "semana": Bloco("Últimos 7 dias", papeis=painel.PAPEIS),
    "clientes": Bloco("Clientes que mais exigem", papeis=("socio",)),
    "cobrindo": Bloco("Quem você cobre", "são prazos de quem está fora"),
    "novidades": Bloco("Novidades"),
    "pedidos": Bloco("Você espera resposta"),
    "tarefas": Bloco("Tarefas para depois"),
}
# responde a uma curiosidade, e não pede nada: abre com um toque (R-373)
FECHADOS = {"socio": ("carga", "semana", "clientes"), "controladoria": ("semana",)}
_FIM = ("cobrindo", "novidades", "pedidos", "tarefas")
PADRAO = {
    "socio": (
        *("esperando", "prazos", "boletim", "parado", "agenda", *_FIM, "numeros"),
        *("carga", "semana", "clientes"),
    ),
    "controladoria": (
        *("numeros", "parado", "esperando", "boletim", "prazos", "agenda", "carga", *_FIM),
        "semana",
    ),
    "advogado": ("esperando", "prazos", "boletim", "agenda", *_FIM, "numeros"),
    "secretaria": ("esperando", "agenda", "prazos", "boletim", "numeros", *_FIM),
    "estagiario": ("esperando", "prazos", "boletim", "agenda", *_FIM),
}
_DO_ESCRITORIO = [
    ("Prazos até 7 dias, com os vencidos", {"tipo": "prazo", "quando": 7}),
    ("Prazos vencidos", {"tipo": "prazo", "quando": VENCIDOS}),
    ("Publicações sem destino", {"tipo": "publicacao"}),
]
NUMEROS: dict[str, list[tuple[str, dict[str, Any]]]] = {
    "socio": [
        *_DO_ESCRITORIO,
        ("Possíveis clientes parados há 7 dias", {"tipo": "lead", "parado_ha": 7}),
    ],
    "controladoria": [
        *_DO_ESCRITORIO,
        ("Tarefas atrasadas", {"tipo": "tarefa", "quando": VENCIDOS}),
    ],
    "advogado": [
        ("Seus prazos em aberto", {"tipo": "prazo", "quem": EU}),
        ("Suas tarefas em aberto", {"tipo": "tarefa", "quem": EU}),
        ("Seus casos ativos", {"tipo": "caso", "quem": EU}),
        ("Seus possíveis clientes", {"tipo": "lead", "quem": EU}),
    ],
    "secretaria": [
        ("Compromissos até 7 dias", {"tipo": "compromisso", "quando": 7}),
        ("Possíveis clientes em conversa", {"tipo": "lead"}),
        ("Contratos a assinar", {"tipo": "contrato", "situacao": "a_assinar"}),
        ("Suas tarefas em aberto", {"tipo": "tarefa", "quem": EU}),
    ],
}
MUDANCAS = ("tirar", "por", "primeiro", "ultimo", "fixar", "ajustar", "padrao")


def _exigir_pessoa(ator: Ator) -> None:
    if ator.papel not in PADRAO:
        raise SemPermissao("O painel é de pessoa.", "O seu trabalho está em `onde_estamos`.")


def _guardado(con: sqlite3.Connection, ator: Ator) -> dict[str, Any]:
    x = con.execute("SELECT ajuste FROM painel WHERE pessoa_id = ?", (ator.pessoa_id,)).fetchone()
    vazio = {"ordem": [], "tirados": [], "abertos": [], "filtros": {}, "consultas": {}}
    return vazio | (json.loads(x["ajuste"]) if x else {})


def _disponiveis(ator: Ator) -> list[str]:
    return [k for k, b in BLOCOS.items() if not b.papeis or ator.papel in b.papeis]


def _ordem(ator: Ator, g: dict[str, Any]) -> list[str]:
    """O padrão do papel com o que a pessoa mudou por cima. Bloco que o papel não tem não entra."""
    pode = {*_disponiveis(ator), *g["consultas"]}
    ordem = [k for k in g["ordem"] if k in pode and k not in g["tirados"]]
    anterior = None
    for k in PADRAO[ator.papel]:
        fora = k in g["tirados"] and not BLOCOS[k].fixo
        if k not in ordem and not fora:  # entra logo depois do vizinho que tem no padrão
            ordem.insert(ordem.index(anterior) + 1 if anterior in ordem else 0, k)
        anterior = k if k in ordem else anterior
    return ordem + [k for k in g["consultas"] if k not in ordem]


def _filtro_da_agenda(ator: Ator, g: dict[str, Any]) -> dict[str, Any]:
    padrao = {"quem": TODOS if ator.papel == "secretaria" else EU, "quando": 7}
    return {"tipo": "compromisso", **padrao, **g["filtros"].get("agenda", {})}


def _lista(con: sqlite3.Connection, ator: Ator, filtro: dict[str, Any]) -> dict[str, Any]:
    """Os primeiros itens, ou o motivo de não dar mais para mostrar: nunca some calado."""
    try:
        f = consultas.conferir(con, ator, filtro)
    except ErroTemis as erro:
        return {"erro": erro.mensagem, "itens": [], "total": 0, "filtro": filtro, "dito": ""}
    r = consultas.rodar(con, ator, f, por_pagina=NO_BLOCO)
    vazia = ""
    if f["tipo"] == "compromisso" and not r["itens"]:
        vazia = "Nada marcado."
        if isinstance(ate := f.get("quando"), int):  # vazia, ela diz para onde olhar
            adiante = consultas.rodar(con, ator, {**f, "quando": 366}, por_pagina=1)["itens"]
            vazia = f"Nada até {hoje() + timedelta(days=ate):%d/%m}."
            if adiante:
                vazia += f" Próximo: {adiante[0]['quando']}, {adiante[0]['titulo']}."
    return {
        "vazia": vazia,
        "itens": r["itens"],
        "total": r["total"],
        "filtro": f,
        "dito": consultas.dizer(con, ator, f),
        "erro": "",
    }


def ver(banco: Path, ator: Ator) -> dict[str, Any]:
    """Os blocos, na ordem da pessoa. Os que a caixa já traz (prazos, pedidos…) só têm o nome."""
    _exigir_pessoa(ator)
    blocos: list[dict[str, Any]] = []
    with db.leitura(banco) as con:
        g = _guardado(con, ator)
        for k in _ordem(ator, g):
            if k in g["consultas"]:
                c = g["consultas"][k]
                blocos.append(
                    {"chave": k, "nome": c["titulo"], "fixada": True}
                    | {"lista": _lista(con, ator, c["filtro"])}
                )
                continue
            fechado = k in FECHADOS.get(ator.papel, ()) and k not in g["abertos"]
            b = {"chave": k, "nome": BLOCOS[k].nome, "fixada": False, "fechado": fechado}
            if k == "agenda":
                b["lista"] = _lista(con, ator, _filtro_da_agenda(ator, g))
            if k == "clientes":
                b |= relatorios.clientes_que_mais_exigem(con, ator, NO_BLOCO)
            if k == "numeros":
                b["numeros"] = [
                    {"nome": nome, "filtro": f, "valor": consultas.contar(con, ator, f)}
                    for nome, f in NUMEROS.get(ator.papel, NUMEROS["advogado"])
                ]
            blocos.append(b)
        # a caixa mostra os primeiros; a página diz quantos são ao todo
        totais = {
            t: consultas.contar(con, ator, {"tipo": t, "quem": EU}) for t in ("prazo", "tarefa")
        }
        mudado = any(g.values())
    presentes = {b["chave"] for b in blocos}
    return {
        "blocos": blocos,
        "totais": totais,
        "tirados": [BLOCOS[k].nome for k in _disponiveis(ator) if k not in presentes],
        "mudado": mudado,
        # alerta do escritório aparece mesmo para quem tirou os blocos dele
        "escritorio": painel.ver(banco, ator) if ator.papel in painel.PAPEIS else None,
    }


# ---------------------------------------------------------------- mudar


def _achar(ator: Ator, g: dict[str, Any], dito: Any) -> str:
    """O bloco pelo nome que a pessoa usa: a chave, o título ou um pedaço dele."""
    nomes = {k: BLOCOS[k].nome for k in _disponiveis(ator)}
    nomes |= {k: c["titulo"] for k, c in g["consultas"].items()}
    alvo = normalizar(str(dito))
    certos = [k for k, n in nomes.items() if alvo in (normalizar(k), normalizar(n))]
    achados = certos or [k for k, n in nomes.items() if alvo and alvo in normalizar(n)]
    if len(achados) != 1:
        opcoes = "; ".join(k if k in BLOCOS else n for k, n in nomes.items())
        raise NaoEncontrado(
            f"{'Mais de um bloco' if achados else 'Nenhum bloco'} se chama '{str(dito)[:60]}'.",
            f"Blocos desta pessoa: {opcoes}.",
        )
    return achados[0]


def _varios(valor: Any) -> list[Any]:
    return valor if isinstance(valor, list) else [valor]


def _fixar(con: sqlite3.Connection, ator: Ator, g: dict[str, Any], pedido: Any) -> str:
    if not isinstance(pedido, dict):
        raise Invalido(
            "Para fixar, diga o que procurar.",
            'Ex.: {"titulo": "Propostas sem retorno", "tipo": "lead", '
            '"situacao": "proposta_enviada", "parado_ha": 7}.',
            regra="R-223",
        )
    filtro = consultas.conferir(con, ator, {k: v for k, v in pedido.items() if k != "titulo"})
    titulo = " ".join(str(pedido.get("titulo") or "").split())[:80]
    if not titulo:
        nome = consultas.LISTAS[filtro["tipo"]].nome
        titulo = f"{nome}: {consultas.dizer(con, ator, filtro)}"[:80]
    if normalizar(titulo) in {normalizar(x) for k, b in BLOCOS.items() for x in (k, b.nome)}:
        raise Invalido(
            f"“{titulo}” já é o nome de um bloco.", "Use um título que diga o que a lista traz."
        )
    iguais = [k for k, c in g["consultas"].items() if normalizar(c["titulo"]) == normalizar(titulo)]
    if not iguais and len(g["consultas"]) >= MAX_FIXADAS:
        raise Invalido(
            f"O painel já tem {MAX_FIXADAS} consultas fixadas.",
            "Pergunte qual sai e use `tirar` antes.",
            regra="R-223",
        )
    # o mesmo título troca a consulta, em vez de criar duas iguais
    usadas = [int(k[1:]) for k in g["consultas"]]
    chave = iguais[0] if iguais else f"c{max(usadas, default=0) + 1}"
    g["consultas"][chave] = {"titulo": titulo, "filtro": filtro}
    return f"“{titulo}” está no painel"


def _ajustar(con: sqlite3.Connection, ator: Ator, g: dict[str, Any], pedido: Any) -> list[str]:
    if not isinstance(pedido, dict) or not all(isinstance(f, dict) for f in pedido.values()):
        raise Invalido("Diga o bloco e o filtro.", 'Ex.: {"agenda": {"quando": 14}}.')
    ditos = []
    for nome, filtro in pedido.items():
        k = _achar(ator, g, nome)
        if k == "agenda":
            filtro = _filtro_da_agenda(ator, g) | filtro | {"tipo": "compromisso"}
            novo = consultas.conferir(con, ator, filtro)
            g["filtros"]["agenda"] = {c: v for c, v in novo.items() if c != "tipo"}
        elif k in g["consultas"]:
            c = g["consultas"][k]
            novo = c["filtro"] = consultas.conferir(con, ator, c["filtro"] | filtro)
        else:
            raise Invalido(
                f"O bloco “{BLOCOS[k].nome}” não tem filtro.",
                "Têm: a agenda e as consultas fixadas. Para outra lista, use `fixar`.",
                regra="R-223",
            )
        ditos.append(f"“{_nome(g, k)}” mostra: {consultas.dizer(con, ator, novo)}")
    return ditos


def _nome(g: dict[str, Any], k: str) -> str:
    return BLOCOS[k].nome if k in BLOCOS else g["consultas"][k]["titulo"]


def mudar(banco: Path, ator: Ator, pedido: dict[str, Any]) -> dict[str, Any]:
    """Aplica tudo ou nada, e devolve o que mudou em português, para a IA repetir à pessoa."""
    _exigir_pessoa(ator)
    exigir_decisao(ator)
    if not pedido or (estranhos := sorted(set(pedido) - set(MUDANCAS))):
        raise Invalido(
            f"Não conheço: {', '.join(estranhos)[:80]}." if pedido else "Não disse o que mudar.",
            f"`mudar` aceita: {', '.join(MUDANCAS)}. `tipos` painel traz exemplos.",
            regra="R-222",
        )
    ditos: list[str] = []
    with db.transacao(banco) as con:
        g = _guardado(con, ator)
        if pedido.get("padrao"):
            g = {"ordem": [], "tirados": [], "abertos": [], "filtros": {}, "consultas": {}}
            ditos.append("O painel voltou ao padrão")
        for x in _varios(pedido.get("fixar") or []):
            ditos.append(_fixar(con, ator, g, x))
        if "ajustar" in pedido:
            ditos += _ajustar(con, ator, g, pedido["ajustar"])
        for x in _varios(pedido.get("por") or []):
            k = _achar(ator, g, x)
            g["tirados"] = [t for t in g["tirados"] if t != k]
            if k not in _ordem(ator, g):  # bloco que o padrão do papel não traz
                g["ordem"] = [*_ordem(ator, g), k]
            ditos.append(f"“{_nome(g, k)}” está no painel")
        for x in _varios(pedido.get("tirar") or []):
            k = _achar(ator, g, x)
            nome = _nome(g, k)
            if k in BLOCOS and BLOCOS[k].fixo:
                raise Invalido(
                    f"“{nome}” não sai do painel: {BLOCOS[k].fixo}.",
                    "Pode ir para o fim da página, com `ultimo`.",
                    regra="R-224",
                )
            g["ordem"] = [t for t in g["ordem"] if t != k]
            if k in BLOCOS:
                g["tirados"] = [*(t for t in g["tirados"] if t != k), k]
            else:
                del g["consultas"][k]
            ditos.append(f"“{nome}” saiu do painel")
        for onde in ("primeiro", "ultimo"):
            movidos = [_achar(ator, g, x) for x in _varios(pedido.get(onde) or [])]
            if not movidos:
                continue
            movidos = list(dict.fromkeys(movidos))
            g["tirados"] = [t for t in g["tirados"] if t not in movidos]
            resto = [k for k in _ordem(ator, g) if k not in movidos]
            g["ordem"] = [*movidos, *resto] if onde == "primeiro" else [*resto, *movidos]
            nomes = ", ".join(f"“{_nome(g, k)}”" for k in movidos)
            ditos.append(f"{nomes} {'no começo' if onde == 'primeiro' else 'no fim'}")
        # quem pediu o bloco, ou o pôs em cima, quer vê-lo aberto
        pedidos = [*_varios(pedido.get("por") or []), *_varios(pedido.get("primeiro") or [])]
        g["abertos"] = sorted({*g["abertos"], *(_achar(ator, g, x) for x in pedidos)})
        if any(g.values()):
            con.execute(
                "INSERT INTO painel (pessoa_id, ajuste, mudado_em) VALUES (?, ?, ?) "
                "ON CONFLICT (pessoa_id) DO UPDATE SET ajuste = excluded.ajuste, "
                "mudado_em = excluded.mudado_em",
                (ator.pessoa_id, json.dumps(g, ensure_ascii=False), agora()),
            )
        else:
            con.execute("DELETE FROM painel WHERE pessoa_id = ?", (ator.pessoa_id,))
        ordem = [_nome(g, k) for k in _ordem(ator, g)]
    return {"mensagem": "; ".join(ditos) + ".", "ordem": ordem}
