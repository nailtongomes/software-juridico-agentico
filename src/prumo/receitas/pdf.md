# Juntar PDFs e dividir no tamanho que o tribunal aceita
> "junta esses documentos", "o PJe recusou, está grande demais", "separa em partes"

**Pergunte:** a ordem dos arquivos e o limite de cada PDF. O limite muda de tribunal para tribunal e está na tela de envio: não chute.

Faz arquivos novos e não toca nos originais. Assinatura digital de um PDF se perde ao juntar: documento assinado vai separado.

`uv run pdf.py --limite 5 --saida documentos inicial.pdf procuracao.pdf rg.pdf`
```python
# /// script
# requires-python = ">=3.11"
# dependencies = ["pypdf[crypto]>=5"]
# ///
import argparse, io, sys
from pathlib import Path

from pypdf import PdfReader, PdfWriter


def montar(paginas):
    w = PdfWriter()
    for p in paginas:
        w.add_page(p)
    w.compress_identical_objects()
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


def dividir(paginas, limite):
    """Partes com o maior número de páginas que cabe em cada uma."""
    while paginas:
        cabe, nao_cabe, parte = 0, len(paginas) + 1, b""
        while nao_cabe - cabe > 1:
            meio = (cabe + nao_cabe) // 2 if cabe or nao_cabe <= len(paginas) else len(paginas)
            dados = montar(paginas[:meio])
            if len(dados) <= limite:
                cabe, parte = meio, dados
            else:
                nao_cabe = meio
        if not cabe:
            sys.exit("Uma página sozinha passa do limite: digitalize-a com menos qualidade.")
        yield cabe, parte
        paginas = paginas[cabe:]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("arquivos", nargs="+")
    p.add_argument("--limite", type=float, required=True, help="MB por arquivo")
    p.add_argument("--saida", default="documentos")
    a = p.parse_args()
    paginas = []
    for nome in a.arquivos:
        leitor = PdfReader(nome)
        if leitor.is_encrypted and not leitor.decrypt(""):
            sys.exit(f"{nome} tem senha: peça à pessoa um sem senha.")
        if leitor.get_fields() and any(
            c.get("/FT") == "/Sig" for c in leitor.get_fields().values()
        ):
            print(f"ATENÇÃO: {nome} tem assinatura digital, que se perde aqui.")
        paginas += leitor.pages
        print(f"{nome}: {len(leitor.pages)} páginas")
    partes = list(dividir(paginas, int(a.limite * 1_000_000)))
    for i, (quantas, dados) in enumerate(partes, 1):
        nome = Path(f"{a.saida}-{i}.pdf" if len(partes) > 1 else f"{a.saida}.pdf")
        with nome.open("xb") as arq:  # nunca por cima de um arquivo que existe
            arq.write(dados)
        print(f"{nome}: {quantas} páginas, {len(dados) / 1_000_000:.1f} MB")
    print(f"Total: {len(paginas)} páginas, nenhuma de fora.")


if __name__ == "__main__":
    main()
```

**Depois:** a pessoa abre e confere antes de protocolar. As partes vão para a pasta do caso.
