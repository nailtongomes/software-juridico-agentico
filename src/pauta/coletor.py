"""Lê as publicações no DJEN a partir deste computador e entrega ao Pauta do escritório.

Para quando o servidor do escritório fica fora do Brasil: o CNJ só atende endereços daqui.
Usa só o Python (3.9 ou mais novo), sem instalar nada. Fala com dois endereços: o do CNJ e o do
Pauta. Não lê nem grava arquivo neste computador.

O endereço abaixo é pessoal: não mande este arquivo para outra pessoa.
"""

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PAUTA = "__PAUTA__"
CNJ = "https://comunicaapi.pje.jus.br/api/v1/comunicacao"
POR_PAGINA = 100


class Parar(Exception):
    pass


def pedir(url, corpo=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    cabecalho = {"Accept": "application/json", "User-Agent": "pauta-coletor"}
    if dados:
        cabecalho["Content-Type"] = "application/json"
    with urllib.request.urlopen(
        urllib.request.Request(url, dados, cabecalho), timeout=60
    ) as resposta:
        return json.loads(resposta.read().decode("utf-8"))


def no_cnj(params):
    url = CNJ + "?" + urllib.parse.urlencode(params)
    for tentativa in range(4):
        time.sleep(1)
        try:
            return pedir(url)
        except urllib.error.HTTPError as erro:
            if erro.code == 403:
                raise Parar(
                    "O CNJ recusou este computador. Desligue a VPN, se houver, e confira se ele "
                    "está no Brasil."
                ) from None
            espera = 61 if erro.code == 429 else 5
        except (urllib.error.URLError, TimeoutError, ValueError):
            espera = 5
        if tentativa < 3:
            time.sleep(espera)
    raise Parar("O site do CNJ não respondeu. Tente de novo daqui a pouco.")


def ler(janela):
    uf, numero = janela["oab"].split()
    itens, pagina = [], 1
    while True:
        d = no_cnj(
            {
                "numeroOab": numero,
                "ufOab": uf,
                "dataDisponibilizacaoInicio": janela["de"],
                "dataDisponibilizacaoFim": janela["ate"],
                "itensPorPagina": POR_PAGINA,
                "pagina": pagina,
            }
        )
        novos = d.get("items")
        if d.get("status") != "success" or novos is None:
            raise Parar("O CNJ respondeu de um jeito que não entendi.")
        itens += novos
        total = d.get("count") or 0
        if not novos or (len(novos) < POR_PAGINA and len(itens) >= total) or pagina >= 100:
            return itens, total
        pagina += 1


def principal():
    novas, feitas = 0, set()
    while True:
        janelas = [
            j
            for j in pedir(PAUTA + "/janelas")["janelas"]
            if (j["oab"], j["de"], j["ate"]) not in feitas
        ]
        if not janelas:
            break
        for j in janelas:
            feitas.add((j["oab"], j["de"], j["ate"]))
            itens, total = ler(j)
            r = pedir(PAUTA + "/entregar", {**j, "itens": itens, "total": total})
            novas += r["novas"]
            print(f"OAB {j['oab']}, de {j['de']} a {j['ate']}: {r['novas']} novas", flush=True)
            for falha in r["falhas"]:
                print("ATENÇÃO: " + falha, flush=True)
    print(f"Pronto: {novas} publicações novas entregues ao Pauta.")


if __name__ == "__main__":
    try:
        principal()
    except Parar as erro:
        sys.exit(str(erro))
    except urllib.error.HTTPError as erro:
        try:
            mensagem = json.loads(erro.read().decode("utf-8")).get("mensagem")
        except ValueError:
            mensagem = None
        sys.exit(mensagem or f"O Pauta respondeu com erro {erro.code}.")
    except urllib.error.URLError:
        sys.exit("Sem conexão com o Pauta. O que já foi entregue está guardado; rode de novo.")
