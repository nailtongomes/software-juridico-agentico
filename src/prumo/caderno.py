"""O caderno do escritório: registrar, atualizar, vincular, ler e buscar notas.

Toda regra mora aqui. MCP, API e telas chamam estas funções e não têm regra própria.
"""

import json
import re
import sqlite3
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from prumo import (
    avisos,
    catalogo,
    codigos,
    colunas,
    contagem,
    cuidados,
    db,
    dinheiro,
    esforco,
    espera,
    fio,
    fluxos,
    leads,
    limites,
    organizacao,
    pedidos,
    pessoas,
    propositura,
    provisao,
    vigiados,
    wiki,
)
from prumo.acesso import (
    PODEM_VER_TUDO,
    Ator,
    clausula_visivel,
    exigir_decisao,
    exigir_escrita,
    sem_sigilo,
)
from prumo.catalogo import Tipo
from prumo.erros import (
    Conflito,
    ErroPrumo,
    EstadoProtegido,
    Invalido,
    JaExiste,
    NaoEncontrado,
    SemPermissao,
)
from prumo.ids import novo_id
from prumo.relogio import agora, dizer_passado, hoje, local

_NOME_CAMPO = re.compile(r"^[a-z_][a-z0-9_]*$")


# ---------------------------------------------------------------- utilidades internas


def evento(
    con: sqlite3.Connection,
    ator: Ator,
    acao: str,
    nota_id: str | None,
    antes: Any = None,
    depois: Any = None,
) -> None:
    con.execute(
        "INSERT INTO evento (quando, pessoa_id, via, agente, acao, nota_id, antes_json, "
        "depois_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            agora(),
            ator.pessoa_id,
            ator.via,
            ator.agente or None,
            acao,
            nota_id,
            None if antes is None else json.dumps(antes, ensure_ascii=False),
            None if depois is None else json.dumps(depois, ensure_ascii=False),
        ),
    )


def nota_visivel(con: sqlite3.Connection, ator: Ator, nota_id: str) -> sqlite3.Row:
    clausula, params = clausula_visivel(ator)
    linha = con.execute(
        f"SELECT * FROM nota n WHERE n.id = :id AND {clausula}", {**params, "id": nota_id}
    ).fetchone()
    if not linha:
        raise NaoEncontrado(
            f"Não encontrei a nota {nota_id} (ou você não tem acesso a ela).",
            _qual_seria(con, ator, nota_id) or "Use `buscar` para achar o id certo.",
        )
    return linha


def _qual_seria(con: sqlite3.Connection, ator: Ator, dito: str) -> str:
    """Veio um nome no lugar do id: a recusa já diz quais notas podem ser (R-243)."""
    if not PARECE_ID.fullmatch(dito) and (achadas := parecidas(con, ator, dito, 5)):
        nomes = "; ".join(
            f"{x['titulo']}{f', de {x["cliente"]}' if x['cliente'] else ''} ({x['tipo']} {x['id']})"
            for x in achadas
        )
        return (
            f"Chame de novo com o id. Pode ser: {nomes}. Na dúvida, ou se for outra, pergunte à "
            "pessoa."
        )
    return ""


def parecidas(con: sqlite3.Connection, ator: Ator, texto: str, limite: int) -> list[sqlite3.Row]:
    """As notas que têm ao menos parte das palavras, da mais próxima à mais distante."""
    palavras = {p for p in re.findall(r"[^\W_]+", pessoas.normalizar(texto)) if len(p) > 2}
    if not (palavras := sorted(palavras - NAO_DISTINGUEM)[:12]):
        return []
    clausula, p = clausula_visivel(ator)
    return con.execute(
        "SELECT n.id, n.tipo, n.titulo, n.caso_id, n.dono_id, n.atualizada_em, n.campos_json, "
        "(SELECT c.titulo FROM nota c WHERE n.tipo = 'caso' "
        "AND c.id = json_extract(n.campos_json, '$.cliente')) AS cliente "
        "FROM nota n JOIN nota_busca b ON b.nota_id = n.id "
        f"WHERE nota_busca MATCH :consulta AND n.arquivada = 0 AND {clausula} "
        "ORDER BY bm25(nota_busca, 0, 5, 1) LIMIT :limite",
        {**p, "consulta": " OR ".join(f'"{x}"*' for x in palavras), "limite": limite},
    ).fetchall()


PESSOAS_DA_NOTA = ("quem", "para", "de", "dono", "responsavel")


def qual_nota(banco: Path, ator: Ator, dito: str, tipos: tuple[str, ...] = ()) -> tuple[str, str]:
    """O id da nota de que a pessoa falou, e o que dizer se veio o nome no lugar dele (R-257).

    Só quando uma única nota tem todas as palavras. Com duas, ou nenhuma, a recusa mostra quais
    podem ser. É para ler e para o que se desfaz: conferir, entregar e encerrar pedem o id."""
    dito = str(dito).strip()
    with db.leitura(banco) as con:
        if PARECE_ID.fullmatch(dito) or codigos.nota_de(con, dito):
            return achar(con, ator, dito)["id"], ""
        servem = _com_todas_as_palavras(con, ator, dito)
        if len(servem) > 1 and tipos:
            servem = [x for x in servem if x["tipo"] in tipos] or servem
        if len(servem) != 1:
            return nota_visivel(con, ator, dito)["id"], ""
        x = servem[0]
        return x["id"], f"“{dito}” é {x['titulo']} ({x['tipo']} {x['id']})."


def _com_todas_as_palavras(con: sqlite3.Connection, ator: Ator, dito: str) -> list[sqlite3.Row]:
    ditas = {p for p in re.findall(r"[^\W_]+", pessoas.normalizar(dito)) if len(p) > 2}
    ditas -= NAO_DISTINGUEM
    if not ditas:
        return []
    nomes, r = pessoas.nomes(con), []

    def tem(texto: str, palavra: str) -> bool:
        palavras = re.findall(r"[^\W_]+", pessoas.normalizar(texto))
        return any(_no_singular(p).startswith(_no_singular(palavra)) for p in palavras)

    for x in parecidas(con, ator, dito, 40):
        if not any(tem(x["titulo"], p) for p in ditas):
            continue  # só o nome de uma pessoa não diz qual nota
        campos = json.loads(x["campos_json"])
        gente = {x["dono_id"], *(campos.get(c) for c in PESSOAS_DA_NOTA)}
        em_volta = [x["titulo"], x["tipo"], x["cliente"] or "", *_do_caso(con, ator, x["caso_id"])]
        em_volta += [nomes[p] for p in gente if isinstance(p, str) and p in nomes]
        if all(tem(" ".join(em_volta), p) for p in ditas):
            r.append(x)
    return r


def _no_singular(palavra: str) -> str:
    """ "reunioes" e "reuniao", "calculos" e "calculo"."""
    return re.sub(r"oes$", "ao", palavra).removesuffix("s")


def _do_caso(con: sqlite3.Connection, ator: Ator, caso_id: str | None) -> list[str]:
    """O caso e o cliente dele, se a pessoa vê o caso."""
    clausula, p = clausula_visivel(ator)
    x = con.execute(
        "SELECT n.titulo, (SELECT c.titulo FROM nota c WHERE "
        "c.id = json_extract(n.campos_json, '$.cliente')) AS cliente "
        f"FROM nota n WHERE n.id = :id AND {clausula}",
        {**p, "id": caso_id},
    ).fetchone()
    return [x["titulo"], x["cliente"] or ""] if x else []


PARECE_ID = re.compile(r"[a-z]+_[0-9a-f]{8}")
TEM_NOME = ("cliente", "caso", "processo")
COM_NOME = (*TEM_NOME, "lead")  # possível cliente só pelo nome quando é ele que se espera


# palavras de quem fala de um caso, sem dizer qual
NAO_DISTINGUEM = {"o", "a", "os", "as", "e", "de", "do", "da", "dos", "das", "em", "no", "na"} | {
    *("contra", "sobre", "caso", "processo", "acao", "cliente")
}


def achar(
    con: sqlite3.Connection,
    ator: Ator,
    referencia: str,
    tipos: tuple[str, ...] = TEM_NOME,
    parecido: bool = False,
) -> sqlite3.Row:
    """A nota pelo id ou pelo nome (processo, pelo número). Na dúvida, pergunta (R-167).

    `parecido`: aceita parte do nome, se só uma servir. É para consulta: gravar exige o nome."""
    ref = str(referencia).strip()
    clausula, p = clausula_visivel(ator)
    linha = con.execute(
        f"SELECT * FROM nota n WHERE n.id = :id AND {clausula}",
        {**p, "id": codigos.nota_de(con, ref) or ref},
    ).fetchone()
    if linha:
        return linha
    com_nome = [t for t in tipos if t in COM_NOME]
    alvo, digitos = pessoas.normalizar(ref), re.sub(r"\D", "", ref)
    if not com_nome or not alvo or PARECE_ID.fullmatch(ref):
        return nota_visivel(con, ator, ref)
    iguais, quase, falados = [], [], []
    ditas = set(re.findall(r"\w+", alvo)) - NAO_DISTINGUEM
    marcas = ", ".join(f":t{i}" for i in range(len(com_nome)))
    for x in con.execute(
        "SELECT n.id, n.tipo, n.titulo, json_extract(n.campos_json, '$.numero') AS numero, "
        "(SELECT c.titulo FROM nota c WHERE n.tipo = 'caso' "
        "AND c.id = json_extract(n.campos_json, '$.cliente')) AS cliente "
        f"FROM nota n WHERE n.tipo IN ({marcas}) AND n.arquivada = 0 AND {clausula}",
        {**p, **{f"t{i}": t for i, t in enumerate(com_nome)}},
    ):
        nome = pessoas.normalizar(x["titulo"])
        if x["tipo"] == "processo":
            if len(digitos) >= 15 and re.sub(r"\D", "", x["numero"] or "") == digitos:
                iguais.append(x)
        elif nome == alvo:
            iguais.append(x)
        elif set(alvo.split()) <= set(nome.split()) or set(nome.split()) <= set(alvo.split()):
            quase.append(x)
        # "o caso do FIES do João Batista": as palavras se dividem entre o título e o cliente
        if parecido and ditas and x["tipo"] == "caso":
            tudo = f"{nome} {pessoas.normalizar(x['cliente'] or '')}"
            if ditas <= set(re.findall(r"\w+", tudo)):
                falados.append(x)
    if falados:  # quem tem todas as palavras ganha de quem só tem parte
        inteiros = [x for x in quase if ditas <= set(pessoas.normalizar(x["titulo"]).split())]
        quase = inteiros or falados
    if not iguais and parecido and len(quase) == 1:
        iguais = quase
    if len(iguais) == 1:
        return nota_visivel(con, ator, iguais[0]["id"])
    if duvida := iguais or quase:
        nomes = "; ".join(f"{x['titulo']} ({x['tipo']} {x['id']})" for x in duvida[:6])
        raise Invalido(
            f"'{ref}' pode ser: {nomes}.",
            "Se a conversa já deixa claro que é este, mande o id. Na dúvida, pergunte à pessoa."
            if len(duvida) == 1
            else "Pergunte à pessoa qual é e mande o id. Se for outro, registre com o nome "
            "completo.",
            regra="R-167",
        )
    raise NaoEncontrado(
        f"Não encontrei {' nem '.join(com_nome)} com o nome '{ref}' (ou você não tem acesso).",
        _qual_seria(con, ator, ref)
        or "Procure com `buscar`, por uma palavra só. Não achou: confira o nome com a pessoa e só "
        f"então, se for novo, `registrar` tipo {com_nome[0]}.",
    )


def _quem_cuida(con: sqlite3.Connection, ator: Ator, campos: dict[str, Any]) -> list[str]:
    """Caso novo sem dizer quem cuida: quem cadastra responde, e o sistema conta isso (R-21)."""
    faltava = [c for c in ("responsavel", "controlador") if not campos.get(c)]
    if "responsavel" in faltava:
        if ator.papel not in ("socio", "advogado"):
            return []  # a validação pede o nome
        campos["responsavel"] = ator.pessoa_id
    if "controlador" in faltava:
        da_controladoria = [x["id"] for x in pessoas.listar(con) if x["papel"] == "controladoria"]
        campos["controlador"] = (
            da_controladoria[0] if len(da_controladoria) == 1 else campos["responsavel"]
        )
    if not faltava:
        return []
    nomes = pessoas.nomes(con)
    ditos = [
        f"{'responsável' if c == 'responsavel' else 'controle dos prazos'}: "
        f"{nomes.get(campos[c], campos[c])}"
        for c in faltava
    ]
    return [f"Como não foi dito, ficou {'; '.join(ditos)}. Confirme com a pessoa."]


def _de_quem_e(con: sqlite3.Connection, ator: Ator, tipo: str, campos: dict[str, Any]) -> list[str]:
    """Compromisso ou ausência sem dono é de quem fala; prazo, de quem responde pelo caso (R-283).
    Secretaria e IA marcam para os outros: aí a validação pergunta de quem é."""
    campo = {"compromisso": "dono", "ausencia": "pessoa"}.get(tipo)
    if campo and not campos.get(campo):
        if ator.papel in ("agente", "secretaria"):
            return []
        campos[campo] = ator.pessoa_id
        return [f"Ficou no nome de {ator.nome}, porque não foi dito de quem é."]
    if tipo == "prazo" and not campos.get("responsavel") and campos.get("processo"):
        try:
            processo = achar(con, ator, str(campos["processo"]), ("processo",))
        except ErroPrumo:
            return []  # a validação explica
        quem = _campos_da(con, processo["caso_id"]).get("responsavel")
        if quem:
            campos["responsavel"] = quem
            nome = pessoas.nomes(con).get(quem, quem)
            return [f"Ficou com {nome}, que responde pelo caso, porque não foi dito com quem."]
    return []


def _campos_da(con: sqlite3.Connection, nota_id: str | None) -> dict[str, Any]:
    x = con.execute("SELECT campos_json FROM nota WHERE id = ?", (nota_id,)).fetchone()
    return json.loads(x["campos_json"]) if x else {}


def _texto_busca(titulo: str, corpo: str, campos: dict[str, Any]) -> str:
    campos = {**campos, **campos.get(catalogo.OUTROS, {})}
    valores = [str(v) for v in campos.values() if isinstance(v, (str, int, float))]
    return " ".join([corpo, *valores])


def _indexar(
    con: sqlite3.Connection,
    nota_id: str,
    titulo: str,
    corpo: str,
    campos: dict,
    nova: bool = False,
) -> None:
    if not nova:  # apagar varre o índice inteiro: caro numa carga em massa
        con.execute("DELETE FROM nota_busca WHERE nota_id = ?", (nota_id,))
    con.execute(
        "INSERT INTO nota_busca (nota_id, titulo, texto) VALUES (?, ?, ?)",
        (nota_id, titulo, _texto_busca(titulo, corpo, campos)),
    )


def _resolver_refs(
    con: sqlite3.Connection,
    ator: Ator,
    tipo: Tipo,
    campos: dict[str, Any],
    antigos: dict[str, Any] | None = None,
) -> dict[str, sqlite3.Row]:
    """Confere cada referência e normaliza pessoas (nome ou e-mail viram id). Quem já estava em
    `antigos` fica, mesmo que tenha saído da equipe: a nota continua podendo mudar (R-318).

    Devolve as notas referenciadas (id → linha), para o vínculo e o caso herdado.
    """
    alvos: dict[str, sqlite3.Row] = {}
    for ref in tipo.refs:
        if ref.campo not in campos:
            continue
        valores = campos[ref.campo] if ref.lista else [campos[ref.campo]]
        ja = (antigos or {}).get(ref.campo) or []
        normalizados = []
        for valor in valores:
            if ref.alvo == "pessoa" and valor in (ja if ref.lista else [ja]):
                normalizados.append(valor)
                continue
            if ref.alvo == "pessoa":
                normalizados.append(pessoas.resolver(con, valor, ator.pessoa_id))
                continue
            linha = achar(con, ator, valor, (ref.alvo,))
            if ref.alvo != "*" and linha["tipo"] != ref.alvo:
                raise Invalido(
                    f"O campo '{ref.campo}' espera um {ref.alvo}, mas {valor} é {linha['tipo']}."
                )
            if not tipo.schema["properties"][ref.campo].get("x-sugestao"):
                alvos[linha["id"]] = linha  # sugestão não põe a nota no caso
            normalizados.append(linha["id"])
        campos[ref.campo] = normalizados if ref.lista else normalizados[0]
    return alvos


def _caso_de(tipo: Tipo, nota_id: str, alvos: dict[str, sqlite3.Row]) -> str | None:
    """O caso a que a nota pertence: ela mesma, um caso referenciado ou o caso de uma referência."""
    if tipo.nome == "caso":
        return nota_id
    if tipo.nome == "pendencia":  # uma pergunta sobre vários casos não é de nenhum
        casos = {x["id"] if x["tipo"] == "caso" else x["caso_id"] for x in alvos.values()} - {None}
        return casos.pop() if len(casos) == 1 else None
    for linha in alvos.values():
        if linha["tipo"] == "caso":
            return linha["id"]
    for linha in alvos.values():
        if linha["caso_id"]:
            return linha["caso_id"]
    return None


def _vinculos_automaticos(
    con: sqlite3.Connection, ator: Ator, tipo: Tipo, nota_id: str, campos: dict[str, Any]
) -> None:
    con.execute("DELETE FROM vinculo WHERE origem_id = ? AND automatico = 1", (nota_id,))
    for ref in tipo.refs:
        if ref.alvo == "pessoa" or ref.campo not in campos:
            continue
        valores = campos[ref.campo] if ref.lista else [campos[ref.campo]]
        for destino in valores:
            con.execute(
                "INSERT OR IGNORE INTO vinculo "
                "(origem_id, destino_id, rotulo, automatico, criado_por, criado_em) "
                "VALUES (?, ?, ?, 1, ?, ?)",
                (nota_id, destino, ref.campo, ator.pessoa_id, agora()),
            )


def _participantes(con: sqlite3.Connection, caso_id: str, campos: dict[str, Any]) -> None:
    con.execute("DELETE FROM participante WHERE caso_id = ?", (caso_id,))
    for pessoa_id in campos.get("participantes", []):
        con.execute(
            "INSERT OR IGNORE INTO participante (caso_id, pessoa_id) VALUES (?, ?)",
            (caso_id, pessoa_id),
        )


def _propagar_caso(con: sqlite3.Connection, nota_id: str, caso_id: str | None) -> None:
    """Quando uma nota muda de caso, o que pende dela (ex.: prazos de um processo) acompanha."""
    fila = [nota_id]
    vistos = {nota_id}
    while fila:
        atual = fila.pop()
        filhos = con.execute(
            "SELECT n.id FROM vinculo v JOIN nota n ON n.id = v.origem_id "
            "WHERE v.destino_id = ? AND v.automatico = 1 AND n.tipo != 'caso'",
            (atual,),
        ).fetchall()
        for filho in filhos:
            if filho["id"] not in vistos:
                vistos.add(filho["id"])
                con.execute("UPDATE nota SET caso_id = ? WHERE id = ?", (caso_id, filho["id"]))
                fila.append(filho["id"])


def _titulo(con: sqlite3.Connection, tipo: Tipo, campos: dict[str, Any]) -> str:
    """Título derivado dos campos, com nomes no lugar dos ids ("Ausência: Bruno Costa").

    As referências já foram conferidas por `_resolver_refs`; o título de uma nota privada não é
    copiado para o de outra.
    """
    if tipo.nome == "organizacao":
        return organizacao.exemplo(campos)
    legiveis = dict(campos)
    for ref in tipo.refs:
        if ref.lista or not campos.get(ref.campo):
            continue
        if ref.alvo == "pessoa":
            legiveis[ref.campo] = pessoas.nomes(con).get(campos[ref.campo], "")
        else:
            alvo = con.execute(
                "SELECT titulo FROM nota WHERE id = ? AND visibilidade = 'escritorio'",
                (campos[ref.campo],),
            ).fetchone()
            legiveis[ref.campo] = alvo["titulo"] if alvo else "nota privada"
    return tipo.titulo(legiveis)


def _na_ordem(tipo: Tipo, campos: dict[str, Any]) -> dict[str, Any]:
    """Campos na ordem do schema (os desconhecidos vão ao fim e a validação aponta)."""
    ordem = list(tipo.schema["properties"])
    return dict(
        sorted(campos.items(), key=lambda kv: ordem.index(kv[0]) if kv[0] in ordem else 999)
    )


def _resumo(linha: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    return {
        "id": linha["id"],
        "tipo": linha["tipo"],
        "titulo": linha["titulo"],
        "versao": linha["versao"],
        "caso_id": linha["caso_id"],
    }


# ---------------------------------------------------------------- regras por tipo

# Quem mexe na agenda dos outros (R-30 a R-32, R-96).
AGENDA_DE_OUTROS = ("socio", "controladoria", "secretaria")


def _ia_mexe_na_tarefa(ator: Ator, campos: dict[str, Any], antigos: dict[str, Any]) -> None:
    """A tarefa dá o acesso: a IA não reabre, não troca de caso e não mexe na dos outros (R-135)."""
    fixos = ("caso", "cliente", "processo", "origem")
    mudou = {c for c in fixos if campos.get(c) != antigos.get(c)}
    if antigos.get("quem") != ator.pessoa_id or antigos.get("situacao") == "feito" or mudou:
        raise SemPermissao(
            "Uma IA só muda o andamento das próprias tarefas abertas.",
            "Deixe um comentário pedindo a quem responde por você.",
            regra="R-135",
        )


def _regras_do_tipo(
    con: sqlite3.Connection,
    ator: Ator,
    tipo: Tipo,
    campos: dict[str, Any],
    antigos: dict[str, Any] | None,
) -> None:
    esforco.conferir(ator, campos, antigos or {})
    if tipo.nome == "compromisso":
        dono = (antigos or campos).get("dono")
        if dono != ator.pessoa_id:
            if ator.papel in AGENDA_DE_OUTROS:
                exigir_decisao(ator)  # marcar na agenda de um colega é da pessoa
                return
            raise SemPermissao(
                "A agenda tem dono: só o dono, os sócios, a controladoria e a secretaria "
                "registram ou alteram compromissos na agenda de outra pessoa.",
                "Peça ao dono da agenda ou registre na sua própria.",
                regra="R-30, R-96",
            )
    elif tipo.nome == "prazo":
        if campos.get("data_interna", "") > campos["data_fatal"]:
            raise Invalido(
                "A data interna não pode ser depois da fatal.",
                f"Escolha um dia até {contagem.dizer(campos['data_fatal'])}. A data interna é "
                "quando o escritório quer estar pronto; a fatal é a do processo.",
                regra="R-02",
            )
        if campos.get("data_inicial", "") > (campos.get("data_interna") or campos["data_fatal"]):
            raise Invalido(
                "As providências iniciais não podem ficar para depois da data de cumprir.",
                regra="R-205",
            )
    elif tipo.nome == "tarefa":
        if ator.escopo == "prepara":
            antes = antigos or {}
            acabou = campos.get("situacao") == "feito" != antes.get("situacao")
            quem = campos.get("quem")
            # concluir e dar tarefa a um colega são da pessoa
            if acabou or (quem not in (None, ator.pessoa_id) and quem != antes.get("quem")):
                exigir_decisao(ator)
        if ator.papel == "agente" and campos.get("situacao") == "feito":
            raise SemPermissao(
                "Uma IA não dá a própria tarefa por concluída.",
                "Entregue o resultado com `entregar`; uma pessoa confere e a tarefa se encerra.",
                regra="R-106",
            )
        if ator.papel == "agente" and antigos is None and campos.get("quem") == ator.pessoa_id:
            raise SemPermissao(
                "Uma IA não dá tarefa a si mesma: a tarefa é que dá acesso ao caso.",
                "Deixe um comentário pedindo a quem responde por você.",
                regra="R-135",
            )
        if ator.papel == "agente" and antigos is not None:
            _ia_mexe_na_tarefa(ator, campos, antigos)
    elif tipo.nome == "pedido":
        pedidos.conferir(con, ator, campos, antigos)
    elif tipo.nome == "documento":
        if antigos is None and campos["situacao"] == "falta":
            campos.setdefault("cobrancas", [])  # é da lista do que falta, mesmo sem cobrança ainda
    elif tipo.nome == "organizacao":
        organizacao.conferir(con, ator, campos, antigos)
    elif tipo.nome == "orientacao":
        wiki.conferir(con, ator, campos, antigos)
    elif tipo.nome == "noticia":
        _regras_da_noticia(con, ator, campos, antigos)
    elif tipo.nome == "caso":
        propositura.conferir(campos, antigos)
    elif tipo.nome == "valor":
        dinheiro.conferir(con, campos)
    elif tipo.nome == "cliente":
        vigiados.conferir(con, campos, antigos)
    elif tipo.nome == "risco":
        provisao.conferir(con, campos, antigos)
    elif tipo.nome == "contrato":
        _regras_do_contrato(con, ator, campos, antigos)
    elif tipo.nome == "ausencia":
        # a de antes e a de agora: trocar a pessoa não é um jeito de registrar a dos outros
        donos = {(antigos or campos).get("pessoa"), campos["pessoa"]}
        if donos != {ator.pessoa_id} and ator.papel not in AGENDA_DE_OUTROS:
            raise SemPermissao(
                "Cada um registra a própria ausência; a dos outros, só sócios, controladoria e "
                "secretaria.",
                regra="R-89",
            )
        if campos["fim"] < campos["inicio"]:
            raise Invalido("A ausência termina antes de começar.", "Confira `inicio` e `fim`.")
        if campos.get("cobre") == campos["pessoa"]:
            raise Invalido("Quem está fora não cobre a si mesmo.", "Indique outra pessoa.")
        se_indicou = campos.get("cobre") == ator.pessoa_id
        if se_indicou and ator.papel == "secretaria" and (antigos or {}) != campos:
            raise SemPermissao(
                "Quem cobre passa a ver os casos de quem está fora: ninguém se indica sozinho.",
                "Peça a quem vai sair, à controladoria ou a um sócio.",
                regra="R-192",
            )


_ACABOU = ("feito", "cumprido", "dispensado", "perdido")


def espera_por(con: sqlite3.Connection, campos: dict[str, Any]) -> sqlite3.Row | None:
    """O que ainda precisa acabar antes desta tarefa (R-303)."""
    if not campos.get("depois_de"):
        return None
    x = con.execute(
        "SELECT id, titulo, json_extract(campos_json, '$.situacao') AS situacao FROM nota "
        "WHERE id = ? AND arquivada = 0",
        (campos["depois_de"],),
    ).fetchone()
    return x if x and x["situacao"] not in _ACABOU else None


def _ligada_a_outra(
    con: sqlite3.Connection, campos: dict[str, Any], antigos: dict[str, Any], nota_id: str = ""
) -> None:
    """`antes_do_fatal` conta do prazo que está em `origem`; `depois_de` não fecha em círculo."""
    seguinte, vistos = campos.get("depois_de"), {nota_id}
    if seguinte != antigos.get("depois_de"):
        while seguinte:
            if seguinte in vistos:
                raise Invalido("Uma tarefa não pode esperar por ela mesma.", regra="R-303")
            vistos.add(seguinte)
            x = con.execute(
                "SELECT tipo, json_extract(campos_json, '$.depois_de') AS d FROM nota WHERE id = ?",
                (seguinte,),
            ).fetchone()
            if x["tipo"] not in ("tarefa", "prazo"):
                raise Invalido("`depois_de` aponta para uma tarefa ou um prazo.", regra="R-303")
            seguinte = x["d"]
    if "antes_do_fatal" not in campos:
        return
    if antigos and campos.get("ate_quando") != antigos.get("ate_quando"):
        campos.pop("antes_do_fatal")  # a pessoa escolheu o dia: não anda mais com o prazo
        return
    if campos["antes_do_fatal"] == antigos.get("antes_do_fatal"):
        return
    de = con.execute("SELECT tipo FROM nota WHERE id = ?", (campos.get("origem"),)).fetchone()
    if not de or de["tipo"] != "prazo":
        raise Invalido("Antes de qual prazo?", "Mande o id do prazo em `origem`.", regra="R-306")
    campos["ate_quando"] = contagem.antes_do_fatal(con, campos["origem"], campos["antes_do_fatal"])


def sigilosa(con: sqlite3.Connection, nota: sqlite3.Row) -> bool:
    """De caso sigiloso: não vai para fora nem com o ok de quem pode ver."""
    return not con.execute(
        f"SELECT 1 FROM nota n WHERE n.id = ? AND {sem_sigilo()}", (nota["id"],)
    ).fetchone()


def _depois_do_fatal(
    con: sqlite3.Connection,
    ator: Ator,
    caso_id: str | None,
    novos: dict[str, Any],
    antigos: dict[str, Any],
) -> list[str]:
    """A tarefa passou do prazo a que serve: não impede, mas ninguém descobre depois (R-444).

    O prazo é o de `origem`; ao mudar o dia, também o do caso que a tarefa pulou agora."""
    ate, antes = novos.get("ate_quando"), antigos.get("ate_quando")
    if not ate or ate == antes or novos.get("situacao") == "feito":
        return []
    clausula, p = clausula_visivel(ator)
    fatal = "json_extract(n.campos_json, '$.data_fatal')"
    x = con.execute(
        f"SELECT n.titulo, {fatal} AS f FROM nota n WHERE n.tipo = 'prazo' AND {clausula} "
        "AND json_extract(n.campos_json, '$.situacao') NOT IN ('cumprido', 'dispensado', "
        f"'perdido') AND {fatal} >= :dia AND {fatal} < :ate "
        f"AND (n.id = :origem OR (n.caso_id = :caso AND {fatal} >= :antes)) "
        f"ORDER BY {fatal} LIMIT 1",
        {
            **p,
            "dia": hoje().isoformat(),
            "ate": ate[:10],
            "origem": novos.get("origem"),
            "caso": caso_id,
            "antes": (antes or "9999")[:10],
        },
    ).fetchone()
    if not x:
        return []
    return [
        f"**Passa da data fatal.** {x['titulo']} vence em {contagem.dizer(x['f'])}, neste caso. "
        "Se a tarefa é para esse prazo, escolha um dia antes: confirme com a pessoa."
    ]


def _andamento(novos: dict[str, Any], antigos: dict[str, Any]) -> None:
    """Desde quando travou e quantas vezes foi adiado: quem preenche é o sistema (R-181, R-182)."""
    dia = hoje().isoformat()
    andou = novos.get("situacao") != antigos.get("situacao")
    if andou and "travou" in antigos and novos.get("travou") == antigos["travou"]:
        novos.pop("travou")
    if "travou" not in novos:
        novos.pop("travou_em", None)
    elif novos["travou"] != antigos.get("travou"):
        novos["travou_em"] = dia
    # encerrou ou trocou de mãos: o que estava fora com o dono de antes não conta mais (R-425)
    dono = "responsavel" if "data_fatal" in novos else "quem"
    if novos.get("situacao") in ("feito", "cumprido", "dispensado", "perdido") or (
        novos.get(dono) != antigos.get(dono)
    ):
        novos.pop("fora", None)
    for c in ("data_inicial", "data_interna", "ate_quando"):
        antes, depois = antigos.get(c), novos.get(c)
        if antes and depois and antes <= dia < depois:
            novos["adiada"] = antigos.get("adiada", 0) + 1


def _regras_da_noticia(
    con: sqlite3.Connection,
    ator: Ator,
    campos: dict[str, Any],
    antigos: dict[str, Any] | None,
) -> None:
    """O que o cliente lê é o que o advogado aprovou, e nada de caso sigiloso (R-171, R-172)."""
    if campos.get("caso"):
        caso = nota_visivel(con, ator, campos["caso"])
        if caso["sigiloso"]:
            raise Invalido(
                "Caso sigiloso não entra na página do cliente.",
                "Dê a notícia direto a ele, por telefone ou pessoalmente.",
                regra="R-172",
            )
        dele = json.loads(caso["campos_json"])["cliente"]
        if campos.get("cliente", dele) != dele:
            raise Invalido("Este caso é de outro cliente.", "Mande só o `caso`.", regra="R-172")
        campos["cliente"] = dele
    if not campos.get("cliente"):
        raise Invalido("Para quem é a notícia?", "Informe `cliente` ou `caso`.")
    if antigos is None:
        clausula, p = clausula_visivel(ator)
        aberta = con.execute(
            f"SELECT n.id, n.versao FROM nota n WHERE {clausula} AND n.tipo = 'noticia' "
            "AND json_extract(n.campos_json, '$.cliente') = :cliente AND n.caso_id IS :caso "
            "AND json_extract(n.campos_json, '$.situacao') IN ('rascunho', 'devolvida')",
            {**p, "cliente": campos["cliente"], "caso": campos.get("caso")},
        ).fetchone()
        if aberta:
            raise JaExiste(
                f"Já há um rascunho para este cliente: {aberta['id']} (versão {aberta['versao']}).",
                "Leia com `ler` e mude com `atualizar`.",
                regra="R-171",
            )
    else:
        mexeu = any(campos.get(c) != antigos.get(c) for c in ("texto", "falta", "cliente", "caso"))
        if mexeu and antigos["situacao"] in ("aprovada", "retirada"):
            raise Conflito(
                "O texto aprovado não muda: o cliente pode já ter lido.",
                "Registre outra notícia. Para tirar esta da página, `conferir` com certo=false.",
                regra="R-171",
            )
        if mexeu and campos["situacao"] == antigos["situacao"] == "devolvida":
            campos["situacao"] = "rascunho"  # corrigida: volta para o ok
            campos.pop("motivo", None)
    if campos.get("enviada_em"):
        if campos["situacao"] != "aprovada":
            raise Invalido(
                "Só se manda ao cliente a notícia aprovada.",
                "Peça o ok de um advogado com `conferir`.",
                regra="R-171",
            )
        if campos["enviada_em"] > hoje().isoformat():
            raise Invalido("`enviada_em` é o dia em que foi mandada, não um dia futuro.")


def _regras_do_contrato(
    con: sqlite3.Connection,
    ator: Ator,
    campos: dict[str, Any],
    antigos: dict[str, Any] | None,
) -> None:
    """Contrato de honorários: de um cliente só, dizendo que casos cobre (R-175, R-176)."""
    casos = [nota_visivel(con, ator, c) for c in campos.get("casos", [])]
    donos = {json.loads(x["campos_json"])["cliente"] for x in casos}
    if len(donos | {campos.get("cliente") or next(iter(donos), None)}) > 1:
        raise Invalido("Há casos de outro cliente.", "Um contrato para cada cliente.")
    if donos:
        campos["cliente"] = donos.pop()
    if not campos.get("cliente"):
        raise Invalido("De qual cliente é o contrato?", "Mande `cliente` ou `casos`.")
    if casos:
        campos.setdefault("abrange", "casos")
    if "abrange" not in campos or (campos["abrange"] == "casos") != bool(casos):
        raise Invalido(
            "Diga o que o contrato cobre.",
            "Os casos dele em `casos`, ou `abrange`: carteira (todos os casos do cliente) ou "
            "consultivo.",
            regra="R-176",
        )
    sigiloso = any(x["sigiloso"] for x in casos)
    if sigiloso and len(casos) > 1:
        raise Invalido("Caso sigiloso fica em contrato separado.", "Registre um só para ele.")
    antes = antigos or {}
    if (
        ator.sozinha
        and campos["situacao"] != antes.get("situacao")
        and campos["situacao"] in ("dispensado", "encerrado")
    ):
        raise SemPermissao("Dispensar ou encerrar contrato é decisão de gente.", regra="R-178")
    if campos.get("assinado_em", "") > hoje().isoformat():
        raise Invalido("`assinado_em` é o dia da assinatura, não um dia futuro.")
    if antigos is None and not casos and ator.papel in ("socio", "advogado"):
        cliente = json.loads(nota_visivel(con, ator, campos["cliente"])["campos_json"])
        if not cliente.get("responsavel"):  # senão ninguém seria lembrado dele
            campos.setdefault("responsavel", ator.pessoa_id)
    if campos["situacao"] != "encerrado":
        _recusar_contrato_repetido(con, ator, campos, antigos, sigiloso)


def _recusar_contrato_repetido(
    con: sqlite3.Connection,
    ator: Ator,
    campos: dict[str, Any],
    antigos: dict[str, Any] | None,
    sigiloso: bool,
) -> None:
    """A IA que lê a mesma pasta de novo não duplica (R-175)."""
    if antigos is not None:
        return
    clausula, p = clausula_visivel(ator)
    for x in con.execute(
        f"SELECT n.id, n.titulo, n.campos_json FROM nota n WHERE {clausula} "
        "AND n.tipo = 'contrato' AND json_extract(n.campos_json, '$.situacao') != 'encerrado' "
        "AND json_extract(n.campos_json, '$.cliente') = :cliente",
        {**p, "cliente": campos["cliente"]},
    ):
        c = json.loads(x["campos_json"])
        mesmo_link = campos.get("link") and c.get("link") == campos["link"] and not sigiloso
        if mesmo_link or pessoas.normalizar(c["o_que"]) == pessoas.normalizar(campos["o_que"]):
            raise JaExiste(
                f"Este contrato já está no Prumo: {x['titulo']} ({x['id']}).",
                "Cobre mais um caso ou mudou algo? `atualizar`. É outro? Use outro nome e link.",
                regra="R-175",
            )


# ---------------------------------------------------------------- escrita


def _so_pela_ferramenta(tipo: Tipo) -> None:
    if tipo.ferramenta:
        raise EstadoProtegido(
            f"Uma {tipo.nome} só se cria e muda pela ferramenta `{tipo.ferramenta}`.",
            f"Use `{tipo.ferramenta}`.",
            regra="R-92",
        )


def registrar(
    banco: Path,
    ator: Ator,
    tipo: str,
    campos: dict[str, Any] | None = None,
    titulo: str | None = None,
    corpo_md: str = "",
    visibilidade: str = "escritorio",
) -> dict[str, Any]:
    _so_pela_ferramenta(catalogo.tipo(tipo))
    with db.transacao(banco) as con:
        r = registrar_em(con, ator, tipo, campos, titulo, corpo_md, visibilidade, servico=False)
        novo_caso = r["tipo"] == "caso" and not r.get("repetida")
        if novo_caso and (dito := fluxos.ao_abrir(con, r["id"])):
            r["alertas"] = [*r.get("alertas", []), *dito]
        return r


def _recusar_ja_trazida(
    con: sqlite3.Connection, ator: Ator, tipo: str, campos: dict[str, Any]
) -> None:
    """O mesmo e-mail, evento de agenda ou pedido entra uma vez. Na agenda, uma vez por dono; no
    pedido, por quem pede: a IA que não recebeu a resposta pode mandar de novo (R-133, R-208)."""
    if not campos.get("id_externo"):
        return
    clausula, p = clausula_visivel(ator)
    ja = con.execute(
        "SELECT n.id FROM nota n WHERE n.tipo = :tipo AND n.arquivada = 0 "
        "AND json_extract(n.campos_json, '$.id_externo') = :externo "
        f"AND coalesce(json_extract(n.campos_json, '$.dono'), '') = :dono "
        f"AND (n.tipo != 'pedido' OR n.dono_id = :eu) AND {clausula} LIMIT 1",
        {**p, "tipo": tipo, "externo": campos["id_externo"], "dono": campos.get("dono") or ""},
    ).fetchone()
    if ja and tipo == "pedido":
        raise JaExiste(
            f"Este pedido já está feito ({ja['id']}).", "Não precisa repetir.", regra="R-208"
        )
    if ja:
        raise JaExiste(
            f"Isto já foi trazido ({ja['id']}).", "Se mudou na origem, atualize.", regra="R-133"
        )


def _numero_do_processo(campos: dict[str, Any]) -> list[str]:
    """Um dígito trocado deixa o processo sem publicação, e ninguém percebe (R-283)."""
    try:
        campos["numero"], confere = colunas.numero_do_processo(str(campos.get("numero") or ""))
    except colunas.Fora as erro:
        raise Invalido(f"{erro.motivo}.", "Peça o número inteiro à pessoa.") from None
    if confere:
        return []
    return [
        f"O número {campos['numero']} tem algum dígito trocado: a conta do CNJ não fecha. Gravei; "
        "confira com a pessoa e corrija, senão as publicações dele não chegam aqui."
    ]


REPETIU = timedelta(minutes=10)


def ha_pouco() -> str:
    return (datetime.fromisoformat(agora()) - REPETIU).isoformat(timespec="seconds")


def _igual(
    con: sqlite3.Connection,
    ator: Ator,
    tipo: str,
    titulo: str,
    campos_json: str,
    corpo_md: str,
    visibilidade: str,
) -> sqlite3.Row | None:
    """A mesma nota, da mesma pessoa, em que ninguém mexeu. Quando a conexão cai, a IA não sabe se
    gravou e manda de novo: o pedido é igual letra por letra (R-270)."""
    clausula, p = clausula_visivel(ator)
    return con.execute(
        "SELECT n.* FROM nota n WHERE n.dono_id = :eu AND n.tipo = :tipo AND n.titulo = :titulo "
        "AND n.campos_json = :campos AND n.corpo_md = :corpo AND n.visibilidade = :visivel "
        f"AND n.versao = 1 AND n.arquivada = 0 AND {clausula} ORDER BY n.criada_em DESC LIMIT 1",
        {
            **p,
            "eu": ator.pessoa_id,
            "tipo": tipo,
            "titulo": titulo,
            "campos": campos_json,
            "corpo": corpo_md or "",
            "visivel": visibilidade,
        },
    ).fetchone()


def registrar_em(
    con: sqlite3.Connection,
    ator: Ator,
    tipo: str,
    campos: dict[str, Any] | None = None,
    titulo: str | None = None,
    corpo_md: str = "",
    visibilidade: str = "escritorio",
    origem: str | None = None,
    servico: bool = True,
    avisar: bool = True,
) -> dict[str, Any]:
    """Registro dentro de uma transação aberta (outros serviços compõem várias gravações).

    `servico=False` é o registro genérico: não informa campos que só um serviço preenche.
    `avisar=False`: carga em massa, em que um aviso por nota só faria barulho.
    """
    t = catalogo.tipo(tipo)
    exigir_escrita(ator, t.nome)
    if visibilidade not in ("escritorio", "privado"):
        raise Invalido("Visibilidade deve ser 'escritorio' ou 'privado'.")
    da_equipe = ("noticia", "contrato", "organizacao", "orientacao", "risco")
    if t.nome in da_equipe and visibilidade == "privado":
        raise Invalido("Privado, ninguém mais acompanha.", "Registre sem `visibilidade`.")
    # em branco é o mesmo que não dizer: há IA que manda o formulário inteiro
    informados = {k: v for k, v in (campos or {}).items() if v not in (None, "")}
    da_casa: list[str] = []
    if not servico:
        informados, da_casa = catalogo.acomodar(t, informados)
    if t.nome == "valor":
        informados = dinheiro.preparar(informados, {})
    campos = _na_ordem(t, {**t.padroes, **{k: v for k, v in informados.items() if v is not None}})

    da_conta: list[str] = []
    escritas = tuple(c for c in ("data_fatal", "data_interna") if campos.get(c))
    if t.nome == "prazo":
        campos, da_conta = contagem.preencher_prazo(con, campos)
    elif t.nome == "caso" and not servico:
        da_conta = _quem_cuida(con, ator, campos)

    for campo, info in t.protegidos.items():
        if info.get("so_servico") and campo in campos and not servico:
            raise EstadoProtegido(
                f"O campo '{campo}' de {t.nome} é preenchido pelo sistema.",
                f"Use `{info['ferramenta']}`.",
                regra=f"R-92; {info.get('regra', '')}".strip("; "),
            )
        inicial = info.get("inicial")
        if inicial is None:
            continue
        if campos.get(campo) in info.get("ao_registrar", []):
            continue
        if campo in campos and campos[campo] != inicial:
            raise EstadoProtegido(
                f"Um {t.nome} sempre nasce com {campo} = '{inicial}'.",
                f"Registre sem o campo '{campo}' e depois use `{info['ferramenta']}`.",
                regra=f"R-92; {info.get('regra', '')}".strip("; "),
            )
        campos[campo] = inicial

    if t.nome == "processo" and not servico:
        da_conta = _numero_do_processo(campos)
    if not servico:
        da_conta = [*da_conta, *_de_quem_e(con, ator, t.nome, campos)]
    t.validar(campos)
    alvos = _resolver_refs(con, ator, t, campos)
    _regras_do_tipo(con, ator, t, campos, None)
    avisou: list[str] = []
    if t.nome == "prazo" and not campos.get("opcoes"):
        avisou = cuidados.da_data(con, campos, escritas)
    elif t.nome == "compromisso" and avisar:  # na carga em massa, seria a agenda toda por linha
        avisou = cuidados.da_agenda(con, ator, campos)
    da_conta = [*da_conta, *avisou]
    if t.nome == "tarefa":
        _ligada_a_outra(con, campos, {})
    if t.nome in ("prazo", "tarefa"):
        _andamento(campos, {})
    if t.nome in ("cliente", "caso"):
        da_conta = da_conta + leads.herdar(con, ator, t.nome, campos)
    _recusar_ja_trazida(con, ator, t.nome, campos)
    if t.nome == "contrato" and campos["situacao"] == "assinado" and not campos.get("link"):
        da_conta = ["Falta o `link` do contrato assinado no Drive."]
    titulo_final = catalogo.uma_linha(titulo or "") or _titulo(con, t, campos)
    if not titulo_final:
        raise Invalido("A nota precisa de um título.", "Informe `titulo`.")
    campos_json = json.dumps(campos, ensure_ascii=False)
    limites.exigir_tamanho(titulo_final, campos_json, corpo_md or "", servico)
    limites.exigir_espaco(con, t.nome, len(campos_json) + len(corpo_md or ""))
    da_conta = list(da_conta)
    ja = None
    if not servico:
        ja = _igual(con, ator, t.nome, titulo_final, campos_json, corpo_md, visibilidade)
    if ja:
        if ja["criada_em"] >= ha_pouco():
            return {
                **_resumo(ja),
                "repetida": True,
                "mensagem": f"Já estava registrado ({t.nome}): {titulo_final}. Não dupliquei. "
                "Se é mesmo outro, mande de novo com algo que o distinga.",
            }
        if t.nome in ("tarefa", "pedido", "compromisso"):
            da_conta.append(
                f"Já havia outro igual, registrado {dizer_passado(local(ja['criada_em']))} "
                f"({ja['id']}). Diga à pessoa: se é o mesmo, um dos dois sobra."
            )
    nota_id = novo_id(t.prefixo)
    caso_id = _caso_de(t, nota_id, alvos)
    momento = agora()
    nota = {
        "id": nota_id,
        "tipo": t.nome,
        "titulo": titulo_final,
        "corpo_md": corpo_md or "",
        "campos_json": campos_json,
        "dono_id": ator.pessoa_id,
        "visibilidade": visibilidade,
        "caso_id": caso_id,
        "sigiloso": 1 if (t.nome == "caso" and campos.get("sigiloso")) else 0,
        "origem": origem or f"{ator.pessoa_id} via {ator.via}",
        "versao": 1,
        "agora": momento,
    }
    con.execute(
        "INSERT INTO nota (id, tipo, titulo, corpo_md, campos_json, dono_id, visibilidade, "
        "caso_id, sigiloso, origem, versao, criada_em, atualizada_em) VALUES "
        "(:id, :tipo, :titulo, :corpo_md, :campos_json, :dono_id, :visibilidade, :caso_id, "
        ":sigiloso, :origem, :versao, :agora, :agora)",
        nota,
    )
    codigos.criar(con, t.nome, nota_id)
    _vinculos_automaticos(con, ator, t, nota_id, campos)
    if t.nome == "caso":
        _participantes(con, nota_id, campos)
    _fechou(con, ator, t.nome, nota_id, campos)
    da_conta = da_conta + _quem_faz_enxerga(con, ator, t.nome, nota_id, caso_id, campos)
    _indexar(con, nota_id, titulo_final, nota["corpo_md"], campos, nova=True)
    evento(
        con,
        ator,
        "registrou",
        nota_id,
        antes={"_avisou": avisou} if avisou else None,
        depois={"titulo": titulo_final, "campos": campos},  # o texto está na nota (R-252)
    )
    if t.nome == "processo":
        da_conta = da_conta + propositura.distribuiu(con, ator, caso_id, campos)
    if t.nome == "conhecimento" and visibilidade == "escritorio":
        da_conta = da_conta + _cita_cliente(con, ator, titulo_final, nota["corpo_md"])
    if t.nome == "tarefa":
        da_conta = da_conta + _depois_do_fatal(con, ator, caso_id, campos, {})
    alertas = da_casa + da_conta
    if t.nome == "prazo" and avisar:  # na carga em massa, cada prazo abriria tarefas
        alertas = alertas + fluxos.ao_registrar_prazo(con, nota_id)
    if t.nome == "feriado" and avisar:
        alertas = alertas + fluxos.dia_sem_expediente(con, ator, nota_id)
    if avisar:
        alertas = alertas + avisos.apos_gravar(
            con, ator, t.nome, nota_id, campos, None, nota["corpo_md"], ""
        )
    return {
        **_resumo(nota),
        "mensagem": f"Registrado ({t.nome}): {titulo_final}.",
        **({"alertas": alertas} if alertas else {}),
    }


def _fechou(
    con: sqlite3.Connection, ator: Ator, tipo: str, nota_id: str, campos: dict[str, Any]
) -> None:
    """O possível cliente que virou cliente ou caso muda de etapa, e os documentos dele vão junto
    (R-213)."""
    if tipo not in ("cliente", "caso") or not (lead := campos.get("lead_origem")):
        return
    atual = con.execute("SELECT campos_json FROM nota WHERE id = ?", (lead,)).fetchone()
    if json.loads(atual["campos_json"])["etapa"] != "virou_cliente":
        fechou = {"etapa": "virou_cliente", "motivo_perda": None}
        regravar(con, ator, lead, fechou, "virou cliente")
    dono = nota_id if tipo == "cliente" else campos["cliente"]
    for doc in leads.documentos_soltos(con, lead):
        regravar(con, ator, doc, {"cliente": dono}, "passou ao cliente")


QUEM_FAZ = {
    "prazo": "responsavel",
    "tarefa": "quem",
    "compromisso": "dono",
    "pedido": "para",
    "pendencia": "para",
    "documento": "revisor",
}


@lru_cache(maxsize=20_000)
def _palavras(nome: str) -> tuple[str, ...]:
    return tuple(re.findall(r"[a-z0-9]+", pessoas.normalizar(nome)))


def _cita_cliente(con: sqlite3.Connection, ator: Ator, *textos: str) -> list[str]:
    """Tese e modelo ficam à vista de todos: nome de cliente não entra (R-190)."""
    palavras = re.findall(r"[a-z0-9]+", pessoas.normalizar(" ".join(textos)))
    texto, presentes = f" {' '.join(palavras)} ", set(palavras)
    clausula, p = clausula_visivel(ator)
    for x in con.execute(f"SELECT n.titulo FROM nota n WHERE n.tipo = 'cliente' AND {clausula}", p):
        nome = _palavras(x["titulo"])
        if len(nome) > 1 and nome[0] in presentes and f" {' '.join(nome)} " in texto:
            return [
                f"O texto cita {x['titulo']}, e o conhecimento fica à vista de todos: tire o nome "
                "do cliente."
            ]
    return []


INCLUEM = ("socio", "controladoria", "advogado", "secretaria")


def alcanca(con: sqlite3.Connection, ator: Ator, pessoa_id: str, nota_id: str) -> bool:
    """A pessoa vê a nota, ou passaria a ver ao receber trabalho nela (R-191)."""
    if avisos.enxerga(con, pessoa_id, nota_id):
        return True
    alvo = avisos.como_ator(con, pessoa_id)
    caso = con.execute(
        "SELECT c.sigiloso FROM nota n JOIN nota c ON c.id = n.caso_id "
        "WHERE n.id = ? AND n.visibilidade = 'escritorio' AND c.visibilidade = 'escritorio'",
        (nota_id,),
    ).fetchone()
    return bool(
        caso
        and not caso["sigiloso"]
        and alvo
        and alvo.papel in PODEM_VER_TUDO
        and ator.papel in INCLUEM
        and ator.escopo == "total"
    )


def _abrir_o_caso(
    con: sqlite3.Connection, ator: Ator, pessoa_id: str, nota_id: str, caso_id: str | None
) -> list[str]:
    """Quem recebe trabalho num caso não sigiloso entra na equipe dele, à vista de todos (R-191)."""
    if (
        not caso_id
        or avisos.enxerga(con, pessoa_id, nota_id)
        or not alcanca(con, ator, pessoa_id, nota_id)
    ):
        return []
    caso = con.execute("SELECT titulo, campos_json FROM nota WHERE id = ?", (caso_id,)).fetchone()
    equipe = json.loads(caso["campos_json"]).get("participantes", [])
    regravar(con, ator, caso_id, {"participantes": [*equipe, pessoa_id]}, "incluiu no caso")
    nome = pessoas.nomes(con).get(pessoa_id)
    return [f"{nome} entrou na equipe do caso {caso['titulo']}: agora vê tudo o que há nele."]


def _quem_faz_enxerga(
    con: sqlite3.Connection,
    ator: Ator,
    tipo: str,
    nota_id: str,
    caso_id: str | None,
    campos: dict[str, Any],
) -> list[str]:
    """Trabalho dado a quem não o vê some sem ninguém saber: abre o caso ou é recusado (R-109)."""
    pessoa = campos.get(QUEM_FAZ.get(tipo, ""))
    if (
        pessoa
        and con.execute(
            "SELECT 1 FROM pessoa p LEFT JOIN ia ON ia.pessoa_id = p.id "
            "WHERE p.id = ? AND p.papel = 'agente' AND ia.pessoa_id IS NULL",
            (pessoa,),
        ).fetchone()
    ):
        raise Invalido(
            f"Ninguém responde pela IA {pessoas.nomes(con).get(pessoa)}: ela não recebe trabalho.",
            "Um sócio informa o responsável em `montar_escritorio`.",
            regra="R-134",
        )
    if not pessoa:
        return []
    aberto = _abrir_o_caso(con, ator, pessoa, nota_id, caso_id)
    if not avisos.enxerga(con, pessoa, nota_id):
        raise Invalido(
            f"{pessoas.nomes(con).get(pessoa)} não enxergaria este item: não está na equipe do "
            "caso, ou o item é privado.",
            "Inclua a pessoa em `participantes` do caso (com o ok do responsável) ou escolha "
            "outra pessoa.",
            regra="R-109, R-40",
        )
    return aberto


def atualizar(
    banco: Path,
    ator: Ator,
    nota_id: str,
    versao: int,
    campos: dict[str, Any] | None = None,
    titulo: str | None = None,
    corpo_md: str | None = None,
    acrescentar_ao_corpo: str | None = None,
) -> dict[str, Any]:
    """Muda campos (None remove o campo), título ou texto. Exige a versão lida (R-92 e conflito)."""
    with db.transacao(banco) as con:
        return atualizar_em(
            con, ator, nota_id, versao, campos, titulo, corpo_md, acrescentar_ao_corpo
        )


def atualizar_em(
    con: sqlite3.Connection,
    ator: Ator,
    nota_id: str,
    versao: int | None,
    campos: dict[str, Any] | None = None,
    titulo: str | None = None,
    corpo_md: str | None = None,
    acrescentar_ao_corpo: str | None = None,
) -> dict[str, Any]:
    linha = nota_visivel(con, ator, nota_id)
    _so_pela_ferramenta(catalogo.tipo(linha["tipo"]))
    conferir_versao(linha, versao)
    _entregue_nao_muda(linha, campos, corpo_md, acrescentar_ao_corpo)
    _publicada_nao_muda(ator, linha, campos)
    campos, da_casa = catalogo.acomodar(
        catalogo.tipo(linha["tipo"]), campos or {}, json.loads(linha["campos_json"])
    )
    if linha["tipo"] == "processo" and campos.get("numero"):
        da_casa = [*da_casa, *_numero_do_processo(campos)]
    if linha["tipo"] == "valor":
        campos = dinheiro.preparar(campos, json.loads(linha["campos_json"]))
    if linha["tipo"] == "caso":
        campos, espera_ok = _abrir_o_sigilo(con, ator, linha, campos)
        da_casa = [*da_casa, *espera_ok]
    escolheu = False
    if linha["tipo"] == "prazo":
        campos = contagem.escolher(con, json.loads(linha["campos_json"]), campos)
        if escolheu := "opcoes" in campos:
            exigir_decisao(ator)
        else:
            contagem.exigir_causa(json.loads(linha["campos_json"]), campos)
    reabrir = _data_mudou_depois_de_conferida(linha, campos)
    r = aplicar_mudanca(
        con,
        ator,
        linha,
        {**(campos or {}), "situacao": "cadastrado"} if reabrir else campos,
        titulo,
        corpo_md,
        acrescentar_ao_corpo,
        liberar=("situacao",) if reabrir else ("opcoes",) if escolheu else (),
    )
    if escolheu:
        fluxos.escolhida(con, ator, nota_id)
        fatal = json.loads(nota_visivel(con, ator, nota_id)["campos_json"])["data_fatal"]
        r["mensagem"] = (
            f"{r['titulo']}: escolhida a data, possível fatal {contagem.dizer(fatal)}. Falta outra "
            "pessoa conferir."
        )
    if r["mudou"] and linha["tipo"] in ("caso", "processo"):
        nova = (campos or {}).get("situacao")
        if "situacao" in r["mudou"] and nova in ("encerrado", "arquivado"):
            abertos = cuidados.ao_encerrar(con, ator, linha) + dinheiro.ao_encerrar(
                con, ator, linha
            )
            r["alertas"] = [*r.get("alertas", []), *abertos]
    if da_casa:
        r["alertas"] = [*da_casa, *r.get("alertas", [])]
    if reabrir:
        r["alertas"] = [
            *r.get("alertas", []),
            "A data fatal mudou: o prazo voltou a pedir a conferência de outra pessoa.",
        ]
    return r


def _entregue_nao_muda(linha: sqlite3.Row, campos: Any, *textos: str | None) -> None:
    """Quem conferiu, conferiu aquele link ou aquele texto (R-105)."""
    if linha["tipo"] != "documento" or not json.loads(linha["campos_json"]).get("papel"):
        return
    if any(t is not None for t in textos) or "link" in (campos or {}):
        raise Invalido(
            "O que foi entregue não muda depois.",
            "Entregue a versão nova com `entregar`.",
            regra="R-105",
        )


def _publicada_nao_muda(ator: Ator, linha: sqlite3.Row, campos: Any) -> None:
    """O que o diário publicou é prova: a correção entra ao lado, com autor (R-395)."""
    if linha["tipo"] != "publicacao":
        return
    atuais = json.loads(linha["campos_json"])
    muda = [
        c for c in ("teor", "data", "fonte") if c in (campos or {}) and campos[c] != atuais.get(c)
    ]
    rascunho = atuais.get("destino", "nova") == "nova" and not atuais.get("achada_por")
    if muda and not (rascunho and linha["dono_id"] == ator.pessoa_id):
        raise Conflito(
            "O texto e o dia da publicação não mudam: são a prova do que saiu.",
            "Há erro? Escreva um `comentario` ligado a ela, com o que corrige. A data de um prazo "
            "muda no próprio prazo.",
            regra="R-395",
        )


def _abrir_o_sigilo(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, campos: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """Mostrar à equipe um caso sigiloso que é de outro não tem volta: quem leu, leu (R-387)."""
    atuais = json.loads(linha["campos_json"])
    dele = atuais.get("responsavel")
    if not atuais.get("sigiloso") or "sigiloso" not in campos or campos["sigiloso"] is True:
        return campos, []
    if dele in (None, ator.pessoa_id):
        return campos, []
    outros = espera.quem_segura(con, ator, dele)
    if not outros:
        return campos, []
    exigir_decisao(ator)
    frase = f"tirar o sigilo de {linha['titulo']}"
    fora = "tirar o sigilo de um caso"  # por e-mail, sem dizer qual
    dito = espera.comecar(con, ator, "sigilo", linha["id"], frase, outros, None, fora)
    return {k: v for k, v in campos.items() if k != "sigiloso"}, [dito]


@espera.faz("sigilo")
def _abrir_agora(con: sqlite3.Connection, ator: Ator, alvo: str, x: dict[str, Any]) -> None:
    aplicar_mudanca(con, ator, nota_visivel(con, ator, alvo), {"sigiloso": None})


def _data_mudou_depois_de_conferida(linha: sqlite3.Row, campos: dict[str, Any] | None) -> bool:
    """R-03: a conferência vale para a data conferida, não para outra."""
    if linha["tipo"] != "prazo" or not (campos or {}).get("data_fatal"):
        return False
    atuais = json.loads(linha["campos_json"])
    if "situacao" in campos or campos["data_fatal"] == atuais["data_fatal"]:
        return False
    if atuais["situacao"] in ("cumprido", "dispensado", "perdido"):
        raise Conflito("Este prazo já foi encerrado.", "Reabra com `encerrar` se for erro.")
    return atuais["situacao"] != "cadastrado"


def _corpo_mudou(antes: str, depois: str) -> dict[str, Any]:
    """O que o histórico guarda do texto: só o que não dá para tirar da própria nota (R-252)."""
    inicio = antes.rstrip()
    if inicio and depois.startswith(inicio):
        return {"antes": {"letras": len(inicio)}, "depois": {"acrescentou": len(depois)}}
    return {"antes": antes, "depois": {"letras": len(depois)}}


NAO_MUDA = ("leu_arquivo", "baixou", "vinculou")
DESFEZ = "desfez a última mudança"


def desfazer(banco: Path, ator: Ator, nota_id: str) -> dict[str, Any]:
    """Volta a nota a como estava antes do último `atualizar`. Chamado de novo, volta mais um.
    A que foi tirada da vista volta às listas (R-385)."""
    with db.transacao(banco) as con:
        if voltou := _devolver(con, ator, nota_id):
            return voltou
        linha = nota_visivel(con, ator, nota_id)
        _so_pela_ferramenta(catalogo.tipo(linha["tipo"]))
        eventos = con.execute(
            "SELECT id, acao, antes_json, quando FROM evento WHERE nota_id = ? "
            f"AND acao NOT IN ({', '.join('?' * len(NAO_MUDA))}) ORDER BY id DESC",
            (nota_id, *NAO_MUDA),
        )
        ate = None
        for x in eventos:
            if ate is not None and x["id"] >= ate:
                continue
            if x["acao"] != DESFEZ:
                break
            ate = json.loads(x["antes_json"])["_ate"]
        else:
            x = None
        if not x or x["acao"] != "atualizou":
            raise Invalido(
                "Não há o que desfazer: a última mudança desta nota não foi por `atualizar`.",
                'Veja o que houve: `painel` com `relatorio` {"tipo": "historico", "id": …}.',
                regra="R-253",
            )
        # o que começa por _ é do histórico, e não campo
        antes = {k: v for k, v in json.loads(x["antes_json"]).items() if k[0] != "_"}
        titulo, corpo = antes.pop("titulo", None), antes.pop("corpo_md", None)
        # a conferência não volta com a data: outra pessoa confere de novo (R-03)
        antes.pop("situacao", None)
        if da_agenda := set(antes) & set(catalogo.tipo(linha["tipo"]).protegidos):
            raise Invalido(
                f"Mudou também {' e '.join(sorted(da_agenda))}, que não volta por aqui.",
                "Use `mover_compromisso` com o valor de antes.",
                regra="R-96",
            )
        if isinstance(corpo, dict):
            corpo = linha["corpo_md"][: corpo["letras"]]
        _entregue_nao_muda(linha, antes, corpo)
        reabrir = _data_mudou_depois_de_conferida(linha, antes)
        r = aplicar_mudanca(
            con,
            ator,
            linha,
            {**antes, "situacao": "cadastrado"} if reabrir else antes,
            titulo,
            corpo,
            liberar=("situacao",) if reabrir else (),
            acao=DESFEZ,
            marca={"_ate": x["id"]},
        )
    return {**r, "mensagem": f"{r['titulo']}: voltou a como estava antes da última mudança."}


# o que entra por engano. Prazo se encerra com o motivo; publicação, documento e pedido são registro
# do que houve, e mudam pelas próprias ferramentas
SE_TIRA = (
    "tarefa",
    "compromisso",
    "nota",
    "comentario",
    "conhecimento",
    "contato",
    "contrato",
    "valor",
    "feriado",
    "termo",
    "ferramenta",
    "lead",
    "caso",
    "cliente",
    "processo",
)
JA_VALEU = {
    "tarefa": ("situacao", ("feito",), "A tarefa já foi feita e conta no histórico."),
    "valor": ("situacao", ("pago",), "O valor já foi pago e conta no financeiro."),
    "contrato": ("situacao", ("assinado",), "O contrato está assinado: ponha em encerrado."),
}
MAX_TIRAR = 20  # por dia, de cada pessoa: mais que isso é engano ou IA em laço


def tirar(banco: Path, ator: Ator, nota_id: str) -> dict[str, Any]:
    """Sai da vista o que entrou por engano, sem apagar: `desfazer` traz de volta (R-385)."""
    exigir_decisao(ator)
    with db.transacao(banco) as con:
        linha = nota_visivel(con, ator, nota_id)
        tipo, titulo, campos = linha["tipo"], linha["titulo"], json.loads(linha["campos_json"])
        _se_tira(tipo)
        exigir_escrita(ator, tipo)
        dela = (linha["dono_id"], campos.get("dono"))
        if ator.papel not in ("socio", "controladoria") and (
            ator.papel == "agente" or tipo == "feriado" or ator.pessoa_id not in dela
        ):
            raise SemPermissao(
                "Quem tira é quem criou, um sócio ou a controladoria.",
                "Peça a um deles, com o id e o motivo.",
                regra="R-385",
            )
        pode_sair(con, ator, linha)
        hoje_ja = con.execute(
            "SELECT count(*) FROM evento WHERE acao = ? AND pessoa_id = ? AND quando >= ?",
            (wiki.TIROU, ator.pessoa_id, _ha_um_dia()),
        ).fetchone()[0]
        if hoje_ja >= MAX_TIRAR:
            raise Conflito(
                f"Já saíram {MAX_TIRAR} itens em um dia: pare e confira com a pessoa.",
                "A página `apaguei` mostra o que saiu e como volta. Importação errada se desfaz "
                "inteira, com o id dela.",
                regra="R-385",
            )
        donos = [campos.get(c) for c in ("quem", "dono", "responsavel")] + [linha["dono_id"]]
        de = {x for x in donos if x and x != ator.pessoa_id}
        marca = espera.frear(con, ator, next((x for x in donos if x), None))
        for outro in de:
            avisos.avisar(con, ator, outro, "saiu", nota_id)
        arquivar_em(con, ator, nota_id, wiki.TIROU, marca)
    alertas = (
        ["Prazo já contado com este feriado não se refaz sozinho: confira os abertos."]
        if tipo == "feriado"
        else []
    )
    return {
        "id": nota_id,
        "titulo": titulo,
        "alertas": alertas,
        "mensagem": " ".join(
            [
                f"{titulo} saiu da vista. Não foi apagado: `decidir` desfazer com {nota_id} traz "
                "de volta.",
                *alertas,
            ]
        ),
    }


def _se_tira(tipo: str) -> None:
    if tipo not in SE_TIRA:
        raise Invalido(
            f"{catalogo.tipo(tipo).nome.capitalize()} não se tira da lista: é registro do que "
            "aconteceu.",
            "Prazo que não corre mais: `encerrar`, com o motivo. O resto: página `apaguei`.",
            regra="R-385",
        )


def pode_sair(con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row) -> None:
    """O que já valeu, ou de que outra coisa depende, não sai da vista. Quem pode tirar é outra
    pergunta, de quem chama."""
    _se_tira(linha["tipo"])
    campo, valores, porque = JA_VALEU.get(linha["tipo"], ("", (), ""))
    if json.loads(linha["campos_json"]).get(campo) in valores:
        raise Conflito(porque, "Foi engano? Corrija a situação antes.", regra="R-385")
    _nada_depende(con, ator, linha)


def _ha_um_dia() -> str:
    return (datetime.fromisoformat(agora()) - timedelta(days=1)).isoformat()


def _nada_depende(con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row) -> None:
    """Tirar o cliente com caso aberto deixaria o caso sem dono: primeiro o que está ligado."""
    clausula, p = clausula_visivel(ator)
    ligadas = con.execute(
        f"SELECT n.titulo, coalesce({clausula}, 0) AS vejo FROM nota n WHERE n.arquivada = 0 "
        "AND n.id != :id AND n.tipo != 'comentario' AND (n.caso_id = :id OR EXISTS (SELECT 1 "
        "FROM vinculo v WHERE v.origem_id = n.id AND v.destino_id = :id)) "
        "ORDER BY n.criada_em LIMIT 50",
        {**p, "id": linha["id"]},
    ).fetchall()
    if not ligadas:
        return
    nomes = [x["titulo"] for x in ligadas if x["vejo"]][:5]
    raise Conflito(
        f"Não dá para tirar {linha['titulo']}: há o que depende disso"
        + (f" ({'; '.join(nomes)})." if nomes else "."),
        "Acabou? Mude a situação para encerrado. Está em dobro? `arrumar` junta os dois. Entrou "
        "tudo por engano? Tire antes o que está ligado.",
        regra="R-385",
    )


def _devolver(con: sqlite3.Connection, ator: Ator, nota_id: str) -> dict[str, Any] | None:
    clausula, p = clausula_visivel(ator, tirada=True)
    linha = con.execute(
        f"SELECT n.* FROM nota n WHERE n.id = :id AND {clausula}", {**p, "id": nota_id}
    ).fetchone()
    if not linha:
        return None
    foi = con.execute(
        "SELECT acao FROM evento WHERE nota_id = ? ORDER BY id DESC LIMIT 1", (nota_id,)
    ).fetchone()
    if not foi or foi["acao"] != wiki.TIROU:
        return None  # saiu por outro caminho (juntada, importação desfeita), que tem a sua volta
    exigir_escrita(ator, linha["tipo"])
    preso = con.execute(
        "SELECT d.id, d.titulo FROM vinculo v JOIN nota d ON d.id = v.destino_id "
        "WHERE v.origem_id = ? AND v.automatico = 1 AND d.arquivada = 1 LIMIT 1",
        (nota_id,),
    ).fetchone()
    if preso:
        raise Conflito(
            f"Antes, traga de volta {preso['titulo']}.",
            f"`decidir` desfazer com {preso['id']}, e depois este.",
            regra="R-385",
        )
    devolver_em(con, ator, nota_id)
    campos = json.loads(linha["campos_json"])
    for outro in {campos.get("quem"), campos.get("dono")} - {None, ator.pessoa_id}:
        avisos.avisar(con, ator, outro, "voltou", nota_id)
    return {
        "id": nota_id,
        "titulo": linha["titulo"],
        "mensagem": f"{linha['titulo']} voltou, como estava.",
    }


def devolver_em(con: sqlite3.Connection, ator: Ator, nota_id: str) -> None:
    con.execute(
        "UPDATE nota SET arquivada = 0, versao = versao + 1, atualizada_em = ? WHERE id = ?",
        (agora(), nota_id),
    )
    evento(con, ator, "trouxe de volta", nota_id)


def cliente_do_caso(con: sqlite3.Connection, ator: Ator, caso_id: str | None) -> str:
    """O nome do cliente, se a pessoa o vê e o título do caso não o traz: "Guarda" sozinho não diz
    de quem é."""
    if not caso_id:
        return ""
    clausula, p = clausula_visivel(ator)
    x = con.execute(
        "SELECT n.titulo, k.titulo AS caso FROM nota k JOIN nota n "
        "ON n.id = json_extract(k.campos_json, '$.cliente') "
        f"WHERE k.id = :caso AND {clausula}",
        {**p, "caso": caso_id},
    ).fetchone()
    if not x or pessoas.normalizar(x["titulo"]) in pessoas.normalizar(x["caso"]):
        return ""
    return x["titulo"]


def conferir_versao(linha: sqlite3.Row, versao: int | None) -> None:
    if versao is not None and linha["versao"] != versao:
        raise Conflito(
            f"A nota mudou desde que você leu (você tem a versão {versao}, a atual é "
            f"{linha['versao']}).",
            "Leia de novo com `ler` e refaça a alteração sobre a versão atual.",
        )


def aplicar_mudanca(
    con: sqlite3.Connection,
    ator: Ator,
    linha: sqlite3.Row,
    campos: dict[str, Any] | None = None,
    titulo: str | None = None,
    corpo_md: str | None = None,
    acrescentar_ao_corpo: str | None = None,
    liberar: tuple[str, ...] = (),
    acao: str = "atualizou",
    avisar: bool = True,
    conferir_papel: bool = True,
    marca: dict[str, Any] | None = None,
    ver_agenda: bool = True,
) -> dict[str, Any]:
    """Grava uma mudança numa nota já lida e visível.

    `liberar` lista os campos protegidos que o serviço chamador pode mudar, porque ele mesmo
    aplica a regra (ex.: `agenda.mover` libera `quando` e `dono`). O `atualizar` não libera nada.
    `conferir_papel=False`: a mudança é consequência de um ato que o serviço já autorizou (ex.: o
    estagiário entrega a minuta e o prazo passa a "em revisão").
    `ver_agenda=False`: arrastar troca horários um a um, e no meio do caminho tudo se choca.
    """
    nota_id = linha["id"]
    t = catalogo.tipo(linha["tipo"])
    if conferir_papel:
        exigir_escrita(ator, t.nome)
    antigos = json.loads(linha["campos_json"])
    novos = dict(antigos)
    for campo, valor in (campos or {}).items():
        if valor is None:
            novos.pop(campo, None)
        else:
            novos[campo] = valor

    novos = _na_ordem(t, novos)
    t.validar(novos)
    alvos = _resolver_refs(con, ator, t, novos, antigos)  # antes da checagem: nome vira id

    for campo, info in t.protegidos.items():
        if campo not in liberar and novos.get(campo) != antigos.get(campo):
            raise EstadoProtegido(
                f"O campo '{campo}' de {t.nome} não muda por aqui.",
                info.get("em_vez")
                or f"Use a ferramenta `{info['ferramenta']}`, que aplica as regras do escritório.",
                regra=f"R-92; {info.get('regra', '')}".strip("; "),
            )
    _regras_do_tipo(con, ator, t, novos, antigos)
    if t.nome == "tarefa":
        _ligada_a_outra(con, novos, antigos, nota_id)
    if t.nome == "prazo" and novos["data_fatal"] != antigos["data_fatal"]:
        for campo in ("motivo_da_data", "causa_da_data"):
            if campo not in (campos or {}):
                novos.pop(campo, None)  # era da mudança de antes
    if t.nome in ("prazo", "tarefa"):
        _andamento(novos, antigos)
    caso_id = _caso_de(t, nota_id, alvos)

    titulo_novo = linha["titulo"]
    if titulo is not None and titulo.strip():
        titulo_novo = catalogo.uma_linha(titulo)
    elif linha["titulo"] == _titulo(con, t, antigos):
        titulo_novo = _titulo(con, t, novos) or linha["titulo"]

    corpo_novo = linha["corpo_md"] if corpo_md is None else corpo_md
    if acrescentar_ao_corpo:
        corpo_novo = (corpo_novo.rstrip() + "\n\n" + acrescentar_ao_corpo.strip()).strip()

    mudou = {
        c: {"antes": antigos.get(c), "depois": novos.get(c)}
        for c in sorted(set(antigos) | set(novos))
        if antigos.get(c) != novos.get(c)
    }
    if titulo_novo != linha["titulo"]:
        mudou["titulo"] = {"antes": linha["titulo"], "depois": titulo_novo}
    if corpo_novo != linha["corpo_md"]:
        mudou["corpo_md"] = _corpo_mudou(linha["corpo_md"], corpo_novo)
    if not mudou:
        return {**_resumo(linha), "mudou": [], "mensagem": "Nada mudou."}
    campos_json = json.dumps(novos, ensure_ascii=False)
    cresceu = len(titulo_novo + campos_json + corpo_novo) - len(
        linha["titulo"] + linha["campos_json"] + linha["corpo_md"]
    )
    if cresceu > 0:  # encurtar sempre pode
        limites.exigir_tamanho(titulo_novo, campos_json, corpo_novo, servico=bool(liberar))
        if cresceu > limites.CURTO:
            limites.exigir_espaco(con)

    marca, avisou = dict(marca or {}), []
    if t.nome == "prazo":
        escritas = tuple(c for c in ("data_fatal", "data_interna") if c in mudou)
        if escritas and not antigos.get("opcoes"):  # a opção escolhida já veio contada
            avisou = cuidados.da_data(con, novos, escritas)
        vencido = cuidados.venceu(antigos, novos)
        if vencido:
            marca["_venceu"] = antigos["data_fatal"]
    elif t.nome == "compromisso" and ver_agenda and {"quando", "dono", "duracao_min"} & set(mudou):
        avisou = cuidados.da_agenda(con, ator, novos, nota_id)
    if avisou:
        marca["_avisou"] = avisou

    era, ficou = len(linha["corpo_md"]), len(corpo_novo)
    if acao == "atualizou" and era > 400 and ficou < era / 2:  # IA que manda só o trecho novo
        avisou = [
            *avisou,
            f"O texto encolheu de {era} para {ficou} letras. Era para substituir tudo? Se não, "
            "`decidir` desfazer traz o de antes; para somar, use `acrescentar_ao_corpo`.",
        ]

    nova_versao = linha["versao"] + 1
    con.execute(
        "UPDATE nota SET titulo = ?, corpo_md = ?, campos_json = ?, caso_id = ?, "
        "sigiloso = ?, versao = ?, atualizada_em = ? WHERE id = ?",
        (
            titulo_novo,
            corpo_novo,
            campos_json,
            caso_id,
            1 if (t.nome == "caso" and novos.get("sigiloso")) else 0,
            nova_versao,
            agora(),
            nota_id,
        ),
    )
    _vinculos_automaticos(con, ator, t, nota_id, novos)
    if t.nome == "caso":
        _participantes(con, nota_id, novos)
    if caso_id != linha["caso_id"]:
        _propagar_caso(con, nota_id, caso_id)
    if novos.get("lead_origem") != antigos.get("lead_origem"):
        _fechou(con, ator, t.nome, nota_id, novos)
    _indexar(con, nota_id, titulo_novo, corpo_novo, novos)
    evento(
        con,
        ator,
        acao,
        nota_id,
        antes={k: v["antes"] for k, v in mudou.items()} | marca,
        depois={k: v["depois"] for k, v in mudou.items()},
    )
    resumo = {
        "id": nota_id,
        "tipo": t.nome,
        "titulo": titulo_novo,
        "versao": nova_versao,
        "caso_id": caso_id,
    }
    quem = novos.get(QUEM_FAZ.get(t.nome, ""))
    alertas = avisou
    if quem and quem != antigos.get(QUEM_FAZ[t.nome]):
        alertas = alertas + _abrir_o_caso(con, ator, quem, nota_id, caso_id)
    if t.nome == "conhecimento" and linha["visibilidade"] == "escritorio":
        alertas = _cita_cliente(con, ator, titulo_novo, corpo_novo)
    if t.nome == "feriado" and avisar:
        alertas += fluxos.dia_sem_expediente(con, ator, nota_id)
    if t.nome == "tarefa":
        alertas = alertas + _depois_do_fatal(con, ator, caso_id, novos, antigos)
    if t.nome == "prazo":
        alertas = alertas + fluxos.prazo_mudou(con, ator, nota_id, antigos, novos)
        if vencido:  # sempre, mesmo onde o resto não avisa: é o que não pode passar calado
            alertas += avisos.mexeu_vencido(con, ator, nota_id, novos, antigos)
    if avisar:
        alertas += avisos.apos_gravar(
            con, ator, t.nome, nota_id, novos, antigos, corpo_novo, linha["corpo_md"]
        )
    return {
        **resumo,
        "mudou": sorted(mudou),
        "mensagem": f"Atualizado: {titulo_novo}.",
        **({"alertas": alertas} if alertas else {}),
    }


def arquivar_em(
    con: sqlite3.Connection,
    ator: Ator,
    nota_id: str,
    acao: str,
    marca: dict[str, str] | None = None,
) -> None:
    """Sai das listas e continua no histórico. Quem chama já autorizou."""
    con.execute(
        "UPDATE nota SET arquivada = 1, versao = versao + 1, atualizada_em = ? WHERE id = ?",
        (agora(), nota_id),
    )
    evento(con, ator, acao, nota_id, antes=marca or None)


def regravar(
    con: sqlite3.Connection,
    ator: Ator,
    nota_id: str,
    campos: dict[str, Any],
    acao: str,
    corpo_md: str | None = None,
) -> None:
    """Grava a consequência de algo já autorizado, mesmo numa nota que `ator` não vê.

    Quem chama confere a permissão antes. Ex.: juntar dois cadastros do mesmo cliente corrige a
    referência em todos os casos dele, inclusive num sigiloso, que a pessoa nem fica sabendo.
    """
    linha = con.execute("SELECT * FROM nota WHERE id = ?", (nota_id,)).fetchone()
    t = catalogo.tipo(linha["tipo"])
    antigos = json.loads(linha["campos_json"])
    novos = _na_ordem(t, {k: v for k, v in {**antigos, **campos}.items() if v is not None})
    t.validar(novos)
    titulo = linha["titulo"]
    if titulo == _titulo(con, t, antigos):
        titulo = _titulo(con, t, novos) or titulo
    corpo = linha["corpo_md"] if corpo_md is None else corpo_md
    con.execute(
        "UPDATE nota SET titulo = ?, corpo_md = ?, campos_json = ?, versao = versao + 1, "
        "atualizada_em = ? WHERE id = ?",
        (titulo, corpo, json.dumps(novos, ensure_ascii=False), agora(), nota_id),
    )
    _vinculos_automaticos(con, ator, t, nota_id, novos)
    if t.nome == "caso":
        _participantes(con, nota_id, novos)
    _indexar(con, nota_id, titulo, corpo, novos)
    mudou = [c for c in campos if antigos.get(c) != novos.get(c)]
    antes, depois = {c: antigos.get(c) for c in mudou}, {c: novos.get(c) for c in mudou}
    if corpo != linha["corpo_md"]:
        antes["corpo_md"], depois["corpo_md"] = linha["corpo_md"], corpo
    evento(con, ator, acao, nota_id, antes=antes, depois=depois)


def vincular(
    banco: Path, ator: Ator, origem_id: str, destino_id: str, rotulo: str = "relacionado"
) -> dict[str, Any]:
    with db.transacao(banco) as con:
        return vincular_em(con, ator, origem_id, destino_id, rotulo)


def vincular_em(
    con: sqlite3.Connection,
    ator: Ator,
    origem_id: str,
    destino_id: str,
    rotulo: str = "relacionado",
) -> dict[str, Any]:
    rotulo = re.sub(r"[^a-z0-9_]+", "_", rotulo.strip().lower()).strip("_")[:40] or "relacionado"
    if origem_id == destino_id:
        raise Invalido("Uma nota não se vincula a ela mesma.")
    origem = nota_visivel(con, ator, origem_id)
    nota_visivel(con, ator, destino_id)
    exigir_escrita(ator, origem["tipo"])
    novo = con.execute(
        "INSERT OR IGNORE INTO vinculo "
        "(origem_id, destino_id, rotulo, automatico, criado_por, criado_em) "
        "VALUES (?, ?, ?, 0, ?, ?)",
        (origem_id, destino_id, rotulo, ator.pessoa_id, agora()),
    ).rowcount
    if novo:
        evento(con, ator, "vinculou", origem_id, depois={"destino": destino_id, "rotulo": rotulo})
    return {
        "origem": origem_id,
        "destino": destino_id,
        "rotulo": rotulo,
        "mensagem": "Vínculo criado." if novo else "Esse vínculo já existia.",
    }


# ---------------------------------------------------------------- leitura


def ler(banco: Path, ator: Ator, nota_id: str, eventos: int = 10) -> dict[str, Any]:
    with db.leitura(banco) as con:
        nota_id = codigos.nota_de(con, nota_id) or nota_id
        linha = nota_visivel(con, ator, nota_id)
        clausula, params = clausula_visivel(ator)
        saem = con.execute(
            f"SELECT v.rotulo, n.id, n.tipo, n.titulo FROM vinculo v JOIN nota n "
            f"ON n.id = v.destino_id WHERE v.origem_id = :id AND {clausula} ORDER BY v.rotulo",
            {**params, "id": nota_id},
        ).fetchall()
        chegam = con.execute(
            f"SELECT v.rotulo, n.id, n.tipo, n.titulo FROM vinculo v JOIN nota n "
            f"ON n.id = v.origem_id WHERE v.destino_id = :id AND {clausula} "
            f"ORDER BY n.atualizada_em DESC LIMIT 50",
            {**params, "id": nota_id},
        ).fetchall()
        historico = con.execute(
            "SELECT quando, pessoa_id, via, agente, acao, antes_json, depois_json FROM evento "
            "WHERE nota_id = ? ORDER BY id DESC LIMIT ?",
            (nota_id, eventos),
        ).fetchall()
        quem = pessoas.nomes(con)
        origem_campos = _proveniencia(con, nota_id, quem)
        passos = fio.fio(con, ator, nota_id)
        codigo = codigos.de(con, nota_id)
    return {
        **_resumo(linha),
        **({"codigo": codigo} if codigo else {}),
        "campos": json.loads(linha["campos_json"]),
        "corpo_md": linha["corpo_md"],
        "visibilidade": linha["visibilidade"],
        "sigiloso": bool(linha["sigiloso"]),
        "dono": quem.get(linha["dono_id"], linha["dono_id"]),
        "origem": linha["origem"],
        "criada_em": linha["criada_em"],
        "atualizada_em": linha["atualizada_em"],
        "vinculos": [dict(v) for v in saem],
        "citada_por": [dict(v) for v in chegam],
        "historico": [
            {
                "quando": h["quando"],
                "quem": quem.get(h["pessoa_id"], h["pessoa_id"]),
                "via": h["via"],
                "agente": h["agente"],
                "acao": h["acao"],
                **_o_que_mudou(h),
            }
            for h in historico
        ],
        "origem_campos": origem_campos,
        "fio": passos,
        "_nomes": quem,
    }


def _o_que_mudou(h: sqlite3.Row) -> dict[str, Any]:
    """O valor de antes e o de depois, e o que a pessoa foi avisada na hora (R-346, R-348)."""
    antes = json.loads(h["antes_json"] or "{}") or {}
    depois = json.loads(h["depois_json"] or "{}") or {}
    r: dict[str, Any] = {"avisado": antes.get("_avisou", []), "venceu": antes.get("_venceu")}
    if h["acao"] in ("registrou", "vinculou") or not isinstance(depois, dict):
        return {**r, "mudou": []}
    mudou = [{"campo": c, "antes": antes.get(c), "depois": depois[c]} for c in depois if c in antes]
    return {**r, "mudou": mudou}


def _proveniencia(
    con: sqlite3.Connection, nota_id: str, quem: dict[str, str]
) -> dict[str, dict[str, str]]:
    """Quem pôs o valor atual de cada campo, por onde e quando (padrão do Datalake)."""
    origem: dict[str, dict[str, str]] = {}
    for ev in con.execute(
        "SELECT quando, pessoa_id, via, agente, acao, depois_json FROM evento "
        "WHERE nota_id = ? AND depois_json IS NOT NULL ORDER BY id",
        (nota_id,),
    ):
        depois = json.loads(ev["depois_json"])
        if ev["acao"] == "registrou":
            nomes_campos = list(depois.get("campos", {}))
        elif ev["acao"] == "vinculou":
            continue
        else:
            nomes_campos = [c for c in depois if c not in ("titulo", "corpo_md")]
        for campo in nomes_campos:
            origem[campo] = {
                "quem": quem.get(ev["pessoa_id"], ev["pessoa_id"] or "sistema"),
                "via": ev["via"],
                "agente": ev["agente"],
                "quando": ev["quando"],
            }
    return origem


def consulta_fts(texto: str) -> str:
    # além disso não é busca, é um texto colado: custa memória e não acha nada
    palavras = re.findall(r"\w+", texto[:2_000], flags=re.UNICODE)[:16]
    return " ".join(f'"{p[:60]}"*' for p in palavras)


def buscar(
    banco: Path,
    ator: Ator,
    texto: str | None = None,
    tipo: str | None = None,
    caso: str | None = None,
    filtros: dict[str, Any] | None = None,
    limite: int = 20,
    pagina: int = 1,
) -> dict[str, Any]:
    limite = max(1, min(int(limite), 100))
    pagina = max(1, int(pagina))
    clausula, params = clausula_visivel(ator)
    onde = [clausula]
    juntar = ""
    ordem = "n.atualizada_em DESC"
    if texto and (consulta := consulta_fts(texto)):
        juntar = "JOIN nota_busca b ON b.nota_id = n.id"
        onde.append("nota_busca MATCH :consulta")
        params["consulta"] = consulta
        ordem = "bm25(nota_busca, 0, 5, 1)"
    if tipo:
        tipo, pelo_nome = catalogo.qual(tipo)
        catalogo.tipo(tipo)
        filtros = {**pelo_nome, **(filtros or {})}
        onde.append("n.tipo = :tipo")
        params["tipo"] = tipo
    if caso:
        onde.append("n.caso_id = :caso")
        with db.leitura(banco) as con:
            alvo = achar(con, ator, caso, ("caso",), parecido=True)
        params["caso"] = alvo["caso_id"] or alvo["id"]
    for i, (campo, valor) in enumerate((filtros or {}).items()):
        if not _NOME_CAMPO.match(campo):
            raise Invalido(f"Filtro inválido: '{campo}'.")
        onde.append(
            f"coalesce(json_extract(n.campos_json, '$.{campo}'), "
            f"json_extract(n.campos_json, '$.{catalogo.OUTROS}.{campo}')) = :f{i}"
        )
        params[f"f{i}"] = valor
    params["limite"] = limite + 1
    params["salto"] = (pagina - 1) * limite
    with db.leitura(banco) as con:
        linhas = con.execute(
            f"SELECT n.id, n.tipo, n.titulo, n.caso_id, n.atualizada_em, n.campos_json "
            f"FROM nota n {juntar} WHERE {' AND '.join(onde)} ORDER BY {ordem} "
            f"LIMIT :limite OFFSET :salto",
            params,
        ).fetchall()
        # nenhuma tem todas as palavras, ou a que serve é de outro tipo (R-243)
        quase = parecidas(con, ator, texto, 8) if texto and not linhas and pagina == 1 else []
        if texto and pagina == 1 and not (caso or filtros):
            ja = {x["id"] for x in linhas}
            # "quesitos FIES": uma palavra está no prazo, e a outra, no nome do caso (R-409)
            linhas = [
                *linhas[:limite],
                *(
                    x
                    for x in _com_todas_as_palavras(con, ator, texto)
                    if x["id"] not in ja and tipo in (None, x["tipo"])
                ),
                *linhas[limite:],
            ]
        do_caso = [] if tipo else _proximos_prazos(con, ator, linhas[:limite])
    r = {
        "itens": [_achado(x) for x in linhas[:limite]],
        "pagina": pagina,
        "tem_mais": len(linhas) > limite,
        **({"proximos_prazos": do_caso} if do_caso else {}),
    }
    return r | {"parecidas": [_achado(x) for x in quase]} if quase else r


def _proximos_prazos(
    con: sqlite3.Connection, ator: Ator, achadas: list[sqlite3.Row]
) -> list[dict[str, Any]]:
    """Quem procura o caso pelo nome quer, quase sempre, o que vence nele."""
    clausula, p = clausula_visivel(ator)
    ja, r = {x["id"] for x in achadas}, []
    for caso in [x for x in achadas if x["tipo"] == "caso"][:5]:
        x = con.execute(
            "SELECT n.id, n.titulo, json_extract(n.campos_json, '$.data_fatal') AS data "
            f"FROM nota n WHERE n.tipo = 'prazo' AND n.caso_id = :caso AND {clausula} "
            "AND json_extract(n.campos_json, '$.situacao') "
            "NOT IN ('cumprido', 'dispensado', 'perdido') ORDER BY data LIMIT 1",
            {**p, "caso": caso["id"]},
        ).fetchone()
        if x and x["id"] not in ja:
            r.append({**dict(x), "caso": caso["titulo"]})
    return r


def _achado(linha: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": linha["id"],
        "tipo": linha["tipo"],
        "titulo": linha["titulo"],
        "caso_id": linha["caso_id"],
        "atualizada_em": linha["atualizada_em"],
        "campos": json.loads(linha["campos_json"]),
    }


def equipe(banco: Path, ator: Ator) -> list[dict[str, Any]]:
    with db.leitura(banco) as con:
        return pessoas.listar(con)
