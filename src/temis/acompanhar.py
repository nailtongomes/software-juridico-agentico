"""Sistemas de fora que a IA da pessoa acompanha: Astrea, PJe, o do cliente (R-356 a R-362).

Um pedido só, para trazer tudo e depois o que mudar. A IA entra com o navegador dela, lê e
conta como foi cada visita. O Têmis não entra em lugar nenhum: guarda quando veio notícia e avisa
quando parou.
"""

import json
import re
import sqlite3
from datetime import date, timedelta
from typing import Any

from temis.acesso import Ator, clausula_visivel
from temis.erros import Invalido
from temis.relogio import dizer_dia, hoje

DIAS = 30  # a contar da última visita: endereço em uso não vence, esquecido se fecha sozinho
ACESSO = {"pode": ["dados", "tribunal"], "por_dia": 200, "dias": DIAS}
MAX_PROCESSOS = 1_000
MAX_RECADO = 300
FOLGA = 4  # dias: a visita de quinta e a de segunda, com o fim de semana no meio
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
            "Cadastro e prazo só valem depois que eu conferir em “Trazer dados”. O endereço é uma "
            "chave: use só para isto e não o passe adiante.",
        ]
    )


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
        "`publicacoes`. Cliente, processo, prazo ou tarefa nova, ou que mudou: “Trazer dados”.",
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
        "SELECT pessoa_id, json_extract(parametros, '$.sistema') AS sistema FROM link "
        "WHERE modelo = 'agente' AND revogado_em IS NULL "
        "AND json_extract(parametros, '$.sistema') IS NOT NULL ORDER BY criado_em DESC, rowid DESC"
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
                "ultima": dias[0] if dias else "",
                "dito": dizer_dia(dias[0]) if dias else "",
                "recado": (fim["recado"] or "") if fim else "",
                "parou": bool(fim and fim["acao"] == "parou"),
                "sumiu": _sumiu(dias),
            }
        )
    return r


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
        if x["parou"]:
            r.append(
                f"A IA não conseguiu ler {nome} ({x['dito']}): “{x['recado']}”. Se for a senha, "
                f"entre em {nome} no navegador que ela usa e diga a ela: “vê o que mudou em "
                f"{nome}”."
            )
        elif x["sumiu"]:
            r.append(
                f"Não chega notícia de {nome} desde {dizer_dia(x['ultima'])}. Diga à IA que cuida "
                f"disso: “vê o que mudou em {nome}”. Não precisa mais? Em “Trazer dados”, toque em "
                "“Parar de acompanhar”."
            )
    return r
