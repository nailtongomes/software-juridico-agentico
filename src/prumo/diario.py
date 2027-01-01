"""Publicações do DJEN, buscadas sem IA, sempre do mesmo jeito (R-126 a R-129).

Dois caminhos independentes, para um cobrir o outro:
- por OAB, na consulta do CNJ: exato e leve; serve também para o histórico;
- pelo caderno do dia de cada tribunal da carteira: baixa uma vez e procura aqui, por OAB, número
  de processo e padrões do escritório (regex). Não depende de como o tribunal cadastrou o advogado.

O CNJ recusa endereço de fora do Brasil e também de hospedagem (datacenter) daqui. O esperado,
então, é a leitura sair de um computador do escritório (`captura`, `coletor.py`). O servidor tenta
porque custa pouco, e em algumas redes consegue (R-161).
"""

import hashlib
import json
import re
import sqlite3
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import re2

from prumo import (
    achados,
    caderno,
    chegou,
    contagem,
    db,
    diario_leitor,
    ensaio,
    limites,
    maquinas,
    origens_djen,
    pessoas,
    plantao,
    radar,
    vigiados,
)
from prumo.acesso import Ator, exigir_decisao
from prumo.config import Config
from prumo.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from prumo.leitura import isolado
from prumo.relogio import agora, hoje

PAPEIS = ("socio", "controladoria")
DEMO = "@demo.adv.br"  # a equipe inventada da demonstração
POR_PAGINA = 100
MAX_PAGINAS = 100
PAUSA = 1.0  # segundos entre pedidos: o serviço é público e tem limite por endereço
CASTIGO = 61.0  # o CNJ pede um minuto depois de recusar por excesso
MAX_CADERNO = 1_500_000_000
MAX_TRIBUNAIS = 6
MAX_PADROES = 30
DIAS_DO_COMECO = 45  # na primeira busca: cabe um prazo de 15 dias úteis em dobro ainda aberto
DIAS_DE_FOLGA = 2  # relê os últimos dias: há tribunal que publica com atraso
MAX_DIAS = 90


class Falhou(Exception):
    """Uma fonte não foi lida. Vira alerta; as outras seguem."""


class ComumDemais(Falhou):
    """Um nome que está em toda parte: não adianta ler, é preciso um mais completo."""

    def __init__(self, total: int) -> None:
        super().__init__(radar.amplo(total))


class Bloqueado(Falhou):
    """O CNJ recusou este endereço: não adianta tentar as outras fontes."""


RECUSA = "o CNJ recusa servidor de hospedagem, mesmo no Brasil"


# ---------------------------------------------------------------- o CNJ


class Cnj:
    def __init__(
        self,
        url: str,
        transporte: httpx.BaseTransport | None = None,
        esperar: Callable[[float], None] = time.sleep,
    ) -> None:
        self.http = httpx.Client(
            base_url=url.rstrip("/") + "/",
            transport=transporte,
            timeout=httpx.Timeout(60, connect=15),
            headers={"Accept": "application/json", "User-Agent": "prumo"},
        )
        self.ligado = bool(url)
        self.esperar = esperar
        self.primeira = True

    _vez = threading.Lock()  # do servidor inteiro: um pedido ao CNJ por vez, de quem quer que seja

    def _pedir(self, caminho: str, params: dict[str, Any] | None = None) -> httpx.Response:
        if not self.ligado:
            raise Falhou("A leitura do diário está desligada aqui")
        if not self.primeira:
            self.esperar(PAUSA)
        self.primeira = False
        for tentativa in range(3):
            try:
                with self._vez:
                    r = self.http.get(caminho, params=params)
            except httpx.HTTPError:
                r = None
            if r is not None and r.status_code == 403:
                raise Bloqueado(RECUSA)
            if r is not None and r.status_code != 429 and r.status_code < 500:
                return r
            if tentativa < 2:
                cheio = r is not None and r.status_code == 429
                self.esperar(CASTIGO if cheio else 5.0 * (tentativa + 1))
        raise Falhou("O site do CNJ não respondeu")

    def responde(self) -> None:
        """Levanta Bloqueado ou Falhou; serve para conferir a instalação."""
        dia = date.today().isoformat()
        r = self._pedir(
            "api/v1/comunicacao",
            {
                "numeroOab": "1",
                "ufOab": "DF",
                "dataDisponibilizacaoInicio": dia,
                "dataDisponibilizacaoFim": dia,
                "itensPorPagina": 5,
                "pagina": 1,
            },
        )
        if r.status_code != 200:
            raise Falhou("O site do CNJ não respondeu")

    def por_oab(self, oab: str, de: date, ate: date) -> list[dict[str, Any]]:
        uf, numero = oab.split()
        return self._ler({"numeroOab": numero, "ufOab": uf}, de, ate)

    def por_nome(self, nome: str, de: date, ate: date) -> list[dict[str, Any]]:
        return self._ler({"nomeParte": nome}, de, ate, vigiados.MAX_ITENS)

    def por_processo(self, numero: str, de: date, ate: date) -> list[dict[str, Any]]:
        return self._ler({"numeroProcesso": numero}, de, ate)

    def _ler(
        self, quem: dict[str, str], de: date, ate: date, teto: int | None = None
    ) -> list[dict[str, Any]]:
        itens: list[dict[str, Any]] = []
        for pagina in range(1, MAX_PAGINAS + 1):
            r = self._pedir(
                "api/v1/comunicacao",
                {
                    **quem,
                    "dataDisponibilizacaoInicio": de.isoformat(),
                    "dataDisponibilizacaoFim": ate.isoformat(),
                    "itensPorPagina": POR_PAGINA,
                    "pagina": pagina,
                },
            )
            dados = _json(r)
            novos = dados.get("items")
            if r.status_code != 200 or dados.get("status") != "success" or novos is None:
                raise Falhou("O CNJ respondeu de um jeito que não entendi")
            itens += novos
            total = dados.get("count") or 0
            if teto and total > teto:
                raise ComumDemais(total)
            if not novos or (len(novos) < POR_PAGINA and len(itens) >= total):
                if len(itens) < total:
                    raise Falhou(f"O CNJ disse ter {total} publicações e entregou {len(itens)}")
                return itens
        raise Falhou("São publicações demais para uma busca: escolha um período menor")

    def caderno(self, tribunal: str, dia: date, pasta: Path) -> Path | None:
        """Baixa o caderno do dia. None: o tribunal não publicou (ou ainda não)."""
        r = self._pedir(f"api/v1/caderno/{tribunal}/{dia.isoformat()}/D")
        if r.status_code == 404:
            return None
        dados = _json(r)
        if r.status_code != 200:
            raise Falhou("O CNJ respondeu de um jeito que não entendi")
        url = str(dados.get("url") or "")
        if not url:
            return None
        if not url.startswith("https://"):
            raise Falhou("O endereço do caderno não é seguro")
        destino = pasta / f"{tribunal}-{dia}.zip"
        tamanho = 0
        try:
            with self.http.stream("GET", url) as resposta, destino.open("wb") as f:
                if resposta.status_code != 200:
                    raise Falhou("Não consegui baixar o caderno")
                for bloco in resposta.iter_bytes(1 << 20):
                    tamanho += len(bloco)
                    if tamanho > MAX_CADERNO:
                        raise Falhou("O caderno é grande demais")
                    f.write(bloco)
        except httpx.HTTPError:
            raise Falhou("A internet caiu ao baixar o caderno") from None
        return destino


def do_servidor(
    cfg: Config,
    transporte: httpx.BaseTransport | None = None,
    esperar: Callable[[float], None] = time.sleep,
) -> Cnj:
    """O CNJ, pelas máquinas de quem hospeda, se há (R-474). O escritório do teste cego lê
    publicações inventadas, e nunca o diário de verdade (R-479)."""
    if inventado := ensaio.de(Path(cfg.banco)):
        return Cnj(cfg.djen_url, inventado, esperar)
    if cfg.maquinas and cfg.djen_url:
        dele = maquinas.Revezar(
            cfg.djen_url, tuple(cfg.maquinas.split(",")), cfg.maquinas_chave, cfg.mestre, transporte
        )
        return Cnj(cfg.djen_url, dele, esperar)
    return Cnj(cfg.djen_url, transporte, esperar)


def _json(r: httpx.Response) -> dict[str, Any]:
    try:
        dados = r.json()
    except ValueError:
        return {}
    return dados if isinstance(dados, dict) else {}


# ---------------------------------------------------------------- o que procurar


# o caderno inteiro de um tribunal pesa: por padrão, quem lê é o computador do escritório, ou quem
# ele contratar, e o servidor só busca pela OAB e pelos nomes do radar (R-460)
NO_COMPUTADOR = "computador"


def oabs_ativas(con: sqlite3.Connection) -> list[str]:
    return sorted(
        {
            p["oab"]
            for p in pessoas.listar(con)
            if p["oab"]
            and len(p["oab"].split()) == 2
            # a OAB da demonstração é de alguém de verdade: a busca traria os processos dela (R-345)
            and not (p["email"] or "").endswith(DEMO)
        }
    )


def alvos(con: sqlite3.Connection, escolhidos: str = "") -> dict[str, Any]:
    oabs = oabs_ativas(con)
    processos, tribunais = set(), Counter()
    for x in con.execute(
        "SELECT json_extract(campos_json, '$.numero') AS numero FROM nota "
        "WHERE tipo = 'processo' AND arquivada = 0"
    ):
        digitos = "".join(c for c in x["numero"] or "" if c.isdigit())
        if len(digitos) == 20:
            processos.add(digitos)
            sigla = contagem.tribunal_do(digitos)
            if sigla and not sigla.startswith(("TRE", "STF")):  # publicam em diário próprio
                tribunais[sigla] += 1
    lista = [t.strip().upper() for t in escolhidos.split(",") if t.strip()]
    if lista == ["NENHUM"]:
        lista = []
    elif not lista or lista[0] in ("CARTEIRA", NO_COMPUTADOR.upper()):
        lista = [t for t, _ in tribunais.most_common(MAX_TRIBUNAIS)]
    return {
        "oabs": oabs,
        "advogados": sorted(
            {
                p["nome"]
                for p in pessoas.listar(con)
                if p["papel"] in ("advogado", "socio")
                and p["oab"] in oabs
                and not (p["email"] or "").endswith(DEMO)
                and len(diario_leitor.nome_normalizado(p["nome"]).split()) >= 2
            }
        ),
        "processos": sorted(processos),
        "tribunais": lista,
        "radar": sorted(vigiados.todos(con)),
        "padroes": [
            {"nome": x["nome"], "padrao": x["padrao"]}
            for x in con.execute("SELECT nome, padrao FROM diario_padrao ORDER BY nome")
        ],
    }


def comeco(ultima: date | None) -> date:
    """De quando ler: do último dia lido, com folga; na primeira vez, o que ainda pode ter prazo."""
    if ultima:
        return ultima - timedelta(days=DIAS_DE_FOLGA)
    return hoje() - timedelta(days=DIAS_DO_COMECO)


def quem_registra(con: sqlite3.Connection) -> Ator:
    """Em nome da controladoria ou, sem ela, de um sócio. Quem dá destino é outra conta (R-10)."""
    gente = pessoas.listar(con)
    for papel in ("controladoria", "socio"):
        for p in gente:
            if p["papel"] == papel:
                return Ator(p["id"], p["nome"], papel, "total", "extensao")
    raise Invalido("Ninguém da controladoria nem sócio na equipe.", "Monte a equipe antes.")


# ---------------------------------------------------------------- a coleta


def coletar(
    banco: Path,
    cnj: Cnj,
    desde: date | None = None,
    tribunais: str = "",
    com_cadernos: bool = True,
) -> dict[str, Any]:
    """Lê todas as fontes. Uma que falhe não impede as outras, e fica marcada."""
    from prumo import passado  # ele guarda por aqui o que achar

    if desde and not hoje() - timedelta(days=MAX_DIAS) <= desde <= hoje():
        raise Invalido(f"Busco publicações de até {MAX_DIAS} dias atrás.")
    with db.leitura(banco) as con:
        procura = alvos(con, tribunais)
        ator = quem_registra(con)
        passados = passado.janelas(con)
        cobertas = {
            x["chave"]: date.fromisoformat(x["coberta_ate"])
            for x in con.execute("SELECT * FROM diario_fonte WHERE coberta_ate IS NOT NULL")
        }
    r: dict[str, Any] = {
        "novas": 0,
        "repetidas": 0,
        "lidos": 0,
        "fontes": [],
        "falhas": [],
        "bloqueado": False,
    }
    if not any(procura[x] for x in ("oabs", "processos", "radar")):
        raise Invalido(
            "Não sei o que procurar: ninguém da equipe tem OAB cadastrada.",
            "Informe a OAB dos advogados em `montar_escritorio`.",
        )

    _esquecer_antigas(banco, procura, com_cadernos)
    if tribunais == NO_COMPUTADOR:
        procura["tribunais"] = []

    def fonte(chave: str, ler: Callable[[], str]) -> None:
        r["fontes"].append(chave)
        try:
            aviso = ler()
        except Falhou as erro:
            r["falhas"].append(f"{chave}: {erro}.")
            marcar(banco, chave, erro=str(erro))
            if isinstance(erro, Bloqueado):
                raise
        else:
            marcar(banco, chave, aviso=aviso)

    def por_oab(oab: str) -> str:
        chave = f"OAB {oab}"
        ultima = cobertas.get(chave)
        de = desde or comeco(ultima)
        guardar(banco, ator, [(x, chave) for x in cnj.por_oab(oab, de, hoje())], r)
        # um período escolhido à mão só avança a marca se não deixar buraco
        if not ultima or de <= ultima + timedelta(days=1):
            cobrir(banco, chave, hoje())
        return ""

    def por_caderno(sigla: str) -> str:
        chave = f"caderno {sigla}"
        ultima = cobertas.get(chave)
        dia = desde or (ultima + timedelta(days=1) if ultima else hoje() - timedelta(days=1))
        sem, amplos, estranhos = [], set(), 0
        seguido = not ultima or dia <= ultima + timedelta(days=1)
        with tempfile.TemporaryDirectory() as pasta:
            while dia <= hoje():
                arquivo = cnj.caderno(sigla, dia, Path(pasta))
                if arquivo:
                    d = _peneirar(arquivo, procura)
                    arquivo.unlink()
                    r["lidos"] += d["lidos"]
                    amplos |= set(d["amplos"])
                    estranhos += d["estranhos"]
                    guardar(banco, ator, [(x["item"], x["motivo"]) for x in d["itens"]], r)
                elif not contagem.nao_util(dia, []):
                    if dia == hoje():  # ainda pode sair: tenta de novo na próxima
                        break
                    sem.append(f"{dia:%d/%m}")
                if seguido and (arquivo or dia < hoje()):
                    cobrir(banco, chave, dia)
                dia += timedelta(days=1)
        avisos = [f"sem caderno em {', '.join(sem)}"] if sem else []
        avisos += [f"a busca “{n}” acha demais: deixe mais específica" for n in sorted(amplos)]
        if estranhos:
            avisos.append(f"{estranhos} item(ns) do caderno vieram ilegíveis")
        return "; ".join(avisos)

    def por_nome(nome: str) -> str:
        chave = f"{vigiados.CHAVE}{nome}"
        de = comeco(cobertas.get(chave))
        while True:
            ate = min(hoje(), de + timedelta(days=vigiados.DIAS_POR_VEZ - 1))
            try:
                itens = cnj.por_nome(nome, de, ate)
            except ComumDemais as erro:
                return str(erro)  # sem avançar a marca: fica à vista até alguém corrigir o nome
            r["processos"] = r.get("processos", 0) + guardar_radar(banco, ator, nome, itens, r)
            cobrir(banco, chave, ate)
            if ate == hoje():
                return ""
            de = ate + timedelta(days=1)

    try:
        for oab in procura["oabs"]:
            fonte(f"OAB {oab}", lambda oab=oab: por_oab(oab))
        for sigla in procura["tribunais"] if com_cadernos else ():
            fonte(f"caderno {sigla}", lambda sigla=sigla: por_caderno(sigla))
        for nome in procura["radar"] if com_cadernos else ():
            fonte(f"{vigiados.CHAVE}{nome}", lambda nome=nome: por_nome(nome))
        for x in passados:  # por último, e poucos por vez: é passado, e o dia já está lido
            datas = (date.fromisoformat(x["de"]), date.fromisoformat(x["ate"]))
            try:
                itens = cnj.por_processo(x["processo"], *datas)
                r["falhas"] += passado.receber(banco, x["processo"], itens)["falhas"]
            except Bloqueado:
                raise
            except Invalido:
                continue  # outro computador do escritório leu este enquanto isso
            except Falhou as erro:
                r["falhas"].append(f"processo {x['processo']}: {erro}.")
    except Bloqueado as erro:
        r["bloqueado"] = True
        # as que nem foram tentadas também não foram lidas: sem marca, ninguém saberia (R-162)
        for chave in _chaves(procura, com_cadernos):
            if chave not in r["fontes"]:
                marcar(banco, chave, erro=str(erro))
            # de onde retomar: sem isto, os dias até a primeira leitura ficariam de fora
            if chave.startswith("caderno ") and chave not in cobertas:
                cobrir(banco, chave, hoje() - timedelta(days=2))
    return r


def _chaves(procura: dict[str, Any], com_cadernos: bool = True) -> list[str]:
    r = [f"OAB {o}" for o in procura["oabs"]]
    if com_cadernos:
        r += [f"caderno {t}" for t in procura["tribunais"]]
        r += [f"{vigiados.CHAVE}{n}" for n in procura["radar"]]
    return r


def _peneirar(arquivo: Path, alvos: dict[str, Any]) -> dict[str, Any]:
    lista = arquivo.with_suffix(".alvos")
    lista.write_text(json.dumps(alvos))
    try:
        return isolado(
            "prumo.diario_leitor", arquivo, str(lista), dica="", segundos=diario_leitor.SEGUNDOS
        )
    except Invalido as erro:
        raise Falhou(f"Não consegui ler o caderno ({erro.mensagem.rstrip('.')})") from None
    finally:
        lista.unlink()


def _esquecer_antigas(banco: Path, alvos: dict[str, Any], com_cadernos: bool) -> None:
    """OAB corrigida, nome que saiu do radar ou tribunal que saiu da carteira não fica alertando
    para sempre."""
    atuais = set(_chaves(alvos))
    with db.transacao(banco) as con:
        for x in con.execute("SELECT chave FROM diario_fonte").fetchall():
            if x["chave"] not in atuais and (com_cadernos or not x["chave"].startswith("caderno ")):
                con.execute("DELETE FROM diario_fonte WHERE chave = ?", (x["chave"],))


def guardar_radar(
    banco: Path, ator: Ator, nome: str, itens: list[Any], resultado: dict[str, Any]
) -> int:
    """Os processos novos contra cada cliente com este nome. Devolve quantos."""
    with db.transacao(banco) as con:
        equipe = {p["oab"] for p in pessoas.listar(con) if p["oab"]}
        processos, estranhos = radar.do_diario(itens, nome, equipe)
        carteira = set(alvos(con)["processos"])
        if len(estranhos) > POUCAS and len(estranhos) * 2 > len(itens):
            raise Falhou(f"{len(estranhos)} publicações num formato que não conheço")
        n = 0
        for cliente in vigiados.todos(con).get(nome, []):
            r = radar.descobrir(con, ator, cliente["id"], processos, "diário (DJEN)")
            n += r["novos"] + r["em_lista"]
    # O radar sozinho pode ser um homônimo. Não atribuir a uma pessoa por nome.
    confirmados = [
        (x, "Radar de cliente")
        for x in itens
        if x not in estranhos
        and any(
            vigiados.aparece(nome, str(p.get("nome") or "")) for p in x.get("destinatarios") or []
        )
        and (
            diario_leitor.numero_do_item(x) in carteira
            or equipe.intersection(diario_leitor.oabs_do_item(x))
        )
    ]
    if confirmados:
        guardar(banco, ator, confirmados, resultado)
    for item in estranhos:
        _por_para_conferir(banco, ator, item, f"{vigiados.CHAVE}{nome}", {})
    return n


def cobrir(banco: Path, chave: str, dia: date) -> None:
    with db.transacao(banco) as con:
        limites.sem_recusa(con)
        con.execute(
            "INSERT INTO diario_fonte (chave, coberta_ate) VALUES (:c, :d) ON CONFLICT (chave) "
            "DO UPDATE SET coberta_ate = max(coalesce(coberta_ate, ''), :d)",
            {"c": chave, "d": dia.isoformat()},
        )


def marcar(banco: Path, chave: str, aviso: str = "", erro: str = "") -> None:
    with db.transacao(banco) as con:
        limites.sem_recusa(con)
        con.execute(
            "INSERT INTO diario_fonte (chave, lida_em, aviso, erro) VALUES (:c, :q, :a, :e) "
            "ON CONFLICT (chave) DO UPDATE SET aviso = :a, erro = :e, "
            "lida_em = coalesce(:q, lida_em)",
            {"c": chave, "q": None if erro else agora(), "a": aviso or None, "e": erro or None},
        )


def guardar(
    banco: Path, ator: Ator, itens: list[tuple[dict[str, Any], str | list[str]]], r: dict[str, Any]
) -> None:
    """Uma publicação estranha não esconde as outras nem prende a leitura: vai para “Chegou”, com
    o que deu para ler, e alguém confere (R-279). Quase todas estranhas: o formato é que mudou, e
    a fonte falha."""
    estranhas, lidas = [], set()
    for x in itens:
        if _guardar_uma(banco, ator, *x, r):
            lidas.add(str(x[0]["id"]))
        else:
            estranhas.append(x)
    _bater(banco, lidas)
    if len(estranhas) > POUCAS and len(estranhas) * 2 > len(itens):
        raise Falhou(f"{len(estranhas)} publicações num formato que não conheço")
    for item, motivo in estranhas:
        _por_para_conferir(banco, ator, item, motivo[0] if isinstance(motivo, list) else motivo, r)


POUCAS = 3


def _bater(banco: Path, vieram: set[str]) -> None:
    """O que o CNJ entregou contra o que ficou gravado. Faltou uma: a fonte falha, a marca não
    anda, e a próxima leitura tenta de novo (R-457)."""
    with db.leitura(banco) as con:
        estao = {
            x["codigo"]
            for x in con.execute(
                "SELECT codigo FROM publicacao_externa WHERE codigo IN "
                "(SELECT value FROM json_each(?))",
                (json.dumps(sorted(vieram)),),
            )
        }
    if faltam := vieram - estao:
        raise Falhou(f"{len(faltam)} publicações vieram e não ficaram gravadas")


def _por_para_conferir(banco: Path, ator: Ator, item: Any, motivo: str, r: dict[str, Any]) -> None:
    dados = item if isinstance(item, dict) else {}
    inteiro = json.dumps(item, ensure_ascii=False, sort_keys=True, default=str)
    codigo = str(dados.get("id") or hashlib.sha256(inteiro.encode()).hexdigest()[:16])
    try:
        texto = _teor(dados)
    except (AttributeError, TypeError, ValueError):
        texto = ""
    dia = str(dados.get("data_disponibilizacao") or "nenhuma")[:40]
    resumo = (
        "Publicação do diário que o Prumo não conseguiu ler por inteiro. Confira no site do DJEN "
        f"(comunica.pje.jus.br) o texto e a data. Data que veio: {dia}. Achada por: {motivo}."
        f"\n\n{texto or diario_leitor.limpar(inteiro)}"
    )
    with db.transacao(banco) as con:
        nova = con.execute(
            "INSERT OR IGNORE INTO publicacao_externa (codigo, achada_por, lida_em, dia, porque) "
            "VALUES (?, ?, ?, ?, 'ilegivel')",
            (f"ilegível:{codigo}", motivo, agora(), hoje().isoformat()),
        ).rowcount
        if nova:
            numero = diario_leitor.numero_do_item(dados)
            chegou.registrar_ilegivel(con, ator, resumo[:20_000], numero)
    r["conferir" if nova else "repetidas"] = r.get("conferir" if nova else "repetidas", 0) + 1


def _guardar_uma(
    banco: Path, ator: Ator, item: dict[str, Any], motivo: str | list[str], r: dict[str, Any]
) -> bool:
    try:
        if not isinstance(item["id"], (int, str)) or not str(item["id"]).strip():
            return False
        codigo = str(item["id"])
        dia = diario_leitor.dia_do_item(item)
        if dia > hoje():  # o diário não disponibiliza no futuro: a conta do prazo sairia errada
            return False
        tribunal = str(item.get("siglaTribunal") or "").strip()
        teor = _teor(item)
    except (KeyError, ValueError, TypeError, AttributeError):
        return False
    if isinstance(motivo, list):
        vias = [f"Caderno {tribunal} · {m}" for m in motivo]
        motivo = motivo[0]
    else:
        vias = [motivo]
    conteudo = origens_djen.assinatura(dia.isoformat(), tribunal, teor)
    link = str(item.get("link") or "")
    campos = {
        "disponibilizada_em": dia.isoformat(),
        "teor": teor,
        "fonte": f"DJEN {tribunal}".strip(),
        "link": link if link.startswith(("https://", "http://")) else None,
        "achada_por": motivo,
    }

    def repetida(con: sqlite3.Connection) -> bool:
        anterior = con.execute(
            "SELECT conteudo FROM publicacao_externa WHERE codigo=?", (codigo,)
        ).fetchone()
        if not anterior:
            return False
        origens_djen.registrar(con, codigo, vias, conteudo)
        if anterior["conteudo"] and anterior["conteudo"] != conteudo:
            nova = con.execute(
                "INSERT OR IGNORE INTO publicacao_externa (codigo,achada_por,lida_em,dia,porque) "
                "VALUES (?,?,?,?,'ilegivel')",
                (f"alterada:{codigo}:{conteudo}", motivo, agora(), dia.isoformat()),
            ).rowcount
            if nova:
                resumo = f"DJEN {codigo} mudou. Confira o ato original e os prazos.\n\n{teor}"
                chegou.registrar_ilegivel(
                    con, ator, resumo[:20000], diario_leitor.numero_do_item(item)
                )
                r["conferir"] = r.get("conferir", 0) + 1
                return True
        r["repetidas"] += 1
        return True

    def anotar(con: sqlite3.Connection, nota_id: str | None, porque: str | None, por: str) -> None:
        limites.sem_recusa(con)
        con.execute(
            "INSERT OR IGNORE INTO publicacao_externa (codigo, nota_id, achada_por, lida_em, dia, "
            "porque) VALUES (?, ?, ?, ?, ?, ?)",
            (codigo, nota_id, por, agora(), dia.isoformat(), porque),
        )

        origens_djen.registrar(con, codigo, vias, conteudo)

    with db.leitura(banco) as con:
        if origens_djen.conhecida(con, codigo, vias, conteudo):
            r["repetidas"] += 1
            return True
    if _vazia(diario_leitor.limpar(item.get("texto"))):
        # "h", "...": não há o que triar. O processo aparece em `diario`, para alguém olhar no site
        quem = f"{SEM_TEXTO}{item.get('numeroprocessocommascara') or 'sem número'}"
        with db.transacao(banco) as con:
            if repetida(con):
                return True
            anotar(con, None, "vazia", quem)
            _anotar_processo(con, item)
        r["vazias"] = r.get("vazias", 0) + 1
        return True
    try:
        # conferir e registrar juntos: dois computadores podem entregar a mesma ao mesmo tempo
        with db.transacao(banco) as con:
            if repetida(con):
                return True
            nota = chegou.registrar_publicacao_em(
                con, ator, campos, diario_leitor.numero_do_item(item), codigo_djen=codigo
            )
            anotar(con, nota["id"], "repetida" if nota.get("juntou") else None, motivo)
            _anotar_processo(con, item)
        r["repetidas" if nota.get("juntou") else "novas"] += 1
    except Conflito as erro:  # alguém já lançou à mão
        with db.transacao(banco) as con:
            anotar(con, getattr(erro, "nota_id", None), "repetida", motivo)
        r["repetidas"] += 1
    return True


MINIMO_DE_LETRAS = 10


def _vazia(texto: str) -> bool:
    """ "h", "...", "x 12". Ato curto de verdade, como "Cite-se.", tem uma palavra e fica."""
    curto = len(re.findall(r"\w", texto)) < MINIMO_DE_LETRAS
    return curto and not re.search(r"[^\W\d_]{4}", texto)


SEM_TEXTO = "sem texto: "


def sem_texto(con: sqlite3.Connection, dias: int = 7) -> list[str]:
    """Processos cuja publicação o diário mandou vazia nos últimos dias (R-207)."""
    desde = (hoje() - timedelta(days=dias)).isoformat()
    return [
        x["achada_por"].removeprefix(SEM_TEXTO)
        for x in con.execute(
            "SELECT DISTINCT achada_por FROM publicacao_externa WHERE achada_por LIKE ? "
            "AND lida_em >= ? ORDER BY achada_por",
            (f"{SEM_TEXTO}%", desde),
        )
    ]


_SEGREDO = re.compile(r"(?i)segredo\s+de\s+justi[çc]a")


def processo_do_item(item: dict[str, Any], equipe: set[str]) -> dict[str, Any]:
    segredo = bool(_SEGREDO.search(diario_leitor.limpar(item.get("texto"))))
    dia = diario_leitor.dia_do_item(item).isoformat()
    nossas = [o for o in diario_leitor.oabs_do_item(item) if o in equipe]
    return {**achados.ler_processo(item, equipe, segredo), "dia": dia, "oabs": nossas}


def _anotar_processo(con: sqlite3.Connection, item: dict[str, Any]) -> None:
    """A publicação de hoje também ajuda a montar a carteira, se é de um advogado nosso (R-188)."""
    equipe = {p["oab"] for p in pessoas.listar(con) if p["oab"]}
    nossas = [o for o in diario_leitor.oabs_do_item(item) if o in equipe]
    if nossas:
        achados.anotar(con, {**processo_do_item(item, equipe), "oab": nossas[0]})


def _teor(item: dict[str, Any]) -> str:
    """Uma linha de cabeçalho e o texto inteiro, sem o HTML do tribunal."""
    numero = item.get("numeroprocessocommascara") or item.get("numero_processo")
    partes = [str(d.get("nome") or "") for d in item.get("destinatarios") or []]
    cabecalho = [
        item.get("tipoComunicacao"),
        item.get("nomeOrgao"),
        f"processo {numero}" if numero else None,
        f"para {', '.join(filter(None, partes[:5]))}" if any(partes) else None,
    ]
    cancelada = "CANCELADA pelo tribunal. " if item.get("ativo") is False else ""
    topo = cancelada + " · ".join(str(x).strip() for x in cabecalho if x)
    return f"{topo}\n\n{diario_leitor.limpar(item.get('texto'))}".strip()


# ---------------------------------------------------------------- situação e alerta


FAZER = (
    "Toque em “Buscar publicações” ou diga à sua IA: “lê o diário pelo meu computador”. Até lá, "
    "confira no site do DJEN: comunica.pje.jus.br."
)
HISTORICO_PARADO = timedelta(days=2)


def _atrasada(x: sqlite3.Row, *, tolerar: bool = True) -> bool:
    """Leu até o último dia útil? Sem erro conhecido, dá um dia de folga ao robô."""
    limite = hoje() - timedelta(days=1)
    while contagem.nao_util(limite, []):
        limite -= timedelta(days=1)
    ate = x["coberta_ate"]
    return not ate or date.fromisoformat(ate) < limite - timedelta(
        days=1 if tolerar and not x["erro"] else 0
    )


def alertas(con: sqlite3.Connection) -> list[str]:
    """Diário que não foi lido é o erro mais caro: aparece até alguém resolver (R-127, R-162)."""
    fontes = con.execute("SELECT * FROM diario_fonte ORDER BY chave").fetchall()
    oabs = [x for x in fontes if x["chave"].startswith("OAB ")]
    cadernos = [x for x in fontes if x["chave"].startswith("caderno ")]
    nomes = [x for x in fontes if x["chave"].startswith(vigiados.CHAVE)]
    r = []
    atrasadas = [x for x in oabs if _atrasada(x)]
    parados = [x for x in cadernos if _atrasada(x)]
    if atrasadas:  # um alerta só: a causa e o conserto são os mesmos
        desde = min(x["coberta_ate"] or "" for x in atrasadas)
        quando = f"desde {date.fromisoformat(desde):%d/%m}" if desde else "ainda"
        quais = ", ".join(x["chave"] for x in atrasadas[:3])
        quais += f" e mais {len(atrasadas) - 3}" if len(atrasadas) > 3 else ""
        porque = next((f" ({x['erro']})" for x in atrasadas if x["erro"]), "")
        cadernos_tambem = " Os cadernos dos tribunais também não." if parados else ""
        r.append(f"Diário não lido {quando}: {quais}{porque}.{cadernos_tambem} {FAZER}")
    de_hoje = [x for x in oabs if x["erro"] and (x["coberta_ate"] or "") < hoje().isoformat()]
    if de_hoje and not atrasadas and not contagem.nao_util(hoje(), []):
        r.append(f"O diário de hoje ainda não foi lido ({de_hoje[0]['erro']}). {FAZER}")
    if parados and not atrasadas:
        siglas = ", ".join(x["chave"].removeprefix("caderno ") for x in parados)
        porque = next((f" ({x['erro']})" for x in parados if x["erro"]), "")
        r.append(
            f"A segunda busca, no caderno inteiro de {siglas}, está parada{porque}. Ela acha o que "
            "saiu sem a OAB certa. Só o programa no computador do escritório faz: peça à sua IA "
            "“deixa o diário buscando sozinho pelo meu computador”."
        )
    if comuns := [x for x in nomes if x["aviso"]]:
        quais = ", ".join(x["chave"].removeprefix(vigiados.CHAVE) for x in comuns[:3])
        r.append(f"O radar não consegue procurar {quais}: {comuns[0]['aviso']}.")
    if not atrasadas and (parados := [x for x in nomes if _atrasada(x) and not x["aviso"]]):
        porque = next((f" ({x['erro']})" for x in parados if x["erro"]), "")
        r.append(
            f"O radar de processos novos está parado para {len(parados)} "
            f"{'nome' if len(parados) == 1 else 'nomes'}{porque}. {FAZER}"
        )
    return r + _rotinas_paradas(con)


def anotar_rotina(banco: Path, nome: str, erro: str = "") -> None:
    """O que o robô não conseguiu fica à vista, e não só no registro do servidor (R-162)."""
    with db.transacao(banco) as con:
        if not erro:
            con.execute("DELETE FROM rotina WHERE nome = ?", (nome,))
            return
        con.execute(
            "INSERT INTO rotina VALUES (?, ?, ?) ON CONFLICT (nome) DO UPDATE SET "
            "erro = excluded.erro",
            (nome, erro[:300], agora()),
        )


def _rotinas_paradas(con: sqlite3.Connection) -> list[str]:
    r = []
    paradas = {x["nome"]: x for x in con.execute("SELECT * FROM rotina")}
    if x := paradas.get("diário"):
        r.append(f"A busca automática do diário não rodou: {x['erro'].rstrip('.')}.")
    if x := paradas.get("rotinas"):
        r.append(f"As rotinas do escritório não rodaram hoje: {x['erro'].rstrip('.')}.")
    if x := paradas.get("histórico"):
        h = con.execute(
            "SELECT count(*) - count(lida_em) AS faltam, max(lida_em) AS ultima "
            "FROM diario_historico"
        ).fetchone()
        parado = datetime.fromisoformat(agora()) - HISTORICO_PARADO
        if h["faltam"] and datetime.fromisoformat(max(h["ultima"] or "", x["desde"])) < parado:
            r.append(
                f"A leitura dos últimos 5 anos parou: faltam {h['faltam']} períodos "
                f"({x['erro'].rstrip('.')}). Quem lê o diário pelo computador também lê estes."
            )
    return r


def ultima_entrega(con: sqlite3.Connection) -> dict[str, str] | None:
    """Quem leu o diário por fora do servidor pela última vez, e quando."""
    x = con.execute(
        "SELECT e.quando, p.nome FROM evento e JOIN pessoa p ON p.id = e.pessoa_id "
        "WHERE e.acao = 'entregou o diário' ORDER BY e.id DESC LIMIT 1"
    ).fetchone()
    return dict(x) if x else None


def exigir_papel(ator: Ator) -> None:
    if ator.papel not in PAPEIS:
        raise SemPermissao(
            "Quem cuida do diário é a controladoria ou um sócio.", "Peça a um deles.", regra="R-126"
        )
    exigir_decisao(ator)


def cobertura(con: sqlite3.Connection, procura: dict[str, Any]) -> dict[str, Any]:
    """Cobertura das fontes atuais, inclusive as que nunca responderam."""
    registros = {x["chave"]: x for x in con.execute("SELECT * FROM diario_fonte")}
    equipe = pessoas.listar(con)
    titulares = {p["oab"]: p["nome"] for p in equipe if p["oab"]}
    padrao = next(
        (p["nome"] for papel in ("controladoria", "socio") for p in equipe if p["papel"] == papel),
        "Controladoria",
    )
    fontes = []
    for chave in dict.fromkeys(_chaves(procura)):
        f = registros.get(chave)
        if f and f["erro"]:
            estado = "falha"
        elif not f or not f["coberta_ate"]:
            estado = "sem cobertura"
        elif _atrasada(f, tolerar=False):
            estado = "atrasada"
        elif f["aviso"]:
            estado = "aviso"
        else:
            estado = "em dia"
        fontes.append(
            {
                "chave": chave,
                "estado": estado,
                "coberta_ate": f["coberta_ate"] if f else None,
                "ultima_leitura": f["lida_em"] if f else None,
                "conferente_sugerido": titulares.get(chave.removeprefix("OAB "), padrao),
            }
        )
    fontes.sort(key=lambda x: x["estado"] == "em dia")
    return {
        "fontes": fontes,
        "pendentes": sum(x["estado"] != "em dia" for x in fontes),
        **(
            {"nomes_nos_cadernos": procura["advogados"] if procura["tribunais"] else []}
            if procura.get("advogados")
            else {}
        ),
    }


def consultar_cobertura(con: sqlite3.Connection, ator: Ator, tribunais: str) -> dict[str, Any]:
    if ator.papel == "advogado" and ator.pessoa_id in plantao.ativos(con):
        exigir_decisao(ator)
        procura = {"oabs": oabs_ativas(con), "tribunais": [], "radar": []}
        return {**cobertura(con, procura), "escopo": "oabs"}
    exigir_papel(ator)
    return cobertura(con, alvos(con, tribunais))


def situacao(banco: Path, ator: Ator, tribunais: str = "") -> dict[str, Any]:
    exigir_papel(ator)
    with db.leitura(banco) as con:
        procura = alvos(con, tribunais)
        return {
            "cobertura": cobertura(con, procura),
            "oabs": procura["oabs"],
            "processos": len(procura["processos"]),
            "tribunais": procura["tribunais"],
            "padroes": [dict(x) for x in con.execute("SELECT * FROM diario_padrao ORDER BY nome")],
            "fontes": [dict(x) for x in con.execute("SELECT * FROM diario_fonte ORDER BY chave")],
            "sem_oab": [
                p["nome"]
                for p in pessoas.listar(con)
                if p["papel"] in ("socio", "advogado")
                and not p["oab"]
                and p["id"] not in pessoas.nao_advogam(con)
            ],
            "alertas": alertas(con),
            "entrega": ultima_entrega(con),
        }


def buscar(banco: Path, ator: Ator, cfg: Config, desde: str | None = None) -> dict[str, Any]:
    """Busca na hora, a pedido: só por OAB, que responde em segundos."""
    exigir_papel(ator)
    try:
        de = date.fromisoformat(desde) if desde else None
    except ValueError:
        raise Invalido("`desde` deve ser uma data AAAA-MM-DD.") from None
    return coletar(banco, do_servidor(cfg), de, com_cadernos=False)


# ---------------------------------------------------------------- padrões do escritório


COMUNS = (
    "",
    "Intimem-se as partes para ciência da decisão, no prazo de 15 (quinze) dias.",
    "Cite-se o réu para contestar no prazo legal, sob pena de revelia. Publique-se.",
    "Ficam os advogados intimados da audiência de conciliação designada, OAB/SP 999999.",
)


def vigiar(banco: Path, ator: Ator, nome: str, padrao: str, exemplo: str) -> dict[str, Any]:
    """Guarda uma busca no texto do caderno. O exemplo é o teste: sem achar nele, não entra."""
    exigir_papel(ator)
    nome, exemplo = " ".join((nome or "").split())[:60], (exemplo or "").strip()[:2_000]
    if not nome or not padrao or not exemplo:
        raise Invalido("Falta o nome, o padrão ou um exemplo de texto que ele deve achar.")
    if len(padrao) > 300:
        raise Invalido("O padrão passa de 300 letras.", "Divida em mais de uma busca.")
    try:
        expressao = diario_leitor.compilar(padrao)
    except re2.error as erro:
        raise Invalido(
            f"Padrão inválido: {erro}.", "Use a sintaxe do RE2: sem lookahead nem referência."
        ) from None

    try:
        re.compile(padrao, re.I)  # o programa do computador do escritório usa o do Python
    except re.error as erro:
        raise Invalido(f"Padrão inválido: {erro}.", "Use só a sintaxe comum de regex.") from None

    def acha(texto: str) -> bool:
        return bool(expressao.search(texto) or expressao.search(diario_leitor.sem_acento(texto)))

    if not acha(diario_leitor.limpar(exemplo)):
        raise Invalido(
            "O padrão não acha nem o exemplo.", "Corrija e tente de novo.", regra="R-128"
        )
    if any(acha(t) for t in COMUNS):
        raise Invalido(
            "O padrão é amplo demais: acharia qualquer intimação.",
            "Use algo próprio do cliente ou do assunto.",
            regra="R-128",
        )
    with db.transacao(banco) as con:
        n = con.execute("SELECT count(*) AS n FROM diario_padrao").fetchone()["n"]
        if n >= MAX_PADROES:
            raise Invalido(f"Já há {MAX_PADROES} buscas.", "Pare uma antes.")
        con.execute(
            "INSERT INTO diario_padrao VALUES (?, ?, ?, ?, ?) ON CONFLICT (nome) DO UPDATE SET "
            "padrao = excluded.padrao, exemplo = excluded.exemplo",
            (nome, padrao, exemplo, ator.pessoa_id, agora()),
        )
        caderno.evento(con, ator, "criou busca no diário", None, None, {"nome": nome})
    return {
        "mensagem": f"Busca “{nome}” guardada. Vale a partir do próximo caderno, sem IA: "
        "sempre do mesmo jeito."
    }


def parar(banco: Path, ator: Ator, nome: str) -> dict[str, Any]:
    exigir_papel(ator)
    with db.transacao(banco) as con:
        if not con.execute("DELETE FROM diario_padrao WHERE nome = ?", (nome,)).rowcount:
            raise NaoEncontrado(f"Não há busca chamada “{nome}”.")
        caderno.evento(con, ator, "parou busca no diário", None, {"nome": nome}, None)
    return {"mensagem": f"A busca “{nome}” parou. O que ela já achou continua no Prumo."}
