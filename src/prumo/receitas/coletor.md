# Entregar ao Prumo o que outro programa leu do tribunal
> "meu robô já baixa as movimentações", "o Alfred lê o PJe", "joga esse CSV do sistema no Prumo"

Quem lê o tribunal é o programa, a extensão ou a IA da pessoa, no computador dela e com o login dela. Esta receita só entrega: publicação e processo novo caem em “Chegou”; andamento, em “Mudou” na lista de quem responde pelo caso. Nada se repete.

1. Um sócio cria o endereço em `link_da_tela` "agentes", com “Trazer do tribunal”. Ele é uma chave: fica na variável `PRUMO_ENDERECO` do computador, fora do código e da conversa.
2. Salve o que foi lido em JSON (uma lista) ou CSV, com estes nomes de coluna. Os com * são obrigatórios:
   - **movimentacoes**: processo*, data*, texto*, codigo
   - **publicacoes**: processo*, disponibilizada_em*, teor*, codigo, link
   - **processos_novos**: numero*, cliente* (nome ou CNPJ de quem é réu), classe, orgao, partes, ajuizado_em, sigiloso
3. Rode. Ele ensaia com 5, mostra o que não entraria e só manda tudo com "--gravar".
4. Mostre à pessoa a lista do que ficou de fora. Mandar de novo não repete.

- "codigo" é o número do ato na origem. Sem ele, dois atos iguais no mesmo dia viram um.
- Movimentação não vira prazo. O prazo conta da publicação ou da intimação, e uma pessoa escolhe a data.
- **Ler intimação pendente no tribunal pode começar o prazo** (Lei 11.419/2006, art. 5º). O programa lê só o que já está aberto.
- Coluna com senha, certificado ou sessão recusa o envio inteiro.

`uv run coletor.py movimentacoes lidas.csv --sistema "PJe TJRN" --gravar`
```python
# /// script
# requires-python = ">=3.11"
# ///
import argparse, csv, io, json, os, sys, urllib.error, urllib.request
from pathlib import Path

LOTE = 500  # cada envio conta no limite do dia


def ler(arquivo):
    texto = Path(arquivo).read_text(encoding="utf-8-sig")
    if arquivo.lower().endswith(".json"):
        return json.loads(texto)
    separador = ";" if texto.split("\n")[0].count(";") else ","
    return list(csv.DictReader(io.StringIO(texto, newline=""), delimiter=separador))


def mandar(corpo):
    pedido = urllib.request.Request(
        os.environ["PRUMO_ENDERECO"].rstrip("/") + "/dados",
        json.dumps(corpo).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        return json.load(urllib.request.urlopen(pedido, timeout=120))
    except urllib.error.HTTPError as erro:
        sys.exit(f"PAROU, o Prumo recusou: {erro.read().decode()}")


def contar(r, comeco):
    print(f"{r['itens']} itens: {r['novos']} novos, {r['repetidos']} já estavam.")
    for x in r["fora"]:
        linhas = ", ".join(str(comeco + n) for n in x["linhas"])
        print(f"  FORA {x['quantos']}: {x['motivo']} {x['como']} Itens: {linhas}")
    return sum(x["quantos"] for x in r["fora"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("assunto", choices=["movimentacoes", "publicacoes", "processos_novos"])
    p.add_argument("arquivo")
    p.add_argument("--sistema", required=True)
    p.add_argument("--gravar", action="store_true")
    a = p.parse_args()
    if not os.environ.get("PRUMO_ENDERECO"):
        sys.exit("Falta PRUMO_ENDERECO: um sócio cria em Agentes de IA.")
    itens = ler(a.arquivo)
    if not itens:
        sys.exit("O arquivo não tem nenhum item.")
    corpo = {"sistema": a.sistema, "assunto": a.assunto}
    if not a.gravar:
        contar(mandar({**corpo, "linhas": itens[:5], "ensaio": True}), 0)
        print(
            f"Ensaio: nada foi gravado. Está certo? Rode com --gravar para mandar os {len(itens)}."
        )
        return
    fora = 0
    for i in range(0, len(itens), LOTE):
        fora += contar(mandar({**corpo, "linhas": itens[i : i + LOTE]}), i)
    print(f"Pronto: {len(itens)} itens lidos, {fora} de fora.")


if __name__ == "__main__":
    main()
```
