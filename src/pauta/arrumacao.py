"""Arrumar o cadastro: achar repetidos, juntar e corrigir vários de uma vez (R-155 a R-157).

Quem acha é o servidor, sempre do mesmo jeito e sem IA. A IA ou um script propõe, o ensaio roda a
gravação de verdade numa cópia do banco, a pessoa vê e confirma, e tudo tem volta. Só mexe em
cadastro: prazo, agenda, tarefa e quem cuida de cada caso ficam fora.
"""

import json
import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from pauta import caderno, catalogo, db, organizacao, pessoas
from pauta.acesso import Ator, clausula_visivel, exigir_escrita, pode_escrever
from pauta.colunas import digitos
from pauta.erros import Conflito, ErroPauta, Invalido, NaoEncontrado, SemPermissao
from pauta.ids import novo_id
from pauta.pessoas import normalizar
from pauta.relogio import agora

# na ordem em que se juntam: o caso exige o mesmo cliente, o processo exige o mesmo caso
JUNTAVEIS = ("cliente", "contato", "caso", "processo")
CADASTRO = (*JUNTAVEIS, "lead")
MAX_ITENS = 1_000
MAX_GRUPOS = 50
MAX_VALORES = 12
# texto livre que cada um escreve de um jeito
CERTOS = ("mesmo CPF ou CNPJ", "mesmo número")
A_PADRONIZAR = (
    ("caso", "area"),
    ("processo", "orgao"),
    ("processo", "sistema"),
    ("contato", "qualificacao"),
    ("contato", "cidade"),
)
VAZIOS = (
    ("cliente", "cpf_cnpj", "cliente sem CPF ou CNPJ", "clientes sem CPF ou CNPJ"),
    ("caso", "area", "caso sem área", "casos sem área"),
    ("processo", "orgao", "processo sem órgão", "processos sem órgão"),
)
NOMES = {
    "cpf_cnpj": "CPF ou CNPJ",
    "ajuizado_em": "ajuizado em",
    "andamento_em": "data do andamento",
    "orgao": "órgão",
    "area": "área",
    "situacao": "situação",
    "responsavel": "responsável",
    "numero": "número",
    "titulo": "título",
    "lead_origem": "contato de origem",
    "proxima_revisao": "próxima revisão",
    "com_quem": "com quem está",
    "qualificacao": "qualificação",
}
_SUFIXO = re.compile(r"\b(ltda|me|epp|eireli|mei|s a|sa|cia|limitada)\b")


# ---------------------------------------------------------------- achar


def _cadastros(con: sqlite3.Connection, ator: Ator) -> dict[str, dict[str, Any]]:
    clausula, p = clausula_visivel(ator)
    tipos = ", ".join(f"'{t}'" for t in CADASTRO)
    return {
        x["id"]: {**dict(x), "campos": json.loads(x["campos_json"])}
        for x in con.execute(
            f"SELECT n.id, n.tipo, n.titulo, n.caso_id, n.campos_json, n.sigiloso, n.criada_em "
            f"FROM nota n WHERE n.tipo IN ({tipos}) AND n.visibilidade = 'escritorio' "
            f"AND {clausula} ORDER BY n.criada_em, n.rowid",
            p,
        )
    }


def nome_do(campo: str) -> str:
    return NOMES.get(campo, campo.replace("_", " "))


def nome_limpo(nome: str) -> str:
    """'Construtora Sol Ltda.' e 'CONSTRUTORA SOL LTDA - ME' são o mesmo nome."""
    t = re.sub(r"[^a-z0-9]+", " ", normalizar(nome))
    return " ".join(_SUFIXO.sub(" ", t).split()) or t.strip()


def _numero(texto: str) -> str:
    d = digitos(texto)
    return d if len(d) == 20 else normalizar(texto)


def _chaves(n: dict[str, Any]) -> list[tuple[str, str]]:
    """(o que é igual, valor), da prova mais forte à mais fraca."""
    c = n["campos"]
    if n["tipo"] == "processo":
        return [("mesmo número", _numero(c["numero"]))]
    if n["tipo"] == "caso":
        return [("mesmo cliente e título", f"{c['cliente']} {nome_limpo(c['titulo'])}")]
    nome = ("mesmo nome", nome_limpo(c["nome"]))
    if c.get("cpf_cnpj"):
        doc = re.sub(r"[^0-9A-Z]", "", c["cpf_cnpj"].upper())
        return [("mesmo CPF ou CNPJ", doc), nome]
    return [nome]


def _documento(c: dict[str, Any]) -> str:
    return re.sub(r"[^0-9A-Z]", "", str(c.get("cpf_cnpj") or "").upper())


def _parecem(a: dict[str, Any], b: dict[str, Any], numeros: dict[str, set[str]]) -> bool:
    """Nome igual não basta quando há prova do contrário."""
    x, y = a["campos"], b["campos"]
    if a["tipo"] == "caso":
        x, y = numeros.get(a["id"], set()), numeros.get(b["id"], set())
        return not (x and y and not x & y) and not (a["sigiloso"] or b["sigiloso"])
    if a["tipo"] == "contato":
        if x["papel"] != y["papel"]:
            return False
        if (
            x.get("cidade")
            and y.get("cidade")
            and normalizar(x["cidade"]) != normalizar(y["cidade"])
        ):
            return False
    return not (_documento(x) and _documento(y) and _documento(x) != _documento(y))


def _achar(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    notas = _cadastros(con, ator)
    usos = Counter(
        {
            x["destino_id"]: x["n"]
            for x in con.execute(
                "SELECT destino_id, count(*) AS n FROM vinculo GROUP BY destino_id"
            )
        }
    )
    diferentes = {frozenset((x["a"], x["b"])) for x in con.execute("SELECT a, b FROM nao_repetida")}
    numeros: dict[str, set[str]] = {}
    por_chave: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for n in notas.values():
        if n["tipo"] == "processo":
            numeros.setdefault(n["caso_id"], set()).add(_numero(n["campos"]["numero"]))
        if n["tipo"] in JUNTAVEIS and pode_escrever(ator, n["tipo"]):
            for motivo, valor in _chaves(n):
                if valor:
                    por_chave.setdefault((n["tipo"], motivo, valor), []).append(n)
    ja: set[str] = set()
    grupos = []
    for (tipo, motivo, _), lista in sorted(
        por_chave.items(), key=lambda kv: kv[0][1] not in CERTOS
    ):
        lista = [n for n in lista if n["id"] not in ja]
        if len(lista) < 2:
            continue
        # fica o mais usado; no empate, o mais completo; depois, o mais antigo
        fica = max(lista, key=lambda n: (usos[n["id"]], len(n["campos"])))
        saem = [
            n
            for n in lista
            if n is not fica
            and frozenset((n["id"], fica["id"])) not in diferentes
            and _parecem(fica, n, numeros)
        ]
        if not saem:
            continue
        ja |= {fica["id"], *(n["id"] for n in saem)}
        pares, aviso = [], ""
        for n in saem:
            if tipo == "processo" and n["caso_id"] != fica["caso_id"]:
                a, b = notas.get(fica["caso_id"]), notas.get(n["caso_id"])
                if not a or not b or a["sigiloso"] or b["sigiloso"]:
                    aviso = "Estão em casos diferentes, e um deles é sigiloso: decida com um sócio."
                    continue
                if a["campos"]["cliente"] != b["campos"]["cliente"]:
                    aviso = (
                        "Estão em casos de clientes diferentes. Pode ser um processo com dois "
                        "clientes, ou o mesmo cliente cadastrado duas vezes."
                    )
                    continue
                pares.append([a["id"], b["id"]])
            pares.append([fica["id"], n["id"]])
        grupos.append(
            {
                "tipo": tipo,
                "motivo": motivo,
                "certo": motivo in CERTOS,
                "notas": [_resumo(n, notas) for n in (fica, *saem)],
                "pares": pares,
                "entre": [[fica["id"], n["id"]] for n in saem],
                "aviso": aviso,
            }
        )
    return sorted(grupos, key=lambda g: (not g["certo"], JUNTAVEIS.index(g["tipo"])))


def _resumo(n: dict[str, Any], notas: dict[str, dict[str, Any]]) -> dict[str, Any]:
    c = n["campos"]
    caso = notas.get(n["caso_id"]) if n["tipo"] == "processo" else None
    detalhes = [c.get(k) for k in ("cpf_cnpj", "telefone", "email", "contato", "cidade", "area")]
    return {
        "id": n["id"],
        "titulo": n["titulo"],
        "detalhe": " · ".join(filter(None, [*detalhes, caso and f"caso {caso['titulo']}"])),
        "criada_em": n["criada_em"][:10],
    }


def ver(banco: Path, ator: Ator) -> dict[str, Any]:
    """O que há para arrumar no que a pessoa enxerga."""
    with db.leitura(banco) as con:
        grupos = _achar(con, ator)
        notas = list(_cadastros(con, ator).values())
        casa = organizacao.da_casa(con, ator)
        clausula = "" if ator.papel == "socio" else "AND a.pessoa_id = :eu"
        feitas = [
            _legivel(x)
            for x in con.execute(
                "SELECT a.*, p.nome AS quem FROM arrumacao a JOIN pessoa p ON p.id = a.pessoa_id "
                f"WHERE a.situacao IN ('espera', 'feita') {clausula} "
                "ORDER BY a.situacao = 'espera' DESC, a.criada_em DESC, a.rowid DESC LIMIT 10",
                {"eu": ator.pessoa_id},
            )
        ]
    valores = []
    for tipo, campo in A_PADRONIZAR:
        conta = Counter(n["campos"].get(campo) for n in notas if n["tipo"] == tipo)
        conta.pop(None, None)
        if len(conta) > 1:
            valores.append(
                {
                    "campo": f"{tipo}.{campo}",
                    "valores": conta.most_common(MAX_VALORES),
                    "mais": max(0, len(conta) - MAX_VALORES),
                }
            )
    vazios = []
    for tipo, campo, um, varios in VAZIOS:
        quantos = sum(n["tipo"] == tipo and not n["campos"].get(campo) for n in notas)
        if quantos:
            vazios.append(f"{quantos} {um if quantos == 1 else varios}")
    if casa and (sem := _sem_pasta(notas)):
        vazios.append(f"{len(sem)} caso(s) ativo(s) sem a pasta anotada: {', '.join(sem[:5])}")
    return {
        "repetidos": grupos[:MAX_GRUPOS],
        "total_repetidos": len(grupos),
        "valores": valores,
        "vazios": vazios,
        "arrumacoes": feitas,
    }


def parecidos(banco: Path, ator: Ator, nota_id: str) -> list[str]:
    """Na hora de cadastrar: avisa que já existe um igual, antes de o segundo ganhar vida."""
    with db.leitura(banco) as con:
        if pessoas.so_os_seus(con, ator) and _ja_existe_longe(con, ator, nota_id):
            return [
                "O escritório já tem este cadastro, em um caso que você não acompanha. Fale com um "
                "sócio ou com a controladoria: eles incluem você no caso ou juntam os dois."
            ]
        for g in _achar(con, ator):
            ids = [n["id"] for n in g["notas"]]
            if nota_id in ids:
                outro = next(n for n in g["notas"] if n["id"] != nota_id)
                return [
                    f"Já existe {outro['titulo']} ({outro['id']}), com o {g['motivo']}. Se for o "
                    "mesmo, dá para juntar os dois cadastros."
                ]
    return []


def _sem_pasta(notas: list[dict[str, Any]]) -> list[str]:
    """Casos ativos que ninguém ligou a uma pasta, nem pelo cliente (R-196)."""
    com = {n["id"] for n in notas if n["tipo"] == "cliente" and n["campos"].get("pasta")}
    return [
        n["titulo"]
        for n in notas
        if n["tipo"] == "caso"
        and n["campos"].get("situacao") == "ativo"
        and not n["campos"].get("pasta")
        and n["campos"]["cliente"] not in com
    ]


def _ja_existe_longe(con: sqlite3.Connection, ator: Ator, nota_id: str) -> bool:
    """O mesmo CPF, CNPJ ou número de processo num cadastro que a pessoa não vê (R-194).

    Nome igual não conta, para ninguém descobrir clientes digitando nomes; ligado a caso sigiloso,
    só o sócio fica sabendo, em `arrumar`."""
    nova = con.execute("SELECT tipo, campos_json FROM nota WHERE id = ?", (nota_id,)).fetchone()
    if nova["tipo"] not in ("cliente", "processo"):
        return False
    prova = (lambda c: _numero(c["numero"])) if nova["tipo"] == "processo" else _documento
    dela = prova(json.loads(nova["campos_json"]))
    clausula, p = clausula_visivel(ator)
    return bool(dela) and any(
        prova(json.loads(x["campos_json"])) == dela
        for x in con.execute(
            "SELECT n.campos_json FROM nota n LEFT JOIN nota k ON k.id = n.caso_id "
            "WHERE n.tipo = :tipo AND n.arquivada = 0 AND n.visibilidade = 'escritorio' "
            "AND coalesce(k.sigiloso, 0) = 0 AND NOT EXISTS (SELECT 1 FROM vinculo v "
            "JOIN nota c ON c.id = v.origem_id WHERE v.destino_id = n.id AND c.sigiloso = 1) "
            f"AND NOT coalesce({clausula}, 0)",
            {**p, "tipo": nova["tipo"]},
        )
    )


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    n = sum(g["certo"] and bool(g["pares"]) for g in _achar(con, ator))
    if not n:
        return []
    return [
        f"{n} {'cadastro repetido' if n == 1 else 'cadastros repetidos'}, com o mesmo CPF, CNPJ ou "
        "número. Peça à sua IA: “arruma os cadastros repetidos”."
    ]


def marcar_diferentes(banco: Path, ator: Ator, pares: list[list[str]]) -> dict[str, Any]:
    _so_gente(ator)
    with db.transacao(banco) as con:
        for a, b in _pares(pares):
            tipos = {caderno.nota_visivel(con, ator, x)["tipo"] for x in (a, b)}
            for t in tipos:
                exigir_escrita(ator, t)
            a, b = sorted((a, b))
            con.execute(
                "INSERT OR IGNORE INTO nao_repetida VALUES (?, ?, ?, ?)",
                (a, b, ator.pessoa_id, agora()),
            )
    return {"mensagem": "Anotado: são diferentes. Não aparecem mais como repetidos."}


# ---------------------------------------------------------------- propor, fazer e desfazer


def _so_gente(ator: Ator) -> None:
    if ator.papel == "agente" or ator.escopo != "total":
        raise SemPermissao("Quem arruma o cadastro é uma pessoa da equipe.", regra="R-156")


def _pares(pares: Any) -> list[tuple[str, str]]:
    if not isinstance(pares, list) or not all(
        isinstance(p, list | tuple) and len(p) == 2 and all(isinstance(x, str) for x in p)
        for p in pares
    ):
        raise Invalido("Cada par tem dois ids: o que fica e o que sai.")
    return [(p[0], p[1]) for p in pares]


def propor(
    banco: Path,
    ator: Ator,
    juntar: list[list[str]] | None = None,
    trocar: dict[str, dict[str, Any]] | None = None,
    mudar: list[dict[str, Any]] | None = None,
    origem: str = "conversa",
) -> dict[str, Any]:
    """Ensaia numa cópia do banco e guarda o pedido. Nada muda até `fazer`.

    `trocar` corrige um valor em todos os cadastros: {"caso.area": {"trabalho": "Trabalhista"}}.
    `mudar` corrige um a um: [{"id": ..., "campos": {...}}].
    """
    _so_gente(ator)
    pedido = {"juntar": _pares(juntar or []), "mudar": _mudancas(mudar)}
    with db.leitura(banco) as con:
        pedido["mudar"] += _expandir(con, ator, trocar or {})
    if len(pedido["juntar"]) + len(pedido["mudar"]) > MAX_ITENS:
        raise Invalido(f"São mais de {MAX_ITENS} itens de uma vez.", "Divida em partes.")
    if not pedido["juntar"] and not pedido["mudar"]:
        raise Invalido("Não há nada a mudar.", "Confira os ids e os valores atuais.")
    return _guardar(banco, ator, pedido, origem)


def _mudancas(mudar: Any) -> list[dict[str, Any]]:
    mudar = mudar or []
    if not isinstance(mudar, list) or not all(
        isinstance(m, dict) and isinstance(m.get("id"), str) and isinstance(m.get("campos"), dict)
        for m in mudar
    ):
        raise Invalido("Cada mudança tem `id` e `campos`.")
    return [{"id": m["id"], "campos": m["campos"]} for m in mudar]


def _expandir(con: sqlite3.Connection, ator: Ator, trocar: Any) -> list[dict[str, Any]]:
    por_nota: dict[str, dict[str, Any]] = {}
    if not isinstance(trocar, dict):
        raise Invalido('Use {"tipo.campo": {"de": "para"}}.')
    notas = _cadastros(con, ator).values() if trocar else ()
    for alvo, regras in trocar.items():
        tipo, _, campo = str(alvo).partition(".")
        if tipo not in CADASTRO or not isinstance(regras, dict):
            raise Invalido(
                f"Não sei trocar “{alvo}”.", 'Use {"tipo.campo": {"de": "para"}}, de um cadastro.'
            )
        if campo not in catalogo.tipo(tipo).schema["properties"]:
            raise Invalido(f"{tipo} não tem o campo “{campo}”.")
        for n in notas:
            atual = n["campos"].get(campo)
            troca = n["tipo"] == tipo and isinstance(atual, str) and atual in regras
            if troca and regras[atual] != atual:
                por_nota.setdefault(n["id"], {})[campo] = regras[atual]
    return [{"id": i, "campos": c} for i, c in por_nota.items()]


def _guardar(banco: Path, ator: Ator, pedido: dict[str, Any], origem: str) -> dict[str, Any]:
    with db.copia_descartavel(banco) as copia:
        resultado = _Passos(copia, ator).rodar(pedido)
    i = novo_id("arr")
    with db.transacao(banco) as con:
        con.execute(
            "INSERT INTO arrumacao (id, origem, pedido, resultado, pessoa_id, criada_em) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (i, origem, _json(pedido), _json(resultado), ator.pessoa_id, agora()),
        )
        return _legivel(_ler(con, ator, i))


def _json(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False)


def _ler(con: sqlite3.Connection, ator: Ator, i: str, situacao: str | None = None) -> sqlite3.Row:
    x = con.execute(
        "SELECT a.*, p.nome AS quem FROM arrumacao a JOIN pessoa p ON p.id = a.pessoa_id "
        "WHERE a.id = ?",
        (i,),
    ).fetchone()
    if not x or (x["pessoa_id"] != ator.pessoa_id and ator.papel != "socio"):
        raise NaoEncontrado("Não encontrei esta arrumação.", "Veja as abertas em `arrumar`.")
    if situacao and x["situacao"] != situacao:
        raise Conflito(
            {
                "espera": "Isto ainda não foi feito.",
                "feita": "Isto já foi feito.",
                "desfeita": "Isto já foi desfeito.",
                "descartada": "Isto foi descartado.",
            }[x["situacao"]]
        )
    return x


def _legivel(x: sqlite3.Row) -> dict[str, Any]:
    r = json.loads(x["resultado"])
    return {
        "id": x["id"],
        "origem": x["origem"],
        "quem": x["quem"],
        "situacao": x["situacao"],
        "criada_em": x["criada_em"][:10],
        "resumo": dizer(r),
        **r,
    }


def dizer(r: dict[str, Any]) -> str:
    partes = []
    if n := len(r["juntar"]):
        partes.append(f"{n} {'repetido' if n == 1 else 'repetidos'} a menos")
    if n := len(r["mudar"]):
        partes.append(f"{n} {'cadastro corrigido' if n == 1 else 'cadastros corrigidos'}")
    if n := len(r["fora"]):
        partes.append(f"{n} de fora")
    return ", ".join(partes) or "nada mudou"


class _Mudou(Exception):
    pass


def fazer(banco: Path, ator: Ator, i: str) -> dict[str, Any]:
    """Grava o que foi ensaiado. Se o resultado não seria o mesmo, ensaia de novo e pede o ok."""
    _so_gente(ator)
    try:
        with db.transacao(banco) as con:
            x = _ler(con, ator, i, "espera")
            passos = _Passos(con, ator, i)
            r = passos.rodar(json.loads(x["pedido"]))
            if not r["juntar"] and not r["mudar"]:
                raise Invalido("Nada disto pode ser feito.", "Veja os motivos.")
            if json.loads(_json(r)) != json.loads(x["resultado"]):
                raise _Mudou
            _concluir(con, ator, i, x["origem"], r)
    except _Mudou:
        with db.copia_descartavel(banco) as copia:
            r = _Passos(copia, ator).rodar(json.loads(x["pedido"]))
        with db.transacao(banco) as con:
            con.execute("UPDATE arrumacao SET resultado = ? WHERE id = ?", (_json(r), i))
        raise Conflito(
            "O cadastro mudou desde o ensaio, e o resultado não seria o que você viu.",
            "Nada foi gravado. Já ensaiei de novo: veja como ficaria e confirme outra vez.",
            regra="R-156",
        ) from None
    return {"id": i, **r, "mensagem": f"Pronto: {dizer(r)}. Dá para desfazer."}


def _concluir(con: sqlite3.Connection, ator: Ator, i: str, origem: str, r: dict[str, Any]) -> None:
    con.execute(
        "UPDATE arrumacao SET situacao = 'feita', feita_em = ?, resultado = ? WHERE id = ?",
        (agora(), _json(r), i),
    )
    caderno.evento(
        con, ator, "arrumou o cadastro", None, depois={"arrumacao": i, "o_que": dizer(r)}
    )


def completar(
    banco: Path, ator: Ator, itens: list[dict[str, Any]], sistema: str, origem: str
) -> dict[str, Any]:
    """Dado público que preenche o vazio ou renova o que veio da mesma fonte: não pede ok.

    O que alguém escreveu no Pauta não muda; volta em `diferencas` para a pessoa decidir (R-154).
    """
    i = novo_id("arr")
    with db.transacao(banco) as con:
        con.execute(
            "INSERT INTO arrumacao (id, origem, pedido, resultado, pessoa_id, criada_em) "
            "VALUES (?, ?, '{}', '{}', ?, ?)",
            (i, origem, ator.pessoa_id, agora()),
        )
        r = _Passos(con, ator, i).completar(itens, sistema)
        if r["mudar"]:
            _concluir(con, ator, i, origem, r)
        else:
            con.execute("DELETE FROM arrumacao_item WHERE arrumacao_id = ?", (i,))
            con.execute("DELETE FROM arrumacao WHERE id = ?", (i,))
    return {**r, "id": i if r["mudar"] else None}


def descartar(banco: Path, ator: Ator, i: str) -> dict[str, Any]:
    with db.transacao(banco) as con:
        _ler(con, ator, i, "espera")
        con.execute("UPDATE arrumacao SET situacao = 'descartada' WHERE id = ?", (i,))
    return {"id": i, "mensagem": "Descartado. Nada mudou."}


def desfazer(banco: Path, ator: Ator, i: str) -> dict[str, Any]:
    """Devolve cada campo ao que era. O que alguém mudou depois fica como está."""
    _so_gente(ator)
    ficaram: dict[str, None] = {}
    with db.transacao(banco) as con:
        _ler(con, ator, i, "feita")
        for x in con.execute(
            "SELECT * FROM arrumacao_item WHERE arrumacao_id = ? ORDER BY id DESC", (i,)
        ).fetchall():
            if not _voltar(con, ator, x):
                titulo = con.execute(
                    "SELECT titulo FROM nota WHERE id = ?", (x["nota_id"],)
                ).fetchone()["titulo"]
                ficaram[titulo] = None
        con.execute("UPDATE arrumacao SET situacao = 'desfeita' WHERE id = ?", (i,))
        caderno.evento(con, ator, "desfez a arrumação", None, depois={"arrumacao": i})
    mensagem = "Desfeito: voltou como estava."
    if ficaram:
        mensagem = f"Desfeito, menos o que alguém já mudou depois: {', '.join([*ficaram][:5])}."
    return {"id": i, "mensagem": mensagem}


def _voltar(con: sqlite3.Connection, ator: Ator, x: sqlite3.Row) -> bool:
    nota = con.execute("SELECT * FROM nota WHERE id = ?", (x["nota_id"],)).fetchone()
    antes, depois = json.loads(x["antes"]), json.loads(x["depois"])
    if "ligacoes" in antes:
        _voltar_ligacoes(con, ator, nota["id"], depois["fica"], antes["ligacoes"])
        return True
    if "externa" in antes:
        chave = (antes["sistema"], nota["id"])
        con.execute("DELETE FROM nota_externa WHERE sistema = ? AND nota_id = ?", chave)
        if antes["externa"]:
            con.execute(
                "INSERT INTO nota_externa (sistema, nota_id, tipo, campos) VALUES (?, ?, ?, ?)",
                (*chave, nota["tipo"], antes["externa"]),
            )
        return True
    atuais = json.loads(nota["campos_json"])
    volta = {c: v for c, v in antes["campos"].items() if atuais.get(c) == depois["campos"].get(c)}
    inteiro = len(volta) == len(antes["campos"])
    corpo = None
    if "corpo_md" in antes:
        if nota["corpo_md"] == depois["corpo_md"]:
            corpo = antes["corpo_md"]
        else:
            inteiro = False
    if volta or corpo is not None:
        caderno.regravar(con, ator, nota["id"], volta, "desfez a arrumação", corpo)
    return inteiro


def _voltar_ligacoes(
    con: sqlite3.Connection, ator: Ator, sai: str, fica: str, x: dict[str, Any]
) -> None:
    con.execute("UPDATE nota SET arquivada = 0, atualizada_em = ? WHERE id = ?", (agora(), sai))
    con.executemany(
        "UPDATE nota SET caso_id = ? WHERE id = ? AND caso_id = ?",
        [(sai, i, fica) for i in x["do_caso"]],
    )
    con.executemany(
        "DELETE FROM vinculo WHERE origem_id = ? AND destino_id = ? AND rotulo = ? "
        "AND automatico = 0",
        x["vinculos"],
    )
    con.executemany(
        "UPDATE link SET parametros = replace(parametros, ?, ?) WHERE hash = ?",
        [(fica, sai, h) for h in x["links"]],
    )
    con.executemany(
        "UPDATE nota_externa SET nota_id = ? WHERE sistema = ? AND nota_id = ?",
        [(sai, s, fica) for s in x["sistemas"]],
    )
    caderno.evento(con, ator, "voltou do arquivo", sai)


# ---------------------------------------------------------------- os passos


class _Passos:
    """Aplica um pedido numa transação aberta. O ensaio e a gravação passam por aqui."""

    def __init__(self, con: sqlite3.Connection, ator: Ator, arrumacao: str | None = None) -> None:
        self.con, self.ator, self.id = con, ator, arrumacao
        self.juntar: list[dict[str, Any]] = []
        self.mudar: list[dict[str, Any]] = []
        self.fora: list[dict[str, Any]] = []

    def rodar(self, pedido: dict[str, Any]) -> dict[str, Any]:
        for fica, sai in sorted(pedido["juntar"], key=self._ordem):
            self._um(sai, self._juntar, fica, sai)
        for m in pedido["mudar"]:
            self._um(m["id"], self._mudar, m["id"], m["campos"])
        return {"juntar": self.juntar, "mudar": self.mudar, "fora": self.fora}

    def completar(self, itens: list[dict[str, Any]], sistema: str) -> dict[str, Any]:
        self.diferencas: list[dict[str, Any]] = []
        for x in itens:
            self._um(x["id"], self._completar, x["id"], x["campos"], sistema)
        r = {"juntar": [], "mudar": self.mudar, "fora": self.fora}
        return {**r, "diferencas": self.diferencas}

    def _ordem(self, par: tuple[str, str]) -> int:
        x = self.con.execute("SELECT tipo FROM nota WHERE id = ?", (par[1],)).fetchone()
        return JUNTAVEIS.index(x["tipo"]) if x and x["tipo"] in JUNTAVEIS else 9

    def _um(self, qual: str, f: Any, *args: Any) -> None:
        """Um item recusado não leva os outros junto, e não fica pela metade."""
        self.con.execute("SAVEPOINT item")
        try:
            f(*args)
        except ErroPauta as erro:
            self.con.execute("ROLLBACK TO item")
            try:
                titulo = caderno.nota_visivel(self.con, self.ator, qual)["titulo"]
            except NaoEncontrado:
                titulo = qual
            self.fora.append(
                {"titulo": titulo, "motivo": erro.mensagem, "como": erro.proximo_passo}
            )
        self.con.execute("RELEASE item")

    def _anotar(self, nota_id: str, antes: dict[str, Any], depois: dict[str, Any]) -> None:
        if self.id:
            self.con.execute(
                "INSERT INTO arrumacao_item (arrumacao_id, nota_id, antes, depois) "
                "VALUES (?, ?, ?, ?)",
                (self.id, nota_id, _json(antes), _json(depois)),
            )

    def _dizer(self, valor: Any) -> str:
        """Id vira nome, se a pessoa pode ver."""
        if isinstance(valor, dict):
            return ", ".join(f"{k}: {v}" for k, v in valor.items())
        if not isinstance(valor, str):
            return str(valor)
        if valor.startswith("pes_"):
            return pessoas.nomes(self.con).get(valor, "alguém")
        if re.fullmatch(r"[a-z]+_[0-9a-f]{8}", valor):
            try:
                return caderno.nota_visivel(self.con, self.ator, valor)["titulo"]
            except NaoEncontrado:
                return "outro registro"
        return valor

    # ---- corrigir campos

    def _mudar(self, nota_id: str, campos: dict[str, Any]) -> None:
        linha = caderno.nota_visivel(self.con, self.ator, nota_id)
        t = catalogo.tipo(linha["tipo"])
        if t.nome not in CADASTRO:
            raise Invalido(
                f"{t.nome} não se muda em lote: é trabalho ou registro de alguém.",
                "Mude um de cada vez.",
                regra="R-156",
            )
        refs = {r.campo for r in t.refs} | {"sigiloso"}
        if presos := sorted(refs & set(campos)):
            raise Invalido(
                f"Não mudo em lote: {', '.join(presos)}.",
                "Quem cuida, quem vê e a que caso pertence se decide um a um.",
                regra="R-156",
            )
        antes = json.loads(linha["campos_json"])
        caderno.aplicar_mudanca(self.con, self.ator, linha, campos, acao="arrumou", avisar=False)
        self._mudou(linha["id"], linha["titulo"], antes, campos)

    def _mudou(
        self, nota_id: str, titulo: str, antes: dict[str, Any], campos: dict[str, Any]
    ) -> None:
        mudou = {c: v for c, v in campos.items() if antes.get(c) != v}
        if not mudou:
            return
        self._anotar(nota_id, {"campos": {c: antes.get(c) for c in mudou}}, {"campos": mudou})
        self.mudar.append(
            {
                "titulo": titulo,
                "campos": [
                    {
                        "campo": nome_do(c),
                        "de": self._dizer(antes.get(c) or "vazio"),
                        "para": self._dizer(v or "vazio"),
                    }
                    for c, v in mudou.items()
                ],
            }
        )

    def _completar(self, nota_id: str, novos: dict[str, Any], sistema: str) -> None:
        linha = caderno.nota_visivel(self.con, self.ator, nota_id)
        exigir_escrita(self.ator, linha["tipo"])
        t = catalogo.tipo(linha["tipo"])
        atuais = json.loads(linha["campos_json"])
        x = self.con.execute(
            "SELECT campos FROM nota_externa WHERE sistema = ? AND nota_id = ?", (sistema, nota_id)
        ).fetchone()
        veio = json.loads(x["campos"]) if x else {}
        muda = {}
        for campo, valor in novos.items():
            atual = atuais.get(campo)
            if atual == valor or (
                isinstance(atual, str) and normalizar(atual) == normalizar(valor)
            ):
                continue
            if atual is None or atual == veio.get(campo) or campo in t.protegidos:
                muda[campo] = valor
            elif veio.get(campo) != valor:  # a mesma divergência se conta uma vez só
                self.diferencas.append(
                    {"titulo": linha["titulo"], "campo": nome_do(campo), "aqui": atual, "la": valor}
                )
        if novos != veio:
            if muda:
                antes = {"externa": x["campos"] if x else None, "sistema": sistema}
                self._anotar(nota_id, antes, {})
            self.con.execute(
                "INSERT INTO nota_externa (sistema, nota_id, tipo, campos) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (sistema, nota_id) DO UPDATE SET campos = excluded.campos",
                (sistema, nota_id, linha["tipo"], _json(novos)),
            )
        if muda:
            caderno.aplicar_mudanca(
                self.con,
                self.ator,
                linha,
                muda,
                liberar=tuple(t.protegidos),
                acao=f"completou pelo {sistema}",
                avisar=False,
            )
            self._mudou(nota_id, linha["titulo"], atuais, muda)

    # ---- juntar dois num só

    def _juntar(self, fica_id: str, sai_id: str) -> None:
        if fica_id == sai_id:
            raise Invalido("É o mesmo cadastro.")
        fica = caderno.nota_visivel(self.con, self.ator, fica_id)
        sai = caderno.nota_visivel(self.con, self.ator, sai_id)
        a, b = json.loads(fica["campos_json"]), json.loads(sai["campos_json"])
        self._pode_juntar(fica, sai, a, b)
        t = catalogo.tipo(fica["tipo"])

        meus, dele = a.get(catalogo.OUTROS, {}), b.pop(catalogo.OUTROS, {})
        novos = {c: v for c, v in b.items() if a.get(c) in (None, "", []) and v != fica_id}
        diferentes = {
            c: v
            for c, v in b.items()
            if c not in novos and c != "participantes" and not _mesmo(c, a.get(c), v)
        }
        if set(dele) - set(meus):
            novos[catalogo.OUTROS] = {**dele, **meus}
        diferentes |= {k: v for k, v in dele.items() if meus.get(k, v) != v}
        if t.nome == "caso":  # ninguém perde o acesso ao que já via
            gente = [*a.get("participantes", []), *b.get("participantes", [])]
            gente += [b["responsavel"], b["controlador"]]
            gente = [
                p for p in dict.fromkeys(gente) if p not in (a["responsavel"], a["controlador"])
            ]
            if gente != a.get("participantes", []):
                novos["participantes"] = gente
        ligacoes, visiveis = self._mudar_ligacoes(t, fica_id, sai_id)

        # nada se perde: o que era diferente vai para as observações
        partes = [fica["corpo_md"].strip(), sai["corpo_md"].strip()]
        if diferentes:
            lista = "; ".join(f"{nome_do(c)}: {self._dizer(v)}" for c, v in diferentes.items())
            partes.append(f"No cadastro repetido estava: {lista}.")
        corpo = "\n\n".join(x for x in partes if x)
        antes: dict[str, Any] = {"campos": {c: a.get(c) for c in novos}}
        depois: dict[str, Any] = {"campos": novos}
        if corpo != fica["corpo_md"]:
            antes["corpo_md"], depois["corpo_md"] = fica["corpo_md"], corpo
        caderno.regravar(self.con, self.ator, fica_id, novos, "juntou o repetido", corpo)
        self._anotar(fica_id, antes, depois)

        self.con.execute(
            "UPDATE nota SET arquivada = 1, atualizada_em = ? WHERE id = ?", (agora(), sai_id)
        )
        caderno.evento(self.con, self.ator, "arquivou", sai_id, depois={"junto_com": fica_id})
        self._anotar(sai_id, {"ligacoes": ligacoes}, {"fica": fica_id})
        self.juntar.append(
            {
                "tipo": t.nome,
                "fica": fica["titulo"],
                "sai": sai["titulo"],
                "completa": [nome_do(c) for c in novos if c != "participantes"],
                "diferentes": [
                    {
                        "campo": nome_do(c),
                        "fica": self._dizer(a.get(c, meus.get(c))),
                        "nota": self._dizer(v),
                    }
                    for c, v in diferentes.items()
                ],
                "ligacoes": visiveis,
            }
        )

    def _pode_juntar(
        self, fica: sqlite3.Row, sai: sqlite3.Row, a: dict[str, Any], b: dict[str, Any]
    ) -> None:
        tipo = fica["tipo"]
        if tipo != sai["tipo"] or tipo not in JUNTAVEIS:
            raise Invalido(
                "Só junto dois cadastros do mesmo tipo.", f"Tipos: {', '.join(JUNTAVEIS)}."
            )
        exigir_escrita(self.ator, tipo)
        if "privado" in (fica["visibilidade"], sai["visibilidade"]):
            raise Invalido("Um deles é particular.", regra="R-155")
        docs = {_documento(a), _documento(b)} - {""}
        if tipo in ("cliente", "contato") and len(docs) > 1:
            raise Invalido("Têm CPF ou CNPJ diferentes: não são a mesma pessoa.", regra="R-155")
        if tipo == "caso":
            if fica["sigiloso"] or sai["sigiloso"]:
                raise Invalido("Caso sigiloso não se junta.", regra="R-155, R-40")
            if a["cliente"] != b["cliente"]:
                raise Invalido("Os casos são de clientes diferentes.", regra="R-155")
        if tipo == "processo":
            if _numero(a["numero"]) != _numero(b["numero"]):
                raise Invalido("Os números são diferentes.", regra="R-155")
            if fica["caso_id"] != sai["caso_id"]:
                raise Invalido(
                    "Os processos estão em casos diferentes.",
                    "Junte os casos antes, na mesma arrumação.",
                    regra="R-155",
                )
            if self.con.execute(
                "SELECT 1 FROM protocolo WHERE processo_id IN (?, ?) "
                "AND situacao IN ('aguardando', 'em_andamento', 'conferir')",
                (fica["id"], sai["id"]),
            ).fetchone():
                raise Conflito("Há um protocolo em andamento neste processo.", "Espere terminar.")

    def _mudar_ligacoes(self, t: catalogo.Tipo, fica: str, sai: str) -> tuple[dict[str, Any], int]:
        """Tudo que apontava para o repetido passa a apontar para o que fica.

        Devolve o que mudou e quantas ligações a pessoa vê: as outras ela não fica sabendo (R-95).
        """
        clausula, p = clausula_visivel(self.ator)
        visiveis = 0
        for x in self.con.execute(
            "SELECT DISTINCT n.id, n.tipo, n.campos_json FROM vinculo v JOIN nota n "
            "ON n.id = v.origem_id WHERE v.destino_id = ? AND v.automatico = 1 "
            "AND n.arquivada = 0 AND n.id != ?",
            (sai, sai),
        ).fetchall():
            campos, muda = json.loads(x["campos_json"]), {}
            for ref in catalogo.tipo(x["tipo"]).refs:
                v = campos.get(ref.campo)
                if v == sai:
                    muda[ref.campo] = None if x["id"] == fica else fica
                elif isinstance(v, list) and sai in v:
                    muda[ref.campo] = list(dict.fromkeys(fica if y == sai else y for y in v))
            if not muda:
                continue
            visiveis += bool(
                self.con.execute(
                    f"SELECT 1 FROM nota n WHERE n.id = :id AND {clausula}", {**p, "id": x["id"]}
                ).fetchone()
            )
            caderno.regravar(self.con, self.ator, x["id"], muda, "juntou o repetido")
            antes = {"campos": {c: campos.get(c) for c in muda}}
            self._anotar(x["id"], antes, {"campos": muda})

        r: dict[str, Any] = {"do_caso": [], "vinculos": [], "links": [], "sistemas": []}
        if t.nome == "caso":
            r["do_caso"] = [
                x["id"]
                for x in self.con.execute(
                    "SELECT id FROM nota WHERE caso_id = ? AND id != ?", (sai, sai)
                )
            ]
            self.con.execute(
                "UPDATE nota SET caso_id = ? WHERE caso_id = ? AND id != ?", (fica, sai, sai)
            )
        for x in self.con.execute(
            "SELECT * FROM vinculo WHERE automatico = 0 AND (origem_id = :s OR destino_id = :s)",
            {"s": sai},
        ).fetchall():
            origem, destino = (fica if y == sai else y for y in (x["origem_id"], x["destino_id"]))
            if (
                origem != destino
                and self.con.execute(
                    "INSERT OR IGNORE INTO vinculo VALUES (?, ?, ?, 0, ?, ?)",
                    (origem, destino, x["rotulo"], x["criado_por"], x["criado_em"]),
                ).rowcount
            ):
                r["vinculos"].append([origem, destino, x["rotulo"]])
        r["links"] = [
            x["hash"]
            for x in self.con.execute(
                "SELECT hash FROM link WHERE instr(parametros, ?) AND revogado_em IS NULL", (sai,)
            )
        ]
        self.con.executemany(  # o link que o cliente já recebeu continua valendo
            "UPDATE link SET parametros = replace(parametros, ?, ?) WHERE hash = ?",
            [(sai, fica, h) for h in r["links"]],
        )
        r["sistemas"] = [
            x["sistema"]
            for x in self.con.execute(
                "SELECT sistema FROM nota_externa x WHERE nota_id = ? AND NOT EXISTS (SELECT 1 "
                "FROM nota_externa y WHERE y.nota_id = ? AND y.sistema = x.sistema)",
                (sai, fica),
            )
        ]
        self.con.executemany(
            "UPDATE nota_externa SET nota_id = ? WHERE nota_id = ? AND sistema = ?",
            [(fica, sai, s) for s in r["sistemas"]],
        )
        self.con.execute(
            "UPDATE OR IGNORE aviso SET nota_id = ? WHERE nota_id = ? AND visto_em IS NULL",
            (fica, sai),
        )
        return r, visiveis


def _mesmo(campo: str, a: Any, b: Any) -> bool:
    if campo in ("numero", "cpf_cnpj", "telefone"):
        return digitos(str(a)) == digitos(str(b))
    if isinstance(a, str) and isinstance(b, str):
        return normalizar(a) == normalizar(b)
    return a == b
