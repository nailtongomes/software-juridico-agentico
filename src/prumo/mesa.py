"""O painel do computador: o escritório inteiro numa página, um por perfil (R-522 a R-527).

Quatro vistas. Cada perfil abre a sua, e quem pode troca. No meio de cada uma, a parte fixa: a
semana da equipe, as publicações, o dia de todos ou o trabalho da pessoa. Em volta, os blocos, que
um sócio ajusta para o perfil inteiro, pela IA (`painel` com `mudar` e `para`).

Aqui não há endereço de tela: `ir` diz o lugar, e quem desenha a página põe o caminho.
"""

import json
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from prumo import (
    agenda,
    caderno,
    chegou,
    cobrancas,
    comandos,
    conexao,
    consultas,
    contagem,
    contexto,
    copia,
    db,
    diario,
    distribuicao,
    minimo,
    organizacao,
    painel,
    pessoas,
    primeiros_dias,
    progresso,
    tempo,
    trabalho,
)
from prumo.acesso import Ator, clausula_visivel
from prumo.erros import ErroPrumo, Invalido, NaoEncontrado, SemPermissao
from prumo.pessoas import normalizar
from prumo.relogio import agora, dizer_dia, hoje, local

SEMANA, PUBLICACOES, DIA, MEU = "semana", "publicacoes", "dia", "meu"
NOME = {
    SEMANA: "Semana da equipe",
    PUBLICACOES: "Publicações",
    DIA: "O dia de todos",
    MEU: "O meu trabalho",
}
PERFIL = {SEMANA: "socio", PUBLICACOES: "controladoria", DIA: "secretaria", MEU: "operacional"}
ABRE = {
    "socio": SEMANA,
    "controladoria": PUBLICACOES,
    "secretaria": DIA,
    "advogado": MEU,
    "estagiario": MEU,
}
PODE = {
    SEMANA: painel.PAPEIS,
    PUBLICACOES: (*painel.PAPEIS, "advogado"),
    DIA: (*painel.PAPEIS, "secretaria"),
    MEU: tuple(ABRE),
}
NO_BLOCO = 12
NA_CELULA = 3
MAX_BLOCOS = 5
MAX_MEUS = 200
VAZIO = "O escritório ainda está vazio: nada está sendo acompanhado."


# ---------------------------------------------------------------- o que se lê uma vez só


@dataclass
class Dados:
    con: sqlite3.Connection
    ator: Ator
    dia: dict[str, Any]  # o que `onde_estamos` traz
    nomes: dict[str, str]
    clientes: dict[str, str]
    casos: dict[str, dict[str, str]]
    publicacoes: list[dict[str, Any]]  # as que esperam destino, de quem quer que sejam

    def de_quem(self, caso_id: str | None, sem: str = "") -> str:
        """O cliente, ou o caso, se o cliente não aparece."""
        caso = self.casos.get(caso_id or "")
        return (self.clientes.get(caso["cliente"], "") or caso["titulo"]) if caso else sem


def _ler(con: sqlite3.Connection, ator: Ator, dia: dict[str, Any]) -> Dados:
    clausula, p = clausula_visivel(ator)
    clientes, casos = {}, {}
    for x in con.execute(
        "SELECT n.id, n.tipo, n.titulo, json_extract(n.campos_json, '$.cliente') AS cliente "
        f"FROM nota n WHERE n.tipo IN ('caso', 'cliente') AND {clausula}",
        p,
    ):
        if x["tipo"] == "cliente":
            clientes[x["id"]] = x["titulo"]
        else:
            casos[x["id"]] = {"titulo": x["titulo"], "cliente": x["cliente"]}
    pubs = [z for z in chegou.pendentes(con, ator) if z["tipo"] == "publicacao"]
    return Dados(con, ator, dia, pessoas.nomes(con), clientes, casos, pubs)


def _foi(d: str) -> str:
    """Dia que já passou. `dizer_dia` falaria em vencimento."""
    dias = (hoje() - date.fromisoformat(d[:10])).days
    return {0: "hoje", 1: "ontem"}.get(dias, _br(d)[:5] if dias < 300 else _br(d))


def _sem_prefixo(titulo: str) -> str:
    return titulo.removeprefix("Prazo: ")


def _quantos(n: int, um: str, varios: str) -> str:
    return f"1 {um}" if n == 1 else f"{n} {varios}"


# ---------------------------------------------------------------- os blocos

Item = dict[str, Any]


def _item(titulo: str, nota: str = "", quando: str = "", **mais: Any) -> Item:
    """`abre`: a nota que abre ao lado. `ir`: a tela. `acoes`: o que se resolve aqui mesmo."""
    return {"titulo": titulo, "nota": nota, "quando": quando, **mais}


def _decidir(x: Dados) -> list[Item]:
    itens = []
    for f in x.dia["dia"]["espera"]:
        c, tipo = f["x"], f["tipo"]
        if tipo == "aviso":
            itens += [_item(a, alerta=True, ir="mais") for a in c["lista"][:3]]
            if (n := len(c["lista"]) - 3) > 0:
                itens.append(_item(f"Mais {_quantos(n, 'aviso', 'avisos')}", ir="lista_do_dia"))
        elif tipo == "chegou":
            n = c["atrasados"]
            atrasados = (
                f"o que é seu, {_quantos(n, 'atrasado', 'atrasados')}" if n else "o que é seu"
            )
            itens.append(_item(f["titulo"], atrasados, ir="chegou", rotulo="Ver", alerta=bool(n)))
        elif tipo == "decidir":
            curtas = [o for o in c["opcoes"] if len(o) <= 24][:3]
            if len(curtas) != len(c["opcoes"]):
                curtas = []
            acoes = [
                {"rotulo": o, "rota": "/pendencias", "corpo": {"id": c["id"], "resposta": o}}
                for o in curtas
            ]
            nota = ". ".join(p for p in (f"{c['de'].split()[0]} pergunta", c["caso"] or "") if p)
            itens.append(
                _item(
                    f["titulo"], nota, c["quando"], acoes=acoes, ir="pendencias", rotulo="Responder"
                )
            )
        elif tipo == "conferir" and c["tipo"] == "prazo":
            nota = f"{c['de'].split()[0]} contou, e ninguém conferiu"
            itens.append(
                _item(
                    _sem_prefixo(c["titulo"]),
                    nota,
                    c["quando"],
                    abre=c["id"],
                    rotulo="Conferir a data",
                    alerta=c["data_fatal"] <= _adiante(1),
                )
            )
        else:
            onde = {"noticia": "noticias", "fechar": "fechar", "cuidado": "pendencias"}
            onde["escritorio"] = "mais"
            nota = f["pede"] or c.get("quando") or ""
            itens.append(_item(_sem_prefixo(f["titulo"]), nota, ir=onde.get(tipo, "lista_do_dia")))
    return itens


def _adiante(n: int) -> str:
    """O dia útil que vem depois de `n`."""
    d = hoje()
    while n:
        d += timedelta(days=1)
        n -= not contagem.nao_util(d, [])
    return d.isoformat()


def _fatais(x: Dados) -> list[Item]:
    return [
        _item(
            _com_quem(x, n),
            x.nomes.get(n["campos"]["responsavel"], ""),
            dizer_dia(n["campos"]["data_fatal"]),
            abre=n["id"],
            alerta=n["campos"]["data_fatal"] <= _adiante(1),
        )
        for n in conexao.notas(
            x.con,
            x.ator,
            f"n.tipo = 'prazo' AND {conexao.campo('situacao')} = 'cadastrado'",
            {},
            conexao.campo("data_fatal"),
            MAX_MEUS,
        )
    ]


def _com_quem(x: Dados, n: dict[str, Any]) -> str:
    titulo, quem = _sem_prefixo(n["titulo"]), x.de_quem(n["caso_id"])
    return titulo if not quem or normalizar(quem) in normalizar(titulo) else f"{titulo}, {quem}"


def _publicacoes(x: Dados) -> list[Item]:
    montes = {"com_voce": 0, "duvida": 0, "ciencia": 0}
    atrasadas = 0
    for p in x.publicacoes:
        montes[p["monte"]] += 1
        atrasadas += bool(p["atraso"])
    ditos = [
        ("com_voce", "com prazo claro, para validar", ""),
        ("duvida", "com dúvida, uma a uma", ""),
        ("ciencia", "só para ciência", ""),
    ]
    itens = [
        _item(f"{montes[m]} {dito}", nota, ir="painel:publicacoes")
        for m, dito, nota in ditos
        if montes[m]
    ]
    if atrasadas:
        dito = _quantos(atrasadas, "sem destino desde ontem", "sem destino desde ontem ou antes")
        itens.insert(0, _item(dito, alerta=True, ir="painel:publicacoes"))
    return itens


def _mudou(x: Dados) -> list[Item]:
    r = []
    for f in (*x.dia["dia"]["mudou"], *x.dia["dia"]["mudou_depois"]):
        c = f["x"]
        abre = c.get("id") if f["tipo"] == "novidade" else None
        ir = {"equipe": "mais", "boletim": "relatorio", "resposta": "lista_do_dia"}.get(f["tipo"])
        nota = c.get("frase") or ("" if f["tipo"] != "boletim" else "o que entrou e saiu")
        r.append(_item(_sem_prefixo(f["titulo"]), nota, abre=abre, ir=ir or ""))
    return r


def _escritorio(x: Dados) -> list[Item]:
    r = [
        _item(p.titulo, f"até {dizer_dia(p.ate)}", abre=p.id)
        for p in primeiros_dias.ver(x.con).values()
        if not p.feito
    ][:2]
    datas = {
        f["chave"]: f["coberta_ate"]
        for f in x.con.execute(
            "SELECT chave,coberta_ate FROM diario_fonte WHERE chave LIKE 'OAB %'"
        )
    }
    oabs = diario.oabs_ativas(x.con)
    lido = min((datas.get(f"OAB {o}") or "" for o in oabs), default="")
    r.append(
        _item(
            "Diário de Justiça",
            f"OABs lidas até {_foi(lido)}"
            if lido
            else ("OAB sem cobertura" if oabs else "Sem OAB monitorada"),
            ir="buscar",
            alerta=not lido or x.dia["diario_parado"],
        )
    )
    feita = copia.situacao(x.con)["quando"]
    quando = local(feita) if feita else ""
    dita = f"{_foi(quando)}, {quando[11:16]}" if quando else "a primeira ainda vem"
    r.append(_item("Cópia de segurança", dita))
    return r


def _distribuir(x: Dados) -> list[Item]:
    return [
        _item(
            f["titulo"],
            _quantos(f["quantos"], "processo", "processos")
            + (f", por ora com {f['com'].split()[0]}" if f["com"] else ""),
            f["vence"],
            ir="pendencias:distribuir",
            rotulo="Distribuir",
        )
        for f in distribuicao.fila(x.con, x.ator)
    ]


def _cadastros(x: Dados) -> list[Item]:
    return [
        _item(
            f["dito"][:1].upper() + f["dito"][1:],
            ", ".join(n["titulo"] for n in f["nomes"][:2]) + ("…" if f["mais"] else ""),
            ir="arrumar",
        )
        for f in minimo.faltas(x.con, x.ator)
    ]


def _cliente(x: Dados) -> list[Item]:
    r = []
    for c in cobrancas.pendentes(x.con, x.ator):
        n = c["vezes"]
        nota = f"pedido {_quantos(n, 'vez', 'vezes')}" if n else "ainda não pedido"
        r.append(_item(f"{c['cliente'] or c['caso'] or 'Sem cliente'}: {c['arquivo']}", nota))
    return r


def _passos(x: Dados) -> list[Item]:
    return [
        _item(p.titulo, "", dizer_dia(p.ate), abre=p.id)
        for p in primeiros_dias.ver(x.con).values()
        if not p.feito and p.quem == x.ator.pessoa_id
    ]


def _parado(x: Dados) -> list[Item]:
    return [
        _item(
            f"{g['titulo']}: {len(g['itens'])}",
            ", ".join(i["titulo"] for i in g["itens"][:2]),
            ir="mais",
            alerta="vencido" in g["titulo"],
        )
        for g in painel.atencao(x.con, x.ator)
    ]


def _carga(x: Dados) -> list[Item]:
    return [
        _item(q["nome"], q["fora"] or q["aviso"], f"{q['semana']}", alerta=bool(q["aviso"]))
        for q in tempo.equipe(x.con, x.ator)
    ]


def _agenda(x: Dados) -> list[Item]:
    return [
        _item(c["titulo"], c["caso"] or "", f"{c['quando']}, {c['hora']}", abre=c["id"])
        for c in (*x.dia["hoje"], *x.dia["proximos"])
    ]


def _pedidos(x: Dados) -> list[Item]:
    r = [
        _item(p["titulo"], f"{p['de'].split()[0]} pediu", p["quando"], ir="lista_do_dia")
        for p in x.dia["pedidos_para_mim"]
    ]
    return r + [
        _item(p["titulo"], f"você espera {p['para'].split()[0]}", p["quando"], ir="mais")
        for p in x.dia["pedidos_que_fiz"]
    ]


@dataclass(frozen=True)
class Bloco:
    nome: str
    ler: Callable[[Dados], list[Item]]
    vazio: str
    papeis: tuple[str, ...] = tuple(ABRE)
    some: bool = False  # sem nada dentro, não aparece
    fixo: bool = False  # ninguém tira: é o que não se pode deixar de ver


BLOCOS = {
    "decidir": Bloco("Espera você", _decidir, "Nada espera você agora.", fixo=True),
    "fatais": Bloco(
        "Datas sem conferência", _fatais, "Toda data foi conferida por alguém.", fixo=True
    ),
    "publicacoes": Bloco("Publicações sem destino", _publicacoes, "Nenhuma à espera."),
    "distribuir": Bloco(
        "Processos sem advogado", _distribuir, "Todo processo tem advogado.", painel.PAPEIS
    ),
    "mudou": Bloco("Mudou desde ontem", _mudou, "Nada de novo."),
    "escritorio": Bloco("O escritório", _escritorio, "", painel.PAPEIS),
    "parado": Bloco("O que parou", _parado, "Nada parado agora.", painel.PAPEIS),
    "carga": Bloco("Trabalho dos próximos 7 dias", _carga, "", (*painel.PAPEIS, "secretaria")),
    "cadastros": Bloco("Cadastros a completar", _cadastros, "Os cadastros estão completos."),
    "cliente": Bloco("Esperando o cliente", _cliente, "Nenhum documento pendente."),
    "agenda": Bloco("A sua agenda", _agenda, "Nada marcado."),
    "pedidos": Bloco("Pedidos entre colegas", _pedidos, "Nenhum pedido em aberto."),
    "passos": Bloco("Passos que você recebeu", _passos, "", some=True),
}
PADRAO = {
    "socio": ("fatais", "publicacoes", "mudou", "escritorio"),
    "controladoria": ("fatais", "distribuir", "parado", "mudou"),
    "secretaria": ("decidir", "passos", "cadastros", "cliente"),
    "operacional": ("decidir", "agenda", "pedidos", "mudou"),
}


# ---------------------------------------------------------------- os ajustes do escritório

DO_CLIENTE = {
    "processos": "os processos dele",
    "audiencias": "o dia da próxima audiência ou perícia",
}
PERFIS = ("socio", "controladoria", "secretaria", "operacional")
_DITOS = {
    **{p: (p,) for p in PERFIS},
    **dict.fromkeys(("socios",), ("socio",)),
    **dict.fromkeys(("controller", "controlador"), ("controladoria",)),
    **dict.fromkeys(("secretario", "secretarias"), ("secretaria",)),
    **dict.fromkeys(
        ("advogado", "advogados", "estagiario", "estagiarios", "operacionais"), ("operacional",)
    ),
    **dict.fromkeys(("todos", "equipe", "escritorio"), PERFIS),
    **dict.fromkeys(("cliente", "clientes"), ("cliente",)),
}
PERFIL_DITO = {
    "socio": "sócios",
    "controladoria": "controladoria",
    "secretaria": "secretaria",
    "operacional": "advogados e estagiários",
    "cliente": "clientes",
}
VERBOS = ("para", "tirar", "por", "primeiro", "fixar", "padrao")
MAX_LISTAS = 3


def perfil_de(ator: Ator) -> str:
    return PERFIL[ABRE[ator.papel]] if ator.papel in ABRE else ""


def listas_do_perfil(con: sqlite3.Connection, perfil: str) -> list[dict[str, Any]]:
    return organizacao.telas(con).get(perfil, {}).get("listas", [])


def _blocos_de(do_perfil: dict[str, Any], perfil: str) -> list[str]:
    fora = do_perfil.get("tirar", [])
    chaves = [b for b in PADRAO[perfil] if b not in fora]
    chaves += [b for b in do_perfil.get("por", []) if b in BLOCOS and b not in chaves]
    frente = [b for b in do_perfil.get("primeiro", []) if b in chaves]
    return [*frente, *(b for b in chaves if b not in frente)]


def dizer_ajustes(con: sqlite3.Connection) -> list[str]:
    """Como está cada perfil, para a IA ler antes de mudar."""
    casa, r = organizacao.telas(con), []
    for p in PERFIS:
        dele = casa.get(p, {})
        nomes = [BLOCOS[b].nome for b in _blocos_de(dele, p)]
        nomes += [f"lista “{x['titulo']}”" for x in dele.get("listas", [])]
        r.append(f"{PERFIL_DITO[p]}: {'; '.join(nomes)}")
    ve = [d for c, d in DO_CLIENTE.items() if c not in casa.get("cliente", {}).get("tirar", [])]
    r.append(f"clientes, na página deles: as notícias{''.join('; ' + v for v in ve)}")
    return r


def _bloco(dito: Any, perfil: str) -> str:
    opcoes = DO_CLIENTE if perfil == "cliente" else {k: b.nome for k, b in BLOCOS.items()}
    alvo = normalizar(str(dito))
    for chave, nome in opcoes.items():
        if alvo in (normalizar(chave), normalizar(nome)):
            return chave
    achados = [k for k, nome in opcoes.items() if alvo and alvo in normalizar(nome)]
    if len(achados) == 1:
        return achados[0]
    quais = ", ".join(opcoes if perfil == "cliente" else (b.nome for b in BLOCOS.values()))
    raise NaoEncontrado(f"Não há o bloco '{str(dito)[:60]}'.", f"Blocos: {quais}.", regra="R-526")


def _varios(valor: Any) -> list[Any]:
    return valor if isinstance(valor, list) else [valor]


def mudar_em(con: sqlite3.Connection, ator: Ator, pedido: dict[str, Any]) -> list[str]:
    """O ajuste do sócio para um perfil inteiro. Tudo ou nada; devolve o que mudou, em português."""
    if ator.papel != "socio":
        raise SemPermissao(
            "Quem ajusta as telas de todos é um sócio.",
            "Para a pessoa só, use `mudar` sem `para`.",
            regra="R-526",
        )
    if (estranhos := sorted(set(pedido) - set(VERBOS))) or len(pedido) < 2:
        raise Invalido(
            f"Não conheço: {', '.join(estranhos)[:80]}." if estranhos else "Não disse o que mudar.",
            f"Com `para`, `mudar` aceita: {', '.join(VERBOS[1:])}. Exemplos: `tipos` casa.",
            regra="R-526",
        )
    dito = normalizar(str(pedido["para"]))
    if dito not in _DITOS:
        raise Invalido(
            f"Não há o perfil '{str(pedido['para'])[:40]}'.",
            f"Use: {', '.join(PERFIS)}, cliente ou todos.",
            regra="R-526",
        )
    casa, ditos = organizacao.telas(con), []
    for perfil in _DITOS[dito]:
        casa[perfil], feito = _um_perfil(con, ator, perfil, dict(casa.get(perfil, {})), pedido)
        ditos.append(f"Para {PERFIL_DITO[perfil]}: {'; '.join(feito)}")
    casa = {p: {k: v for k, v in x.items() if v} for p, x in casa.items()}
    casa = {p: x for p, x in casa.items() if x}
    linha = con.execute(
        "SELECT * FROM nota WHERE tipo = 'organizacao' AND arquivada = 0"
    ).fetchone()
    if linha:
        caderno.aplicar_mudanca(
            con, ator, linha, {"telas": casa or None}, liberar=("telas",), acao="ajustou as telas"
        )
    elif casa:
        caderno.registrar_em(con, ator, "organizacao", {"telas": casa})
    return ditos


def _um_perfil(
    con: sqlite3.Connection, ator: Ator, perfil: str, x: dict[str, Any], pedido: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    feito = []
    do_cliente = perfil == "cliente"
    if do_cliente and (sobra := set(pedido) & {"fixar", "primeiro"}):
        raise Invalido(
            f"A página do cliente não tem `{sobra.pop()}`.",
            f"Nela se tira ou se põe: {', '.join(DO_CLIENTE)}.",
            regra="R-526",
        )
    if pedido.get("padrao"):
        x = {}
        feito.append("voltou ao padrão")
    for dito in _varios(pedido.get("tirar") or []):
        feito.append(_tirar(x, perfil, dito))
    for dito in _varios(pedido.get("por") or []):
        b = _bloco(dito, perfil)
        x["tirar"] = [t for t in x.get("tirar", []) if t != b]
        if do_cliente:
            feito.append(f"o cliente vê {DO_CLIENTE[b]}")
            continue
        papel = {"operacional": "advogado"}.get(perfil, perfil)
        if papel not in BLOCOS[b].papeis:
            quem = " e ".join(PERFIL_DITO[p] for p in BLOCOS[b].papeis if p in PERFIL_DITO)
            raise SemPermissao(f"“{BLOCOS[b].nome}” só aparece para {quem}.", regra="R-526")
        if b not in PADRAO[perfil]:
            x["por"] = [*(p for p in x.get("por", []) if p != b), b]
        feito.append(f"entrou “{BLOCOS[b].nome}”")
    for dito in _varios(pedido.get("fixar") or []):
        feito.append(_fixar(con, ator, x, dito))
    if not do_cliente and _cheio(x, perfil):
        raise Invalido(
            f"Cabem {MAX_BLOCOS} blocos em volta, sem rolar a página.",
            f"Pergunte qual sai de {PERFIL_DITO[perfil]} e mande em `tirar` junto.",
            regra="R-526",
        )
    if frente := pedido.get("primeiro"):
        b = _bloco(frente, perfil)
        if b not in _blocos_de(x, perfil):
            raise Invalido(
                f"“{BLOCOS[b].nome}” não está para {PERFIL_DITO[perfil]}.", "Ponha com `por` antes."
            )
        x["primeiro"] = [b, *(p for p in x.get("primeiro", []) if p != b)]
        feito.append(f"“{BLOCOS[b].nome}” vem primeiro")
    return x, feito


def _cheio(x: dict[str, Any], perfil: str) -> bool:
    return len(_blocos_de(x, perfil)) + len(x.get("listas", [])) > MAX_BLOCOS


def _tirar(x: dict[str, Any], perfil: str, dito: Any) -> str:
    alvo = normalizar(str(dito))
    if lista := next((z for z in x.get("listas", []) if normalizar(z["titulo"]) == alvo), None):
        x["listas"] = [z for z in x["listas"] if z is not lista]
        return f"saiu a lista “{lista['titulo']}”"
    b = _bloco(dito, perfil)
    if perfil == "cliente":
        x["tirar"] = sorted({*x.get("tirar", []), b})
        return f"o cliente não vê mais {DO_CLIENTE[b]}"
    if BLOCOS[b].fixo:
        raise Invalido(
            f"“{BLOCOS[b].nome}” não sai: é por ali que se vê o que não pode ser esquecido.",
            "Diga à pessoa, e ofereça `primeiro` para mudar a ordem.",
            regra="R-526",
        )
    x["por"] = [p for p in x.get("por", []) if p != b]
    if b in PADRAO[perfil]:
        x["tirar"] = sorted({*x.get("tirar", []), b})
    return f"saiu “{BLOCOS[b].nome}”"


def _fixar(con: sqlite3.Connection, ator: Ator, x: dict[str, Any], pedido: Any) -> str:
    if not isinstance(pedido, dict):
        raise Invalido(
            "Para fixar, diga o que procurar.",
            'Ex.: {"titulo": "Audiências da semana", "tipo": "compromisso", "quando": 7}. '
            "Bloco pronto entra com `por`.",
            regra="R-526",
        )
    filtro = consultas.conferir(con, ator, {k: v for k, v in pedido.items() if k != "titulo"})
    titulo = " ".join(str(pedido.get("titulo") or "").split())[:80]
    titulo = titulo or consultas.LISTAS[filtro["tipo"]].nome
    outras = [z for z in x.get("listas", []) if normalizar(z["titulo"]) != normalizar(titulo)]
    if len(outras) >= MAX_LISTAS:
        raise Invalido(
            f"Já há {MAX_LISTAS} listas do escritório neste perfil.", "Tire uma antes.", "R-526"
        )
    x["listas"] = [*outras, {"titulo": titulo, "filtro": filtro}]
    return f"entrou a lista “{titulo}”"


# ---------------------------------------------------------------- a página


def ver(banco: Path, ator: Ator, vista: str = "") -> dict[str, Any]:
    """`vista`: uma das quatro. Sem ela, a do papel da pessoa."""
    if ator.papel not in ABRE:
        raise SemPermissao("O painel é de pessoa.", "O seu trabalho está em `onde_estamos`.")
    vista = vista or ABRE[ator.papel]
    if vista not in NOME:
        raise NaoEncontrado("Este painel não existe.", f"Há: {', '.join(NOME.values())}.")
    if ator.papel not in PODE[vista]:
        raise SemPermissao(f"“{NOME[vista]}” não é do seu papel.", regra="R-522")
    dia = conexao.onde_estamos(banco, ator)
    da_esteira = chegou.painel(banco, ator) if vista == PUBLICACOES else {}
    perfil = PERFIL[vista]
    with db.leitura(banco) as con:
        x = _ler(con, ator, dia)
        casa = organizacao.telas(con).get(perfil, {})
        fora = {SEMANA: _semana, PUBLICACOES: _esteira, DIA: _do_dia, MEU: _meu}[vista]
        meio = fora(x, da_esteira) if vista == PUBLICACOES else fora(x)
        blocos = []
        for chave in _blocos_de(casa, perfil):
            b = BLOCOS[chave]
            if ator.papel in b.papeis:
                itens = b.ler(x)
                if itens or not b.some:
                    total = len(x.publicacoes) if chave == "publicacoes" else -1
                    blocos.append(_montar(chave, b.nome, itens, b.vazio, total))
        for lista in casa.get("listas", []):
            blocos.append(_da_lista(con, ator, lista))
        ao_lado = _montar("decidir", "Espera você", _decidir(x), BLOCOS["decidir"].vazio)
        comeco = [p for p in primeiros_dias.ver(con).values() if not p.feito]
        # com um caso ou uma publicação, o escritório já não está vazio
        passos = comeco if ator.papel in painel.PAPEIS and not x.casos else []
        # sem leitura e sem nada que tenha chegado, "nenhuma publicação" seria falsa segurança
        nunca_leu = not con.execute(
            "SELECT 1 FROM diario_fonte UNION ALL SELECT 1 FROM nota WHERE tipo = 'publicacao' "
            "LIMIT 1"
        ).fetchone()
    return {
        "eu": dia["eu"],
        "vista": vista,
        "vistas": [{"chave": v, "nome": n} for v, n in NOME.items() if ator.papel in PODE[v]],
        "frase": VAZIO if passos and nunca_leu else meio.pop("frase"),
        "meio": meio,
        "blocos": blocos,
        "decidir": ao_lado if vista == SEMANA else None,
        "passos": passos,
        "nunca_leu": nunca_leu,
        "totais": {
            "publicacoes": len(x.publicacoes),
            "decidir": len(dia["a_decidir"]) + len(dia["esperas"]) + len(dia["recados"]),
        },
        "diario_parado": dia["diario_parado"],
        "lida_em": local(agora())[11:16],
    }


def _montar(chave: str, nome: str, itens: list[Item], vazio: str, total: int = -1) -> dict:
    n = len(itens) if total < 0 else total
    return {
        "chave": chave,
        "nome": nome,
        "total": n,
        "itens": itens[:NO_BLOCO],
        "mais": max(0, len(itens) - NO_BLOCO) if chave != "lista" else max(0, n - NO_BLOCO),
        "vazio": vazio,
    }


def _da_lista(con: sqlite3.Connection, ator: Ator, lista: dict[str, Any]) -> dict[str, Any]:
    """A lista que o sócio fixou para o perfil, com o que esta pessoa pode ver."""
    try:
        f = consultas.conferir(con, ator, lista["filtro"])
    except ErroPrumo:
        return _montar("lista", lista["titulo"], [], "Esta lista usa algo que você não acompanha.")
    r = consultas.rodar(con, ator, f, por_pagina=NO_BLOCO)
    itens = [
        _item(
            _sem_prefixo(i["titulo"]),
            " · ".join(p for p in (i.get("quem"), i.get("caso")) if p),
            i.get("quando") or "",
            abre=i["id"],
            alerta=bool(i.get("atrasado")),
        )
        for i in r["itens"]
    ]
    return {**_montar("lista", lista["titulo"], itens, "Nada agora.", r["total"]), "filtro": f}


# ---------------------------------------------------------------- a semana da equipe


def _semana(x: Dados) -> dict[str, Any]:
    """Quem faz o quê em cada dia. O fatal sempre aparece no dia dele; o que venceu, em hoje."""
    inicio, agora_ = agenda.primeiro_dia(), hoje().isoformat()
    datas = [(inicio + timedelta(days=i)).isoformat() for i in range(7)]
    fim, c = datas[-1], conexao.campo
    linhas = conexao.notas(
        x.con,
        x.ator,
        f"((n.tipo = 'prazo' AND {conexao.PRAZO_ABERTO} AND ({c('data_fatal')} <= :fim "
        f"OR {c('data_interna')} <= :fim OR {c('data_inicial')} <= :fim)) "
        f"OR (n.tipo = 'tarefa' AND {c('situacao')} != 'feito' AND {c('ate_quando')} <= :fim) "
        f"OR (n.tipo = 'compromisso' AND substr({c('quando')}, 1, 10) BETWEEN :ini AND :fim))",
        {"ini": datas[0], "fim": fim},
        "n.rowid",
        5000,
    )
    gente = pessoas.listar(x.con)
    celulas: dict[str, dict[str, list[dict[str, Any]]]] = {}
    sem_conferir, vencidos, na_semana = [], [], 0
    dia_dos_vencidos = agora_ if agora_ in datas else datas[0]
    for n in linhas:
        campos, tipo = n["campos"], n["tipo"]
        quem = campos.get({"prazo": "responsavel", "tarefa": "quem"}.get(tipo, "dono")) or ""
        texto, classe, dia = _com_quem(x, n), "", ""
        if tipo == "compromisso":
            dia, classe = campos["quando"][:10], "agenda"
            hora = campos["quando"][11:16].removesuffix(":00").replace(":", "h")
            texto = f"{hora.lstrip('0')}{'' if 'h' in hora else 'h'} {n['titulo']}"
        elif tipo == "tarefa":
            dia, classe = campos["ate_quando"], "interno"
        else:
            fatal, fazer = campos["data_fatal"], contagem.data_de_trabalho(campos)
            if fatal > fim:
                dia, classe, texto = fazer, "interno", f"Deixar pronto: {texto}"
            else:
                dia = fatal
                na_semana += 1
                vencidos += [n] if fatal < agora_ else []
            if campos["situacao"] == "cadastrado" and agora_ <= fatal <= _adiante(1):
                sem_conferir.append(n)
                classe = "ja"
        if dia < dia_dos_vencidos and tipo != "compromisso":  # no sábado, a grade é a que vem
            if dia < agora_:
                classe = "ja" if tipo == "prazo" and campos["data_fatal"] < agora_ else "atrasado"
            texto, dia = f"{texto} ({dizer_dia(dia)})", dia_dos_vencidos
        if dia in datas:
            item = {"id": n["id"], "texto": texto, "classe": classe}
            celulas.setdefault(quem, {}).setdefault(dia, []).append(item)
    # os passos do primeiro dia não são trabalho do escritório: com só eles, a página ensina
    do_comeco = {z.id for z in primeiros_dias.ver(x.con).values()}
    so_trabalho = [n for n in linhas if n["id"] not in do_comeco]
    usadas = {d for dele in celulas.values() for d in dele}
    dias = [d for i, d in enumerate(datas) if i < 5 or d in usadas]
    peso = {"ja": 0, "atrasado": 1, "": 2, "agenda": 3, "interno": 4}
    pessoas_ = []
    for p in gente:
        dele = celulas.pop(p["id"], {})
        ia = p["papel"] == "agente"
        if ia and not dele:
            continue
        for itens in dele.values():
            itens.sort(key=lambda i: peso[i["classe"]])
        pessoas_.append(_linha(p["nome"], p["id"], dele, dias, ia))
    for quem, dele in celulas.items():  # saiu da equipe e deixou trabalho: não some
        pessoas_.append(_linha(x.nomes.get(quem, "Sem ninguém"), quem, dele, dias, False))
    return {
        "dias": [
            {
                "data": d,
                "rotulo": f"{agenda.DIAS_CURTOS[date.fromisoformat(d).weekday()]} {int(d[8:])}",
                "hoje": d == agora_,
            }
            for d in dias
        ],
        "pessoas": pessoas_,
        "vazia": not so_trabalho,
        "frase": _frase_da_semana(vencidos, sem_conferir, na_semana),
    }


def _linha(nome: str, ident: str, dele: dict[str, list], dias: list[str], ia: bool) -> dict:
    total = sum(map(len, dele.values()))
    return {
        "id": ident,
        "nome": nome,
        "ia": ia,
        "total": _quantos(total, "item", "itens") if total else "semana livre",
        "celulas": [
            {
                "data": d,
                "itens": dele.get(d, [])[:NA_CELULA],
                "mais": dele.get(d, [])[NA_CELULA:],
            }
            for d in dias
        ],
    }


def _frase_da_semana(vencidos: list, sem_conferir: list, na_semana: int) -> str:
    if n := len(vencidos):
        return (
            "Um prazo do tribunal venceu e segue aberto."
            if n == 1
            else (f"{n} prazos do tribunal venceram e seguem abertos.")
        )
    if n := len(sem_conferir):
        quando = dizer_dia(min(z["campos"]["data_fatal"] for z in sem_conferir))
        if n == 1:
            return f"Um prazo do tribunal vence {quando} sem conferência."
        return f"{n} prazos do tribunal vencem até {dizer_dia(_adiante(1))} sem conferência."
    if na_semana:
        verbo = "vence" if na_semana == 1 else "vencem"
        return f"{_quantos(na_semana, 'prazo', 'prazos')} do tribunal {verbo} nesta semana."
    return "Nenhum prazo do tribunal vence nesta semana."


# ---------------------------------------------------------------- as publicações


def _esteira(x: Dados, d: dict[str, Any]) -> dict[str, Any]:
    """Todas as que esperam destino, com o prazo sugerido, para validar várias de uma vez."""
    numero = {p["id"]: p["titulo"] for p in d["processos"]}
    a_distribuir = {
        n["id"]
        for n in conexao.notas(
            x.con, x.ator, f"n.tipo = 'caso' AND {conexao.campo('a_distribuir')} = 1", {}, "1", 5000
        )
    }
    montes, linhas = d["montes"], []
    for monte in ("com_voce", "duvida", "ciencia"):
        for i, p in enumerate(montes[monte]):
            datas = [
                {
                    "leitura": o["leitura"],
                    "data": o["data_fatal"],
                    "dita": f"{dizer_dia(o['data_fatal'])} ({_br(o['data_fatal'])})",
                    "conta": o["conta"],
                    "avisos": o["avisos"],
                }
                for o in p["opcoes"]
            ]
            linhas.append(
                {
                    "id": p["id"],
                    "versao": p["versao"],
                    "monte": monte,
                    "marcada": monte == "com_voce" and i < d["por_ok"],
                    "cliente": x.de_quem(p["caso_id"], "Processo não cadastrado"),
                    "caso": p["caso"] or "",
                    "caso_id": p["caso_id"],
                    "numero": numero.get(p["processo"], ""),
                    "sinal": p["sinal"],
                    "comando": comandos.do_item("publicacao", p["id"], p["caso"] or ""),
                    "porque": p["porque"],
                    "regra": p["distribuicao"].get("motivo", ""),
                    "editar_regra": "regras" in p["distribuicao"],
                    "o_que": p["o_que"],
                    "datas": datas,
                    "provavel": p["provavel"],
                    "ditas": " ou ".join(dict.fromkeys(_br(o["data"])[:5] for o in datas[:3]))
                    or (_br(p["provavel"])[:5] if p["provavel"] else ""),
                    "responsavel": p["quem"] or p["responsavel"] or "",
                    "distribuir": p["caso_id"] in a_distribuir and x.ator.papel in painel.PAPEIS,
                    "texto": p["texto"],
                    "trecho": p["trecho"],
                    "atraso": p["atraso"],
                    "aqui": bool(p["processo"]) and not p["possivel_igual"],
                }
            )
    claras, duvidas = len(montes["com_voce"]), len(montes["duvida"])
    return {
        "linhas": linhas,
        "por_ok": d["por_ok"],
        "alarme": d["alarme"],
        "advogados": distribuicao.advogados(x.con),
        "conta": [
            {"n": len(linhas), "nome": "esperam destino", "tom": ""},
            {"n": claras, "nome": "com data clara", "tom": "bom"},
            {"n": duvidas, "nome": "com dúvida", "tom": "duvida" if duvidas else ""},
            {"n": len(montes["ciencia"]), "nome": "só ciência", "tom": ""},
            {
                "n": sum(bool(z["atraso"]) for z in linhas),
                "nome": "de ontem ou antes",
                "tom": "ruim" if any(z["atraso"] for z in linhas) else "",
            },
            {"n": len(d["outros"]), "nome": "outras coisas", "tom": "", "ir": "chegou:outros"},
        ],
        "frase": _frase_das_publicacoes(claras, duvidas, len(montes["ciencia"])),
    }


def _frase_das_publicacoes(claras: int, duvidas: int, ciencia: int) -> str:
    partes = []
    if claras:
        prontas = _quantos(claras, "publicação pronta", "publicações prontas")
        partes.append(f"{prontas} para validar")
    if duvidas:
        nome = _quantos(duvidas, "publicação pede", "publicações pedem")
        partes.append(
            f"{duvidas} pede{'m' if duvidas > 1 else ''} você" if claras else f"{nome} você"
        )
    if partes:
        return ", ".join(partes) + "."
    if ciencia:
        return f"{_quantos(ciencia, 'publicação', 'publicações')} só para ciência."
    return "Nenhuma publicação espera destino."


def _br(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}"


# ---------------------------------------------------------------- o dia de todos


def _do_dia(x: Dados) -> dict[str, Any]:
    """Uma coluna por pessoa e as horas do dia. O que se sobrepõe fica lado a lado."""
    banco = db.arquivo(x.con)
    dia = agenda.listar(banco, x.ator, pessoa="escritorio", inicio=hoje().isoformat(), dias=1)
    celula = dia["dias"][0]
    fora = {q["id"]: q["fora"] for q in tempo.equipe(x.con, x.ator)}
    colunas: dict[str, dict[str, Any]] = {
        p["id"]: {"nome": p["nome"], "fora": fora.get(p["id"], ""), "itens": []}
        for p in pessoas.listar(x.con)
        if p["papel"] != "agente"
    }
    inicio, fim = 8 * 60, 18 * 60
    for c in celula["compromissos"]:
        comeca = int(c["hora"][:2]) * 60 + int(c["hora"][3:5])
        dura = min(max(int(c["duracao_min"] or 60), 30), 24 * 60 - comeca)
        inicio, fim = min(inicio, comeca // 60 * 60), max(fim, -(-(comeca + dura) // 60) * 60)
        coluna = colunas.setdefault(
            c["dono"], {"nome": x.nomes.get(c["dono"], "Sem dono"), "fora": "", "itens": []}
        )
        coluna["itens"].append(
            {
                "id": c.get("id"),
                "o_que": c["o_que"],
                "nota": c.get("local") or c.get("caso") or "",
                "hora": c["hora"],
                "tipo": c.get("tipo") or "ocupado",
                "comeca": comeca,
                "acaba": comeca + dura,
            }
        )
    for coluna in colunas.values():
        n = len(coluna["itens"])
        coluna["dito"] = coluna["fora"] or (
            _quantos(n, "compromisso", "compromissos") if n else "livre"
        )
        _lado_a_lado(coluna["itens"], inicio, fim)
    momento = local(agora())
    minuto = int(momento[11:13]) * 60 + int(momento[14:16])
    return {
        "horas": [f"{h // 60}h" for h in range(inicio, fim, 60)],
        "colunas": sorted(colunas.values(), key=lambda q: not q["itens"]),
        "agora": round((minuto - inicio) / (fim - inicio) * 100, 2)
        if inicio <= minuto <= fim
        else None,
        "agora_dito": momento[11:16].replace(":", "h"),
        "prazos": [
            {"id": p["id"], "texto": p["o_que"], "quem": p["responsavel"]}
            for p in celula["prazos"]
            if p["marca"] == "fatal"
        ],
        "frase": _frase_do_dia(celula["compromissos"], minuto),
    }


def _lado_a_lado(itens: list[dict[str, Any]], inicio: int, fim: int) -> None:
    itens.sort(key=lambda i: (i["comeca"], i["acaba"]))
    total, grupo, ate = fim - inicio, [], -1
    for i in [*itens, None]:
        if grupo and (i is None or i["comeca"] >= ate):
            trilhas: list[int] = []
            for z in grupo:
                n = next((k for k, livre in enumerate(trilhas) if livre <= z["comeca"]), None)
                if n is None:
                    n = len(trilhas)
                    trilhas.append(0)
                trilhas[n] = z["acaba"]
                z["trilha"] = n
            for z in grupo:
                z["esquerda"] = round(z["trilha"] / len(trilhas) * 100, 2)
                z["largura"] = round(100 / len(trilhas), 2)
                z["topo"] = round((z["comeca"] - inicio) / total * 100, 2)
                z["altura"] = round((z["acaba"] - z["comeca"]) / total * 100, 2)
            grupo, ate = [], -1
        if i:
            grupo.append(i)
            ate = max(ate, i["acaba"])


def _frase_do_dia(itens: list[dict[str, Any]], minuto: int) -> str:
    audiencias = [c for c in itens if c.get("tipo") == "audiencia"]
    partes = [
        f"{_quantos(len(audiencias), 'audiência', 'audiências')} hoje"
        if audiencias
        else f"{_quantos(len(itens), 'compromisso', 'compromissos')} hoje"
        if itens
        else "Ninguém tem compromisso hoje"
    ]
    faltam = [c for c in itens if int(c["hora"][:2]) * 60 + int(c["hora"][3:5]) >= minuto]
    if faltam:
        c = faltam[0]
        hora = c["hora"].replace(":", "h").removesuffix("00")
        partes.append(f"Às {hora.lstrip('0') or '0h'}, {c['dono_nome'].split()[0]}: {c['o_que']}")
    return ". ".join(partes) + "."


# ---------------------------------------------------------------- o meu trabalho


def _meu(x: Dados) -> dict[str, Any]:
    """O que a pessoa tem de fazer, na ordem de fazer, com o pé em que está cada coisa."""
    c, dia = conexao.campo, hoje().isoformat()
    semana = (hoje() + timedelta(days=7)).isoformat()
    notas = conexao.notas(
        x.con,
        x.ator,
        f"((n.tipo = 'prazo' AND {c('responsavel')} = :eu AND {conexao.PRAZO_ABERTO}) OR "
        f"(n.tipo = 'tarefa' AND {c('quem')} = :eu AND {c('situacao')} != 'feito'))",
        {},
        f"coalesce({c('data_fatal')}, {c('ate_quando')}, '9999')",
        MAX_MEUS,
    )
    linhas = []
    for n in notas:
        campos, prazo = n["campos"], n["tipo"] == "prazo"
        fatal = campos.get("data_fatal", "") if prazo else ""
        fazer = contagem.data_de_trabalho(campos) if prazo else campos.get("ate_quando") or ""
        passo = trabalho.passo(x.con, x.ator, n)
        frase = passo["passo"]
        linhas.append(
            {
                "id": n["id"],
                "titulo": _sem_prefixo(n["titulo"]),
                "tipo": "Processual" if prazo else "Interno",
                "cliente": x.de_quem(n["caso_id"]),
                "caso": n["caso"] or "",
                "fazer": fazer,
                "fazer_dito": dizer_dia(fazer) if fazer else "sem data",
                "fatal": fatal,
                "fatal_dito": dizer_dia(fatal) if fatal else "",
                "passo": frase[:1].upper() + frase[1:] if frase else "A fazer",
                "voltou": "devolvido" in frase or passo["voltou"],
                "esperando": passo["esperando"],
                "atrasado": bool(fazer) and fazer < dia,
                "venceu": bool(fatal) and fatal < dia,
                "hoje": fazer == dia,
            }
        )
    linhas.sort(key=lambda z: (not z["venceu"], z["esperando"], z["fazer"] or "9999", z["fatal"]))
    de_hoje = [z for z in linhas if z["fazer"] and z["fazer"] <= dia and not z["esperando"]]
    voltou = sum(z["voltou"] for z in linhas)
    return {
        "linhas": linhas,
        "cortou": len(notas) == MAX_MEUS,
        "conta": [
            {"n": len(de_hoje), "nome": "para hoje", "tom": "duvida" if de_hoje else ""},
            {
                "n": sum(bool(z["fazer"]) and dia < z["fazer"] <= semana for z in linhas),
                "nome": "nos próximos 7 dias",
                "tom": "",
            },
            {"n": voltou, "nome": "para corrigir", "tom": "ruim" if voltou else ""},
            {
                "n": sum(z["esperando"] for z in linhas),
                "nome": "com um colega",
                "tom": "",
            },
        ],
        "frase": _frase_do_meu(linhas, len(de_hoje)),
    }


def _frase_do_meu(linhas: list[dict[str, Any]], de_hoje: int) -> str:
    if n := sum(z["venceu"] for z in linhas):
        return (
            "Um prazo seu do tribunal venceu e segue aberto."
            if n == 1
            else (f"{n} prazos seus do tribunal venceram e seguem abertos.")
        )
    r = f"{_quantos(de_hoje, 'prazo', 'prazos')} para hoje." if de_hoje else "Nada para hoje."
    if fatais := [z["fatal"] for z in linhas if z["fatal"]]:
        r += f" O próximo do tribunal vence {dizer_dia(min(fatais))}."
    return r


# ---------------------------------------------------------------- o item, ao lado


def ao_lado(banco: Path, ator: Ator, nota_id: str) -> dict[str, Any]:
    """O que se precisa para resolver sem sair do painel. Só o que a pessoa pode ver."""
    with db.leitura(banco) as con:
        linha = caderno.nota_visivel(con, ator, nota_id)
        campos, nomes = json.loads(linha["campos_json"]), pessoas.nomes(con)
        n = {**dict(linha), "campos": campos}
        tipo, caso_id = linha["tipo"], linha["caso_id"]
        caso = _titulo_visivel(con, ator, caso_id if caso_id != nota_id else None)
        numero = _titulo_visivel(con, ator, campos.get("processo"))
        pares = [
            ("Cliente", caderno.cliente_do_caso(con, ator, caso_id)),
            ("Caso", caso),
            ("Processo", numero),
        ]
        quem = campos.get("responsavel") or campos.get("quem") or campos.get("dono")
        pares.append(("Com", nomes.get(quem, "")))
        if tipo == "prazo":
            fatal, fazer = campos["data_fatal"], contagem.data_de_trabalho(campos)
            pares.append(("Possível fatal", f"{dizer_dia(fatal)} ({_br(fatal)})"))
            if fazer != fatal:
                pares.append(("Deixar pronto", f"{dizer_dia(fazer)} ({_br(fazer)})"))
        elif tipo == "compromisso":
            q = campos["quando"]
            pares += [("Quando", f"{dizer_dia(q)}, {q[11:16]}"), ("Onde", campos.get("local"))]
        elif campos.get("ate_quando"):
            ate = campos["ate_quando"]
            pares.append(("Até", f"{dizer_dia(ate)} ({_br(ate)})"))
        trabalhavel = tipo in ("prazo", "tarefa")
        parcial = progresso.ultimo(con, nota_id) if trabalhavel else None
        passo = trabalho.passo(con, ator, n)["passo"] if trabalhavel else ""
        conferir = tipo == "prazo" and trabalho.confere_a_data(con, ator, nota_id, campos)
        teor = _titulo_visivel(con, ator, campos.get("publicacao"), "$.teor")
        eventos = contexto._eventos(con, ator, caso_id or nota_id, 40)
    return {
        "id": nota_id,
        "tipo": tipo,
        "processo": campos.get("processo") if numero else "",
        "comando": comandos.do_item(tipo, nota_id, _sem_prefixo(linha["titulo"])),
        "titulo": _sem_prefixo(linha["titulo"]),
        "pares": [{"nome": a, "valor": b} for a, b in pares if b],
        "passo": passo[:1].upper() + passo[1:],
        "texto": re.sub(r"[#*`]", "", linha["corpo_md"] or "").strip()[:1500],
        "conta": campos.get("memoria_calculo") or "",
        "teor": teor or (campos.get("teor") or ""),
        "conferir": conferir,
        "feito": tipo == "tarefa" and campos.get("situacao") != "feito" and ator.escopo == "total",
        "trabalho": trabalhavel,
        "progresso": parcial,
        "historico": _historico(eventos),
    }


def _titulo_visivel(
    con: sqlite3.Connection, ator: Ator, nota_id: str | None, caminho: str = ""
) -> str:
    if not nota_id:
        return ""
    clausula, p = clausula_visivel(ator)
    o_que = f"json_extract(n.campos_json, '{caminho}')" if caminho else "n.titulo"
    x = con.execute(
        f"SELECT {o_que} AS t FROM nota n WHERE n.id = :nota AND {clausula}", {**p, "nota": nota_id}
    ).fetchone()
    return (x["t"] or "") if x else ""


def _historico(eventos: list[dict[str, Any]], limite: int = 6) -> list[dict[str, str]]:
    """Os últimos fatos do caso, um por linha, sem repetir a mesma ação sobre a mesma nota."""
    r, vistos = [], set()
    for e in eventos:
        if (e["id"], e["acao"]) in vistos:
            continue
        vistos.add((e["id"], e["acao"]))
        r.append(
            {
                "o_que": _sem_prefixo(e["titulo"]),
                "quem": f"{e['quem']} {e['acao'].replace('_', ' ')}, {_foi(e['quando'])}",
            }
        )
    return r[:limite]
