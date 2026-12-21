"""Respostas em Markdown curto: é o formato que a IA lê melhor e que gasta menos tokens."""

from typing import Any

from pauta import catalogo


def _valor(campo: str, valor: Any, tipo: str, nomes: dict[str, str]) -> str:
    refs = {r.campo: r for r in catalogo.tipo(tipo).refs}
    ref = refs.get(campo)
    if ref and ref.alvo == "pessoa":
        valores = valor if isinstance(valor, list) else [valor]
        return ", ".join(f"{nomes.get(v, v)} ({v})" for v in valores)
    if isinstance(valor, bool):
        return "sim" if valor else "não"
    if isinstance(valor, list):
        return ", ".join(map(str, valor))
    return str(valor)


def nota(dados: dict[str, Any]) -> str:
    nomes = dados.get("_nomes", {})
    linhas = [
        f"# {dados['titulo']}",
        "",
        f"`{dados['id']}` · {dados['tipo']} · versão {dados['versao']} · dono: {dados['dono']}"
        + (" · **sigiloso**" if dados["sigiloso"] else "")
        + (" · privado" if dados["visibilidade"] == "privado" else ""),
        "",
    ]
    if dados["campos"]:
        for campo, valor in dados["campos"].items():
            linhas.append(f"- **{campo}**: {_valor(campo, valor, dados['tipo'], nomes)}")
        linhas.append("")
    if dados["corpo_md"]:
        linhas += [dados["corpo_md"], ""]
    if dados["vinculos"]:
        linhas.append("## Vínculos")
        linhas += [
            f"- {v['rotulo']} → {v['titulo']} (`{v['id']}`, {v['tipo']})" for v in dados["vinculos"]
        ]
        linhas.append("")
    if dados["citada_por"]:
        linhas.append("## Citada por")
        linhas += [
            f"- {v['titulo']} (`{v['id']}`, {v['tipo']}) como {v['rotulo']}"
            for v in dados["citada_por"]
        ]
        linhas.append("")
    if dados["historico"]:
        linhas.append("## Histórico recente")
        for h in dados["historico"]:
            detalhe = f" ({', '.join(h['o_que'])})" if h["o_que"] else ""
            linhas.append(f"- {h['quando']} · {h['quem']} via {h['via']}: {h['acao']}{detalhe}")
        linhas.append("")
    linhas.append(f"_Para alterar, use `atualizar` com versao={dados['versao']}._")
    return "\n".join(linhas)


def _destaque(item: dict[str, Any]) -> str:
    c = item["campos"]
    chaves = ("data_fatal", "quando", "ate_quando", "situacao", "destino", "etapa", "numero")
    partes = [
        f"{k}: {c[k]}" for k in chaves if k in c and not (k == "numero" and c[k] == item["titulo"])
    ]
    return f" — {', '.join(partes)}" if partes else ""


def lista(itens: list[dict[str, Any]], vazio: str = "Nada encontrado.") -> str:
    if not itens:
        return vazio
    return "\n".join(f"- [{i['tipo']}] {i['titulo']} (`{i['id']}`){_destaque(i)}" for i in itens)


def busca(resultado: dict[str, Any]) -> str:
    texto = lista(resultado["itens"])
    if resultado["tem_mais"]:
        texto += f"\n\n_Há mais resultados: peça a página {resultado['pagina'] + 1}._"
    return texto


def onde_estamos(dados: dict[str, Any], escritorio: str) -> str:
    eu = dados["eu"]
    linhas = [
        f"# {escritorio}",
        "",
        f"Você é **{eu['nome']}** (`{eu['id']}`), papel **{eu['papel']}**"
        + (" — conexão só de leitura." if eu["escopo"] == "leitura" else "."),
        "",
        "No caderno: "
        + (", ".join(f"{q} {t}" for t, q in sorted(dados["contagem"].items())) or "vazio")
        + ".",
        "",
    ]
    secoes = [
        ("Meus prazos abertos", "meus_prazos"),
        ("Pedidos para mim", "pedidos_para_mim"),
        ("Minhas tarefas", "minhas_tarefas"),
        ("Meus casos ativos", "meus_casos"),
    ]
    for titulo, chave in secoes:
        if dados[chave]:
            linhas += [f"## {titulo}", lista(dados[chave]), ""]
    if dados["recentes_de_outros"]:
        linhas.append("## O que os outros mexeram por último")
        linhas += [
            f"- {r['quando']} · {r['quem']} via {r['via']} {r['acao']} {r['titulo']} (`{r['id']}`)"
            for r in dados["recentes_de_outros"]
        ]
        linhas.append("")
    linhas.append(
        "_Use `tipos` para ver os campos de cada tipo, `equipe` para os ids das pessoas e "
        "`buscar` antes de registrar, para não duplicar._"
    )
    return "\n".join(linhas)


def tipos(nome: str | None = None) -> str:
    if nome:
        t = catalogo.tipo(nome)
        linhas = [f"# {t.nome}", "", t.descricao, "", "Campos (* obrigatório):"]
        for campo, prop in t.schema["properties"].items():
            marca = "*" if campo in t.obrigatorios else ""
            alvo = prop.get("x-ref") or prop.get("items", {}).get("x-ref")
            if alvo:
                forma = (
                    "lista de ids de pessoa"
                    if prop.get("type") == "array"
                    else (
                        "id, nome ou e-mail de pessoa"
                        if alvo == "pessoa"
                        else f"id de {'qualquer nota' if alvo == '*' else alvo}"
                    )
                )
            elif "enum" in prop:
                forma = " | ".join(prop["enum"])
            else:
                forma = {"date": "AAAA-MM-DD", "date-time": "AAAA-MM-DDTHH:MM"}.get(
                    prop.get("format", ""), prop.get("type", "")
                )
            padrao = f" (padrão: {prop['default']})" if "default" in prop else ""
            linhas.append(f"- **{campo}**{marca}: {forma} — {prop.get('description', '')}{padrao}")
        if t.protegidos:
            linhas += ["", "Campos protegidos (não mudam pelo `atualizar`, R-92):"]
            linhas += [
                f"- {c}: use `{i['ferramenta']}` ({i.get('regra', '')})"
                for c, i in t.protegidos.items()
            ]
        return "\n".join(linhas)
    linhas = ["# Tipos do caderno", ""]
    linhas += [f"- **{t.nome}**: {t.descricao}" for t in catalogo.tipos().values()]
    linhas += ["", "_Peça `tipos` com o nome do tipo para ver os campos._"]
    return "\n".join(linhas)


def equipe(pessoas: list[dict[str, Any]]) -> str:
    return (
        "\n".join(
            f"- {p['nome']} (`{p['id']}`) · {p['papel']}"
            + (f" · OAB {p['oab']}" if p["oab"] else "")
            for p in pessoas
        )
        or "Ninguém cadastrado."
    )
