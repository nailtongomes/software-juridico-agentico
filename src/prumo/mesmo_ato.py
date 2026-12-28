"""O mesmo ato por duas fontes, o aviso do tribunal e o diário, é uma publicação só (R-206).

Junta sozinho só na certeza: mesmo processo, até um dia útil de diferença, fontes diferentes, mesmos
sinais e prazos, e um texto contido no outro. Parecido, ou igual a duas do mesmo dia, fica marcado
como possível repetida, e uma pessoa decide. Juntar errado esconde um prazo; não juntar só dá
trabalho.

Nada se perde: a versão que saiu fica em `evidencias`, e `separar` a devolve à fila.
"""

import json
import re
import sqlite3
from datetime import date, timedelta
from typing import Any

from prumo import avisos, caderno, contagem, triagem
from prumo.acesso import Ator
from prumo.caderno import nota_visivel
from prumo.erros import Conflito, Invalido
from prumo.pessoas import normalizar
from prumo.relogio import agora

CERTO, PARECE = 0.8, 0.4
MINIMO = 8  # palavras: menos que isso não prova que o ato é o mesmo
LONGO = 80  # letras: sem número de processo, só texto deste tamanho para cima diz que é o mesmo
AVISO_DO_TRIBUNAL = re.compile(r"\bpush\b|e-?mail|\bnotifica")
SERVICO = ("evidencias", "possivel_igual", "data_incerta")
LEVA = ("teor", "data", "disponibilizada_em", "fonte", "link", "achada_por")


def so_aviso(fonte: str | None) -> bool:
    """Push do PJe, e-mail do eproc: avisa, mas a data que vale é a do diário."""
    return bool(AVISO_DO_TRIBUNAL.search(normalizar(fonte or "")))


def registros(c: dict[str, Any], fonte: str | None = None) -> list[dict[str, Any]]:
    """Como a publicação `c` veio de cada fonte: o que ficou e os de `evidencias`. Com `fonte`, só
    os dela: o push de hoje se compara com o push, não com a data do diário."""
    todos = [c, *_guardadas(c)]
    return [x for x in todos if fonte is None or _origem(x.get("fonte")) == _origem(fonte)]


def _peso(fonte: str | None) -> int:
    """Qual registro fica: o oficial, depois o que alguém lançou à mão, por último o aviso."""
    return 0 if so_aviso(fonte) else 1 if _origem(fonte) in ("", "manual") else 2


def _origem(fonte: str | None) -> str:
    return "aviso" if so_aviso(fonte) else (normalizar(fonte or "").split() or [""])[0]


def _palavras(teor: str) -> list[str]:
    corpo = contagem.CNJ.sub(" ", triagem.separar_topo(teor)[1])
    return re.findall(r"\w+", normalizar(corpo))


def _contido(a: list[str], b: list[str]) -> float:
    """Quanto do menor texto está no maior, por trechos de três palavras."""

    def trechos(x: list[str]) -> set[tuple[str, ...]]:
        return {tuple(x[i : i + 3]) for i in range(max(1, len(x) - 2))}

    menor, maior = sorted((trechos(a), trechos(b)), key=len)
    return len(menor & maior) / len(menor)


def _dia(c: dict[str, Any]) -> date:
    return date.fromisoformat(c.get("disponibilizada_em") or c["data"])


def _vizinhos(a: dict[str, Any], b: dict[str, Any], feriados: list[Any]) -> bool:
    """No máximo um dia útil entre uma e outra."""
    ini, fim = sorted((_dia(a), _dia(b)))
    uteis = sum(
        not contagem.nao_util(ini + timedelta(days=i), feriados)
        for i in range(1, (fim - ini).days + 1)
    )
    return (fim - ini).days <= 7 and uteis <= 1


def _numero(teor: str) -> str:
    """O processo de que o texto trata, se citar um só. O do cabeçalho do diário vale mais."""
    topo, corpo = triagem.separar_topo(teor)
    for parte in (topo, corpo):
        achados = {re.sub(r"\D", "", n) for n in contagem.CNJ.findall(parte)}
        if len(achados) == 1:
            return achados.pop()
    return ""


def procurar(
    con: sqlite3.Connection, campos: dict[str, Any], processo: str | None, numero: str = ""
) -> tuple[sqlite3.Row, bool, list[sqlite3.Row]] | None:
    """(a publicação que já existe, se é certeza, as outras que serviriam igual).

    `processo`: o achado, mesmo que ela não veja. Fora da carteira, vale o número; sem nenhum dos
    dois, só o texto longo e idêntico. Com duas iguais, é a do dia mais perto; empate não é certeza,
    porque cada uma tem o seu prazo (R-280)."""
    if not campos.get("teor") or not campos.get("data"):
        return None
    numero = "" if processo else re.sub(r"\D", "", numero) or _numero(campos["teor"])
    try:
        dia = _dia(campos)
    except ValueError:
        return None  # a validação explica
    regras = triagem.ativas(con)
    feriados = contagem.feriados_de(con, None)
    nova, texto = triagem.ler(campos["teor"], regras), _palavras(campos["teor"])
    talvez, certas = None, []
    for x in con.execute(
        "SELECT * FROM nota WHERE tipo = 'publicacao' AND arquivada = 0 "
        "AND visibilidade = 'escritorio' AND json_extract(campos_json, '$.processo') IS ? "
        "AND json_extract(campos_json, '$.data') BETWEEN ? AND ? "
        "AND json_extract(campos_json, '$.destino') != 'descartada' ORDER BY rowid DESC",
        (processo, (dia - timedelta(days=8)).isoformat(), (dia + timedelta(days=12)).isoformat()),
    ):
        c = json.loads(x["campos_json"])
        if not processo and _numero(c["teor"]) != numero:
            continue
        if registros(c, campos.get("fonte") or "") or not _vizinhos(c, campos, feriados):
            continue
        outra, dela = triagem.ler(c["teor"], regras), _palavras(c["teor"])
        identica = texto == dela and (c["data"] == campos["data"] or _dia(c) == dia)
        if not processo and not numero and not (identica and len("".join(texto)) >= LONGO):
            continue
        quanto = _contido(texto, dela)
        mesmos = nova.sinais == outra.sinais and {p.chave for p in nova.prazos} == {
            p.chave for p in outra.prazos
        }
        curto = min(len(texto), len(dela)) < MINIMO
        if mesmos and quanto >= CERTO and (not curto or identica):
            certas.append((abs((_dia(c) - dia).days), x))
            continue
        # "Expedida intimação" não diz de que ato: pode ser este
        if quanto >= PARECE or curto or (nova.grupos and nova.grupos == outra.grupos):
            talvez = talvez or x
    if certas:
        perto = min(d for d, _ in certas)
        primeira, *outras = [x for d, x in certas if d == perto]
        return primeira, not outras, outras
    return (talvez, False, []) if talvez else None


def _guardadas(c: dict[str, Any]) -> list[dict[str, Any]]:
    return c.get("evidencias") or []


def juntar(
    con: sqlite3.Connection, ator: Ator, fica: sqlite3.Row, campos: dict[str, Any]
) -> list[str]:
    """Soma a segunda fonte à que já existe. O registro do diário assume o lugar do aviso, com a
    data dele; o outro fica inteiro em `evidencias`."""
    atuais = json.loads(fica["campos_json"])
    nova = {k: campos[k] for k in LEVA if campos.get(k)}
    antiga = {k: atuais[k] for k in LEVA if atuais.get(k)}
    muda: dict[str, Any] = {}
    troca = _peso(campos.get("fonte")) > _peso(atuais.get("fonte"))
    if troca:
        muda = {k: nova.get(k) for k in LEVA if nova.get(k) or atuais.get(k)}
        if atuais.get("data_incerta"):
            muda["data_incerta"] = None
    muda["evidencias"] = [*_guardadas(atuais), {**(antiga if troca else nova), "em": agora()}]
    caderno.aplicar_mudanca(
        con, ator, fica, muda, liberar=SERVICO, acao="juntou outra fonte", conferir_papel=False
    )
    regras = triagem.ativas(con)
    de_uma, de_outra = triagem.ler(campos["teor"], regras), triagem.ler(atuais["teor"], regras)
    alertas = []
    if {p.chave for p in de_uma.prazos} != {p.chave for p in de_outra.prazos}:
        alertas.append(
            f"As duas não falam do mesmo prazo: {de_outra.rotulo}; e {de_uma.rotulo}. Confira."
        )
    if (muda.get("data") or atuais["data"]) != atuais["data"]:
        alertas += _data_mudou(con, ator, fica["id"], muda["data"])
    return alertas


def _data_mudou(con: sqlite3.Connection, ator: Ator, pub_id: str, data: str) -> list[str]:
    """O prazo foi contado pelo aviso, e o diário trouxe outra data: quem faz precisa saber."""
    r = []
    for p in con.execute(
        "SELECT id, titulo, campos_json FROM nota WHERE tipo = 'prazo' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.publicacao') = ? AND json_extract(campos_json, "
        "'$.situacao') NOT IN ('cumprido', 'dispensado', 'perdido')",
        (pub_id,),
    ).fetchall():
        c = json.loads(p["campos_json"])
        # mesmo que tenha sido a própria pessoa: a data dela pode estar errada
        quem = Ator(ator.pessoa_id, ator.nome, ator.papel, ator.escopo, "extensao")
        avisos.avisar(con, quem, c["responsavel"], "data_do_diario", p["id"])
        if avisos.enxerga(con, ator.pessoa_id, p["id"]):
            r.append(
                f"O diário trouxe a data oficial, {contagem.dizer(data)}, e já havia prazo contado "
                f"pelo aviso do tribunal: {p['titulo']}. Confira a data."
            )
    return r


def decidir(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, juntas: bool, com: str | None
) -> dict[str, Any]:
    """A palavra da pessoa: é a mesma (`juntar`), ou são duas (`separar`)."""
    c = json.loads(linha["campos_json"])
    if not juntas:
        return _separar(con, ator, linha, c)
    com = com or c.get("possivel_igual")
    if not com:
        raise Invalido("Juntar com qual?", "Envie o id da outra em `campos`: {com: id}.")
    outra = nota_visivel(con, ator, com)
    if outra["tipo"] != "publicacao" or outra["id"] == linha["id"]:
        raise Invalido("Só se junta uma publicação a outra.")
    dela = json.loads(outra["campos_json"])
    if c.get("processo") and dela.get("processo") and c["processo"] != dela["processo"]:
        raise Invalido("São de processos diferentes.", regra="R-206")
    if c["destino"] != "nova" and dela["destino"] != "nova":
        raise Conflito("As duas já têm destino.", "Se uma foi engano, encerre o que ela criou.")
    if c["destino"] != "nova":  # fica a que já virou trabalho
        linha, outra, c = outra, linha, dela
    alertas = juntar(con, ator, outra, c)
    con.execute(
        "UPDATE publicacao_externa SET nota_id = ?, porque = 'repetida' WHERE nota_id = ?",
        (outra["id"], linha["id"]),
    )
    caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        {
            "destino": "descartada",
            "motivo": f"Mesmo ato de {outra['titulo']}",
            "possivel_igual": None,
        },
        liberar=("destino", "motivo", *SERVICO),
        acao="juntou a outra",
    )
    avisos.visto(con, ator, linha["id"])
    r = {"id": outra["id"], "mensagem": "Juntas: agora é uma publicação só, com as duas fontes."}
    return {**r, "alertas": alertas} if alertas else r


def _separar(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, c: dict[str, Any]
) -> dict[str, Any]:
    if c.get("possivel_igual"):
        caderno.aplicar_mudanca(
            con, ator, linha, {"possivel_igual": None}, liberar=SERVICO, acao="disse que é outra"
        )
        return {"id": linha["id"], "mensagem": "Certo: são duas. Falta dar destino a esta."}
    if not _guardadas(c):
        raise Conflito("Esta publicação não foi juntada a outra.")
    *resto, sai = _guardadas(c)
    caderno.aplicar_mudanca(
        con, ator, linha, {"evidencias": resto or None}, liberar=SERVICO, acao="separou"
    )
    campos = {k: sai[k] for k in LEVA if sai.get(k)}
    if c.get("processo"):
        campos["processo"] = c["processo"]
    nova = caderno.registrar_em(con, ator, "publicacao", campos, servico=True)
    con.execute(  # na conta do dia, deixa de ser repetida (R-457)
        "UPDATE publicacao_externa SET nota_id = ?, porque = NULL WHERE codigo = (SELECT codigo "
        "FROM publicacao_externa WHERE nota_id = ? AND porque = 'repetida' ORDER BY lida_em DESC, "
        "rowid DESC LIMIT 1)",
        (nova["id"], linha["id"]),
    )
    return {"id": nova["id"], "mensagem": "Separadas: a outra voltou para a fila, sem destino."}
