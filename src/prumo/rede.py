"""A rede: advogado acha advogado e fala direto com ele (R-428 a R-433).

O perfil é o que a pessoa quis publicar, e mora no banco de quem hospeda, longe dos casos. Traz o
contato: a conversa segue por lá, fora do Prumo. O Prumo não indica, não ordena por mérito, não
cobra e não põe preço.
"""

import hashlib
import json
import re
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from prumo import avisos, caderno, chamados, chaves, db, laboratorio, mestre, pessoas
from prumo.acesso import Ator, exigir_decisao
from prumo.erros import Conflito, ErroPrumo, Invalido, NaoEncontrado, SemPermissao
from prumo.escritorio import UFS, ler_oab
from prumo.escritorios import SUSPENSO
from prumo.ids import novo_id
from prumo.relogio import agora, hoje

VALE = timedelta(days=90)
LEMBRAR = timedelta(days=7)  # antes de sair da lista
GUARDAR = timedelta(days=365)  # o perfil que ninguém renovou
HORA = 9  # do lembrete: horário de escritório
POR_PAGINA = 10
CASA = "casa"
PERFIL = ("perfil", "perfis")  # como a IA o chama
PUBLICAM = ("socio", "advogado", "controladoria")
TIPOS = {"advogado": "Advogado(a)", "escritorio": "Escritório", "equipe": "Equipe"}
# o que se contrata de um colega; a pessoa pode escrever outro
SERVICOS = (
    *("audiência", "despacho com o juiz", "cópias e fotos do processo", "protocolo"),
    *("diligência em cartório", "sustentação oral", "acompanhar perícia"),
)
CAMPOS = {
    "nome": 120,
    "oab": 20,
    "cidades": 30,
    "servicos": 12,
    "virtual": 0,
    "areas": 12,
    "contato": 200,
    "apresentacao": 400,
}
LISTAS = ("cidades", "servicos", "areas")
ORDENS = ("tipo", "confirmar", "retirar", "trocar_link")
_CIDADE = re.compile(r"(.+?)\s*[/,(-]\s*([A-Za-z]{2})\)?$")
_PRECO = re.compile(r"(?i)r\$|\b\d[\d.,]*\s*reais\b")
_CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
_SENHA = next(padrao for padrao, o_que in chamados.SEGREDOS if o_que == "senha")
_PROCESSO = next(padrao for padrao, o_que in chamados.SEGREDOS if o_que == "número de processo")
_LINK = re.compile(r"(?i)https?://|\bwww\.")
_VAZIAS = frozenset(
    re.findall(
        r"\w+",
        "a o e as os um uma de do da dos das em no na nos nas para por com que quem faz fazer "
        "alguem advogado advogada colega correspondente preciso procuro",
    )
)
FORA_DA_REDE = (
    "Este Prumo não está ligado à rede de advogados.",
    "Ela existe no endereço que reúne vários escritórios. Por aqui: veja em `equipe` quem está "
    "livre e, em `buscar` tipo contato, os correspondentes que a casa já usou.",
)


@contextmanager
def _central(caminho: Path | None, escrever: bool = False) -> Iterator[sqlite3.Connection]:
    if not caminho:
        raise Invalido(*FORA_DA_REDE, regra="R-428")
    try:
        mestre.migrar(caminho)
        with db.transacao(caminho, sem_teto=True) if escrever else db.leitura(caminho) as con:
            yield con
    except (sqlite3.Error, OSError) as erro:
        raise Conflito(
            "A rede está fora do ar, e nada mudou.",
            "O resto do Prumo funciona. Tente de novo mais tarde.",
        ) from erro


def _de(banco: Path) -> str:
    return str(Path(banco).resolve())


def _no_ar(banco: str) -> bool:
    """O arquivo está lá, e quem hospeda não suspendeu. Conectar criaria um banco vazio."""
    caminho = Path(banco)
    return caminho.exists() and not (caminho.parent / SUSPENSO).exists()


def _desde(quanto: timedelta) -> str:
    return (datetime.fromisoformat(agora()) - quanto).isoformat(timespec="seconds")


def _ate(vale_desde: str) -> str:
    return (datetime.fromisoformat(vale_desde) + VALE).date().isoformat()


def _ate_dito(vale_desde: str) -> str:
    return f"{date.fromisoformat(_ate(vale_desde)):%d/%m/%Y}"


# ---------------------------------------------------------------- o perfil


def _lista(valor: Any) -> list[str]:
    itens = re.split(r"[;\n]", valor) if isinstance(valor, str) else list(valor or [])
    limpos = [" ".join(str(x).split()) for x in itens]
    return list(dict.fromkeys(x for x in limpos if x))


def ler_cidade(texto: str) -> str:
    """'natal - rn' → 'Natal/RN'; só o estado vale por ele todo."""
    if texto.upper() in UFS:
        return texto.upper()
    x = _CIDADE.fullmatch(texto)
    if not x or x[2].upper() not in UFS:
        raise Invalido(
            f"De qual estado é “{texto[:60]}”?",
            "Escreva cidade e estado, como Natal/RN. Só RN vale pelo estado inteiro.",
        )
    nome = x[1].strip()
    return f"{nome.title() if nome.islower() or nome.isupper() else nome}/{x[2].upper()}"


def _limpar(campos: dict[str, Any], atual: dict[str, Any]) -> dict[str, Any]:
    if outros := campos.keys() - CAMPOS.keys() - set(ORDENS):
        raise Invalido(
            f"O perfil não tem {', '.join(sorted(outros))}.", f"Campos: {', '.join(CAMPOS)}."
        )
    d = dict(atual)
    for campo in CAMPOS.keys() & campos.keys():
        valor = campos[campo]
        if campo in LISTAS:
            d[campo] = _lista(valor)
        elif campo == "virtual":
            d[campo] = valor in (True, 1, "true", "sim", "on")
        else:
            d[campo] = " ".join(str(valor or "").split())
        if campo != "virtual" and len(d[campo]) > CAMPOS[campo]:
            raise Invalido(f"`{campo}` vai até {CAMPOS[campo]}.")
        if campo in LISTAS and any(len(x) > 60 for x in d[campo]):
            raise Invalido(f"Cada item de `{campo}` vai até 60 letras.")
    d["cidades"] = list(dict.fromkeys(ler_cidade(x) for x in d.get("cidades") or []))
    if d.get("oab"):
        d["oab"] = ler_oab(d["oab"])
    return d


def _conferir(con: sqlite3.Connection, ator: Ator, texto: str, onde: str) -> None:
    """O perfil não leva o que é do cliente (R-430)."""
    for padrao, o_que in ((_PROCESSO, "número de processo"), (_CPF, "CPF"), (_SENHA, "senha")):
        if achado := padrao.search(texto):
            raise Invalido(
                f"O texto tem {o_que}: “{achado.group()[:40]}”.",
                f"{onde} Diga só o serviço, a cidade e a data; o resto vai pelo contato direto, "
                "depois de conferir se há conflito.",
                regra="R-430",
            )
    if nome := chamados.achar_nome(con, ator, texto):
        raise Invalido(
            f"O texto cita “{nome}”, que está no cadastro do escritório.",
            f"{onde} Tire o nome. As partes se dizem pelo contato direto, para conferir conflito.",
            regra="R-430",
        )


def _faltam(tipo: str, d: dict[str, Any]) -> list[str]:
    falta = [c for c in ("nome", "servicos", "contato") if not d.get(c)]
    if tipo == "advogado" and not d.get("oab"):
        falta.append("oab")
    if not d.get("cidades") and not d.get("virtual"):
        falta.append("cidades")
    return falta


def _palavras(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", pessoas.normalizar(texto)).strip()


def _busca(tipo: str, d: dict[str, Any]) -> str:
    partes = [tipo, d["nome"], *d["cidades"], *d["servicos"], *(d.get("areas") or [])]
    partes += [d.get("apresentacao") or "", "virtual online" if d.get("virtual") else ""]
    return f" {_palavras(' '.join(partes))} "


def _tipo(ator: Ator, dito: Any) -> tuple[str, str]:
    """O tipo e de quem é: o da pessoa, ou o da casa, que só sócio publica."""
    tipo = _palavras(str(dito or "advogado")).replace("advogada", "advogado")
    if tipo not in TIPOS:
        raise Invalido("De quem é o perfil?", f"`tipo`: {', '.join(TIPOS)}.")
    return tipo, ator.pessoa_id if tipo == "advogado" else CASA


def perfil(
    banco: Path,
    ator: Ator,
    campos: dict[str, Any] | None = None,
    *,
    central: Path | None,
    escritorio: str,
    url: str = "",
) -> dict[str, Any]:
    """Mostra como fica; só publica, renova, troca o link ou retira com a palavra da pessoa."""
    campos = dict(campos or {})
    meu = _de(banco)
    tipo, dono = _tipo(ator, campos.get("tipo"))
    with _central(central) as con:
        linha = con.execute(
            "SELECT * FROM perfil WHERE banco = ? AND dono = ?", (meu, dono)
        ).fetchone()
        no_ar = linha and _mostrar(linha, url)
    mexe = [c for c in ("retirar", "trocar_link", "confirmar") if campos.get(c)]
    if mexe or campos.keys() - {"tipo"}:
        if ator.papel not in PUBLICAM:
            raise SemPermissao(
                "Quem publica perfil é advogado, sócio ou controladoria.",
                "Peça a um deles.",
                regra="R-428",
            )
        if dono == CASA and ator.papel != "socio":
            raise SemPermissao("Só um sócio publica o perfil do escritório.", regra="R-428")
    if mexe:
        exigir_decisao(ator)
    if campos.get("retirar") or campos.get("trocar_link"):
        if not linha:
            raise NaoEncontrado("Não há perfil publicado.")
        with _central(central, escrever=True) as con:
            if campos.get("retirar"):
                con.execute("DELETE FROM perfil WHERE id = ?", (linha["id"],))
                return {"estado": "retirado"}
            codigo = chaves.novo_perfil()
            con.execute("UPDATE perfil SET codigo = ? WHERE id = ?", (codigo, linha["id"]))
        return {**no_ar, "estado": "link_novo", "link": _link(url, codigo)}
    with db.leitura(banco) as con:
        de_quem = con.execute("SELECT oab FROM pessoa WHERE id = ?", (ator.pessoa_id,)).fetchone()
        padrao = (
            {"nome": escritorio}
            if dono == CASA
            else {"nome": ator.nome, "oab": de_quem["oab"] or ""}
        )
        dados = _limpar(campos, json.loads(linha["dados"]) if linha else padrao)
        falta = _faltam(tipo, dados)
        livres = [*(dados.get("servicos") or []), *(dados.get("areas") or [])]
        aberto = " ".join([dados.get("apresentacao") or "", *livres])
        if _PRECO.search(f"{dados['nome']} {aberto}"):
            raise Invalido(
                "Perfil não leva preço.",
                "A OAB restringe divulgar valor de honorários. Escreva “a combinar”, ou nada.",
                regra="R-429",
            )
        if _LINK.search(aberto):
            raise Invalido("Endereço de site vai em `contato`.")
        _conferir(con, ator, aberto, "O perfil é lido por outros advogados.")
    rascunho = {**dados, "tipo": tipo, "tipo_dito": TIPOS[tipo], "falta": falta}
    if not campos.get("confirmar"):
        if linha and not campos.keys() - {"tipo"}:
            return {**no_ar, "estado": "no_ar" if no_ar["vale"] else "vencido"}
        return {**rascunho, "estado": "rascunho", "ja_publicado": bool(linha)}
    if falta:
        raise Invalido(f"Falta {', '.join(falta)}.", "Pergunte à pessoa e mostre de novo.")
    agora_ = agora()
    with _central(central, escrever=True) as con:
        con.execute(
            "INSERT INTO perfil (id, banco, dono, pessoa, dados, busca, laboratorio, codigo, "
            "criado_em, vale_desde) VALUES (:id, :banco, :dono, :pessoa, :dados, :busca, :lab, "
            ":codigo, :agora, :agora) ON CONFLICT (banco, dono) DO UPDATE SET "
            "pessoa = excluded.pessoa, dados = excluded.dados, busca = excluded.busca, "
            "laboratorio = excluded.laboratorio, vale_desde = excluded.vale_desde, "
            "lembrado_em = NULL",
            {
                "id": novo_id("perf"),
                "banco": meu,
                "dono": dono,
                "pessoa": ator.pessoa_id,
                "dados": json.dumps({**dados, "tipo": tipo}, ensure_ascii=False),
                "busca": _busca(tipo, dados),
                "lab": int(bool(laboratorio.equipe(banco))),
                "codigo": chaves.novo_perfil(),
                "agora": agora_,
            },
        )
        linha = con.execute(
            "SELECT * FROM perfil WHERE banco = ? AND dono = ?", (meu, dono)
        ).fetchone()
        return {**_mostrar(linha, url), "estado": "publicado"}


def _link(url: str, codigo: str) -> str:
    return f"{url.rstrip('/')}/rede/{codigo}"


def _mostrar(linha: sqlite3.Row, url: str) -> dict[str, Any]:
    d = json.loads(linha["dados"])
    r = {
        **d,
        "id": linha["id"],
        "tipo_dito": TIPOS[d["tipo"]],
        "vale": linha["vale_desde"] > _desde(VALE),
        "ate": _ate(linha["vale_desde"]),
        "link": _link(url, linha["codigo"]),
    }
    return r


# ---------------------------------------------------------------- procurar


def _vivo(linha: sqlite3.Row) -> bool | None:
    """O escritório está no ar e quem publicou continua nele: saiu, o perfil some da lista. O da
    casa vale enquanto houver sócio. `None`: não dá para saber agora."""
    if not _no_ar(linha["banco"]):
        return None
    try:
        with db.leitura(Path(linha["banco"])) as con:
            return bool(
                con.execute(
                    "SELECT 1 FROM pessoa WHERE ativo = 1 AND (id = ? OR (papel = 'socio' AND ?))",
                    (linha["pessoa"], linha["dono"] == CASA),
                ).fetchone()
            )
    except (sqlite3.Error, ErroPrumo):
        return None


def _casa(busca: str, palavras: list[str]) -> bool:
    # duas letras é estado, e vale inteiro; o resto casa pelo começo ("audiências" e "audiência")
    return all(
        f" {p} " in busca if len(p) <= 2 else f" {p.removesuffix('s')}" in busca for p in palavras
    )


def _cobre(cidades: list[str], quais: list[str]) -> bool:
    """A cidade pedida, ou o estado inteiro dela. Sem o estado, basta o nome da cidade."""
    onde = [_palavras(c) for c in cidades]
    for q in quais:
        pedida = f" {_palavras(q)}"  # pode vir com palavra antes: "Audiência Natal/RN"
        if any(pedida.endswith(f" {c}") or pedida[1:] == c[:-3] for c in onde):
            return True
    return False


def procurar(
    banco: Path,
    ator: Ator,
    texto: str | None = "",
    filtros: dict[str, Any] | None = None,
    pagina: int = 1,
    *,
    central: Path | None,
    url: str = "",
) -> dict[str, Any]:
    """Quem publicou perfil e serve. A ordem é sorteada a cada dia: ninguém é indicado (R-429)."""
    f = {k: v for k, v in (filtros or {}).items() if v not in (None, "", [])}
    if outros := f.keys() - {"cidade", "uf", "servico", "virtual"}:
        raise Invalido(
            f"Não procuro por {', '.join(sorted(outros))}.",
            "Use texto livre ou filtros: cidade (Natal/RN), uf, servico, virtual.",
        )
    texto = str(texto or "")
    # "audiência em São José de Mipibu/RN": o que vem com estado é cidade
    quais = re.findall(
        r"([A-ZÀ-Ú][\wà-ú']+(?: (?:d[aeo]s? )?[A-ZÀ-Ú][\wà-ú']+)*/[A-Za-z]{2})\b", texto
    )
    for x in quais:
        texto = texto.replace(x, " ")
    if cidade := str(f.get("cidade") or "").strip():
        quais.append(ler_cidade(cidade) if _CIDADE.fullmatch(cidade) else cidade)
    uf = str(f.get("uf") or (cidade if cidade.upper() in UFS else "")).upper()
    ufs = {q[-2:].upper() for q in quais if "/" in q} | ({uf} if uf else set())
    palavras = [
        p for p in _palavras(f"{texto} {f.get('servico') or ''}").split() if p not in _VAZIAS
    ]
    with _central(central) as con:
        linhas = con.execute(
            "SELECT * FROM perfil WHERE vale_desde > ? AND laboratorio = ?",
            (_desde(VALE), int(bool(laboratorio.equipe(banco)))),
        ).fetchall()
    # ao vivo, em memória: 10 mil perfis custam menos de 0,1 s
    servem, perto = [], []
    for x in linhas:
        d = json.loads(x["dados"])
        if not _casa(x["busca"], palavras):
            continue
        no_estado = any(c[-2:] in ufs for c in d["cidades"])
        aqui = _cobre(d["cidades"], quais) if quais else no_estado
        por_video = bool(d.get("virtual"))
        if aqui or (por_video if f.get("virtual") else not (quais or ufs)):
            servem.append(x)
        elif no_estado or por_video:
            perto.append(x)
    achou = bool(servem)
    ordem = lambda x: hashlib.sha256(f"{x['id']}{hoje()}".encode()).digest()  # noqa: E731
    todos = sorted(servem or perto, key=ordem)
    pagina = max(1, pagina)
    fatia = todos[(pagina - 1) * POR_PAGINA : pagina * POR_PAGINA]
    meu = _de(banco)
    itens = [{**_mostrar(x, url), "daqui": x["banco"] == meu} for x in fatia if _vivo(x)]
    return {
        "itens": itens,
        "exato": achou,
        "pagina": pagina,
        "tem_mais": len(todos) > pagina * POR_PAGINA,
        "procurou": bool(palavras or quais or uf or f.get("virtual")),
    }


# ---------------------------------------------------------------- pelo link, sem conta


def _um_perfil(con: sqlite3.Connection, onde: str, valor: str) -> sqlite3.Row:
    x = con.execute(
        f"SELECT * FROM perfil WHERE {onde} = ? AND vale_desde > ?", (valor, _desde(VALE))
    ).fetchone()
    if not x or not _vivo(x):
        raise NaoEncontrado("Este perfil não está mais no ar.", "Procure de novo na rede.")
    return x


def pelo_link(central: Path | None, codigo: str, url: str = "") -> dict[str, Any]:
    with _central(central) as con:
        return _mostrar(_um_perfil(con, "codigo", codigo), url)


# ---------------------------------------------------------------- todo dia


class Robo:
    """Pergunta se o perfil ainda vale e tira o que ninguém renovou (R-433)."""

    def __init__(self, central: Path, dizer: Callable[[str], None] = print) -> None:
        self.central, self.dizer = central, dizer
        self.feito: date | None = None

    def passo(self, momento: datetime) -> None:
        if momento.hour < HORA or self.feito == momento.date() or not self.central.is_file():
            return
        self.feito = momento.date()
        if n := lembrar(self.central):
            self.dizer(f"rede: {n} perfil(is) perto de sair da lista")


def lembrar(central: Path) -> int:
    with _central(central, escrever=True) as con:
        con.execute("DELETE FROM perfil WHERE vale_desde < ?", (_desde(GUARDAR),))
        todos = con.execute("SELECT * FROM perfil").fetchall()
    # quem deixou o escritório não fica no cadastro de quem hospeda
    como = {x["id"]: _vivo(x) for x in todos}
    with _central(central, escrever=True) as con:
        sairam = [(i,) for i, vivo in como.items() if vivo is False]
        con.executemany("DELETE FROM perfil WHERE id = ?", sairam)
    feitos, perto = 0, _desde(VALE - LEMBRAR)
    for x in todos:
        if x["lembrado_em"] or x["vale_desde"] >= perto or not como[x["id"]]:
            continue
        d = json.loads(x["dados"])
        texto = (
            f"O perfil de {d['nome']} sai da lista de advogados em "
            f"{_ate_dito(x['vale_desde'])}. Continua valendo? Diga à sua IA “meu perfil na "
            "rede continua valendo”, ou abra Rede de advogados. Se não, é só dar por feita."
        )
        campos = {
            "o_que": "Confirmar se o seu perfil na rede continua valendo",
            "quem": x["pessoa"],
            "ate_quando": _ate(x["vale_desde"]),
            "duracao_min": 5,
        }
        try:
            with db.transacao(Path(x["banco"]), sem_teto=True) as con:
                if not (dela := avisos.como_ator(con, x["pessoa"])):
                    continue
                quem = replace(dela, via="extensao", agente="Rede")
                caderno.registrar_em(con, quem, "tarefa", campos, corpo_md=texto, origem="Rede")
        except (sqlite3.Error, OSError, ErroPrumo):
            continue  # fora do ar agora: amanhã tenta de novo
        with _central(central, escrever=True) as con:
            con.execute("UPDATE perfil SET lembrado_em = ? WHERE id = ?", (agora(), x["id"]))
        feitos += 1
    return feitos


def frase(central: Path) -> str:
    """Para quem hospeda saber se a rede serve: um número, sem nome."""
    with _central(central) as con:
        n = con.execute(
            "SELECT count(*) FROM perfil WHERE vale_desde > ?", (_desde(VALE),)
        ).fetchone()[0]
    return f"Rede de advogados: {n} perfil(is) no ar."
