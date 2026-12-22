"""Conta prazos processuais e mostra a conta (R-07).

- Exclui o dia do começo e inclui o do vencimento (CPC, art. 224).
- Disponibilizado no diário → publicado no dia útil seguinte → conta a partir do próximo dia útil
  (art. 224, §§ 2º e 3º).
- Dias úteis por padrão (art. 219); `corridos` para prazos penais e materiais.
- De 20/12 a 20/01 a contagem para (art. 220); `sem_recesso` para o que não para.

Na dúvida, a data sai antes, nunca depois: só não conta como dia útil o feriado nacional e o que o
escritório registrou (`feriado`). Carnaval, Corpus Christi e afins, sem registro, contam como dia
útil, e a resposta avisa.
"""

import json
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from pauta import db
from pauta.acesso import Ator
from pauta.erros import Invalido
from pauta.pessoas import normalizar
from pauta.relogio import DIAS, hoje

NACIONAIS = {
    (1, 1): "Confraternização Universal",
    (4, 21): "Tiradentes",
    (5, 1): "Dia do Trabalho",
    (9, 7): "Independência",
    (10, 12): "Nossa Senhora Aparecida",
    (11, 2): "Finados",
    (11, 15): "Proclamação da República",
    (11, 20): "Consciência Negra",
    (12, 25): "Natal",
}
# não são feriado em todo tribunal: contam como dia útil até alguém registrar
TALVEZ_FIXOS = {
    (8, 11): "Dia do Advogado",
    (10, 28): "Dia do Servidor Público",
    (11, 1): "Todos os Santos",
    (12, 8): "Dia da Justiça",
}
TALVEZ_MOVEIS = {
    -48: "segunda de Carnaval",
    -47: "terça de Carnaval",
    -46: "Quarta-feira de Cinzas",
    -3: "Quinta-feira Santa",
    60: "Corpus Christi",
}
UFS = "AC AL AP AM BA CE DFT ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SE SP TO"
UF_DO_TJ = re.findall(r"[A-Z]+", UFS)  # na ordem dos códigos do CNJ
CONTADO_DE = ("disponibilizacao", "publicacao", "intimacao")
MAX_DIAS = 730
CNJ = re.compile(r"\d{7}-?\d{2}\.?\d{4}\.?\d\.?\d{2}\.?\d{4}")


@dataclass(frozen=True)
class Feriado:
    inicio: date
    fim: date
    nome: str


@dataclass
class Conta:
    fatal: date
    primeiro: date
    memoria: str
    alertas: list[str] = field(default_factory=list)


def _pascoa(ano: int) -> date:
    """Algoritmo de Meeus/Butcher."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    mes, dia = divmod(h + m - 7 * n + 114, 31)
    return date(ano, mes, dia + 1)


def talvez_feriado(d: date) -> str | None:
    return TALVEZ_FIXOS.get((d.month, d.day)) or TALVEZ_MOVEIS.get((d - _pascoa(d.year)).days)


def feriado_em(d: date, feriados: list[Feriado]) -> str | None:
    if nome := NACIONAIS.get((d.month, d.day)):
        return nome
    if (d - _pascoa(d.year)).days == -2:
        return "Sexta-feira Santa"
    return next((f.nome for f in feriados if f.inicio <= d <= f.fim), None)


def nao_util(d: date, feriados: list[Feriado]) -> bool:
    return d.weekday() >= 5 or feriado_em(d, feriados) is not None


def no_recesso(d: date) -> bool:
    return (d.month, d.day) >= (12, 20) or (d.month, d.day) <= (1, 20)


def dizer(d: str) -> str:
    return _dizer(date.fromisoformat(d))


def _dizer(d: date) -> str:
    return f"{DIAS[d.weekday()]}, {d:%d/%m/%Y}"


def contar(
    inicio: date,
    dias: int,
    *,
    contado_de: str = "publicacao",
    corridos: bool = False,
    em_dobro: bool = False,
    sem_recesso: bool = False,
    feriados: list[Feriado] | None = None,
) -> Conta:
    feriados = feriados or []
    if contado_de not in CONTADO_DE:
        raise Invalido(f"`contado_de` deve ser um destes: {', '.join(CONTADO_DE)}.")
    total = dias * (2 if em_dobro else 1)
    if not 1 <= total <= MAX_DIAS:
        raise Invalido(f"O prazo deve ter de 1 a {MAX_DIAS} dias.")

    def parado(d: date) -> bool:
        return nao_util(d, feriados) or (not sem_recesso and no_recesso(d))

    def proximo(d: date, fora) -> date:
        d += timedelta(days=1)
        while fora(d):
            d += timedelta(days=1)
        return d

    def util(d: date) -> bool:
        return not nao_util(d, feriados)

    linhas, alertas = [], []
    if contado_de == "disponibilizacao":
        marco = proximo(inicio, lambda d: not util(d))
        linhas.append(f"Disponibilizada: {_dizer(inicio)}. Publicada: {_dizer(marco)}.")
    else:
        nome = "Publicada" if contado_de == "publicacao" else "Intimação"
        marco = inicio if util(inicio) else proximo(inicio, lambda d: not util(d))
        linhas.append(f"{nome}: {_dizer(inicio)}.")
        if marco != inicio:
            linhas.append(f"Não foi dia útil: vale {_dizer(marco)}.")
    primeiro = d = proximo(marco, parado)
    n = 1
    while n < total:
        if corridos:
            d += timedelta(days=1)
            n += sem_recesso or not no_recesso(d)
        else:
            d = proximo(d, parado)
            n += 1
    ultimo = d
    while parado(d):  # só em dias corridos: vencimento em dia sem expediente vai ao seguinte
        d += timedelta(days=1)

    tipo = "corridos" if corridos else "úteis"
    dobro = f" (em dobro: {dias} x 2)" if em_dobro else ""
    linhas.append(f"Primeiro dia: {_dizer(primeiro)}. São {total} dias {tipo}{dobro}.")
    if d != ultimo:
        linhas.append(f"Cairia em {_dizer(ultimo)}, sem expediente.")
    periodo = [marco + timedelta(days=i) for i in range(1, (d - marco).days + 1)]
    if not sem_recesso and any(no_recesso(x) for x in periodo):
        linhas.append("Parou no recesso (20/12 a 20/01).")
    pulados = [
        f"{x:%d/%m} ({nome})"
        for x in periodo
        if x.weekday() < 5
        and (nome := feriado_em(x, feriados))
        and (sem_recesso or not no_recesso(x))
    ]
    if pulados:
        linhas.append(f"Feriados: {', '.join(pulados)}.")
    linhas.append(f"Data fatal: {_dizer(d)}.")
    talvez = [
        f"{x:%d/%m} ({nome})"
        for x in ([primeiro, d] if corridos else periodo)
        if primeiro <= x <= d and not parado(x) and (nome := talvez_feriado(x))
    ]
    if talvez:
        alertas.append(
            f"Contei como dia útil: {', '.join(dict.fromkeys(talvez))}. Se foi feriado no "
            "tribunal, registre um `feriado`; a data certa seria depois, então esta é segura."
        )
    if d < hoje():
        alertas.append(f"Esta conta dá uma data que já passou ({d:%d/%m/%Y}). Confira o início.")
    return Conta(d, primeiro, " ".join(linhas), alertas)


# ---------------------------------------------------------------- feriados do escritório


def tribunal_do(numero: str) -> str | None:
    """Número CNJ → sigla: 0801234-56.2026.8.20.5001 é TJRN."""
    n = re.sub(r"\D", "", numero or "")
    if len(n) != 20:
        return None
    ramo, tr = n[13], int(n[14:16])
    if ramo == "8" and 1 <= tr <= len(UF_DO_TJ):
        return f"TJ{UF_DO_TJ[tr - 1]}"
    if ramo == "6" and 1 <= tr <= len(UF_DO_TJ):
        return f"TRE{UF_DO_TJ[tr - 1][:2]}"
    if tr:
        return {"4": f"TRF{tr}", "5": f"TRT{tr}"}.get(ramo)
    return {"3": "STJ", "1": "STF", "5": "TST"}.get(ramo)


def feriados_de(con: sqlite3.Connection, processo: dict[str, Any] | None) -> list[Feriado]:
    """Os que valem para o processo. Nota privada não conta: a data é a mesma para todos."""
    processo = processo or {}
    tribunal, orgao = tribunal_do(processo.get("numero", "")), normalizar(processo.get("orgao", ""))
    achados = []
    for x in con.execute(
        "SELECT campos_json FROM nota WHERE tipo = 'feriado' AND arquivada = 0 "
        "AND visibilidade = 'escritorio'"
    ):
        c = json.loads(x["campos_json"])
        if c.get("tribunal") and c["tribunal"] != tribunal:
            continue
        if c.get("comarca") and normalizar(c["comarca"]) not in orgao:
            continue
        ini = date.fromisoformat(c["data"])
        achados.append(Feriado(ini, date.fromisoformat(c.get("ate") or c["data"]), c["nome"]))
    return achados


def somar_meses(d: date, meses: int) -> date:
    """O mesmo dia, meses depois (ou antes); 31 vira o último dia do mês que não tem 31."""
    ano, mes = divmod(d.year * 12 + d.month - 1 + meses, 12)
    seguinte = date(ano + (mes == 11), (mes + 1) % 12 + 1, 1)
    return date(ano, mes + 1, min(d.day, (seguinte - timedelta(days=1)).day))


def ultimo_dia(con: sqlite3.Connection, contrato: dict[str, Any]) -> date:
    """Até quando avisar que o contrato não renova. Caiu em dia sem expediente, antecipa (R-177)."""
    d, feriados = date.fromisoformat(contrato["fim"]), feriados_de(con, None)
    n, _, unidade = contrato.get("aviso", "0 dias").partition(" ")
    if unidade == "meses":
        d = somar_meses(d, -int(n))
    elif unidade == "dias":
        d -= timedelta(days=int(n))
    else:
        for _ in range(int(n)):
            d -= timedelta(days=1)
            while nao_util(d, feriados):
                d -= timedelta(days=1)
    while nao_util(d, feriados):
        d -= timedelta(days=1)
    return d


def _campos(con: sqlite3.Connection, nota_id: str | None) -> dict[str, Any]:
    linha = con.execute("SELECT campos_json FROM nota WHERE id = ?", (nota_id,)).fetchone()
    return json.loads(linha["campos_json"]) if linha else {}


def _data(texto: Any, campo: str) -> date:
    try:
        return date.fromisoformat(str(texto))
    except ValueError:
        raise Invalido(f"`{campo}` deve ser uma data AAAA-MM-DD.") from None


def interna(fatal: date, feriados: list[Feriado], uteis: int = 2) -> date:
    """Dois dias úteis antes da fatal, sem cair no passado (R-02)."""
    d = fatal
    while uteis:
        d -= timedelta(days=1)
        uteis -= not (nao_util(d, feriados) or no_recesso(d))
    return min(fatal, max(d, hoje()))


OPCOES = ("dias", "a_partir_de", "contado_de", "corridos", "em_dobro", "sem_recesso")


def preencher_prazo(
    con: sqlite3.Connection, campos: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """`dias` no lugar de `data_fatal`: o servidor conta e guarda a conta na nota."""
    campos = dict(campos)
    opcoes = {k: campos.pop(k) for k in OPCOES if k in campos}
    feriados = feriados_de(con, _campos(con, campos.get("processo")))
    alertas: list[str] = []
    if opcoes:
        if "dias" not in opcoes:
            raise Invalido("Para o sistema contar, informe `dias`.", regra="R-07")
        if campos.get("data_fatal"):
            raise Invalido("Informe `dias` ou `data_fatal`, não os dois.", regra="R-07")
        pub = _campos(con, campos.get("publicacao"))
        inicio = opcoes.pop("a_partir_de", None) or pub.get("data")
        if not inicio:
            raise Invalido(
                "Falta o dia em que o prazo começou.",
                "Informe `a_partir_de` e `contado_de` (disponibilizacao, publicacao, intimacao).",
                regra="R-07",
            )
        dias = opcoes.pop("dias")
        if isinstance(dias, bool) or not isinstance(dias, int):
            raise Invalido("`dias` deve ser um número inteiro.")
        conta = contar(_data(inicio, "a_partir_de"), dias, feriados=feriados, **opcoes)
        campos["data_fatal"] = conta.fatal.isoformat()
        campos["memoria_calculo"] = conta.memoria
        alertas = conta.alertas
    if campos.get("data_fatal") and not campos.get("data_interna"):
        try:
            fatal = date.fromisoformat(campos["data_fatal"])
        except (TypeError, ValueError):
            return campos, alertas  # a validação explica o erro
        campos["data_interna"] = interna(fatal, feriados).isoformat()
    return campos, alertas


def simular(
    banco: Path,
    ator: Ator,
    dias: int,
    a_partir_de: str,
    contado_de: str = "publicacao",
    processo: str | None = None,
    corridos: bool = False,
    em_dobro: bool = False,
    sem_recesso: bool = False,
) -> dict[str, Any]:
    """A conta, sem gravar nada."""
    from pauta.caderno import nota_visivel  # caderno também usa este módulo

    with db.leitura(banco) as con:
        alvo = json.loads(nota_visivel(con, ator, processo)["campos_json"]) if processo else None
        conta = contar(
            _data(a_partir_de, "a_partir_de"),
            dias,
            contado_de=contado_de,
            corridos=corridos,
            em_dobro=em_dobro,
            sem_recesso=sem_recesso,
            feriados=feriados_de(con, alvo),
        )
    return {
        "data_fatal": conta.fatal.isoformat(),
        "conta": conta.memoria,
        **({"alertas": conta.alertas} if conta.alertas else {}),
    }
