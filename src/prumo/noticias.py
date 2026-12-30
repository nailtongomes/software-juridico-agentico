"""Notícias ao cliente: a IA rascunha, um advogado aprova, o cliente lê na página dele.

O ritmo (quinzenal, mensal) mora no cadastro do cliente. O que venceu, o que espera o ok e o que
foi aprovado e ninguém mandou aparecem para quem cuida do cliente: notícia parada não some
(R-171 a R-174).
"""

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

from prumo import agenda, caderno, cobrancas, db, documentos, organizacao, pessoas, views
from prumo.acesso import Ator, clausula_visivel, exigir_decisao
from prumo.avisos import avisar
from prumo.caderno import achar, nota_visivel
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.relogio import hoje

RITMO = {"quinzenal": 15, "mensal": 30}
APROVAM = ("socio", "advogado")
TOLERANCIA = 7  # dias de atraso até o sócio ser avisado
NA_PAGINA = 24  # notícias que a página do cliente mostra


def _ler(con: sqlite3.Connection, ator: Ator, onde: str, **p: Any) -> list[dict[str, Any]]:
    clausula, params = clausula_visivel(ator)
    return [
        {**dict(x), "campos": json.loads(x["campos_json"])}
        for x in con.execute(
            "SELECT n.id, n.titulo, n.dono_id, n.versao, n.caso_id, n.campos_json, "
            "c.titulo AS caso, json_extract(c.campos_json, '$.responsavel') AS do_caso "
            "FROM nota n LEFT JOIN nota c ON c.id = n.caso_id "
            f"WHERE {clausula} AND {onde} ORDER BY n.rowid",
            {**params, **p},
        )
    ]


def _campo(nome: str) -> str:
    return f"json_extract(n.campos_json, '$.{nome}')"


# ---------------------------------------------------------------- aprovar


def decidir(
    con: sqlite3.Connection,
    ator: Ator,
    linha: sqlite3.Row,
    campos: dict[str, Any],
    certo: bool,
    motivo: str = "",
    lido: dict[str, str] | None = None,
) -> dict[str, Any]:
    """O ok (ou não) de um advogado. `lido`: o texto que estava na tela, já com os ajustes dele."""
    if ator.papel not in APROVAM:
        raise SemPermissao(
            "Só um advogado ou um sócio aprova o que vai ao cliente.",
            "Deixe o rascunho: ele aparece para quem cuida do cliente.",
            regra="R-171",
        )
    exigir_decisao(ator)
    situacao = campos["situacao"]
    if certo and situacao == "aprovada":  # pediu de novo: a pessoa quer o link
        return {"id": linha["id"], "situacao": situacao, "mensagem": "Já estava aprovada."}
    if situacao == "retirada" or (not certo and situacao == "devolvida"):
        raise Conflito(f"Esta notícia já foi {situacao}.", "Se precisar, registre outra.")
    if certo:
        mudar: dict[str, Any] = {
            **{k: v.strip() or None for k, v in (lido or {}).items()},
            "situacao": "aprovada",
            "motivo": None,
            "aprovada_por": ator.pessoa_id,
            "aprovada_em": hoje().isoformat(),
        }
        if "texto" in mudar and not mudar["texto"]:
            raise Invalido("A notícia ficou sem texto.")
        acao = "aprovou"
    else:
        # o que o cliente já podia ler sai da página; o que era rascunho volta para quem escreveu
        nova = "retirada" if situacao == "aprovada" else "devolvida"
        mudar = {"situacao": nova, "motivo": motivo}
        acao = "retirou" if nova == "retirada" else "devolveu"
    caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        mudar,
        liberar=("situacao", "motivo", "aprovada_por", "aprovada_em"),
        acao=acao,
    )
    if linha["dono_id"] != ator.pessoa_id:
        avisar(con, ator, linha["dono_id"], "aprovada" if certo else "devolvida", linha["id"])
    frase = {
        "aprovou": "Aprovada. Falta mandar o link ao cliente.",
        "retirou": "Retirada: não aparece mais na página do cliente.",
        "devolveu": "Devolvida para corrigir.",
    }[acao]
    return {"id": linha["id"], "situacao": mudar["situacao"], "mensagem": frase}


def aprovar(
    banco: Path, ator: Ator, noticia_id: str, texto: str, falta: str, url_publica: str
) -> dict[str, Any]:
    """Pela tela: aprova exatamente o texto que a pessoa tinha na frente."""
    with db.transacao(banco) as con:
        linha, campos = _uma(con, ator, noticia_id)
        lido = {"texto": texto, "falta": falta}
        r = decidir(con, ator, linha, campos, True, lido=lido)
    return {**r, **recado(banco, ator, noticia_id, url_publica)}


def _uma(con: sqlite3.Connection, ator: Ator, i: str) -> tuple[sqlite3.Row, dict[str, Any]]:
    linha = nota_visivel(con, ator, i)
    if linha["tipo"] != "noticia":
        raise Invalido("Isto não é uma notícia.")
    return linha, json.loads(linha["campos_json"])


NAO_FOI = "Nada foi enviado. Entregue o texto à pessoa: quem manda é ela."


def recado(banco: Path, ator: Ator, nota_id: str, url_publica: str) -> dict[str, str]:
    """O texto pronto para o WhatsApp, com um link novo da página do cliente."""
    with db.leitura(banco) as con:
        nota = achar(con, ator, nota_id, ("cliente", "caso"))
        if nota["tipo"] in ("noticia", "caso"):
            nota = nota_visivel(con, ator, json.loads(nota["campos_json"])["cliente"])
        elif nota["tipo"] != "cliente":
            raise Invalido("Este link é de um cliente.", "Mande o nome ou o id dele.")
    url = views.gerar(banco, ator, "cliente", {"cliente": nota["id"]}, url_publica=url_publica)
    c = json.loads(nota["campos_json"])
    quem = nota["titulo"] if c.get("tipo_pessoa") == "juridica" else nota["titulo"].split()[0]
    texto = (
        f"Olá, {quem}! Temos notícias para você. Leia aqui: {url['url']}\n"
        "Este link é só seu. Por ele você também manda documentos e tira dúvidas."
    )
    return {
        "aviso": NAO_FOI,
        "link": url["url"],
        "recado": texto,
        "whatsapp": f"https://wa.me/{pessoas.whatsapp(c.get('telefone'))}?text={quote(texto)}",
    }


def link_do_cliente(banco: Path, ator: Ator, cliente: str, url_publica: str) -> dict[str, str]:
    """Outro link da mesma página: o anterior se perdeu ou quem manda é a secretaria."""
    if not cliente.strip():
        raise Invalido("De qual cliente?", "Mande em `id` o nome ou o id dele.")
    return recado(banco, ator, cliente, url_publica)


def mandei(banco: Path, ator: Ator, noticia_id: str) -> dict[str, Any]:
    exigir_decisao(ator)
    with db.transacao(banco) as con:
        linha, _ = _uma(con, ator, noticia_id)
        caderno.aplicar_mudanca(
            con, ator, linha, {"enviada_em": hoje().isoformat()}, acao="mandou ao cliente"
        )
    return {"id": noticia_id, "mensagem": "Anotado: mandada hoje."}


# ---------------------------------------------------------------- o que está parado


def _quem_aprova(con: sqlite3.Connection) -> set[str]:
    marcas = ", ".join("?" * len(APROVAM))
    return {
        x["id"]
        for x in con.execute(
            f"SELECT id FROM pessoa WHERE ativo = 1 AND papel IN ({marcas})", APROVAM
        )
    }


@db.uma_vez
def situacao(con: sqlite3.Connection, ator: Ator) -> dict[str, Any]:
    """Rascunhos à espera do ok, aprovadas por mandar e clientes com a notícia vencida.

    `quem` é o advogado que cuida; vazio, cabe a qualquer sócio. `meu` diz se espera por `ator`.
    """
    vazio = {"rascunhos": [], "mandar": [], "escrever": [], "sem_ritmo": 0, "em_dia": 0, "total": 0}
    if ator.papel in ("agente", "estagiario"):
        return vazio
    clientes = {x["id"]: x for x in _ler(con, ator, "n.tipo = 'cliente'")}
    todas = _ler(con, ator, f"n.tipo = 'noticia' AND {_campo('situacao')} != 'retirada'")
    casos: dict[str, list[dict[str, Any]]] = {}
    for x in _ler(con, ator, "n.tipo = 'caso'"):
        casos.setdefault(x["campos"]["cliente"], []).append(x)
    aprovam, nomes = _quem_aprova(con), pessoas.nomes(con)

    def ativos(cli: str) -> list[dict[str, Any]]:
        return [c for c in casos.get(cli, []) if c["campos"].get("situacao", "ativo") == "ativo"]

    def dono(cli: str, do_caso: str | None = None) -> str | None:
        candidatos = [do_caso, clientes[cli]["campos"].get("responsavel")]
        candidatos += [c["campos"].get("responsavel") for c in ativos(cli)]
        return next((p for p in candidatos if p in aprovam), None)

    def base(cli: str, quem: str | None) -> dict[str, Any]:
        meu = quem == ator.pessoa_id or (quem is None and ator.papel == "socio")
        return {
            "cliente": clientes[cli]["titulo"],
            "cliente_id": cli,
            "quem": nomes.get(quem, "") if quem else "",
            "meu": meu,
        }

    r: dict[str, Any] = {**vazio, "rascunhos": [], "mandar": [], "escrever": []}
    ultima: dict[str, str] = {}
    andando: set[str] = set()
    devolvidas: dict[str, dict[str, Any]] = {}
    for n in todas:
        c = n["campos"]
        cli = c.get("cliente")
        if cli not in clientes:
            continue
        if c.get("enviada_em"):
            ultima[cli] = max(ultima.get(cli, ""), c["enviada_em"])
            continue
        if c["situacao"] == "devolvida":  # ainda falta escrever
            devolvidas[cli] = {"rascunho": n["id"], "motivo": c.get("motivo", "")}
            continue
        andando.add(cli)
        item = {
            **base(cli, dono(cli, n["do_caso"])),
            "id": n["id"],
            "caso": n["caso"],
            "texto": c["texto"],
            "falta": c.get("falta", ""),
            "de": nomes.get(n["dono_id"], ""),
        }
        if c["situacao"] == "aprovada":
            # quem manda ao cliente costuma ser a secretaria
            item["meu"] = item["meu"] or ator.papel == "secretaria"
            r["mandar"].append(item)
        else:
            r["rascunhos"].append(item)
    dia = hoje()
    for cli, x in clientes.items():
        ritmo = x["campos"].get("noticias")
        if casos.get(cli) and not ativos(cli):  # só tem caso encerrado ou suspenso
            continue
        if not ritmo:
            conta = ator.papel in ("socio", "controladoria") or dono(cli) == ator.pessoa_id
            r["sem_ritmo"] += conta and bool(ativos(cli))
            continue
        if ritmo not in RITMO:
            continue
        r["total"] += 1
        quando = ultima.get(cli)
        vence = date.fromisoformat(quando) + timedelta(days=RITMO[ritmo]) if quando else None
        if vence and vence > dia:
            r["em_dia"] += 1
            continue
        r["escrever"].append(
            {
                **base(cli, dono(cli)),
                "ritmo": ritmo,
                "desde": f"última em {_data(quando)}" if quando else "ainda não recebeu nenhuma",
                "atraso": (dia - vence).days if vence else None,
                "andando": cli in andando,
                **devolvidas.get(cli, {}),
            }
        )
    return r


def _data(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}"


def do_ator(con: sqlite3.Connection, ator: Ator) -> dict[str, list[dict[str, Any]]]:
    """Só o que espera por esta pessoa: vai na caixa de entrada."""
    s = situacao(con, ator)
    return {
        "rascunhos": [x for x in s["rascunhos"] if x["meu"]],
        "mandar": [x for x in s["mandar"] if x["meu"]],
        "escrever": [x for x in s["escrever"] if x["meu"] and not x["andando"]],
    }


def alertas(con: sqlite3.Connection, ator: Ator, todas: bool = False) -> list[str]:
    """Para o sócio: clientes de outros advogados sem notícia há tempo demais."""
    velhas = [
        x
        for x in situacao(con, ator)["escrever"]
        if (todas or not x["meu"]) and (x["atraso"] is None or x["atraso"] >= TOLERANCIA)
    ]
    if not velhas:
        return []
    nomes = "; ".join(
        f"{x['cliente']} ({x['quem'].split()[0] + ', ' if x['quem'] else ''}{x['desde']})"
        for x in velhas[:5]
    )
    mais = f" e mais {len(velhas) - 5}" if len(velhas) > 5 else ""
    quantos = "1 cliente" if len(velhas) == 1 else f"{len(velhas)} clientes"
    return [f"{quantos} sem a notícia combinada: {nomes}{mais}."]


def ver(banco: Path, ator: Ator) -> dict[str, Any]:
    """A tela de notícias: o que espera a pessoa primeiro; o sócio vê também o dos outros."""
    with db.leitura(banco) as con:
        s = dict(situacao(con, ator))
    for k in ("rascunhos", "mandar", "escrever"):
        visiveis = [x for x in s[k] if x["meu"] or ator.papel == "socio"]
        s[k] = sorted(visiveis, key=lambda x: not x["meu"])
    s["escrever"] = [x for x in s["escrever"] if not x["andando"]]
    s["aprova"] = ator.papel in APROVAM and ator.escopo == "total"
    return s


# ---------------------------------------------------------------- a página do cliente


def anteriores(con: sqlite3.Connection, ator: Ator, cliente_id: str, limite: int = 3) -> list[dict]:
    """As últimas notícias aprovadas, da mais nova para a mais antiga. Caso sigiloso fica fora."""
    achadas = _ler(
        con,
        ator,
        f"n.tipo = 'noticia' AND {_campo('cliente')} = :c AND {_campo('situacao')} = 'aprovada' "
        "AND (n.caso_id IS NULL OR EXISTS "
        "(SELECT 1 FROM nota k WHERE k.id = n.caso_id AND k.sigiloso = 0))",
        c=cliente_id,
    )
    achadas.sort(key=lambda n: n["campos"]["aprovada_em"], reverse=True)
    nomes = pessoas.nomes(con)
    return [
        {
            "quando": n["campos"]["aprovada_em"],
            "caso": n["caso"],
            "texto": n["campos"]["texto"],
            "falta": n["campos"].get("falta", ""),
            "por": nomes.get(n["campos"].get("aprovada_por"), ""),
        }
        for n in achadas[:limite]
    ]


def em_rascunho(
    con: sqlite3.Connection, ator: Ator, cliente_id: str, caso_id: str | None = None
) -> list[dict[str, Any]]:
    """As que ainda não foram aprovadas. Com o caso: as dele e as que não são de caso nenhum."""
    achadas = _ler(
        con,
        ator,
        f"n.tipo = 'noticia' AND {_campo('cliente')} = :c "
        f"AND {_campo('situacao')} IN ('rascunho', 'devolvida') "
        "AND (:caso IS NULL OR n.caso_id IS NULL OR n.caso_id = :caso)",
        c=cliente_id,
        caso=caso_id,
    )
    nomes = pessoas.nomes(con)
    return [
        {
            "id": n["id"],
            "versao": n["versao"],
            "situacao": n["campos"]["situacao"],
            "por": nomes.get(n["dono_id"], ""),
            "caso": n["caso"],
            "texto": n["campos"]["texto"],
        }
        for n in achadas
    ]


def pagina(banco: Path, ator: Ator, cliente_id: str) -> dict[str, Any]:
    with db.leitura(banco) as con:
        cliente = nota_visivel(con, ator, cliente_id)
        itens = anteriores(con, ator, cliente_id, NA_PAGINA)
        pasta = documentos.onde_mandar(con, ator, {"cliente": cliente_id})
        faltam = cobrancas.pedidos_a_ele(con, ator, {"cliente": cliente_id})
        processos = _processos(con, ator, cliente_id)
    # o que falta é o que diz a notícia mais nova: pedido antigo pode já ter sido atendido
    return {
        "nome": cliente["titulo"],
        "processos": processos,
        "noticias": itens,
        "falta": itens[0]["falta"] if itens else "",
        "documentos": [x["arquivo"] for x in faltam],
        "pasta_envio": pasta,
    }


PUBLICOS = ("audiencia", "pericia", "Julgamento")  # o que o cliente pode saber da agenda
ANDA = {"suspenso": "Suspenso", "encerrado": "Encerrado", "arquivado": "Encerrado"}


def _processos(con: sqlite3.Connection, ator: Ator, cliente_id: str) -> list[dict[str, Any]]:
    """Os processos dele, com o que já é público. Nunca prazo, risco, valor nem anotação, e nada de
    caso sigiloso ou pessoal (R-528). O sócio pode desligar para todos (R-526)."""
    if not organizacao.cliente_ve(con, "processos"):
        return []
    aberto = "n.visibilidade = 'escritorio' AND n.sigiloso = 0"
    casos = _ler(
        con, ator, f"n.tipo = 'caso' AND {_campo('cliente')} = :c AND {aberto}", c=cliente_id
    )
    deles = {x["id"]: x for x in casos}
    dos_casos: dict[str, list[dict[str, Any]]] = {i: [] for i in deles}
    marcados: dict[str, dict[str, Any]] = {}
    if deles:
        lista = json.dumps(list(deles))
        em = f"n.caso_id IN (SELECT value FROM json_each(:casos)) AND {aberto}"
        for x in _ler(con, ator, f"n.tipo = 'processo' AND {em}", casos=lista):
            dos_casos[x["caso_id"]].append(x)
        if organizacao.cliente_ve(con, "audiencias"):
            for x in _ler(con, ator, f"n.tipo = 'compromisso' AND {em}", casos=lista):
                c = x["campos"]
                if c.get("tipo") not in PUBLICOS or c["quando"][:10] < hoje().isoformat():
                    continue
                alvo = c.get("processo") or x["caso_id"]
                if alvo not in marcados or c["quando"] < marcados[alvo]["quando"]:
                    marcados[alvo] = c
    r = []
    for caso_id, caso in deles.items():
        do_caso = caso["campos"]
        for n, p in enumerate(dos_casos[caso_id] or [None]):
            c = p["campos"] if p else {}
            # a que só diz o caso aparece uma vez, no primeiro processo dele
            daqui = [marcados.get(p["id"] if p else ""), marcados.get(caso_id) if n == 0 else None]
            marcado = min(filter(None, daqui), key=lambda m: m["quando"], default=None)
            situacao = ANDA.get(do_caso.get("situacao", "")) or ANDA.get(c.get("situacao", ""))
            r.append(
                {
                    "caso": caso["titulo"],
                    "numero": c.get("numero", ""),
                    "onde": c.get("orgao", ""),
                    "area": do_caso.get("area", ""),
                    "contra": do_caso.get("parte_contraria", ""),
                    "situacao": situacao or ("Em andamento" if p else "Em preparação"),
                    "acabou": situacao == "Encerrado",
                    "marcado": _marcado(marcado) if marcado else "",
                }
            )
    return sorted(r, key=lambda x: (x["acabou"], not x["marcado"], x["caso"]))


def _marcado(c: dict[str, Any]) -> str:
    q, nome = c["quando"], agenda.rotulo_do_tipo(c.get("tipo"))
    onde = f", {c['local']}" if c.get("local") else ""
    return f"{nome[:1].upper()}{nome[1:]} em {q[8:10]}/{q[5:7]}/{q[:4]}, às {q[11:16]}{onde}"


def recado_do_cliente(
    banco: Path, ator: Ator, cliente_id: str, texto: str, mandou: bool = False, link: str = ""
) -> str:
    """O que o cliente diz pela página dele. `mandou`: avisa que pôs documentos na pasta."""
    texto, link = texto.strip()[:2000], link.strip()
    with db.leitura(banco) as con:
        nome = nota_visivel(con, ator, cliente_id)["titulo"]
    if mandou or link:
        return documentos.receber(banco, ator, {"cliente": cliente_id}, nome, texto, link)[
            "mensagem"
        ]
    if not texto:
        raise Invalido("Escreva a sua dúvida ou o que você mandou.")
    with db.transacao(banco) as con:
        quem = documentos.quem_cuida(con, ator, cliente_id) or ator.pessoa_id
        curto = " ".join(texto.split())
        curto = curto if len(curto) <= 90 else curto[:90].rsplit(" ", 1)[0] + "…"
        caderno.registrar_em(
            con,
            ator,
            "tarefa",
            {
                "o_que": f"Responder {nome}: “{curto}”",
                "quem": quem,
                "ate_quando": hoje().isoformat(),
                "cliente": cliente_id,
            },
            corpo_md=texto,
            origem=f"{ator.pessoa_id} via link (enviado por: {nome})",
        )
    return "Recebemos a sua mensagem. Obrigado!"


def dizer(d: dict[str, list[dict[str, Any]]]) -> str:
    """Uma frase para o cartão da caixa de entrada."""
    partes = []
    if n := len(d["rascunhos"]):
        partes.append("1 espera o seu ok" if n == 1 else f"{n} esperam o seu ok")
    if n := len(d["mandar"]):
        partes.append("1 falta mandar" if n == 1 else f"{n} faltam mandar")
    if n := len(d["escrever"]):
        partes.append("1 falta escrever" if n == 1 else f"{n} faltam escrever")
    return ", ".join(partes)
