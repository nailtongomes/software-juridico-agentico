"""Da coluna da planilha ao campo do Pauta: destinos possíveis, palpite e limpeza dos valores.

O palpite é por nome de coluna, sem IA: resolve o comum, e a pessoa (ou a IA dela) corrige o
resto. A limpeza recusa o que não entende em vez de adivinhar (R-116).
"""

import re
from datetime import date, datetime
from typing import NamedTuple

from pauta.pessoas import normalizar


class Fora(Exception):
    """A linha não entra. `motivo` agrupa o relatório; `como` diz o que fazer."""

    def __init__(self, motivo: str, como: str = "") -> None:
        super().__init__(motivo)
        self.motivo = motivo
        self.como = como


class Destino(NamedTuple):
    rotulo: str  # como a pessoa vê
    nomes: tuple[str, ...]  # como os sistemas chamam (já normalizados)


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
    },
    "processos": {
        **_PROCESSO,
        **_CLIENTE,
        **_PASTA,
        "caso.titulo": Destino(
            "Nome do caso", ("titulo", "nome do caso", "caso", "titulo do caso")
        ),
        "caso.area": Destino("Área", ("area", "area do direito", "natureza", "area de atuacao")),
        "caso.responsavel": Destino(
            "Advogado responsável",
            ("advogado responsavel", "responsavel", "advogado", "responsavel principal"),
        ),
        "caso.sigiloso": Destino(
            "Sigiloso", ("segredo de justica", "sigiloso", "sigilo", "segredo", "confidencial")
        ),
        "processo.orgao": Destino(
            "Vara, tribunal ou órgão",
            ("vara", "orgao", "orgao julgador", "juizo", "tribunal", "foro", "orgao vara"),
        ),
        "processo.sistema": Destino(
            "Sistema do tribunal", ("sistema", "sistema do tribunal", "sistema eletronico")
        ),
        "processo.situacao": Destino(
            "Situação do processo",
            ("situacao", "status", "situacao do processo", "status processo"),
        ),
        "processo.codigo": Destino(
            "Código do processo no sistema antigo",
            ("id", "codigo", "cod", "id processo", "codigo do processo"),
        ),
    },
    "prazos": {
        "prazo.descricao": Destino(
            "O que fazer",
            ("descricao", "prazo", "tarefa", "atividade", "titulo", "tipo de prazo", "evento"),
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
            ),
        ),
        "prazo.data_interna": Destino(
            "Data interna", ("data interna", "prazo interno", "prazo de seguranca", "data prevista")
        ),
        "prazo.responsavel": Destino(
            "Quem faz", ("responsavel", "advogado responsavel", "advogado", "executor")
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
}
PRINCIPAL = {
    "clientes": "cliente",
    "processos": "processo",
    "prazos": "prazo",
    "tarefas": "tarefa",
    "compromissos": "compromisso",
}
# sem estas colunas, nenhuma linha entra
EXIGE = {
    "clientes": ("cliente.nome",),
    "processos": ("processo.numero", "cliente.nome"),
    "prazos": ("prazo.data_fatal", "processo.numero"),
    "tarefas": ("tarefa.o_que",),
    "compromissos": ("compromisso.o_que", "compromisso.quando"),
}


def _chave(cabecalho: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", normalizar(cabecalho)))


def sugerir(colunas: list[str], assunto: str) -> dict[str, str]:
    """Destino provável de cada coluna. Cada destino é usado uma vez; o resto vira observação."""
    mapa: dict[str, str] = {}
    livres = dict(DESTINOS[assunto])
    chaves = {c: _chave(c) for c in colunas}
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
                mapa[c] = alvo
                del livres[alvo]
                break
    for c in colunas:
        # senha de portal aparece em cadastro antigo: não vai parar no texto de uma nota
        mapa.setdefault(c, IGNORAR if "senha" in chaves[c] else GUARDAR)
    return mapa


def adivinhar_assunto(colunas: list[str], arquivo: str) -> str:
    nome = _chave(arquivo)
    for assunto, pista in (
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
    todas = " | ".join(_chave(c) for c in colunas)
    if re.search(r"fatal|vencimento|prazo", todas):
        return "prazos"
    if re.search(r"compromisso|audiencia|horario|\bhora\b", todas):
        return "compromissos"
    if re.search(r"processo|cnj", todas):
        return "processos"
    return "tarefas" if "tarefa" in todas else "clientes"


# ---------------------------------------------------------------- limpeza dos valores

_ARREDONDADO = re.compile(r"^\d[.,]\d+e\+?\d+$", re.IGNORECASE)
_CNJ = re.compile(r"(?<!\d)\d{7}-?\d{2}\.?\d{4}\.?\d\.?\d{2}\.?\d{4}(?!\d)")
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
    achado = _CNJ.search(texto)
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
