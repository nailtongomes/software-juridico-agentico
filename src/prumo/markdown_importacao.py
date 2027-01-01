"""Respostas de importações e cópias para os agentes externos."""

import re
from typing import Any

from prumo import primeiros_dias
from prumo.markdown_base import DE_FORA

# ---------------------------------------------------------------- importação

_PESSOAL = (
    "cliente.cpf_cnpj",
    "cliente.email",
    "cliente.telefone",
)


def _mascarar(exemplo: str, destino: str) -> str:
    """O formato basta para entender a coluna: documento e contato não vão para a conversa."""
    if destino in _PESSOAL or "@" in exemplo:
        return re.sub(r"\w", "•", exemplo)
    return re.sub(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b", "•••.•••.•••-••", exemplo)


def importacoes(
    itens: list[dict[str, Any]], link: str, fontes: list[dict[str, Any]] | tuple = ()
) -> str:
    linhas = [
        "Está em outro sistema, do escritório, do cliente ou do tribunal: `importar` só com "
        "`sistema` (nome ou endereço do site) faz o pedido pronto para uma IA com navegador entrar "
        "lá, trazer tudo e acompanhar o que mudar. O contrário, do Prumo para lá: com `levar`.",
        f"Para trazer um arquivo, a pessoa abre este link (só dela) e envia a planilha ou a página "
        f"salva (.html): {link}",
        "Print, foto ou código de página que veio na conversa: transcreva em CSV e chame "
        "de novo com `tabela` e `sistema`. Só o que está escrito; o ilegível, em branco.",
        "Só os números dos processos: um por linha em `tabela`, com o cliente ao lado se souber.",
        "Os dados estão numa pasta do computador ou num sistema a que outra IA tem acesso (Claude "
        "Code, por exemplo): ofereça criar um agente em `link_da_tela` agentes. Página: agentes.",
        "Ordem: clientes, processos e depois prazos e compromissos. Quem ainda não "
        "contratou entra como prazo interno: retornar a fulano, com o contato.",
    ]
    if fontes:
        linhas += ["", "## Sistemas acompanhados"]
        linhas += [
            f"- {x['sistema']} ({'cópia' if x['copia'] else 'leva' if x['leva'] else 'traz'}): "
            + (f"última visita {x['dito']}" if x["ultima"] else "o pedido ainda não foi usado")
            + (", não conseguiu" if x["parou"] else ", sem notícia" if x["sumiu"] else "")
            + (f": “{x['recado']}”" if x["recado"] else "")
            for x in fontes
        ]
    if itens:
        linhas += ["", "## Arquivos"]
        linhas += [
            f"- {x['arquivo']} ({x['sistema']}, {x['assunto']}"
            + (f", preparado por {x['de']}" if x["de"] else "")
            + f"): {x['situacao']}"
            + (f", {x['entram']} de {x['linhas']} linhas entram" if x["linhas"] else "")
            + f" `{x['id']}`"
            for x in itens
        ]
    return "\n".join(linhas)


def trazer_sem_chave(sistema: str) -> str:
    """Para a secretaria e a controladoria: a mesma busca, sem abrir uma porta nova (R-514)."""
    return (
        f"Para trazer os dados de {sistema}: a chave que deixa uma IA de fora gravar direto é o "
        "sócio quem dá. Sem ela, dá para fazer assim: leia no sistema, com o navegador da pessoa, "
        f"e mande em `importar` com `tabela` e sistema “{sistema}”; ou ela exporta a planilha e "
        "envia pelo link que `importar`, sem nada, dá. O pedido pronto para outra IA está em "
        f"{primeiros_dias.GUIA}#sistema. Mostre a conferência a ela. O ok final é de um sócio, que "
        "já fica avisado."
    )


def pedido_de_trazer(d: dict[str, Any]) -> str:
    return "\n".join(
        [
            "Você usa um navegador, o da pessoa ou o seu? Diga em uma frase o que vai fazer e, com "
            "o ok, siga você mesma o pedido abaixo. Não usa? Entregue o texto inteiro, sem mudar "
            "nada, para ela colar numa IA que usa, como o Claude no Chrome. Conte só isto: a senha "
            "quem digita é ela, lá; cadastro e prazo esperam o ok dela; andamentos e publicações "
            f"entram direto. Pedir de novo para {d['sistema']} troca o endereço.",
            "",
            "```text",
            d["recado"],
            "```",
        ]
    )


def pedido_de_levar(d: dict[str, Any]) -> str:
    vai = f"só o que é de {d['cliente']}" if d["cliente"] else "tudo do escritório"
    return "\n".join(
        [
            f"Vai {vai}, com nome e CPF, menos caso sigiloso e nota particular. Confirme isso com "
            "a pessoa; se o sistema é de um cliente, é só o que é dele: `levar` com o nome.",
            "Você usa um navegador? Siga você mesma o pedido abaixo. Não usa? Entregue o texto "
            "inteiro, sem mudar nada, para ela colar numa IA que usa. Nada é gravado lá sem o ok "
            "dela, e nada muda aqui.",
            "",
            "```text",
            d["recado"],
            "```",
        ]
    )


def pedido_de_copia(d: dict[str, Any]) -> str:
    return "\n".join(
        [
            "Vai tudo, também os casos sigilosos, para um computador do escritório. Confirme com a "
            "pessoa qual computador e que só ela abre a pasta.",
            "Você roda programas no computador dela? Siga você mesma o pedido abaixo, com a página "
            "`receita-copia`. Não roda? Entregue o texto inteiro, sem mudar nada, para ela colar "
            "numa IA que roda, como a do aplicativo de computador. Só diga que há cópia depois da "
            "primeira feita e conferida.",
            "",
            "```text",
            d["recado"],
            "```",
        ]
    )


def importacao(d: dict[str, Any]) -> str:
    linhas = [
        f"# {d['arquivo']} ({d['sistema']}, {d['assunto']}): {d['situacao']} `{d['id']}`",
        *([d["mensagem"]] if d.get("mensagem") else []),
        *d["avisos"],
    ]
    if vencidos := [a for a in (d["resultado"] or {}).get("alertas", ()) if a.get("urgente")]:
        linhas += ["", *(f"**Diga à pessoa antes de tudo:** {a['texto']}" for a in vencidos)]
    if d["situacao"] == "espera":
        linhas += ["", "## Colunas", f"> Exemplos do arquivo, {DE_FORA}."]
        for c in d["colunas"]:
            exemplos = " | ".join(_mascarar(e, c["destino"]) for e in c["exemplos"])
            linhas.append(f"- {c['nome']} → {c['destino'] or 'fora'}: {exemplos or 'vazia'}")
        usados = {c["destino"] for c in d["colunas"]}
        livres = [k for k in d["destinos"] if k not in usados]
        if livres:
            linhas.append(f"Destinos livres: {', '.join(livres)}.")
        padroes = {k: v for k, v in d["ajustes"].items() if v and k != "pessoas"}
        nomes = {p["id"]: p["nome"] for p in d["equipe"]}
        linhas += [
            "",
            'Para corrigir, `importar` com `id`, `mapa` {coluna: destino, "guardar" '
            "(observação) ou "
            '"" (fora)} e `ajustes` {assunto, controlador, responsavel (do que veio sem), pessoas: '
            "{nome antigo: pessoa}, cliente (de todos sem cliente), clientes: {número: nome}"
            + "}. Hoje: "
            + (
                ", ".join(
                    f"{k} {nomes.get(v, v)}" for k, v in padroes.items() if isinstance(v, str)
                )
                or "nada definido"
            )
            + ".",
        ]
    if d["faltam"]:
        linhas += ["", "## Falta decidir", *(f"- {x}" for x in d["faltam"])]
    r = d["resultado"]
    if not r:
        return "\n".join(linhas)
    feito = d["situacao"] != "espera"
    linhas += [
        "",
        "## Resultado" if feito else "## O que aconteceria ao gravar",
        f"{r['linhas']} linhas = {r['entram']} {'entraram' if feito else 'entram'} + "
        f"{r['repetidas']} repetidas + {r['fora']} fora.",
    ]
    linhas += [
        f"- {tipo}: {n['novos']} novos, {n['mudam']} atualizados, {n['iguais']} iguais"
        for tipo, n in r["tipos"].items()
    ]
    if r["motivos"]:
        linhas += ["", "Fora:"]
        linhas += [
            f"- {m['quantas']} × {m['motivo']}. {m['como']} (linhas "
            f"{', '.join(map(str, m['linhas']))}{'…' if m['quantas'] > len(m['linhas']) else ''})"
            + (f": {', '.join(m['quais'])}" if m.get("quais") else "")
            for m in r["motivos"]
        ]
    if r.get("sem_cliente") and not feito:
        linhas += ["", "De quem são? Pergunte à pessoa; não adivinhe pelo nome da parte."]
        linhas += [
            f"- {x['numero']}" + (f": {'; '.join(x['partes'])}" if x["partes"] else "")
            for x in r["sem_cliente"]
        ]
    if r.get("total_prazos_a_mao"):
        linhas += [
            "",
            f"**{r['total_prazos_a_mao']} prazo(s) não {'entraram' if feito else 'entram'}**, só o "
            "processo. Leia cada um para a pessoa e cadastre o que ainda vale:",
            *(f"- linha {x['linha']}: “{x['texto']}”, {x['motivo']}" for x in r["prazos_a_mao"]),
        ]
    if r["pessoas"]:
        nomes = ", ".join(f"{p['nome']} ({p['linhas']})" for p in r["pessoas"])
        linhas += ["", f"Quem são, na equipe? {nomes}"]
        if not feito:
            linhas.append(
                "Com a resposta: `importar` com `id` e `ajustes` "
                '{"pessoas": {"nome antigo": "nome na equipe"}}.'
            )
    if comuns := [a for a in r["alertas"] if not a.get("urgente")]:
        linhas += ["", "Alertas:", *(f"- {a['linhas']} × {a['texto']}" for a in comuns)]
    if r["total_diferencas"]:
        linhas += ["", f"{r['total_diferencas']} diferenças (o Prumo fica como está):"]
        linhas += [
            f"- {x['titulo']}, {x['campo']}: aqui {x['aqui']}, lá {x['la']}"
            for x in r["diferencas"][:15]
        ]
    if r["ausentes"]:
        linhas += [
            "",
            f"{r['ausentes']} estão abertos no Prumo e não vieram neste arquivo: "
            + ", ".join(r["ausentes_exemplos"]),
        ]
    if d["situacao"] == "espera" and r["entram"]:
        linhas += [
            "",
            f"Com o ok da pessoa, `decidir` com `id` {d['id']} e decisao gravar. Dá para desfazer.",
        ]
    return "\n".join(linhas)
