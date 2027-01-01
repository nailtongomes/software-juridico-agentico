"""Inventário local de pontos de manutenção. Execute com uv run python scripts/manutencao.py."""

import ast
from collections import Counter
from pathlib import Path

FONTE = Path(__file__).resolve().parents[1] / "src" / "prumo"


def inventario(raiz: Path):
    """Contar linhas físicas, tamanho das funções e importadores diretos em produção."""
    arquivos, funcoes = {}, {}
    leitores = Counter()
    for caminho in sorted(raiz.rglob("*")):
        if caminho.suffix not in {".py", ".js", ".css", ".html"} or not caminho.is_file():
            continue
        nome = caminho.relative_to(raiz).as_posix()
        fonte = caminho.read_text(encoding="utf-8")
        arquivos[nome] = len(fonte.splitlines())
        if caminho.suffix != ".py":
            continue
        referencias = set()
        for no in ast.walk(ast.parse(fonte, filename=nome)):
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcoes[f"{nome}:{no.lineno} {no.name}"] = no.end_lineno - no.lineno + 1
            elif isinstance(no, ast.ImportFrom) and no.module == "prumo":
                referencias.update(x.name for x in no.names)
            elif isinstance(no, ast.ImportFrom) and (no.module or "").startswith("prumo."):
                referencias.add(no.module.split(".")[1])
            elif isinstance(no, ast.Import):
                referencias.update(
                    x.name.split(".")[1] for x in no.names if x.name.startswith("prumo.")
                )
        leitores.update(sorted(referencias - {caminho.stem}))
    return arquivos, funcoes, leitores


def maiores(titulo, valores):
    print(f"\n{titulo}")
    for nome, total in sorted(valores.items(), key=lambda item: (-item[1], item[0]))[:12]:
        print(f"{total:5}  {nome}")


if __name__ == "__main__":
    arquivos, funcoes, leitores = inventario(FONTE)
    python = {k: v for k, v in arquivos.items() if k.endswith(".py")}
    print(f"{len(python)} módulos Python, {sum(python.values())} linhas.")
    print(f"{sum(n > 1000 for n in python.values())} módulos com mais de mil linhas.")
    maiores("Linhas por módulo Python", python)
    maiores("Linhas por arquivo web", {k: v for k, v in arquivos.items() if k not in python})
    maiores("Linhas por função Python, incluindo funções internas", funcoes)
    maiores(
        "Módulos Python que importam diretamente cada módulo",
        {k: v for k, v in leitores.items() if f"{k}.py" in python},
    )
