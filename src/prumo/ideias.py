"""O que dá para pedir ao Prumo: muita gente não sabe, e não vai perguntar (R-363, R-364).

Cada ideia é uma frase que a pessoa pode dizer à IA dela, com o ganho em português comum. Some da
sugestão da semana quando o escritório já faz. O texto é um só para a tela, a conversa e a wiki.
"""

import sqlite3
from typing import Any, NamedTuple

from prumo.acesso import Ator, clausula_visivel
from prumo.relogio import hoje

TODOS = ("socio", "advogado", "controladoria", "secretaria", "estagiario")
NA_CONVERSA = (0, 3)  # segunda e quinta: mais que isso vira propaganda


class Ideia(NamedTuple):
    id: str
    dor: str
    frase: str
    ganho: str
    pagina: str  # a página da wiki que conduz
    papeis: tuple[str, ...] = TODOS
    falta: str = ""  # SQL: verdadeiro enquanto o escritório ainda não faz. Vazio: sempre serve


def _nenhuma(tipo: str, mais: str = "1") -> str:
    return f"NOT EXISTS (SELECT 1 FROM nota n WHERE n.tipo = '{tipo}' AND {mais} AND {{visivel}})"


def _ha(tipo: str) -> str:
    return (
        f"EXISTS (SELECT 1 FROM nota n WHERE n.tipo = '{tipo}' AND n.arquivada = 0 AND {{visivel}})"
    )


CUIDAM = ("socio", "advogado")
CONTROLAM = ("socio", "controladoria")
IDEIAS = (
    Ideia(
        "dia",
        "Não perder prazo",
        "Todo dia útil, às 8h, me diga o que eu tenho para hoje",
        "Você começa o dia sabendo o que vence, sem abrir sistema nenhum.",
        "rotina",
        falta="NOT EXISTS (SELECT 1 FROM canal WHERE pessoa_id = :eu AND resumo IS NOT NULL)",
    ),
    Ideia(
        "sentenca",
        "Não perder prazo",
        "Quando sair sentença, abre uma tarefa para avaliar o recurso",
        "Ninguém precisa lembrar: a publicação chega e o trabalho já está com alguém.",
        "automatizar",
        ("socio", "advogado", "controladoria"),
        "NOT EXISTS (SELECT 1 FROM fluxo WHERE ativo = 1 AND criado_por IS NOT NULL)",
    ),
    Ideia(
        "radar",
        "Não perder prazo",
        "Me avisa se aparecer ação nova contra a empresa que eu defendo",
        "Você conta ao cliente antes de a citação chegar.",
        "reu",
        CUIDAM,
        _ha("cliente")
        + " AND "
        + _nenhuma("cliente", "json_array_length(n.campos_json, '$.radar') > 0"),
    ),
    Ideia(
        "outro-sistema",
        "Parar de digitar",
        "Traz meus dados do Astrea e acompanha o que mudar lá",
        "Uma IA entra no outro sistema e copia por você. Serve para o do cliente e o do tribunal.",
        "base",
        ("socio",),
        "NOT EXISTS (SELECT 1 FROM link WHERE modelo = 'agente' AND revogado_em IS NULL "
        "AND json_extract(parametros, '$.sistema') IS NOT NULL)",
    ),
    Ideia(
        "levar",
        "Parar de digitar",
        "Leva os casos deste cliente para o sistema dele",
        "A IA descobre o formato e lança lá, com o seu ok. Você não digita duas vezes.",
        "levar",
        ("socio",),
        _ha("caso")
        + " AND NOT EXISTS (SELECT 1 FROM link WHERE modelo = 'agente' AND revogado_em IS NULL "
        "AND json_extract(parametros, '$.pode') LIKE '%\"levar\"%')",
    ),
    Ideia(
        "print",
        "Parar de digitar",
        "Lê este print e cadastra o que ainda não está no Prumo",
        "Foto, PDF ou conversa do WhatsApp viram cliente, tarefa ou compromisso.",
        "base",
        ("socio", "advogado", "controladoria", "secretaria"),
    ),
    Ideia(
        "minuta",
        "Parar de digitar",
        "Escreve a minuta desta tarefa, no jeito do escritório",
        "Você parte de um rascunho com os dados do caso, e só corrige.",
        "trabalho",
        ("socio", "advogado", "estagiario"),
        _ha("tarefa"),
    ),
    Ideia(
        "fora",
        "Parar de digitar",
        "Leva minhas tarefas para outra IA fazer e me diz quando voltar",
        "Vai sem o nome do cliente. O que ficar pronto volta, e você confere.",
        "agentes",
        ("socio", "advogado", "estagiario"),
        "NOT EXISTS (SELECT 1 FROM link WHERE modelo = 'fora' AND pessoa_id = :eu) AND "
        + _ha("tarefa"),
    ),
    Ideia(
        "gratuitas",
        "Parar de digitar",
        "Que ferramenta gratuita me ajuda com isto?",
        "Transcrever áudio, assinar, conferir assinatura, digitalizar: sem pagar.",
        "receitas",
    ),
    Ideia(
        "modelo",
        "Parar de digitar",
        "Guarda esta petição como modelo",
        "A próxima parecida já começa por ela, para você e para a equipe.",
        "drive",
        CUIDAM,
        _nenhuma("conhecimento", "json_extract(n.campos_json, '$.categoria') = 'modelo'"),
    ),
    Ideia(
        "noticia",
        "Cliente bem atendido",
        "Quais clientes estão há 30 dias sem notícia? Escreve uma para cada",
        "O cliente recebe antes de ligar perguntando. Você lê e aprova.",
        "clientes",
        CUIDAM,
        _ha("caso"),
    ),
    Ideia(
        "documentos",
        "Cliente bem atendido",
        "O que cada cliente ainda precisa me mandar?",
        "Uma lista só, com quem já foi cobrado e quando.",
        "clientes",
        ("socio", "advogado", "secretaria"),
        _ha("caso"),
    ),
    Ideia(
        "reuniao",
        "Cliente bem atendido",
        "Me resume este caso em cinco linhas, para eu ler antes da reunião",
        "Onde parou, o que vem e o que o cliente deve perguntar.",
        "clientes",
        falta=_ha("caso"),
    ),
    Ideia(
        "parado",
        "Equipe",
        "Onde o trabalho está parado, e há quanto tempo?",
        "Mostra se falta alguém começar, conferir ou protocolar.",
        "painel",
        CONTROLAM,
        _ha("tarefa"),
    ),
    Ideia(
        "ferias",
        "Equipe",
        "Vou viajar do dia 10 ao dia 20: quem pode cobrir os meus prazos?",
        "Quem cobre vê tudo nas datas certas, e quem for marcar com você é avisado.",
        "colegas",
    ),
    Ideia(
        "quem-sabe",
        "Equipe",
        "Quem aqui já trabalhou num caso parecido com este?",
        "Acha o colega e a tese que o escritório já usou.",
        "colegas",
        falta=_ha("caso"),
    ),
    Ideia(
        "receita",
        "Equipe",
        "Guarda como resolvemos isto, para os colegas usarem",
        "Da próxima vez, ninguém começa do zero.",
        "receitas",
        falta=_nenhuma("orientacao", "json_extract(n.campos_json, '$.assunto') LIKE 'receita-%'"),
    ),
    Ideia(
        "equipe-de-ias",
        "Equipe",
        "Que IAs eu devo montar para cuidar do escritório?",
        "Uma para cada trabalho, com a rotina pronta para colar.",
        "receitas",
        CONTROLAM,
    ),
    Ideia(
        "exige",
        "Dinheiro",
        "Quais clientes dão mais trabalho, e quanto cada um paga?",
        "Você vê qual contrato precisa ser renegociado.",
        "painel",
        ("socio",),
        _ha("contrato"),
    ),
    Ideia(
        "contratos",
        "Dinheiro",
        "Quais clientes estão sem contrato de honorários?",
        "Trabalho sem contrato aparece antes de virar discussão.",
        "drive",
        ("socio",),
        _ha("caso"),
    ),
    Ideia(
        "mes",
        "Dinheiro",
        "Monta o relatório do que fizemos este mês",
        "Pronto para imprimir, mandar ao cliente ou levar à reunião de sócios.",
        "painel",
        CONTROLAM,
        _ha("caso"),
    ),
    Ideia(
        "dinheiro-parado",
        "Dinheiro",
        "Toda segunda, veja que dinheiro está parado no escritório",
        "Alvará, repasse, contrato sem assinar e proposta sem resposta, numa lista só.",
        "receita-dinheiro-parado",
        ("socio",),
        _ha("caso"),
    ),
    Ideia(
        "perfil",
        "Dinheiro",
        "Publica o meu perfil para eu pegar audiências de outros escritórios",
        "Outros advogados acham você pela cidade e pelo serviço.",
        "receita-correspondente",
        CUIDAM,
        "EXISTS (SELECT 1 FROM casa WHERE codigo != '')",  # a rede é de quem tem vizinhos
    ),
    Ideia(
        "correspondente",
        "Equipe",
        "Acha alguém para fazer uma audiência em outra cidade",
        "Primeiro quem já trabalhou com vocês; depois, quem se ofereceu na rede.",
        "receita-correspondente",
        falta=_ha("caso"),
    ),
)


def do_papel(papel: str) -> list[Ideia]:
    return [x for x in IDEIAS if papel in x.papeis]


def por_dor(papel: str) -> dict[str, list[Ideia]]:
    r: dict[str, list[Ideia]] = {}
    for x in do_papel(papel):
        r.setdefault(x.dor, []).append(x)
    return r


def da_semana(con: sqlite3.Connection, ator: Ator) -> dict[str, Any] | None:
    """Uma só, que muda toda semana e que o escritório ainda não usa."""
    clausula, p = clausula_visivel(ator)
    servem = [
        x
        for x in do_papel(ator.papel)
        if not x.falta
        or con.execute(
            f"SELECT {x.falta.replace('{visivel}', clausula)} AS sim", {**p, "eu": ator.pessoa_id}
        ).fetchone()["sim"]
    ]
    if not servem or ator.escopo != "total":
        return None
    dia = hoje()
    x = servem[(dia.toordinal() - dia.weekday()) // 7 % len(servem)]
    return {**x._asdict(), "na_conversa": dia.weekday() in NA_CONVERSA}


def dizer(papel: str) -> str:
    """A lista para a página da wiki."""
    linhas = []
    for dor, itens in por_dor(papel).items():
        linhas += [f"**{dor}**", *(f"- “{x.frase}”: `{x.pagina}`" for x in itens)]
    return "\n".join(linhas)
