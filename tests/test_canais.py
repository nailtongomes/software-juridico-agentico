"""O inventário documenta também as ferramentas condicionais e a extensão de tribunal."""

import ast
import re
from pathlib import Path

from prumo import servidor_mcp
from prumo.config import Config
from prumo.main import criar_app

MATRIZ = (Path(__file__).parents[1] / "docs/canais.md").read_text(encoding="utf-8")
TABELA = MATRIZ.split("### Porta exclusiva")[0].splitlines()


def test_operacoes_http(tmp_path):
    esquema = criar_app(Config(banco=tmp_path / "teste.db")).openapi()
    reais = {
        (metodo.upper(), caminho)
        for caminho, operacoes in esquema["paths"].items()
        if caminho.startswith("/v1/")
        for metodo in operacoes
        if metodo in {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
    }
    tabela = "\n".join(linha.split("|")[5] for linha in TABELA if linha.startswith("| "))
    porta = MATRIZ.split("### Porta exclusiva")[1].split("## Decisões")[0]
    documentadas = set()
    for prefixo, texto in (("/v1", tabela), ("/v1/portas/executor_tribunal", porta)):
        for metodo, caminho in re.findall(r"`([A-Z]+) (/[^` ]+)`", texto):
            documentadas.add((metodo, prefixo + caminho))
    assert documentadas == reais


def test_ferramentas_mcp():
    # A lista entregue a uma conexão real omite ferramentas de outros papéis.
    arvore = ast.parse(Path(servidor_mcp.__file__).read_text(encoding="utf-8"))
    declaradas = set()
    for funcao in ast.walk(arvore):
        if not isinstance(funcao, (ast.AsyncFunctionDef, ast.FunctionDef)):
            continue
        for decorador in funcao.decorator_list:
            if isinstance(decorador, ast.Call) and ast.unparse(decorador.func) == "mcp.tool":
                nome = next(
                    (ast.literal_eval(k.value) for k in decorador.keywords if k.arg == "name"),
                    funcao.name,
                )
                declaradas.add(nome)
    ferramentas = {
        nome
        for linha in TABELA
        if linha.startswith("| ")
        for nome in re.findall(r"`([a-z_]+)`", linha.split("|")[4])
    }
    assert declaradas == ferramentas
