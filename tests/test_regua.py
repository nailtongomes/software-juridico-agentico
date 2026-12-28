"""O Prumo continua leve (R-422): o que cresce o serviço passa por uma decisão escrita.

Falhou aqui? Leia `docs/principios.md`, seção "O que entra e o que fica de fora". Se a régua diz que
entra mesmo, registre o D-xx, diga o que saiu no lugar e só então mude o número.
"""

import tomllib
from pathlib import Path

from test_mcp import FERRAMENTAS

from prumo import catalogo

RAIZ = Path(__file__).parent.parent
TETOS = {"ferramentas": 29, "tipos de nota": 24, "dependências": 14}


def test_nada_entra_sem_passar_pela_regua():
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text())["project"]
    ha = {
        "ferramentas": len(FERRAMENTAS),
        "tipos de nota": len(catalogo.tipos()),
        "dependências": len(projeto["dependencies"]),
    }
    passou = {k: f"{n}, e o teto é {TETOS[k]}" for k, n in ha.items() if n > TETOS[k]}
    assert not passou, f"{passou}. {__doc__}"


def test_a_regua_esta_escrita_onde_quem_desenvolve_le():
    principios = (RAIZ / "docs" / "principios.md").read_text()
    assert "## O que entra e o que fica de fora" in principios
    assert "o-que-entra-e-o-que-fica-de-fora" in (RAIZ / "CLAUDE.md").read_text()
