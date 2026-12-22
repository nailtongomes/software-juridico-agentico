"""O que um script trouxe entra pelas regras do Pauta, nunca direto no caderno (R-154).

Cada linha da saída é um JSON. O servidor reconhece o que é e manda para o lugar certo:
publicação vai para a caixa "Chegou"; dado do DataJud completa o processo; correção e junção
esperam o ok da pessoa; tabela vira importação. O que ele não reconhece volta dito, não some.
"""

import csv
import io
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from pauta import arrumacao, colunas, db, diario, documentos, importacao, scripts
from pauta.acesso import Ator, clausula_visivel, exigir_escrita
from pauta.erros import ErroPauta, Invalido
from pauta.pessoas import normalizar

MAX_LINHAS = 20_000
MAX_PUBLICACOES = 300  # novas, por entrega: acima disso a busca está ampla demais
MAX_AVISOS = 20
ENCERRADOS = (22, 246)  # baixa definitiva e arquivamento definitivo, na tabela do CNJ
SEM_VALOR = {"", "invalido", "outros", "nao informado", "sem classe"}

FORMATO = """\
Uma linha de JSON para cada coisa, na saída do script:
- {"tipo": "mudar", "id": "...", "campos": {...}}: corrige um cadastro (espera o ok)
- {"tipo": "juntar", "fica": "id", "sai": "id"}: dois cadastros do mesmo (espera o ok)
- {"tipo": "tabela", "assunto": "clientes|processos|prazos|tarefas|compromissos", "linhas": \
[{"coluna": "valor"}]}: vira importação, para um sócio conferir
- {"tipo": "aviso", "texto": "..."}: o que a pessoa precisa saber; serve para relatório
- {"tipo": "falha", "motivo": "..."}: não deu certo; fica anotado para a próxima versão
- capturas do DJEN e do DataJud, como os recomendados já escrevem"""


def receber(banco: Path, ator: Ator, nome: str, versao: int, bruto: bytes) -> dict[str, Any]:
    scripts.exigir_liberado(banco, ator)
    nome = (nome or "").strip().removesuffix(".py")[:40]
    if not nome:
        raise Invalido("Diga qual script trouxe isto.", "No endereço: ?script=nome&versao=1.")
    try:
        linhas, estranhas = _linhas(_texto(bruto))
        r = _repartir(banco, ator, nome, linhas, estranhas)
    except ErroPauta as erro:
        scripts.registrar_uso(banco, ator, nome, versao, "", erro.mensagem)
        raise
    r["mensagem"] = " ".join(r["partes"]) or "O script rodou e não trouxe nada novo."
    scripts.registrar_uso(banco, ator, nome, versao, r["mensagem"], " ".join(r["falhas"]) or None)
    return r


def _texto(bruto: bytes) -> str:
    """O Windows grava a saída em UTF-16 ou na codificação antiga; os dois valem."""
    if bruto.startswith((b"\xff\xfe", b"\xfe\xff")):
        return bruto.decode("utf-16", errors="replace")
    try:
        return bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        return bruto.decode("cp1252", errors="replace")


def _linhas(texto: str) -> tuple[list[dict[str, Any]], int]:
    try:
        tudo = json.loads(texto)
        itens = tudo if isinstance(tudo, list) else [tudo]
    except ValueError:
        itens = []
        for linha in filter(str.strip, texto.splitlines()):
            try:
                itens.append(json.loads(linha))
            except ValueError:
                itens.append(None)
    except RecursionError:
        raise Invalido("Não entendi o que o script escreveu.", FORMATO) from None
    if len(itens) > MAX_LINHAS:
        raise Invalido(f"São mais de {MAX_LINHAS} linhas.", "Divida a entrega.")
    boas = [x for x in itens if isinstance(x, dict)]
    if itens and not boas:
        raise Invalido("Não entendi o que o script escreveu.", FORMATO)
    return boas, len(itens) - len(boas)


def _tipo(x: dict[str, Any]) -> str:
    if x.get("fonte") in ("djen", "datajud"):
        return x["fonte"]
    return str(x.get("tipo") or "")


def _repartir(
    banco: Path, ator: Ator, nome: str, linhas: list[dict[str, Any]], estranhas: int
) -> dict[str, Any]:
    grupos: dict[str, list[dict[str, Any]]] = {}
    for x in linhas:
        grupos.setdefault(_tipo(x), []).append(x)
    r: dict[str, Any] = {"partes": [], "falhas": [], "avisos": [], "arrumacao": None}

    def tentar(f: Callable[..., None], *args: Any) -> None:
        """Uma parte recusada não leva as outras; a recusa é dita."""
        try:
            f(banco, ator, *args, r)
        except ErroPauta as erro:
            r["falhas"].append(erro.como_texto())

    if x := grupos.pop("djen", None):
        tentar(_publicacoes, nome, x)
    if x := grupos.pop("datajud", None):
        tentar(_processos, nome, x)
    juntar, mudar = grupos.pop("juntar", []), grupos.pop("mudar", [])
    if juntar or mudar:
        tentar(_propor, nome, juntar, mudar)
    for x in grupos.pop("tabela", []):
        tentar(_tabela, nome, x)
    avisos = [str(x.get("texto") or "")[:500] for x in grupos.pop("aviso", [])]
    r["avisos"] += [a for a in avisos if a][:MAX_AVISOS]
    r["falhas"] += [str(x.get("motivo") or "falhou")[:500] for x in grupos.pop("falha", [])]
    if n := estranhas + sum(map(len, grupos.values())):
        r["falhas"].append(f"{n} {'linha' if n == 1 else 'linhas'} num formato que não conheço.")
    return r


# ---------------------------------------------------------------- publicações


def _lista(d: Any, campo: str) -> list[Any]:
    valor = d.get(campo) if isinstance(d, dict) else None
    return valor if isinstance(valor, list) else []


def _publicacoes(
    banco: Path, ator: Ator, nome: str, capturas: list[dict[str, Any]], r: dict[str, Any]
) -> None:
    """Vão para a caixa, à espera de destino. Não contam como leitura do diário: quem garante que
    nada ficou sem ler é a busca por OAB (R-127), não uma busca avulsa."""
    exigir_escrita(ator, "publicacao")
    itens = [i for c in capturas for i in _lista(c.get("conteudo"), "items") if isinstance(i, dict)]
    comeco = diario.comeco(None).isoformat()
    recentes = {
        str(i.get("id")): i
        for i in itens
        if str(i.get("data_disponibilizacao") or "9999")[:10] >= comeco
    }
    with db.leitura(banco) as con:
        ja = {x["codigo"] for x in con.execute("SELECT codigo FROM publicacao_externa")}
        quem = diario.quem_registra(con)
    # código próprio: se o script errou data ou texto, a leitura oficial ainda traz a verdadeira
    novas = [
        {**i, "id": f"script:{codigo}"}
        for codigo, i in recentes.items()
        if not {codigo, f"script:{codigo}"} & ja
    ]
    if len(novas) > MAX_PUBLICACOES:
        raise Invalido(
            f"São {len(novas)} publicações novas para a caixa: a busca está ampla demais.",
            f"Aperte o termo, o tribunal ou as datas. O limite é {MAX_PUBLICACOES}.",
            regra="R-154",
        )
    conta: dict[str, Any] = {"novas": 0, "repetidas": 0}
    try:
        diario.guardar(banco, quem, [(i, f"script {nome}") for i in novas], conta)
    except diario.Falhou as erro:
        r["falhas"].append(f"{erro}.")
    n = conta["novas"]
    r["partes"].append(
        f"{n} publicação nova em “Chegou”." if n == 1 else f"{n} publicações novas em “Chegou”."
    )
    if antigas := len(itens) - sum(
        str(i.get("data_disponibilizacao") or "9999")[:10] >= comeco for i in itens
    ):
        dia = date.fromisoformat(comeco)
        r["partes"].append(
            f"{antigas} de antes de {dia:%d/%m} ficaram fora: publicação antiga não vira pendência."
        )


# ---------------------------------------------------------------- processos, pelo DataJud


def _processos(
    banco: Path, ator: Ator, nome: str, capturas: list[dict[str, Any]], r: dict[str, Any]
) -> None:
    exigir_escrita(ator, "processo")
    clausula, p = clausula_visivel(ator)
    with db.leitura(banco) as con:
        aqui: dict[str, list[Any]] = {}
        for x in con.execute(
            "SELECT n.id, n.titulo, json_extract(n.campos_json, '$.numero') AS numero, "
            "json_extract(n.campos_json, '$.situacao') AS situacao FROM nota n "
            f"WHERE n.tipo = 'processo' AND {clausula}",
            p,
        ):
            aqui.setdefault(colunas.digitos(x["numero"]), []).append(x)
    itens, fora, encerrados = [], 0, []
    for c in capturas:
        lido = _do_datajud(c)
        notas = aqui.get(colunas.digitos(str(c.get("entidade") or "")), [])
        if not lido or not notas:
            fora += 1
            continue
        campos, encerrou = lido
        for x in notas:
            itens.append({"id": x["id"], "campos": campos})
            if encerrou and x["situacao"] == "ativo":
                encerrados.append(x["titulo"])
    feito = arrumacao.completar(banco, ator, itens, "datajud", nome)
    r["arrumacao"] = feito["id"]
    n = len(feito["mudar"])
    r["partes"].append(
        f"{n} {'processo atualizado' if n == 1 else 'processos atualizados'} pelo DataJud."
    )
    if fora:
        r["partes"].append(f"{fora} sem processo correspondente aqui.")
    r["avisos"] += [f"{x['titulo']}: {x['motivo']}" for x in feito["fora"][:MAX_AVISOS]]
    r["avisos"] += [
        f"{x['titulo']}: {x['campo']} aqui é “{x['aqui']}” e no DataJud, “{x['la']}”. Não mudei."
        for x in feito["diferencas"][:MAX_AVISOS]
    ]
    r["avisos"] += [
        f"{t}: consta baixa ou arquivamento definitivo no CNJ, e aqui segue ativo."
        for t in encerrados[:MAX_AVISOS]
    ]


def _do_datajud(captura: dict[str, Any]) -> tuple[dict[str, Any], bool] | None:
    """Os campos do processo, da instância com o andamento mais recente. None: não veio nada."""
    try:
        fontes = [h["_source"] for h in captura["conteudo"]["hits"]]
        fonte = max(fontes, key=lambda f: _ultimo(f).get("dataHora", ""))
        ultimo = _ultimo(fonte)
        campos = {
            "classe": _nome(fonte.get("classe")),
            "orgao": _nome(fonte.get("orgaoJulgador")),
            "sistema": _nome(fonte.get("sistema")),
            "assunto": "; ".join(_assuntos(fonte.get("assuntos"))[:3]),
            "ajuizado_em": _dia(min(str(f.get("dataAjuizamento") or "9") for f in fontes)),
            "andamento": _andamento(ultimo),
            "andamento_em": _dia(ultimo.get("dataHora")),
        }
        campos = {k: v for k, v in campos.items() if v and normalizar(v) not in SEM_VALOR}
        return (campos, ultimo.get("codigo") in ENCERRADOS) if campos else None
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def _ultimo(fonte: dict[str, Any]) -> dict[str, Any]:
    return max(fonte.get("movimentos") or [{}], key=lambda m: str(m.get("dataHora") or ""))


def _nome(x: Any) -> str:
    return " ".join(str(x.get("nome") or "").split())[:200] if isinstance(x, dict) else ""


def _assuntos(x: Any) -> list[str]:
    """O DataJud às vezes manda lista dentro de lista."""
    if isinstance(x, list):
        return list(dict.fromkeys(n for y in x for n in _assuntos(y)))
    return [n] if (n := _nome(x)) else []


def _andamento(m: dict[str, Any]) -> str:
    partes = [_nome(c) for c in m.get("complementosTabelados") or []]
    detalhe = ", ".join(filter(None, partes))
    return f"{_nome(m)} ({detalhe})" if detalhe else _nome(m)


def _dia(texto: Any) -> str:
    """'20261123152943' ou '2026-11-23T15:29:43.000Z' → '2026-11-23'."""
    d = colunas.digitos(str(texto or ""))[:8]
    try:
        return date(int(d[:4]), int(d[4:6]), int(d[6:8])).isoformat()
    except ValueError:
        return ""


# ---------------------------------------------------------------- correções e tabelas


def _propor(
    banco: Path,
    ator: Ator,
    nome: str,
    juntar: list[dict[str, Any]],
    mudar: list[dict[str, Any]],
    r: dict[str, Any],
) -> None:
    d = arrumacao.propor(
        banco,
        ator,
        juntar=[[x.get("fica"), x.get("sai")] for x in juntar],
        mudar=mudar,
        origem=nome,
    )
    r["proposta"] = d["id"]
    r["partes"].append(f"Espera o seu ok: {d['resumo']}.")


def _tabela(banco: Path, ator: Ator, nome: str, x: dict[str, Any], r: dict[str, Any]) -> None:
    linhas = x.get("linhas")
    if not isinstance(linhas, list) or not linhas or not all(isinstance(y, dict) for y in linhas):
        raise Invalido("A tabela veio sem `linhas`.")
    cabecalho = list(dict.fromkeys(str(c) for y in linhas for c in y))
    saida = io.StringIO()
    folha = csv.writer(saida, delimiter=";")
    folha.writerow(cabecalho)
    folha.writerows([["" if y.get(c) is None else str(y[c]) for c in cabecalho] for y in linhas])
    d = importacao.trazer(
        banco,
        ator,
        f"script {nome}",
        documentos.Arquivo(f"{nome}.csv", io.BytesIO(saida.getvalue().encode())),
        x.get("assunto") or None,
    )
    r["importacao"] = d["id"]
    r["partes"].append(f"{len(linhas)} linhas em `importar` ({d['id']}), à espera da conferência.")
