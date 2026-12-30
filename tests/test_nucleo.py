"""O núcleo: prazo com dois subtipos, de quem é cada processo e as voltas entre os quatro
(R-505 a R-511)."""

from datetime import timedelta

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_esteira import publicar
from test_mcp import servir
from test_primeira_impressao import NUMERO, achado

from prumo import (
    a_decidir,
    caderno,
    chegou,
    conexao,
    consultas,
    db,
    distribuicao,
    markdown,
    minimo,
    subtipos,
    views,
    wiki,
)
from prumo.config import Config
from prumo.erros import Invalido, SemPermissao
from prumo.main import criar_app
from prumo.relogio import hoje


def em(dias: int) -> str:
    return str(hoje() + timedelta(days=dias))


def reg(esc: Escritorio, quem, tipo: str = "prazo", **campos) -> dict:
    return conexao.registrar(esc.banco, quem, tipo, campos=campos)


def itens(esc: Escritorio, tipo: str, **filtros) -> list[dict]:
    r = caderno.buscar(esc.banco, esc.ana, tipo=tipo, filtros=filtros or None, limite=100)
    return r["itens"]


def advogados(esc: Escritorio, **oabs: str) -> None:
    with db.transacao(esc.banco) as con:
        for nome, oab in oabs.items():
            con.execute(
                "UPDATE pessoa SET oab = ? WHERE id = ?", (oab, getattr(esc, nome).pessoa_id)
            )


# ---------------------------------------------------------------- os dois subtipos


def test_prazo_interno_e_prazo_e_nao_pede_processo(esc: Escritorio):
    r = reg(esc, esc.bruno, descricao="Ligar para a Célia", ate_quando=em(2))
    assert r["tipo"] == "tarefa" and "Registrado (prazo interno)" in r["mensagem"]
    assert "não corre no tribunal" in r["alertas"][0]  # ele escolheu, e diz
    r = reg(esc, esc.bruno, subtipo="interno", descricao="Cobrar honorários", responsavel="Carla")
    campos = caderno.ler(esc.banco, esc.ana, r["id"])["campos"]
    assert campos["o_que"] == "Cobrar honorários" and campos["quem"] == esc.carla.pessoa_id
    assert not any("tribunal" in x for x in r.get("alertas", []))


@pytest.mark.parametrize("nome", ["prazo interno", "prazo_interno", "interno", "tarefa"])
def test_os_nomes_do_interno(esc: Escritorio, nome):
    assert reg(esc, esc.bruno, nome, o_que="Comprar toner", ate_quando=em(1))["tipo"] == "tarefa"


def test_prazo_processual_como_sempre(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    dados = {"processo": processo["id"], "data_fatal": em(20)}
    for tipo, mais in (("prazo", {}), ("prazo", {"subtipo": "processual"}), ("processual", {})):
        r = reg(esc, esc.bruno, tipo, descricao=f"Réplica {tipo}{len(mais)}", **mais, **dados)
        assert r["tipo"] == "prazo" and "prazo processual" in r["mensagem"]


def test_na_duvida_ele_pergunta_e_nao_supoe(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    for campos in (
        {"descricao": "Contestação", "ate_quando": em(5)},
        {"descricao": "Interpor apelação"},
        {"descricao": "Falar com o perito", "processo": processo["id"]},
    ):
        with pytest.raises(Invalido, match="processual ou interno") as erro:
            reg(esc, esc.bruno, **campos)
        assert "Na dúvida, é processual" in erro.value.como_texto()
    with pytest.raises(Invalido, match="não tem `data_fatal`"):
        reg(esc, esc.bruno, subtipo="interno", o_que="Contestação", data_fatal=em(9))
    with pytest.raises(Invalido, match="Não há prazo"):
        reg(esc, esc.bruno, subtipo="urgente", o_que="Algo")
    # dito com todas as letras que é interno, entra, com o aviso
    r = reg(
        *(esc, esc.bruno),
        **{"subtipo": "interno", "o_que": "Rascunho da contestação", "processo": processo["id"]},
    )
    assert "não controla a data do tribunal" in " ".join(r["alertas"])


def test_um_subtipo_nao_vira_o_outro(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = reg(esc, esc.bruno, descricao="Réplica", processo=processo["id"], data_fatal=em(20))
    t = reg(esc, esc.bruno, descricao="Ligar para a Célia")
    with pytest.raises(Invalido, match="não vira interno"):
        conexao.atualizar(esc.banco, esc.bruno, p["id"], p["versao"], {"subtipo": "interno"})
    with pytest.raises(Invalido, match="falta contar a data"):
        conexao.atualizar(esc.banco, esc.bruno, t["id"], t["versao"], {"subtipo": "processual"})
    mudar = {"subtipo": "interno", "descricao": "Ligar para a Célia Ramos", "data": em(3)}
    conexao.atualizar(esc.banco, esc.bruno, t["id"], t["versao"], mudar)
    assert caderno.ler(esc.banco, esc.ana, t["id"])["campos"]["o_que"] == mudar["descricao"]


def test_buscar_e_ler_falam_a_mesma_lingua(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = reg(esc, esc.bruno, descricao="Réplica", processo=processo["id"], data_fatal=em(20))
    t = reg(esc, esc.bruno, descricao="Ligar para a Célia")
    assert {x["id"] for x in itens(esc, "prazo")} == {p["id"], t["id"]}
    for tipo, filtros, certo in (
        ("prazo processual", {}, p),
        ("prazo", {"subtipo": "processual"}, p),
        ("prazo interno", {}, t),
        ("prazo", {"subtipo": "interno"}, t),
        ("tarefa", {}, t),
    ):
        assert [x["id"] for x in itens(esc, tipo, **filtros)] == [certo["id"]], (tipo, filtros)
    dito = markdown.busca(caderno.buscar(esc.banco, esc.ana, tipo="prazo"))
    assert "[prazo interno]" in dito and "[prazo processual]" in dito
    pagina = markdown.pagina(wiki.ler(esc.banco, esc.ana, "prazo"))
    assert "# prazo processual" in pagina and "`subtipo` interno" in pagina
    assert "# prazo interno" in markdown.pagina(wiki.ler(esc.banco, esc.ana, "prazo interno"))
    with db.leitura(esc.banco) as con:
        assert consultas.conferir(con, esc.ana, {"tipo": "prazo interno"}) == {"tipo": "tarefa"}
    assert subtipos.assunto("prazos internos") == "tarefas"


def test_a_ia_nao_ve_a_palavra_tarefa(esc: Escritorio):
    """O nome antigo entra; não sai mais."""
    _, caso, _ = esc.caso_completo()
    t = reg(esc, esc.bruno, descricao="Ligar para a Célia", caso=caso["id"])
    textos = [
        markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.bruno), "Teste"),
        markdown.nota(caderno.ler(esc.banco, esc.bruno, t["id"])),
        *(markdown.pagina(wiki.ler(esc.banco, esc.bruno, x)) for x in (None, "rotina", "trabalho")),
    ]
    for texto in textos:
        assert "tarefa" not in texto.lower(), texto[max(0, texto.lower().find("tarefa") - 80) :][
            :200
        ]


async def test_pelo_mcp_com_o_nome_novo_e_o_antigo(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    pubs = [publicar(esc, processo, f"Processo. Nada a fazer, n. {n}.") for n in range(3)]
    pedidos = (
        ("interno", {"o_que": "Ver o laudo"}),
        ("tarefa", {"o_que": "Ver a ata"}),
        ("prazo interno", {"descricao": "Ver a conta"}),
    )
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            for pub, (destino, campos) in zip(pubs, pedidos, strict=True):
                await c.call_tool("triar", {"id": pub, "destino": destino, "campos": campos})
    assert {x["titulo"] for x in itens(esc, "prazo interno")} == {
        "Ver o laudo",
        "Ver a ata",
        "Ver a conta",
    }


def test_so_interno_para_o_que_abre_prazo_avisa(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    pub, campos = publicar(esc, processo), {"o_que": "Mostrar à Célia"}
    r = chegou.triar(esc.banco, esc.dora, pub, "interno", campos)
    assert "parece abrir prazo no tribunal" in " ".join(r["alertas"])
    chegou.triar(esc.banco, esc.dora, pub, "prazo")
    r = chegou.triar(esc.banco, esc.dora, pub, "interno", {"o_que": "Avisar a Célia"})
    assert "parece abrir" not in " ".join(r.get("alertas", []))


def test_no_mesmo_dia_o_processual_vem_antes(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    for n in (1, 2):
        reg(esc, esc.bruno, subtipo="interno", o_que=f"Ligar {n}", ate_quando=em(5))
        reg(esc, esc.bruno, descricao=f"Peça {n}", processo=processo["id"], data_fatal=em(5))
    fios = conexao.onde_estamos(esc.banco, esc.bruno)["dia"]["vence"]
    assert [f["tipo"] for f in fios] == ["prazo", "prazo", "tarefa", "tarefa"]


# ---------------------------------------------------------------- o caso nasce do cliente


def test_processo_com_cliente_dispensa_o_caso(esc: Escritorio):
    k = reg(esc, esc.bruno, "cliente", nome="Célia Ramos")
    r = reg(esc, esc.bruno, "processo", numero=NUMERO, cliente="Célia Ramos", parte_contraria="Sol")
    [caso] = itens(esc, "caso")
    assert r["caso"] == caso["id"] and caso["titulo"] == "Célia Ramos x Sol"
    assert caso["campos"]["cliente"] == k["id"]
    assert caso["campos"]["responsavel"] == esc.bruno.pessoa_id
    with pytest.raises(Invalido, match="De qual cliente"):
        reg(esc, esc.bruno, "processo", numero="0800002-20.2026.8.20.0001")


def test_o_mesmo_processo_de_novo_nao_deixa_caso_solto(esc: Escritorio):
    reg(esc, esc.bruno, "cliente", nome="Célia Ramos")
    reg(esc, esc.bruno, "processo", numero=NUMERO, cliente="Célia Ramos")
    r = reg(esc, esc.bruno, "processo", numero=NUMERO, cliente="Célia Ramos")
    assert r["repetida"] and "já está na carteira" in r["mensagem"]
    assert len(itens(esc, "caso")) == 1 and len(itens(esc, "processo")) == 1


# ---------------------------------------------------------------- de quem é


def test_quem_cuida_do_cliente_vem_antes_da_oab(esc: Escritorio):
    advogados(esc, bruno="RN 2002")
    reg(esc, esc.ana, "cliente", nome="MARIA DE SOUZA", responsavel="Carla")
    chegou.validar(esc.banco, esc.dora, [achado(esc, provavel="MARIA DE SOUZA")], "prazo")
    [caso] = itens(esc, "caso")
    assert caso["campos"]["responsavel"] == esc.carla.pessoa_id
    assert caso["campos"]["participantes"] == [esc.bruno.pessoa_id]  # assinou: continua vendo
    assert "a_distribuir" not in caso["campos"]
    [p] = itens(esc, "prazo processual")
    assert p["campos"]["responsavel"] == esc.carla.pessoa_id


def test_uma_oab_so_decide_e_duas_perguntam(esc: Escritorio):
    advogados(esc, bruno="RN 2002")
    with db.leitura(esc.banco) as con:
        um = distribuicao.de_quem(con, esc.dora, None, ["RN 2002", "RN 9"])
    assert um == {"responsavel": esc.bruno.pessoa_id}
    advogados(esc, carla="RN 3003")
    with db.leitura(esc.banco) as con:
        dois = distribuicao.de_quem(con, esc.dora, None, ["RN 2002", "RN 3003"])
    assert dois["a_distribuir"] and dois["participantes"] == [esc.carla.pessoa_id]
    assert dois["responsavel"] == esc.bruno.pessoa_id  # provisório: nunca sem dono


def na_fila(esc: Escritorio) -> dict:
    with db.leitura(esc.banco) as con:
        [x] = distribuicao.fila(con, esc.dora)
    return x


def test_sem_ninguem_vai_para_a_fila_e_uma_resposta_resolve(esc: Escritorio):
    r = chegou.validar(esc.banco, esc.dora, [achado(esc, provavel="MARIA DE SOUZA")], "prazo")
    assert r["feitas"], r
    x = na_fila(esc)
    assert x["titulo"] == "MARIA DE SOUZA" and x["com"] == "Ana Lima" and x["vence"]
    assert distribuicao.fila.__doc__
    dito = markdown.a_decidir(a_decidir.ver(esc.banco, esc.dora))
    assert "De que advogado é?" in dito and x["id"] in dito
    with db.leitura(esc.banco) as con:
        assert distribuicao.fila(con, esc.bruno) == []
        assert "espera você dizer" in distribuicao.alertas(con, esc.dora)[0]
    r = a_decidir.responder(esc.banco, esc.dora, x["id"], "Bruno")
    assert "agora é com Bruno Costa: 1 processo, com 1 prazo" in r["mensagem"]
    [caso], [p] = itens(esc, "caso"), itens(esc, "prazo processual")
    assert caso["campos"]["responsavel"] == p["campos"]["responsavel"] == esc.bruno.pessoa_id
    assert "a_distribuir" not in caso["campos"]
    with db.leitura(esc.banco) as con:
        assert distribuicao.fila(con, esc.ana) == []
        # o próximo do mesmo cliente já nasce certo
        assert distribuicao.do_cliente(con, caso["campos"]["cliente"]) == esc.bruno.pessoa_id


def test_cliente_a_identificar_se_distribui_um_a_um(esc: Escritorio):
    chegou.validar(esc.banco, esc.dora, [achado(esc)], "prazo")
    x = na_fila(esc)
    assert x["id"].startswith("caso_") and minimo.A_IDENTIFICAR not in x["titulo"]
    distribuicao.distribuir(esc.banco, esc.dora, x["id"], "Bruno")
    [k] = itens(esc, "cliente")
    assert "responsavel" not in k["campos"]


def test_a_carteira_dita_numa_frase(esc: Escritorio):
    for nome in ("Célia Ramos", "Construtora Mar", "Célia Dantas"):
        reg(esc, esc.ana, "cliente", nome=nome)
    _, caso, _ = esc.caso_completo()
    r = distribuicao.clientes(esc.banco, esc.dora, "Célia Ramos, Construtora Mar", "Bruno")
    assert len(r["ids"]) == 2 and "Célia Ramos agora é com Bruno Costa" in r["mensagem"]
    # nome que serve a dois não escolhe sozinho, e nada se grava pela metade
    with pytest.raises(Invalido, match="pode ser"):
        distribuicao.clientes(esc.banco, esc.dora, "Construtora Mar, Célia", "Carla")
    donos = {x["titulo"]: x["campos"].get("responsavel") for x in itens(esc, "cliente")}
    assert donos["Construtora Mar"] == esc.bruno.pessoa_id and not donos["Célia Dantas"]
    # o que já tinha dono por escolha fica onde está, e isso é dito
    cliente = caderno.ler(esc.banco, esc.ana, caso["id"])["campos"]["cliente"]
    r = distribuicao.distribuir(esc.banco, esc.dora, cliente, "Carla")
    assert "1 caso segue com quem já cuidava" in r["mensagem"]
    assert distribuicao.clientes(esc.banco, esc.dora, "Bruno Costa", "Carla") is None


def test_quem_distribui_e_a_quem(esc: Escritorio):
    k = reg(esc, esc.ana, "cliente", nome="Célia Ramos")["id"]
    for quem in (esc.bruno, esc.eva, esc.caio):
        with pytest.raises(SemPermissao):
            distribuicao.distribuir(esc.banco, quem, k, "Bruno")
    with pytest.raises(Invalido, match="não responde por processo"):
        distribuicao.distribuir(esc.banco, esc.ana, k, "Eva")
    with pytest.raises(Exception, match="preenchido pelo sistema"):
        reg(esc, esc.ana, "caso", titulo="X", cliente=k, a_distribuir=True)


async def test_passar_pela_ia_diz_de_quem_e_o_cliente(esc: Escritorio):
    reg(esc, esc.ana, "cliente", nome="Célia Ramos")
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["dora"]) as c:
            r = await c.call_tool("passar", {"item": "Célia Ramos", "para": "Bruno"})
        assert "agora é com Bruno Costa" in str(r.content)


# ---------------------------------------------------------------- as voltas e as telas


def test_de_qualquer_um_se_chega_aos_outros(esc: Escritorio):
    cliente, _, processo = esc.caso_completo()
    reg(esc, esc.bruno, descricao="Réplica", processo=processo["id"], data_fatal=em(20))
    publicar(esc, processo, "Vista às partes.")
    base = views.gerar(esc.banco, esc.ana, "caixa")["url"].rsplit("/", 1)[0]
    with TestClient(criar_app(Config(banco=esc.banco, url_publica="http://127.0.0.1"))) as site:
        p = processo["id"]
        prazos = site.get(f"{base}/lista?tipo=prazo&cliente={cliente['id']}").text
        assert "Réplica" in prazos and f"processo={p}" in prazos
        # trocar de lista não perde o cliente
        assert f"tipo=publicacao&amp;cliente={cliente['id']}" in prazos
        processos = site.get(f"{base}/lista?tipo=processo&cliente={cliente['id']}").text
        assert f"tipo=prazo&amp;processo={p}" in processos
        assert "Vista às partes" in site.get(f"{base}/lista?tipo=publicacao&processo={p}").text
        assert "Réplica" in site.get(f"{base}/lista?tipo=prazo&processo={p}").text


def test_a_fila_na_tela(esc: Escritorio):
    chegou.validar(esc.banco, esc.dora, [achado(esc, provavel="MARIA DE SOUZA")], "prazo")
    base = views.gerar(esc.banco, esc.dora, "pendencias")["url"].rsplit("/", 1)[0]
    with TestClient(criar_app(Config(banco=esc.banco, url_publica="http://127.0.0.1"))) as site:
        pagina = site.get(f"{base}/pendencias").text
        assert "Distribuir: de que advogado é?" in pagina and "Bruno Costa</button>" in pagina
        corpo = {"id": na_fila(esc)["id"], "resposta": esc.bruno.pessoa_id}
        r = site.post(f"{base}/pendencias", json=corpo)
        assert "agora é com Bruno" in r.json()["mensagem"]
        assert "Distribuir:" not in site.get(f"{base}/pendencias").text


async def test_o_processo_da_ia_vem_com_o_numero_no_titulo(esc: Escritorio):
    reg(esc, esc.bruno, "cliente", nome="Célia Ramos")
    dados = {"tipo": "processo", "titulo": NUMERO, "campos": {"cliente": "Célia Ramos"}}
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            for _ in range(2):
                r = await c.call_tool("registrar", dados)
    assert "já está na carteira" in str(r.content)
    [p] = itens(esc, "processo")
    assert p["campos"]["numero"] == NUMERO
