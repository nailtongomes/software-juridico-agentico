"""Telas de link: agenda no celular e envio de documentos pelo cliente.

Sem login: o link é a chave (views.abrir). As ações chamam os serviços (agenda, documentos),
nunca regras próprias. `renderizar_*` também gera as versões de demonstração estáticas usadas
nas capturas de tela e no GitHub Pages (demo=True: nada é gravado).
"""

import os
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Annotated, Any, BinaryIO, Literal
from urllib.parse import quote, urlencode

import anyio
from fastapi import APIRouter, Form, Request
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, PackageLoader, select_autoescape
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask
from starlette.datastructures import UploadFile

from prumo import (
    a_decidir,
    acompanhar,
    agenda,
    agentes,
    arrumacao,
    boletim,
    caderno,
    calendario,
    captura,
    central_prazos,
    chamados,
    chegou,
    comandos,
    conexao,
    consultas,
    contas,
    convite_email,
    convites,
    correio,
    db,
    dia,
    diario,
    documentos,
    escritorio,
    estacao,
    etiquetas,
    fechamento,
    fora,
    ias,
    importacao,
    levar,
    listas,
    mesa,
    meu_painel,
    noticias,
    oauth,
    organizacao,
    pedidos,
    pessoas,
    planilha,
    plano_prazo,
    primeiros_dias,
    protocolos,
    relatorios,
    relogio,
    remessas,
    revisao,
    saida,
    trabalho,
    views,
    vitrine,
)
from prumo.acesso import Ator, pode_escrever
from prumo.config import Config
from prumo.erros import Conflito, ErroPrumo, Invalido, NaoEncontrado, SemPermissao
from prumo.falhas import so_le_texto
from prumo.relogio import DIAS, dizer_dia, dizer_passado, hoje, local

telas = Environment(
    loader=PackageLoader("prumo", "telas"),
    autoescape=select_autoescape(["html"]),
    trim_blocks=True,
    lstrip_blocks=True,
)
CODIGO_FONTE = "https://github.com/nailtongomes/software-juridico-agentico"
# AGPL §13: quem usa pela rede deve achar o código-fonte. Quem modificar, aponte para o seu.
telas.globals["codigo_fonte"] = CODIGO_FONTE
telas.globals |= {"comandos": comandos, "pedir": comandos.do_item}
PASTA_ESTATICA = Path(__file__).parent / "estatico"
MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def _periodo(ini: str, fim: str) -> str:
    a, b = date.fromisoformat(ini), date.fromisoformat(fim)
    if a == b:
        return f"{a.day} {MESES[a.month - 1]}"
    return f"{a.day} {MESES[a.month - 1]} – {b.day} {MESES[b.month - 1]}"


def renderizar_agenda(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    pessoa: str | None = None,
    inicio: str | None = None,
    estatico: str = "/estatico",
    demo: bool = False,
    links: dict[str, str] | None = None,
    abas: dict[str, str] | None = None,
) -> str:
    semana = inicio or agenda.primeiro_dia().isoformat()  # a view mostra seg–dom
    dados = agenda.listar(banco, ator, pessoa=pessoa, inicio=semana, dias=7)
    ini = date.fromisoformat(dados["inicio"])

    def link(**q: str | None) -> str:
        if links is not None:  # demonstração estática: links fixos
            return links.get(q.get("pessoa") or "", "#")
        partes = {"pessoa": pessoa, "inicio": inicio, **q}
        query = "&".join(f"{k}={v}" for k, v in partes.items() if v)
        return f"{base}?{query}" if query else base

    filtros = []
    if ator.papel in ("socio", "controladoria", "secretaria"):
        filtros.append(
            {"rotulo": "Escritório", "link": link(pessoa="escritorio"), "ativo": not dados["dono"]}
        )
        for p in dados["equipe"]:
            filtros.append(
                {
                    "rotulo": p["nome"].split()[0],
                    "link": link(pessoa=p["id"]),
                    "ativo": dados["dono"] == p["id"],
                }
            )
    return telas.get_template("agenda.html").render(
        agenda=dados,
        escritorio=escritorio,
        periodo=_periodo(dados["inicio"], dados["fim"]),
        filtros=filtros,
        link_hoje=link(inicio=None) if links is None else "#",
        link_semana_anterior=link(inicio=(ini - timedelta(days=7)).isoformat())
        if links is None
        else "#",
        link_semana_seguinte=link(inicio=(ini + timedelta(days=7)).isoformat())
        if links is None
        else "#",
        link_seguinte=_semana_de(dados["seguinte"], link) if links is None else "#",
        dia_curto=_dia_curto,
        base_acoes=base,
        estatico=estatico,
        demo=demo,
        pode_mover=ator.escopo == "total",
        abas=abas,
        aba="agenda",
    )


def zip_da_copia(arquivo: BinaryIO) -> StreamingResponse:
    """O pacote desce aos poucos e some do servidor (R-234)."""
    cabecalhos = {
        **SEM_CACHE,
        "Content-Disposition": f'attachment; filename="prumo-{hoje().isoformat()}.zip"',
        "Content-Length": str(os.fstat(arquivo.fileno()).st_size),
    }
    partes = iter(partial(arquivo.read, 256 * 1024), b"")
    return StreamingResponse(
        partes,
        media_type="application/zip",
        headers=cabecalhos,
        background=BackgroundTask(arquivo.close),
    )


def _semana_de(seguinte: dict[str, str] | None, link: Any) -> str:
    if not seguinte:
        return "#"
    d = date.fromisoformat(seguinte["data"])
    return link(inicio=(d - timedelta(days=d.weekday())).isoformat())


def _detalhe(n: dict[str, Any]) -> str:
    """O que a pessoa precisa saber da novidade sem abrir mais nada."""
    c = n["campos"]
    if n["trecho"]:
        return f"“{n['trecho']}”"
    if n["tipo"] == "compromisso":
        return f"{dizer_dia(c['quando'])}, às {c['quando'][11:16]}"
    if n["tipo"] == "ausencia":
        return f"De {dizer_dia(c['inicio'])} até {dizer_dia(c['fim'])}"
    data = c.get("data_fatal") or c.get("ate_quando")
    return dizer_dia(data) if data else ""


def renderizar_caixa(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    abas: dict[str, str],
    estatico: str = "/estatico",
    demo: bool = False,
    buscar: str | None = None,
    base_trabalho: str | None = None,
    foco: str = "",
) -> str:
    """A lista do dia, nos mesmos três blocos que a IA lê (R-439)."""
    with db.leitura(banco) as con:
        d = conexao.onde_estamos(banco, ator, foco=foco)
        fixadas = meu_painel.fixadas(con, ator)
        margem = revisao.dias(con, ator)
        passos = primeiros_dias.cartoes(con)
    manchete = dia.manchete(d["dia"])
    primeiros = dia.separar(d["dia"], passos)
    for n in d["novidades"]:
        n["detalhe"] = _detalhe(n)
    h = hoje()
    return telas.get_template("caixa.html").render(
        d=d,
        fixadas=fixadas,
        manchete=manchete,
        planejar=ator.papel in revisao.PAPEIS and ator.escopo == "total",
        margem=margem,
        dizer_margem=revisao.descricao,
        primeiros=primeiros,
        hoje=h.isoformat(),
        lista=lambda f: "lista.html" if demo else f"{base}/lista?{na_url(f)}",
        dia=f"{DIAS[h.weekday()]}, {h.day} {MESES[h.month - 1]}",
        dia_mes=lambda x: f"{x[8:10]}/{x[5:7]}",
        dia_semana=lambda x: DIAS[date.fromisoformat(x[:10]).weekday()][:3],
        dia_curto=_dia_curto,
        dizer_dia=dizer_dia,
        sem_codigo=sem_codigo,
        situacao_do_chamado=chamados.situacao,
        escritorio=escritorio,
        base_acoes=base,
        base_trabalho=base_trabalho or f"{base}/trabalho",
        base_arquivo="#" if demo else f"{base}/arquivo",
        buscar=buscar,
        base_fechar="fechar.html" if demo else f"{base}/fechar",
        noticias=noticias.dizer(d["noticias"]),
        relatorio_de=lambda f: "relatorio.html" if demo else f"{base}/relatorio?{na_url(f)}",
        base_noticias="noticias.html" if demo else f"{base}/noticias",
        base_comandos="comandos.html" if demo else f"{base}/comandos",
        abas=abas,
        aba="caixa",
        estatico=estatico,
        demo=demo,
        pode=ator.escopo == "total",
    )


def _trecho_publico(x: dict[str, Any]) -> dict[str, Any]:
    """Na primeira carga, só o contexto da expressão destacada. Íntegra no item."""
    texto = x["texto"]
    if len(texto) <= 480:
        return x
    inicio = max(0, min(texto.find(x["trecho"] or "") - 120, len(texto) - 480))
    return {
        **x,
        "texto": ("…" if inicio else "")
        + texto[inicio : inicio + 480]
        + ("…" if inicio + 480 < len(texto) else ""),
        "longo": True,
    }


def renderizar_mesa(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    vista: str = "",
    estatico: str = "/estatico",
    demo: dict[str, str] | None = None,
) -> str:
    """O painel do computador. `demo`: para onde vai cada lugar, quando não há servidor."""
    d = mesa.ver(banco, ator, vista)
    token, h = base.rsplit("/", 1)[-1], hoje()
    lugares = {
        "lista_do_dia": f"{base}/caixa?ver=lista",
        "agenda": base,
        "arrumar": f"/arrumar/{token}",
        "buscar": f"/diario/{token}",
    }

    def ir(lugar: str, **filtro: Any) -> str:
        nome, _, parte = lugar.partition(":")
        if demo is not None:
            return demo.get(lugar) or demo.get(nome, "#")
        if nome == "painel":
            return f"{base}/painel?ver={parte}"
        onde = lugares.get(nome) or f"{base}/{nome}"
        onde += f"?{na_url(filtro)}" if filtro else ""
        return f"{onde}#{parte}" if parte else onde

    itens = {}
    if demo is not None:  # sem servidor, o que abre ao lado vai junto da página
        for i in set(re.findall(r"'(?:id|abre)': '((?:prz|tar|comp|cli|caso)_\w+)'", str(d))):
            itens[i] = mesa.ao_lado(banco, ator, i)
    return telas.get_template("mesa.html").render(
        d=d,
        ir=ir,
        itens=itens,
        linhas_web=[_trecho_publico(x) for x in d["meio"].get("linhas", [])]
        if d["vista"] == "publicacoes" and demo is None
        else None,
        sem_codigo=sem_codigo,
        dia=f"{DIAS[h.weekday()]}, {h.day} de {relogio.MESES[h.month - 1]}",
        escritorio=escritorio,
        base_acoes=base,
        estatico=estatico,
        demo=demo is not None,
        pode=ator.escopo == "total",
    )


def sem_codigo(texto: str) -> str:
    """O código da nota é para a IA: na tela, só atrapalha a leitura."""
    return re.sub(r" ?\(?`\w+_\w{8}`\)?", "", texto)


def renderizar_comandos(
    ator: Ator,
    escritorio: str,
    base: str,
    abas: dict[str, str],
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    """O que copiar para a IA, por assunto, e como pedir melhor (R-533)."""
    return telas.get_template("comandos.html").render(
        grupos=comandos.pagina(ator.papel),
        dicas=comandos.DICAS,
        escritorio=escritorio,
        base_acoes=base,
        abas=abas,
        aba="mais",
        estatico=estatico,
        demo=demo,
    )


def renderizar_mais(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    abas: dict[str, str],
    estatico: str = "/estatico",
    demo: bool = False,
    base_trabalho: str | None = None,
    arrumar: str | None = None,
    rede: str | None = None,
    entrada: dict[str, Any] | None = None,
    endereco: str = "",
) -> str:
    """O que não é do dia: o escritório, os números, os caminhos e os ajustes (R-446)."""
    with db.leitura(banco) as con:
        acervo = etiquetas.acervo(con, ator)
        d = conexao.onde_estamos(banco, ator)
        p = meu_painel.ver(banco, ator)
    email, demo_ou = correio.situacao(banco, ator), lambda x: f"{x}.html" if demo else f"{base}/{x}"
    return telas.get_template("mais.html").render(
        d=d,
        p=p,
        acervo=acervo,
        casa=p["escritorio"],
        lista=lambda f: "lista.html" if demo else f"{base}/lista?{na_url(f)}",
        relatorio_de=lambda f: "relatorio.html" if demo else f"{base}/relatorio?{na_url(f)}",
        arrumar=arrumar,
        rede=rede,
        entrada=entrada,
        endereco=endereco,
        email=email,
        horas_do_resumo=sorted(
            {"07:00", "07:30", "08:00", "08:30", "09:00", email["resumo"] or "08:30"}
        ),
        escritorio=escritorio,
        base_acoes=base,
        base_trabalho=base_trabalho or f"{base}/trabalho",
        dia_curto=_dia_curto,
        base_comandos=demo_ou("comandos"),
        base_relatorio=demo_ou("relatorio"),
        base_noticias=demo_ou("noticias"),
        abas=abas,
        aba="mais",
        estatico=estatico,
        demo=demo,
        pode=ator.escopo == "total",
        importa=ator.escopo == "total" and ator.papel in importacao.PREPARAM,
    )


def _dia_curto(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}"


def renderizar_trabalho(
    ficha: dict[str, Any],
    ator: Ator,
    escritorio: str,
    base: str,
    base_arquivo: str,
    voltar: str | None = None,
    estatico: str = "/estatico",
    demo: bool = False,
    protocolo: dict[str, Any] | None = None,
) -> str:
    return telas.get_template("trabalho.html").render(
        t=ficha,
        organizar=ator.papel in revisao.PAPEIS,
        protocolo=protocolo or {},
        escritorio=escritorio,
        base_acoes=base,
        base_arquivo=base_arquivo,
        voltar=voltar,
        dia=dizer_dia,
        dia_curto=_dia_curto,
        pode=ator.escopo == "total",
        estatico=estatico,
        demo=demo,
    )


def renderizar_chegou(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    abas: dict[str, str],
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    return telas.get_template("chegou.html").render(
        d=chegou.painel(banco, ator),
        organizar=ator.papel in revisao.PAPEIS,
        escritorio=escritorio,
        base_acoes=base,
        abas=abas,
        aba="chegou",
        hoje=hoje().isoformat(),
        dia_curto=_dia_curto,
        sem_codigo=sem_codigo,
        pode=ator.escopo == "total",
        estatico=estatico,
        demo=demo,
    )


def renderizar_importacao(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    importacao_id: str | None = None,
    voltar: str | None = None,
    estatico: str = "/estatico",
    demo: bool = False,
    link: Callable[[str], str] | None = None,
) -> str:
    """Lista e envio de arquivos ou, com `importacao_id`, a conferência de um deles."""
    d = importacao.ver(banco, ator, importacao_id) if importacao_id else None
    itens = None if d else importacao.listar(banco, ator)
    with db.leitura(banco) as con:
        fontes = [] if d or ator.papel != "socio" else acompanhar.fontes(con)
    return telas.get_template("conferir_importacao.html" if d else "importar.html").render(
        d=d,
        itens=itens,
        fontes=fontes,
        socio=ator.papel == "socio",
        guia=primeiros_dias.GUIA,
        prontos=sum(x["pronto"] for x in itens or ()) if ator.papel == "socio" else 0,
        escritorio=escritorio,
        base_acoes=base,
        voltar=voltar,
        link=link or (lambda i: f"{base}/{i}"),
        plural=importacao.PLURAL,
        assuntos=importacao.colunas.ASSUNTOS,
        aceitos=",".join(planilha.EXTENSOES),
        dia_curto=_dia_curto,
        estatico=estatico,
        demo=demo,
    )


def renderizar_convite(
    ator: Ator,
    escritorio_nome: str,
    base: str,
    endereco: str,
    por: str = "",
    estatico: str = "/estatico",
    demo: bool = False,
    ve_tudo: bool = False,
    nova: bool = False,
) -> str:
    return telas.get_template("convite.html").render(
        nova=nova,
        nome=ator.nome if ator.papel == "agente" else ator.nome.split()[0],
        papel=escritorio.guia(ator.papel, ve_tudo),
        ia=ator.papel == "agente",
        nivel={"prepara": "só prepara", "leitura": "só leitura"}.get(ator.escopo, ""),
        por=por,
        escritorio=escritorio_nome,
        endereco=endereco,
        base_acoes=base,
        estatico=estatico,
        demo=demo,
    )


def renderizar_inicio(
    escritorio_nome: str, equipe: list[dict[str, str]], estatico: str = "/estatico"
) -> str:
    return telas.get_template("inicio.html").render(
        escritorio=escritorio_nome,
        equipe=[{**p, "guia": escritorio.guia(p["papel"])} for p in equipe],
        estatico=estatico,
    )


def renderizar_entrar(
    escritorio_nome: str,
    app: str,
    erro: str = "",
    estatico: str = "/estatico",
    conferir: str = "",
    criar: str = "",
) -> str:
    return telas.get_template("entrar.html").render(
        escritorio=escritorio_nome,
        app=app,
        erro=erro,
        estatico=estatico,
        conferir=conferir,
        criar=criar,
    )


def na_url(filtro: dict[str, Any], **mais: Any) -> str:
    """O filtro como endereço de página; situações vão separadas por vírgula."""
    partes = {k: ",".join(v) if isinstance(v, list) else v for k, v in filtro.items()}
    return urlencode({**partes, **mais})


def _filtro(q: dict[str, str]) -> dict[str, Any]:
    f: dict[str, Any] = {
        k: v for k, v in q.items() if k in (*consultas.CAMPOS, *consultas.DO_CASO) and v
    }
    f.setdefault("tipo", "prazo")
    if "," in f.get("situacao", ""):
        f["situacao"] = f["situacao"].split(",")
    return f


def _da_url(con: Any, ator: Ator, q: dict[str, str]) -> tuple[dict[str, Any], int]:
    pagina = q.get("pagina", "1")
    f = consultas.conferir(con, ator, _filtro(q))
    return f, int(pagina) if pagina.isdecimal() else 1


def _opcoes(atual: Any, opcoes: list[tuple[Any, str]], outra: str) -> list[dict[str, Any]]:
    """As opções de uma escolha, com a de agora marcada, mesmo quando não é uma das comuns."""
    if atual not in [v for v, _ in opcoes]:
        opcoes = [*opcoes, (atual, outra)]
    return [{"valor": v, "nome": n, "atual": v == atual} for v, n in opcoes]


MANTEM = ("quem", "cliente", "processo")


def renderizar_lista(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    q: dict[str, str],
    abas: dict[str, str],
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    with db.leitura(banco) as con:
        f, pagina = _da_url(con, ator, q)
        r = consultas.rodar(con, ator, f, pagina)
        dito = consultas.dizer(con, ator, f)
        ligados = [
            (k, consultas.dizer(con, ator, {"tipo": f["tipo"], k: f[k]}))
            for k in ("cliente", "processo", *consultas.DO_CASO)
            if k in f
        ]
        equipe = [p for p in pessoas.listar(con) if p["papel"] != "agente"]
        nomes = pessoas.nomes(con)
    tipo, lista = f["tipo"], consultas.LISTAS[f["tipo"]]
    url = lambda filtro, **m: "#" if demo else f"{base}/lista?{na_url(filtro, **m)}"  # noqa: E731
    colegas = [(p["id"], p["nome"]) for p in equipe if p["id"] != ator.pessoa_id]
    quem = _opcoes(
        consultas.EU if f.get("quem") == ator.pessoa_id else f.get("quem", consultas.TODOS),
        [(consultas.TODOS, "Todos"), (consultas.EU, "Só o que é seu"), *colegas],
        nomes.get(f.get("quem", ""), "Quem saiu da equipe"),
    )
    quando = situacao = parado = None
    dias = [(7, "7 dias"), (15, "15 dias"), (30, "30 dias")]
    if lista.data:
        vencidos = [] if tipo == "compromisso" else [(consultas.VENCIDOS, "Só os vencidos")]
        opcoes = [("", "Qualquer data"), *vencidos, (0, "Até hoje")]
        opcoes += [(n, f"Até {nome}") for n, nome in dias]
        quando = _opcoes(f.get("quando", ""), opcoes, f"Até {f.get('quando')} dias")
    else:
        opcoes = [("", "Tanto faz"), *((n, f"Há {nome} ou mais") for n, nome in dias)]
        parado = _opcoes(f.get("parado_ha", ""), opcoes, f"Há {f.get('parado_ha')} dias ou mais")
    if lista.situacao:
        atual = f.get("situacao", consultas.ABERTAS)
        atual = ",".join(atual) if isinstance(atual, list) else atual
        cada = [(s, consultas.rotulo(s).capitalize()) for s in consultas.situacoes(tipo)]
        opcoes = [(consultas.ABERTAS, "Em aberto"), *cada, (consultas.TODAS, "Todas")]
        varias = " ou ".join(map(consultas.rotulo, atual.split(",")))
        situacao = _opcoes(atual, opcoes, varias.capitalize())
    return telas.get_template("lista.html").render(
        r=r,
        organizar=ator.escopo == "total" and ator.papel in revisao.PAPEIS,
        por=lambda filtro: url({**f, **filtro}),
        ir=lambda tipo, **filtro: url({"tipo": tipo, **filtro}),
        ligados=[
            {"texto": ligado, "sem": url({c: v for c, v in f.items() if c != k})}
            for k, ligado in ligados
        ],
        nome=lista.nome,
        dito=dito,
        tipos=[
            # trocar de lista mantém a pessoa, o cliente e o processo: o resto muda de sentido
            {"nome": x.nome, "ativo": t == tipo}
            | {"link": url({"tipo": t} | {k: f[k] for k in MANTEM if k in f})}
            for t, x in consultas.LISTAS.items()
        ],
        filtro=f,
        planilha="#" if demo else f"{base}/lista.csv?{na_url(f)}",
        quem=quem,
        quando=quando,
        parado=parado,
        situacao=situacao,
        anterior=url(f, pagina=r["pagina"] - 1) if r["pagina"] > 1 else None,
        seguinte=url(f, pagina=r["pagina"] + 1) if r["pagina"] < r["paginas"] else None,
        base_acoes=base,
        base_trabalho="#" if demo else f"{base}/trabalho",
        abas=abas,
        aba="caixa",
        escritorio=escritorio,
        estatico=estatico,
        demo=demo,
        pode=ator.escopo == "total",
    )


def renderizar_relatorio(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    q: dict[str, str],
    abas: dict[str, str],
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    r = relatorios.montar(banco, ator, {k: v for k, v in q.items() if k in relatorios.CAMPOS})
    p = r["pedido"]
    clientes, equipe = relatorios.opcoes(banco, ator, p["tipo"])

    def url(caminho: str, filtro: dict[str, Any]) -> str:
        return "#" if demo else f"{base}/{caminho}?{na_url(filtro)}"

    # o boletim é de um dia, e os outros, de um mês: cada um abre no seu período
    def so(tipo: str) -> dict[str, Any]:
        muda = "boletim" in (tipo, p["tipo"]) and tipo != p["tipo"]
        fora = ("quem", "de", "ate") if muda else ("quem",)
        return {k: x for k, x in p.items() if k not in fora} | {"tipo": tipo}

    nomes = {
        "boletim": "Boletim",
        "carteira": "Casos",
        "equipe": "Equipe",
        "risco": "Risco",
    }
    return telas.get_template("relatorio.html").render(
        r=relatorios.enxuto(r),
        tipos=[
            {"nome": nomes.get(t, nome), "ativo": t == p["tipo"], "link": url("relatorio", f)}
            for t, nome in relatorios.disponiveis(ator).items()
            # o relatório da equipe não tem "de quem" herdado: abre com todos
            for f in [so(t)]
        ],
        planilha=url("relatorio.csv", p),
        clientes=clientes,
        equipe=equipe,
        dia=relatorios.br,
        reservado=boletim.dizer_reservado,
        base_acoes=base,
        abas=abas,
        aba="caixa",
        escritorio=escritorio,
        estatico=estatico,
        demo=demo,
    )


def renderizar_calendario(
    ator: Ator,
    escritorio: str,
    base: str,
    url: str,
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    return telas.get_template("calendario.html").render(
        nome=ator.nome,
        escritorio=escritorio,
        base_acoes=base,
        em=calendario.enderecos(url),
        estatico=estatico,
        demo=demo,
    )


def renderizar_equipe(
    banco: Path,
    ator: Ator,
    escritorio_nome: str,
    base: str,
    estatico: str = "/estatico",
    demo: bool = False,
    manda_email: bool = False,
) -> str:
    gente = convites.equipe(banco, ator)
    with db.leitura(banco) as con:
        com_email = correio.recebem(con)
        email_documentos = organizacao.email_documentos(con)
        sairam = saida.sairam(con, ator)
        pode_mudar_o_nome = organizacao.tem_nome_proprio(con)
    for p in gente:
        p["recebe_email"] = p["id"] in com_email
        p["usou"] = _dia_curto(p["uso"][:10]) if p["uso"] else ""
        p["por_email"] = bool(manda_email and p["email"] and not p["ia"] and not p["eu"])
        if x := p["convite"]:
            x["dizer"] = f"{'enviado' if x['email'] else 'feito'} " + dizer_passado(
                local(x["quando"])
            )
    fora = [p for p in gente if not p["apps"] and not p["ia"]]
    resumo = "Todos já conectaram a IA."
    if fora:
        quantos = "Falta 1 pessoa" if len(fora) == 1 else f"Faltam {len(fora)} pessoas"
        resumo = f"{quantos} conectar a IA. O convite é pessoal: um para cada um."
    return telas.get_template("equipe.html").render(
        equipe=sorted(gente, key=lambda p: bool(p["apps"])),
        a_convidar=sum(
            1 for p in fora if not p["eu"] and not p["convidada"] and p["papel"] != "agente"
        ),
        por_email=sum(1 for p in fora if p["por_email"] and not p["convidada"]),
        papeis={**escritorio.PAPEIS, "agente": ias.GUIA},
        funcoes=escritorio.PAPEIS,
        muda_nome=pode_mudar_o_nome,
        alcance=escritorio.alcance,
        email_documentos=email_documentos,
        executor=protocolos.equipe_ve(banco),
        link_agentes="agentes.html" if demo else f"{base}/agentes",
        link_saida="saida.html" if demo else "",
        sairam=sairam,
        dia_curto=_dia_curto,
        resumo=resumo,
        escritorio=escritorio_nome,
        base_acoes=base,
        estatico=estatico,
        demo=demo,
    )


def renderizar_diario(
    banco: Path,
    ator: Ator,
    cfg: Config,
    base: str,
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    diario.exigir_papel(ator)
    with db.leitura(banco) as con:
        faltam = captura.janelas(con)
        entrega = diario.ultima_entrega(con)
    dias = [j for j in faltam if j["tipo"] == "dia"]
    resumo = "Está tudo lido até hoje."
    if dias:
        resumo = f"Falta ler desde {_dia_curto(min(j['de'] for j in dias))}."
    elif any(j["tipo"] == "radar" for j in faltam):
        resumo = "As publicações estão em ordem. Falta procurar processos novos contra clientes."
    elif faltam:
        resumo = "O dia a dia está em ordem. Falta o histórico dos últimos anos."
    return telas.get_template("diario.html").render(
        janelas=faltam,
        resumo=resumo,
        entrega=entrega and f"{entrega['nome']}, {_dia_curto(local(entrega['quando'])[:10])}",
        cnj=cfg.djen_url.rstrip("/"),
        escritorio=cfg.escritorio,
        base_acoes=base,
        estatico=estatico,
        demo=demo,
    )


def renderizar_arrumar(
    banco: Path,
    ator: Ator,
    escritorio_nome: str,
    base: str,
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    d = arrumacao.ver(banco, ator)
    espera = [a for a in d["arrumacoes"] if a["situacao"] == "espera"]
    n = len(espera) + d["total_repetidos"]
    return telas.get_template("arrumar.html").render(
        d=d,
        espera=espera,
        feitas=[a for a in d["arrumacoes"] if a["situacao"] == "feita"],
        resumo={0: "Está tudo em ordem.", 1: "Uma coisa espera você."}.get(
            n, f"{n} coisas esperam você."
        ),
        socio=ator.papel == "socio",
        muda_listas=ator.papel in listas.QUEM_ACRESCENTA,
        dia_curto=_dia_curto,
        escritorio=escritorio_nome,
        base_acoes=base,
        estatico=estatico,
        demo=demo,
    )


def renderizar_noticias(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    abas: dict[str, str],
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    return telas.get_template("noticias.html").render(
        d=noticias.ver(banco, ator),
        escritorio=escritorio,
        base=base,
        abas=abas,
        aba="caixa",
        pode=pode_escrever(ator, "noticia"),
        estatico=estatico,
        demo=demo,
    )


def renderizar_fechar(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    abas: dict[str, str],
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    d = fechamento.ver(banco, ator)
    return telas.get_template("fechar.html").render(
        d=d,
        seguinte=dizer_dia(d["seguinte"]),
        escritorio=escritorio,
        base=base,
        base_trabalho="trabalho" if demo else f"{base}/trabalho",
        abas=abas,
        aba="caixa",
        pode=ator.escopo == "total",
        estatico=estatico,
        demo=demo,
    )


def renderizar_pendencias(
    banco: Path,
    ator: Ator,
    escritorio: str,
    base: str,
    abas: dict[str, str],
    casa: dict[str, Any],
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    return telas.get_template("pendencias.html").render(
        d=a_decidir.ver(banco, ator, **casa),
        escritorio=escritorio,
        base=base,
        abas=abas,
        aba="caixa",
        pode=ator.escopo == "total",
        estatico=estatico,
        demo=demo,
    )


def renderizar_cliente(
    pagina: dict[str, Any],
    escritorio: str,
    acao: str,
    expira_em: str,
    recebido: str = "",
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    return telas.get_template("cliente.html").render(
        d=pagina,
        escritorio=escritorio,
        acao=acao,
        expira=_dia_curto(expira_em),
        recebido=recebido,
        dia_curto=_dia_curto,
        estatico=estatico,
        demo=demo,
    )


def renderizar_envio(
    pagina: dict[str, Any],
    quem_pediu: str,
    escritorio: str,
    acao: str,
    expira_em: str,
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    expira = datetime.fromisoformat(expira_em)
    return telas.get_template("envio.html").render(
        escritorio=escritorio,
        **pagina,
        quem_pediu=quem_pediu,
        acao=acao,
        expira=f"{expira.day:02d}/{expira.month:02d}",
        estatico=estatico,
        demo=demo,
    )


def renderizar_envio_ok(escritorio: str, mensagem: str) -> str:
    return telas.get_template("envio_ok.html").render(
        escritorio=escritorio, mensagem=mensagem, estatico="/estatico"
    )


def renderizar_saida(
    banco: Path,
    ator: Ator,
    escritorio_nome: str,
    base: str,
    pessoa: str,
    estatico: str = "/estatico",
    demo: bool = False,
) -> str:
    """Quem deixou o escritório: o que está com a pessoa e quem recebe (R-318)."""
    d = saida.ver(banco, ator, pessoa)
    with db.leitura(banco) as con:
        gente = [
            p
            for p in pessoas.listar(con)
            if p["papel"] != "agente" and p["id"] != d["pessoa"]["id"]
        ]
    grupos: dict[str, list[dict[str, Any]]] = {}
    for x in d["itens"]:
        grupos.setdefault(x["grupo"][0].upper() + x["grupo"][1:], []).append(x)
    return telas.get_template("saida.html").render(
        pessoa=d["pessoa"],
        eu=d["pessoa"]["id"] == ator.pessoa_id,
        total=len(d["itens"]),
        grupos=grupos,
        gente=gente,
        dia_curto=lambda x: _dia_curto(x[:10]),
        papeis=escritorio.PAPEIS,
        escritorio=escritorio_nome,
        base_acoes=base,
        estatico=estatico,
        demo=demo,
    )


def erro_html(erro: ErroPrumo, titulo: str = "") -> HTMLResponse:
    if not titulo:
        titulo = "Link indisponível" if erro.status_http < 500 else "Fora do ar por um instante"
    html = telas.get_template("erro.html").render(
        titulo=titulo,
        mensagem=erro.mensagem,
        proximo_passo=erro.proximo_passo or "",
        estatico="/estatico",
    )
    return HTMLResponse(html, status_code=erro.status_http)


class RespostaDoDia(BaseModel):
    id: str
    resposta: Literal["feito", "amanha", "travou"]
    motivo: str = ""


class RespostaDaPendencia(BaseModel):
    id: str
    resposta: str = Field(max_length=2000)


class PedidoAoPrumo(BaseModel):
    tipo: Literal["erro", "ideia"]
    texto: str = Field(max_length=3000)


class Noticia(BaseModel):
    acao: Literal["aprovar", "devolver", "preparar", "mandei", "escrever"]
    id: str = ""
    cliente: str = ""
    texto: str = ""
    falta: str = ""
    motivo: str = ""


class Mover(BaseModel):
    id: str
    quando: str | None = None
    dono: str | None = None


class Resposta(BaseModel):
    id: str
    situacao: str
    resposta: str | None = None
    link: str = Field("", max_length=2000)


class Conclusao(BaseModel):
    id: str
    feito: bool = True


class Decisao(BaseModel):
    id: str
    confirmar: bool


class Conferencia(BaseModel):
    id: str
    certo: bool
    motivo: str = ""


class Chegada(BaseModel):
    resumo: str = Field(max_length=20_000)
    de: str = ""
    link: str = Field("", max_length=2000)


class Entrega(BaseModel):
    """O que a tela do trabalho manda. IA com internet e sem MCP usa o mesmo endereço."""

    link: str = Field("", max_length=2000)
    texto: str = Field("", max_length=400_000)
    comprovante: bool = False
    rascunho: bool = False
    recado: str = Field("", max_length=2000)
    protocolado_em: str | None = None


class DeOutroSistema(BaseModel):
    sistema: str = Field(max_length=300)


class ParaOutroSistema(DeOutroSistema):
    cliente: str = Field("", max_length=200)


class Fonte(BaseModel):
    ia: str


class AvisosPorEmail(BaseModel):
    email: str = Field("", max_length=200)
    quando: Literal["urgente", "tudo", "nunca"] = "urgente"
    resumo: str = Field("", max_length=10)


class Destino(BaseModel):
    id: str
    destino: str
    campos: dict[str, Any] = {}
    motivo: str = ""


class Vista(BaseModel):
    id: str
    data: str = ""  # a data que a tela mostrou: se mudou, não entra
    quem: str = ""  # o advogado escolhido ali, só para este prazo


class EmBloco(BaseModel):
    itens: list[Vista]
    destino: str


class Contagem(BaseModel):
    id: str
    campos: dict[str, Any]


class Email(BaseModel):
    email: str = Field(default="", max_length=200)


class Lista(BaseModel):
    texto: str = Field(max_length=200_000)


class Ajuste(BaseModel):
    mapa: dict[str, str] = {}
    ajustes: dict[str, Any] = {}


class Nivel(BaseModel):
    nivel: str = Field("", max_length=10)


class Conexao(BaseModel):
    codigo: str = Field(max_length=40)
    programa: str = Field("", max_length=200)


class Engano(BaseModel):
    id: str


class JanelaLida(BaseModel):
    oab: str = ""
    processo: str = ""
    nome: str = ""
    de: str
    ate: str
    itens: list[dict[str, Any]]
    total: int


class CadernoLido(BaseModel):
    tribunal: str
    dia: str
    itens: list[dict[str, Any]]
    publicado: bool = True


class NaoLeu(BaseModel):
    motivo: str = Field(max_length=2_000)


class Arrumacao(BaseModel):
    """O que a tela de arrumar manda; cada ação usa a sua parte."""

    id: str = ""
    pares: list[list[str]] = []
    lista: str = ""
    termo: str = ""


class Liberacao(BaseModel):
    id: str
    sim: bool


class Pessoa(BaseModel):
    id: str


class QuemEntra(BaseModel):
    nome: str = Field(max_length=120)
    papel: str = Field(max_length=20)


class Funcao(BaseModel):
    id: str
    papel: str = Field(max_length=20)


class Nome(BaseModel):
    nome: str = Field(max_length=80)


class Saida(BaseModel):
    id: str
    para: str = ""
    so_passar: bool = False


class Talvez(BaseModel):
    id: str = ""


class PlanoPessoal(BaseModel):
    etapas: list[str] = Field(min_length=1, max_length=2)
    confirmar: str | None = None


class Protocolo(BaseModel):
    anexos: list[str] = []
    confirmar: bool = False
    desistir: bool = False


class Executor(BaseModel):
    nome: str = ""
    desligar: bool = False


class MudancaDoPainel(BaseModel):
    mudar: dict[str, Any]


class Visto(BaseModel):
    ate: int


class Reorganizar(BaseModel):
    data: str
    ordem: list[str]


# o link que é só da pessoa: caixa, o que chegou, a agenda dela e, para sócio, a importação
# só diz por qual endereço este aparelho entra; quem dá o acesso é o link que ele guarda (R-282)
ENTRADA = "prumo_entrada"
PESSOAL = ("caixa", "chegou", "pendencias", "importacao", "painel")
DA_AGENDA = ("agenda", *PESSOAL)
DO_DIARIO = ("diario", *PESSOAL)
SEM_CACHE = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex"}
# telas que dão acesso não abrem dentro de outro site
DE_ACESSO = {**SEM_CACHE, "Content-Security-Policy": "frame-ancestors 'none'"}


async def _corpo(request: Request, demais: str) -> bytes:
    """Lê o corpo sem deixar passar do limite de um arquivo."""
    partes, tamanho = [], 0
    async for parte in request.stream():
        tamanho += len(parte)
        if tamanho > planilha.MAX_ARQUIVO:
            raise Invalido(demais, "Divida em partes.")
        partes.append(parte)
    return b"".join(partes)


async def _lido[M: BaseModel](request: Request, modelo: type[M]) -> M:
    corpo = await _corpo(request, "São publicações demais de uma vez.")
    try:
        return modelo.model_validate_json(corpo)
    except ValueError:
        raise Invalido("Não entendi o que chegou.", "Baixe o programa de novo.") from None


def _abas(token: str, ator: Ator) -> dict[str, Any]:
    return {
        "caixa": f"/v/{token}/caixa",
        "chegou": f"/v/{token}/chegou",
        "pendencias": f"/v/{token}/pendencias",
        "agenda": f"/v/{token}",
        "mais": f"/v/{token}/mais",
        "so_mostra": ator.escopo != "total",  # veio de uma IA que não decide (R-271)
    }


def pagina_prazos(
    banco: Path, ator: Ator, base: str, escritorio: str, request: Request
) -> HTMLResponse:
    q = request.query_params
    dados = central_prazos.opcoes(
        banco, ator, *(q.get(k, "") for k in ("origem", "caso", "processo", "cliente"))
    )
    html = telas.get_template("prazos.html").render(
        **dados, base=base, escritorio=escritorio, estatico="/estatico"
    )
    return HTMLResponse(html, headers=SEM_CACHE)


def rotas_web(cfg: Config) -> APIRouter:
    r = APIRouter(include_in_schema=False)

    def banco(request: Request) -> Path:
        return request.app.state.banco

    @r.get("/", response_class=HTMLResponse)
    def inicio(request: Request) -> Response:
        if so_le_texto(request):
            return PlainTextResponse(request.app.state.guia_da_ia(), headers={"Vary": "Accept"})
        if token := request.cookies.get(ENTRADA):
            try:
                views.abrir(banco(request), token, "caixa")
                return RedirectResponse(f"/v/{token}/caixa", 303, headers=SEM_CACHE)
            except ErroPrumo:  # venceu ou foi cancelado: a página comum diz como entrar
                r = HTMLResponse(renderizar_inicio(cfg.escritorio, []), headers=SEM_CACHE)
                r.delete_cookie(ENTRADA)
                return r
        gente = vitrine.equipe() if cfg.demo else []
        return HTMLResponse(renderizar_inicio(cfg.escritorio, gente), headers=SEM_CACHE)

    @r.get("/v/{token}", response_class=HTMLResponse)
    def ver_agenda(
        request: Request, token: str, pessoa: str | None = None, inicio: str | None = None
    ) -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, *DA_AGENDA)
            html = renderizar_agenda(
                banco(request),
                ator,
                cfg.escritorio,
                base=f"/v/{token}",
                pessoa=pessoa or params.get("pessoa"),
                inicio=inicio,
                abas=_abas(token, ator) if params["_modelo"] in PESSOAL else None,
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/estacao")
    def indice(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return JSONResponse(estacao.ler(banco(request), ator), headers=SEM_CACHE)

    @r.get("/v/{token}/estacao/{nota}/leitores")
    def leitores(request: Request, token: str, nota: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return JSONResponse(estacao.leitores(banco(request), ator, nota), headers=SEM_CACHE)

    @r.post("/v/{token}/estacao")
    def agir(request: Request, token: str, corpo: estacao.Acao) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return estacao.agir(banco(request), ator, corpo)

    @r.get("/v/{token}/prazos")
    def prazos(request: Request, token: str) -> HTMLResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return pagina_prazos(banco(request), ator, f"/v/{token}", cfg.escritorio, request)

    @r.post("/v/{token}/prazos")
    def organizar(request: Request, token: str, corpo: central_prazos.Pedido) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return central_prazos.executar(banco(request), ator, corpo)

    @r.get("/v/{token}/painel", response_class=HTMLResponse)
    def ver_mesa(request: Request, token: str, ver: str = "") -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_mesa(banco(request), ator, cfg.escritorio, f"/v/{token}", ver)
            views.anotar_abertura(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/item/{nota_id}")
    def ver_item(request: Request, token: str, nota_id: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return JSONResponse(mesa.ao_lado(banco(request), ator, nota_id), headers=SEM_CACHE)

    @r.get("/v/{token}/caixa", response_class=HTMLResponse)
    def ver_caixa(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_caixa(
                banco(request),
                ator,
                cfg.escritorio,
                f"/v/{token}",
                _abas(token, ator),
                buscar=f"/diario/{token}",
                foco=request.query_params.get("conferir", ""),
            )
            views.anotar_abertura(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/mais", response_class=HTMLResponse)
    def ver_mais(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_mais(
                banco(request),
                ator,
                cfg.escritorio,
                f"/v/{token}",
                _abas(token, ator),
                arrumar=f"/arrumar/{token}",
                rede=f"/v/{token}/rede" if cfg.mestre else None,
                entrada=views.entrada(banco(request), token, ator),
                endereco=cfg.url_publica.rstrip("/").split("://")[-1],
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/comandos", response_class=HTMLResponse)
    def ver_comandos(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
        except ErroPrumo as erro:
            return erro_html(erro)
        html = renderizar_comandos(ator, cfg.escritorio, f"/v/{token}", _abas(token, ator))
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/lista", response_class=HTMLResponse)
    def ver_lista(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_lista(
                banco(request),
                ator,
                cfg.escritorio,
                f"/v/{token}",
                dict(request.query_params),
                _abas(token, ator),
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    def planilha_csv(dados: bytes, nome: str) -> Response:
        onde = f'attachment; filename="{nome}"'
        cabecalhos = {**SEM_CACHE, "Content-Disposition": onde}
        return Response(dados, media_type="text/csv; charset=utf-8", headers=cabecalhos)

    @r.get("/v/{token}/lista.csv")
    def baixar_lista(request: Request, token: str) -> Response:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            f = _filtro(dict(request.query_params))
            dados = relatorios.planilha_da_lista(banco(request), ator, f)
        except ErroPrumo as erro:
            return erro_html(erro)
        return planilha_csv(dados, f"{f['tipo']}.csv")

    @r.get("/v/{token}/relatorio", response_class=HTMLResponse)
    def ver_relatorio(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_relatorio(
                banco(request),
                ator,
                cfg.escritorio,
                f"/v/{token}",
                dict(request.query_params),
                _abas(token, ator),
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.get("/v/{token}/relatorio.csv")
    def baixar_relatorio(request: Request, token: str) -> Response:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            q = {k: v for k, v in request.query_params.items() if k in relatorios.CAMPOS}
            r = relatorios.montar(banco(request), ator, q)
        except ErroPrumo as erro:
            return erro_html(erro)
        return planilha_csv(relatorios.planilha(r), relatorios.nome_do_arquivo(r))

    @r.post("/v/{token}/painel")
    def mudar_painel(request: Request, token: str, corpo: MudancaDoPainel) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return meu_painel.mudar(banco(request), ator, corpo.mudar)

    @r.post("/v/{token}/cancelar")
    def cancelar_link(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return views.cancelar(banco(request), ator)

    @r.post("/v/{token}/manter")
    def manter_aberto(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        novo = views.manter(banco(request), token, ator)
        r = JSONResponse({"ir": novo["caminho"], "mensagem": "Pronto: este aparelho entra direto."})
        r.set_cookie(
            ENTRADA,
            novo["caminho"].split("/")[2],
            max_age=int(views.FIXA_AO_TODO.total_seconds()),
            httponly=True,
            secure=cfg.url_publica.startswith("https://"),
            samesite="lax",
        )
        return r

    @r.post("/v/{token}/sair")
    def sair_do_aparelho(request: Request, token: str) -> JSONResponse:
        views.abrir(banco(request), token, *PESSOAL)
        views.sair(banco(request), token)
        r = JSONResponse({"mensagem": "Este aparelho não entra mais direto."})
        r.delete_cookie(ENTRADA)
        return r

    # ---- a agenda no calendário do celular (R-145)

    @r.post("/v/{token}/calendario")
    def assinar_calendario(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return {"ir": calendario.criar(banco(request), ator)["caminho"]}

    @r.get("/calendario/{token}", response_class=HTMLResponse)
    def ver_calendario(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, "calendario")
        except ErroPrumo as erro:
            return erro_html(erro)
        base = f"/calendario/{token}"
        html = renderizar_calendario(ator, cfg.escritorio, base, cfg.url_publica.rstrip("/") + base)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.get("/calendario/{token}/agenda.ics")
    def feed_do_calendario(request: Request, token: str) -> Response:
        ator, _ = views.abrir(banco(request), token, "calendario")
        return Response(
            calendario.feed(banco(request), ator),
            media_type="text/calendar; charset=utf-8",
            headers=SEM_CACHE,
        )

    @r.post("/calendario/{token}/trocar")
    def trocar_calendario(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "calendario")
        return {"ir": calendario.trocar(banco(request), ator)["caminho"]}

    @r.post("/v/{token}/responder")
    def responder(request: Request, token: str, corpo: Resposta) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return pedidos.responder(
            banco(request), ator, corpo.id, corpo.situacao, corpo.resposta, corpo.link
        )

    @r.post("/v/{token}/tarefa")
    def tarefa(request: Request, token: str, corpo: Conclusao) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return conexao.concluir_tarefa(banco(request), ator, corpo.id, corpo.feito)

    @r.post("/v/{token}/passagem")
    def passagem(request: Request, token: str, corpo: Decisao) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        acao = "confirmar" if corpo.confirmar else "cancelar"
        return conexao.passar(banco(request), ator, **{acao: corpo.id})

    @r.post("/v/{token}/visto")
    def visto(request: Request, token: str, corpo: Visto) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return conexao.marcar_visto(banco(request), ator, corpo.ate)

    @r.post("/v/{token}/mover")
    def mover(request: Request, token: str, corpo: Mover) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *DA_AGENDA)
        return agenda.mover(banco(request), ator, corpo.id, quando=corpo.quando, dono=corpo.dono)

    @r.post("/v/{token}/reorganizar")
    def reorganizar(request: Request, token: str, corpo: Reorganizar) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *DA_AGENDA)
        return agenda.reorganizar(banco(request), ator, corpo.data, corpo.ordem)

    @r.get("/v/{token}/chegou", response_class=HTMLResponse)
    def ver_chegou(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_chegou(
                banco(request), ator, cfg.escritorio, f"/v/{token}", _abas(token, ator)
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/chegou")
    def guardar_que_chegou(request: Request, token: str, corpo: Chegada) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return chegou.guardar(banco(request), ator, corpo.resumo, corpo.de, corpo.link)

    @r.post("/v/{token}/triar")
    def triar(request: Request, token: str, corpo: Destino) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return chegou.triar(
            banco(request), ator, corpo.id, corpo.destino, corpo.campos, corpo.motivo
        )

    @r.post("/v/{token}/validar")
    def validar(request: Request, token: str, corpo: EmBloco) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        vistas = {x.id: x.data for x in corpo.itens if x.data}
        ids = [x.id for x in corpo.itens]
        quem = {x.id: x.quem for x in corpo.itens if x.quem}
        return chegou.validar(banco(request), ator, ids, corpo.destino, "", vistas, quem=quem)

    @r.post("/v/{token}/contar")
    def contar(request: Request, token: str, corpo: Contagem) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return chegou.contar(banco(request), ator, corpo.id, corpo.campos)

    # ---- importação de outro sistema (quem pode o quê, o serviço confere)

    @r.get("/v/{token}/importar", response_class=HTMLResponse)
    @r.get("/v/{token}/importar/{importacao_id}", response_class=HTMLResponse)
    def ver_importacao(
        request: Request, token: str, importacao_id: str | None = None
    ) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            v = f"/v/{token}"
            html = renderizar_importacao(
                banco(request),
                ator,
                cfg.escritorio,
                f"{v}/importar",
                importacao_id,
                voltar=f"{v}/importar" if importacao_id else f"{v}/caixa",
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/importar")
    async def trazer_arquivo(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        form = await request.form(max_files=2, max_part_size=planilha.MAX_ARQUIVO)
        f = form.get("arquivo")
        if not isinstance(f, UploadFile) or not f.filename:
            raise Invalido("Nenhum arquivo enviado.", "Escolha a planilha.")
        d = await anyio.to_thread.run_sync(
            partial(
                importacao.trazer,
                banco(request),
                ator,
                str(form.get("sistema") or ""),
                planilha.Planilha(f.filename, f.file),
                str(form.get("assunto") or "") or None,
            )
        )
        return {"id": d["id"], "ir": f"/v/{token}/importar/{d['id']}", "mensagem": "Li o arquivo."}

    @r.post("/v/{token}/importar/pedido")
    def pedir_a_uma_ia(request: Request, token: str, corpo: DeOutroSistema) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        d = agentes.trazer_de(banco(request), ator, corpo.sistema, cfg.escritorio, cfg.url_publica)
        return JSONResponse({"recado": d["recado"]}, headers=SEM_CACHE)

    @r.post("/v/{token}/importar/levar")
    def pedir_para_levar(request: Request, token: str, corpo: ParaOutroSistema) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        d = agentes.levar_para(
            banco(request), ator, corpo.sistema, corpo.cliente, cfg.escritorio, cfg.url_publica
        )
        return JSONResponse({"recado": d["recado"], "cliente": d["cliente"]}, headers=SEM_CACHE)

    @r.post("/v/{token}/importar/copia")
    def pedir_a_copia(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        d = agentes.copiar_para(banco(request), ator, cfg.escritorio, cfg.url_publica)
        return JSONResponse({"recado": d["recado"]}, headers=SEM_CACHE)

    @r.post("/v/{token}/importar/parar")
    def parar_de_acompanhar(request: Request, token: str, corpo: Fonte) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return agentes.parar_de_acompanhar(banco(request), ator, corpo.ia)

    @r.post("/v/{token}/importar/reabrir")
    def reabrir(request: Request, token: str, corpo: Fonte) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return agentes.reabrir(banco(request), ator, corpo.ia)

    @r.post("/v/{token}/importar/gravar-prontos")
    def gravar_prontos(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return importacao.gravar_prontos(banco(request), ator)

    @r.post("/v/{token}/importar/lista")
    def colar_lista(request: Request, token: str, corpo: Lista) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        d = importacao.colar(banco(request), ator, corpo.texto)
        return {"id": d["id"], "ir": f"/v/{token}/importar/{d['id']}", "mensagem": "Li a lista."}

    @r.post("/v/{token}/importar/{importacao_id}/ajustar")
    def ajustar_importacao(
        request: Request, token: str, importacao_id: str, corpo: Ajuste
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        importacao.ajustar(banco(request), ator, importacao_id, corpo.mapa, corpo.ajustes)
        return {"mensagem": "Conferi de novo com as suas escolhas."}

    @r.post("/v/{token}/importar/{importacao_id}/{acao}")
    def concluir_importacao(
        request: Request,
        token: str,
        importacao_id: str,
        acao: Literal["gravar", "desfazer", "descartar"],
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        r = getattr(importacao, acao)(banco(request), ator, importacao_id)
        return {"mensagem": r["mensagem"]}

    @r.post("/v/{token}/conferir")
    def conferir(request: Request, token: str, corpo: Conferencia) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return trabalho.conferir(banco(request), ator, corpo.id, corpo.certo, corpo.motivo)

    @r.get("/v/{token}/noticias", response_class=HTMLResponse)
    def ver_noticias(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_noticias(
                banco(request), ator, cfg.escritorio, f"/v/{token}", _abas(token, ator)
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/noticia")
    def noticia(request: Request, token: str, corpo: Noticia) -> dict[str, Any]:
        b = banco(request)
        ator, _ = views.abrir(b, token, *PESSOAL)
        if corpo.acao == "aprovar":
            return noticias.aprovar(b, ator, corpo.id, corpo.texto, corpo.falta, cfg.url_publica)
        if corpo.acao == "devolver":
            return trabalho.conferir(b, ator, corpo.id, False, corpo.motivo)
        if corpo.acao == "preparar":
            return noticias.recado(b, ator, corpo.id, cfg.url_publica)
        if corpo.acao == "mandei":
            return noticias.mandei(b, ator, corpo.id)
        campos = {"cliente": corpo.cliente, "texto": corpo.texto.strip()}
        return caderno.registrar(b, ator, "noticia", campos)

    @r.get("/v/{token}/fechar", response_class=HTMLResponse)
    def ver_fechar(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_fechar(
                banco(request), ator, cfg.escritorio, f"/v/{token}", _abas(token, ator)
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/fechar")
    def fechar(request: Request, token: str, corpo: RespostaDoDia) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return fechamento.responder(banco(request), ator, corpo.id, corpo.resposta, corpo.motivo)

    casa = {"repo": cfg.chamados_repo, "escritorio": cfg.escritorio, "destino": cfg.mestre}

    @r.get("/v/{token}/pendencias", response_class=HTMLResponse)
    def ver_pendencias(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            html = renderizar_pendencias(
                banco(request), ator, cfg.escritorio, f"/v/{token}", _abas(token, ator), casa
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/v/{token}/pendencias")
    def responder_pendencia(
        request: Request, token: str, corpo: RespostaDaPendencia
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        r = a_decidir.responder(
            banco(request),
            ator,
            corpo.id,
            corpo.resposta,
            por_onde=token,
            token=cfg.chamados_token,
            **casa,
        )
        if "pedido" not in r:
            return r
        pedido = r["pedido"]
        if not pedido["enviado"] and not pedido["url"]:
            raise Conflito(f"Não saiu: {pedido['erro']}.", "Ficou guardado. Tente daqui a pouco.")
        falta = {} if pedido["enviado"] else {"link": pedido["url"]}
        return {"mensagem": "Enviado. A resposta aparece aqui.", **falta}

    @r.post("/v/{token}/pedir")
    def pedir_ao_prumo(request: Request, token: str, corpo: PedidoAoPrumo) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return chamados.pedir(banco(request), ator, {"tipo": corpo.tipo}, corpo.texto, **casa)

    # ---- avisos por e-mail: liga na lista e confirma pelo link que chegou

    @r.post("/v/{token}/avisos")
    def ligar_avisos(request: Request, token: str, corpo: AvisosPorEmail) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return correio.configurar(
            banco(request), ator, cfg, corpo.email, corpo.quando, corpo.resumo
        )

    def pagina_de_confirmar(d: dict[str, Any]) -> HTMLResponse:
        html = telas.get_template("confirmar_email.html").render(
            d=d, escritorio=cfg.escritorio, estatico="/estatico"
        )
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.get("/avisos/{codigo}", response_class=HTMLResponse)
    def ver_confirmacao(request: Request, codigo: str) -> HTMLResponse:
        try:
            return pagina_de_confirmar(correio.ver_codigo(banco(request), codigo))
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.post("/avisos/{codigo}", response_class=HTMLResponse)
    def confirmar_email(request: Request, codigo: str) -> HTMLResponse:
        try:
            return pagina_de_confirmar(correio.confirmar(banco(request), codigo))
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.get("/cliente/{token}", response_class=HTMLResponse)
    def ver_cliente(request: Request, token: str, recebido: str = "") -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, "cliente")
            pagina = noticias.pagina(banco(request), ator, params["cliente"])
            expira = views.expira_em(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        aviso = "Recebido. O escritório foi avisado." if recebido == "1" else ""
        html = renderizar_cliente(pagina, cfg.escritorio, f"/cliente/{token}", expira, aviso)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/cliente/{token}")
    def do_cliente(
        request: Request,
        token: str,
        recado: Annotated[str, Form()] = "",
        mandou: Annotated[str, Form()] = "",
        link: Annotated[str, Form()] = "",
    ) -> Response:
        try:
            ator, params = views.abrir(banco(request), token, "cliente")
            noticias.recado_do_cliente(
                banco(request), ator, params["cliente"], recado, bool(mandou), link
            )
            views.contar_uso(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        # recarregar a página depois de enviar não manda de novo
        return RedirectResponse(f"/cliente/{token}?recebido=1", status_code=303)

    # ---- levar a outra IA (R-423): o recado para copiar

    @r.post("/v/{token}/fora")
    def levar_o_que_e_meu(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return fora.levar(banco(request), ator, "", cfg.url_publica)

    @r.post("/v/{token}/trabalho/{nota_id}/planejar")
    def planejar_pela_caixa(
        request: Request, token: str, nota_id: str, corpo: PlanoPessoal
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return plano_prazo.pessoal(banco(request), ator, nota_id, corpo.etapas, corpo.confirmar)

    @r.post("/v/{token}/trabalho/{nota_id}/fora")
    def levar_da_caixa(request: Request, token: str, nota_id: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return fora.levar(banco(request), ator, nota_id, cfg.url_publica)

    @r.post("/trabalho/{token}/fora")
    def levar_do_link(request: Request, token: str) -> dict[str, Any]:
        ator, p = views.abrir(banco(request), token, "trabalho")
        return fora.levar(banco(request), ator, p["trabalho"], cfg.url_publica)

    # ---- um trabalho: pela caixa (qualquer um que a pessoa veja) ou por link próprio (só ele)

    def pagina(request: Request, ator: Ator, nota_id: str, base: str, arquivos: str, voltar=None):
        ficha = trabalho.ficha(banco(request), ator, nota_id)
        porta = protocolos.para_tela(banco(request), ator, nota_id)
        html = renderizar_trabalho(
            ficha, ator, cfg.escritorio, base, arquivos, voltar, protocolo=porta
        )
        return HTMLResponse(html, headers=SEM_CACHE)

    def baixar(request: Request, ator: Ator, doc_id: str) -> Response:
        conteudo, nome = trabalho.word(banco(request), ator, doc_id, cfg.modelo_peca)
        return Response(
            conteudo.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                **SEM_CACHE,
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(nome)}",
            },
        )

    def receber_entrega(
        request: Request, ator: Ator, nota_id: str, corpo: Entrega
    ) -> dict[str, Any]:
        if corpo.link.strip() and corpo.rascunho:
            trabalho.pegar(banco(request), ator, nota_id, corpo.link.strip())
            return {"mensagem": "Anotado. A equipe já vê onde a minuta está."}
        return trabalho.entregar(
            banco(request),
            ator,
            nota_id,
            comprovante=corpo.comprovante,
            link=corpo.link,
            texto=corpo.texto,
            recado=corpo.recado,
            protocolado_em=corpo.protocolado_em or None,
            modelo_peca=cfg.modelo_peca,
        )

    def engano(request: Request, ator: Ator, nota_id: str, doc_id: str) -> dict[str, Any]:
        ficha = trabalho.ficha(banco(request), ator, nota_id)
        if doc_id not in {e["id"] for e in ficha["entregas"] if e["papel"] == "comprovante"}:
            raise NaoEncontrado("Este comprovante não é deste trabalho.")
        return trabalho.conferir(banco(request), ator, doc_id, False, "Enviado por engano.")

    def protocolar(request: Request, ator: Ator, nota_id: str, corpo: Protocolo) -> dict[str, Any]:
        if corpo.desistir:
            return protocolos.resolver(banco(request), ator, nota_id)
        return protocolos.pedir(banco(request), ator, nota_id, corpo.anexos, corpo.confirmar)

    @r.post("/v/{token}/trabalho/{nota_id}/protocolar")
    def protocolar_da_caixa(
        request: Request, token: str, nota_id: str, corpo: Protocolo
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return protocolar(request, ator, nota_id, corpo)

    @r.post("/trabalho/{token}/protocolar")
    def protocolar_do_link(request: Request, token: str, corpo: Protocolo) -> dict[str, Any]:
        ator, p = views.abrir(banco(request), token, "trabalho")
        return protocolar(request, ator, p["trabalho"], corpo)

    @r.get("/v/{token}/trabalho/{nota_id}", response_class=HTMLResponse)
    def ver_trabalho_da_caixa(request: Request, token: str, nota_id: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            v = f"/v/{token}"
            return pagina(
                request, ator, nota_id, f"{v}/trabalho/{nota_id}", f"{v}/arquivo", f"{v}/caixa"
            )
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.post("/v/{token}/trabalho/{nota_id}")
    def entregar_pela_caixa(
        request: Request, token: str, nota_id: str, corpo: Entrega
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return receber_entrega(request, ator, nota_id, corpo)

    @r.post("/v/{token}/trabalho/{nota_id}/engano")
    def engano_da_caixa(
        request: Request, token: str, nota_id: str, corpo: Engano
    ) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *PESSOAL)
        return engano(request, ator, nota_id, corpo.id)

    @r.get("/v/{token}/arquivo/{doc_id}")
    def baixar_da_caixa(request: Request, token: str, doc_id: str) -> Response:
        try:
            ator, _ = views.abrir(banco(request), token, *PESSOAL)
            return baixar(request, ator, doc_id)
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.get("/trabalho/{token}", response_class=HTMLResponse)
    def ver_trabalho(request: Request, token: str) -> HTMLResponse:
        try:
            ator, p = views.abrir(banco(request), token, "trabalho")
            t = f"/trabalho/{token}"
            return pagina(request, ator, p["trabalho"], t, f"{t}/arquivo")
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.post("/trabalho/{token}")
    def entregar(request: Request, token: str, corpo: Entrega) -> dict[str, Any]:
        ator, p = views.abrir(banco(request), token, "trabalho")
        resultado = receber_entrega(request, ator, p["trabalho"], corpo)
        views.contar_uso(banco(request), token)
        return resultado

    @r.post("/trabalho/{token}/engano")
    def engano_do_link(request: Request, token: str, corpo: Engano) -> dict[str, Any]:
        ator, p = views.abrir(banco(request), token, "trabalho")
        return engano(request, ator, p["trabalho"], corpo.id)

    @r.get("/trabalho/{token}/arquivo/{doc_id}")
    def baixar_do_trabalho(request: Request, token: str, doc_id: str) -> Response:
        try:
            ator, p = views.abrir(banco(request), token, "trabalho")
            ficha = trabalho.ficha(banco(request), ator, p["trabalho"])
            if doc_id not in {x["id"] for x in [*ficha["entregas"], *ficha["arquivos"]]}:
                raise NaoEncontrado("Este arquivo não faz parte deste trabalho.")
            return baixar(request, ator, doc_id)
        except ErroPrumo as erro:
            return erro_html(erro)

    @r.get("/arquivo/{token}")
    def baixar_por_link(request: Request, token: str) -> Response:
        try:
            ator, p = views.abrir(banco(request), token, "arquivo")
            resposta = baixar(request, ator, p["documento"])
            views.contar_uso(banco(request), token)
            return resposta
        except ErroPrumo as erro:
            return JSONResponse(erro.como_dict(), status_code=erro.status_http)

    @r.get("/enviar/{token}", response_class=HTMLResponse)
    def ver_envio(request: Request, token: str) -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, "envio_documentos")
            pagina = documentos.pagina(banco(request), ator, params)
            expira = views.expira_em(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        html = renderizar_envio(pagina, ator.nome, cfg.escritorio, f"/enviar/{token}", expira)
        return HTMLResponse(html, headers=SEM_CACHE)

    @r.post("/enviar/{token}", response_class=HTMLResponse)
    def enviar(
        request: Request,
        token: str,
        nome: Annotated[str, Form()] = "",
        o_que: Annotated[str, Form()] = "",
        link: Annotated[str, Form()] = "",
        veio: Annotated[list[str] | None, Form()] = None,
    ) -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, "envio_documentos")
            resultado = documentos.receber(banco(request), ator, params, nome, o_que, link, veio)
            views.contar_uso(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        html = renderizar_envio_ok(cfg.escritorio, resultado["mensagem"])
        return HTMLResponse(html, headers=SEM_CACHE)

    # ---- primeiro acesso: convite, login da IA e equipe

    @r.get("/convite/{token}", response_class=HTMLResponse)
    def ver_convite(request: Request, token: str, nova: bool = False) -> HTMLResponse:
        try:
            ator, params = views.abrir(banco(request), token, "convite")
        except ErroPrumo as erro:
            return erro_html(erro)
        with db.leitura(banco(request)) as con:
            ve_tudo = pessoas.ve_tudo(con, ator.pessoa_id)
        html = renderizar_convite(
            ator,
            cfg.escritorio,
            f"/convite/{token}",
            f"{cfg.url_publica.rstrip('/')}/mcp",
            params.get("por", ""),
            ve_tudo=ve_tudo,
            nova=nova,
        )
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.get("/volta/{token}", response_class=HTMLResponse)
    def ver_volta(request: Request, token: str) -> HTMLResponse:
        """Do e-mail antigo. Abrir não faz nada: o leitor de e-mail abre sozinho (R-391)."""
        try:
            d = convites.ver_volta(banco(request), token)
        except ErroPrumo as erro:
            return erro_html(erro)
        html = telas.get_template("volta.html").render(
            **d, escritorio=cfg.escritorio, estatico="/estatico"
        )
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/volta/{token}")
    def nao_fui_eu(request: Request, token: str) -> Response:
        try:
            d = convites.voltar(banco(request), token, cfg.escritorio, cfg.url_publica)
        except ErroPrumo as erro:
            return erro_html(erro)
        return RedirectResponse(d["url"], status_code=303, headers=DE_ACESSO)

    # só o toque no botão cria o código: a prévia do WhatsApp abre o link sozinha
    @r.post("/convite/{token}/codigo")
    def codigo_do_convite(request: Request, token: str, corpo: Nivel | None = None) -> JSONResponse:
        codigo = convites.novo_codigo(banco(request), token, corpo.nivel if corpo else "")
        recado = convites.recado_para_ia(cfg.url_publica, codigo)
        return JSONResponse({"codigo": codigo, "recado": recado}, headers=SEM_CACHE)

    @r.post("/conectar")
    def conectar_sozinha(request: Request, corpo: Conexao) -> JSONResponse:
        """A IA da pessoa troca o código do convite por um token (R-121)."""
        novo = convites.trocar_codigo(banco(request), corpo.codigo, corpo.programa)
        return JSONResponse(
            {
                "mcp": f"{cfg.url_publica.rstrip('/')}/mcp",
                "transporte": "streamable-http",
                "cabecalho": "Authorization: Bearer TOKEN",
                **novo,
                "proximo_passo": "Guarde o token na sua configuração de MCP e não o escreva na "
                "conversa. Reconecte e chame `onde_estamos`.",
            },
            headers=SEM_CACHE,
        )

    @r.post("/convite/{token}/token")
    def token_do_convite(request: Request, token: str, corpo: Nivel | None = None) -> JSONResponse:
        novo = convites.token_direto(banco(request), token, corpo.nivel if corpo else "")
        return JSONResponse({"token": novo}, headers=SEM_CACHE)

    @r.get("/entrar/{pedido}", response_class=HTMLResponse)
    def ver_entrada(request: Request, pedido: str) -> HTMLResponse:
        try:
            app, onde = oauth.quem_pede(banco(request), pedido)
        except ErroPrumo as erro:
            return erro_html(erro)
        # na entrada comum, quem chega pela IA sem ter escritório cria a conta no caminho (R-293)
        criar = f"/conta?pedido={pedido}" if contas.abertas(cfg) else ""
        html = renderizar_entrar(cfg.escritorio, app, conferir=onde, criar=criar)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/entrar/{pedido}", response_class=HTMLResponse)
    async def entrar(request: Request, pedido: str) -> Response:
        codigo = str((await request.form(max_files=0, max_fields=5)).get("codigo") or "")
        try:
            entrada = request.app.state.entrada
            app, onde = oauth.quem_pede(entrada, pedido)
            try:
                volta = oauth.aprovar(
                    banco(request), pedido, codigo, oauth.emissor(cfg.url_publica), entrada
                )
            except Invalido as erro:
                html = renderizar_entrar(
                    cfg.escritorio, app, f"{erro.mensagem} {erro.proximo_passo}", conferir=onde
                )
                return HTMLResponse(html, status_code=422, headers=DE_ACESSO)
        except ErroPrumo as erro:
            return erro_html(erro)
        return RedirectResponse(volta, status_code=303, headers=SEM_CACHE)

    @r.get("/diario/{token}", response_class=HTMLResponse)
    def ver_diario(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, *DO_DIARIO)
            html = renderizar_diario(banco(request), ator, cfg, f"/diario/{token}")
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.get("/diario/{token}/janelas")
    def janelas_do_diario(request: Request, token: str, processos: bool = False) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, *DO_DIARIO)
        diario.exigir_papel(ator)
        views.renovar(banco(request), token)
        with db.leitura(banco(request)) as con:
            return JSONResponse({"janelas": captura.janelas(con, processos)}, headers=SEM_CACHE)

    @r.get("/diario/{token}/cadernos")
    def cadernos_do_diario(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "diario")
        diario.exigir_papel(ator)
        with db.leitura(banco(request)) as con:
            return JSONResponse(captura.procura(con, cfg.diario_tribunais), headers=SEM_CACHE)

    @r.post("/diario/{token}/preparar")
    def preparar_computador(request: Request, token: str) -> JSONResponse:
        """O link que fica no computador é outro: só serve para o diário."""
        ator, _ = views.abrir(banco(request), token, *DO_DIARIO)
        r = views.gerar(banco(request), ator, "diario", None, 24 * 90, None, cfg.url_publica)
        return JSONResponse({"comando": captura.comando(r["url"])}, headers=SEM_CACHE)

    @r.get("/diario/{token}/instalar.ps1")
    def instalador_do_coletor(request: Request, token: str) -> PlainTextResponse:
        ator, _ = views.abrir(banco(request), token, "diario")
        diario.exigir_papel(ator)
        url = f"{cfg.url_publica.rstrip('/')}/diario/{token}"
        return PlainTextResponse(captura.instalador(url), headers=SEM_CACHE)

    @r.get("/diario/{token}/coletor.py")
    def coletor(request: Request, token: str) -> PlainTextResponse:
        ator, _ = views.abrir(banco(request), token, "diario")
        diario.exigir_papel(ator)
        url = f"{cfg.url_publica.rstrip('/')}/diario/{token}"
        return PlainTextResponse(captura.script(url), headers=SEM_CACHE)

    @r.post("/diario/{token}/entregar")
    async def entregar_diario(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *DO_DIARIO)
        j = await _lido(request, JanelaLida)
        return await anyio.to_thread.run_sync(
            partial(captura.receber, banco(request), ator, **j.model_dump())
        )

    @r.post("/diario/{token}/caderno")
    async def entregar_caderno(request: Request, token: str) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "diario")
        c = await _lido(request, CadernoLido)
        return await anyio.to_thread.run_sync(
            partial(
                captura.receber_caderno,
                banco(request),
                ator,
                **c.model_dump(),
                tribunais=cfg.diario_tribunais,
            )
        )

    @r.post("/diario/{token}/falhou")
    def diario_falhou(request: Request, token: str, corpo: NaoLeu) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, *DO_DIARIO)
        return captura.falhou(banco(request), ator, corpo.motivo, cfg.diario_tribunais)

    # ---- arrumar o cadastro: a pessoa, na tela

    @r.get("/arrumar/{token}", response_class=HTMLResponse)
    def ver_arrumar(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, "arrumar", *PESSOAL)
            html = renderizar_arrumar(banco(request), ator, cfg.escritorio, f"/arrumar/{token}")
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/arrumar/{token}/{acao}")
    def arrumar(
        request: Request,
        token: str,
        acao: Literal[
            "propor", "diferentes", "fazer", "desfazer", "descartar", "acrescentar", "retirar"
        ],
        corpo: Arrumacao,
    ) -> dict[str, Any]:
        b = banco(request)
        ator, _ = views.abrir(b, token, "arrumar", *PESSOAL)
        if acao == "propor":
            return arrumacao.propor(b, ator, juntar=corpo.pares, origem="tela")
        if acao == "diferentes":
            return arrumacao.marcar_diferentes(b, ator, corpo.pares)
        if acao == "acrescentar":
            campos = {"termo": corpo.termo, "lista": corpo.lista}
            r = caderno.registrar(b, ator, "termo", campos)
            return {"id": r["id"], "mensagem": f"“{r['titulo']}” entrou na lista."}
        if acao == "retirar":
            r = caderno.tirar(b, ator, corpo.id)
            dito = "saiu da lista. O que já foi gravado com ela fica."
            return {"id": corpo.id, "mensagem": f"“{r['titulo']}” {dito}"}
        return getattr(arrumacao, acao)(b, ator, corpo.id)

    @r.get("/equipe/{token}", response_class=HTMLResponse)
    def ver_equipe(request: Request, token: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, "equipe")
            html = renderizar_equipe(
                banco(request),
                ator,
                cfg.escritorio,
                f"/equipe/{token}",
                manda_email=convite_email.ligado(cfg),
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/equipe/{token}/convidar")
    def convidar(request: Request, token: str, corpo: Pessoa) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        c = convites.convidar(
            banco(request),
            ator,
            corpo.id,
            escritorio=cfg.escritorio,
            url_publica=cfg.url_publica,
        )
        return JSONResponse(c, headers=SEM_CACHE)

    @r.post("/equipe/{token}/incluir")
    def incluir(request: Request, token: str, corpo: QuemEntra) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        c = escritorio.incluir(
            banco(request), ator, corpo.nome, corpo.papel, cfg.escritorio, cfg.url_publica
        )
        return JSONResponse(c, headers=SEM_CACHE)

    @r.post("/equipe/{token}/funcao")
    def mudar_funcao(request: Request, token: str, corpo: Funcao) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        return escritorio.mudar_funcao(banco(request), ator, corpo.id, corpo.papel)

    @r.post("/equipe/{token}/nome")
    def mudar_nome(request: Request, token: str, corpo: Nome) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        cfg.escritorio = organizacao.mudar_nome(banco(request), ator, corpo.nome)
        return {"mensagem": f"Pronto: agora é {cfg.escritorio}."}

    @r.post("/equipe/{token}/convidar-todos")
    def convidar_todos(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        c = convites.convidar_todos(
            banco(request), ator, escritorio=cfg.escritorio, url_publica=cfg.url_publica
        )
        return JSONResponse(c, headers=SEM_CACHE)

    @r.post("/equipe/{token}/por-email")
    def convidar_por_email(request: Request, token: str, corpo: Talvez) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        gente = None
        if corpo.id:
            gente = [p for p in convites.equipe(banco(request), ator) if p["id"] == corpo.id]
        c = convite_email.mandar(banco(request), ator, cfg, gente, True, pela_tela=True)
        return {"mensagem": convite_email.frase(c["itens"])}

    @r.post("/equipe/{token}/tirar")
    def tirar_acesso(request: Request, token: str, corpo: Pessoa) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        return convites.tirar_acesso(banco(request), ator, corpo.id)

    @r.post("/equipe/{token}/minha-chave")
    def trocar_a_minha(request: Request, token: str) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        c = convites.trocar_a_minha(banco(request), ator, cfg.escritorio, cfg.url_publica)
        return JSONResponse(c, headers=SEM_CACHE)

    @r.get("/equipe/{token}/saida/{pessoa}", response_class=HTMLResponse)
    def ver_saida(request: Request, token: str, pessoa: str) -> HTMLResponse:
        try:
            ator, _ = views.abrir(banco(request), token, "equipe")
            html = renderizar_saida(
                banco(request), ator, cfg.escritorio, f"/equipe/{token}", pessoa
            )
        except ErroPrumo as erro:
            return erro_html(erro)
        return HTMLResponse(html, headers=DE_ACESSO)

    @r.post("/equipe/{token}/saida")
    def encerrar_saida(request: Request, token: str, corpo: Saida) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        if corpo.so_passar:
            r = saida.passar_tudo(banco(request), ator, corpo.id, corpo.para, confirmar=True)
            return {"ficaram": r["ficaram"], "mensagem": saida.dizer(r)}
        r = saida.encerrar(banco(request), ator, corpo.id, corpo.para or None)
        return {"ficaram": r["ficaram"], "mensagem": r["mensagem"]}

    @r.post("/equipe/{token}/acesso")
    def mudar_acesso(request: Request, token: str, corpo: Liberacao) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        return escritorio.mudar_acesso(banco(request), ator, corpo.id, corpo.sim)

    @r.post("/equipe/{token}/email")
    def email_de_documentos(request: Request, token: str, corpo: Email) -> dict[str, Any]:
        ator, _ = views.abrir(banco(request), token, "equipe")
        return remessas.guardar_email(banco(request), ator, corpo.email)

    @r.post("/equipe/{token}/levar")
    def levar_embora(request: Request, token: str) -> Response:
        """Montado ao lado do banco, vai para a pessoa e não fica no servidor (R-234)."""
        try:
            ator, _ = views.abrir(banco(request), token, "equipe")
            if cfg.demo:
                raise SemPermissao("Isto não funciona na demonstração aberta.", regra="R-150")
            arquivo = levar.baixar(banco(request), ator, cfg.escritorio)
        except ErroPrumo as erro:
            return erro_html(erro)
        return zip_da_copia(arquivo)

    @r.post("/equipe/{token}/executor")
    def ligar_executor(request: Request, token: str, corpo: Executor) -> JSONResponse:
        ator, _ = views.abrir(banco(request), token, "equipe")
        if corpo.desligar:
            return JSONResponse(protocolos.desligar(banco(request), ator))
        return JSONResponse(protocolos.ligar(banco(request), ator, corpo.nome), headers=SEM_CACHE)

    return r


def montar_estatico(app: Any) -> None:
    app.mount("/estatico", StaticFiles(directory=PASTA_ESTATICA), name="estatico")
