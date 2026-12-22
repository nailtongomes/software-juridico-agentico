"""`pauta conferir`: o que falta para o escritório começar, em português e com o próximo passo."""

import os
import sqlite3
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

import httpx

from pauta import convites, copia, db, diario, pessoas
from pauta.config import Config

SINAL = {"ok": "ok     ", "aviso": "atenção", "falha": "FALTA  "}
LOCAIS = ("localhost", "127.0.0.1")


class Item(NamedTuple):
    situacao: str  # ok, aviso ou falha
    texto: str
    fazer: str = ""


def _comando(resto: str) -> str:
    """Como se chama o `pauta` nesta instalação: dentro do contêiner, no WSL ou direto."""
    return f"{os.environ.get('PAUTA_COMANDO') or 'pauta'} {resto}"


def _dados(cfg: Config) -> list[Item]:
    banco = Path(cfg.banco)
    try:
        db.migrar(banco)
        with db.transacao(banco) as con:
            con.execute("CREATE TABLE _conferir (x)")
            con.execute("DROP TABLE _conferir")
        with db.leitura(banco) as con:
            socios = [p["nome"] for p in pessoas.listar(con) if p["papel"] == "socio"]
            ligados = convites.conectados(con)
            guardada = copia.situacao(con)
    except (sqlite3.Error, OSError) as erro:
        return [
            Item(
                "falha",
                f"Não consigo gravar em {banco}: {erro}",
                "Confira se o disco está ligado ao contêiner e se há espaço.",
            )
        ]
    itens = [Item("ok", f"Dados gravados em {banco}")]
    if not socios:
        itens.append(
            Item("falha", "Ninguém cadastrado", _comando('comecar --nome "Nome do sócio"'))
        )
    elif not ligados:
        itens.append(
            Item(
                "aviso",
                f"{socios[0]} ainda não conectou uma IA",
                "Abra o convite. Perdeu? " + _comando(f'convite --pessoa "{socios[0]}"'),
            )
        )
    else:
        itens.append(Item("ok", f"Pessoas com IA conectada: {len(ligados)}"))
    if guardada["erro"]:
        itens.append(
            Item("falha", f"A última cópia falhou: {guardada['erro']}", _comando("copiar"))
        )
    elif not guardada["quando"]:
        itens.append(
            Item("aviso", "Nenhuma cópia de segurança ainda", "Faça já: " + _comando("copiar"))
        )
    else:
        itens.append(Item("ok", "Cópia de segurança feita e conferida"))
    return itens


def _endereco(cfg: Config, http: httpx.Client) -> list[Item]:
    url = cfg.url_publica.rstrip("/")
    partes = urlsplit(url)
    local = partes.hostname in LOCAIS
    if partes.scheme != "https" and not local:
        return [
            Item(
                "falha",
                f"O endereço {url} não usa HTTPS",
                "Corrija PAUTA_URL_PUBLICA: as IAs só conectam por https://",
            )
        ]
    try:
        vivo = http.get(f"{url}/saude").status_code == 200
        porta = http.post(f"{url}/mcp", json={}).status_code
    except httpx.HTTPError as erro:
        return [
            Item(
                "falha",
                f"{url} não responde ({type(erro).__name__})",
                "Confira se o domínio aponta para este servidor e se as portas 80 e 443 estão "
                "abertas. O certificado pode levar alguns minutos.",
            )
        ]
    if not vivo or porta != 401:  # sem token, a porta da IA tem de recusar
        return [Item("falha", f"{url} responde, mas não é o Pauta", "Confira o domínio.")]
    if local:
        return [
            Item(
                "aviso",
                f"{url} só abre neste computador",
                "Serve para IA instalada aqui (Claude Code e similares). O Claude e o ChatGPT do "
                "navegador e do celular precisam de um endereço público.",
            )
        ]
    return [Item("ok", f"{url} responde com HTTPS e pede login à IA")]


def _cnj(cfg: Config, transporte: httpx.BaseTransport | None) -> Item:
    cnj = diario.Cnj(cfg.djen_url, transporte, esperar=lambda _: None)
    try:
        cnj.responde()
    except diario.Bloqueado:
        return Item(
            "aviso",
            "O CNJ recusa este servidor: ele está fora do Brasil",
            "O diário será lido por um computador de vocês. Diga à sua IA: “o servidor está fora "
            "do Brasil, me ajuda a ler o diário por aqui”.",
        )
    except diario.Falhou as erro:
        return Item("aviso", f"Diário: {erro}", "Rode de novo daqui a pouco.")
    return Item("ok", "O CNJ atende este servidor: o diário é lido sozinho, todo dia")


def conferir(
    cfg: Config,
    transporte: httpx.BaseTransport | None = None,
    transporte_cnj: httpx.BaseTransport | None = None,
) -> list[Item]:
    with httpx.Client(transport=transporte, timeout=15) as http:
        return [*_dados(cfg), *_endereco(cfg, http), _cnj(cfg, transporte_cnj)]


def como_texto(itens: list[Item]) -> str:
    linhas = []
    for x in itens:
        linhas.append(f"{SINAL[x.situacao]}  {x.texto}")
        if x.fazer:
            linhas.append(f"         → {x.fazer}")
    return "\n".join(linhas)
