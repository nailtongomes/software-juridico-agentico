# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.27,<1"]
# ///
"""DJEN (CNJ): publicações do Diário de Justiça Eletrônico Nacional, pela API pública de consulta.

Linha de comando:

    uv run djen.py --processo 0801234-12.2024.8.20.0001 > publicacoes.jsonl
    uv run djen.py --arquivo numeros.txt --desde 2026-01-01 --enviar
    uv run djen.py --oab RN1234 --desde 2026-01-01 --enviar
    uv run djen.py --parte "EMPRESA EXEMPLO LTDA" --tribunal TJRN --desde 2026-01-01
    uv run djen.py --texto precatorio --tribunal TJRN --desde 2026-12-18 --ate 2026-12-18
    uv run djen.py --tribunais            # siglas aceitas em --tribunal

Jupyter (``import djen`` não lê argumentos nem imprime nada):

    import djen
    itens = djen.buscar(texto="precatorio", tribunal="TJRN", desde="2026-12-18", ate="2026-12-18")
    for numero in ["0801234-12.2024.8.20.0001", "0805678-90.2023.8.20.0001"]:
        print(numero, len(djen.buscar(processo=numero)))
    lote = djen.buscar_lote(open("numeros.txt").read().split(), desde="2026-01-01")
    capturas = djen.por_processo([p for pubs in lote.values() for p in pubs])
    djen.enviar(capturas)                 # opcional: entrega ao Datalake

A saída da linha de comando tem uma captura por processo, pronta para o Datalake.
``--enviar`` entrega direto.

Variáveis, só para ``--enviar``/``enviar()`` (no ambiente ou num ``.env`` da pasta atual):
DATALAKE_URL e DATALAKE_TOKEN (papel robo). A consulta ao DJEN não pede chave, mas o CNJ recusa
(403) acesso de fora do Brasil: rode de uma máquina no país.

Limites do CNJ: a consulta devolve no máximo 10.000 resultados (buscas por texto, nome, OAB,
número de processo, intervalo de datas ou 5 itens por página). Acima disso, aperte as datas ou
use o caderno do tribunal (coletor ``djen_caderno``). O ``count`` da resposta não é confiável com
100 itens por página; a paginação aqui vai até uma página incompleta.
"""

import argparse
import contextlib
import datetime
import html
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx

BASE = "https://comunicaapi.pje.jus.br/api/v1/"
API = BASE + "comunicacao"
POR_PAGINA = 100
TENTATIVAS = 4
LIMITE_CNJ = 10_000
CNJ = re.compile(r"\d{7}-?\d{2}\.?\d{4}\.?\d\.?\d{2}\.?\d{4}")
AGENTE = {"User-Agent": "coletor-djen/3 (httpx)"}
LIMITE_TEXTO = 25_000
_ESTILO_SCRIPT = re.compile(
    r"<(style|script)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL
)
_TAGS_HTML = re.compile(r"<[^<>]+>")
_ESPACOS_LINHA = re.compile(r"[ \t\r\f\v]+")
_LINHAS_VAZIAS = re.compile(r"\n{3,}")


def limpar_e_truncar(texto: str, limite: int = LIMITE_TEXTO) -> str:
    """Remove HTML e lixo de formatação; acima de ``2 * limite``, mantém início e fim."""
    if not texto:
        return ""
    sem_blocos = _ESTILO_SCRIPT.sub(" ", texto)
    sem_tags = _TAGS_HTML.sub(" ", sem_blocos)
    decodificado = html.unescape(sem_tags).replace("\xa0", " ")
    linhas = [
        _ESPACOS_LINHA.sub(" ", linha).strip() for linha in decodificado.splitlines()
    ]
    limpo = _LINHAS_VAZIAS.sub("\n\n", "\n".join(linhas)).strip()
    if limite > 0 and len(limpo) > 2 * limite:
        cortados = len(limpo) - 2 * limite
        return f"{limpo[:limite]}\n[... {cortados} caracteres truncados ...]\n{limpo[-limite:]}"
    return limpo


def ler_env(caminho: Path = Path(".env")) -> None:
    """Põe no ambiente o que está no ``.env`` local; o que já estiver definido vale mais."""
    if caminho.is_file():
        for linha in caminho.read_text(encoding="utf-8").splitlines():
            nome, igual, valor = linha.strip().removeprefix("export ").partition("=")
            if igual and nome and not nome.startswith("#"):
                os.environ.setdefault(nome.strip(), valor.strip().strip("\"'"))


def _data(valor: str | None, nome: str) -> datetime.date | None:
    if not valor:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(valor)):
        raise ValueError(f"{nome} deve estar em AAAA-MM-DD, veio {valor!r}")
    try:
        return datetime.date.fromisoformat(valor)
    except ValueError:
        raise ValueError(f"{nome} não é uma data válida: {valor!r}") from None


def _periodo(desde: str | None, ate: str | None) -> None:
    inicio, fim = _data(desde, "desde"), _data(ate, "ate")
    if inicio and fim and inicio > fim:
        raise ValueError(f"desde ({desde}) é depois de ate ({ate})")


def _espera_429(r: httpx.Response) -> float:
    try:
        return max(1.0, float(r.headers.get("retry-after", "")))
    except ValueError:
        return 60.0  # o DJEN orienta esperar 1 minuto


def chamar(http: httpx.Client, metodo: str, url: str, **kw: Any) -> httpx.Response:
    """Insiste em queda de rede e 5xx (espera dobrando) e em 429 (Retry-After ou 60 s)."""
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            r = http.request(metodo, url, **kw)
        except httpx.TransportError:
            if tentativa == TENTATIVAS:
                raise
        else:
            if (
                r.status_code != 429 and r.status_code < 500
            ) or tentativa == TENTATIVAS:
                r.raise_for_status()
                return r
            if r.status_code == 429:
                time.sleep(_espera_429(r))
                continue
        time.sleep(2**tentativa)
    raise AssertionError


def _cliente() -> httpx.Client:
    return httpx.Client(timeout=60, headers=AGENTE, follow_redirects=True)


def _recusa(exc: httpx.HTTPStatusError) -> None:
    if exc.response.status_code == 403:
        raise RuntimeError(
            "O DJEN recusou (403): ele só atende acesso a partir do Brasil."
        ) from exc
    raise exc


def buscar(
    processo: str | None = None,
    oab: str | None = None,
    numero_oab: str | None = None,
    uf_oab: str | None = None,
    advogado: str | None = None,
    parte: str | None = None,
    texto: str | None = None,
    tribunal: str | None = None,
    orgao_id: int | str | None = None,
    meio: str | None = None,
    numero_comunicacao: int | str | None = None,
    desde: str | None = None,
    ate: str | None = None,
    itens_por_pagina: int = POR_PAGINA,
    max_itens: int = 2000,
    pausa: float = 0.3,
    http: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """Todas as publicações que casam com os filtros, página a página.

    ``oab`` junta UF e número (RN1234); ou use ``numero_oab`` e ``uf_oab``. ``meio``: D (diário)
    ou E (edital). Datas em AAAA-MM-DD; ``desde`` depois de ``ate`` dá ValueError.
    Para quando uma página vem incompleta ou quando junta ``max_itens``.
    """
    _periodo(desde, ate)
    if meio and meio.upper() not in ("D", "E"):
        raise ValueError('meio deve ser "D" (diário) ou "E" (edital)')
    if oab:
        achada = re.fullmatch(r"([A-Za-z]{2})[\s/-]*(\d+[A-Za-z]?)", oab.strip())
        if not achada:
            raise ValueError(f"oab no formato RN1234, veio {oab!r}")
        uf_oab, numero_oab = achada[1].upper(), achada[2]
    if not (processo or numero_oab or advogado or parte or texto or tribunal):
        raise ValueError(
            "informe ao menos processo, oab, advogado, parte, texto ou tribunal"
        )
    por_pagina = (
        5 if int(itens_por_pagina) <= 5 else POR_PAGINA
    )  # o CNJ só aceita 5 ou 100
    filtros = {
        "numeroProcesso": re.sub(r"\D", "", processo or "") or None,
        "numeroOab": numero_oab,
        "ufOab": uf_oab.upper() if uf_oab else None,
        "nomeAdvogado": advogado,
        "nomeParte": parte,
        "texto": texto,
        "siglaTribunal": tribunal.upper() if tribunal else None,
        "orgaoId": orgao_id,
        "meio": meio.upper() if meio else None,
        "numeroComunicacao": numero_comunicacao,
        "dataDisponibilizacaoInicio": desde or None,
        "dataDisponibilizacaoFim": ate or None,
    }
    filtros = {k: v for k, v in filtros.items() if v not in (None, "")}
    itens: list[dict[str, Any]] = []
    vistos: set[Any] = set()
    pagina = 1
    with contextlib.nullcontext(http) if http else _cliente() as cliente:
        while True:
            try:
                r = chamar(
                    cliente,
                    "GET",
                    API,
                    params={**filtros, "pagina": pagina, "itensPorPagina": por_pagina},
                ).json()
            except httpx.HTTPStatusError as exc:
                _recusa(exc)
            if r.get("status") not in (None, "success"):
                raise RuntimeError(
                    f"o DJEN respondeu status {r.get('status')!r}: {r.get('message')}"
                )
            novos = r.get("items") or []
            for item in novos:
                chave = item.get("id")
                if chave is None or chave not in vistos:
                    itens.append(item)
                    vistos.add(chave)
            if len(novos) < por_pagina:
                return itens
            if len(itens) >= max_itens:
                print(
                    f"parei em {max_itens} publicações e ainda há mais: aperte os filtros, "
                    "aumente max_itens/--max ou use o caderno (djen_caderno)",
                    file=sys.stderr,
                )
                return itens[:max_itens]
            if len(itens) >= LIMITE_CNJ:
                print(
                    "a consulta chegou ao limite de 10.000 resultados do CNJ: o resto não vem. "
                    "Divida por datas ou use o caderno do tribunal (djen_caderno)",
                    file=sys.stderr,
                )
                return itens
            pagina += 1
            if pausa:
                time.sleep(pausa)


def buscar_lote(
    processos: list[str] | str, pausa: float = 0.5, **filtros: Any
) -> dict[str, list[dict[str, Any]]]:
    """Busca vários processos. Devolve ``{número como veio: publicações}``.

    ``processos`` pode ser uma lista ou um texto (acha todo CNJ nele). Repetidos contam uma vez.
    ``filtros`` são os mesmos de ``buscar`` (desde, ate, tribunal...). Processo que falhar na
    rede fica com lista vazia e o erro sai no stderr.
    """
    if isinstance(processos, str):
        processos = CNJ.findall(processos)
    numeros = list(dict.fromkeys(p.strip() for p in processos if p and p.strip()))
    resultado: dict[str, list[dict[str, Any]]] = {}
    with _cliente() as cliente:
        for i, numero in enumerate(numeros):
            if i and pausa:
                time.sleep(pausa)
            try:
                resultado[numero] = buscar(processo=numero, http=cliente, **filtros)
            except httpx.HTTPError as exc:
                print(f"{numero}: {exc}", file=sys.stderr)
                resultado[numero] = []
    return resultado


def listar_tribunais(http: httpx.Client | None = None) -> list[dict[str, Any]]:
    """Tribunais do DJEN, um por linha: uf, sigla, nome, dataUltimoEnvio."""
    with contextlib.nullcontext(http) if http else _cliente() as cliente:
        try:
            dados = chamar(cliente, "GET", BASE + "comunicacao/tribunal").json()
        except httpx.HTTPStatusError as exc:
            _recusa(exc)
    grupos = dados if isinstance(dados, list) else dados.get("items") or []
    return [
        {"uf": g.get("uf"), **inst}
        for g in grupos
        for inst in g.get("instituicoes") or []
    ]


def mascara_cnj(numero: str) -> str:
    """20 dígitos viram NNNNNNN-DD.AAAA.J.TR.OOOO; o que não tiver 20 dígitos volta como veio."""
    d = re.sub(r"\D", "", str(numero))
    if len(d) != 20:
        return str(numero)
    return f"{d[:7]}-{d[7:9]}.{d[9:13]}.{d[13]}.{d[14:16]}.{d[16:]}"


def por_processo(
    itens: list[dict[str, Any]], origem: str = API, truncar: int = LIMITE_TEXTO
) -> list[dict[str, Any]]:
    """Uma captura do Datalake por processo (fonte djen, tipo publicacao).

    Tira anotações internas (chaves que começam com ``_``), põe a máscara do CNJ quando falta,
    limpa HTML do texto e trunca o miolo acima de ``2 * truncar`` (padrão 25k + 25k; 0 desativa
    o corte). Não altera os dicionários originais em memória.
    """
    grupos: dict[str, list[dict[str, Any]]] = {}
    sem_numero = 0
    for bruto in itens:
        item = {k: v for k, v in bruto.items() if not k.startswith("_")}
        numero = item.get("numeroprocessocommascara") or item.get("numero_processo")
        if not numero:
            sem_numero += 1
            continue
        numero = mascara_cnj(str(numero))
        if not item.get("numeroprocessocommascara"):
            item["numeroprocessocommascara"] = numero
        if isinstance(item.get("texto"), str):
            item["texto"] = limpar_e_truncar(item["texto"], truncar)
        grupos.setdefault(numero, []).append(item)
    if sem_numero:
        print(
            f"{sem_numero} publicação(ões) sem número de processo ficaram de fora",
            file=sys.stderr,
        )
    return [
        {
            "fonte": "djen",
            "entidade": numero,
            "tipo": "publicacao",
            "motor": "djen",
            "origem": origem,
            "conteudo": {"status": "success", "count": len(lista), "items": lista},
        }
        for numero, lista in grupos.items()
    ]


def enviar(
    capturas: list[dict[str, Any]],
    url: str | None = None,
    token: str | None = None,
    http: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """Entrega as capturas em ``/v1/brutos:lote``, de 10 em 10. Lê DATALAKE_URL/DATALAKE_TOKEN."""
    ler_env()
    url = url or os.environ.get("DATALAKE_URL")
    token = token or os.environ.get("DATALAKE_TOKEN")
    if not url or not token:
        raise RuntimeError(
            "enviar precisa de DATALAKE_URL e DATALAKE_TOKEN no ambiente ou no .env"
        )
    resultados: list[dict[str, Any]] = []
    with contextlib.nullcontext(http) if http else _cliente() as cliente:
        for i in range(0, len(capturas), 10):
            r = chamar(
                cliente,
                "POST",
                url.rstrip("/") + "/v1/brutos:lote",
                json={"itens": capturas[i : i + 10]},
                headers={
                    "Authorization": f"Bearer {token}",
                    "User-Agent": "mcp-client/1.0",
                },
            )
            for x in r.json()["resultados"]:
                resultados.append(x)
                print(x["chave"], x["status"], x.get("erro", ""), file=sys.stderr)
    return resultados


def main(argv: list[str] | None = None, http: httpx.Client | None = None) -> int:
    parser = argparse.ArgumentParser(description="Busca publicações no DJEN.")
    parser.add_argument(
        "processos", nargs="*", help="números CNJ, com ou sem pontuação"
    )
    parser.add_argument("--processo", help="número CNJ")
    parser.add_argument(
        "--arquivo", type=Path, help="texto ou CSV: usa todo CNJ que achar"
    )
    parser.add_argument("--oab", help="UF e número: RN1234")
    parser.add_argument("--advogado", help="nome do advogado")
    parser.add_argument("--parte", help="nome da parte")
    parser.add_argument("--texto", help="palavra ou trecho no texto da publicação")
    parser.add_argument("--tribunal", help="sigla: TJRN, TRT21")
    parser.add_argument("--orgao", help="id do órgão (orgaoId)")
    parser.add_argument(
        "--meio", choices=["D", "E", "d", "e"], help="D diário, E edital"
    )
    parser.add_argument("--comunicacao", help="número da comunicação")
    parser.add_argument("--desde", help="disponibilizada a partir de AAAA-MM-DD")
    parser.add_argument("--ate", help="disponibilizada até AAAA-MM-DD")
    parser.add_argument("--max", type=int, default=2000, help="teto de publicações")
    parser.add_argument(
        "--pausa", type=float, default=0.5, help="segundos entre processos do lote"
    )
    parser.add_argument(
        "--truncar",
        type=int,
        default=LIMITE_TEXTO,
        help="caracteres mantidos no início e no fim do texto (padrão 25000; 0 desativa corte)",
    )
    parser.add_argument(
        "--tribunais", action="store_true", help="lista as siglas e sai"
    )
    parser.add_argument("--enviar", action="store_true", help="entrega ao Datalake")
    args = parser.parse_args(argv)
    ler_env()

    if args.tribunais:
        for t in listar_tribunais(http):
            print(
                t.get("sigla"), t.get("nome"), t.get("dataUltimoEnvio") or "", sep="\t"
            )
        return 0

    texto = " ".join([*args.processos, args.processo or ""])
    if args.arquivo:
        texto += "\n" + args.arquivo.read_text(encoding="utf-8")
    numeros = list(dict.fromkeys(CNJ.findall(texto)))
    if args.processo and not numeros:
        parser.error(f"--processo não é um número CNJ: {args.processo}")
    if not (
        numeros
        or args.oab
        or args.advogado
        or args.parte
        or args.texto
        or args.tribunal
    ):
        parser.error(
            "informe processo, --arquivo, --oab, --advogado, --parte, --texto ou --tribunal"
        )
    comuns: dict[str, Any] = {
        "oab": args.oab,
        "advogado": args.advogado,
        "parte": args.parte,
        "texto": args.texto,
        "tribunal": args.tribunal,
        "orgao_id": args.orgao,
        "meio": args.meio,
        "numero_comunicacao": args.comunicacao,
        "desde": args.desde,
        "ate": args.ate,
        "max_itens": args.max,
    }
    try:
        _periodo(args.desde, args.ate)
        if len(numeros) > 1 or (numeros and args.arquivo):
            lote = buscar_lote(numeros, pausa=args.pausa, **comuns)
            for numero, pubs in lote.items():
                print(f"{numero}: {len(pubs)} publicação(ões)", file=sys.stderr)
            achados = [p for pubs in lote.values() for p in pubs]
        else:
            achados = buscar(
                processo=numeros[0] if numeros else None, http=http, **comuns
            )
    except ValueError as exc:
        parser.error(str(exc))
    except RuntimeError as exc:
        sys.exit(str(exc))
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 403:
            sys.exit("O DJEN recusou (403): ele só atende acesso a partir do Brasil.")
        raise
    if args.truncar < 0:
        parser.error("--truncar não pode ser negativo")
    itens = por_processo(achados, truncar=args.truncar)
    print(
        f"{len(achados)} publicação(ões) de {len(itens)} processo(s)", file=sys.stderr
    )
    if args.enviar:
        if itens:
            try:
                enviar(itens, http=http)
            except RuntimeError as exc:
                sys.exit(str(exc))
    else:
        for item in itens:
            print(json.dumps(item, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
