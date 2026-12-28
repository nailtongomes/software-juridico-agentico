"""A rede: advogado acha advogado, e a mensagem cai no que chegou (R-428 a R-433).

O perfil é o que a pessoa quis publicar, e mora no banco de quem hospeda, longe dos casos. A
mensagem não fica lá: entra no escritório de quem a recebe como tudo o que chega por fora, e a IA
de lá sugere o destino. O Prumo não indica, não ordena por mérito, não cobra e não põe preço.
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
from prumo.caderno import nota_visivel
from prumo.chegou import DA_REDE
from prumo.erros import Conflito, ErroPrumo, Invalido, NaoEncontrado, SemPermissao
from prumo.escritorio import UFS, ler_oab
from prumo.escritorios import SUSPENSO
from prumo.ids import novo_id
from prumo.relogio import agora, hoje

VALE = timedelta(days=90)
LEMBRAR = timedelta(days=7)  # antes de sair da lista
GUARDAR = timedelta(days=365)  # o rastro das mensagens e o perfil que ninguém renovou
HORA = 9  # do lembrete: horário de escritório
POR_PAGINA = 10
MAX_TEXTO = 1500
POR_DIA, SEM_RESPOSTA, DE_FORA_POR_DIA = 20, 3, 10
CASA = "casa"
SEM_CONTA = "pelo link do perfil, sem conta"
PERFIL, MENSAGEM = ("perfil", "perfis"), ("mensagem", "mensagens")  # como a IA os chama
PUBLICAM = ("socio", "advogado", "controladoria")
FALAM = (*PUBLICAM, "secretaria")
RECEBEM = ("socio", "controladoria", "secretaria")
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
_NOME = re.compile(r"[^\W\d_][\w .'’&-]{2,79}")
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
            "A rede está fora do ar, e nada foi enviado.",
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
    """Nem perfil nem mensagem leva o que é do cliente (R-430)."""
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
        no_ar = linha and _mostrar(con, linha, url, dele=True)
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
        return {**_mostrar(con, linha, url, dele=True), "estado": "publicado"}


def _link(url: str, codigo: str) -> str:
    return f"{url.rstrip('/')}/rede/{codigo}"


def _mostrar(
    con: sqlite3.Connection, linha: sqlite3.Row, url: str, dele: bool = False
) -> dict[str, Any]:
    d = json.loads(linha["dados"])
    r = {
        **d,
        "id": linha["id"],
        "tipo_dito": TIPOS[d["tipo"]],
        "vale": linha["vale_desde"] > _desde(VALE),
        "ate": _ate(linha["vale_desde"]),
        "link": _link(url, linha["codigo"]),
    }
    if dele:  # quantas chegaram é conta só de quem recebe
        r["recebidas"] = con.execute(
            "SELECT count(*) FROM recado WHERE perfil = ?", (linha["id"],)
        ).fetchone()[0]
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
    with _central(central) as con:
        itens = [{**_mostrar(con, x, url), "daqui": x["banco"] == meu} for x in fatia if _vivo(x)]
    return {
        "itens": itens,
        "exato": achou,
        "pagina": pagina,
        "tem_mais": len(todos) > pagina * POR_PAGINA,
        "procurou": bool(palavras or quais or uf or f.get("virtual")),
    }


# ---------------------------------------------------------------- a mensagem


def _texto(valor: Any) -> str:
    texto = re.sub(r"\n{3,}", "\n\n", str(valor or "").strip())
    if len(texto) < 10:
        raise Invalido("Falta o texto da mensagem.", "Diga o serviço, a cidade e a data.")
    if len(texto) > MAX_TEXTO:
        raise Invalido(f"A mensagem vai até {MAX_TEXTO} letras.")
    return texto


def _quem_recebe(con: sqlite3.Connection, pessoa: str) -> Ator:
    """A pessoa; se ela saiu, um sócio de lá: resposta não se perde."""
    dela = avisos.como_ator(con, pessoa)
    if not dela:
        x = con.execute(
            "SELECT id FROM pessoa WHERE papel = 'socio' AND ativo = 1 ORDER BY rowid"
        ).fetchone()
        dela = avisos.como_ator(con, x["id"]) if x else None
    if not dela:
        raise NaoEncontrado("Não há mais ninguém nesse escritório.")
    return replace(dela, via="extensao", agente="Rede")


def _entregar(banco: str, pessoa: str, resumo: str, de: str, marca: str, casa: bool) -> None:
    """Entra no que chegou do outro escritório, à espera de destino. Não entregou, quem mandou
    fica sabendo na hora (R-431)."""
    nao_foi = Conflito(
        "A mensagem não chegou: o escritório está fora do ar.",
        "Nada foi enviado. Use o contato que está no perfil, ou tente mais tarde.",
        regra="R-431",
    )
    if not _no_ar(banco):
        raise nao_foi
    try:
        with db.transacao(Path(banco), sem_teto=True) as con:
            quem = _quem_recebe(con, pessoa)
            campos = {"resumo": resumo, "de": de[:300]}
            if marca:
                campos["id_externo"] = f"{DA_REDE}{marca}"
            nota = caderno.registrar_em(con, quem, "chegada", campos, origem=f"Rede: {de}"[:300])
            for p in pessoas.listar(con):
                if p["id"] == quem.pessoa_id or (casa and p["papel"] in RECEBEM):
                    avisos.avisar(con, quem, p["id"], "rede", nota["id"])
    except (sqlite3.Error, OSError, ErroPrumo) as erro:
        raise nao_foi from erro


def _mandar(
    central: Path, linha: dict[str, Any], resumo: str, de: str, pessoa: str, casa: bool = False
) -> None:
    """O rastro primeiro, para a resposta saber voltar; se a entrega falha, ele sai."""
    linha = {"perfil": None, "responde": None, **linha, "id": novo_id("rec"), "em": agora()}
    with _central(central, escrever=True) as con:
        con.execute(
            "INSERT INTO recado (id, perfil, de_banco, de_pessoa, para_banco, responde, em) "
            "VALUES (:id, :perfil, :de_banco, :de_pessoa, :para_banco, :responde, :em)",
            linha,
        )
    try:
        _entregar(linha["para_banco"], pessoa, resumo, de, linha["id"], casa)
    except ErroPrumo:
        with _central(central, escrever=True) as con:
            con.execute("DELETE FROM recado WHERE id = ?", (linha["id"],))
        raise


def _um_perfil(con: sqlite3.Connection, onde: str, valor: str) -> sqlite3.Row:
    x = con.execute(
        f"SELECT * FROM perfil WHERE {onde} = ? AND vale_desde > ?", (valor, _desde(VALE))
    ).fetchone()
    if not x or not _vivo(x):
        raise NaoEncontrado("Este perfil não está mais no ar.", "Procure de novo na rede.")
    return x


def _recado_de(con: sqlite3.Connection, banco: str, chegada: dict[str, Any]) -> sqlite3.Row:
    marca = str(chegada.get("id_externo") or "").removeprefix(DA_REDE)
    x = con.execute(
        "SELECT * FROM recado WHERE para_banco = ? AND id = ?", (banco, marca)
    ).fetchone()
    if not x:
        raise Invalido(
            "Isto não chegou pela rede.", "Responda por onde veio: e-mail, WhatsApp ou telefone."
        )
    return x


def mensagem(
    banco: Path,
    ator: Ator,
    campos: dict[str, Any] | None = None,
    corpo_md: str = "",
    *,
    central: Path | None,
    escritorio: str,
) -> dict[str, Any]:
    """Escreve a quem tem perfil, ou responde a quem escreveu. Só sai com o ok da pessoa."""
    c = dict(campos or {})
    if outros := c.keys() - {"para", "resposta_a", "texto", "confirmar", "bloquear", "contato"}:
        raise Invalido(
            f"A mensagem não tem {', '.join(sorted(outros))}.",
            "Campos: para (id do perfil) ou resposta_a (id do que chegou), texto, confirmar.",
        )
    if ator.papel not in FALAM:
        raise SemPermissao("Escrever a outro escritório é com a equipe.", regra="R-430")
    if c.get("bloquear"):
        return _bloquear(banco, ator, str(c["bloquear"]), central)
    if not c.get("para") and not c.get("resposta_a"):
        raise Invalido(
            "Para quem é a mensagem?",
            "Pela rede vai só a quem tem perfil: `buscar` tipo perfil dá o `para`; a quem "
            'escreveu, `resposta_a`. Ex.: `campos` {"para": "perf_…", "texto": "…"}. O que '
            "chegou por WhatsApp ou e-mail é tipo chegada.",
        )
    texto, meu, linha = _texto(c.get("texto") or corpo_md), _de(banco), {}
    with db.leitura(banco) as con:
        _conferir(con, ator, texto, "A mensagem sai do escritório.")
        oab = con.execute("SELECT oab FROM pessoa WHERE id = ?", (ator.pessoa_id,)).fetchone()[0]
        original = (
            json.loads(nota_visivel(con, ator, str(c["resposta_a"]))["campos_json"])
            if c.get("resposta_a")
            else {}
        )
    de = f"{ator.nome}{f', OAB {oab}' if oab else ''}, {escritorio}, pela rede"
    with _central(central) as con:
        if original:
            veio = _recado_de(con, meu, original)
            if not veio["de_banco"]:
                raise Invalido(
                    "Quem escreveu não tem conta aqui.",
                    "Responda pelo contato que está no fim da mensagem.",
                )
            destino, pessoa, casa = veio["de_banco"], veio["de_pessoa"], False
            linha, para = {"responde": veio["id"]}, original["de"].split(",")[0]
        else:
            alvo = _um_perfil(con, "id", str(c["para"]))
            if bool(alvo["laboratorio"]) != bool(laboratorio.equipe(banco)):
                raise NaoEncontrado("Este perfil não está mais no ar.", "Procure de novo na rede.")
            destino, pessoa, casa = alvo["banco"], alvo["pessoa"], alvo["dono"] == CASA
            linha, para = {"perfil": alvo["id"]}, json.loads(alvo["dados"])["nome"]
            if destino == meu:
                raise Invalido(
                    f"{para} é do seu escritório.", "Entre colegas, use `registrar` tipo pedido."
                )
        _ha_vez(con, meu, ator.pessoa_id, destino, linha.get("perfil"))
    if contato := " ".join(str(c.get("contato") or "").split())[:200]:
        texto_todo = f"{texto}\n\nContato: {contato}"
    else:
        texto_todo = texto
    pronto = {"para": para, "texto": texto_todo, "de": de}
    if not c.get("confirmar"):
        return {**pronto, "estado": "rascunho"}
    exigir_decisao(ator)
    if original:
        antes = " ".join(original["resumo"].split())
        antes = antes if len(antes) <= 160 else antes[:160].rsplit(" ", 1)[0] + "…"
        texto_todo = f"{texto_todo}\n\nEm resposta a: “{antes}”"
    linha |= {"de_banco": meu, "de_pessoa": ator.pessoa_id, "para_banco": destino}
    _mandar(central, linha, texto_todo, de, pessoa, casa)
    return {**pronto, "estado": "enviada", "resposta": bool(original)}


def _ha_vez(
    con: sqlite3.Connection, banco: str, pessoa: str, destino: str, perfil_id: str | None
) -> None:
    """Uma IA em laço, ou alguém insistente, para aqui (R-432)."""
    if con.execute(
        "SELECT 1 FROM bloqueio WHERE banco = ? AND de_banco = ? AND de_pessoa = ?",
        (destino, banco, pessoa),
    ).fetchone():
        raise Conflito("Este escritório preferiu não receber mais mensagens suas.", regra="R-432")
    dia = _desde(timedelta(days=1))
    n = con.execute(
        "SELECT count(*) FROM recado WHERE de_banco = ? AND de_pessoa = ? AND em > ?",
        (banco, pessoa, dia),
    ).fetchone()[0]
    if n >= POR_DIA:
        raise Conflito(f"São {POR_DIA} mensagens por dia.", "Continue amanhã.", regra="R-432")
    if not perfil_id:
        return
    ultima = con.execute(
        "SELECT coalesce(max(em), '') FROM recado WHERE de_banco = ? AND para_banco = ? "
        "AND de_pessoa != ''",
        (destino, banco),
    ).fetchone()[0]
    n = con.execute(
        "SELECT count(*) FROM recado WHERE de_banco = ? AND de_pessoa = ? AND perfil = ? "
        "AND em > ? AND em > ?",
        (banco, pessoa, perfil_id, ultima, _desde(timedelta(days=30))),
    ).fetchone()[0]
    if n >= SEM_RESPOSTA:
        raise Conflito(
            f"Já foram {SEM_RESPOSTA} mensagens sem resposta.",
            "Use o contato do perfil, ou procure outra pessoa.",
            regra="R-432",
        )


def o_que_chegou(nota: sqlite3.Row) -> dict[str, Any]:
    """A mensagem que a tela mostra acima da resposta."""
    c = json.loads(nota["campos_json"])
    if not str(c.get("id_externo") or "").startswith(DA_REDE):
        raise Invalido("Isto não chegou pela rede.", "Responda por onde veio.")
    return {"id": nota["id"], **c, "sem_conta": SEM_CONTA in c["de"]}


def _bloquear(banco: Path, ator: Ator, nota_id: str, central: Path | None) -> dict[str, Any]:
    exigir_decisao(ator)
    with db.leitura(banco) as con:
        chegada = json.loads(nota_visivel(con, ator, nota_id)["campos_json"])
    with _central(central, escrever=True) as con:
        x = _recado_de(con, _de(banco), chegada)
        if not x["de_banco"]:
            raise Invalido(
                "Veio pelo link público, sem conta.",
                "Para parar, troque o link do perfil: `registrar` perfil com trocar_link.",
            )
        con.execute(
            "INSERT OR IGNORE INTO bloqueio VALUES (?, ?, ?)",
            (_de(banco), x["de_banco"], x["de_pessoa"]),
        )
    return {"estado": "bloqueada", "de": chegada["de"].split(",")[0]}


# ---------------------------------------------------------------- pelo link, sem conta


def pelo_link(central: Path | None, codigo: str, url: str = "") -> dict[str, Any]:
    with _central(central) as con:
        return _mostrar(con, _um_perfil(con, "codigo", codigo), url)


def mensagem_de_fora(
    central: Path | None, codigo: str, nome: str, contato: str, texto: str
) -> dict[str, str]:
    """Quem recebeu o link escreve sem ter conta. O nome é o que a pessoa disse, e assim vai."""
    nome, contato, texto = " ".join(nome.split()), " ".join(contato.split()), _texto(texto)
    if len(nome) < 3 or len(contato) < 5:
        raise Invalido("Faltam o seu nome e um contato para a resposta.")
    if not _NOME.fullmatch(nome):  # aparece na caixa de quem recebe, onde a IA lê
        raise Invalido("Escreva só o seu nome.", "Até 80 letras, sem símbolos.")
    if _LINK.search(f"{nome} {texto}"):
        raise Invalido("Sem conta, a mensagem não leva endereço de site.", "Escreva sem ele.")
    if achado := _PROCESSO.search(texto) or _CPF.search(texto):
        raise Invalido(
            f"Não mande dado de cliente por aqui: “{achado.group()}”.",
            "Diga o serviço, a cidade e a data.",
            regra="R-430",
        )
    with _central(central) as con:
        x = _um_perfil(con, "codigo", codigo)
        n = con.execute(
            "SELECT count(*) FROM recado WHERE perfil = ? AND de_banco = '' AND em > ?",
            (x["id"], _desde(timedelta(days=1))),
        ).fetchone()[0]
    d = json.loads(x["dados"])
    if n >= DE_FORA_POR_DIA:
        raise Conflito(
            "Este perfil já recebeu muitas mensagens hoje.",
            f"Use o contato direto: {d['contato']}.",
            regra="R-432",
        )
    linha = {"perfil": x["id"], "de_banco": "", "de_pessoa": "", "para_banco": x["banco"]}
    resumo = f"{texto}\n\nContato: {contato[:200]}"
    de = f"{nome}, {SEM_CONTA}: nome não conferido"
    _mandar(central, linha, resumo, de, x["pessoa"], x["dono"] == CASA)
    return {"mensagem": f"Enviada a {d['nome']}. A resposta vem pelo contato que você deixou."}


# ---------------------------------------------------------------- todo dia


class Robo:
    """Pergunta se o perfil ainda vale e tira o rastro antigo (R-433)."""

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
        con.execute("DELETE FROM recado WHERE em < ?", (_desde(GUARDAR),))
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
            "rede continua valendo”, ou abra Rede de advogados. Se não, não precisa fazer nada."
        )
        try:
            _entregar(x["banco"], x["pessoa"], texto, "Prumo, sobre a rede", "", False)
        except ErroPrumo:
            continue  # fora do ar agora: amanhã tenta de novo
        with _central(central, escrever=True) as con:
            con.execute("UPDATE perfil SET lembrado_em = ? WHERE id = ?", (agora(), x["id"]))
        feitos += 1
    return feitos


def medir(central: Path) -> dict[str, int]:
    """Para quem hospeda saber se a rede serve: números, sem nome nem texto."""
    with _central(central) as con:
        um = lambda sql, *p: con.execute(sql, p).fetchone()[0]  # noqa: E731
        mes = _desde(timedelta(days=30))
        return {
            "perfis": um("SELECT count(*) FROM perfil WHERE vale_desde > ?", _desde(VALE)),
            "mensagens": um("SELECT count(*) FROM recado WHERE perfil IS NOT NULL AND em > ?", mes),
            "respondidas": um(
                "SELECT count(DISTINCT r.id) FROM recado r JOIN recado v ON v.responde = r.id "
                "WHERE r.perfil IS NOT NULL AND r.em > ?",
                mes,
            ),
        }


def frase(central: Path) -> str:
    n = medir(central)
    return (
        f"Rede de advogados: {n['perfis']} perfil(is) no ar; em 30 dias, {n['mensagens']} "
        f"mensagem(ns), {n['respondidas']} com resposta."
    )
