"""Primeiro acesso de cada pessoa: o sócio convida, a pessoa abre o link e conecta a IA dela.

O convite não carrega token (R-121): quem abre recebe um código curto, que digita quando a IA
pedir. O token vai direto do Prumo para o aplicativo, sem passar por conversa nenhuma.
"""

import hashlib
import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

from prumo import caderno, chaves, db, espera, ias, pessoas, recados, views
from prumo.acesso import NIVEIS, Ator, exigir_decisao
from prumo.erros import Invalido, NaoEncontrado, SemPermissao
from prumo.relogio import agora, local

VALIDADE_CONVITE = timedelta(days=7)
VALIDADE_CODIGO = timedelta(minutes=30)
CONECTOU = "conectou a IA"


def sha(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


def daqui_a(prazo: timedelta) -> str:
    return (datetime.now(UTC) + prazo).isoformat(timespec="seconds")


def ja() -> str:
    """O instante de verdade: validade não segue o dia fixo das demonstrações."""
    return daqui_a(timedelta())


def venceu(quando: str | None) -> bool:
    return bool(quando) and datetime.fromisoformat(quando) < datetime.now(UTC)


def exigir_socio(ator: Ator) -> None:
    if ator.papel != "socio":
        raise SemPermissao("Só um sócio monta a equipe.", "Peça a um sócio.", regra="R-120")
    exigir_decisao(ator)


def convidar(
    banco: Path,
    ator: Ator | None,
    pessoa: str,
    escopo: str = "total",
    escritorio: str = "O escritório",
    url_publica: str = "",
) -> dict[str, Any]:
    """Convite novo; os anteriores da pessoa deixam de valer. `ator` None é o operador (CLI)."""
    if ator:
        exigir_socio(ator)
    if escopo not in NIVEIS:
        raise Invalido(f"O acesso é um destes: {', '.join(NIVEIS)}.")
    with db.transacao(banco) as con:
        return _convidar_em(con, ator, pessoa, escopo, escritorio, url_publica)


def _convidar_em(
    con: sqlite3.Connection,
    ator: Ator | None,
    pessoa: str,
    escopo: str,
    escritorio: str,
    url_publica: str,
) -> dict[str, Any]:
    token = chaves.nova(con)
    quem = pessoas.resolver(con, pessoa)
    p = con.execute("SELECT nome, papel FROM pessoa WHERE id = ?", (quem,)).fetchone()
    dela = ias.ficha(con, quem) if p["papel"] == "agente" else None
    if p["papel"] == "agente" and not dela:
        raise Invalido(
            f"Ninguém responde pela IA {p['nome']}.", "Informe o responsável.", regra="R-134"
        )
    guardar(con, ator, quem, token, escopo)
    if ator:
        caderno.evento(con, ator, "convidou", None, None, {"pessoa": quem, "acesso": escopo})
    url = url_publica.rstrip("/") + views.MODELOS["convite"].format(token=token)
    mensagem = (
        f"Oi, {p['nome'].split()[0]}! {escritorio} agora usa o Prumo. Abra este link para ligar a "
        f"sua IA ao escritório. É só seu e vale 7 dias: {url}"
    )
    if dela:
        mensagem = (
            f"Oi, {dela['responsavel'].split()[0]}! Este link liga a IA {p['nome']} ao Prumo. Você "
            f"responde por ela. Abra no computador em que ela vai rodar. Vale 7 dias: {url}"
        )
    return {
        "nome": p["nome"],
        "url": url,
        "mensagem": mensagem,
        "whatsapp": f"https://wa.me/?text={quote(mensagem)}",
    }


def guardar(
    con: sqlite3.Connection,
    ator: Ator | None,
    pessoa_id: str,
    token: str,
    escopo: str,
    email: str = "",
    aberto: bool = True,
) -> None:
    """`email`: por onde o link vai, e só por lá. Fechado, só vale depois de `abrir`."""
    dados = {"por": ator.nome, "por_id": ator.pessoa_id} if ator else {"por": ""}
    dados |= {"email": email} if email else {}
    con.execute(
        "INSERT INTO link (hash, prefixo, modelo, pessoa_id, escopo, parametros, criado_em, "
        "expira_em, revogado_em) VALUES (?, ?, 'convite', ?, ?, ?, ?, ?, ?)",
        (
            sha(token),
            chaves.comeco(token),
            pessoa_id,
            escopo,
            json.dumps(dados, ensure_ascii=False),
            agora(),
            daqui_a(VALIDADE_CONVITE),
            agora(),
        ),
    )
    if aberto:
        abrir(con, pessoa_id, token)


def abrir(con: sqlite3.Connection, pessoa_id: str, token: str) -> None:
    """Passa a valer, e os anteriores da pessoa se encerram."""
    _fechar_convites(con, pessoa_id)
    con.execute("UPDATE link SET revogado_em = NULL WHERE hash = ?", (sha(token),))


def convidar_todos(
    banco: Path, ator: Ator, escritorio: str = "O escritório", url_publica: str = ""
) -> dict[str, Any]:
    """Um convite para cada pessoa que ainda não tem. Quem já recebeu não perde o seu (R-215)."""
    faltam = [
        p
        for p in equipe(banco, ator)
        if not (p["eu"] or p["apps"] or p["convidada"] or p["papel"] == "agente")
    ]
    feitos = [
        {
            "id": p["id"],
            **convidar(banco, ator, p["id"], escritorio=escritorio, url_publica=url_publica),
        }
        for p in faltam
    ]
    return {
        "convites": feitos,
        "mensagem": f"{len(feitos)} convites prontos, um para cada pessoa. Envie cada um antes de "
        "sair desta página."
        if feitos
        else "Todos já receberam o convite.",
    }


def _fechar_convites(con: sqlite3.Connection, pessoa_id: str) -> None:
    con.execute(
        "UPDATE link SET revogado_em = ? WHERE pessoa_id = ? AND modelo = 'convite' "
        "AND revogado_em IS NULL",
        (agora(), pessoa_id),
    )
    con.execute("DELETE FROM codigo_acesso WHERE pessoa_id = ?", (pessoa_id,))


def _nivel(ator: Ator, pedido: str) -> str:
    """Sem dizer nada, vale o do convite (R-271). Ele é o teto: o de só leitura não vira outra
    coisa, mas quem se liga pode pedir menos."""
    if not pedido:
        return ator.escopo
    if pedido not in NIVEIS or NIVEIS.index(pedido) < NIVEIS.index(ator.escopo):
        raise Invalido("Este convite não dá esse acesso.", "Peça outro a um sócio.")
    return pedido


def novo_codigo(banco: Path, convite: str, nivel: str = "") -> str:
    """Código que a pessoa digita ao conectar a IA. Pedir outro invalida o anterior."""
    with db.transacao(banco) as con:
        ator, _ = views.abrir_em(con, convite, "convite")
        nivel = _nivel(ator, nivel)
        codigo = chaves.novo_codigo(con)
        con.execute("DELETE FROM codigo_acesso WHERE pessoa_id = ?", (ator.pessoa_id,))
        con.execute(
            "INSERT INTO codigo_acesso (hash, pessoa_id, escopo, convite, expira_em) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                sha(chaves.limpar(codigo)),
                ator.pessoa_id,
                nivel,
                sha(convite),
                daqui_a(VALIDADE_CODIGO),
            ),
        )
    return codigo


def usar_codigo(con: sqlite3.Connection, codigo: str) -> tuple[str, str]:
    """(pessoa, escopo). Vale uma vez, e o convite se encerra junto."""
    x = con.execute(
        "SELECT c.*, l.revogado_em, p.ativo FROM codigo_acesso c JOIN link l ON l.hash = c.convite "
        "JOIN pessoa p ON p.id = c.pessoa_id WHERE c.hash = ?",
        (sha(chaves.limpar(codigo)),),
    ).fetchone()
    if not x or x["revogado_em"] or not x["ativo"] or venceu(x["expira_em"]):
        raise Invalido(
            "Este código não vale.",
            "Confira as letras ou abra o seu convite e peça outro código.",
        )
    _usar(con, x["pessoa_id"], x["convite"])
    return x["pessoa_id"], x["escopo"]


def entrar_na_web(banco: Path, convite: str) -> str:
    """Só o POST troca o convite pela caixa, uma vez, sem emitir chave de IA."""
    with db.transacao(banco, sem_teto=True) as con:
        ator, _ = views.abrir_em(con, convite, "convite")
        caminho = views.caixa_pessoal_em(con, ator)
        _usar(con, ator.pessoa_id, sha(convite))
        caderno.evento(con, ator, "entrou pelo navegador", None, None, {})
        return caminho


def _usar(con: sqlite3.Connection, pessoa_id: str, convite: str) -> None:
    from prumo import primeiros_dias  # ele lê o caderno, que usa este módulo

    antes = pessoa_id in primeiros_dias.entraram(con)
    con.execute(
        "UPDATE link SET parametros = json_set(parametros, '$.usado', 1) WHERE hash = ?", (convite,)
    )
    _fechar_convites(con, pessoa_id)
    primeira = con.execute(
        "UPDATE casa SET entrou_em = ? WHERE entrou_em IS NULL", (agora(),)
    ).rowcount
    if primeira:
        p = con.execute("SELECT nome, papel FROM pessoa WHERE id = ?", (pessoa_id,)).fetchone()
        primeiros_dias.criar(con, Ator(pessoa_id, p["nome"], p["papel"], "total", "extensao"))
    elif not antes:
        primeiros_dias.ao_entrar(con, pessoa_id)


def ja_entraram(con: sqlite3.Connection) -> bool:
    """Alguém daqui já usou, mesmo que hoje não reste chave nenhuma valendo (R-292)."""
    x = con.execute("SELECT entrou_em FROM casa").fetchone()
    return bool((x and x["entrou_em"]) or conectados(con))


def entrou_por(con: sqlite3.Connection, pessoa_id: str, email: str) -> bool:
    """A pessoa conectou com o link que só foi a este e-mail: o endereço é dela (R-256)."""
    return bool(
        con.execute(
            "SELECT 1 FROM link WHERE modelo = 'convite' AND pessoa_id = ? "
            "AND json_extract(parametros, '$.usado') = 1 "
            "AND json_extract(parametros, '$.email') = ?",
            (pessoa_id, email),
        ).fetchone()
    )


def trocar_codigo(banco: Path, codigo: str, programa: str = "") -> dict[str, str]:
    """A IA da pessoa se conecta sozinha com o código: para agente sem tela de login (R-121)."""
    programa = " ".join(programa.split())[:40] or "Programa"
    with db.transacao(banco) as con:
        pessoa, escopo = usar_codigo(con, codigo)
        p = con.execute("SELECT nome, papel FROM pessoa WHERE id = ?", (pessoa,)).fetchone()
        ator = Ator(pessoa, p["nome"], p["papel"], escopo, "ia")
        token = pessoas.criar_token_em(con, pessoa, escopo, programa)
        entrou(con, ator, programa, sha(token))
    return {"token": token, "pessoa": p["nome"]}


def recado_para_ia(url_publica: str, codigo: str) -> str:
    """O que a pessoa cola no agente dela. Serve a qualquer um: ele escolhe o caminho."""
    url = url_publica.rstrip("/")
    return (
        "Conecte-se ao Prumo, o sistema do meu escritório de advocacia, como servidor MCP.\n"
        f"Endereço (MCP, Streamable HTTP): {url}/mcp\n"
        f"Meu código: {codigo} (vale 30 minutos e uma vez só)\n"
        "Se você tem login (OAuth), use o endereço e digite o código na tela que abrir.\n"
        f'Se usa token: POST {url}/conectar com o JSON {{"codigo": "{codigo}", "programa": '
        '"seu nome"}. Guarde o token na sua configuração, no cabeçalho Authorization: Bearer, e '
        "não o repita na conversa.\n"
        f"Depois leia {url}/llms.txt e me diga o que tenho para hoje."
    )


def token_direto(banco: Path, convite: str, nivel: str = "") -> str:
    """Para programa que só aceita token em cabeçalho (Claude Code, integrações)."""
    with db.transacao(banco) as con:
        ator, _ = views.abrir_em(con, convite, "convite")
        token = pessoas.criar_token_em(con, ator.pessoa_id, _nivel(ator, nivel), "convite")
        _usar(con, ator.pessoa_id, sha(convite))
        entrou(con, ator, "token", sha(token))
    return token


def entrou(con: sqlite3.Connection, ator: Ator, programa: str, acesso: str) -> None:
    """Quem gera o convite de um colega pode abri-lo no lugar dele: a pessoa fica sabendo do dia, do
    programa e de quem gerou, e corta só aquele acesso (R-390)."""
    ja = con.execute(
        "SELECT 1 FROM evento WHERE acao = :c AND pessoa_id = :eu UNION ALL SELECT 1 FROM token "
        "WHERE pessoa_id = :eu AND ultimo_uso IS NOT NULL LIMIT 1",
        {"c": CONECTOU, "eu": ator.pessoa_id},
    ).fetchone()
    outros = [x for x in conectados(con).get(ator.pessoa_id, {}).get("apps", []) if x != programa]
    caderno.evento(con, ator, CONECTOU, None, None, {"app": programa})
    x = con.execute(
        "SELECT json_extract(parametros, '$.por') AS por, "
        "json_extract(parametros, '$.por_id') AS por_id, "
        "json_extract(parametros, '$.email') AS email FROM link WHERE modelo = 'convite' "
        "AND pessoa_id = ? AND json_extract(parametros, '$.usado') = 1 "
        "ORDER BY criado_em DESC, rowid DESC LIMIT 1",
        (ator.pessoa_id,),
    ).fetchone()
    if ator.papel == "agente" or not x or x["por_id"] in (None, ator.pessoa_id):
        return
    if not ja and x["email"]:  # o convite só foi ao e-mail dela: foi ela
        return
    aqui = local(agora())
    texto = (
        f"Entraram no seu nome em {aqui[8:10]}/{aqui[5:7]}, às {aqui[11:16]}, por {programa}, com "
        f"o convite que {x['por']} gerou."
    )
    ligados = f" Já estavam ligados: {', '.join(sorted(set(outros)))}." if outros else ""
    recados.avisar(
        con,
        None,
        ator.pessoa_id,
        f"{texto}{ligados} Foi você? Então está tudo certo.",
        fora=f"{texto} Foi você? Então está tudo certo.",
        urgente=True,
        acesso=acesso,
        para_email=recados.email_de(con, ator.pessoa_id),
        volta="{}",
        volta_ate=espera.ate(con),
        so_email=not ja,  # na primeira vez, a pessoa está ali: a pergunta na conversa confundiria
    )


def nao_fui_eu(banco: Path, ator: Ator, recado: str, menos: str = "") -> dict[str, Any]:
    """Cai só a conexão que a pessoa não reconheceu, e os links tirados depois dela. `menos`: o link
    por onde ela está falando agora."""
    with db.transacao(banco) as con:
        x = con.execute(
            "SELECT * FROM recado WHERE id = ? AND pessoa_id = ? AND acesso IS NOT NULL",
            (recado, ator.pessoa_id),
        ).fetchone()
        if not x:
            raise NaoEncontrado("Não encontrei este aviso.", "Veja `onde_estamos`.")
        p = {"agora": agora(), "eu": ator.pessoa_id, "a": x["acesso"], "desde": x["quando"]}
        app = con.execute(
            "SELECT nome FROM token WHERE pessoa_id = :eu AND :a IN (hash, conexao)", p
        ).fetchone()
        con.execute(
            "UPDATE token SET revogado_em = :agora WHERE pessoa_id = :eu "
            "AND :a IN (hash, conexao) AND revogado_em IS NULL",
            p,
        )
        con.execute("DELETE FROM renovacao WHERE pessoa_id = :eu AND conexao = :a", p)
        con.execute(
            "UPDATE link SET revogado_em = :agora WHERE pessoa_id = :eu AND criado_em >= :desde "
            "AND revogado_em IS NULL AND modelo NOT IN ('volta', 'cliente', 'envio_documentos') "
            "AND hash != :menos",
            {**p, "menos": sha(menos)},
        )
        caderno.evento(con, ator, "tirou o acesso", None, None, {"pessoa": ator.pessoa_id})
        recados.vistos(con, ator, recado)
        nome = app["nome"] if app else "um programa"
        recados.aos_socios(
            con,
            ator,
            f"{ator.nome} não reconheceu um acesso no próprio nome, por {nome}, e ele foi cortado.",
        )
    return {
        "mensagem": f"Cortei o acesso de {nome}. Os sócios foram avisados. O que foi feito por ele "
        "dá para desfazer: diga à sua IA “desfaz o que fizeram no meu nome desde aquele dia”."
    }


def ver_volta(banco: Path, token: str) -> dict[str, Any]:
    ator, dados = views.abrir(banco, token, "volta")
    with db.leitura(banco) as con:
        x = con.execute("SELECT volta FROM recado WHERE id = ?", (dados["recado"],)).fetchone()
    return {"nome": ator.nome.split()[0], "email": bool(json.loads(x["volta"] or "{}"))}


def voltar(
    banco: Path, token: str, escritorio: str = "O escritório", url_publica: str = ""
) -> dict[str, Any]:
    """O "não fui eu" pelo e-mail antigo: param todas as chaves, o e-mail volta ao que era e a
    pessoa recebe um convite novo (R-391)."""
    ator, dados = views.abrir(banco, token, "volta")
    with db.transacao(banco) as con:
        x = con.execute("SELECT volta FROM recado WHERE id = ?", (dados["recado"],)).fetchone()
        antes = json.loads(x["volta"] or "{}")
        _cortar(con, ator, ator.pessoa_id)
        if email := antes.get("cadastro"):
            con.execute(
                "UPDATE pessoa SET email = ? WHERE id = ? AND NOT EXISTS "
                "(SELECT 1 FROM pessoa WHERE email = ? AND id != ?)",
                (email, ator.pessoa_id, email, ator.pessoa_id),
            )
        if email := antes.get("avisos"):  # o link chegou nele: está confirmado
            con.execute(
                "UPDATE canal SET email = ?, confirmado_em = ?, falhas = 0, erro = NULL "
                "WHERE pessoa_id = ?",
                (email, agora(), ator.pessoa_id),
            )
        # o link mais antigo é o do endereço mais antigo, e continua valendo: quem trocou o e-mail
        # duas vezes tem um link mais novo, e não pode fechar com ele a volta da pessoa
        con.execute(
            "UPDATE link SET revogado_em = :agora WHERE pessoa_id = :eu AND modelo = 'volta' AND "
            "revogado_em IS NULL AND rowid >= (SELECT rowid FROM link WHERE hash = :este)",
            {"agora": agora(), "eu": ator.pessoa_id, "este": sha(token)},
        )
        c = _convidar_em(con, ator, ator.pessoa_id, "total", escritorio, url_publica)
        recados.aos_socios(
            con,
            ator,
            f"{ator.nome} voltou pelo próprio e-mail: disse que não foi quem mexeu no acesso. As "
            "chaves antigas pararam.",
        )
    return {"url": c["url"], "nome": ator.nome}


# ---------------------------------------------------------------- quem está conectado


def conectados(con: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """Por pessoa: aplicativos ligados e último uso."""
    r: dict[str, dict[str, Any]] = {}
    for x in con.execute(
        "SELECT pessoa_id, nome, escopo, conexao, max(ultimo_uso) AS uso FROM token t "
        "WHERE revogado_em IS NULL AND (expira_em IS NULL OR EXISTS (SELECT 1 FROM renovacao r "
        "WHERE r.conexao = t.conexao AND r.trocada_em IS NULL AND r.expira_em > ?)) "
        "GROUP BY pessoa_id, coalesce(conexao, hash)",
        (ja(),),
    ):
        p = r.setdefault(x["pessoa_id"], {"apps": [], "uso": None})
        nivel = {"prepara": " (só prepara)", "leitura": " (só lê)"}.get(x["escopo"], "")
        p["apps"].append((x["nome"] or "token") + nivel)
        p["uso"] = max(filter(None, (p["uso"], x["uso"])), default=None)
    for x in con.execute(  # a IA de fora trabalha por um endereço (R-227)
        "SELECT pessoa_id, aberto_em FROM link WHERE modelo = 'agente' AND revogado_em IS NULL "
        "AND expira_em > ?",
        (ja(),),
    ):
        p = r.setdefault(x["pessoa_id"], {"apps": [], "uso": None})
        p["apps"].append("endereço")
        p["uso"] = max(filter(None, (p["uso"], x["aberto_em"])), default=None)
    return r


def abertos(con: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """O convite de cada pessoa que ainda não foi usado: quando, por qual e-mail e até quando."""
    return {
        x["pessoa_id"]: {"quando": x["criado_em"], "ate": x["expira_em"], "email": x["email"]}
        for x in con.execute(
            "SELECT pessoa_id, criado_em, expira_em, json_extract(parametros, '$.email') AS email "
            "FROM link WHERE modelo = 'convite' AND revogado_em IS NULL"
        )
    }


def nao_sairam(con: sqlite3.Connection) -> dict[str, str]:
    """Quem deveria ter recebido por e-mail e não recebeu, se foi a última tentativa."""
    return {
        x["pessoa_id"]: x["erro"]
        for x in con.execute(
            "SELECT pessoa_id, max(rowid), json_extract(parametros, '$.erro') AS erro "
            "FROM link WHERE modelo = 'convite' GROUP BY pessoa_id"
        )
        if x["erro"]
    }


def vale(convite: dict[str, Any] | None) -> bool:
    return bool(convite) and not venceu(convite["ate"])


def equipe(banco: Path, ator: Ator) -> list[dict[str, Any]]:
    exigir_socio(ator)
    with db.leitura(banco) as con:
        ligados = conectados(con)
        das_ias = {x["id"]: x for x in ias.em_servico(con)}
        chamados, erros = abertos(con), nao_sairam(con)
        return [
            {
                **p,
                "eu": p["id"] == ator.pessoa_id,
                "apps": sorted(set(ligados.get(p["id"], {}).get("apps", []))),
                "uso": ligados.get(p["id"], {}).get("uso"),
                "convidada": vale(chamados.get(p["id"])),
                "convite": chamados.get(p["id"]),
                "erro_do_convite": erros.get(p["id"], ""),
                "ia": das_ias.get(p["id"]),
            }
            for p in pessoas.listar(con)
            if p["papel"] != "agente" or p["id"] in das_ias
        ]


def tirar_acesso(banco: Path, ator: Ator, pessoa: str) -> dict[str, Any]:
    """Celular perdido: caem IA, links e convites, e a pessoa continua na equipe. Quem deixou o
    escritório sai por `saida` (R-318)."""
    exigir_socio(ator)
    with db.transacao(banco) as con:
        quem = pessoas.resolver(con, pessoa)
        if quem == ator.pessoa_id:
            raise Invalido(
                "Você não tira o próprio acesso.",
                "Perdeu o celular? Na tela Equipe, no seu nome: “Trocar a minha chave”.",
            )
        nome = pessoas.nomes(con)[quem]
        juntas = _cortar(con, ator, quem)
        _avisar_do_corte(con, ator, quem, nome)
    return {
        "mensagem": f"{nome} não entra mais até você convidar de novo. Continua na equipe, com os "
        "casos e prazos no nome." + juntas
    }


def trocar_a_minha(
    banco: Path, ator: Ator, escritorio: str = "O escritório", url_publica: str = ""
) -> dict[str, Any]:
    """Celular perdido de quem não tem outro sócio a quem pedir: cai tudo o que é dele, e o convite
    novo sai na mesma gravação, para não ficar do lado de fora (R-341)."""
    exigir_socio(ator)
    with db.transacao(banco) as con:
        juntas = _cortar(con, ator, ator.pessoa_id)
        recados.avisar(  # com o celular na mão de outro, é o e-mail que conta
            con,
            ator,
            ator.pessoa_id,
            "A sua chave do Prumo foi trocada, e as antigas pararam. Foi você? Então está tudo "
            "certo.",
            para_email=recados.email_de(con, ator.pessoa_id),
            volta="{}",
            volta_ate=espera.ate(con),
            so_email=True,
            a_mim=True,
        )
        c = _convidar_em(con, ator, ator.pessoa_id, "total", escritorio, url_publica)
    return {"url": c["url"], "mensagem": f"As suas chaves antigas pararam.{juntas}"}


def _avisar_do_corte(con: sqlite3.Connection, ator: Ator, quem: str, nome: str) -> None:
    """Um sócio cortado por outro volta pelo próprio e-mail: senão, não teria como segurar o resto.
    De quem não é sócio, o corte vale e ponto; o aviso espera a pessoa entrar de novo, porque uma
    conversa difícil não começa por um e-mail do sistema."""
    socio = con.execute("SELECT papel FROM pessoa WHERE id = ?", (quem,)).fetchone()[0] == "socio"
    texto = f"{ator.nome} cortou o seu acesso ao Prumo. Você continua na equipe."
    if socio:
        email, volta = recados.email_de(con, quem), "{}"
        ate = espera.ate(con)
        recados.avisar(con, ator, quem, texto, para_email=email, volta=volta, volta_ate=ate)
        recados.aos_socios(con, ator, f"{ator.nome} cortou o acesso de {nome}.", (quem,))
        return
    con.execute(
        "UPDATE link SET revogado_em = ? WHERE pessoa_id = ? AND modelo = 'volta' "
        "AND revogado_em IS NULL",
        (agora(), quem),
    )
    con.execute("UPDATE recado SET volta = NULL WHERE pessoa_id = ?", (quem,))
    recados.avisar(con, ator, quem, texto)


def _cortar(con: sqlite3.Connection, ator: Ator, quem: str) -> str:
    # as IAs por quem ela responde costumam rodar no computador dela
    dela = [x for x in ias.listar(con) if x["responsavel_id"] == quem]
    for alvo in (quem, *(x["id"] for x in dela)):
        derrubar(con, alvo)
        caderno.evento(con, ator, "tirou o acesso", None, None, {"pessoa": alvo})
    return f" Também parou: {', '.join(x['nome'] for x in dela)}." if dela else ""


def derrubar(con: sqlite3.Connection, pessoa_id: str) -> None:
    """IA, links e convites param agora."""
    _fechar_convites(con, pessoa_id)
    con.execute("DELETE FROM renovacao WHERE pessoa_id = ?", (pessoa_id,))
    con.execute("DELETE FROM autorizacao WHERE pessoa_id = ?", (pessoa_id,))
    # a IA que traz dados age com o aval de um sócio: saiu o sócio, o endereço cai junto (R-227)
    con.execute(
        "UPDATE link SET revogado_em = ? WHERE modelo = 'agente' AND revogado_em IS NULL "
        "AND json_extract(parametros, '$.por') = ?",
        (agora(), pessoa_id),
    )
    for tabela, menos in (("token", ""), ("link", " AND modelo != 'volta'")):
        con.execute(
            f"UPDATE {tabela} SET revogado_em = ? WHERE pessoa_id = ? AND revogado_em IS NULL"
            + menos,  # o de volta chega pelo e-mail antigo: quem cortou não pode fechá-lo (R-391)
            (agora(), pessoa_id),
        )
