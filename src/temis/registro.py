"""O registro do servidor, sem as chaves (R-370).

O link pessoal, o da IA e o do cliente abrem sozinhos: a chave está no endereço. O registro fica
semanas no disco e é o que se manda a alguém quando algo falha.
"""

import logging
import re

# pedaço comprido demais para ser nome de página ou id de nota
_CHAVE = re.compile(r"(?<=/)[A-Za-z0-9_.~%-]{20,}(?=/|$)")


def sem_chave(caminho: str) -> str:
    """`/v/abc…/caixa?x=1` vira `/v/•••/caixa?•••`: depois do `?` pode vir nome ou código."""
    caminho, tem, _ = caminho.partition("?")
    return _CHAVE.sub("•••", caminho) + ("?•••" if tem else "")


class SemChave(logging.Filter):
    def filter(self, registro: logging.LogRecord) -> bool:
        # o uvicorn manda (de onde, verbo, caminho, versão, resposta)
        if isinstance(registro.args, tuple) and len(registro.args) == 5:
            de, verbo, caminho, *resto = registro.args
            registro.args = (de, verbo, sem_chave(str(caminho)), *resto)
        return True


def proteger() -> None:
    log = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, SemChave) for f in log.filters):
        log.addFilter(SemChave())
