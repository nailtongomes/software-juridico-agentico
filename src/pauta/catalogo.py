"""Catálogo de tipos: cada tipo é um JSON Schema versionado em `tipos/`.

Metadados próprios (prefixo `x-`):
- `x-prefixo`: prefixo do id (ex.: `caso` → `caso_7f3a9c21`);
- `x-titulo`: modelo do título a partir dos campos (ex.: `"Prazo: {descricao}"`);
- `x-ref` (num campo): o campo aponta para outra nota daquele tipo, para `"*"` (qualquer nota)
  ou para `"pessoa"` (alguém da equipe). Gera vínculo automático;
- `x-protegidos`: campos de estado que só mudam por ferramenta específica (R-92);
  `so_servico: true` impede até de informar o campo ao registrar (ex.: onde o arquivo está);
- `x-sugestao`: referência ainda não confirmada; não coloca a nota no caso;
- `x-ferramenta`: a nota inteira só nasce e muda por essa ferramenta (ex.: `passagem`).
"""

import json
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import lru_cache
from importlib import resources
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError

from pauta.erros import Invalido

_formatos = FormatChecker()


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
                f"Corrija e tente de novo. Campos de {self.nome}: {self.resumo_campos()}.",
            )

    def titulo(self, campos: dict[str, Any]) -> str:
        valores = {k: ("" if v is None else v) for k, v in campos.items()}
        try:
            return self.modelo_titulo.format_map(_Faltando(valores)).strip(" :")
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
            else:
                desc = prop.get("format") or prop.get("type", "")
            partes.append(f"{nome}{marca} ({desc})")
        return ", ".join(partes)


class _Faltando(dict):
    def __missing__(self, chave: str) -> str:
        return ""


def _traduzir(erro: ValidationError, tipo: Tipo) -> str:
    onde = ".".join(str(p) for p in erro.path) or "campos"
    v = erro.validator
    if v == "required":
        faltando = erro.message.split("'")[1] if "'" in erro.message else erro.message
        return f"falta o campo obrigatório '{faltando}'"
    if v == "additionalProperties":
        extras = sorted(set(erro.instance) - set(tipo.schema["properties"]))
        return f"campo(s) que {tipo.nome} não tem: {', '.join(extras)}"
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
    if v == "uniqueItems":
        return f"'{onde}' tem itens repetidos"
    return f"'{onde}': {erro.message}"


@lru_cache
def _validador(nome: str) -> Draft202012Validator:
    return Draft202012Validator(tipos()[nome].schema, format_checker=_formatos)


def _carregar(schema: dict[str, Any]) -> Tipo:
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
    pasta = resources.files("pauta") / "tipos"
    resultado = {}
    for arq in sorted(pasta.iterdir(), key=lambda a: a.name):
        if arq.name.endswith(".json"):
            tipo = _carregar(json.loads(arq.read_text(encoding="utf-8")))
            resultado[tipo.nome] = tipo
    return resultado


# o que a pessoa diz e não é um tipo: a recusa já aponta o caminho
SINONIMOS = {
    **dict.fromkeys(
        ("procuracao", "arquivo", "peticao", "peca", "parecer", "minuta"),
        "Arquivo é tipo documento, com `link` e `cliente` ou `caso`. Peça feita: `entregar`.",
    ),
    **dict.fromkeys(
        ("modelo", "pasta", "tese"),
        "Use tipo conhecimento, com `categoria` e `link`. Pasta de um caso ou cliente: campo "
        "`pasta` dele.",
    ),
}


def tipo(nome: str) -> Tipo:
    try:
        return tipos()[nome]
    except KeyError:
        if dica := SINONIMOS.get(str(nome).lower().replace("ç", "c").replace("ã", "a")):
            raise Invalido(f"Não existe o tipo '{nome}'.", dica) from None
        raise Invalido(
            f"Não existe o tipo '{nome}'.",
            f"Tipos disponíveis: {', '.join(tipos())}. "
            "Use a ferramenta `tipos` para ver os campos.",
        ) from None
