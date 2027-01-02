"""Apresentação compartilhada por produção, demonstração e capturas estáticas.

O ambiente Jinja é comum. Dados do escritório entram apenas no contexto de renderização.
"""

import re
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fastapi.responses import HTMLResponse
from jinja2 import Environment, PackageLoader, select_autoescape

from prumo import (
    a_decidir,
    acompanhar,
    agenda,
    arrumacao,
    boletim,
    calendario,
    captura,
    chamados,
    chegou,
    comandos,
    conexao,
    consultas,
    convites,
    correio,
    db,
    dia,
    diario,
    escritorio,
    etiquetas,
    fechamento,
    ias,
    importacao,
    listas,
    mesa,
    meu_painel,
    noticias,
    organizacao,
    pessoas,
    planilha,
    primeiros_dias,
    protocolos,
    relatorios,
    relogio,
    revisao,
    saida,
)
from prumo.acesso import Ator, pode_escrever
from prumo.config import Config
from prumo.erros import ErroPrumo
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
        balanco=ator.papel in ("socio", "controladoria"),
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
