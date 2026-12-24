# Atualizar um valor: correção e juros
> "atualiza esse valor até hoje", "quanto dá a condenação?", "faz a memória de cálculo"

A conta sai mês a mês, com os índices do Banco Central. **Quem escolhe índice, juros e datas é o advogado**: não escolha por ele.

**Pergunte:** o valor e a data dele; o que a sentença ou o contrato manda (índice, juros, desde quando); até que dia. A sentença manda mais que a regra geral.

**Regra geral de hoje**, se nada foi combinado nem decidido (Código Civil, arts. 389 e 406, com a Lei 14.905/2024): correção pelo IPCA e juros pela taxa legal, que o Banco Central publica desde 30/08/2024. São juros simples, por dia corrido, sobre o valor corrigido (Resolução CMN 5.171/2024). Para antes dessa data há discussão: mostre as opções. Fazenda Pública, trabalhista e tributário têm regra própria.

**Não use para:** Selic, tabela do tribunal ou contadoria. Aí vale a calculadora do próprio tribunal.

Cada --juros vale a partir da data dele: legal, ou a porcentagem ao mês. Índices: ipca, ipca-e, inpc, igpm, nenhum. A correção vai do mês do valor ao mês anterior ao final, e mês com índice negativo entra na conta.
`uv run calculo.py 10000 2023-05-10 2026-12-01 --indice ipca --juros 2023-06-01:1 --juros 2024-08-30:legal`
```python
# /// script
# requires-python = ">=3.11"
# ///
import argparse, csv, json, sys, time, urllib.request
from calendar import monthrange
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

SERIES = {"ipca": 433, "ipca-e": 10764, "inpc": 188, "igpm": 189, "legal": 29543}
LEGAL_DESDE = date(2024, 8, 30)


def serie(nome, de, ate):
    """{(ano, mês): taxa em %} publicada pelo Banco Central."""
    url = (
        f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{SERIES[nome]}/dados?formato=json"
        f"&dataInicial={de.replace(day=1):%d/%m/%Y}&dataFinal={ate:%d/%m/%Y}"
    )
    for vez in range(4):
        try:
            dados = json.load(urllib.request.urlopen(url, timeout=60))
            break
        except (OSError, ValueError) as erro:  # às vezes vem uma página no lugar dos dados
            if getattr(erro, "code", 0) == 404:  # nenhum mês do período saiu ainda
                return {}
            if vez == 3:
                sys.exit(f"O Banco Central não respondeu ({erro}). Tente mais tarde.")
            time.sleep(3)
    return {(int(x["data"][6:]), int(x["data"][3:5])): Decimal(x["valor"]) for x in dados}


def taxa(tabela, dia, nome):
    if (dia.year, dia.month) not in tabela:
        sys.exit(f"O índice {nome} de {dia:%m/%Y} ainda não saiu. Use uma data final anterior.")
    return tabela[dia.year, dia.month]


def corrigir(valor, de, ate, indice):
    """Do mês do valor até o mês anterior ao final, como nas tabelas dos tribunais."""
    linhas, dia, fim = [], de.replace(day=1), ate.replace(day=1)
    if indice == "nenhum" or dia >= fim:
        return valor, linhas
    tabela = serie(indice, dia, fim)
    while dia < fim:
        pct = taxa(tabela, dia, indice)
        valor *= 1 + pct / 100
        linhas.append([f"{dia:%m/%Y}", f"correção {indice}", f"{pct}%", f"{valor:.2f}"])
        dia = (dia + timedelta(days=32)).replace(day=1)
    return valor, linhas


def juros(periodos, ate):
    """Juros simples, por dia corrido. Soma das porcentagens."""
    total, linhas = Decimal(0), []
    for i, (de, qual) in enumerate(periodos):
        fim = periodos[i + 1][0] if i + 1 < len(periodos) else ate
        if qual == "legal" and de < LEGAL_DESDE:
            sys.exit("A taxa legal só existe desde 30/08/2024. Antes dela, diga outra taxa.")
        tabela = serie("legal", de, fim) if qual == "legal" else {}
        while de < fim:
            no_mes = monthrange(de.year, de.month)[1]
            prox = min(fim, de.replace(day=1) + timedelta(days=no_mes))
            mes = taxa(tabela, de, qual) if qual == "legal" else Decimal(qual)
            pct = mes * (prox - de).days / no_mes
            total += pct
            linhas.append(
                [f"{de:%m/%Y}", f"juros {qual}, {(prox - de).days} dias", f"{pct:.6f}%", ""]
            )
            de = prox
    return total, linhas


def main():
    p = argparse.ArgumentParser()
    p.add_argument("valor", type=Decimal)
    p.add_argument("de", type=date.fromisoformat)
    p.add_argument("ate", type=date.fromisoformat)
    p.add_argument("--indice", choices=[*list(SERIES)[:4], "nenhum"], required=True)
    p.add_argument("--juros", action="append", default=[], help="AAAA-MM-DD:legal ou :1")
    a = p.parse_args()
    if a.de > a.ate:
        sys.exit("A data final é anterior à do valor.")
    periodos = sorted((date.fromisoformat(x.split(":")[0]), x.split(":")[1]) for x in a.juros)
    corrigido, memoria = corrigir(a.valor, a.de, a.ate, a.indice)
    pct, dos_juros = juros(periodos, a.ate)
    centavos = lambda x: x.quantize(Decimal("0.01"), ROUND_HALF_UP)
    corrigido = centavos(corrigido)
    em_juros = centavos(corrigido * pct / 100)
    memoria += [
        *dos_juros,
        ["", "Valor corrigido", "", corrigido],
        ["", "Juros", f"{pct:.4f}%", em_juros],
        ["", "Total", "", corrigido + em_juros],
    ]
    with open("memoria-de-calculo.csv", "x", newline="", encoding="utf-8-sig") as arq:
        csv.writer(arq, delimiter=";").writerows([["Mês", "O quê", "Taxa", "Valor"], *memoria])
    print(f"Corrigido: {corrigido}  Juros ({pct:.4f}%): {em_juros}  Total: {corrigido + em_juros}")


if __name__ == "__main__":
    main()
```

**Depois:** diga as escolhas junto do resultado, com multa e honorários à parte. A memória vai para a pasta do caso, e o link, para o Pauta. É conta para o advogado conferir, não laudo.
