"""A captura das publicações não pode falhar: quem lê, quando e por onde (R-130 a R-133).

O trabalho é dividido em janelas (uma OAB, de uma data a outra) e em cadernos (um tribunal, um dia).
Quem lê tanto faz: um programa no computador do escritório, o navegador de alguém ou o servidor. O
CNJ recusa servidor de hospedagem, mesmo no Brasil: o computador do escritório é o caminho normal, e
o que ele não consegue ler ele conta aqui (R-161, R-162).
"""

import csv
import hashlib
import io
import json
import re
import secrets
import sqlite3
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from prumo import (
    achados,
    caderno,
    chegou,
    contagem,
    db,
    diario,
    diario_leitor,
    esteira,
    importacao,
    minimo,
    passado,
    pessoas,
    planilha,
    radar,
    vigiados,
)
from prumo.acesso import VIAS_DA_IA, Ator
from prumo.erros import Invalido
from prumo.plural import conta
from prumo.relogio import agora, hoje

ANOS = 5  # antes disso não havia DJEN para a maioria dos tribunais
DIAS_POR_JANELA = 30
JANELAS_POR_VEZ = 24
MAX_ITENS = 10_000
ATIVO_HA_DIAS = 730  # processo sem publicação há mais tempo fica fora da importação
ESPERA = timedelta(hours=1)  # depois de uma falha
DE_NOVO = timedelta(days=1)  # depois de recusado, o histórico só tenta no dia seguinte
COLETOR = Path(__file__).parent / "coletor.py"
INSTALADOR = Path(__file__).parent / "coletor.ps1"
MAX_ESQUECIDOS = 60  # dias de caderno por tribunal, de uma vez


# ---------------------------------------------------------------- o que falta ler


def janelas(con: sqlite3.Connection, processos: bool = False) -> list[dict[str, str]]:
    """Primeiro o dia a dia, depois os nomes do radar; por fim o histórico, do mais novo para o
    mais antigo.

    `processos`: também o passado de quem foi cadastrado à mão, pelo número. Só para quem pede: o
    programa antigo, já no computador do escritório, não o conhece (R-495)."""
    fontes = {x["chave"]: x for x in con.execute("SELECT * FROM diario_fonte")}
    r, alvos = [], diario.alvos(con)
    for oab in alvos["oabs"]:
        f = fontes.get(f"OAB {oab}")
        ate = f["coberta_ate"] if f else None
        if ate == hoje().isoformat() and not f["erro"]:
            continue
        de = diario.comeco(date.fromisoformat(ate) if ate else None)
        r.append({"oab": oab, "de": de.isoformat(), "ate": hoje().isoformat(), "tipo": "dia"})
    for nome in alvos["radar"]:
        f = fontes.get(f"{vigiados.CHAVE}{nome}")
        lido = f["coberta_ate"] if f else None
        if lido == hoje().isoformat() and not f["erro"]:
            continue
        de = diario.comeco(date.fromisoformat(lido) if lido else None)
        ate = min(hoje(), de + timedelta(days=vigiados.DIAS_POR_VEZ - 1))
        r.append({"nome": nome, "de": de.isoformat(), "ate": ate.isoformat(), "tipo": "radar"})
    r += [
        {"oab": x["oab"], "de": x["de"], "ate": x["ate"], "tipo": "historico"}
        for x in con.execute(
            "SELECT * FROM diario_historico WHERE lida_em IS NULL ORDER BY de DESC, oab LIMIT ?",
            (JANELAS_POR_VEZ,),
        )
    ]
    return [*r, *passado.janelas(con)] if processos else r


def cadernos(con: sqlite3.Connection, tribunais: str = "") -> list[dict[str, str]]:
    """Os cadernos que faltam, do mais antigo ao mais novo: a marca só anda sem buraco."""
    r = []
    cobertas = {x["chave"]: x["coberta_ate"] for x in con.execute("SELECT * FROM diario_fonte")}
    for sigla in diario.alvos(con, tribunais)["tribunais"]:
        ate = cobertas.get(f"caderno {sigla}")
        dia = date.fromisoformat(ate) if ate else hoje() - timedelta(days=2)
        dias = []
        while (dia := dia + timedelta(days=1)) <= hoje():
            if not contagem.nao_util(dia, []):
                dias.append({"tribunal": sigla, "dia": dia.isoformat()})
        r += dias[:MAX_ESQUECIDOS]
    return r


def procura(con: sqlite3.Connection, tribunais: str = "") -> dict[str, Any]:
    """O que o programa do computador procura nos cadernos. Quem entrega pode não ver todos os
    casos: os números vão embaralhados, só servem para comparar (R-40)."""
    alvos, sal = diario.alvos(con, tribunais), secrets.token_hex(8)
    return {
        "cadernos": cadernos(con, tribunais),
        "oabs": alvos["oabs"],
        "advogados": alvos["advogados"],
        "sal": sal,
        "processos": [hashlib.sha256((sal + n).encode()).hexdigest() for n in alvos["processos"]],
        "textos": [diario_leitor.padrao_da_oab(o) for o in alvos["oabs"]],
        "padroes": [x["padrao"] for x in alvos["padroes"]],
    }


def pedir_historico(banco: Path, ator: Ator) -> dict[str, Any]:
    """Põe os últimos 5 anos na fila, para cada OAB que ainda não passou por isso."""
    diario.exigir_papel(ator)
    with db.transacao(banco) as con:
        ja = {x["oab"] for x in con.execute("SELECT DISTINCT oab FROM diario_historico")}
        oabs = diario.alvos(con)["oabs"]
        if not oabs:
            raise Invalido(
                "Ninguém da equipe tem OAB cadastrada.",
                "Informe a OAB dos advogados em `montar_escritorio`.",
            )
        novas = [o for o in oabs if o not in ja]
        inicio = hoje() - timedelta(days=365 * ANOS + 1)
        for oab in novas:
            ate = diario.comeco(None) - timedelta(days=1)
            while ate >= inicio:
                de = max(inicio, ate - timedelta(days=DIAS_POR_JANELA - 1))
                con.execute(
                    "INSERT INTO diario_historico (oab, de, ate) VALUES (?, ?, ?)",
                    (oab, de.isoformat(), ate.isoformat()),
                )
                ate = de - timedelta(days=1)
        if novas:
            caderno.evento(con, ator, "pediu o histórico do diário", None, None, {"oabs": novas})
        return {"novas": novas, **_historico(con)}


def _historico(con: sqlite3.Connection) -> dict[str, Any]:
    x = con.execute(
        "SELECT count(*) AS total, count(lida_em) AS lidas, coalesce(sum(achadas), 0) AS achadas, "
        "coalesce(sum(estranhas), 0) AS estranhas FROM diario_historico"
    ).fetchone()
    corte = (hoje() - timedelta(days=ATIVO_HA_DIAS)).isoformat()
    p = con.execute(
        "SELECT count(*) AS processos, coalesce(sum(ultima >= ?), 0) AS ativos, "
        "coalesce(sum(ultima >= ? AND cliente IS NULL), 0) AS sem_cliente FROM processo_achado",
        (corte, corte),
    ).fetchone()
    return {**dict(x), **dict(p)}


def situacao(banco: Path, ator: Ator, tribunais: str = "") -> dict[str, Any]:
    if ator.papel == "advogado":
        with db.leitura(banco) as con:
            return {"cobertura": diario.consultar_cobertura(con, ator, tribunais)}
    d = diario.situacao(banco, ator, tribunais)
    with db.leitura(banco) as con:
        return {
            **d,
            "alertas": [*esteira.alertas(con), *d["alertas"]],
            "historico": _historico(con),
            "sem_texto": diario.sem_texto(con),
            **chegou.conta(con, ator),
        }


# ---------------------------------------------------------------- receber uma janela lida


def receber(
    banco: Path,
    ator: Ator,
    oab: str = "",
    de: str = "",
    ate: str = "",
    itens: list[Any] = (),
    total: int = 0,
    nome: str = "",
    processo: str = "",
) -> dict[str, Any]:
    """Janela lida fora do servidor. Só vale inteira: faltando publicação, continua pendente."""
    diario.exigir_papel(ator)
    try:
        ini, fim = date.fromisoformat(de), date.fromisoformat(ate)
    except ValueError:
        raise Invalido("As datas devem ser AAAA-MM-DD.") from None
    if not ini <= fim <= hoje():
        raise Invalido("Este período não existe.")
    if len(itens) > MAX_ITENS:
        raise Invalido("São publicações demais de uma vez.", "Divida o período.")
    if nome and total > vigiados.MAX_ITENS:  # quem lê para na primeira página
        return _receber_radar(banco, ator, nome, fim, [], total)
    if len(itens) < total:
        raise Invalido(
            f"O CNJ informou {total} publicações e chegaram {len(itens)}.",
            "Envie também as outras páginas da lista.",
            regra="R-131",
        )
    if nome:
        return _receber_radar(banco, ator, nome, fim, itens)
    if processo:
        return passado.receber(banco, processo, list(itens))
    with db.leitura(banco) as con:
        if oab not in diario.alvos(con)["oabs"]:
            raise Invalido(f"A OAB {oab} não é de ninguém da equipe.")
        antigo = con.execute(
            "SELECT 1 FROM diario_historico WHERE oab = ? AND de = ? AND ate = ?", (oab, de, ate)
        ).fetchone()
    if antigo:
        return _guardar_historico(banco, oab, de, itens)
    r = {"novas": 0, "repetidas": 0, "falhas": []}
    chave = f"OAB {oab}"
    with db.leitura(banco) as con:
        quem = diario.quem_registra(con)
        f = con.execute("SELECT coberta_ate FROM diario_fonte WHERE chave = ?", (chave,)).fetchone()
    try:
        diario.guardar(banco, quem, [(x, chave) for x in itens], r)
    except diario.Falhou as erro:
        diario.marcar(banco, chave, erro=str(erro))
        r["falhas"].append(f"{chave}: {erro}.")
        return r
    ultima = f and f["coberta_ate"]
    if not ultima or ini <= date.fromisoformat(ultima) + timedelta(days=1):
        diario.cobrir(banco, chave, fim)
    diario.marcar(banco, chave)
    with db.transacao(banco) as con:
        caderno.evento(
            con, ator, "entregou o diário", None, None, {"oab": oab, "de": de, "ate": ate}
        )
    return r


def _receber_radar(
    banco: Path, ator: Ator, nome: str, fim: date, itens: list[Any], demais: int = 0
) -> dict[str, Any]:
    """O que saiu com o nome de um cliente: vira pergunta, nunca publicação (R-331)."""
    chave = f"{vigiados.CHAVE}{nome}"
    with db.leitura(banco) as con:
        if nome not in vigiados.todos(con):
            raise Invalido(f"“{nome}” não está no radar de nenhum cliente.")
        quem = diario.quem_registra(con)
    r: dict[str, Any] = {"novas": 0, "repetidas": 0, "processos": 0, "falhas": []}
    if demais:  # sem avançar a marca: o aviso fica até alguém corrigir o nome
        diario.marcar(banco, chave, aviso=radar.amplo(demais))
        r["falhas"].append(f"{nome}: {radar.amplo(demais)}.")
        return r
    try:
        r["processos"] = diario.guardar_radar(banco, quem, nome, itens, r)
    except diario.Falhou as erro:
        diario.marcar(banco, chave, erro=str(erro))
        r["falhas"].append(f"{nome}: {erro}.")
        return r
    diario.cobrir(banco, chave, fim)
    diario.marcar(banco, chave)
    return r


def receber_caderno(
    banco: Path,
    ator: Ator,
    tribunal: str,
    dia: str,
    itens: list[Any],
    publicado: bool = True,
    tribunais: str = "",
) -> dict[str, Any]:
    """O que o computador do escritório achou num caderno. O servidor confere de novo o motivo."""
    diario.exigir_papel(ator)
    try:
        quando = date.fromisoformat(dia)
    except ValueError:
        raise Invalido("A data deve ser AAAA-MM-DD.") from None
    if quando > hoje():
        raise Invalido("Este dia ainda não chegou.")
    if len(itens) > MAX_ITENS:
        raise Invalido("São publicações demais de uma vez.")
    chave, r = f"caderno {tribunal}", {"novas": 0, "repetidas": 0, "falhas": []}
    with db.leitura(banco) as con:
        alvos = diario.alvos(con, tribunais)
        if tribunal not in alvos["tribunais"]:
            raise Invalido(f"O caderno de {tribunal} não está na lista do escritório.")
        faltam = [x["dia"] for x in cadernos(con, tribunais) if x["tribunal"] == tribunal]
        quem = diario.quem_registra(con)
    peneira = diario_leitor.Peneira(alvos)
    lidos = []
    for x in itens:
        try:
            if motivo := peneira.motivos(x):
                lidos.append((x, motivo))
        except (AttributeError, TypeError, ValueError):
            lidos.append((x, chave))  # `guardar` tenta e, se não der, põe para conferir (R-279)
    try:
        diario.guardar(banco, quem, lidos, r)
    except diario.Falhou as erro:
        diario.marcar(banco, chave, erro=str(erro))
        r["falhas"].append(f"{chave}: {erro}.")
        return r
    if faltam and dia == faltam[0] and (publicado or quando < hoje()):
        diario.cobrir(banco, chave, quando)
    amplos = [n for n, q in peneira.achados.items() if q > diario_leitor.MAX_POR_PADRAO]
    avisos = [] if publicado or quando == hoje() else [f"sem caderno em {quando:%d/%m}"]
    avisos += [f"a busca “{n}” acha demais: deixe mais específica" for n in sorted(amplos)]
    diario.marcar(banco, chave, aviso="; ".join(avisos))
    return r


def falhou(banco: Path, ator: Ator, motivo: str, tribunais: str = "") -> dict[str, Any]:
    """O computador do escritório não conseguiu ler: o Prumo fica sabendo na hora (R-162)."""
    diario.exigir_papel(ator)
    motivo = " ".join(str(motivo).split())[:200].rstrip(". ") or "sem explicação"
    motivo = f"o computador de {ator.nome.split()[0]} não conseguiu: {motivo}"
    with db.leitura(banco) as con:
        faltam = janelas(con)
        chaves = {f"OAB {j['oab']}" for j in faltam if j["tipo"] == "dia"}
        chaves |= {f"{vigiados.CHAVE}{j['nome']}" for j in faltam if j["tipo"] == "radar"}
        chaves |= {f"caderno {c['tribunal']}" for c in cadernos(con, tribunais)}
        historico = any(j["tipo"] == "historico" for j in faltam)
    for chave in sorted(chaves):
        diario.marcar(banco, chave, erro=motivo)
    if historico:
        diario.anotar_rotina(banco, "histórico", motivo)
    return {"anotado": len(chaves)}


def _guardar_historico(banco: Path, oab: str, de: str, itens: list[Any]) -> dict[str, Any]:
    """Publicação antiga não vira pendência: serve para descobrir os processos (R-132)."""
    novas = estranhas = 0
    with db.transacao(banco) as con:
        equipe = set(diario.alvos(con)["oabs"])
        for item in itens:
            try:
                codigo, p = str(item["id"]), {**diario.processo_do_item(item, equipe), "oab": oab}
            except (KeyError, ValueError, TypeError, AttributeError):
                estranhas += 1
                continue
            inserida = con.execute(
                "INSERT OR IGNORE INTO publicacao_externa (codigo, achada_por, lida_em, dia, "
                "porque) VALUES (?, ?, ?, ?, 'historico')",
                (codigo, f"histórico OAB {oab}", agora(), p["dia"]),
            ).rowcount
            if not inserida:
                continue
            novas += 1
            achados.anotar(con, p)
        con.execute(
            "UPDATE diario_historico SET lida_em = ?, achadas = coalesce(achadas, 0) + ?, "
            "estranhas = ? WHERE oab = ? AND de = ?",
            (agora(), novas, estranhas, oab, de),
        )
    return {"novas": novas, "repetidas": len(itens) - novas - estranhas, "falhas": []}


# ---------------------------------------------------------------- processos achados


def _corte() -> str:
    return (hoje() - timedelta(days=ATIVO_HA_DIAS)).isoformat()


def _de_fora(
    con: sqlite3.Connection, tambem: set[str] = frozenset(), desde: str | None = None
) -> list[dict[str, Any]]:
    """Os achados ativos que ainda não estão na carteira. `tambem`: os que já estão, mas ainda
    esperam a pessoa dizer quem é o cliente (R-469). `desde` vazio: os parados também."""
    ja = {
        re.sub(r"\D", "", x["numero"] or "")
        for x in con.execute(
            "SELECT json_extract(campos_json, '$.numero') AS numero FROM nota "
            "WHERE tipo = 'processo' AND arquivada = 0"
        )
    }
    linhas = achados.resolver(con, _corte() if desde is None else desde)
    return [x for x in linhas if re.sub(r"\D", "", x["numero"]) not in ja - tambem]


LISTAS = ("parados", "deixados")


def processos(banco: Path, ator: Ator, lista: str = "") -> dict[str, Any]:
    """O que o diário já mostrou, e as poucas perguntas que faltam para virar carteira (R-188).

    `lista`: em vez das perguntas, os que ficaram de fora, um a um (R-485, R-486)."""
    diario.exigir_papel(ator)
    with db.leitura(banco) as con:
        if lista and lista not in LISTAS:
            raise Invalido(f"Não conheço a lista {lista}.", f"Listas: {', '.join(LISTAS)}.")
        corte = _corte()
        linhas = _de_fora(con, minimo.a_identificar(con), "")
        restritos = [x for x in linhas if x["sigiloso"] and ator.papel != "socio"]
        linhas = [x for x in linhas if not (x["sigiloso"] and ator.papel != "socio")]
        deixados = [x for x in linhas if x["de_lado"]]
        parados = [x for x in linhas if not x["de_lado"] and x["ultima"] < corte]
        linhas = [x for x in linhas if not x["de_lado"] and x["ultima"] >= corte]
        return {
            "lista": lista,
            "um_a_um": {"parados": parados, "deixados": deixados}.get(lista, []),
            "parados": len(parados),
            "deixados": Counter(x["de_lado"] for x in deixados).most_common(),
            **_historico(con),
            "fora_da_carteira": len(linhas),
            "com_cliente": sum(1 for x in linhas if x["cliente"]),
            "restritos": len(restritos),
            **achados.perguntas(linhas),
        }


def quem_e_cliente(banco: Path, ator: Ator) -> dict[str, Any] | None:
    """Depois de ler, a pergunta que falta. Só a quem pode responder, e só se há o que perguntar."""
    if ator.papel != "socio":
        return None
    d = processos(banco, ator)
    return d if d["fora_da_carteira"] else None


def trazer(banco: Path, ator: Ator, respostas: dict[str, Any] | None = None) -> dict[str, Any]:
    """Pela IA, a resposta da pessoa já basta: a carteira entra na hora, e dá para desfazer (R-469).
    O que faltar decidir continua na conferência, como em qualquer importação."""
    r = trazer_processos(banco, ator, respostas)
    if ator.via not in VIAS_DA_IA or r.get("situacao") != "espera" or r["faltam"]:
        return r
    r = importacao.gravar(banco, ator, r["id"])
    with db.leitura(banco) as con:
        return {**r, "faltas": minimo.faltas(con, ator)}


def trazer_processos(
    banco: Path, ator: Ator, respostas: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Os processos achados viram uma importação comum: com conferência, totais e desfazer."""
    diario.exigir_papel(ator)
    importacao.exigir_socio(ator)
    respostas = dict(respostas or {})
    motivo = " ".join(str(respostas.pop("motivo", "") or "").split())[:300]
    pedidos = {re.sub(r"\D", "", n) for n in achados.lista_de(respostas, "numeros")}
    respostas.pop("numeros", None)
    dito = ""
    with db.transacao(banco) as con:
        if respostas:
            r = achados.responder(con, ator.pessoa_id, _corte(), respostas)
            dito = _anotar_respostas(con, ator, r, motivo)
        identificados = minimo.identificar(con, ator)
        linhas = [
            x
            for x in _de_fora(con, desde="")
            if re.sub(r"\D", "", x["numero"]) in pedidos
            or (not x["de_lado"] and x["ultima"] >= _corte())
        ][:5000]
        if perdidos := pedidos - {re.sub(r"\D", "", x["numero"]) for x in linhas}:
            raise Invalido(
                f"{len(perdidos)} de `numeros` fora dos achados, ou já na carteira.",
                "Veja `diario` com processos=parados.",
            )
        de_quem = {p["oab"]: p["nome"] for p in pessoas.listar(con) if p["oab"]}
        velhas = [
            x["id"]
            for x in con.execute(
                "SELECT id FROM importacao WHERE sistema = 'djen' AND situacao = 'espera'"
            )
        ]
    if identificados:
        ja = conta(identificados, "caso que já estava", "casos que já estavam")
        ganhou = "ganhou" if identificados == 1 else "ganharam"
        dito = f"{dito} {ja} na carteira {ganhou} o cliente certo.".strip()
    if not linhas and dito:
        return {"mensagem": dito}
    if not linhas:
        raise Invalido(
            "Não há processo novo no diário: ou já estão na carteira, ou ele ainda não foi lido.",
            "Veja `diario`; para ir mais longe, chame-o com ler=cinco_anos.",
        )
    saida = io.StringIO()
    escrita = csv.writer(saida)
    escrita.writerow(
        ["Número do processo", "Nome do cliente", "Advogado responsável", "Quem acompanha"]
        + [
            "Órgão julgador",
            "Área",
            "Segredo de justiça",
            "Partes",
            "Classe",
            "Primeira publicação",
            "Última publicação",
            "Publicações",
        ]
    )
    juntos = 0
    for x in linhas:
        orgao = " · ".join(filter(None, (x["tribunal"], x["orgao"])))
        segredo = "Sim" if x["sigiloso"] else "Não"
        outros = [de_quem[o] for o in x["oabs"].split(";") if o != x["oab"] and o in de_quem]
        juntos += bool(outros)
        escrita.writerow(
            [x["numero"], x["cliente"] or "", de_quem.get(x["oab"], ""), "; ".join(outros)]
            + [
                orgao,
                x["area"],
                segredo,
                x["partes"],
                x["classe"],
                x["primeira"],
                x["ultima"],
                x["publicacoes"],
            ]
        )
    r = importacao.trazer(
        banco,
        ator,
        "DJEN",
        planilha.Planilha("processos-do-djen.csv", io.BytesIO(saida.getvalue().encode())),
        "processos",
        avisos=(
            *([dito] if dito else []),
            "Processos achados nas publicações, com movimento nos últimos 2 anos. A área é palpite "
            "pelo nome da vara e da classe. Sem cliente definido, a linha fica de fora até alguém "
            "dizer quem é.",
            *(
                [
                    f"{juntos} têm mais de um advogado da equipe: responde quem teve a publicação "
                    "mais recente, e os outros acompanham o caso."
                ]
                if juntos
                else []
            ),
        ),
    )
    for velha in velhas:  # a conferência anterior ficou velha com as respostas novas
        importacao.descartar(banco, ator, velha)
    return r


def _anotar_respostas(con: sqlite3.Connection, ator: Ator, r: dict[str, Any], motivo: str) -> str:
    """O que foi deixado de lado fica no histórico, com o motivo: para quem foi substabelecido, por
    exemplo (R-485)."""
    de_lado = {n: achados.DE_LADO[v] for n, v in r["ditos"].items() if v in achados.DE_LADO}
    if not de_lado and not r["volta"]:
        return ""
    dados = {"deixados": de_lado, "voltaram": r["volta"], "motivo": motivo}
    caderno.evento(con, ator, "separou o que não se acompanha", None, None, dados)
    frases = []
    if de_lado:
        quantos = conta(len(de_lado), "nome ou processo", "nomes ou processos")
        frases.append(f"Anotei: {quantos} fora do que se acompanha.")
    if r["volta"]:
        frases.append(f"{conta(len(r['volta']), 'volta', 'voltam')} às perguntas.")
    return " ".join(frases)


# ---------------------------------------------------------------- o robô do servidor


def coletar_historico(banco: Path, cnj: diario.Cnj) -> int:
    """Lê até `JANELAS_POR_VEZ` janelas do histórico. Falha sobe: a janela continua na fila."""
    with db.leitura(banco) as con:
        fila = [j for j in janelas(con) if j["tipo"] == "historico"]
    for j in fila:
        itens = cnj.por_oab(j["oab"], date.fromisoformat(j["de"]), date.fromisoformat(j["ate"]))
        _guardar_historico(banco, j["oab"], j["de"], itens)
    return len(fila)


class Robo:
    """Uma vez por dia; se falhar, de hora em hora até conseguir. O histórico anda nas folgas."""

    def __init__(
        self,
        banco: Path,
        cnj: diario.Cnj,
        horas: str,
        tribunais: str,
        dizer: Callable[[str], None] = print,
        historico: bool = True,
    ) -> None:
        self.banco, self.cnj, self.tribunais, self.dizer = banco, cnj, tribunais, dizer
        self.historico = historico
        try:
            self.horas = [datetime.strptime(h.strip(), "%H:%M").time() for h in horas.split(",")]
        except ValueError:
            raise Invalido("PRUMO_DIARIO_HORAS deve ser como 07:00 ou 07:00,13:00.") from None
        self.lido: datetime | None = None  # ao ligar, lê: pode ter ficado parado
        self.diario_apos: datetime | None = None
        self.historico_apos: datetime | None = None

    def _previsto(self, momento: datetime) -> datetime:
        """O último horário marcado que já passou."""
        return max(
            p
            for d in (0, 1)
            for h in self.horas
            if (p := datetime.combine(momento.date() - timedelta(days=d), h, momento.tzinfo))
            <= momento
        )

    def passo(self, momento: datetime) -> None:
        falta = self.lido is None or self.lido < self._previsto(momento)
        if falta and (self.diario_apos is None or momento >= self.diario_apos):
            self.diario_apos = momento + ESPERA
            try:
                r = diario.coletar(self.banco, self.cnj, None, self.tribunais)
            except Exception as erro:  # o robô não pode morrer: tenta de novo e o alerta aparece
                self._anotar("diário", erro)
            else:
                self._anotar("diário")
                self.dizer(f"diário: {conta(r['novas'], 'nova')}. {' '.join(r['falhas'])}".strip())
                # recusado: insistir de hora em hora não adianta; tenta no próximo horário
                if not r["falhas"] or r["bloqueado"]:
                    self.lido, self.diario_apos = momento, None
        if self.historico and (self.historico_apos is None or momento >= self.historico_apos):
            try:
                if n := coletar_historico(self.banco, self.cnj):
                    self.dizer(f"histórico: {n} períodos lidos")
                    self._anotar("histórico")
                self.historico_apos = None
            except Exception as erro:
                self._anotar("histórico", erro)
                recusado = isinstance(erro, diario.Bloqueado)
                self.historico_apos = momento + (DE_NOVO if recusado else ESPERA)

    def _anotar(self, rotina: str, erro: Exception | None = None) -> None:
        """No registro do servidor e no banco, de onde vira alerta para as pessoas (R-162)."""
        if erro:
            self.dizer(f"{rotina}: {erro}")
        try:
            texto = getattr(erro, "mensagem", None) or str(erro) or type(erro).__name__
            diario.anotar_rotina(self.banco, rotina, texto if erro else "")
        except sqlite3.Error as outro:  # sem banco não há alerta: resta o registro e o /saude
            self.dizer(f"{rotina}: não consegui anotar a falha: {outro}")


# ---------------------------------------------------------------- o computador do escritório


def script(url: str) -> str:
    """O coletor, já com o endereço de quem pediu."""
    return COLETOR.read_text(encoding="utf-8").replace('"__PRUMO__"', json.dumps(url))


def comando(url: str) -> str:
    """Uma linha para colar no PowerShell."""
    return (
        'powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-RestMethod '
        f"'{url}/instalar.ps1' | Invoke-Expression\""
    )


def instalador(url: str) -> str:
    """Deixa o coletor rodando todo dia num Windows, sem senha de administrador."""
    return INSTALADOR.read_text(encoding="utf-8").replace("__PRUMO__", url.replace("'", "''"))
