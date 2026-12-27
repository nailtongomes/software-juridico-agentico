"""Da coluna da planilha ao campo do Prumo: destinos possíveis, palpite e limpeza dos valores.

O palpite é por nome de coluna, sem IA: resolve o comum, e a pessoa (ou a IA dela) corrige o
resto. A limpeza recusa o que não entende em vez de adivinhar (R-116).
"""

import re
from datetime import date, datetime
from typing import NamedTuple

from prumo.pessoas import normalizar


class Fora(Exception):
    """A linha não entra. `motivo` agrupa o relatório; `como` diz o que fazer."""

    def __init__(self, motivo: str, como: str = "") -> None:
        super().__init__(motivo)
        self.motivo = motivo
        self.como = como


class Destino(NamedTuple):
    rotulo: str  # como a pessoa vê
    nomes: tuple[str, ...]  # como os sistemas chamam (já normalizados)


ENDERECO = re.compile(r"https?://[^\s<>\"']+")
# onde só cabe endereço de internet: "pasta" pode ser um número ou o link do Drive (R-214)
DE_LINK = ("cliente.pasta", "caso.pasta", "contrato.link", "lead.pasta", "conhecimento.link")
CATEGORIAS = ("tese", "estrategia", "modelo", "aprendizado", "pasta")  # de conhecimento

# é a parte contrária só quando outra coluna já diz quem é o cliente
DO_OUTRO_LADO = ("reu", "requerido", "requerida", "reclamado", "reclamada", "executado")
# a coluna chamada "prazo" traz a data ou o que fazer: quem diz é o conteúdo
DE_DATA = ("prazo.data_fatal", "tarefa.ate_quando")
DE_TEXTO = ("prazo.descricao", "tarefa.o_que")
_AMBIGUOS = ("prazo", "proximo prazo")

GUARDAR = "guardar"  # vai para o texto da nota, como observação
IGNORAR = ""

_CLIENTE = {
    "cliente.nome": Destino(
        "Nome do cliente",
        ("nome do cliente", "cliente", "cliente principal", "nome completo", "razao social"),
    ),
    "cliente.cpf_cnpj": Destino(
        "CPF ou CNPJ do cliente",
        ("cpf cnpj", "cpf", "cnpj", "cpf cnpj do cliente", "cpf do cliente", "documento"),
    ),
}
_LINK_DO_CLIENTE = {
    "cliente.pasta": Destino(
        "Link da pasta do cliente",
        ("pasta do cliente", "link da pasta do cliente", "drive do cliente"),
    ),
}
_LINK_DO_CONTRATO = {
    "contrato.link": Destino(
        "Link do contrato de honorários",
        ("contrato de honorarios", "link do contrato", "contrato", "honorarios"),
    ),
}
_PROCESSO = {
    "processo.numero": Destino(
        "Número do processo",
        (
            "numero do processo",
            "numero cnj",
            "cnj",
            "processo",
            "n processo",
            "no processo",
            "num processo",
            "numero processo",
            "numero unificado",
            "numero",
            "autos",
        ),
    ),
}
_PASTA = {
    "caso.codigo": Destino(
        "Pasta ou código do caso", ("pasta", "numero da pasta", "codigo da pasta", "id caso")
    ),
}

DESTINOS: dict[str, dict[str, Destino]] = {
    "clientes": {
        **_CLIENTE,
        "cliente.nome": Destino(
            "Nome do cliente", (*_CLIENTE["cliente.nome"].nomes, "nome", "nome razao social")
        ),
        "cliente.email": Destino("E-mail", ("e mail", "email", "emails")),
        "cliente.telefone": Destino(
            "Telefone", ("telefone", "celular", "whatsapp", "fone", "telefone celular")
        ),
        "cliente.responsavel": Destino(
            "Quem cuida do cliente", ("responsavel", "advogado responsavel", "advogado")
        ),
        "cliente.codigo": Destino(
            "Código do cliente no sistema antigo", ("id", "codigo", "cod", "codigo do cliente")
        ),
        "cliente.pasta": Destino(
            "Link da pasta do cliente",
            (*_LINK_DO_CLIENTE["cliente.pasta"].nomes, "link da pasta", "pasta", "drive", "link"),
        ),
        **_LINK_DO_CONTRATO,
    },
    "leads": {
        "lead.nome": Destino(
            "Nome do possível cliente",
            ("nome", "possivel cliente", "nome do cliente", "cliente", "lead", "interessado"),
        ),
        "lead.contato": Destino("Telefone", ("telefone", "celular", "whatsapp", "contato", "fone")),
        "lead.email": Destino("E-mail", ("e mail", "email", "emails")),
        "lead.canal": Destino(
            "Por onde chegou",
            ("origem", "canal", "por onde chegou", "como chegou", "como conheceu", "indicacao"),
        ),
        "lead.interesse": Destino(
            "O que procura",
            ("interesse", "o que procura", "assunto", "demanda", "area", "servico", "caso"),
        ),
        "lead.etapa": Destino("Em que pé está", ("etapa", "fase", "situacao", "status")),
        "lead.responsavel": Destino(
            "Quem conduz a conversa",
            ("responsavel", "advogado responsavel", "advogado", "atendente"),
        ),
        "lead.participantes": Destino(
            "Quem mais acompanha", ("participantes", "quem acompanha", "outros advogados")
        ),
        "lead.pasta": Destino("Link da pasta", ("pasta", "link da pasta", "drive", "link")),
        "lead.codigo": Destino("Código no sistema antigo", ("id", "codigo", "cod")),
    },
    "processos": {
        **_PROCESSO,
        **_CLIENTE,
        **_PASTA,
        **_LINK_DO_CLIENTE,
        "caso.pasta": Destino(
            "Link da pasta do caso",
            ("pasta do caso", "link da pasta", "pasta", "link do drive", "drive", "link"),
        ),
        **_LINK_DO_CONTRATO,
        "caso.titulo": Destino(
            "Nome do caso", ("titulo", "nome do caso", "caso", "titulo do caso")
        ),
        "caso.parte_contraria": Destino(
            "Parte contrária",
            (
                *("parte contraria", "parte adversa", "contrario", "contra", "adverso"),
                "adversa",
                *("ex adverso", *DO_OUTRO_LADO),
            ),
        ),
        "caso.area": Destino(
            "Área",
            (
                *("area", "area do direito", "natureza", "area de atuacao", "materia"),
                *("tipo de acao", "tipo da acao", "acao"),
            ),
        ),
        "caso.responsavel": Destino(
            "Advogado responsável",
            (
                *("advogado responsavel", "responsavel", "advogado", "responsavel principal"),
                *("resp", "adv"),
            ),
        ),
        "caso.participantes": Destino(
            "Outros advogados do caso",
            ("quem acompanha", "participantes", "outros advogados", "equipe do caso"),
        ),
        "caso.sigiloso": Destino(
            "Sigiloso", ("segredo de justica", "sigiloso", "sigilo", "segredo", "confidencial")
        ),
        "processo.orgao": Destino(
            "Vara, tribunal ou órgão",
            ("vara", "orgao", "orgao julgador", "juizo", "tribunal", "foro", "orgao vara"),
        ),
        "processo.classe": Destino(
            "Classe do processo", ("classe", "classe processual", "classe judicial")
        ),
        "processo.assunto": Destino(
            "Assunto do processo", ("assunto", "assuntos", "assunto principal")
        ),
        "processo.valor_da_causa": Destino(
            "Valor da causa", ("valor da causa", "valor da acao", "valor causa", "vlr causa")
        ),
        "processo.ajuizado_em": Destino(
            "Data do ajuizamento",
            (
                "ajuizado em",
                "ajuizamento",
                "data do ajuizamento",
                "data de ajuizamento",
                "distribuido em",
                "distribuicao",
                "data da distribuicao",
                "data de distribuicao",
            ),
        ),
        "processo.sistema": Destino(
            "Sistema do tribunal", ("sistema", "sistema do tribunal", "sistema eletronico")
        ),
        "processo.situacao": Destino(
            "Situação do processo",
            ("situacao", "status", "situacao do processo", "status processo"),
        ),
        # a planilha única do escritório pequeno: o próximo prazo na linha do processo (R-273)
        "prazo.data_fatal": Destino(
            "Data do próximo prazo",
            (
                *("proximo prazo", "prazo fatal", "data fatal", "data do prazo", "fatal"),
                *("vencimento", "data limite", "prazo"),
            ),
        ),
        "prazo.descricao": Destino(
            "O que fazer no próximo prazo",
            (
                *("o que fazer", "providencia", "proxima providencia", "pendencia", "tarefa"),
                *("proximo passo", "descricao do prazo", "tipo de prazo", "proximo prazo", "prazo"),
            ),
        ),
        "processo.codigo": Destino(
            "Código do processo no sistema antigo",
            ("id", "codigo", "cod", "id processo", "codigo do processo"),
        ),
    },
    "prazos": {
        "prazo.descricao": Destino(
            "O que fazer",
            (
                *("descricao", "prazo", "tarefa", "atividade", "titulo", "tipo de prazo", "evento"),
                *("o que fazer", "providencia", "pendencia"),
            ),
        ),
        "prazo.data_fatal": Destino(
            "Data fatal",
            (
                "data fatal",
                "prazo fatal",
                "fatal",
                "data do prazo",
                "data final",
                "vencimento",
                "data de vencimento",
                "data limite",
                "data",
                "proximo prazo",
                "prazo",
            ),
        ),
        "prazo.data_interna": Destino(
            "Data interna", ("data interna", "prazo interno", "prazo de seguranca", "data prevista")
        ),
        "prazo.responsavel": Destino(
            "Quem faz", ("responsavel", "advogado responsavel", "advogado", "executor", "resp")
        ),
        "prazo.situacao": Destino(
            "Situação do prazo", ("situacao", "status", "concluido", "cumprido", "status do prazo")
        ),
        "prazo.codigo": Destino(
            "Código do prazo no sistema antigo", ("id", "codigo", "cod", "id prazo")
        ),
        **_PROCESSO,
        **_CLIENTE,
    },
    "tarefas": {
        "tarefa.o_que": Destino(
            "O que fazer", ("tarefa", "descricao", "atividade", "titulo", "assunto")
        ),
        "tarefa.quem": Destino("Quem faz", ("responsavel", "executor", "advogado", "quem")),
        "tarefa.ate_quando": Destino(
            "Até quando", ("data limite", "prazo", "vencimento", "data", "data final", "ate quando")
        ),
        "tarefa.situacao": Destino("Situação", ("situacao", "status", "concluida", "concluido")),
        "tarefa.codigo": Destino("Código no sistema antigo", ("id", "codigo", "cod", "id tarefa")),
        **_PROCESSO,
    },
    "compromissos": {
        "compromisso.o_que": Destino(
            "O que é", ("compromisso", "descricao", "titulo", "assunto", "evento")
        ),
        "compromisso.quando": Destino(
            "Dia (com ou sem hora)", ("data", "data e hora", "data hora", "inicio", "quando")
        ),
        "compromisso.hora": Destino("Hora", ("hora", "horario", "hora inicio", "hora inicial")),
        "compromisso.dono": Destino(
            "De quem é", ("responsavel", "advogado", "participante", "dono", "advogado responsavel")
        ),
        "compromisso.tipo": Destino("Tipo", ("tipo", "tipo de compromisso", "tipo de evento")),
        "compromisso.local": Destino("Local", ("local", "endereco", "sala", "link")),
        "compromisso.codigo": Destino(
            "Código no sistema antigo", ("id", "codigo", "cod", "id compromisso")
        ),
        **_PROCESSO,
    },
    "conhecimento": {
        "conhecimento.titulo": Destino("Título", ("titulo", "nome", "assunto", "tese")),
        "conhecimento.categoria": Destino(
            "Tese, estratégia, modelo, aprendizado ou pasta", ("categoria", "tipo")
        ),
        "conhecimento.area": Destino("Área", ("area", "area do direito")),
        "conhecimento.texto": Destino("Texto", ("texto", "conteudo", "resumo", "descricao")),
        "conhecimento.link": Destino("Link do arquivo ou da pasta", ("link", "arquivo", "drive")),
        "conhecimento.codigo": Destino("Código no sistema antigo", ("id", "codigo", "cod")),
    },
    "feriados": {
        "feriado.data": Destino(
            "Dia", ("data", "dia", "data inicial", "data de inicio", "inicio", "de")
        ),
        "feriado.ate": Destino(
            "Último dia, se for um período", ("ate", "data final", "data de fim", "fim", "termino")
        ),
        "feriado.nome": Destino(
            "Nome do feriado", ("nome", "feriado", "descricao", "motivo", "evento", "suspensao")
        ),
        "feriado.tribunal": Destino("Tribunal", ("tribunal", "orgao", "justica")),
        "feriado.comarca": Destino("Comarca", ("comarca", "cidade", "municipio", "foro")),
    },
}
PRINCIPAL = {
    "clientes": "cliente",
    "leads": "lead",
    "processos": "processo",
    "prazos": "prazo",
    "tarefas": "tarefa",
    "compromissos": "compromisso",
    "conhecimento": "conhecimento",
    "feriados": "feriado",
}
# sem estas colunas, nenhuma linha entra
# como a pessoa lê
ASSUNTOS = {**{a: a for a in PRINCIPAL}, "leads": "possíveis clientes"}
EXIGE = {
    "clientes": ("cliente.nome",),
    "leads": ("lead.nome",),
    "processos": ("processo.numero",),  # sem o cliente, completa o que já está aqui (R-261)
    "prazos": ("prazo.data_fatal", "processo.numero"),
    "tarefas": ("tarefa.o_que",),
    "compromissos": ("compromisso.o_que", "compromisso.quando"),
    "conhecimento": ("conhecimento.titulo",),
    "feriados": ("feriado.nome", "feriado.data"),
}


def chave(cabecalho: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", normalizar(cabecalho)))


_SEGREDO = {"senha", "senhas", "password", "passwd", "pwd", "token", "cookie", "cookies", "pfx"}


def e_segredo(nome: str) -> bool:
    """ "senha_pje", "accessToken": credencial de tribunal nunca entra (R-336)."""
    palavras = set(chave(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", nome)).split())
    return bool(palavras & _SEGREDO) or "senha" in chave(nome)


def com_links(colunas: list[str], linhas: list[list[str]]) -> set[str]:
    """As colunas em que quase tudo o que está preenchido é endereço."""
    r = set()
    for i, c in enumerate(colunas):
        cheias = [v[i] for v in linhas if v[i]]
        if cheias and sum(1 for x in cheias if ENDERECO.search(x)) * 2 > len(cheias):
            r.add(c)
    return r


def com_datas(colunas: list[str], linhas: list[list[str]]) -> set[str]:
    """As colunas em que quase tudo o que está preenchido começa por uma data."""
    r = set()
    for i, c in enumerate(colunas):
        cheias = [v[i] for v in linhas if v[i]]
        if cheias and sum(1 for x in cheias if _BR.match(x) or _ISO.match(x)) * 2 > len(cheias):
            r.add(c)
    return r


def _do_outro_advogado(chave: str) -> bool:
    """ "Advogado da parte contrária" não é da casa, nem é a parte."""
    return bool(re.search(r"\badv\w*\b.*\b(?:contrari|advers|outra parte)", chave))


def sugerir(colunas: list[str], assunto: str, linhas: list[list[str]] = ()) -> dict[str, str]:
    """Destino provável de cada coluna. Cada destino é usado uma vez; o resto vira observação.

    O conteúdo desempata o nome: "pasta" é número ou Drive, "prazo" é data ou texto."""
    links, datas = com_links(colunas, linhas), com_datas(colunas, linhas)
    mapa: dict[str, str] = {}
    livres = dict(DESTINOS[assunto])
    chaves = {c: chave(c) for c in colunas}
    for c in colunas:  # quem já escreveu o destino não precisa de palpite
        if c in livres:
            mapa[c] = c
            del livres[c]
    # os nomes vão do mais certo ao mais vago: "número do processo" ganha de "número"
    ordem = sorted(
        (
            (posicao, alvo, nome)
            for alvo, d in livres.items()
            for posicao, nome in enumerate(d.nomes)
        ),
        key=lambda x: x[0],
    )
    for exato in (True, False):
        for _, alvo, nome in ordem:
            if alvo not in livres or (not exato and len(nome) < 5):
                continue
            for c in colunas:
                palavras = f" {chaves[c]} "
                if c in mapa or not (chaves[c] == nome if exato else f" {nome} " in palavras):
                    continue
                if (alvo in DE_LINK) != (c in links) and alvo != "compromisso.local":
                    continue
                if alvo in DE_TEXTO and c in datas:
                    continue
                if alvo in DE_DATA and nome in _AMBIGUOS and c not in datas:
                    continue
                if _do_outro_advogado(chaves[c]):
                    continue
                mapa[c] = alvo
                del livres[alvo]
                break
    if "cliente.cpf_cnpj" in mapa.values() and "cliente.nome" in livres:
        # "Nome", sozinho, pode ser de qualquer um; ao lado do CPF do cliente, é o cliente
        nome = next((c for c in colunas if chaves[c] in ("nome", "nomes") and c not in mapa), None)
        if nome:
            mapa[nome] = "cliente.nome"
            del livres["cliente.nome"]
    contraria = next((c for c, d in mapa.items() if d == "caso.parte_contraria"), None)
    sem_cliente = contraria and "cliente.nome" not in mapa.values()
    if sem_cliente and any(f" {x} " in f" {chaves[contraria]} " for x in DO_OUTRO_LADO):
        del mapa[contraria]  # o cliente pode ser justamente o réu
    for c in colunas:
        mapa.setdefault(c, GUARDAR)
    return mapa


def adivinhar_assunto(colunas: list[str], arquivo: str) -> str:
    nome = chave(arquivo)
    for assunto, pista in (
        ("conhecimento", "conhecimento"),
        ("feriados", "feriado"),
        ("feriados", "suspens"),
        ("leads", "lead"),
        ("leads", "possive"),
        ("leads", "prospec"),
        ("leads", "proposta"),
        ("prazos", "prazo"),
        ("compromissos", "compromisso"),
        ("compromissos", "agenda"),
        ("compromissos", "audiencia"),
        ("tarefas", "tarefa"),
        ("processos", "processo"),
        ("clientes", "cliente"),
    ):
        if pista in nome:
            return assunto
    todas = " | ".join(chave(c) for c in colunas)
    if "feriado" in todas:
        return "feriados"
    com_prazo = re.search(r"fatal|vencimento|prazo", todas)
    do_caso = re.search(r"\b(?:vara|acao|area|juizo|orgao|classe|contrari[oa]|advers[oa])\b", todas)
    if com_prazo and not do_caso:
        return "prazos"
    if re.search(r"compromisso|audiencia|horario|\bhora\b", todas):
        return "compromissos"
    if re.search(r"processo|cnj", todas):
        return "processos"
    if re.search(r"\blead|possivel cliente|interess|prospec|\bfunil\b|proposta", todas):
        return "leads"
    if re.search(r"\b(?:vara|acao|contrari[oa]|advers[oa])\b", todas):
        return "processos"  # sem número ainda: entra o caso (R-273)
    return "tarefas" if "tarefa" in todas else "clientes"


# ---------------------------------------------------------------- limpeza dos valores

_ARREDONDADO = re.compile(r"^\d[.,]\d+e\+?\d+$", re.IGNORECASE)
CNJ = re.compile(r"(?<!\d)\d{7}-?\d{2}\.?\d{4}\.?\d\.?\d{2}\.?\d{4}(?!\d)")
_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?")
_BR = re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})(?!\d)(?:\D+(\d{1,2})[:h](\d{2}))?")


def digitos(texto: str | None) -> str:
    return re.sub(r"\D", "", texto or "")


def cnj_confere(d: str) -> bool:
    return len(d) == 20 and int(d[:7] + d[9:] + d[7:9]) % 97 == 1


def numero_do_processo(texto: str) -> tuple[str, bool]:
    """(número no formato do CNJ, dígito confere). Número administrativo fica como está."""
    if _ARREDONDADO.match(texto):
        raise Fora(
            "O Excel arredondou o número do processo",
            "No sistema antigo, exporte em CSV, ou formate a coluna como texto antes de colar.",
        )
    achado = CNJ.search(texto)
    d = digitos(achado.group()) if achado else ""
    if not d and texto.isdigit() and 17 <= len(texto) < 20 and cnj_confere(texto.zfill(20)):
        d = texto.zfill(20)  # a planilha comeu os zeros da esquerda
    if not d:
        return texto, True
    return f"{d[:7]}-{d[7:9]}.{d[9:13]}.{d[13]}.{d[14:16]}.{d[16:]}", cnj_confere(d)


def _dv(base: str, pesos: list[int]) -> str:
    # ord(c) - 48 serve ao CNPJ com letras (desde julho de 2026) e dá o próprio dígito nos demais
    resto = sum((ord(c) - 48) * p for c, p in zip(base, pesos, strict=True)) % 11
    return "0" if resto < 2 else str(11 - resto)


def cpf_cnpj(texto: str) -> str | None:
    """No formato usual, ou None se não confere."""
    d = re.sub(r"[^0-9A-Z]", "", texto.upper())
    for tamanho in (11, 14):
        x = d.zfill(tamanho) if d.isdigit() and tamanho - 3 <= len(d) else d
        if len(x) != tamanho or len(set(x)) == 1:
            continue
        if tamanho == 11 and x.isdigit():
            a = _dv(x[:9], list(range(10, 1, -1)))
            if x[9:] == a + _dv(x[:9] + a, list(range(11, 1, -1))):
                return f"{x[:3]}.{x[3:6]}.{x[6:9]}-{x[9:]}"
        if tamanho == 14:
            pesos = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
            a = _dv(x[:12], pesos)
            if x[12:] == a + _dv(x[:12] + a, [6, *pesos]):
                return f"{x[:2]}.{x[2:5]}.{x[5:8]}/{x[8:12]}-{x[12:]}"
    return None


def mes_antes_do_dia(valores: list[str]) -> bool:
    """A coluna está em mês/dia/ano? Um só valor impossível em dia/mês condena a coluna: os outros
    entrariam com dia e mês trocados, sem ninguém perceber."""
    return any((m := _BR.match(v)) and int(m[2]) > 12 >= int(m[1]) for v in valores)


def data_e_hora(texto: str) -> tuple[str, str | None]:
    """(AAAA-MM-DD, HH:MM ou None), lendo dia/mês/ano."""
    try:
        if m := _ISO.match(texto):
            d = date(int(m[1]), int(m[2]), int(m[3]))
        elif m := _BR.match(texto):
            ano = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
            d = date(ano, int(m[2]), int(m[1]))
        else:
            raise ValueError
        if not 1950 <= d.year <= 2100:
            raise ValueError
        hora = hora_do_dia(f"{m[4]}:{m[5]}") if m[4] else None
    except ValueError:
        raise Fora("Data que não entendi", "Use dia/mês/ano, como 31/03/2026.") from None
    return d.isoformat(), hora


def hora_do_dia(texto: str) -> str:
    if m := re.search(r"(\d{1,2})\s*[:h]\s*(\d{2})?", texto.lower()):
        try:
            return datetime(2000, 1, 1, int(m[1]), int(m[2] or 0)).strftime("%H:%M")
        except ValueError:
            pass
    raise Fora("Hora que não entendi", "Use 14:30.")


def sim(texto: str) -> bool:
    t = normalizar(texto)
    return t in ("s", "sim", "x", "1", "true", "yes") or t.startswith(("segredo", "sigilos"))


def situacao_do_processo(texto: str) -> str | None:
    t = normalizar(texto)
    for pista, valor in (
        ("inativ", "arquivado"),
        ("arquiv", "arquivado"),
        ("baixad", "arquivado"),
        ("encerr", "encerrado"),
        ("finaliz", "encerrado"),
        ("extint", "encerrado"),
        ("suspen", "suspenso"),
        ("sobrest", "suspenso"),
        ("ativ", "ativo"),
        ("andamento", "ativo"),
        ("tramit", "ativo"),
    ):
        if pista in t:
            return valor
    return None


def ja_encerrado(texto: str) -> bool | None:
    """Prazo ou tarefa já resolvidos lá? None: não entendi (e a dúvida conta como aberto)."""
    t = normalizar(texto)
    if not t or t in ("n", "nao", "0", "false") or t.startswith(("nao ", "em ", "a ")):
        return False
    if re.search(r"penden|abert|atras|vencid|aguard|andamento|inici|parcial", t):
        return False
    if t in ("s", "sim", "x", "1", "true") or re.search(
        r"^(cumprid|conclu|realizad|finaliz|feit|baixad|cancelad|encerrad|dispensad|protocolad)", t
    ):
        return True
    return None


_TEM_HORA_MARCADA = re.compile(r"^(?:\W*)(?:audienci|perici|sessao de julg|sustentacao oral)")


def e_compromisso(texto: str) -> bool:
    """ "Audiência às 10h" na coluna de prazo: é hora marcada, e não peça a protocolar (R-381)."""
    return bool(_TEM_HORA_MARCADA.match(normalizar(texto)))


def tipo_de_compromisso(texto: str) -> str:
    t = normalizar(texto)
    for pista, valor in (
        ("audi", "audiencia"),
        ("reuni", "reuniao"),
        ("peric", "pericia"),
        ("atend", "atendimento"),
    ):
        if pista in t:
            return valor
    return "outro"


def tribunal(texto: str) -> str | None:
    """ "TRT da 21ª Região", "TRT-21", "tjrn": a sigla que o feriado usa. Vazio vale para todos."""
    t = normalizar(texto).upper()
    if m := re.search(r"\b(TRT|TRF)\D*0*(\d{1,2})(?!\d)", t):
        return m[1] + m[2]
    m = re.search(r"\b(TJDFT|TJ[A-Z]{2}|TRE-?[A-Z]{2}|STF|STJ|TST)\b", t)
    return m[1].replace("-", "") if m else None


def endereco(texto: str) -> str | None:
    m = ENDERECO.search(texto)
    return m[0].rstrip(".,;)") if m else None


def canal(texto: str) -> str:
    t = normalizar(texto)
    for pista, valor in (
        ("indica", "indicacao"),
        ("site", "site"),
        ("google", "site"),
        ("formulario", "site"),
        ("insta", "redes_sociais"),
        ("face", "redes_sociais"),
        ("rede", "redes_sociais"),
        ("linkedin", "redes_sociais"),
        ("tiktok", "redes_sociais"),
    ):
        if pista in t:
            return valor
    return "outro"


def etapa(texto: str) -> str | None:
    """Em que pé está a conversa. None: não entendi (e a dúvida conta como novo)."""
    t = normalizar(texto)
    for pista, valor in (
        ("nao fech", "perdido"),
        ("perd", "perdido"),
        ("desist", "perdido"),
        ("recus", "perdido"),
        ("sem interesse", "perdido"),
        ("propost", "proposta_enviada"),
        ("orcamento", "proposta_enviada"),
        ("aguardando", "proposta_enviada"),
        ("fech", "virou_cliente"),
        ("ganh", "virou_cliente"),
        ("contratad", "virou_cliente"),
        ("virou", "virou_cliente"),
        ("conversa", "em_conversa"),
        ("contat", "em_conversa"),
        ("atend", "em_conversa"),
        ("negoci", "em_conversa"),
        ("reuni", "em_conversa"),
        ("andamento", "em_conversa"),
        ("nov", "novo"),
        ("abert", "novo"),
    ):
        if pista in t:
            return valor
    return None
