"""O painel, a tela Mais e as listas fixas (R-222 a R-226)."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir, texto

from prumo import (
    caderno,
    conexao,
    consultas,
    contexto,
    db,
    markdown,
    meu_painel,
    painel,
    relatorios,
    views,
)
from prumo.acesso import Ator
from prumo.config import Config
from prumo.erros import ErroPrumo, Invalido, NaoEncontrado, SemPermissao
from prumo.main import criar_app
from prumo.relogio import hoje

PROPOSTAS = {
    "titulo": "Propostas sem retorno",
    "tipo": "lead",
    "situacao": "proposta_enviada",
    "parado_ha": 7,
}


@pytest.fixture
def web(esc: Escritorio):
    with TestClient(criar_app(Config(banco=esc.banco, escritorio="Teste"))) as c:
        yield c


@pytest.fixture
def fechado(esc: Escritorio) -> Escritorio:
    """Como todo escritório nasce: cada um vê só os casos em que está."""
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo = 0")
    return esc


def dia(n: int) -> str:
    return (hoje() + timedelta(days=n)).isoformat()


def reg(esc, autor, tipo, /, **campos) -> str:
    return caderno.registrar(esc.banco, autor, tipo, campos)["id"]


def prazo(esc, processo, quem: Ator, n: int, descricao="Contestação") -> str:
    return reg(
        esc,
        esc.dora,
        "prazo",
        descricao=descricao,
        processo=processo["id"],
        responsavel=quem.pessoa_id,
        data_fatal=dia(n),
    )


def lead(esc, quem: Ator, nome: str, ha: int = 0, etapa="proposta_enviada") -> str:
    nota = reg(esc, quem, "lead", nome=nome, etapa=etapa, responsavel=quem.pessoa_id)
    envelhecer(esc, nota, ha)
    return nota


def envelhecer(esc, nota: str, ha: int) -> None:
    antes = (datetime.now(UTC) - timedelta(days=ha, minutes=5)).isoformat(timespec="seconds")
    with db.transacao(esc.banco) as con:
        con.execute(
            "UPDATE nota SET criada_em = :a, atualizada_em = :a WHERE id = :n",
            {"a": antes, "n": nota},
        )


def fixas(esc, quem) -> list[str]:
    return [b["nome"] for b in meu_painel.ver(esc.banco, quem)["fixadas"]]


def fixa(esc, quem, nome: str) -> dict:
    return next(b for b in meu_painel.ver(esc.banco, quem)["fixadas"] if b["nome"] == nome)["lista"]


def lista(esc, ator, /, **filtro) -> list[str]:
    with db.leitura(esc.banco) as con:
        f = consultas.conferir(con, ator, filtro)
        return [i["id"] for i in consultas.rodar(con, ator, f)["itens"]]


def raiz(esc, quem) -> str:
    return views.gerar(esc.banco, quem, "caixa")["caminho"].removesuffix("/caixa")


# ---------------------------------------------------------------- padrão de cada papel


def test_cada_papel_abre_pronto(esc: Escritorio, web):
    esc.caso_completo()
    for quem in (esc.ana, esc.dora, esc.bruno, esc.eva, esc.caio):
        d = meu_painel.ver(esc.banco, quem)
        assert d["numeros"] and (d["escritorio"] is not None) == (quem in (esc.ana, esc.dora))
        hoje_, mais = (web.get(raiz(esc, quem) + t).text for t in ("/caixa", "/mais"))
        ordem = [hoje_.index(f">{b}<") for b in ("Vence", "Mudou")]
        assert ordem[0] < hoje_.index(">Espera você") < ordem[1]
        # números, equipe e ajustes não pedem nada: ficam a um toque
        for t in ("Números", "Quem está com o quê, nos", "Ajustes", "Clientes que mais exigem"):
            assert t not in hoje_
        assert "Números" in mais and "Ajustes" in mais
        # o que é do escritório só aparece para quem cuida dele
        assert ("Quem está com o quê, nos" in mais) == (quem in (esc.ana, esc.dora))
    with pytest.raises(SemPermissao):
        meu_painel.ver(esc.banco, esc.robo)
    with pytest.raises(SemPermissao):
        raiz(esc, esc.robo)


def test_todo_numero_abre_a_lista_com_a_mesma_conta(esc: Escritorio, web):
    _, _, processo = esc.caso_completo()
    prazo(esc, processo, esc.bruno, 3)
    prazo(esc, processo, esc.bruno, -2, "Réplica")
    for quem in (esc.ana, esc.dora, esc.bruno, esc.eva):
        for n in meu_painel.ver(esc.banco, quem)["numeros"]:
            with db.leitura(esc.banco) as con:
                f = consultas.conferir(con, quem, n["filtro"])
                assert f == n["filtro"]
                assert consultas.rodar(con, quem, f)["total"] == n["valor"], n["nome"]
    numeros = {n["nome"]: n["valor"] for n in meu_painel.ver(esc.banco, esc.ana)["numeros"]}
    assert numeros["Prazos até 7 dias, com os vencidos"] == 2 and numeros["Prazos vencidos"] == 1


def test_a_pagina_diz_quando_ha_mais_do_que_mostra(esc: Escritorio, web):
    _, _, processo = esc.caso_completo()
    for n in range(12):
        prazo(esc, processo, esc.bruno, n + 3, f"Prazo número {n}")
    pagina = web.get(raiz(esc, esc.bruno) + "/caixa").text
    assert "Todos os seus" in pagina and "12 prazos" in pagina
    dito = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.bruno), "Teste")
    assert "e mais 2 prazos fora desta lista" in dito


# ---------------------------------------------------------------- ajuste pela conversa


def mudar(esc, quem, **pedido) -> dict:
    return meu_painel.mudar(esc.banco, quem, pedido)


def test_a_lista_do_dia_nao_se_arruma(esc: Escritorio):
    """Quem escondesse um bloco perderia o que ele traz; a ordem é a mesma para todos (R-224)."""
    for pedido in ({"primeiro": "prazos"}, {"ultimo": "x"}, {"por": "agenda"}):
        with pytest.raises(Invalido) as erro:
            mudar(esc, esc.ana, **pedido)
        assert "igual para todos" in erro.value.como_texto()
    with pytest.raises(NaoEncontrado) as erro:
        mudar(esc, esc.ana, tirar="Vence")
    assert "nada sai dela" in erro.value.como_texto()


def test_tudo_ou_nada(esc: Escritorio):
    with pytest.raises(NaoEncontrado, match="Nenhuma lista"):
        mudar(esc, esc.bruno, fixar=PROPOSTAS, tirar=["financeiro"])
    assert fixas(esc, esc.bruno) == []


@pytest.mark.parametrize("pedido", [{}, {"html": "<b>"}, {"fixar": "tudo"}, {"ajustar": ["x"]}])
def test_pedido_que_nao_existe_explica(esc: Escritorio, pedido):
    with pytest.raises(Invalido) as erro:
        meu_painel.mudar(esc.banco, esc.bruno, pedido)
    assert "Próximo passo" in erro.value.como_texto()


def test_conexao_so_de_leitura_nao_muda(esc: Escritorio, web):
    leitor = Ator(esc.bruno.pessoa_id, "Bruno Costa", "advogado", "leitura")
    with pytest.raises(SemPermissao):
        mudar(esc, leitor, fixar=PROPOSTAS)
    pagina = web.get(raiz(esc, leitor) + "/caixa").text
    assert "Olá, Bruno" in pagina


# ---------------------------------------------------------------- consulta fixada


def test_propostas_sem_retorno(esc: Escritorio, web):
    parada = lead(esc, esc.bruno, "Padaria do Zé", ha=9)
    lead(esc, esc.bruno, "Mercado Novo", ha=2)
    lead(esc, esc.bruno, "Oficina", ha=30, etapa="em_conversa")
    conversada = lead(esc, esc.bruno, "Farmácia", ha=20)
    # comentar é andar: o cliente respondeu ontem
    caderno.registrar(
        esc.banco, esc.bruno, "comentario", {"sobre": conversada}, corpo_md="Pediu desconto"
    )
    envelhecer(esc, conversada, 20)

    mudar(esc, esc.bruno, fixar=PROPOSTAS)
    b = fixa(esc, esc.bruno, "Propostas sem retorno")
    assert [i["id"] for i in b["itens"]] == [parada]
    assert b["dito"] == "proposta enviada, sem mexer há 7 dias"
    pagina = web.get(raiz(esc, esc.bruno) + "/caixa").text
    assert "Propostas sem retorno" in pagina and "sem mexer há 9 dias" in pagina

    # o mesmo título troca; não cria outra lista igual
    mudar(esc, esc.bruno, fixar=PROPOSTAS | {"parado_ha": 1})
    assert fixa(esc, esc.bruno, "Propostas sem retorno")["total"] == 2
    r = mudar(esc, esc.bruno, ajustar={"propostas": {"parado_ha": 7}})
    assert "sem mexer há 7 dias" in r["mensagem"] and r["fixas"] == ["Propostas sem retorno"]
    assert fixas(esc, esc.carla) == []  # é de cada um: ninguém mais muda junto
    r = web.post(raiz(esc, esc.bruno) + "/painel", json={"mudar": {"tirar": "propostas"}})
    assert r.status_code == 200 and fixas(esc, esc.bruno) == []


def test_prazos_fatais_da_minha_carteira(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    meu = prazo(esc, processo, esc.bruno, 4)
    vencido = prazo(esc, processo, esc.bruno, -1, "Réplica")
    prazo(esc, processo, esc.bruno, 20, "Alegações")
    prazo(esc, processo, esc.carla, 2, "Recurso")
    # o vencido em aberto vem junto, e primeiro: esconder seria perder
    assert lista(esc, esc.bruno, tipo="prazo", quem="eu", quando=5) == [vencido, meu]
    assert lista(esc, esc.bruno, tipo="prazo", quem="eu", quando="vencidos") == [vencido]


@pytest.mark.parametrize(
    "filtro",
    [
        {"tipo": "nota"},
        {},
        {"tipo": "prazo", "sql": "1=1"},
        {"tipo": "prazo", "quando": "logo"},
        {"tipo": "prazo", "quando": -1},
        {"tipo": "prazo", "quando": 9999},
        {"tipo": "prazo", "situacao": "x') OR 1=1 --"},
        {"tipo": "prazo", "situacao": {"a": 1}},
        {"tipo": "lead", "quando": 7},
        {"tipo": "compromisso", "situacao": "aberto"},
        {"tipo": "compromisso", "quando": "vencidos"},
        {"tipo": "lead", "parado_ha": True},
        {"tipo": "prazo", "quem": "Fulano"},
    ],
)
def test_filtro_estranho_e_recusado(esc: Escritorio, filtro):
    with pytest.raises(ErroPrumo):
        mudar(esc, esc.ana, fixar={"titulo": "X", **filtro})
    assert fixas(esc, esc.ana) == []


def test_titulo_e_palavra_sao_texto_nunca_html(esc: Escritorio, web):
    mudar(esc, esc.ana, fixar={"titulo": "<script>x</script>", "tipo": "caso", "texto": '"a* OR'})
    pagina = web.get(raiz(esc, esc.ana) + "/caixa").text
    assert "<script>x" not in pagina and "&lt;script&gt;x" in pagina
    lista_ = web.get(
        raiz(esc, esc.ana) + "/lista", params={"tipo": "caso", "texto": "</script><b>"}
    )
    assert lista_.status_code == 200 and "</script><b>" not in lista_.text


def test_consulta_que_deixou_de_valer_avisa(esc: Escritorio, web):
    mudar(esc, esc.ana, fixar={"titulo": "Do Caio", "tipo": "tarefa", "quem": "Caio"})
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ativo = 0 WHERE id = ?", (esc.caio.pessoa_id,))
    assert "Esta lista não funciona mais" in web.get(raiz(esc, esc.ana) + "/caixa").text


def test_ha_limite_de_consultas(esc: Escritorio):
    varias = [{"titulo": f"C{n}", "tipo": "caso"} for n in range(meu_painel.MAX_FIXADAS)]
    mudar(esc, esc.ana, fixar=varias)
    with pytest.raises(Invalido, match="Já há 8"):
        mudar(esc, esc.ana, fixar={"titulo": "Mais uma", "tipo": "caso"})


# ---------------------------------------------------------------- cada um vê só o seu


@pytest.mark.parametrize("tipo", consultas.LISTAS)
def test_nenhuma_lista_mostra_o_que_a_pessoa_nao_le(fechado: Escritorio, tipo):
    """A régua é a leitura da nota: o que `ler` recusa não aparece nem na contagem."""
    esc = fechado
    cliente, caso, processo = esc.caso_completo()
    prazo(esc, processo, esc.bruno, 3)
    lead(esc, esc.bruno, "Padaria do Zé", ha=9)
    b = esc.bruno.pessoa_id
    reg(esc, esc.bruno, "tarefa", o_que="Minutar", quem=b, caso=caso["id"])
    reg(esc, esc.dora, "pedido", o_que="Revisar", para=b, caso=caso["id"])
    quando = f"{dia(2)}T10:00"
    reg(esc, esc.bruno, "compromisso", o_que="Reunião", quando=quando, dono=b, caso=caso["id"])
    reg(esc, esc.bruno, "contrato", o_que="Êxito", cliente=cliente["id"], abrange="carteira")
    reg(esc, esc.dora, "publicacao", data=dia(0), teor="Intime-se.", processo=processo["id"])
    assert lista(esc, esc.bruno, tipo=tipo), "o dono precisa ver, senão o teste não prova nada"
    for quem in (esc.ana, esc.dora, esc.carla, esc.eva, esc.caio):
        with db.leitura(esc.banco) as con:
            todos = consultas.conferir(
                con,
                quem,
                {"tipo": tipo, "situacao": "todas"} if tipo != "compromisso" else {"tipo": tipo},
            )
            r = consultas.rodar(con, quem, todos)
            assert r["total"] == consultas.contar(con, quem, todos) == len(r["itens"])
        for i in r["itens"]:
            caderno.ler(esc.banco, quem, i["id"])  # recusaria
        if quem in (esc.carla, esc.caio):
            assert r["total"] == 0, quem.nome


def test_fixar_nao_abre_o_caso_dos_outros(fechado: Escritorio, web):
    esc = fechado
    _, _, processo = esc.caso_completo()
    prazo(esc, processo, esc.bruno, 3)
    lead(esc, esc.bruno, "Padaria do Zé", ha=9)
    for quem in (esc.carla, esc.caio):
        mudar(
            esc,
            quem,
            fixar=[
                {"titulo": "Prazos do Bruno", "tipo": "prazo", "quem": "Bruno"},
                {"titulo": "Contatos", "tipo": "lead", "quem": "todos"},
                {"titulo": "FIES", "tipo": "caso", "texto": "FIES"},
            ],
        )
        v = raiz(esc, quem)
        paginas = [web.get(v + "/caixa").text]
        paginas += [web.get(f"{v}/lista?tipo={t}&quem=todos").text for t in consultas.LISTAS]
        for pagina in paginas:
            assert "Contestação" not in pagina and "Padaria" not in pagina
            assert "Revisional" not in pagina
        assert "Prazos do Bruno" in paginas[0]


def test_caso_sigiloso_nao_entra_na_conta_da_socia_de_fora(esc: Escritorio):
    esc.caso_completo(sigiloso=True, controlador=esc.bruno.pessoa_id)
    for quem in (esc.carla, esc.eva):
        assert lista(esc, quem, tipo="caso") == []
    assert len(lista(esc, esc.bruno, tipo="caso")) == 1


# ---------------------------------------------------------------- a lista na tela


def test_lista_com_filtros_e_paginas(esc: Escritorio, web):
    _, _, processo = esc.caso_completo()
    for n in range(23):
        prazo(esc, processo, esc.bruno, n + 1, f"Peça {n:02d}.")
    v = raiz(esc, esc.ana)
    um = web.get(v + "/lista?tipo=prazo").text
    assert "23 itens" in um and "Página 1 de 2" in um and "Peça 00." in um
    dois = web.get(v + "/lista?tipo=prazo&pagina=2").text
    assert "Peça 22." in dois and "Peça 00." not in dois and "Anterior" in dois
    # passou do fim: fica na última, em vez de uma página vazia
    assert "Página 2 de 2" in web.get(v + "/lista?tipo=prazo&pagina=99").text
    assert "5 itens" in web.get(v + "/lista?tipo=prazo&quando=5&quem=todos&situacao=abertas").text
    # campo vazio do formulário é não filtrar
    assert "23 itens" in web.get(v + "/lista?tipo=prazo&quando=&texto=&parado_ha=").text
    varias = web.get(v + "/lista?tipo=prazo&situacao=cadastrado,conferido").text
    assert "23 itens" in varias and "Data sem conferência ou data conferida" in varias
    assert "Nada encontrado" in web.get(v + "/lista?tipo=prazo&quem=eu").text
    ruim = web.get(v + "/lista?tipo=segredo")
    assert ruim.status_code == 422 or ruim.status_code == 400
    assert "Traceback" not in ruim.text
    for tipo in consultas.LISTAS:
        assert web.get(f"{v}/lista?tipo={tipo}&quem=eu").status_code == 200, tipo


def test_deixar_a_lista_no_painel_pela_tela(esc: Escritorio, web):
    v = raiz(esc, esc.eva)
    r = web.post(v + "/painel", json={"mudar": {"fixar": {"tipo": "contrato", "quem": "eu"}}})
    assert r.status_code == 200
    assert "Contratos de honorários: só o que é seu" in web.get(v + "/caixa").text


# ---------------------------------------------------------------- o link


def test_link_vence_em_24_horas_e_pode_ser_cancelado(esc: Escritorio, web):
    r = views.gerar(esc.banco, esc.bruno, "caixa")
    falta = datetime.fromisoformat(r["expira_em"]) - datetime.now(UTC)
    assert timedelta(hours=23, minutes=58) < falta <= timedelta(hours=24)
    v = r["caminho"].removesuffix("/caixa")
    telas = ("/caixa", "/painel", "/lista?tipo=prazo")
    assert all(web.get(v + t).status_code == 200 for t in telas)
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE link SET expira_em = '2026-01-01T00:00:00+00:00'")
    assert all(web.get(v + t).status_code == 404 for t in telas)
    assert web.post(v + "/painel", json={"mudar": {"padrao": True}}).status_code == 404

    v, da_carla = raiz(esc, esc.bruno), raiz(esc, esc.carla)
    calendario = views.gerar(esc.banco, esc.bruno, "calendario")["caminho"]
    assert web.post(v + "/cancelar", json={}).json()["cancelados"] == 1
    assert all(web.get(v + t).status_code == 404 for t in telas)
    # o do calendário pararia em silêncio, e o da colega não é dele
    assert web.get(calendario).status_code == 200 and web.get(da_carla + "/caixa").is_success


def test_a_semana_conta_quem_abriu_sem_dizer_quem(esc: Escritorio, web):
    conta = lambda: next(  # noqa: E731
        n for n in painel.ver(esc.banco, esc.ana)["semana"] if "abriram" in n["nome"]
    )
    assert conta()["valor"] == "0 de 6"
    v = raiz(esc, esc.bruno)
    web.get(v + "/caixa")
    web.get(v + "/caixa")
    mudar(esc, esc.bruno, fixar=PROPOSTAS)
    assert conta()["valor"] == "1 de 6" and conta()["nota"] == "1 mudou o seu"
    assert "Bruno" not in json.dumps(conta(), ensure_ascii=False)


# ---------------------------------------------------------------- pela IA


async def test_pela_ia(esc: Escritorio, web):
    _, _, processo = esc.caso_completo()
    alvo = prazo(esc, processo, esc.bruno, 3)
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as bruno:
            r = texto(await bruno.call_tool("painel"))
            assert "## Números" in r and "Próximos 7 dias" not in r
            fixar = {"titulo": "Fatais em 5 dias", "tipo": "prazo", "quem": "eu", "quando": 5}
            r = texto(await bruno.call_tool("painel", {"mudar": {"fixar": fixar}}))
            assert "Listas fixas agora: Fatais em 5 dias" in r
            assert alvo in texto(await bruno.call_tool("painel"))
            with pytest.raises(ToolError, match="Nenhuma lista"):
                await bruno.call_tool("painel", {"mudar": {"tirar": "financeiro"}})
            await bruno.call_tool("painel", {"mudar": {"padrao": True}})
            assert fixas(esc, esc.bruno) == []

            link = json.loads(texto(await bruno.call_tool("link_da_tela", {"tela": "caixa"})))
            assert web.get(link["caminho"]).status_code == 200
            r = json.loads(texto(await bruno.call_tool("link_da_tela", {"tela": "cancelar"})))
            assert r["cancelados"] == 1 and web.get(link["caminho"]).status_code == 404
        async with Client(url, auth=esc.tokens["ana"]) as ana:
            assert "Próximos 7 dias, por pessoa" in texto(await ana.call_tool("painel"))
        async with Client(url, auth=esc.tokens["robo"]) as robo:
            assert "painel" not in {f.name for f in await robo.list_tools()}


def test_exemplos_da_pagina_funcionam(esc: Escritorio):
    """Exemplo que o sistema recusa ensinaria a IA a errar."""
    import re

    from prumo import wiki

    exemplos = re.findall(r"(\{\"\w+\": .*?\})(?=[.,]? |[.]?$)", wiki.texto("painel"), re.M)
    assert len(exemplos) >= 7
    caderno.registrar(esc.banco, esc.ana, "cliente", {"nome": "Célia Prado"})
    for e in map(json.loads, exemplos):
        if e.get("tipo") == "historico":
            contexto.historico(esc.banco, esc.ana, e)
        elif "tipo" in e:
            relatorios.montar(esc.banco, esc.ana, e)
        else:
            meu_painel.mudar(esc.banco, esc.ana, e)
