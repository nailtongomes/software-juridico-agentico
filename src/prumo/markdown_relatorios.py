"""Respostas de painéis e relatórios para os agentes externos."""

from typing import Any

from prumo import boletim
from prumo.plural import conta


def _da_lista(x: dict[str, Any]) -> str:
    partes = (x["quando"], x["titulo"], x["quem"], x["caso"], x["situacao"], x["detalhe"], x["id"])
    return "- " + " · ".join(p for p in partes if p)


def painel(d: dict[str, Any]) -> str:
    linhas = ["# Painel", "", "## Números", *(f"- {n['nome']}: {n['valor']}" for n in d["numeros"])]
    if n := d.get("dias_revisao"):
        unidade = "dia útil" if n == 1 else "dias úteis"
        linhas.append(f"- Revisão nos próximos planos: {n} {unidade} antes da data fatal.")
    for b in d["fixadas"]:
        r = b["lista"]
        linhas += ["", f"## {b['nome']} ({r['total']})"]
        if r["erro"]:
            linhas.append(f"Não dá mais para mostrar: {r['erro']} Ofereça fixar de novo ou tirar.")
            continue
        linhas += [f"Filtro: {r['dito']}", *map(_da_lista, r["itens"])]
        if r["total"] > len(r["itens"]):
            linhas.append(f"- e mais {r['total'] - len(r['itens'])}: na tela, em “Ver todos”")
    if d["escritorio"]:
        linhas += _do_escritorio(d["escritorio"])
    if d["telas"]:
        linhas += [
            "",
            "## Telas de cada perfil (mudar: `tipos` casa)",
            *(f"- {t}" for t in d["telas"]),
        ]
    linhas += [
        "",
        "O dia da pessoa é em `onde_estamos`. Listas fixas e relatórios: `tipos` painel.",
    ]
    return "\n".join(linhas) + "\n"


MAX_RELATORIO = 25  # linhas de cada parte na conversa; a página e a planilha trazem todas


def item_do_boletim(i: dict[str, Any]) -> str:
    partes = (i["movimento"], i["o_que"], i["papel"], i["detalhe"], i["caso"])
    dito = " · ".join(x for x in partes if x)
    return f"{dito} (registrou: {i['por']})" + (f" `{i['id']}`" if i["id"] else "")


def _boletim(r: dict[str, Any], link: str) -> str:
    """Por pessoa. A de quem pergunta vem primeiro e inteira."""
    linhas = [f"# {r['titulo']}: {r['periodo']}"]
    if not r["pessoas"] and not r["chegou"]:
        linhas += ["", "Sem atividade neste período."]
    for p in r["pessoas"]:
        nome = f"{p['nome']}, a pessoa com quem você fala" if p["eu"] else p["nome"]
        linhas += ["", f"## {nome}: {p['dito']}"]
        linhas += [f"- {item_do_boletim(i)}" for i in p["itens"][:MAX_RELATORIO]]
        if (resto := len(p["itens"]) - MAX_RELATORIO) > 0:
            linhas.append(f"- e mais {resto}: na página e na planilha")
        linhas += [f"- {m} · {boletim.dizer_reservado(n)}" for m, n in p["reservados"].items()]
    if r["chegou"]:
        linhas += ["", f"Chegou ao escritório: {r['chegou']}."]
    linhas += [
        "",
        "Conte primeiro o que é da pessoa, com quem registrou, e pergunte se está certo. Do "
        "reservado, só o número: não suponha o que é. Está errado: `atualizar`, `passar` ou "
        "`decidir` desfazer, com o ok dela.",
        f"Página para imprimir e baixar a planilha, só da pessoa: {link}",
    ]
    return "\n".join(linhas) + "\n"


def relatorio(r: dict[str, Any], link: str) -> str:
    if r["tipo"] == "boletim":
        return _boletim(r, link)
    linhas = [f"# {r['titulo']}", " · ".join(x for x in (r["sobre"], r["periodo"]) if x)]
    for p in r["partes"]:
        linhas += ["", f"## {p['titulo'] or r['titulo']} ({len(p['linhas'])})"]
        if not p["linhas"]:
            linhas.append("Nada registrado.")
        for x in p["linhas"][:MAX_RELATORIO]:
            if r["tipo"] == "andamento":
                linhas.append("- " + " · ".join(v for v in x if v))
            else:
                # zero não informa: a linha traz só o que há
                colunas = p.get("colunas") or r["colunas"]
                contas = [f"{c.lower()} {v}" for c, v in zip(colunas[1:], x[1:], strict=True) if v]
                linhas.append(f"- {x[0]}: {', '.join(contas) or 'nada'}")
        if (resto := len(p["linhas"]) - MAX_RELATORIO) > 0:
            linhas.append(f"- e mais {resto}: na página e na planilha")
    linhas += ["", r["nota"], f"Página para imprimir e baixar a planilha, só da pessoa: {link}"]
    if r["tipo"] == "andamento":
        linhas.append(
            "Para o cliente: não mande isto. Escreva em linguagem simples e registre como noticia."
        )
    return "\n".join(linhas) + "\n"


def painel_mudado(r: dict[str, Any]) -> str:
    if "dias_revisao" in r:
        return r["mensagem"]
    if "telas" in r:
        telas = "\n".join(f"- {t}" for t in r["telas"])
        return f"{r['mensagem']}\n\nComo ficaram as telas de cada um:\n{telas}\n"
    fixas = ", ".join(r["fixas"]) or "nenhuma"
    return f"{r['mensagem']}\n\nListas fixas agora: {fixas}. Já vale na tela: é só atualizar.\n"


def por_pessoa(carga: list[dict[str, Any]]) -> list[str]:
    return [
        f"{p['nome']}: hoje, {p['hoje']}; em 7 dias, {p['semana']} "
        f"({conta(p['prazos'], 'prazo')}, {conta(p['tarefas'], 'interno')}, "
        f"{conta(p['compromissos'], 'compromisso')})"
        + "".join(f" · {x}" for x in (p["fora"], p["aviso"]) if x)
        for p in carga
    ]


def _do_escritorio(d: dict[str, Any]) -> list[str]:
    linhas = []
    if d["alertas"]:
        linhas += ["", "## Atenção", *(f"- {a}" for a in d["alertas"])]
    for g in d["atencao"]:
        linhas += ["", f"## {g['titulo']} ({len(g['itens'])})"]
        for i in g["itens"][:15]:
            resto = " · ".join(x for x in (i["quem"], i["caso"], i["falta"]) if x)
            quando = f"**{i['quando']}** " if i["quando"] else ""
            linhas.append(f"- {quando}{i['titulo']} · {resto} · {i['id']}")
        if len(g["itens"]) > 15:
            linhas.append(f"- e mais {len(g['itens']) - 15}")
    if not d["atencao"]:
        linhas += ["", "Nada parado agora."]
    linhas += ["", "## Próximos 7 dias, do mais livre ao mais cheio (previsão)"]
    linhas += [f"- {x}" for x in por_pessoa(d["carga"])]
    linhas += ["", "## Últimos 7 dias"]
    linhas += [f"- {n['nome']}: {n['valor']}{n['nota'] and f' ({n["nota"]})'}" for n in d["semana"]]
    return linhas
