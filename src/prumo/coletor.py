"""Lê as publicações no DJEN a partir deste computador e entrega ao Prumo do escritório.

O CNJ recusa servidores de hospedagem, mesmo os do Brasil. Um computador do escritório ele atende:
por isso a leitura sai daqui. Usa só o Python (3.9 ou mais novo), sem instalar nada. Fala com dois
endereços: o do CNJ e o do Prumo. Não mexe nos arquivos deste computador; o caderno do dia fica
numa pasta temporária e é apagado em seguida. Se algo der errado, avisa o Prumo.

O endereço abaixo é pessoal: não mande este arquivo para outra pessoa.
"""

import hashlib
import html
import json
import os
import re
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile

PRUMO = "__PRUMO__"
CNJ = "https://comunicaapi.pje.jus.br/api/v1/comunicacao"
POR_PAGINA = 100
MAX_POR_PADRAO = 41  # o Prumo avisa quando uma busca acha mais que isso
MAX_POR_NOME = 1000
LIMITE = 2 * 60 * 60  # segundos: passou disso, travou


class Parar(Exception):
    pass


def pedir(url, corpo=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    cabecalho = {"Accept": "application/json", "User-Agent": "prumo-coletor"}
    if dados:
        cabecalho["Content-Type"] = "application/json"
    with urllib.request.urlopen(
        urllib.request.Request(url, dados, cabecalho), timeout=60
    ) as resposta:
        return json.loads(resposta.read().decode("utf-8"))


def no_cnj(url):
    """A resposta do CNJ, ou None se ele diz que não existe."""
    for tentativa in range(4):
        time.sleep(1)
        try:
            return pedir(url)
        except urllib.error.HTTPError as erro:
            if erro.code == 404:
                return None
            if erro.code == 403:
                raise Parar(
                    "O CNJ recusou este computador. Desligue a VPN, se houver, e confira se ele "
                    "está no Brasil, na internet do escritório ou de casa."
                ) from None
            espera = 61 if erro.code == 429 else 5
        except (OSError, ValueError):
            espera = 5
        if tentativa < 3:
            time.sleep(espera)
    raise Parar("O site do CNJ não respondeu. Tente de novo daqui a pouco.")


# ---------------------------------------------------------------- pela OAB e pelo nome


def ler(janela):
    if janela.get("nome"):  # o radar: processos novos contra um cliente
        quem = {"nomeParte": janela["nome"]}
    elif janela.get("processo"):  # cadastrado à mão: o que o diário já disse dele
        quem = {"numeroProcesso": janela["processo"]}
    else:
        uf, numero = janela["oab"].split()
        quem = {"numeroOab": numero, "ufOab": uf}
    itens, pagina = [], 1
    while True:
        params = {
            **quem,
            "dataDisponibilizacaoInicio": janela["de"],
            "dataDisponibilizacaoFim": janela["ate"],
            "itensPorPagina": POR_PAGINA,
            "pagina": pagina,
        }
        d = no_cnj(CNJ + "?" + urllib.parse.urlencode(params)) or {}
        novos = d.get("items")
        if d.get("status") != "success" or novos is None:
            raise Parar("O CNJ respondeu de um jeito que não entendi.")
        itens += novos
        total = d.get("count") or 0
        if janela.get("nome") and total > MAX_POR_NOME:
            return [], total  # nome comum demais: o Prumo avisa quem cuida do cliente
        if not novos or (len(novos) < POR_PAGINA and len(itens) >= total) or pagina >= 100:
            return itens, total
        pagina += 1


def de_quem(janela):
    if janela.get("processo"):
        return f"Processo {janela['processo']}"
    return f"Radar {janela['nome']}" if janela.get("nome") else f"OAB {janela['oab']}"


def pelas_oabs():
    novas, feitas = 0, set()
    while True:
        janelas = [
            j
            for j in pedir(PRUMO + "/janelas?processos=1")["janelas"]
            if (de_quem(j), j["de"], j["ate"]) not in feitas
        ]
        if not janelas:
            return novas
        for j in janelas:
            feitas.add((de_quem(j), j["de"], j["ate"]))
            itens, total = ler(j)
            r = pedir(PRUMO + "/entregar", {**j, "itens": itens, "total": total})
            novas += contar(f"{de_quem(j)}, de {j['de']} a {j['ate']}", r)


def quantos(n, um, varios):
    return f"{n} {um if n == 1 else varios}"


def contar(o_que, r):
    print(f"{o_que}: {quantos(r['novas'], 'nova', 'novas')}", flush=True)
    if r.get("processos"):
        novos = quantos(r["processos"], "processo novo", "processos novos")
        print(f"{novos} para conferir em “Chegou”", flush=True)
    if r.get("conferir"):
        print(f"{r['conferir']} para alguém conferir em “Chegou”", flush=True)
    for falha in r["falhas"]:
        print("ATENÇÃO: " + falha, flush=True)
    return r["novas"]


# ---------------------------------------------------------------- pelo caderno inteiro do tribunal


def limpar(texto):
    texto = re.sub(r"(?is)<(style|script)\b.*?</\1>", " ", str(texto or ""))
    return " ".join(html.unescape(re.sub(r"<[^<>]+>", " ", texto)).split())


def nome_normalizado(valor):
    texto = unicodedata.normalize("NFKD", str(valor)).encode("ascii", "ignore").decode()
    return " ".join(re.findall("[a-z0-9]+", texto.lower()))


class Peneira:
    """Separa o que pode ser do escritório. O Prumo confere de novo o que receber."""

    def __init__(self, p):
        self.advogados = {nome_normalizado(n) for n in p.get("advogados", [])}
        self.oabs, self.sal, self.processos = set(p["oabs"]), p["sal"], set(p["processos"])
        # as duas leituras de acento e maiúscula: na dúvida, passa
        self.buscas = [
            (i, re.compile(x, re.I | modo))
            for i, x in enumerate(p["textos"] + p["padroes"])
            for modo in (re.A, re.U)
        ]
        self.vezes = {}

    def serve(self, item):
        for a in item.get("destinatarioadvogados") or []:
            adv = (a or {}).get("advogado") or {}
            if nome_normalizado(adv.get("nome") or "") in self.advogados:
                return True
            numero = re.sub(r"\D", "", str(adv.get("numero_oab") or ""))
            uf = str(adv.get("uf_oab") or "").strip().upper()
            if numero and f"{uf} {int(numero)}" in self.oabs:
                return True
        numero = item.get("numeroprocessocommascara") or item.get("numero_processo") or ""
        numero = re.sub(r"\D", "", str(numero))
        if hashlib.sha256((self.sal + numero).encode()).hexdigest() in self.processos:
            return True
        texto = limpar(item.get("texto"))
        simples = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
        if self.advogados:
            inteiro = f" {nome_normalizado(texto)} "
            if any(f" {n} " in inteiro for n in self.advogados):
                return True
        for i, busca in self.buscas:
            if self.vezes.get(i, 0) < MAX_POR_PADRAO and (
                busca.search(texto) or busca.search(simples)
            ):
                self.vezes[i] = self.vezes.get(i, 0) + 1
                return True
        return False


def baixar(url, destino):
    if not url.startswith(("https://", "http://127.0.0.1")):
        raise Parar("O endereço do caderno não é seguro.")
    try:
        with urllib.request.urlopen(url, timeout=120) as r, open(destino, "wb") as f:
            while True:
                pedaco = r.read(1 << 20)
                if not pedaco:
                    return
                f.write(pedaco)
    except OSError:
        raise Parar("A internet caiu ao baixar o caderno.") from None


def peneirar(caminho, procura):
    peneira, achados = Peneira(procura), []
    try:
        with zipfile.ZipFile(caminho) as z:
            for nome in sorted(z.namelist()):
                if nome.lower().endswith(".json"):
                    dados = json.loads(z.read(nome))
                    itens = dados.get("items") if isinstance(dados, dict) else dados
                    achados += [x for x in itens if peneira.serve(x)]
    except (zipfile.BadZipFile, ValueError, TypeError, AttributeError):
        raise Parar("O caderno veio num formato que não conheço.") from None
    return achados


def pelos_cadernos():
    novas, procura = 0, pedir(PRUMO + "/cadernos")
    for c in procura["cadernos"]:
        d = no_cnj(f"{CNJ.rsplit('/', 1)[0]}/caderno/{c['tribunal']}/{c['dia']}/D")
        url, itens = str((d or {}).get("url") or ""), []
        if url:
            with tempfile.TemporaryDirectory() as pasta:
                caminho = os.path.join(pasta, "caderno.zip")
                baixar(url, caminho)
                itens = peneirar(caminho, procura)
        r = pedir(PRUMO + "/caderno", {**c, "itens": itens, "publicado": bool(url)})
        novas += contar(f"Caderno {c['tribunal']} de {c['dia']}", r)
    return novas


# ---------------------------------------------------------------- nunca falhar calado


def explicar(erro):
    if isinstance(erro, Parar):
        return str(erro)
    if isinstance(erro, urllib.error.HTTPError):
        try:
            mensagem = json.loads(erro.read().decode("utf-8")).get("mensagem")
        except (ValueError, AttributeError):
            mensagem = None
        return mensagem or f"O Prumo respondeu com erro {erro.code}."
    if isinstance(erro, OSError):
        return "Sem conexão com o Prumo. O que já foi entregue está guardado; rode de novo."
    return f"Erro inesperado no programa ({type(erro).__name__}: {erro})."


def avisar_prumo(motivo):
    try:
        pedir(PRUMO + "/falhou", {"motivo": motivo})
    except (OSError, ValueError):
        print("Também não consegui avisar o Prumo: avise a controladoria.", file=sys.stderr)


def travou():
    avisar_prumo("A leitura passou de duas horas e foi interrompida.")
    os._exit(1)


def principal():
    vigia = threading.Timer(LIMITE, travou)
    vigia.daemon = True
    vigia.start()
    try:
        novas = pelas_oabs() + pelos_cadernos()
    except Exception as erro:
        motivo = explicar(erro)
        avisar_prumo(motivo)
        sys.exit(motivo)
    entregues = quantos(novas, "publicação nova entregue", "publicações novas entregues")
    print(f"Pronto: {entregues} ao Prumo.")


if __name__ == "__main__":
    principal()
