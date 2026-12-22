# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.27,<1"]
# ///
"""DJEN (CNJ): caderno de publicações de um tribunal, baixado inteiro e filtrado na sua máquina.

Para monitorar nomes, OABs ou termos com muitas consultas: um download por tribunal e dia,
depois quantas buscas quiser, sem gastar o limite de requisições da consulta.

Linha de comando:

    uv run djen_caderno.py TJRN 2026-12-18 --termo precatorio --termo "empresa exemplo"
    uv run djen_caderno.py TJRN --desde 2026-12-14 --ate 2026-12-18 --regex 'RPV|precatorio'
    uv run djen_caderno.py TJRN 2026-12-18 --meio E --termo "edital" --enviar

Sem --termo/--regex, só baixa e guarda o caderno no cache. A saída tem uma captura por
processo, pronta para o Datalake; ``--enviar`` entrega direto.

Jupyter:

    import djen_caderno as dc
    zip_ = dc.baixar_caderno("TJRN", "2026-12-18")          # 2ª chamada lê do cache
    itens = dc.carregar_caderno(zip_)
    achados = dc.filtrar(itens, termos=["precatorio"], regexes=[r"RPV"])
    semana = dc.varrer_periodo("TJRN", "2026-12-14", "2026-12-18", termos=["precatorio"])
    capturas = dc.agrupar_por_processo(semana)
    dc.enviar(capturas)                                       # opcional

``filtrar`` procura no texto, nos nomes das partes e nos nomes e OABs dos advogados, sem
diferença de acento ou caixa (a não ser com ``ignorar_acentos=False``). Devolve os itens
originais; com ``anotar=True``, cópias com ``_termos`` dizendo o que casou.

Variáveis, só para ``--enviar``/``enviar()`` (no ambiente ou num ``.env`` da pasta atual):
DATALAKE_URL e DATALAKE_TOKEN (papel robo). O DJEN recusa (403) acesso de fora do Brasil.
Os cadernos do dia saem a partir das 03:00.
"""

import argparse
import contextlib
import datetime
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
import zipfile
from pathlib import Path
from typing import Any

import httpx

BASE = "https://comunicaapi.pje.jus.br/api/v1/"
CACHE = ".cache/djen_cadernos"
TENTATIVAS = 4
AGENTE = {"User-Agent": "coletor-djen-caderno/2 (httpx)"}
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


def _data(valor: str, nome: str) -> datetime.date:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(valor)):
        raise ValueError(f"{nome} deve estar em AAAA-MM-DD, veio {valor!r}")
    try:
        return datetime.date.fromisoformat(valor)
    except ValueError:
        raise ValueError(f"{nome} não é uma data válida: {valor!r}") from None


def _meio(meio: str) -> str:
    meio = (meio or "D").upper()
    if meio not in ("D", "E"):
        raise ValueError('meio deve ser "D" (diário) ou "E" (edital)')
    return meio


def _espera_429(r: httpx.Response) -> float:
    try:
        return max(1.0, float(r.headers.get("retry-after", "")))
    except ValueError:
        return 60.0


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
    return httpx.Client(timeout=120, headers=AGENTE, follow_redirects=True)


def _zip_ok(caminho: Path) -> bool:
    try:
        with zipfile.ZipFile(caminho) as z:
            return z.testzip() is None
    except (zipfile.BadZipFile, OSError):
        return False


def baixar_caderno(
    tribunal: str,
    data: str,
    meio: str = "D",
    cache_dir: str | Path = CACHE,
    forcar: bool = False,
    http: httpx.Client | None = None,
) -> Path | None:
    """Baixa o caderno do tribunal no dia e devolve o caminho do ZIP no cache.

    Se o ZIP já está no cache, não baixa de novo (``forcar=True`` baixa outra vez). Devolve
    ``None`` quando não há caderno (404), quando ele ainda não foi processado, foi cancelado
    ou não tem comunicações; o motivo sai no stderr.
    """
    tribunal, meio = tribunal.strip().upper(), _meio(meio)
    _data(data, "data")
    if not re.fullmatch(r"[A-Z0-9]+", tribunal):
        raise ValueError(f"sigla de tribunal inválida: {tribunal!r}")
    pasta = Path(cache_dir)
    destino = pasta / f"{tribunal}-{meio}-{data}.zip"
    if destino.is_file() and not forcar and _zip_ok(destino):
        return destino
    with contextlib.nullcontext(http) if http else _cliente() as cliente:
        try:
            meta = chamar(
                cliente, "GET", f"{BASE}caderno/{tribunal}/{data}/{meio}"
            ).json()
        except httpx.HTTPStatusError as exc:
            codigo = exc.response.status_code
            if codigo == 404:
                print(f"{tribunal} {data} {meio}: não há caderno", file=sys.stderr)
                return None
            if codigo == 400:
                try:
                    motivo = exc.response.json().get("erro")
                except ValueError:
                    motivo = None
                print(
                    f"{tribunal} {data} {meio}: {motivo or 'pedido recusado (400)'}",
                    file=sys.stderr,
                )
                return None
            if codigo == 403:
                raise RuntimeError(
                    "O DJEN recusou (403): ele só atende acesso a partir do Brasil."
                ) from exc
            raise
        status = str(meta.get("status") or "")
        if status.casefold() != "processado" or not meta.get("url"):
            print(
                f"{tribunal} {data} {meio}: caderno {status or 'sem status'}",
                file=sys.stderr,
            )
            return None
        # A URL do S3 vale 5 minutos: baixa já.
        conteudo = chamar(cliente, "GET", meta["url"]).content
    esperado = str(meta.get("hash") or "").lower()
    if esperado and hashlib.sha256(conteudo).hexdigest() != esperado:
        print(
            f"{tribunal} {data} {meio}: hash do ZIP diferente do informado",
            file=sys.stderr,
        )
    pasta.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(".parcial")
    parcial.write_bytes(conteudo)
    if not _zip_ok(parcial):
        parcial.unlink()
        raise RuntimeError(
            f"{tribunal} {data} {meio}: o arquivo baixado não é um ZIP válido"
        )
    parcial.replace(destino)
    return destino


def carregar_caderno(caminho_zip: str | Path) -> list[dict[str, Any]]:
    """Todas as publicações dos JSON dentro do ZIP, na ordem dos arquivos."""
    itens: list[dict[str, Any]] = []
    with zipfile.ZipFile(caminho_zip) as z:
        nomes = sorted(
            (n for n in z.namelist() if n.lower().endswith(".json")),
            key=lambda n: [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", n)],
        )
        for nome in nomes:
            dados = json.loads(z.read(nome))
            if isinstance(dados, dict):
                dados = dados.get("items") or []
            itens.extend(i for i in dados if isinstance(i, dict))
    return itens


def _normal(texto: Any, ignorar_acentos: bool) -> str:
    texto = str(texto or "")
    if ignorar_acentos:
        texto = "".join(
            c
            for c in unicodedata.normalize("NFKD", texto)
            if not unicodedata.combining(c)
        )
    return texto.casefold()


def _campos(item: dict[str, Any]) -> str:
    partes = [item.get("texto") or ""]
    partes += [
        d.get("nome") or ""
        for d in item.get("destinatarios") or []
        if isinstance(d, dict)
    ]
    for a in item.get("destinatarioadvogados") or []:
        adv = a.get("advogado") if isinstance(a, dict) else None
        if adv:
            numero, uf = str(adv.get("numero_oab") or ""), str(adv.get("uf_oab") or "")
            partes += [
                adv.get("nome") or "",
                f"{uf}{numero}",
                f"{numero}/{uf}",
                f"{numero}-{uf}",
            ]
    return "\n".join(partes)


def filtrar(
    itens: list[dict[str, Any]],
    termos: list[str] | str | None = None,
    regexes: list[str] | str | None = None,
    ignorar_acentos: bool = True,
    anotar: bool = False,
) -> list[dict[str, Any]]:
    """Itens em que algum termo ou alguma regex aparece. Sem termos nem regexes, todos."""
    termos = [termos] if isinstance(termos, str) else list(termos or [])
    regexes = [regexes] if isinstance(regexes, str) else list(regexes or [])
    compiladas = [
        (r, re.compile(_normal(r, ignorar_acentos), re.IGNORECASE)) for r in regexes
    ]
    alvos = [(t, _normal(t, ignorar_acentos)) for t in termos if t]
    if not alvos and not compiladas:
        return list(itens)
    achados = []
    for item in itens:
        campo = _normal(_campos(item), ignorar_acentos)
        casou = [t for t, n in alvos if n in campo] + [
            r for r, c in compiladas if c.search(campo)
        ]
        if casou:
            achados.append({**item, "_termos": casou} if anotar else item)
    return achados


def varrer_periodo(
    tribunal: str,
    desde: str,
    ate: str,
    meio: str = "D",
    termos: list[str] | str | None = None,
    regexes: list[str] | str | None = None,
    cache_dir: str | Path = CACHE,
    ignorar_acentos: bool = True,
    pausa: float = 1.0,
) -> list[dict[str, Any]]:
    """Baixa (ou reusa do cache) o caderno de cada dia do período e junta o que casar.

    Dias sem caderno (fim de semana, feriado, ainda não publicado) são pulados com aviso.
    """
    inicio, fim = _data(desde, "desde"), _data(ate, "ate")
    if inicio > fim:
        raise ValueError(f"desde ({desde}) é depois de ate ({ate})")
    achados: list[dict[str, Any]] = []
    baixou = False
    with _cliente() as cliente:
        dia = inicio
        while dia <= fim:
            data = dia.isoformat()
            nome = f"{tribunal.strip().upper()}-{_meio(meio)}-{data}.zip"
            antes = (Path(cache_dir) / nome).is_file()
            if baixou and not antes and pausa:
                time.sleep(pausa)
            caminho = baixar_caderno(tribunal, data, meio, cache_dir, http=cliente)
            baixou = baixou or not antes
            if caminho:
                itens = carregar_caderno(caminho)
                casaram = filtrar(itens, termos, regexes, ignorar_acentos)
                print(
                    f"{data}: {len(casaram)} de {len(itens)} publicação(ões)",
                    file=sys.stderr,
                )
                achados.extend(casaram)
            dia += datetime.timedelta(days=1)
    return achados


def mascara_cnj(numero: str) -> str:
    """20 dígitos viram NNNNNNN-DD.AAAA.J.TR.OOOO; o que não tiver 20 dígitos volta como veio."""
    d = re.sub(r"\D", "", str(numero))
    if len(d) != 20:
        return str(numero)
    return f"{d[:7]}-{d[7:9]}.{d[9:13]}.{d[13]}.{d[14:16]}.{d[16:]}"


def agrupar_por_processo(
    itens: list[dict[str, Any]],
    origem: str = BASE + "caderno",
    truncar: int = LIMITE_TEXTO,
) -> list[dict[str, Any]]:
    """Uma captura do Datalake por processo (fonte djen, tipo publicacao).

    O caderno traz ``numero_processo`` só com dígitos e sem ``numeroprocessocommascara``: aqui a
    máscara é posta, porque o parser do Datalake precisa dela. Anotações ``_`` saem, o HTML é
    removido e textos acima de ``2 * truncar`` mantêm início e fim (padrão 25k + 25k; 0 desativa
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Baixa o caderno do DJEN e filtra localmente."
    )
    parser.add_argument("tribunal", help="sigla: TJRN, TRT21")
    parser.add_argument("data", nargs="?", help="dia do caderno, AAAA-MM-DD")
    parser.add_argument("--desde", help="início do período, AAAA-MM-DD")
    parser.add_argument("--ate", help="fim do período, AAAA-MM-DD")
    parser.add_argument(
        "--meio", default="D", choices=["D", "E", "d", "e"], help="D diário, E edital"
    )
    parser.add_argument(
        "--termo", action="append", default=[], help="nome ou trecho (repita)"
    )
    parser.add_argument(
        "--regex", action="append", default=[], help="expressão regular (repita)"
    )
    parser.add_argument(
        "--com-acento", action="store_true", help="diferencia acentos e caixa"
    )
    parser.add_argument(
        "--cache", default=CACHE, help=f"pasta do cache (padrão {CACHE})"
    )
    parser.add_argument(
        "--forcar", action="store_true", help="baixa de novo mesmo com cache"
    )
    parser.add_argument(
        "--truncar",
        type=int,
        default=LIMITE_TEXTO,
        help="caracteres mantidos no início e no fim do texto (padrão 25000; 0 desativa corte)",
    )
    parser.add_argument("--enviar", action="store_true", help="entrega ao Datalake")
    args = parser.parse_args(argv)
    ler_env()
    desde, ate = (args.data, args.data) if args.data else (args.desde, args.ate)
    if not (desde and ate):
        parser.error("informe a data, ou --desde e --ate")
    if args.data and (args.desde or args.ate):
        parser.error("use a data ou --desde/--ate, não os dois")
    try:
        if args.forcar and desde == ate:
            baixar_caderno(args.tribunal, desde, args.meio, args.cache, forcar=True)
        achados = varrer_periodo(
            args.tribunal,
            desde,
            ate,
            args.meio,
            args.termo,
            args.regex,
            args.cache,
            ignorar_acentos=not args.com_acento,
        )
    except ValueError as exc:
        parser.error(str(exc))
    except RuntimeError as exc:
        sys.exit(str(exc))
    if not (args.termo or args.regex):
        print(
            "sem --termo/--regex: caderno(s) só guardado(s) no cache", file=sys.stderr
        )
        return 0
    if args.truncar < 0:
        parser.error("--truncar não pode ser negativo")
    capturas = agrupar_por_processo(achados, truncar=args.truncar)
    print(
        f"{len(achados)} publicação(ões) de {len(capturas)} processo(s)",
        file=sys.stderr,
    )
    if args.enviar:
        if capturas:
            try:
                enviar(capturas)
            except RuntimeError as exc:
                sys.exit(str(exc))
    else:
        for c in capturas:
            print(json.dumps(c, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
