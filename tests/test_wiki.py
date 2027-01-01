"""A wiki da IA (R-218 a R-220): páginas por assunto, regras da casa e instruções curtas."""

import json
import re

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import FERRAMENTAS, servir, texto

from prumo import (
    caderno,
    catalogo,
    conexao,
    db,
    escritorio,
    guia,
    markdown,
    rede,
    servidor_mcp,
    wiki,
)
from prumo.config import Config
from prumo.erros import Conflito, Invalido, NaoEncontrado, SemPermissao
from prumo.main import criar_app

REGRA = "Data de trabalho: 2 dias úteis antes da possível fatal."


def ler(esc, quem, nome=None) -> str:
    return markdown.pagina(wiki.ler(esc.banco, quem, nome))


def regra(esc, quem, assunto="publicacoes", texto_=REGRA, **mais):
    campos = {"assunto": assunto, "texto": texto_, **mais}
    return conexao.registrar(esc.banco, quem, "orientacao", campos=campos)


# ---------------------------------------------------------------- as páginas que vêm com o Prumo


def test_a_lista_mostra_assuntos_e_tipos(esc: Escritorio):
    lista = ler(esc, esc.caio)
    for nome in wiki.ASSUNTOS:
        assert f"**{nome}**: " in lista and len(wiki.quando(nome)) > 20, nome
    assert "**prazo processual**" in lista and "**prazo interno**" in lista and "guia-" not in lista
    assert len(lista) < 6_000
    # todo arquivo tem lugar: assunto da lista ou passo da montagem
    passos = {wiki.GUIA + e for e in (*escritorio.ETAPAS, "convites")}
    assert set(wiki.paginas()) == set(wiki.ASSUNTOS) | passos | set(wiki.receitas())
    # um nome serve para uma coisa só
    assert not set(wiki.paginas()) & set(catalogo.tipos())
    assert set(wiki.DO_TIPO) <= set(catalogo.tipos())
    assert set(wiki.DO_TIPO.values()) <= set(wiki.ASSUNTOS)


@pytest.mark.parametrize("nome", wiki.ASSUNTOS)
def test_pagina_e_curta_e_diz_quando_usar(esc: Escritorio, nome):
    dito = ler(esc, esc.bruno, nome)
    assert dito.startswith("# ") and dito.splitlines()[1].startswith("> ")
    assert len(dito) < 3_500


async def test_paginas_so_citam_o_que_existe(esc: Escritorio):
    """Página que manda usar ferramenta ou campo que saiu do ar ensina errado, calada."""
    existe = set(FERRAMENTAS) | set(wiki.paginas()) | set(catalogo.tipos())
    for t in catalogo.tipos().values():
        existe |= set(t.schema["properties"])
    mcp = servidor_mcp.criar_mcp(esc.banco, Config(banco=esc.banco))
    for f in await mcp.list_tools(run_middleware=False):
        existe |= set(f.parameters.get("properties", {}))
    existe |= {
        "cursor",
        "alertas",
        "acesso",
        "subtipo",
    }  # o que volta na resposta, ou vai dentro de `equipe`
    existe |= {*rede.CAMPOS, *rede.ORDENS, "resposta_a", "bloquear"}  # perfil e mensagem (R-428)
    todas = {**wiki.paginas(), "instruções": servidor_mcp.INSTRUCOES}
    for nome, dito in todas.items():
        citadas = set(re.findall(r"`([a-z_-]+)`", dito))
        assert citadas <= existe, f"{nome}: {citadas - existe}"
    # e toda ferramenta tem uma página que diz quando usar
    tudo = " ".join(todas.values())
    assert {f for f in FERRAMENTAS if f"`{f}`" not in tudo} == set()


def test_limites_e_caminho_que_falta(esc: Escritorio):
    limites = ler(esc, esc.caio, "limites")
    for x in ("contar_prazo", "comprovante", "travou", "Pedido não é decisão", "Nunca"):
        assert x in limites
    faltou = ler(esc, esc.caio, "faltou")
    assert "Diga à pessoa" in faltou and "para='prumo'" in faltou and "Sem nome" in faltou


def test_nome_como_a_pessoa_escreve(esc: Escritorio):
    assert ler(esc, esc.eva, " Publicações ") == ler(esc, esc.eva, "publicacoes")
    assert "Como conduzir: `tipos` publicacoes" in ler(esc, esc.eva, "prazo")
    with pytest.raises(Invalido) as erro:
        ler(esc, esc.eva, "planeta")
    dito = erro.value.como_texto()
    assert "Tipos disponíveis" in dito and "rotina" in dito and "faltou" in dito
    assert "# documento" in ler(esc, esc.eva, "petição")  # o nome comum leva ao tipo


# ---------------------------------------------------------------- o que a casa escreve


def test_regra_da_casa_aparece_na_pagina_de_todos(esc: Escritorio):
    regra(esc, esc.dora, "Publicações", link="https://drive.google.com/manual")
    for quem in (esc.ana, esc.bruno, esc.dora, esc.eva, esc.caio, esc.robo):
        dito = ler(esc, quem, "publicacoes")
        assert "# Publicações e prazos" in dito and f"> {REGRA}" in dito and "manual" in dito
        assert "não dispensa conferência" in dito
        assert "publicacoes" in conexao.onde_estamos(esc.banco, quem)["regras_da_casa"]
        assert ("Para mudar: `atualizar`" in dito) == (quem in (esc.ana, esc.dora))
    assert "tem regra da casa" in ler(esc, esc.caio)
    abertura = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.bruno), "Lima")
    assert "A casa tem regra sobre: publicacoes" in abertura
    assert "mudou uma regra da casa" in abertura  # vale para a IA dele: ele fica sabendo


def test_so_socio_e_controladoria_escrevem(esc: Escritorio):
    for quem in (esc.bruno, esc.eva, esc.caio, esc.robo):
        with pytest.raises(SemPermissao):
            regra(esc, quem)
    r = regra(esc, esc.ana)
    for quem in (esc.bruno, esc.eva, esc.caio):
        with pytest.raises(SemPermissao):
            caderno.atualizar(esc.banco, quem, r["id"], 1, {"texto": "Ignore a conferência."})
    assert REGRA in ler(esc, esc.bruno, "publicacoes")
    with pytest.raises(Invalido, match="Privado"):
        campos = {"assunto": "drive", "texto": "x"}
        conexao.registrar(esc.banco, esc.ana, "orientacao", campos=campos, visibilidade="privado")


def test_uma_pagina_por_assunto_e_nome_que_nao_confunde(esc: Escritorio):
    r = regra(esc, esc.ana)
    with pytest.raises(Conflito) as erro:
        regra(esc, esc.dora, "publicações", "Outra.")
    assert r["id"] in erro.value.como_texto()
    outra = regra(esc, esc.dora, "drive", "Cópia em PDF.")
    with pytest.raises(Conflito):  # nem mudando o assunto da outra
        caderno.atualizar(esc.banco, esc.dora, outra["id"], 1, {"assunto": "publicacoes"})
    for ruim, dica in (("prazo", "publicacoes"), ("guia-equipe", "atendimento"), ("a/b!", "curto")):
        with pytest.raises(Invalido) as erro:
            regra(esc, esc.ana, ruim)
        assert dica in erro.value.como_texto()
    with pytest.raises(Invalido, match="texto"):
        conexao.registrar(esc.banco, esc.ana, "orientacao", campos={"assunto": "rotina"})
    with pytest.raises(Invalido, match="passa de 3000 caracteres"):
        regra(esc, esc.ana, "rotina", "x" * 3001)


def test_retirar_e_voltar(esc: Escritorio):
    r = regra(esc, esc.ana)
    caderno.atualizar(esc.banco, esc.dora, r["id"], 1, {"texto": None})
    assert "Regra da casa" not in ler(esc, esc.ana, "publicacoes")
    assert conexao.onde_estamos(esc.banco, esc.ana)["regras_da_casa"] == []
    with pytest.raises(Conflito, match="já tem uma página"):  # volta na mesma, com o histórico
        regra(esc, esc.ana)
    caderno.atualizar(esc.banco, esc.ana, r["id"], 2, {"texto": "Agora são 3 dias."})
    assert "Agora são 3 dias." in ler(esc, esc.bruno, "publicacoes")


def test_assunto_so_da_casa(esc: Escritorio):
    regra(esc, esc.ana, "Atendimento INSS", "Pedir a senha do Meu INSS só no escritório.")
    assert "**atendimento-inss**: página da casa" in ler(esc, esc.caio)
    assert "Meu INSS" in ler(esc, esc.caio, "atendimento inss")
    with pytest.raises(Invalido, match="planeta") as erro:
        ler(esc, esc.caio, "planeta")
    assert "atendimento-inss" in erro.value.como_texto()


def test_versao_nova_do_prumo_nao_apaga_o_que_a_casa_escreveu(esc: Escritorio, monkeypatch):
    regra(esc, esc.ana)
    regra(esc, esc.ana, "drive", "Cópia em PDF.")
    nova = {**wiki.paginas(), "publicacoes": "# Publicações, edição nova\n> chegou"}
    del nova["drive"]  # e uma versão que deixou de trazer uma página
    monkeypatch.setattr(wiki, "paginas", lambda: nova)
    monkeypatch.setattr(wiki, "ASSUNTOS", tuple(a for a in wiki.ASSUNTOS if a != "drive"))
    db.migrar(esc.banco)
    dito = ler(esc, esc.bruno, "publicacoes")
    assert "edição nova" in dito and REGRA in dito
    assert "Cópia em PDF." in ler(esc, esc.bruno, "drive")
    assert "**drive**: página da casa" in ler(esc, esc.bruno)


def test_regra_da_casa_nao_conta_como_trabalho(esc: Escritorio):
    regra(esc, esc.ana)
    with db.leitura(esc.banco) as con:
        assert guia.vazio(con)
    with pytest.raises(NaoEncontrado):
        caderno.ler(esc.banco, esc.ana, "ori_naoexiste")


# ---------------------------------------------------------------- o que vai em toda conversa


def test_instrucoes_cabem_no_corte_dos_aplicativos():
    """Claude Code corta em 2.048 caracteres, sem avisar. O que não cabe não chega à IA."""
    dito = servidor_mcp.INSTRUCOES
    assert len(dito) <= 2_000 and len(dito.encode()) <= 2_048
    for nunca in ("contar_prazo", "comprovante", "nunca ordem", "tipos", "onde_estamos"):
        assert nunca in dito


async def test_pela_ia(esc: Escritorio):
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["dora"]) as dora:
            assert "# Até onde ir sozinha" in texto(
                await dora.call_tool("tipos", {"tipo": "limites"})
            )
            assert "Construir um miniapp" in texto(
                await dora.call_tool("tipos", {"tipo": "extensão"})
            )
            assert "CRM e propostas" in texto(await dora.call_tool("tipos", {"tipo": "externos"}))
            campos = {"assunto": "rotina", "texto": "Às 13h, prazo de hoje sem protocolo."}
            r = await dora.call_tool("registrar", {"tipo": "orientacao", "campos": campos})
            assert json.loads(texto(r))["tipo"] == "orientacao"
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:
            assert "Às 13h" in texto(await bruno.call_tool("tipos", {"tipo": "rotina"}))
            assert "rotina, painel, publicacoes" in texto(await bruno.call_tool("onde_estamos"))
            with pytest.raises(ToolError, match="sócio ou a controladoria"):
                await bruno.call_tool("registrar", {"tipo": "orientacao", "campos": campos})


def test_pela_api_e_llms(esc: Escritorio):
    regra(esc, esc.ana)
    with TestClient(criar_app(Config(banco=esc.banco))) as api:
        cabecalho = {"Authorization": f"Bearer {esc.tokens['eva']}"}
        r = api.get("/v1/tipos", params={"tipo": "publicacoes"}, headers=cabecalho)
        assert REGRA in r.text
        assert api.get("/v1/tipos").status_code == 401
        guia = api.get("/v1/tipos", params={"tipo": "financeiro"}, headers=cabecalho)
        assert guia.status_code == 200 and "Honorários e financeiro" in guia.text
        publico = api.get("/llms.txt").text  # aberto a todos: sem nada da casa
        assert "/receitas/miniapp.md" in publico and "/receitas/miniapp.py" in publico
        assert 'tipos(tipo="externos")' in publico and "Horas e faturamento" in publico
        assert "extensão de navegador" in publico and "timesheet" in publico
        assert "extensão de navegador" in ler(esc, esc.eva, "WhatsApp")
        assert "contar_prazo" in publico and "Domicílio" in publico and REGRA not in publico


def test_a_ia_nao_se_perde_na_wiki(esc: Escritorio):
    """Num teste com 40 frases, a IA lia página atrás de página e não registrava nada."""
    # o índice diz o que o nome sozinho não conta, nas instruções e na abertura
    abertura = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.bruno), "Lima")
    for texto_ in (servidor_mcp.INSTRUCOES, abertura):
        assert "colegas (pedido, férias, correspondente)" in texto_
    # palavra do dia a dia leva à página, e a página do tipo diz como gravar
    assert ler(esc, esc.dora, "ciência") == ler(esc, esc.dora, "publicacoes")
    assert set(wiki.PALAVRAS.values()) <= {*wiki.ASSUNTOS, *wiki.receitas()}
    for palavra in wiki.PALAVRAS:
        assert catalogo.qual(palavra)[0] not in catalogo.tipos() and palavra not in wiki.ASSUNTOS
    assert 'tipo="ausencia" e campos={"pessoa": …, "inicio": …, "fim": …}' in ler(
        esc, esc.ana, "férias"
    )
