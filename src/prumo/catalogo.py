"""Catálogo de tipos: cada tipo é um JSON Schema versionado em `tipos/`.

Metadados próprios (prefixo `x-`):
- `x-prefixo`: prefixo do id (ex.: `caso` → `caso_7f3a9c21`);
- `x-titulo`: modelo do título a partir dos campos (ex.: `"Prazo: {descricao}"`);
- `x-ref` (num campo): o campo aponta para outra nota daquele tipo, para `"*"` (qualquer nota)
  ou para `"pessoa"` (alguém da equipe). Gera vínculo automático;
- `x-protegidos`: campos de estado que só mudam por ferramenta específica (R-92);
  `ao_registrar: [...]` são os outros valores com que a nota pode nascer;
  `so_servico: true` impede até de informar o campo ao registrar (ex.: onde o arquivo está);
- `x-lista` (num campo): só entram as opções de `listas.py`, que o escritório amplia (R-517);
- `x-sugestao`: referência ainda não confirmada; não coloca a nota no caso;
- `x-ferramenta`: a nota inteira só nasce e muda por essa ferramenta (ex.: `passagem`).
"""

import difflib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import lru_cache
from importlib import resources
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError

from prumo.erros import Invalido
from prumo.relogio import MESES, data_hora, do_brasil

_formatos = FormatChecker()

# O que cada escritório anota do seu jeito, sem campo no Prumo (R-258). Não vale para o que conta
# prazo nem para regra da casa: ali, campo estranho é engano.
OUTROS = "outros"
RIGIDOS = frozenset({"prazo", "publicacao", "passagem", "feriado", "organizacao", "orientacao"})
MAX_OUTROS, MAX_VALOR = 30, 2_000


@_formatos.checks("date", raises=ValueError)
def _data(valor: object) -> bool:
    return not isinstance(valor, str) or bool(date.fromisoformat(valor))


@_formatos.checks("date-time", raises=ValueError)
def _data_hora(valor: object) -> bool:
    return not isinstance(valor, str) or bool(datetime.fromisoformat(valor))


@dataclass(frozen=True)
class Ref:
    campo: str
    alvo: str  # nome do tipo, "*" ou "pessoa"
    lista: bool = False


@dataclass(frozen=True)
class Tipo:
    nome: str
    descricao: str
    prefixo: str
    modelo_titulo: str
    schema: dict[str, Any]
    refs: tuple[Ref, ...]
    protegidos: dict[str, dict[str, Any]]
    obrigatorios: tuple[str, ...]
    padroes: dict[str, Any] = field(default_factory=dict)
    ferramenta: str | None = None

    @property
    def validador(self) -> Draft202012Validator:
        return _validador(self.nome)

    def validar(self, campos: dict[str, Any]) -> None:
        erros = sorted(self.validador.iter_errors(campos), key=lambda e: list(e.path))
        if erros:
            linhas = "; ".join(_traduzir(e, self) for e in erros[:8])
            raise Invalido(
                f"Os campos de {self.nome} não passaram na validação: {linhas}.",
                f"Corrija e tente de novo.{self._exemplo(campos)} Campos de {self.nome}: "
                f"{self.resumo_campos()}.",
            )

    def _exemplo(self, campos: dict[str, Any]) -> str:
        """Onde pôr o que faltou: a IA que só lê "falta X" repete a mesma chamada (R-436)."""
        faltam = [c for c in self.obrigatorios if c not in campos]
        if not faltam:
            return ""
        dito = json.dumps({c: _modelo(self.schema["properties"][c]) for c in faltam})
        # sem isto, a IA contaria a data de cabeça para preencher o campo
        conta = self.nome == "prazo" and "data_fatal" in faltam
        ou = " Não sabe a data? Mande `dias` e `a_partir_de`: o Prumo conta." if conta else ""
        return f" O que falta vai dentro de `campos`: {dito}.{ou}"

    def titulo(self, campos: dict[str, Any]) -> str:
        valores = {k: ("" if v is None else v) for k, v in campos.items()}
        try:
            return uma_linha(self.modelo_titulo.format_map(_Faltando(valores))).strip(" :")
        except (ValueError, KeyError):
            return ""

    def resumo_campos(self) -> str:
        partes = []
        for nome, prop in self.schema["properties"].items():
            marca = "*" if nome in self.obrigatorios else ""
            if "x-ref" in prop or "x-ref" in prop.get("items", {}):
                alvo = prop.get("x-ref") or prop["items"]["x-ref"]
                desc = f"id ou nome de {alvo}" if alvo != "*" else "id de qualquer nota"
            elif "enum" in prop:
                desc = "|".join(prop["enum"])
            elif "x-lista" in prop:
                desc = "uma opção da lista"
            else:
                desc = prop.get("format") or prop.get("type", "")
            partes.append(f"{nome}{marca} ({desc})")
        return ", ".join(partes)


def _modelo(prop: dict[str, Any]) -> str:
    if "enum" in prop:
        return "|".join(map(str, prop["enum"]))
    return {"date": "AAAA-MM-DD", "date-time": "AAAA-MM-DDTHH:MM"}.get(prop.get("format"), "...")


# o texto comprido da nota, quando ele é um campo e não o corpo
_DO_CORPO = {"publicacao": "teor", "noticia": "texto", "chegada": "resumo", "orientacao": "texto"}


def aproveitar(
    nome: str, campos: dict[str, Any] | None, titulo: str | None, corpo_md: str
) -> tuple[dict[str, Any], str | None, str]:
    """O título e o texto que a IA mandou fora de `campos` preenchem o campo que os pede, e o
    `titulo` posto em `campos` vira o da nota (R-435). O que já veio no lugar certo não muda."""
    if nome not in tipos():
        return campos or {}, titulo, corpo_md
    t, c = tipos()[nome], dict(campos or {})
    props = t.schema["properties"]
    if "titulo" in c and "titulo" not in props and isinstance(c["titulo"], str):
        solto = c.pop("titulo")
        titulo = titulo or solto

    def cabe(campo: str, valor: str) -> bool:
        p = props[campo]
        livre = p.get("type") == "string" and not {"enum", "x-ref", "x-lista", "format"} & p.keys()
        return livre and not c.get(campo) and len(valor) <= p.get("maxLength", len(valor))

    principal = re.fullmatch(r"[^{]*\{(\w+)\}", t.modelo_titulo)
    if titulo and principal and principal[1] in t.obrigatorios and cabe(principal[1], titulo):
        c[principal[1]] = titulo.strip()
    texto = _DO_CORPO.get(nome)
    if corpo_md and texto and cabe(texto, corpo_md):
        c[texto], corpo_md = corpo_md, ""
    return c, titulo, corpo_md


def uma_linha(texto: str) -> str:
    """Título é uma linha: com quebra, o que veio de fora abriria uma seção na leitura (R-272)."""
    return " ".join(texto.split())


class _Faltando(dict):
    def __missing__(self, chave: str) -> str:
        return ""


def igual(texto: Any) -> str:
    """'Em andamento' e 'em_andamento' são a mesma coisa."""
    sem = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return "_".join(sem.lower().replace("-", " ").replace("_", " ").split())


def _quis_dizer(tipo: Tipo, campo: str) -> str:
    perto = difflib.get_close_matches(igual(campo), tipo.schema["properties"], 1, 0.84)
    return perto[0] if perto else ""


_REPETE = re.compile(r"repet|recorr|frequen|periodic")
_DATA = re.compile(r"\d{4}-\d\d-\d\d|\d\d?/\d\d?/\d{4}")
_ID = re.compile(r"[a-z]+_[0-9a-f]{8}")
# no que a pessoa espera ver na agenda, o campo com outro nome é engano: em `outros`, a tarefa
# ficava sem dono ou sem data (R-338)
OUTRO_NOME = {
    "o_que": ("titulo", "descricao", "assunto", "nome"),
    "quem": ("responsavel", "para", "para_quem", "pessoa", "dono", "de_quem"),
    "para": ("quem", "para_quem", "responsavel", "pessoa", "dono"),
    "dono": ("quem", "de_quem", "responsavel", "pessoa", "para"),
    "ate_quando": ("ate", "prazo", "data", "quando", "dia", "vencimento", "vence", "data_limite"),
    "quando": ("data", "data_hora", "dia", "inicio", "horario", "hora"),
}


def _engano(tipo: Tipo, campo: str, valor: Any, usados: dict[str, Any]) -> str:
    """O que fazer com um campo que parece engano, e não anotação da casa."""
    if c := _quis_dizer(tipo, campo):
        return f"é {c}?"
    if igual(campo) in ("caso", "cliente", "processo"):
        return "registre e ligue com `atualizar`, `ligar_a`"
    if tipo.nome in ("tarefa", "compromisso") and _REPETE.match(igual(campo)):
        return "o que se repete é fluxo: `fluxos`"
    if tipo.nome in ("tarefa", "compromisso", "pedido"):
        if _ID.fullmatch(str(valor)) and "origem" in tipo.schema["properties"]:
            return "" if usados.get("origem") else "o id vai em origem"
        for certo, ditos in OUTRO_NOME.items():
            tem = certo in tipo.schema["properties"] and not usados.get(certo)
            if tem and igual(campo) in ditos:
                return f"é {certo}"
    # data que a pessoa espera ver na agenda não pode sumir num campo que ninguém lê
    ate = "ate_quando"
    livre = ate in tipo.schema["properties"] and not usados.get(ate)
    if livre and _DATA.match(str(valor)):
        return f"data vai em {ate}"
    return ""


def acomodar(
    tipo: Tipo, campos: dict[str, Any], atuais: dict[str, Any] | None = None
) -> tuple[dict[str, Any], list[str]]:
    """O que a IA mandou, no formato do Prumo: opção escrita de outro jeito, data com hora e campo
    que o Prumo não conhece, que vai para `outros`. Devolve também o que dizer à pessoa."""
    if tipo.nome in RIGIDOS or tipo.ferramenta:
        return campos, []
    conhecidos = tipo.schema["properties"]
    certos: dict[str, Any] = {}
    outros: dict[str, Any] = {}
    avisos = []
    for nome, valor in campos.items():
        if nome == OUTROS and isinstance(valor, dict):
            outros |= valor
        elif nome in conhecidos:
            certos[nome] = _no_formato(conhecidos[nome], valor)
            avisos += _da_data(conhecidos[nome].get("format"), valor, certos[nome], nome)
        else:
            outros[nome] = valor
    novos = {k: v for k, v in outros.items() if k not in campos.get(OUTROS, {})}
    faltam = [c for c in tipo.obrigatorios if c not in certos and c not in (atuais or {})]
    # quase igual a um campo, ou falta um obrigatório: é engano, e a recusa explica
    usados = {**(atuais or {}), **certos}
    if novos and (faltam or any(_engano(tipo, k, v, usados) for k, v in novos.items())):
        return certos | novos | ({OUTROS: campos[OUTROS]} if OUTROS in campos else {}), avisos
    if outros:
        juntos = {**(atuais or {}).get(OUTROS, {}), **outros}
        certos[OUTROS] = {
            " ".join(str(k).split())[:60]: _simples(v) for k, v in juntos.items() if v is not None
        } or None
        if guardou := [k for k in novos if novos[k] is not None]:
            avisos.insert(
                0,
                f"O Prumo não tem campo para {', '.join(guardou)}: guardei em `{OUTROS}`, onde a "
                "busca acha. Prazo e agenda não leem dali.",
            )
    return certos, avisos


def _da_data(formato: str | None, veio: Any, ficou: Any, nome: str) -> list[str]:
    if veio == ficou or formato not in ("date", "date-time"):
        return []
    iso, ditos = do_brasil(veio), []
    if iso != veio and int(ficou[8:10]) <= 12 and ficou[5:7] != ficou[8:10]:
        mes = MESES[int(ficou[5:7]) - 1]  # quem escreve à americana trocaria o dia pelo mês
        ditos = [f"Li {veio.strip()[:10]} como {int(ficou[8:10])} de {mes} de {ficou[:4]}."]
    if formato == "date" and len(iso) > 10:
        ditos.append(f"`{nome}` guarda só o dia: {ficou}. A hora ficou de fora.")
    return ditos


def _simples(valor: Any) -> Any:
    if isinstance(valor, list) and all(isinstance(x, str | int | float) for x in valor):
        return ", ".join(map(str, valor))
    return valor if isinstance(valor, str | int | float) else json.dumps(valor, ensure_ascii=False)


def valor_em_reais(texto: str) -> float | None:
    """'R$ 1.234,56', '1234.56' e '1.234' → número; None se não for dinheiro."""
    t = re.sub(r"(?i)^r\$|\s", "", texto.strip())
    if not re.fullmatch(r"\d[\d.,]*", t):
        return None
    inteiro, centavos = t, ""
    if m := re.fullmatch(r"(.*)[.,](\d{1,2})", t):
        inteiro, centavos = m.groups()
    return float(f"{re.sub(r'[.,]', '', inteiro)}.{centavos or 0}")


def reais(v: float | None) -> str:
    """1234.5 → '1.234,50'."""
    return "" if v is None else f"{v:,.2f}".translate(str.maketrans(",.", ".,"))


def _no_formato(prop: dict[str, Any], valor: Any) -> Any:
    if not isinstance(valor, str):
        return valor
    if prop.get("format") == "date" and (iso := do_brasil(valor.strip())) and len(valor) >= 8:
        try:
            return datetime.fromisoformat(iso).date().isoformat()
        except ValueError:
            return valor
    if prop.get("format") == "date-time":
        try:
            return data_hora(valor)
        except ValueError:
            return valor  # a validação explica
    if prop.get("type") == "number":
        return valor_em_reais(valor) or valor  # "R$ 1.234,56"
    opcoes = prop.get("enum", [])
    if valor not in opcoes:
        return next((x for x in opcoes if igual(x) == igual(valor)), valor)
    return valor


def _traduzir(erro: ValidationError, tipo: Tipo) -> str:
    onde = ".".join(str(p) for p in erro.path) or "campos"
    v = erro.validator
    if v == "required":
        faltando = erro.message.split("'")[1] if "'" in erro.message else erro.message
        return f"falta o campo obrigatório '{faltando}'"
    if v == "additionalProperties":
        extras = sorted(set(erro.instance) - set(tipo.schema["properties"]))
        veio = erro.instance
        ditos = [f"{x} ({c})" if (c := _engano(tipo, x, veio[x], {})) else x for x in extras]
        return f"campo(s) que {_DITO.get(tipo.nome, tipo.nome)} não tem: {', '.join(ditos)}"
    if v == "enum":
        return f"'{onde}' aceita só: {', '.join(map(str, erro.validator_value))}"
    if v == "format":
        formato = {"date": "AAAA-MM-DD", "date-time": "AAAA-MM-DDTHH:MM"}.get(
            erro.validator_value, erro.validator_value
        )
        return f"'{onde}' deve estar no formato {formato}"
    if v == "type":
        return f"'{onde}' deve ser do tipo {erro.validator_value}"
    if v == "pattern" and erro.schema.get("x-link"):
        return f"'{onde}' é o endereço inteiro, começando com https://"
    if v == "pattern":
        return f"'{onde}' está num formato inválido"
    if v in ("minimum", "maximum"):
        return f"'{onde}' fora do limite ({v} {erro.validator_value})"
    if v == "maxLength":
        return f"'{onde}' passa de {erro.validator_value} caracteres"
    if v == "maxProperties":
        return f"'{onde}' guarda até {erro.validator_value} informações"
    if v == "uniqueItems":
        return f"'{onde}' tem itens repetidos"
    return f"'{onde}': {erro.message}"


@lru_cache
def _validador(nome: str) -> Draft202012Validator:
    return Draft202012Validator(tipos()[nome].schema, format_checker=_formatos)


def _carregar(schema: dict[str, Any]) -> Tipo:
    if schema["title"] not in RIGIDOS and "x-ferramenta" not in schema:
        schema["properties"][OUTROS] = {
            "type": "object",
            "maxProperties": MAX_OUTROS,
            "additionalProperties": {
                "type": ["string", "number", "boolean"],
                "maxLength": MAX_VALOR,
            },
            "description": "o que a casa anota e não tem campo: {nome: valor}",
        }
    refs = []
    for campo, prop in schema["properties"].items():
        if "x-ref" in prop:
            refs.append(Ref(campo, prop["x-ref"]))
        elif "x-ref" in prop.get("items", {}):
            refs.append(Ref(campo, prop["items"]["x-ref"], lista=True))
    return Tipo(
        nome=schema["title"],
        descricao=schema.get("description", ""),
        prefixo=schema["x-prefixo"],
        modelo_titulo=schema["x-titulo"],
        schema=schema,
        refs=tuple(refs),
        protegidos=schema.get("x-protegidos", {}),
        obrigatorios=tuple(schema.get("required", [])),
        padroes={c: p["default"] for c, p in schema["properties"].items() if "default" in p},
        ferramenta=schema.get("x-ferramenta"),
    )


@lru_cache
def tipos() -> dict[str, Tipo]:
    pasta = resources.files("prumo") / "tipos"
    resultado = {}
    for arq in sorted(pasta.iterdir(), key=lambda a: a.name):
        if arq.name.endswith(".json"):
            tipo = _carregar(json.loads(arq.read_text(encoding="utf-8")))
            resultado[tipo.nome] = tipo
    return resultado


# na lista, o que se usa todo dia vem antes do que se configura uma vez
GRUPOS = {
    "Todo dia": (
        *("prazo", "tarefa", "compromisso", "pedido", "comentario", "documento", "nota"),
        *("publicacao", "chegada", "noticia", "pendencia"),
    ),
    "Cadastro": ("cliente", "caso", "processo", "contato", "risco"),
    "Do escritório": (
        *("conhecimento", "ausencia", "passagem", "feriado", "termo", "orientacao"),
        *("organizacao", "ferramenta"),
    ),
}

# como a pessoa chama: o tipo e o campo que isso já responde (R-259)
APELIDOS: dict[str, tuple[str, dict[str, str]]] = {
    **{x: ("conhecimento", {"categoria": x}) for x in ("tese", "modelo", "estrategia", "pasta")},
    **{
        x: ("contato", {"papel": x})
        for x in ("perito", "correspondente", "testemunha", "advogado_contrario")
    },
    **dict.fromkeys(("parte", "parte_contraria", "reu"), ("contato", {"papel": "parte_contraria"})),
    **{x: ("compromisso", {"tipo": x}) for x in ("audiencia", "reuniao", "pericia")},
    **dict.fromkeys(("ferias", "folga", "licenca"), ("ausencia", {})),
    # o que virou tarefa (D-289): possível cliente, contrato de honorários e dinheiro do caso
    **dict.fromkeys(("lead", "prospect", "possivel_cliente", "contrato"), ("tarefa", {})),
    **dict.fromkeys(("valor", "acordo", "alvara", "rpv", "precatorio", "repasse"), ("tarefa", {})),
    **dict.fromkeys(("provisao", "contingencia"), ("risco", {})),
    "perda_consolidada": ("risco", {"chance": "consolidada"}),
    **dict.fromkeys(("perda_evitada", "exito"), ("risco", {"chance": "evitada"})),
    "parceiro": ("contato", {}),
    "intimacao": ("publicacao", {}),
    "atividade": ("tarefa", {}),
    **dict.fromkeys(("duvida", "conflito"), ("pendencia", {})),
}
_DITO = {"prazo": "prazo processual", "tarefa": "prazo interno"}  # ver subtipos.py
ARQUIVOS = ("procuracao", "arquivo", "peticao", "peca", "parecer", "minuta")


def qual(nome: str) -> tuple[str, dict[str, str]]:
    """O tipo de que a pessoa fala, e o campo que o nome já preenche."""
    dito = igual(nome)
    if nome in tipos():
        return nome, {}
    if dito in ARQUIVOS:
        return "documento", {}
    achado = dito if dito in tipos() else re.sub(r"oes$", "ao", dito).removesuffix("s")
    return (achado, {}) if achado in tipos() else APELIDOS.get(dito, (nome, {}))


def tipo(nome: str) -> Tipo:
    try:
        return tipos()[nome]
    except KeyError:
        raise Invalido(
            f"Não existe o tipo '{nome}'.",
            f"Tipos disponíveis: {', '.join(tipos())}. "
            "Use a ferramenta `tipos` para ver os campos.",
        ) from None
