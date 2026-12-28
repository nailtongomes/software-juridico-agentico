# Preencher um modelo do Word
> "faz a procuração da Maria", "gera o contrato de honorários", "declaração de pobreza"

O modelo é o da casa, com os campos entre chaves duplas: `{{nome}}`, `{{cpf}}`, `{{endereco}}`. A letra e o papel timbrado ficam como estão.

1. Ache o modelo: `buscar` tipo conhecimento, categoria modelo. O arquivo está no Drive da pessoa. Não tem as chaves? Mostre onde colocá-las e peça o ok.
2. Os dados saem do cadastro (`ler` o cliente e o caso) ou do documento que a pessoa mostrar. **Faltou um, pergunte.** Não invente estado civil, endereço nem número.
3. Vários clientes de uma vez: uma lista em `dados.json`, e sai um arquivo para cada.

`uv run documento.py procuracao-modelo.docx dados.json`, com `dados.json` assim: `[{"arquivo": "procuracao-maria", "nome": "…", "cpf": "…"}]`
```python
# /// script
# requires-python = ">=3.11"
# dependencies = ["python-docx>=1.1"]
# ///
import json, re, sys
from pathlib import Path

from docx import Document

CAMPO = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def paragrafos(parte):
    yield from parte.paragraphs
    for t in parte.tables:
        for linha in t.rows:
            for celula in linha.cells:
                yield from paragrafos(celula)


def todos(doc):
    yield from paragrafos(doc)
    for s in doc.sections:
        for parte in (s.header, s.footer, s.first_page_header, s.first_page_footer):
            yield from paragrafos(parte)


def trocar(p, dados):
    """O Word parte o texto em pedaços: o valor entra no primeiro, com a letra dele."""
    for m in reversed(list(CAMPO.finditer("".join(r.text for r in p.runs)))):
        ini = 0
        for r in p.runs:
            texto, fim = r.text, ini + len(r.text)
            a, b = max(m.start(), ini) - ini, min(m.end(), fim) - ini
            if a < b:
                novo = str(dados[m[1]]) if ini + a == m.start() else ""
                r.text = texto[:a] + novo + texto[b:]
            ini = fim


def main():
    modelo, lista = sys.argv[1], json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    campos = {c for p in todos(Document(modelo)) for c in CAMPO.findall(p.text)}
    if not campos:
        sys.exit("O modelo não tem nenhum campo entre {{ }}.")
    for d in lista:  # antes de gravar qualquer um
        if falta := sorted(c for c in campos if not str(d.get(c) or "").strip()):
            sys.exit(f"{d.get('arquivo')}: falta {', '.join(falta)}. Nada foi gerado.")
    for d in lista:
        doc, saida = Document(modelo), Path(f"{d['arquivo']}.docx")
        for p in todos(doc):
            trocar(p, d)
        if sobra := [c for p in todos(doc) for c in CAMPO.findall(p.text)]:
            sys.exit(
                f"{saida}: não consegui preencher {', '.join(sobra)}. Escreva o campo de novo no modelo."
            )
        with saida.open("xb") as arq:  # nunca por cima de um arquivo que existe
            doc.save(arq)
        print("Pronto:", saida)


if __name__ == "__main__":
    main()
```

**Depois:** a pessoa lê antes de mandar assinar. Guarde na `pasta` do cliente e, se for contrato de honorários, `registrar` tipo documento com o `link` e o `cliente`.
