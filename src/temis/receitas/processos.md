# Completar vara, classe e assunto dos processos
> "completa a vara e a classe", "de que vara é este processo antigo?"

Vem do DataJud, a base pública do CNJ. É atrasada: não diz o que há de novo, não serve para prazo, e não traz parte nem processo sigiloso.

1. Junte os números: `buscar` tipo processo, ou a lista que a pessoa tem.
2. Rode com 3 números e mostre. Cada consulta leva até 50 processos do mesmo tribunal e demora perto de um minuto: carteira grande roda em segundo plano.
3. O CNJ às vezes responde vazio para processo que existe. O script pergunta duas vezes; ainda assim, “não achado” não é “não existe”: diga quais foram.
4. Leve o `processos.csv` ao Têmis: `importar` (sócio), a tela “Trazer ou levar dados” ou o endereço de um agente. Preenche só o vazio, e o sócio vê o que ficou diferente antes de gravar.

`uv run processos.py numeros.txt`
```python
# /// script
# requires-python = ">=3.11"
# ///
import csv, html, json, re, sys, time, urllib.request
from collections import defaultdict
from pathlib import Path

UF = "ac al ap am ba ce df es go ma mt ms mg pa pb pr pe pi rj rn rs ro rr sc se sp to".split()
CHAVE = "https://datajud-wiki.cnj.jus.br/api-publica/acesso/"
LOTE = 50
CAMPOS = "numeroProcesso classe assuntos orgaoJulgador dataAjuizamento movimentos.dataHora".split()


def abrir(url, corpo=None, **cabecalho):
    cabecalho |= {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    for vez in range(3):
        try:
            pedido = urllib.request.Request(url, corpo, cabecalho)
            return urllib.request.urlopen(pedido, timeout=90).read().decode()
        except OSError:
            if vez == 2:
                raise
            time.sleep(5)


def tribunal(n):
    ramo, tr = n[13], int(n[14:16])
    if ramo == "8" and 1 <= tr <= 27:
        return "tjdft" if UF[tr - 1] == "df" else "tj" + UF[tr - 1]
    if ramo in "45" and tr:
        return f"{'trf' if ramo == '4' else 'trt'}{tr}"
    raise ValueError("tribunal fora desta consulta")


def nomes(x):  # às vezes vem lista dentro de lista
    return [y for i in x for y in nomes(i)] if isinstance(x, list) else [x.get("nome", "")]


def linha(numero, fontes):
    def ultimo(f):
        return max((str(m.get("dataHora")) for m in f.get("movimentos") or []), default="")

    f = max(fontes, key=ultimo)  # a instância com o movimento mais recente
    dia = min(re.sub(r"\D", "", str(x.get("dataAjuizamento") or "9")) for x in fontes)
    dia = f"{dia[:4]}-{dia[4:6]}-{dia[6:8]}" if len(dia) >= 8 else ""
    um = lambda c: (f.get(c) or {}).get("nome", "")
    return [
        numero,
        um("classe"),
        "; ".join(nomes(f.get("assuntos") or [])[:3]),
        um("orgaoJulgador"),
        dia,
    ]


def consultar(sigla, lote, chave):
    """{número: o que cada instância traz}. Resposta pela metade vira erro, não vira "não achado"."""
    corpo = {
        "size": 1000,
        "_source": CAMPOS,
        "query": {"bool": {"should": [{"match": {"numeroProcesso": n}} for n in lote]}},
    }
    url = f"https://api-publica.datajud.cnj.jus.br/api_publica_{sigla}/_search"
    r = json.loads(abrir(url, json.dumps(corpo).encode(), Authorization=f"APIKey {chave}"))
    if r.get("timed_out") or r["_shards"]["failed"]:
        raise OSError("o DataJud respondeu pela metade")
    achados = defaultdict(list)
    for x in r["hits"]["hits"]:
        achados[x["_source"]["numeroProcesso"]].append(x["_source"])
    return achados


def main():
    achei = re.findall(r"\d{7}-?\d\d\.?\d{4}\.?\d\.?\d\d\.?\d{4}", Path(sys.argv[1]).read_text())
    por_tribunal, faltou = defaultdict(list), []
    numeros = dict.fromkeys(re.sub(r"\D", "", x) for x in achei)
    for n in numeros:
        try:
            por_tribunal[tribunal(n)].append(n)
        except ValueError as erro:
            faltou.append(f"{n}: {erro}")
    pagina = html.unescape(re.sub(r"<[^>]*>", " ", abrir(CHAVE)))
    chave = re.search(r"APIKey\s+([\w+/=-]{40,})", pagina)[1]
    lotes = [
        (s, ns[i : i + LOTE]) for s, ns in por_tribunal.items() for i in range(0, len(ns), LOTE)
    ]
    with open("processos.csv", "x", newline="", encoding="utf-8-sig") as arq:
        saida = csv.writer(arq, delimiter=";")
        saida.writerow(["Número do processo", "Classe", "Assunto", "Vara", "Ajuizado em"])
        for sigla, lote in lotes:
            try:
                achados = consultar(sigla, lote, chave)
                if resto := [n for n in lote if n not in achados]:
                    achados |= consultar(sigla, resto, chave)
            except (OSError, ValueError, KeyError) as erro:
                faltou += [f"{n}: NÃO CONSULTADO, {erro}" for n in lote]
                continue
            saida.writerows(linha(n, achados[n]) for n in lote if n in achados)
            faltou += [f"{n}: não achado" for n in lote if n not in achados]
            arq.flush()
            print(f"{sigla}: {len(achados)} de {len(lote)}", flush=True)
    print(f"{len(numeros)} números. Ficaram de fora {len(faltou)}:", *faltou, sep="\n")


if __name__ == "__main__":
    main()
```
