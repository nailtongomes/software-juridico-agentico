"""O registro do servidor não guarda chave, e uma tela não conta duas vezes a mesma coisa."""

import ast
import logging
import re
from html import unescape
from pathlib import Path

from temis import agentes, caderno, db, registro, views
from tests.conftest import Escritorio

RAIZ = Path(__file__).parent.parent / "src" / "temis"


def test_nenhum_endereco_com_chave_aparece_inteiro(esc: Escritorio):
    caminhos = [
        views.gerar(esc.banco, esc.ana, m)["caminho"]
        for m in ("agenda", "caixa", "chegou", "importacao", "equipe", "calendario", "arrumar")
    ]
    caminhos.append(agentes.trazer_de(esc.banco, esc.ana, "Astrea")["url"] + "/dados")
    log = logging.getLogger("uvicorn.access")
    registro.proteger()
    registro.proteger()  # o servidor pode criar mais de um aplicativo
    filtros = [f for f in log.filters if isinstance(f, registro.SemChave)]
    assert len(filtros) == 1
    for caminho in caminhos:
        r = log.makeRecord(
            log.name, 20, "", 0, '%s - "%s %s HTTP/%s" %d',
            ("1.2.3.4:5", "GET", caminho + "?nome=Rita", "1.1", 200), None,
        )  # fmt: skip
        assert filtros[0].filter(r)
        dito = r.getMessage()
        assert "•••" in dito and "Rita" not in dito and " 200" in dito
        assert not re.search(r"[\w.-]{20,}", dito.split('"')[1]), dito


def test_o_que_nao_e_chave_continua_legivel():
    for normal in ("/saude", "/mcp", "/estatico/temis.css", "/v", "/trabalho/entregar"):
        assert registro.sem_chave(normal) == normal


# ---------------------------------------------------------------- uma leitura só (D-228)


def test_conta_cara_se_faz_uma_vez_e_de_novo_se_alguem_gravou(esc: Escritorio):
    feitas = []

    @db.uma_vez
    def conta(con, quem):
        feitas.append(quem)
        return con.execute("SELECT count(*) FROM nota").fetchone()[0]

    with db.leitura(esc.banco) as con:
        with db.leitura(esc.banco) as dentro:
            assert dentro is con
        assert conta(con, "ana") == conta(con, "ana") == 0
        assert feitas == ["ana"]
        conta(con, "bruno")
        assert feitas == ["ana", "bruno"]
        caderno.registrar(esc.banco, esc.ana, "cliente", {"nome": "Rita Alves"})
        assert conta(con, "ana") == 1
    with db.leitura(esc.banco) as outra:  # a de antes não vaza para o pedido seguinte
        assert outra is not con
        conta(outra, "ana")
    assert feitas == ["ana", "bruno", "ana", "ana"]
    with db.transacao(esc.banco) as con:  # gravando, sempre conta
        conta(con, "ana")
        conta(con, "ana")
    assert len(feitas) == 6


# ---------------------------------------------------------------- nome de botão

_MANDA = re.compile(r"(?i)(?:toque em|toca em|abra|abre|aperte|clique em|botão) “([^”{]+)”")


def _ditos() -> list[tuple[str, str]]:
    """Todo texto que o Têmis mostra: o do código, o das páginas e o das telas."""
    r = []
    for p in RAIZ.rglob("*.py"):
        arvore = ast.parse(p.read_text())
        for n in ast.walk(arvore):
            if isinstance(n, ast.JoinedStr):
                partes = [x.value if isinstance(x, ast.Constant) else "{x}" for x in n.values]
                r.append((p.name, "".join(map(str, partes))))
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                r.append((p.name, n.value))
    r += [(p.name, p.read_text()) for x in ("*.md", "*.html") for p in RAIZ.rglob(x)]
    return r


def test_todo_botao_citado_existe():
    """Mudou o nome do botão, muda quem manda tocar nele: senão a pessoa procura e não acha."""
    telas = "\n".join(
        p.read_text() for x in ("*.html", "*.js") for p in RAIZ.rglob(x) if "paginas" not in p.parts
    )
    telas = re.sub(r"“[^”]*”", " ", telas)  # citar não é ter
    # o rótulo pode estar dentro de {{ 'x' if … }}: tira as marcas e fica com o texto
    na_tela = " ".join(unescape(re.sub(r"<[^>]*>", " ", telas)).split()).lower()
    faltam = {
        (onde, nome)
        for onde, texto in _ditos()
        for nome in _MANDA.findall(" ".join(texto.split()))
        if nome.strip(".,…").lower() not in na_tela
    }
    assert not faltam
