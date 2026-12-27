# Descobrir o que há numa pasta de documentos
> "olha essa pasta e me diz o que tem", "organiza os documentos do cliente", "tira os processos daí"

Lê os arquivos no próprio computador e faz uma lista: o que é cada um, os números de processo e o que não deu para ler. Não muda, não move e não envia nada.

1. Rode e conte à pessoa o resumo, em português simples.
2. Use a lista para o que ela pediu: propor nomes no padrão da casa, achar documento que falta, montar a base de clientes e processos (página `base`).
3. Renomear ou mover só depois do ok, com a lista de antes e depois à vista.

Papel digitalizado sem texto aparece como "imagem": leia você mesma o arquivo, se souber ler imagem. Não adivinhe pelo nome.

`uv run pasta.py "C:/Clientes/Maria"`
```python
# /// script
# requires-python = ">=3.11"
# dependencies = ["pypdf[crypto]>=5", "python-docx>=1.1"]
# ///
import csv, re, sys
from pathlib import Path

from docx import Document
from pypdf import PdfReader

CNJ = re.compile(r"\d{7}-\d\d\.\d{4}\.\d\.\d\d\.\d{4}")
PAGINAS = 5  # basta o começo para saber o que é


def ler(arq):
    if arq.suffix.lower() == ".pdf":
        paginas = PdfReader(arq).pages
        return "\n".join(p.extract_text() or "" for p in paginas[:PAGINAS])
    if arq.suffix.lower() == ".docx":
        return "\n".join(p.text for p in Document(arq).paragraphs)
    if arq.suffix.lower() in (".txt", ".md"):
        return arq.read_text(encoding="utf-8", errors="replace")
    return None


def main():
    raiz, contas = Path(sys.argv[1]), {}
    if not raiz.is_dir():
        sys.exit(f"Não achei a pasta {raiz}.")
    with open("pasta.csv", "x", newline="", encoding="utf-8-sig") as saida:
        w = csv.writer(saida, delimiter=";")
        w.writerow(["Arquivo", "Situação", "Processos", "Começo do texto"])
        for arq in sorted(
            x for x in raiz.rglob("*") if x.is_file() and not x.name.startswith((".", "~$"))
        ):
            try:
                texto = ler(arq)
                situacao = (
                    "não abro este tipo" if texto is None else "lido" if texto.strip() else "imagem"
                )
            except Exception as erro:  # um arquivo ruim não para a lista, e aparece nela
                texto, situacao = "", f"NÃO ABRIU: {type(erro).__name__}"
            texto = texto or ""
            contas[situacao] = contas.get(situacao, 0) + 1
            processos = ", ".join(dict.fromkeys(CNJ.findall(texto + arq.name)))
            w.writerow([arq.relative_to(raiz), situacao, processos, " ".join(texto.split())[:300]])
    print("Lista em pasta.csv.", "; ".join(f"{s}: {n}" for s, n in contas.items()))


if __name__ == "__main__":
    main()
```
