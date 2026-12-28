"""Erros com frase para a pessoa e próximo passo para a IA.

O servidor recusa o que viola uma regra e explica em português. A IA não precisa lembrar das
regras: ela lê o erro e segue o `proximo_passo`.
"""

import sqlite3
from collections.abc import Callable
from typing import Any


class ErroPrumo(Exception):
    codigo = "erro"
    status_http = 400
    # o que gravar depois que a transação recusada se desfez: o pedido de ok, por exemplo
    ao_recusar: Callable[[Any], Any] | None = None

    def __init__(self, mensagem: str, proximo_passo: str = "", regra: str = "") -> None:
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.proximo_passo = proximo_passo
        self.regra = regra

    def como_dict(self) -> dict[str, str]:
        dados = {"erro": self.codigo, "mensagem": self.mensagem}
        if self.proximo_passo:
            dados["proximo_passo"] = self.proximo_passo
        if self.regra:
            dados["regra"] = self.regra
        return dados

    def como_texto(self) -> str:
        partes = [self.mensagem]
        if self.regra:
            partes.append(f"Regra: {self.regra}.")
        if self.proximo_passo:
            partes.append(f"Próximo passo: {self.proximo_passo}")
        return " ".join(partes)


class NaoAutenticado(ErroPrumo):
    codigo = "nao_autenticado"
    status_http = 401


class SemPermissao(ErroPrumo):
    codigo = "sem_permissao"
    status_http = 403


class NaoEncontrado(ErroPrumo):
    codigo = "nao_encontrado"
    status_http = 404


class Conflito(ErroPrumo):
    codigo = "conflito"
    status_http = 409


class JaExiste(Conflito):
    """O que se pediu já está gravado: a mensagem diz onde. Separado do conflito de versão para o
    `prumo uso` mostrar qual dos dois atrapalha."""

    codigo = "ja_existe"
    nota_id: str | None = None  # qual é a que já existe


class LimiteDoDia(ErroPrumo):
    codigo = "limite_do_dia"
    status_http = 429


class Devagar(ErroPrumo):
    codigo = "devagar"
    status_http = 429
    primeira = True  # falso: a mesma recusa, de novo


class SemEspaco(ErroPrumo):
    codigo = "sem_espaco"
    status_http = 507


class BancoOcupado(ErroPrumo, sqlite3.OperationalError):
    """Continua sendo erro do SQLite: quem já se protegia dele segue protegido."""

    codigo = "ocupado"
    status_http = 503


class BancoComDefeito(ErroPrumo, sqlite3.DatabaseError):
    codigo = "banco_com_defeito"
    status_http = 503


class Inesperado(ErroPrumo):
    codigo = "inesperado"
    status_http = 500


class Invalido(ErroPrumo):
    codigo = "invalido"
    status_http = 422


class EstadoProtegido(ErroPrumo):
    codigo = "estado_protegido"
    status_http = 422


def do_pedido(erros: list[dict[str, Any]]) -> Invalido:
    """O que o servidor web recusou antes de chegar ao serviço, em português."""
    e = erros[0] if erros else {}
    if e.get("type") == "json_invalid":
        return Invalido(
            f"O JSON não abriu, perto do caractere {e['loc'][-1]}.",
            'Aspas dentro de um texto levam barra: \\". Gere o JSON com um programa, e não à mão.',
        )
    onde = ".".join(str(x) for x in e.get("loc", ())[1:]) or "corpo do pedido"
    if e.get("type") == "missing":
        return Invalido(f"Faltou `{onde}`.", "Mande de novo com esse campo.")
    return Invalido(f"`{onde}` veio em formato que não se aceita.", "Corrija e mande de novo.")
