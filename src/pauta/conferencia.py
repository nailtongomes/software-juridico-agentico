"""`pauta conferir`: o que falta para o escritório começar, em português e com o próximo passo."""

import os
import sqlite3
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlsplit

import httpx

from pauta import contas, convites, copia, correio, db, diario, escritorios, pessoas
from pauta.config import Config
from pauta.erros import ErroPauta

SINAL = {"ok": "ok     ", "aviso": "atenção", "falha": "FALTA  "}
LOCAIS = ("localhost", "127.0.0.1")


class Item(NamedTuple):
    situacao: str  # ok, aviso ou falha
    texto: str
    fazer: str = ""
    com: str = "pessoa"  # quem resolve: a pessoa, o servidor (quem cuida dele) ou um passo do guia


def _comando(resto: str) -> str:
    """Como se chama o `pauta` nesta instalação: dentro do contêiner, no WSL ou direto."""
    return f"{os.environ.get('PAUTA_COMANDO') or 'pauta'} {resto}"


def _dados(cfg: Config) -> list[Item]:
    banco = Path(cfg.banco)
    try:
        copia.atualizar(banco, cfg.pasta_copias)
        with db.transacao(banco) as con:
            con.execute("CREATE TABLE _conferir (x)")
            con.execute("DROP TABLE _conferir")
        with db.leitura(banco) as con:
            socios = [p["nome"] for p in pessoas.listar(con) if p["papel"] == "socio"]
            ligados = convites.conectados(con)
            guardada = copia.situacao(con)
    except ErroPauta as erro:
        return [Item("falha", erro.mensagem, erro.proximo_passo)]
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
        with db.leitura(Path(cfg.banco)) as con:
            entrega, parado = diario.ultima_entrega(con), diario.alertas(con)
        if entrega and not parado:
            return Item(
                "ok",
                f"O diário chega pelo computador de {entrega['nome']}, lido até ontem "
                "(o CNJ recusa servidor de hospedagem)",
            )
        return Item(
            "aviso",
            "O CNJ recusa este servidor, como recusa hospedagem em geral, mesmo no Brasil",
            "É o esperado. Deixe um computador do escritório lendo todo dia: docs/instalacao.md, "
            "“O diário”.",
        )
    except diario.Falhou as erro:
        return Item("aviso", f"Diário: {erro}", "Rode de novo daqui a pouco.")
    return Item("ok", "O CNJ atende este servidor: o diário é lido sozinho, todo dia")


def primeiro_dia(cfg: Config) -> list[Item]:
    """O que falta para pôr dados reais e começar o piloto. Nada aqui impede o servidor de subir."""
    with db.leitura(Path(cfg.banco)) as con:
        gente = [p for p in pessoas.listar(con) if p["papel"] != "agente"]
        ligados = convites.conectados(con)
        guardada = copia.situacao(con)
        diario_falhou = diario.alertas(con)
        com_email, sem_sair = correio.parados(con)
        recebem = correio.recebem(con)
        lido = con.execute(
            "SELECT 1 FROM diario_fonte WHERE coberta_ate IS NOT NULL AND chave LIKE 'OAB %'"
        ).fetchone()

        def quantos(onde: str) -> int:
            return con.execute(
                f"SELECT count(*) AS n FROM nota WHERE arquivada = 0 AND {onde}"
            ).fetchone()["n"]

        processos = quantos("tipo = 'processo'")
        sem_conferir = quantos(
            "tipo = 'prazo' AND json_extract(campos_json, '$.situacao') = 'cadastrado'"
        )
    itens = []

    def ver(certo: Any, texto: str, falta: str, fazer: str, com: str = "pessoa") -> None:
        itens.append(Item("ok", texto) if certo else Item("aviso", falta, fazer, com))

    if (urlsplit(cfg.url_publica).hostname or "").endswith("sslip.io"):
        ver(
            False,
            "",
            "O endereço ainda é o provisório",
            "Use um domínio do escritório: trocar depois obriga todos a conectar de novo.",
            "servidor",
        )
    fora = ", ".join(p["nome"] for p in gente if p["id"] not in ligados)
    ver(
        gente and not fora,
        "Toda a equipe conectou a IA",
        f"Falta conectar: {fora or 'cadastre a equipe'}",
        "Mande o convite pela tela Equipe, ou o link pessoal a quem não quiser usar IA.",
        "passo",
    )
    sem_oab = ", ".join(
        p["nome"] for p in gente if p["papel"] in ("socio", "advogado") and not p["oab"]
    )
    ver(
        not sem_oab,
        "OAB de todos os advogados cadastrada",
        f"Sem OAB: {sem_oab}",
        "Sem ela, as publicações dessas pessoas não são achadas. Peça à IA: “a OAB da Ana é…”.",
        "passo",
    )
    ver(
        len(gente) > 1,
        "Há quem confira a data que o outro cadastrou",
        "Só uma pessoa na equipe: ninguém confere as datas",
        "Inclua ao menos mais uma pessoa.",
    )
    ver(
        lido and not diario_falhou,
        "Diário lido até ontem",
        diario_falhou[0] if diario_falhou else "O diário ainda não foi lido nenhuma vez",
        "Leia por um computador do escritório (docs/instalacao.md, “O diário”) e procure uma "
        "publicação que vocês já conhecem.",
        "pessoa" if diario_falhou else "passo",
    )
    ver(
        cfg.aviso_url,
        "Aviso de falha sai do Pauta para o celular ou o grupo",
        "Se algo falhar, só fica sabendo quem abrir o Pauta",
        "Preencha PAUTA_AVISO_URL e teste com " + _comando("avisar") + " (docs/entrada-no-ar.md).",
        "servidor",
    )
    if cfg.email_servidor:
        erro = correio.testar(cfg)
        ver(
            not erro,
            "E-mail pronto para avisar",
            f"E-mail: {erro}",
            "Confira PAUTA_EMAIL_* no .env.",
            "servidor",
        )
    else:
        ver(
            False,
            "",
            f"{com_email} pessoas esperam aviso por e-mail, e ele não sai"
            if com_email
            else "Prazo urgente só avisa quem abrir o Pauta",
            "Preencha PAUTA_EMAIL_SERVIDOR (docs/entrada-no-ar.md, “E-mail”).",
            "servidor",
        )
    if cfg.email_servidor:
        sem_alarme = [p["nome"] for p in gente if p["id"] not in recebem]
        ver(
            not sem_alarme,
            "Todos recebem por e-mail o alarme de prazo do dia",
            "Ainda não recebem por e-mail o alarme de prazo do dia: " + ", ".join(sem_alarme),
            "Cada um diz à própria IA “me avisa por e-mail”, ou liga no fim da lista dele.",
        )
    if sem_sair:
        ver(
            False,
            "",
            f"{sem_sair} pessoas com e-mail falhando",
            "Elas veem o motivo na lista delas.",
        )
    ver(
        processos,
        f"Carteira com {processos} processos",
        "Nenhum processo cadastrado",
        "Peça à IA: “trazer os dados do outro sistema”.",
        "passo",
    )
    ver(
        not sem_conferir,
        "Nenhum prazo com data por conferir",
        f"{sem_conferir} prazos com a data por conferir",
        "Outra pessoa confere, em “Meu painel”.",
    )
    ver(
        guardada["fora_em"],
        "Cópia de segurança também fora do servidor",
        "As cópias ficam só neste servidor",
        "docs/piloto.md, “Fora do servidor”.",
        "servidor",
    )
    ver(
        guardada["ensaiada_em"],
        "Ensaio de volta da cópia feito",
        "Ninguém ensaiou voltar uma cópia",
        "Leva segundos e não mexe em nada: " + _comando("ensaiar"),
        "servidor",
    )
    if cfg.escritorios:  # hóspede: do servidor cuida quem hospeda, em `pauta escritorios`
        return [x for x in itens if x.com != "servidor"]
    return itens


def dos_escritorios(cfg: Config, transporte: httpx.BaseTransport | None = None) -> list[Item]:
    """O mesmo, para quem hospeda vários num endereço só."""
    d = escritorios.listar(cfg)
    n = len(d["itens"])
    itens = [Item("ok", f"{n} {'escritório' if n == 1 else 'escritórios'} em {cfg.escritorios}")]
    if not d["itens"]:
        novo = _comando('novo --escritorio "Nome" --socio "Nome do sócio"')
        itens = [Item("aviso", "Nenhum escritório ainda", novo)]
    for x in d["itens"]:
        itens += [Item("aviso", f"{x['nome']} ({x['codigo']}): {f}") for f in x["falhas"]]
    if d["copias_so_aqui"]:
        itens.append(
            Item(
                "aviso", "As cópias ficam só neste servidor", "docs/piloto.md, “Fora do servidor”."
            )
        )
    if cfg.contas:
        if sem := contas.falta(cfg):
            itens.append(
                Item("falha", "Ninguém consegue criar conta", f"Preencha {' e '.join(sem)}.")
            )
        else:
            itens.append(
                Item("ok", f"Contas abertas: {contas.porta(cfg).vagas} de {cfg.contas} vagas")
            )
    if not cfg.aviso_url:
        falta = "Se algo falhar, só sabe quem olhar a lista de escritórios"
        itens.append(Item("aviso", falta, "Preencha PAUTA_AVISO_URL (docs/entrada-no-ar.md)."))
    with httpx.Client(transport=transporte, timeout=15) as http:
        return [*itens, *_endereco(cfg, http)]


def conferir(
    cfg: Config,
    transporte: httpx.BaseTransport | None = None,
    transporte_cnj: httpx.BaseTransport | None = None,
) -> list[Item]:
    dados = _dados(cfg)
    if dados[0].situacao == "falha":  # o banco não abre: o resto depende dele
        return dados
    with httpx.Client(transport=transporte, timeout=15) as http:
        return [*dados, *_endereco(cfg, http), _cnj(cfg, transporte_cnj)]


def como_texto(itens: list[Item]) -> str:
    linhas = []
    for x in itens:
        linhas.append(f"{SINAL[x.situacao]}  {x.texto}")
        if x.fazer:
            linhas.append(f"         → {x.fazer}")
    return "\n".join(linhas)
