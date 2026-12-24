# Procurar no diário por nome, OAB, processo ou assunto
> "tem publicação no nome da empresa X?", "acha as decisões sobre Y no TJRN"

A leitura de todo dia já é do Pauta (`diario`), e para acompanhar um nome sempre existe `vigiar`. Isto aqui é para uma pesquisa avulsa, como levantar os processos de um cliente novo.

- Só roda num **computador no Brasil**: o CNJ recusa nuvem e servidor. Sem isso, a pessoa pesquisa em comunica.pje.jus.br.
- Nome traz homônimo: confira as partes antes de dizer que é o cliente.
- Não achar não é não haver: citação e intimação pessoal não saem ali (página `fontes`).
- Publicação da equipe que faltava aqui: `registrar` tipo publicacao. O resto fica fora do Pauta.

`uv run diario.py --nomeParte "EMPRESA EXEMPLO LTDA" --siglaTribunal TJRN --desde 2026-01-01`
```python
# /// script
# requires-python = ">=3.11"
# ///
import argparse, csv, html, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import date

API = "https://comunicaapi.pje.jus.br/api/v1/comunicacao?"
FILTROS = (
    "nomeParte",
    "nomeAdvogado",
    "numeroOab",
    "ufOab",
    "numeroProcesso",
    "texto",
    "siglaTribunal",
)


def pedir(filtros):
    pedido = urllib.request.Request(
        API + urllib.parse.urlencode(filtros), headers={"User-Agent": "Mozilla/5.0"}
    )
    for vez in range(4):
        try:
            return json.load(urllib.request.urlopen(pedido, timeout=60))
        except urllib.error.HTTPError as erro:
            if erro.code == 403:
                sys.exit(
                    "O CNJ recusou este endereço: rode num computador comum, no Brasil, sem VPN."
                )
            if erro.code != 429 or vez == 3:
                raise
            time.sleep(61)  # o limite do CNJ é por minuto


def buscar(filtros):
    itens, pagina = [], 1
    while True:
        r = pedir({**filtros, "pagina": pagina, "itensPorPagina": 100})
        itens += r["items"]
        if len(r["items"]) < 100 or len(itens) >= 10_000:
            break
        pagina += 1
        time.sleep(1)
    if len(itens) < r["count"]:
        print(f"ATENÇÃO: o CNJ diz ter {r['count']} e vieram {len(itens)}. Divida por datas.")
    return itens


def limpo(texto):
    texto = re.sub(r"(?is)<(style|script)\b.*?</\1>|<[^<>]+>", " ", texto or "")
    return " ".join(html.unescape(texto).split())


def main():
    p = argparse.ArgumentParser()
    for f in FILTROS:
        p.add_argument("--" + f)
    p.add_argument("--desde", required=True)
    p.add_argument("--ate", default=date.today().isoformat())
    a = vars(p.parse_args())
    filtros = {f: a[f] for f in FILTROS if a[f]}
    if not set(filtros) - {"siglaTribunal", "ufOab"}:
        sys.exit("Diga ao menos um nome, OAB, processo ou texto.")
    filtros |= {"dataDisponibilizacaoInicio": a["desde"], "dataDisponibilizacaoFim": a["ate"]}
    itens = buscar(filtros)
    with open("publicacoes.csv", "x", newline="", encoding="utf-8-sig") as arq:
        saida = csv.writer(arq, delimiter=";")
        saida.writerow(["Data", "Processo", "Órgão", "Tipo", "Partes", "Texto"])
        for x in itens:
            partes = ", ".join(d.get("nome") or "" for d in x.get("destinatarios") or [])
            numero = x.get("numeroprocessocommascara")
            saida.writerow(
                [
                    x.get("data_disponibilizacao"),
                    numero,
                    x.get("nomeOrgao"),
                    x.get("tipoComunicacao"),
                    partes,
                    limpo(x.get("texto")),
                ]
            )
    print(len(itens), "publicações em publicacoes.csv")


if __name__ == "__main__":
    main()
```
