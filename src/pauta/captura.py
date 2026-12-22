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
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from pauta import caderno, contagem, db, diario, diario_leitor, documentos, importacao, pessoas
from pauta.acesso import Ator
from pauta.diario_leitor import limpar, numero_do_item, oabs_do_item
from pauta.erros import Invalido
from pauta.relogio import agora, hoje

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


def janelas(con: sqlite3.Connection) -> list[dict[str, str]]:
    """Primeiro o dia a dia; depois o histórico, do mais novo para o mais antigo."""
    fontes = {x["chave"]: x for x in con.execute("SELECT * FROM diario_fonte")}
    r = []
    for oab in diario.alvos(con)["oabs"]:
        f = fontes.get(f"OAB {oab}")
        ate = f["coberta_ate"] if f else None
        if ate == hoje().isoformat() and not f["erro"]:
            continue
        de = diario.comeco(date.fromisoformat(ate) if ate else None)
        r.append({"oab": oab, "de": de.isoformat(), "ate": hoje().isoformat(), "tipo": "dia"})
    r += [
        {"oab": x["oab"], "de": x["de"], "ate": x["ate"], "tipo": "historico"}
        for x in con.execute(
            "SELECT * FROM diario_historico WHERE lida_em IS NULL ORDER BY de DESC, oab LIMIT ?",
            (JANELAS_POR_VEZ,),
        )
    ]
    return r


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
    d = diario.situacao(banco, ator, tribunais)
    with db.leitura(banco) as con:
        return {**d, "historico": _historico(con)}


# ---------------------------------------------------------------- receber uma janela lida


def receber(
    banco: Path, ator: Ator, oab: str, de: str, ate: str, itens: list[Any], total: int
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
    if len(itens) < total:
        raise Invalido(
            f"O CNJ informou {total} publicações e chegaram {len(itens)}.",
            "Envie também as outras páginas da lista.",
            regra="R-131",
        )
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
    estranhas, certos = 0, []
    for x in itens:
        try:
            if motivo := peneira.motivo(x):
                certos.append((x, motivo))
        except (AttributeError, TypeError, ValueError):
            estranhas += 1
    try:
        diario.guardar(banco, quem, certos, r)
        if estranhas:
            raise diario.Falhou(f"{estranhas} publicação(ões) num formato que não conheço")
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
    """O computador do escritório não conseguiu ler: o Pauta fica sabendo na hora (R-162)."""
    diario.exigir_papel(ator)
    motivo = " ".join(str(motivo).split())[:200].rstrip(". ") or "sem explicação"
    motivo = f"o computador de {ator.nome.split()[0]} não conseguiu: {motivo}"
    with db.leitura(banco) as con:
        chaves = {f"OAB {j['oab']}" for j in janelas(con) if j["tipo"] == "dia"}
        chaves |= {f"caderno {c['tribunal']}" for c in cadernos(con, tribunais)}
        historico = any(j["tipo"] == "historico" for j in janelas(con))
    for chave in sorted(chaves):
        diario.marcar(banco, chave, erro=motivo)
    if historico:
        diario.anotar_rotina(banco, "histórico", motivo)
    return {"anotado": len(chaves)}


_SEGREDO = re.compile(r"(?i)segredo\s+de\s+justi[çc]a")


def _guardar_historico(banco: Path, oab: str, de: str, itens: list[Any]) -> dict[str, Any]:
    """Publicação antiga não vira pendência: serve para descobrir os processos (R-132)."""
    novas = estranhas = 0
    with db.transacao(banco) as con:
        equipe = set(diario.alvos(con)["oabs"])
        for item in itens:
            try:
                codigo, p = str(item["id"]), {**_processo(item, equipe), "oab": oab}
            except (KeyError, ValueError, TypeError, AttributeError):
                estranhas += 1
                continue
            inserida = con.execute(
                "INSERT OR IGNORE INTO publicacao_externa VALUES (?, NULL, ?, ?)",
                (codigo, f"histórico OAB {oab}", agora()),
            ).rowcount
            if not inserida:
                continue
            novas += 1
            if p["numero"]:
                con.execute(
                    "INSERT INTO processo_achado VALUES (:numero, :tribunal, :orgao, :classe, "
                    ":partes, :cliente, :oab, :sigiloso, :dia, :dia, 1) ON CONFLICT (numero) "
                    "DO UPDATE SET orgao = CASE WHEN :dia > ultima THEN :orgao ELSE orgao END, "
                    "oab = CASE WHEN :dia > ultima THEN :oab ELSE oab END, "
                    "partes = CASE WHEN length(:partes) > length(partes) THEN :partes "
                    "ELSE partes END, cliente = coalesce(cliente, :cliente), "
                    "sigiloso = max(sigiloso, :sigiloso), primeira = min(primeira, :dia), "
                    "ultima = max(ultima, :dia), publicacoes = publicacoes + 1",
                    p,
                )
        con.execute(
            "UPDATE diario_historico SET lida_em = ?, achadas = coalesce(achadas, 0) + ?, "
            "estranhas = ? WHERE oab = ? AND de = ?",
            (agora(), novas, estranhas, oab, de),
        )
    return {"novas": novas, "repetidas": len(itens) - novas - estranhas, "falhas": []}


def _processo(item: dict[str, Any], equipe: set[str]) -> dict[str, Any]:
    dia = date.fromisoformat(str(item["data_disponibilizacao"])[:10]).isoformat()
    digitos = numero_do_item(item)
    numero = str(item.get("numeroprocessocommascara") or "").strip()
    if len(digitos) == 20:
        d = digitos
        numero = f"{d[:7]}-{d[7:9]}.{d[9:13]}.{d[13]}.{d[14:16]}.{d[16:]}"
    partes = {
        str(x.get("nome") or "").strip(): str(x.get("polo") or "").strip()
        for x in item.get("destinatarios") or []
    }
    partes.pop("", None)
    advogados = set(oabs_do_item(item))
    # um só destinatário e só advogados nossos: a parte é o cliente. Fora disso, quem diz é a pessoa
    certo = len(partes) == 1 and advogados and advogados <= equipe
    return {
        "numero": numero,
        "tribunal": str(item.get("siglaTribunal") or "").strip(),
        "orgao": str(item.get("nomeOrgao") or "").strip(),
        "classe": str(item.get("nomeClasse") or "").strip(),
        "partes": "; ".join(f"{n} ({p})" if p else n for n, p in list(partes.items())[:10]),
        "cliente": next(iter(partes)) if certo else None,
        "sigiloso": int(bool(_SEGREDO.search(limpar(item.get("texto"))))),
        "dia": dia,
    }


# ---------------------------------------------------------------- processos achados


def processos(banco: Path, ator: Ator) -> dict[str, Any]:
    diario.exigir_papel(ator)
    with db.leitura(banco) as con:
        return {
            **_historico(con),
            "duvidas": [
                dict(x)
                for x in con.execute(
                    "SELECT numero, partes, classe, ultima FROM processo_achado "
                    "WHERE cliente IS NULL AND ultima >= ? ORDER BY ultima DESC LIMIT 40",
                    ((hoje() - timedelta(days=ATIVO_HA_DIAS)).isoformat(),),
                )
            ],
        }


def trazer_processos(banco: Path, ator: Ator) -> dict[str, Any]:
    """Os processos achados viram uma importação comum: com conferência, totais e desfazer."""
    diario.exigir_papel(ator)
    with db.leitura(banco) as con:
        achados = con.execute(
            "SELECT * FROM processo_achado WHERE ultima >= ? ORDER BY ultima DESC LIMIT 5000",
            ((hoje() - timedelta(days=ATIVO_HA_DIAS)).isoformat(),),
        ).fetchall()
        de_quem = {p["oab"]: p["nome"] for p in pessoas.listar(con) if p["oab"]}
    if not achados:
        raise Invalido(
            "Ainda não achei processos no diário.", 'Peça antes `diario` com acao="historico".'
        )
    saida = io.StringIO()
    escrita = csv.writer(saida)
    escrita.writerow(
        ["Número do processo", "Nome do cliente", "Advogado responsável", "Órgão julgador"]
        + [
            "Segredo de justiça",
            "Partes",
            "Classe",
            "Primeira publicação",
            "Última publicação",
            "Publicações",
        ]
    )
    for x in achados:
        orgao = " · ".join(filter(None, (x["tribunal"], x["orgao"])))
        segredo = "Sim" if x["sigiloso"] else "Não"
        escrita.writerow(
            [x["numero"], x["cliente"] or "", de_quem.get(x["oab"], ""), orgao, segredo]
            + [x["partes"], x["classe"], x["primeira"], x["ultima"], x["publicacoes"]]
        )
    return importacao.trazer(
        banco,
        ator,
        "DJEN",
        documentos.Arquivo("processos-do-djen.csv", io.BytesIO(saida.getvalue().encode())),
        "processos",
        avisos=(
            "Processos achados nas publicações dos últimos 5 anos, com movimento nos últimos 2. O "
            "DJEN não diz quem é o cliente quando há mais de uma parte: essas linhas ficam de fora "
            "até alguém dizer.",
        ),
    )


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
    ) -> None:
        self.banco, self.cnj, self.tribunais, self.dizer = banco, cnj, tribunais, dizer
        try:
            self.horas = [datetime.strptime(h.strip(), "%H:%M").time() for h in horas.split(",")]
        except ValueError:
            raise Invalido("PAUTA_DIARIO_HORAS deve ser como 07:00 ou 07:00,13:00.") from None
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
                self.dizer(f"diário: {r['novas']} novas. {' '.join(r['falhas'])}".strip())
                # recusado: insistir de hora em hora não adianta; tenta no próximo horário
                if not r["falhas"] or r["bloqueado"]:
                    self.lido, self.diario_apos = momento, None
        if self.historico_apos is None or momento >= self.historico_apos:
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
    return COLETOR.read_text(encoding="utf-8").replace('"__PAUTA__"', json.dumps(url))


def comando(url: str) -> str:
    """Uma linha para colar no PowerShell."""
    return (
        'powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-RestMethod '
        f"'{url}/instalar.ps1' | Invoke-Expression\""
    )


def instalador(url: str) -> str:
    """Deixa o coletor rodando todo dia num Windows, sem senha de administrador."""
    return INSTALADOR.read_text(encoding="utf-8").replace("__PAUTA__", url.replace("'", "''"))
