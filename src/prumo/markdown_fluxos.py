"""Respostas de fluxos, triagem e prazos para os agentes externos."""

from typing import Any

from prumo import contagem
from prumo.gatilhos import EXEMPLOS
from prumo.markdown_base import DE_FORA, data_br
from prumo.plural import conta
from prumo.relogio import local


def _passo_do_fluxo(n: int, x: dict[str, Any]) -> str:
    antes = "depois do anterior, " if x["depois"] else ""
    como = f" — {' '.join(x['instrucoes'].split())[:160]}" if x["instrucoes"] else ""
    return f"{n}. {x['o_que']} → {x['quem']}, {antes}{x['ate']}{como}"


def _ensaio(d: dict[str, Any]) -> list[str]:
    """O que ele teria pegado, ou quando vai agir."""
    tipo, itens = d["tipo"], d["exemplos"]
    if tipo == "data":
        return [
            f"Próximas: {', '.join(data_br(x) for x in d['proximas'])}.",
            "Caiu em dia sem expediente: o prazo interno fica para o dia útil seguinte.",
        ]
    if tipo == "silencio":
        linhas = [f"Hoje pegaria {d['total']}, do mais antigo ao mais novo:"]
        linhas += [f"- {x['titulo']}: sem novidade desde {data_br(x['desde'])}" for x in itens]
        linhas.append(
            "No máximo 3 novos por dia para cada pessoa. O tempo conta do dia em que o caso entrou "
            "no Prumo: carteira recém-chegada só aparece depois."
        )
        return linhas
    if tipo == "caso":
        return ["Não vale para os casos que já existem nem para os que vierem de planilha."]
    if tipo == "prazo":
        linhas = [f"Nos últimos 90 dias, {d['total']} prazo(s) assim:"]
        linhas += [f"- {data_br(x['desde'])} {x['titulo']}" for x in itens]
        return linhas if d["total"] else ["Nenhum prazo assim nos últimos 90 dias."]
    olhadas = conta(d["olhadas"], "publicação", "publicações")
    linhas = [f"Em {olhadas} dos últimos 90 dias, pegaria {d['total']}:"]
    linhas += [f"- {data_br(x['data'])} {x['caso'] or 'sem caso'}: “{x['trecho']}”" for x in itens]
    if d["conhecido"] and not d["total"]:
        linhas.append("O Prumo reconhece esse tipo; só não saiu nenhuma nesse período.")
    if d["reconhece"]:
        linhas.append(f"Talvez a pessoa queira um destes: {', '.join(d['reconhece'])}.")
    if d["lado"]:
        linhas.append(
            f"O Prumo não sabe de que lado o cliente está, e por isso não separa o que é "
            f"{d['lado']}: pega todas, e o prazo interno manda dizer primeiro se é o caso. Se o "
            "escritório só defende um lado, use o resultado: “sentença improcedente”, para quem é "
            "autor; “sentença procedente”, para quem é réu."
        )
    return linhas


def ensaio_do_fluxo(d: dict[str, Any]) -> str:
    acao = ("mudou" if d["muda"] else "criado") if d["confirmado"] else "(ensaio)"
    linhas = [f"# Fluxo “{d['nome']}” {acao}", "", f"Começa {d['dito']}. Abre:"]
    linhas += [_passo_do_fluxo(n, x) for n, x in enumerate(d["passos"], 1)]
    linhas += [f"Quem confere: {d['quem_confere']}."] if d["quem_confere"] else []
    linhas += ["", *_ensaio(d), ""]
    if d["ja_tem"]:
        linhas.insert(1, f"\n**{d['ja_tem']}**")
    if any(x["prazo"] for x in d["passos"]):
        linhas.append(
            "O prazo não entra sozinho na agenda: a publicação chega à esteira com ele proposto, e "
            "os outros passos abrem quando alguém validar."
        )
    if d["confirmado"]:
        linhas.append(
            "Está valendo, a partir de agora. O fluxo abre este trabalho para quem está escrito "
            "acima: não manda e-mail nem mensagem, e não faz o relatório sozinho."
        )
    else:
        linhas.append(
            "Nada foi gravado. Explique em português, pergunte se faltou ou sobrou algo e, com o "
            "ok, repita com confirmar=true."
        )
    return "\n".join(linhas)


def fluxos(d: dict[str, Any]) -> str:
    linhas = ["# Fluxos: quando acontecer X, o Prumo abre os passos", ""]
    for x in d["fluxos"]:
        estado = "" if x["ativo"] else " (parado)"
        linhas.append(
            f"- **{x['nome']}**{estado}{', já vem com o Prumo' if x['do_prumo'] else ''}: "
            f"{x['dito']}."
            + (f" Próxima: {data_br(x['proxima'])}." if x["proxima"] else "")
            + (f" Já abriu {x['vezes']} vez(es)." if x["vezes"] else "")
        )
        linhas += [f"  {_passo_do_fluxo(n, p)}" for n, p in enumerate(x["passos"], 1)]
    if not d["fluxos"]:
        linhas.append("Nenhum ainda.")
    linhas += [
        "",
        "## Como criar",
        f"`quando` como a pessoa fala ({EXEMPLOS}) ou o que a publicação diz. Uma coisa só: "
        "`instrucoes`, `quem`, `dias`. Várias: `passos`, uma lista de {o_que, instrucoes, quem, "
        "dias, antes_do_fatal, prazo, depois}. `quem`: nome, IA, 'controlador' ou vazio, que é o "
        "responsável pelo caso. `antes_do_fatal`: dias úteis antes do prazo. `prazo`: true abre "
        "prazo (só de publicação). `depois`: true espera o prazo interno anterior. Mesmo `nome` "
        "muda o "
        "que existe; ligado=false para. Sem `confirmar`, é ensaio.",
    ]
    if d["reconhece"]:
        linhas += [
            "",
            "## O que o Prumo já reconhece numa publicação",
            f"{', '.join(d['reconhece'])}. Se nenhum serve, um trecho do texto (regex do RE2, sem "
            "diferença de maiúscula ou acento), procurado no dispositivo. Ele só reconhece; se a "
            "decisão foi boa ou ruim, quem julga é quem faz: escreva isso nas instruções. Como lê, "
            "e como corrigir: `fluxos` com leitura='ver'.",
            "",
            "## IAs do escritório",
            *(
                f"- {x['nome']}: {x['faz']}. Responde: {x['responsavel']}. Na fila: {x['fila']}; "
                f"esperando uma pessoa: {x['com_pessoas']}."
                for x in d["ias"]
            ),
        ]
        if not d["ias"]:
            linhas.append(
                "Nenhuma. Um sócio inclui em `montar_escritorio`, com papel ia, responsavel e faz."
            )
    return "\n".join(linhas)


def triagem(d: dict[str, Any]) -> str:
    r = d["regras"]
    if d["da_casa"]:
        dono = f"As do escritório, por {d['por']} em {data_br(local(d['em'])[:10])}."
    else:
        dono = f"As do padrão do Prumo, versão {d['padrao']}. Atualizam sozinhas."
    linhas = ["# Como o Prumo lê as publicações", dono]
    if d["mudou_o_padrao"]:
        linhas.append(
            f"**O padrão mudou** (versão {d['padrao']}): {d['novidade']} Mostre a "
            "comparação abaixo: leitura='padrao' volta ao do Prumo, 'manter' fica com as da casa."
        )
    linhas += [
        "",
        f"Dispositivo começa em: {', '.join(r['marcas'])}. Sem marca: as últimas "
        f"{r['ultimas_letras']} letras. Citação entre aspas e ementa não contam.",
        f"Não julgam: {', '.join(r['nao_julgam'])}.",
        "",
    ]
    for x in [{"nome": "prazo_legal", **r["prazo_legal"]}, *r["regras"]]:
        grupo = f" (grupo {x['grupo']})" if x.get("grupo", x["nome"]) != x["nome"] else ""
        extra = [f"exceto `{x['exceto']}`" if x.get("exceto") else ""]
        extra.append(f"prazo de {x['dias']} dias" if x.get("dias") else "")
        linhas.append(f"- {x['nome']}{grupo}: `{x['padrao']}` {', '.join(filter(None, extra))}")
    linhas += [
        "",
        "## Como mudar",
        "Pergunte à pessoa o que saiu errado e peça um exemplo. Envie em `leitura` só o que muda: "
        "{regras: {nome: {padrao, exceto, grupo, dias, corridos, julga, so_se_nada}}, marcas, "
        "nao_julgam, ultimas_letras, prazo_legal}; null tira a regra. `padrao` é regex do RE2, "
        "lida frase por frase, sem acento nem maiúscula; `exceto` faz as vezes do lookbehind; "
        "`julga` só vale em sentença e acórdão; `dias` é o prazo que a casa usa quando o texto "
        "não diz. Sem `confirmar`, é ensaio: mostre o que mudaria e só confirme com o ok. "
        "leitura='padrao' volta ao do Prumo. Prazo escrito em número aparece "
        "sempre: nenhuma regra o esconde.",
    ]
    if v := d.get("voltar"):
        linhas += ["", "## Se voltasse ao padrão do Prumo", *_diferencas(v)]
    return "\n".join(linhas)


def mudanca_na_triagem(d: dict[str, Any]) -> str:
    if "mensagem" in d:
        return d["mensagem"]
    if not d["confirmado"]:
        feito = "Ensaio: nada mudou."
    else:
        feito = "De volta ao padrão do Prumo." if d["volta"] else "Valendo para o escritório todo."
    linhas = [f"# {feito}", *_diferencas(d)]
    if not d["confirmado"]:
        linhas.append("Com o ok da pessoa, repita com confirmar=true.")
    return "\n".join(linhas)


def _diferencas(d: dict[str, Any]) -> list[str]:
    linhas = [
        f"De {conta(d['olhadas'], 'publicação', 'publicações')} dos últimos 90 dias, "
        f"{d['mudam']} leem diferente.",
    ]
    if d["perdem"]:
        linhas.append(
            f"**Cuidado:** {d['perdem']} deixariam de mostrar prazo ou virariam só andamento. "
            "Mostre estas primeiro."
        )
    linhas += [
        f"- {data_br(x['data'])} {x['caso'] or 'sem caso'}: {x['hoje']} → {x['ficaria']}"
        f"{' **(perde)**' if x['perde'] else ''}. “…{x['trecho']}”"
        for x in d["exemplos"]
    ]
    return linhas


def opcoes_de_prazo(d: dict[str, Any]) -> str:
    """As datas para o advogado escolher. Nada é gravado (R-205)."""
    if not d["opcoes"]:
        return (
            "O texto não traz prazo em número. Leia com a pessoa: se houver, chame de novo com "
            "`dias`."
        )
    linhas = [f"**Atenção:** {a}" for a in d["avisos"]]
    for x in d["opcoes"]:
        linhas += ["", f"## {x['leitura']}"]
        if x["trecho"]:
            linhas.append(f"No texto: “…{x['trecho']}…”")
        if x["dias"]:
            linhas += [
                f"- Providências iniciais: {contagem.dizer(x['data_inicial'])}",
                f"- Interno para cumprir: {contagem.dizer(x['data_interna'])}",
                f"- Possível fatal: {contagem.dizer(x['data_fatal'])} ({contagem.SE_NAO_HOUVER})",
                f"Conta: {x['conta']}",
            ]
        linhas += [f"Atenção: {a}" for a in x["avisos"]]
    linhas += [
        "",
        "Nada foi gravado. A pessoa escolhe a leitura e com qual data quer trabalhar. Depois, "
        "`triar` com destino prazo: descricao, dias, em_dobro, corridos e trabalhar_com (inicial, "
        "interna ou fatal). Outra pessoa confere a data.",
    ]
    return "\n".join(linhas).strip()


def parecidas(d: dict[str, Any]) -> str:
    if not d["itens"]:
        return "Ainda não há publicação parecida com destino no escritório."
    n = len(d["itens"])
    linhas = [
        f"# Parecidas com “{d['titulo']}”",
        f"{n} no escritório: " + "; ".join(f"{q} {o}" for o, q in d["resumo"]) + ".",
        "É o que a casa já fez, não previsão. Diga a quantidade e mostre os exemplos.",
        f"Entre aspas, {DE_FORA}.",
        "",
    ]
    for x in d["itens"]:
        levou = f", protocolo em {x['levou']} dia(s)" if x["levou"] is not None else ""
        motivo = f" ({x['motivo']})" if x["motivo"] else ""
        pecas = "".join(f" Peça: {p['titulo']} `{p['id']}`." for p in x["pecas"])
        linhas.append(
            f"- {data_br(x['data'])} {x['caso'] or 'sem caso'}: {x['virou']}{motivo}{levou}. "
            f"“{x['trecho']}” `{x['id']}`.{pecas}"
        )
    return "\n".join(linhas)
