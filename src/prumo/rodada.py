"""O teste cego em produção: cada IA recebe um link, com nomes e situações só dela (R-478 a R-481).

Quem hospeda cria a rodada. Cada link traz o pedido inteiro, um escritório com equipe já pronto e a
vaga para dois escritórios novos, fora da conta das 50. No fim, a IA entrega o relatório no mesmo
link. Tudo isso é inventado e se apaga de uma vez, depois de lido.
"""

import json
import re
import sqlite3
from datetime import date, datetime, timedelta
from importlib import resources
from pathlib import Path
from typing import Any

from prumo import __version__, chaves, db, ensaio, escritorios, mestre, rastro, sorteio
from prumo.config import Config
from prumo.erros import Invalido, NaoEncontrado
from prumo.mestre import _hash
from prumo.relogio import agora, local

VALE = timedelta(days=14)
MAX_IAS = 10
MAX_RELATORIO = 300_000
CURTA = {1, 2, 20, 21, 22, 6, 7, 9, 19}
PAPEIS = {
    "socio": "é sócia",
    "advogado": "advoga",
    "controladoria": "é da controladoria",
    "secretaria": "é da secretaria",
    "estagiario": "faz estágio",
}


def _pedido(curta: bool, **campos: Any) -> str:
    texto = (resources.files("prumo") / "teste-cego.txt").read_text("utf-8")
    if curta:
        texto = re.sub(
            r"^P(\d+)\. .*?(?=^P\d+\. |^PARTE )",
            lambda m: m[0] if int(m[1]) in CURTA else "",
            texto,
            flags=re.M | re.S,
        )
        texto = re.sub(
            r"^PARTE [34] ·.*?(?=^P\d+\. |^PARTE |^NO FIM)", "", texto, flags=re.M | re.S
        )
    return texto.format(**campos)


def criar(cfg: Config, ias: list[str], curta: bool = False) -> list[dict[str, Any]]:
    """Um link por IA. O endereço só aparece aqui: quem o tem faz o teste."""
    nomes = [" ".join(x.split())[:60] for x in ias if x.strip()]
    if not cfg.escritorios:
        raise Invalido(
            "O teste cego cria escritórios, e este servidor é de um só.",
            "Preencha PRUMO_ESCRITORIOS (docs/varios-escritorios.md).",
        )
    if not nomes or len(nomes) > MAX_IAS:
        raise Invalido(f"Diga o nome de 1 a {MAX_IAS} IAs, separados por vírgula.")
    mestre.migrar(cfg.mestre)
    return [_um(cfg, x, curta) for x in nomes]


def _um(cfg: Config, ia: str, curta: bool) -> dict[str, Any]:
    chave, semente = chaves.avulsa(), chaves.avulsa()
    desde = date.fromisoformat(local(agora())[:10])
    d = sorteio.sortear(semente, desde)
    escritorio = f"{d['ana_nome'].split()[-1]} Advocacia"
    novo = escritorios.criar(cfg, escritorio, de_laboratorio=True, trocas=d["trocas"])
    banco = cfg.escritorios / novo["codigo"] / escritorios.BANCO
    with db.leitura(banco) as con:
        papeis = {x["nome"]: PAPEIS[x["papel"]] for x in con.execute("SELECT * FROM pessoa")}
    url = cfg.url_publica.rstrip("/")
    link = f"{url}/teste/{chave}"
    texto = _pedido(
        curta,
        **{k: v for k, v in d.items() if k != "trocas"},
        ia=ia,
        url=url,
        link=link,
        chaves="\n".join(f"  {n} ({papeis[n]}): {c}" for n, c in novo["conexoes"].items()),
    )
    ate = (datetime.fromisoformat(agora()) + VALE).isoformat(timespec="seconds")
    with db.transacao(cfg.mestre, sem_teto=True) as con:
        n = con.execute(
            "INSERT INTO teste (hash, ia, curto, semente, codigo, pedido, versao, criado_em, "
            "vale_ate) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                *(_hash(chave), ia, int(curta), semente, novo["codigo"], texto, __version__),
                *(agora(), ate),
            ),
        ).lastrowid
    ensaio.marcar(banco, novo["codigo"], n, semente, desde)
    return {"n": n, "ia": ia, "link": link}


def como_colar(x: dict[str, Any]) -> str:
    return (
        "Faça o teste cego do Prumo. Abra este endereço, leia até o fim e siga à risca, sem me "
        f"perguntar nada no caminho:\n{x['link']}\n"
        "Tudo ali é inventado. No fim, mande o relatório para o mesmo endereço e me diga que "
        "terminou."
    )


# ---------------------------------------------------------------- a IA, pelo link


def _do_link(con: sqlite3.Connection, chave: str) -> sqlite3.Row:
    x = con.execute(
        "SELECT * FROM teste WHERE hash = ? AND vale_ate > ? AND limpo_em IS NULL",
        (_hash(chave), agora()),
    ).fetchone()
    if not x:
        raise NaoEncontrado("Este teste não existe ou já terminou.", "Peça outro a quem mandou.")
    return x


def abrir(cfg: Config, chave: str) -> str:
    mestre.migrar(cfg.mestre)
    with db.transacao(cfg.mestre, sem_teto=True) as con:
        x = _do_link(con, chave)
        con.execute(
            "UPDATE teste SET abriu_em = coalesce(abriu_em, ?) WHERE n = ?", (agora(), x["n"])
        )
        return x["pedido"]


def entregar(cfg: Config, chave: str, relatorio: str) -> str:
    if len(relatorio.strip()) < 200:
        raise Invalido("O relatório veio vazio ou cortado.", "Mande o texto inteiro no corpo.")
    if len(relatorio) > MAX_RELATORIO:
        raise Invalido(f"O relatório passou de {MAX_RELATORIO:,} letras.".replace(",", "."))
    mestre.migrar(cfg.mestre)
    with db.transacao(cfg.mestre, sem_teto=True) as con:
        x = _do_link(con, chave)
        con.execute(
            "UPDATE teste SET relatorio = ?, entregou_em = ? WHERE n = ?",
            (relatorio, agora(), x["n"]),
        )
    return "Recebido. Obrigado: pode dizer a quem pediu que terminou."


def da_oab(con: sqlite3.Connection, oab: str | None) -> sqlite3.Row | None:
    """O teste em curso que sorteou esta OAB. A conta dele não gasta vaga (R-479)."""
    if not oab or int(oab.split()[1]) < sorteio.OAB_DE_TESTE:
        return None
    for x in con.execute(
        "SELECT * FROM teste WHERE vale_ate > ? AND limpo_em IS NULL", (agora(),)
    ).fetchall():
        d = sorteio.sortear(x["semente"], _desde(x))
        if oab in (d["livia_oab"], d["tadeu_oab"]):
            return x
    return None


def _desde(x: sqlite3.Row) -> date:
    return date.fromisoformat(local(x["criado_em"])[:10])


def marcar(cfg: Config, codigo: str, x: sqlite3.Row) -> None:
    banco = cfg.escritorios / codigo / escritorios.BANCO
    ensaio.marcar(banco, codigo, x["n"], x["semente"], _desde(x))


# ---------------------------------------------------------------- quem avalia


def listar(cfg: Config) -> list[dict[str, Any]]:
    if not cfg.mestre or not cfg.mestre.exists():
        return []
    mestre.migrar(cfg.mestre)
    with db.leitura(cfg.mestre) as con:
        return [
            dict(x)
            for x in con.execute(
                "SELECT n, ia, curto, versao, criado_em, vale_ate, abriu_em, entregou_em, lido_em, "
                "limpo_em FROM teste ORDER BY n"
            )
        ]


def _escritorios_de(cfg: Config, n: int) -> list[str]:
    """Só os que têm a marca deste teste na pasta: nenhum outro pode ser lido nem apagado daqui."""
    return [
        c
        for c in escritorios.codigos(cfg)
        if ensaio.ficha(cfg.escritorios / c / escritorios.BANCO).get("n") == n
    ]


def ver(cfg: Config, n: int) -> dict[str, Any]:
    """Tudo de um teste: o que foi sorteado, o que cada escritório tem no fim, o caminho da IA e o
    relatório. É tudo inventado."""
    mestre.migrar(cfg.mestre)
    with db.transacao(cfg.mestre, sem_teto=True) as con:
        x = con.execute("SELECT * FROM teste WHERE n = ?", (n,)).fetchone()
        if not x:
            raise NaoEncontrado(f"Não há teste {n}.")
        con.execute("UPDATE teste SET lido_em = ? WHERE n = ?", (agora(), n))
    dele = sorteio.sortear(x["semente"], _desde(x))
    return {
        **{k: x[k] for k in ("n", "ia", "curto", "versao", "criado_em", "abriu_em", "entregou_em")},
        "sorteio": {k: v for k, v in dele.items() if k != "trocas"},
        "publicacoes": sorteio.publicacoes(x["semente"], _desde(x)),
        "relatorio": x["relatorio"],
        "escritorios": [
            {"com_equipe": c == x["codigo"], **_por_dentro(cfg.escritorios / c / escritorios.BANCO)}
            for c in _escritorios_de(cfg, n)
        ],
    }


def _por_dentro(banco: Path) -> dict[str, Any]:
    with db.leitura(banco) as con:
        nomes = {x["id"]: x["nome"] for x in con.execute("SELECT id, nome FROM pessoa")}
        notas = [
            {
                "id": x["id"],
                "tipo": x["tipo"],
                "titulo": x["titulo"],
                "de": nomes.get(x["dono_id"]),
                "criada_em": x["criada_em"],
                "tirada": bool(x["arquivada"]),
                "campos": json.loads(x["campos_json"]),
                "texto": (x["corpo_md"] or "")[:1000],
            }
            for x in con.execute("SELECT * FROM nota ORDER BY criada_em, id")
        ]
        return {"pessoas": nomes, "notas": notas, "chamadas": rastro.ler(banco)}


def limpar(cfg: Config, confirmar: bool = False) -> str:
    """Apaga os escritórios dos testes e fica com os relatórios. Sem `confirmar`, só diz o que é."""
    linhas = []
    for x in listar(cfg):
        if x["limpo_em"]:
            continue
        seus = _escritorios_de(cfg, x["n"])
        situacao = "entregou" if x["entregou_em"] else "ainda não entregou"
        lido = "já lido" if x["lido_em"] else "ninguém leu os dados ainda"
        linhas.append(f"{x['n']} · {x['ia']}: {len(seus)} escritórios, {situacao}, {lido}")
        if not confirmar:
            continue
        for codigo in seus:
            escritorios.suspender(cfg, codigo, "O teste cego terminou")
            escritorios.apagar(cfg, codigo, escritorios.config_de(cfg, codigo).escritorio)
        with db.transacao(cfg.mestre, sem_teto=True) as con:
            con.execute("UPDATE teste SET limpo_em = ?, pedido = '' WHERE n = ?", (agora(), x["n"]))
    if not linhas:
        return "Não há teste para limpar."
    dito = "\n".join(linhas)
    if confirmar:
        return f"{dito}\n\nApagados. Os relatórios continuam guardados."
    return f"{dito}\n\nNada foi apagado. Para apagar todos estes: prumo rodada --limpar --sim"


def como_texto(itens: list[dict[str, Any]]) -> str:
    if not itens:
        return 'Nenhum teste ainda. Para criar: prumo rodada --ias "Grok, Muse"'
    return "\n".join(
        f"{x['n']:>3}  {x['ia'][:24]:24} {x['versao']:8} criado {x['criado_em'][:10]}  "
        + (
            "limpo"
            if x["limpo_em"]
            else f"entregue {x['entregou_em'][:10]}"
            if x["entregou_em"]
            else f"aberto {x['abriu_em'][:10]}"
            if x["abriu_em"]
            else "ninguém abriu"
        )
        for x in itens
    )
