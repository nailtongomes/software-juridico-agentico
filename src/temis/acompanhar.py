"""Sistemas de fora que a IA da pessoa lê ou alimenta: Astrea, PJe, o do cliente (R-356 a R-369).

Um pedido só, para trazer tudo e depois o que mudar. A IA entra com o navegador dela, lê e
conta como foi cada visita. O Têmis não entra em lugar nenhum: guarda quando veio notícia e avisa
quando parou. Para levar é igual: a IA estuda o outro sistema e tira daqui, com SQL, o que ele pede.
"""

import json
import re
import sqlite3
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from temis import convites, leitura_sql
from temis.acesso import Ator, clausula_visivel
from temis.erros import Invalido
from temis.relogio import dizer_dia, hoje, local

EXEMPLO_DE_CONSULTA = (
    'SELECT p.numero AS "Processo", c.nome AS "Cliente" FROM processo p '
    "JOIN caso k ON k.id = p.caso JOIN cliente c ON c.id = k.cliente"
)
EXEMPLO_DE_CONSULTA = (
    'SELECT p.numero AS "Processo", c.nome AS "Cliente" FROM processo p '
    "JOIN caso k ON k.id = p.caso JOIN cliente c ON c.id = k.cliente"
)
DIAS = 30  # a contar da última visita: endereço em uso não vence, esquecido se fecha sozinho
ACESSO = {"pode": ["dados", "tribunal"], "por_dia": 200, "dias": DIAS}
# lê tudo, com nome e CPF: esquecido, fecha mais cedo
LEVAR = {"pode": ["levar"], "por_dia": 200, "dias": 7}
# a do escritório, fora do servidor. Vale enquanto alguém a faz (R-386)
COPIA = "Cópia de segurança"
COPIAR = {"pode": ["copia"], "por_dia": 20, "dias": 180}
SEM_COPIA = 10  # dias: a cópia é semanal, e uma semana com feriado não é falha
NUNCA_FEITA = 2  # dias entre pedir e a primeira cópia
MAX_PROCESSOS = 1_000
MAX_RECADO = 300
FOLGA = 4  # dias: a visita de quinta e a de segunda, com o fim de semana no meio
ESQUECIDO = 90  # dias depois de vencer: o cartão sai da tela
VISITAS = ("enviou", "visitou", "parou")
_SITE = re.compile(r"(https?://)?((?:[\w-]+\.)+[a-z]{2,})(:\d+)?(/[^\s<>\"']*)?", re.I)


def qual(sistema: str) -> tuple[str, str]:
    """O nome e, se a pessoa colou o endereço do site, onde fica: ela não precisa escolher."""
    sistema = " ".join((sistema or "").split())
    if not sistema:
        raise Invalido("De qual sistema?", "Ex.: Astrea, PJe do TJRN, o sistema do cliente.")
    if site := _SITE.fullmatch(sistema):
        onde = sistema if site[1] else f"https://{sistema}"
        return site[2].lower().removeprefix("www.")[:40], onde[:300]
    if "://" in sistema or re.match(r"(?i)(javascript|data):", sistema):
        raise Invalido("Não entendi o endereço do site.", "Escreva só o nome do sistema.")
    return sistema[:40], ""


def pedido(url: str, sistema: str, onde: str, escritorio: str) -> str:
    """O que a pessoa cola na IA. Serve sozinho: quem só mexe no navegador também consegue."""
    return "\n".join(
        [
            f"Traga para o Têmis os dados do meu escritório ({escritorio}) que estão em {sistema}, "
            "e depois acompanhe o que mudar lá.",
            "",
            f"1. Abra {sistema} no seu navegador{f': {onde}' if onde else ''}. Pediu login? Use a "
            "senha que já está salva nele. Se não houver, peça que eu mesmo entre nessa janela: a "
            "senha nunca passa por esta conversa nem pelo Têmis.",
            "2. Lá, só leia. Não mude, não apague e não envie nada. Não abra intimação nem citação "
            "pendente: abrir pode começar o prazo. Apareceu bloqueio, captcha ou aviso de que "
            "robô não pode? Pare e me conte.",
            f"3. O endereço do Têmis, que diz os campos e como enviar: {url}",
            "   Você só mexe no navegador? Abra-o numa aba e cole a tabela em “Mandar dados”.",
            "4. Na primeira vez, traga tudo, nesta ordem: clientes, processos, prazos em aberto, "
            "tarefas, compromissos e andamentos do último mês. Procure antes “Exportar” ou "
            "“Relatórios”; se não houver, leia as listas até o fim. Mande 5 itens, leia a "
            "resposta, corrija e só então mande todos, no lugar do teste.",
            "5. De cada item, só o que está escrito, com o código que ele tem lá. O que falta fica "
            "em branco: não invente.",
            "6. Nas próximas, traga só o que mudou desde a última visita. O endereço diz quando "
            "foi e de quais processos quero notícia.",
            "7. No fim de toda visita, avise o Têmis nesse mesmo endereço, mesmo sem novidade ou "
            "se não conseguiu entrar. E me diga, em poucas linhas: quantos havia lá, quantos "
            "entram, o que ficou de fora e por quê.",
            "",
            "Você consegue agendar? Repita todo dia útil, às 7h. Não consegue? Faço o pedido "
            "“vê o que mudou” quando eu precisar.",
            "Cadastro e prazo só valem depois que eu conferir em “Trazer ou levar dados”. O "
            "endereço é uma chave: use só para isto e não o passe adiante.",
        ]
    )


def pedido_de_copia(url: str, receita: str, escritorio: str) -> str:
    """Serve para a própria IA da pessoa, se ela mexe no computador, ou para outra que mexa."""
    return "\n".join(
        [
            f"Deixe uma cópia de segurança do meu escritório ({escritorio}) neste computador, "
            "feita sozinha uma vez por semana.",
            "",
            f"1. Leia a receita em {receita}.md e use o script que está nela.",
            f"2. O endereço de onde a cópia sai: {url}",
            "3. Escolha comigo a pasta: neste computador ou num HD externo, onde só eu entro. Não "
            "pode ser uma pasta compartilhada: a cópia tem todos os clientes, também os sigilosos.",
            "4. Pergunte se os documentos do escritório também aparecem numa pasta deste "
            "computador (Google Drive ou OneDrive instalado). Se sim, inclua-a: arquivo apagado "
            "sem querer lá continua na cópia.",
            "5. Rode agora, abra o arquivo que veio e me diga a data e quantos clientes há nele.",
            "6. Agende para uma vez por semana, num horário em que o computador está ligado, e "
            "para rodar assim que ligar, se perder a hora. Confira que ficou agendado.",
            "",
            "Nunca apague cópia antiga sem me perguntar. O endereço é uma chave: guarde só no "
            "arquivo que a receita pede e não o passe adiante.",
        ]
    )


def guia_da_copia(x: Any) -> list[str]:
    return [
        "## Cópia de segurança",
        f"GET {x.base}/copia baixa um .zip com todos os dados do escritório. A receita `copia` "
        "traz o script que guarda, confere e avisa.",
        f"No fim, sempre: POST em {x.base}/visita, em JSON: "
        '`{"situacao": "feita", "recado": "cópia guardada e conferida, 3 MB"}`. Falhou: '
        '`{"situacao": "parou", "recado": "sem espaço no HD"}`. É assim que o escritório sabe se '
        "a cópia parou.",
    ]


def validade(pode: Iterable[str]) -> int:
    if "copia" in pode:
        return COPIAR["dias"]
    return LEVAR["dias"] if "levar" in pode else DIAS


def pedido_de_levar(url: str, sistema: str, onde: str, escritorio: str, cliente: str) -> str:
    """O caminho contrário. O difícil, que é entender o outro sistema, fica com a IA (R-366)."""
    o_que = f"só o que é do cliente {cliente}" if cliente else "os dados do escritório"
    return "\n".join(
        [
            f"Leve do Têmis para {sistema}: {o_que}. Meu escritório é {escritorio}.",
            "",
            f"1. Abra {sistema} no seu navegador{f': {onde}' if onde else ''}. Pediu login? Use a "
            "senha que já está salva nele. Se não houver, peça que eu mesmo entre nessa janela: a "
            "senha nunca passa por esta conversa nem pelo Têmis.",
            "2. Descubra como ele recebe dados: importação por planilha (baixe o modelo, veja "
            "colunas, formatos e o que é obrigatório) ou, se não houver, o formulário de cadastro.",
            f"3. O endereço do Têmis: {url}",
            "   Ele mostra as tabelas e responde a SQL, só leitura. Monte a consulta que devolve "
            "exatamente o que o outro sistema pede, com os nomes de coluna dele. Você só mexe no "
            "navegador? Abra-o numa aba, escreva a consulta e baixe a planilha pronta.",
            "4. Procure lá, pelo CPF ou CNPJ e pelo número do processo, o que já existe: não "
            "repita, não apague e não troque o que alguém escreveu. Diferente nos dois? Me mostre.",
            "5. Antes de gravar lá, me diga quantos de cada entram, 3 exemplos e o que não tem "
            "lugar no outro sistema. Com o meu ok, mande 3, confira na tela e só então o resto. "
            "Aviso automático a cliente: deixe desligado.",
            "6. Prazo vai com a data que está aqui: não recalcule. O que falta fica em branco.",
            "7. No fim, avise o Têmis nesse mesmo endereço, também se não conseguiu, e apague os "
            "arquivos que baixou. Me diga quantos entraram, quantos já estavam lá e o que ficou.",
            "",
            f"Quando eu disser “leva o que mudou para {sistema}”, leve só o que é novo ou mudou "
            "desde a última vez: o endereço diz quando foi.",
            "São dados sigilosos de clientes. Use só para isto. O endereço é uma chave: não o "
            "passe adiante.",
        ]
    )


def guia_de_levar(x: Any, ultima: str, sigilosos: int) -> list[str]:
    """O que a IA precisa para escrever a consulta certa na primeira vez."""
    linhas = [f"## Levar para {x.sistema or 'outro sistema'}"]
    if ultima:
        linhas.append(
            f"Última vez: {dizer_dia(ultima)} ({ultima}). Só o que mudou desde então: "
            f"`WHERE mudada_em >= '{ultima}'`."
        )
    if x.cliente:
        linhas.append(f"Aqui só há o que é do cliente {x.nome_do_cliente}.")
    if sigilosos:
        linhas.append(
            f"Casos sigilosos que não estão aqui: {sigilosos}. Diga à pessoa: esses, só ela leva."
        )
    linhas += [
        "",
        "Pergunte em SQL (SQLite, só SELECT). Nada muda aqui. O formato do outro sistema é você "
        "quem monta: nomes de coluna com AS, datas com strftime, listas com json_each.",
        "```bash",
        f"curl -X POST {x.base}/sql -H 'Content-Type: application/json' -d @- <<'FIM'",
        json.dumps({"formato": "csv", "sql": EXEMPLO_DE_CONSULTA}, ensure_ascii=False),
        "FIM",
        "```",
        "Sem `formato`, volta em JSON: `colunas` e `linhas`. O CSV usa ponto e vírgula e abre no "
        'Excel; o outro sistema quer vírgula, `"separador": ","`. '
        "Só mexe no navegador? A mesma consulta se faz nesta página, aberta numa aba, com "
        "“Baixar planilha”.",
        "",
        "Tabelas. Os campos com nome de tabela (`cliente`, `caso`, `processo`) guardam o `id` "
        "dela; `responsavel`, `controlador`, `quem` e `dono`, o de `equipe`. Datas em AAAA-MM-DD.",
        *leitura_sql.esquema(),
        "`outros` é um JSON com o que a casa anota do jeito dela. Documento é só o link: o arquivo "
        "fica no Drive.",
    ]
    if not x.sistema:
        return linhas
    return [
        *linhas,
        "",
        f"No fim: POST em {x.base}/visita, em JSON: "
        '`{"situacao": "feita", "recado": "12 clientes e 30 processos"}`. Não conseguiu: '
        '`{"situacao": "parou", "recado": "pediu o código do celular"}`.',
    ]


def guia(sistema: str, base: str, ultima: str) -> list[str]:
    """O topo da página que a IA lê a cada visita."""
    quando = (
        f"Última visita: {dizer_dia(ultima)} ({ultima}). Traga só o que mudou desde esse dia."
        if ultima
        else "Primeira visita: traga tudo."
    )
    return [
        f"## Acompanhar {sistema}",
        quando,
        f"1. De quais processos o escritório quer notícia, e o último andamento que ele já tem: "
        f"GET {base}/acompanhar. Os que não estão nesse sistema, ignore.",
        "2. Andamento novo: assunto `movimentacoes`. Publicação ou intimação **já aberta**: "
        "`publicacoes`. Cliente, processo, prazo ou tarefa nova, ou que mudou: veja “Trazer "
        "dados”, abaixo.",
        f"3. Sempre termine com POST em {base}/visita, em JSON: "
        '`{"situacao": "feita", "recado": "2 andamentos novos"}`. Não conseguiu entrar ou ler: '
        '`{"situacao": "parou", "recado": "pediu o código do celular"}`. Sem isso, a pessoa pensa '
        "que não houve novidade.",
        "Só mexe no navegador? Tudo isso se faz nesta página, aberta numa aba.",
    ]


# ---------------------------------------------------------------- o que ela precisa saber


def processos(con: sqlite3.Connection, socio: Ator) -> list[dict[str, str | None]]:
    """Só o número e o dia do último andamento. Sem nome, e nada de caso sigiloso (R-359)."""
    clausula, p = clausula_visivel(socio)
    return [
        dict(x)
        for x in con.execute(
            "SELECT json_extract(n.campos_json, '$.numero') AS numero, (SELECT max(substr(a.data, "
            "1, 10)) FROM andamento a WHERE a.processo_id = n.id) AS ultimo_andamento "
            "FROM nota n LEFT JOIN nota c ON c.id = n.caso_id WHERE n.tipo = 'processo' "
            "AND n.arquivada = 0 AND n.visibilidade = 'escritorio' AND coalesce(c.sigiloso, 0) = 0 "
            "AND coalesce(json_extract(c.campos_json, '$.situacao'), 'ativo') = 'ativo' "
            f"AND json_extract(n.campos_json, '$.numero') IS NOT NULL AND {clausula} "
            "ORDER BY coalesce(ultimo_andamento, ''), numero LIMIT :teto",
            {**p, "teto": MAX_PROCESSOS},
        )
    ]


def ler_visita(situacao: str, recado: str) -> tuple[str, str]:
    """Devolve a ação e o recado, já limpo."""
    recado = " ".join((recado or "").split())[:MAX_RECADO]
    if situacao not in ("feita", "parou"):
        raise Invalido("A `situacao` da visita é feita ou parou.")
    if situacao == "parou" and not recado:
        raise Invalido("Diga em `recado` o que impediu.", "Ex.: pediu o código do celular.")
    return ("visitou" if situacao == "feita" else "parou"), recado


# ---------------------------------------------------------------- em que pé está cada um


def fontes(con: sqlite3.Connection) -> list[dict[str, Any]]:
    """Cada sistema acompanhado, a última notícia e se parou."""
    r = []
    for x in con.execute(
        "SELECT pessoa_id, expira_em, criado_em, json_extract(parametros, '$.sistema') AS sistema, "
        "json_extract(parametros, '$.pode') LIKE '%\"levar\"%' AS leva, "
        "json_extract(parametros, '$.pode') LIKE '%\"copia\"%' AS copia FROM link "
        "WHERE modelo = 'agente' AND revogado_em IS NULL "
        "AND json_extract(parametros, '$.sistema') IS NOT NULL AND expira_em > ? "
        "ORDER BY criado_em DESC, rowid DESC",
        (convites.daqui_a(-timedelta(days=ESQUECIDO)),),
    ).fetchall():
        dias = [
            y["dia"]
            for y in con.execute(
                "SELECT DISTINCT dia FROM ia_uso WHERE pessoa_id = ? AND acao IN "
                "(SELECT value FROM json_each(?)) ORDER BY dia DESC LIMIT 2",
                (x["pessoa_id"], json.dumps(VISITAS)),
            )
        ]
        fim = con.execute(
            "SELECT acao, recado FROM ia_uso WHERE pessoa_id = ? AND acao IN "
            "(SELECT value FROM json_each(?)) ORDER BY id DESC LIMIT 1",
            (x["pessoa_id"], json.dumps(VISITAS)),
        ).fetchone()
        r.append(
            {
                "ia_id": x["pessoa_id"],
                "sistema": x["sistema"],
                "leva": bool(x["leva"]),
                "copia": bool(x["copia"]),
                "vencida": convites.venceu(x["expira_em"]),
                "ultima": dias[0] if dias else "",
                "dito": dizer_dia(dias[0]) if dias else "",
                "recado": (fim["recado"] or "") if fim else "",
                "parou": bool(fim and fim["acao"] == "parou"),
                "sumiu": _sem_copia(dias, x["criado_em"]) if x["copia"] else _sumiu(dias),
            }
        )
    return r


def _sem_copia(dias: list[str], pedida: str) -> bool:
    """Pedida e nunca feita também é falha, e a mais fácil de ninguém ver."""
    ultima, folga = (dias[0], SEM_COPIA) if dias else (local(pedida)[:10], NUNCA_FEITA)
    return hoje() - date.fromisoformat(ultima) > timedelta(days=folga)


def _sumiu(dias: list[str]) -> bool:
    """Só cobra de quem já voltou uma vez, e no ritmo dela: quem vem toda semana não é cobrada todo
    dia, e quem trouxe os dados uma vez só não deve nada (R-361)."""
    if len(dias) < 2:
        return False
    ultima, antes = map(date.fromisoformat, dias)
    return hoje() - ultima > max(timedelta(days=FOLGA), 2 * (ultima - antes))


def alertas(con: sqlite3.Connection) -> list[str]:
    r = []
    for x in fontes(con):
        nome = x["sistema"]
        if x["copia"]:
            if x["parou"]:
                r.append(
                    f"A cópia de segurança no seu computador falhou ({x['dito']}): "
                    f"“{x['recado']}”. Diga à IA que a fez: “confere a cópia de segurança”."
                )
            elif not x["dito"] and x["sumiu"]:
                r.append(
                    "A cópia de segurança no seu computador foi pedida e ainda não foi feita. Diga "
                    "à IA que mexe no computador: “termina a cópia de segurança”. Desistiu? Pare "
                    "em “Trazer ou levar dados”."
                )
            elif x["sumiu"] or x["vencida"]:
                r.append(
                    f"A cópia de segurança no seu computador não é feita desde {x['dito']}. O "
                    "computador ficou desligado? Diga à IA: “confere a cópia de segurança”."
                )
        elif x["leva"]:  # quem leva só vai quando a pessoa pede: o silêncio dela não é falha
            if x["parou"]:
                r.append(
                    f"A IA não conseguiu levar os dados para {nome} ({x['dito']}): "
                    f"“{x['recado']}”. Se for a senha, entre em {nome} no navegador que ela usa e "
                    f"diga a ela: “continua levando para {nome}”."
                )
        elif x["vencida"]:
            if x["sumiu"]:  # veio uma vez só: não deve nada a ninguém
                r.append(
                    f"A IA que trazia notícias de {nome} ficou {DIAS} dias sem vir, e o endereço "
                    "dela venceu. Ainda quer? Abra “Trazer ou levar dados” e toque em “Reabrir”."
                )
        elif x["parou"]:
            r.append(
                f"A IA não conseguiu ler {nome} ({x['dito']}): “{x['recado']}”. Se for a senha, "
                f"entre em {nome} no navegador que ela usa e diga a ela: “vê o que mudou em "
                f"{nome}”."
            )
        elif x["sumiu"]:
            r.append(
                f"Não chega notícia de {nome} desde {dizer_dia(x['ultima'])}. Diga à IA que cuida "
                f"disso: “vê o que mudou em {nome}”. Não precisa mais? Em “Trazer ou "
                "levar dados”, toque em “Parar de acompanhar”."
            )
    return r
