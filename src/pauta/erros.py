"""Erros com frase para a pessoa e próximo passo para a IA.

O servidor recusa o que viola uma regra e explica em português. A IA não precisa lembrar das
regras: ela lê o erro e segue o `proximo_passo`.
"""


class ErroPauta(Exception):
    codigo = "erro"
    status_http = 400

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


class NaoAutenticado(ErroPauta):
    codigo = "nao_autenticado"
    status_http = 401


class SemPermissao(ErroPauta):
    codigo = "sem_permissao"
    status_http = 403


class NaoEncontrado(ErroPauta):
    codigo = "nao_encontrado"
    status_http = 404


class Conflito(ErroPauta):
    codigo = "conflito"
    status_http = 409


class JaExiste(Conflito):
    """O que se pediu já está gravado: a mensagem diz onde. Separado do conflito de versão para o
    `pauta uso` mostrar qual dos dois atrapalha."""

    codigo = "ja_existe"


class LimiteDoDia(ErroPauta):
    codigo = "limite_do_dia"
    status_http = 429


class Devagar(ErroPauta):
    codigo = "devagar"
    status_http = 429
    primeira = True  # falso: a mesma recusa, de novo


class SemEspaco(ErroPauta):
    codigo = "sem_espaco"
    status_http = 507


class Invalido(ErroPauta):
    codigo = "invalido"
    status_http = 422


class EstadoProtegido(ErroPauta):
    codigo = "estado_protegido"
    status_http = 422
