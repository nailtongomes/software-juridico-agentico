"""Assentos, conferência no tribunal e o passado pelo número (R-491 a R-499)."""

import json
from datetime import timedelta
from urllib.parse import urlsplit

import httpx
import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient

from prumo import (
    agentes,
    assentos,
    caderno,
    captura,
    conexao,
    consultas,
    contagem,
    contexto,
    db,
    diario,
    escritorio,
    etiquetas,
    importacao,
    markdown,
    passado,
    pessoas,
    silencio,
    views,
    visitas,
)
from prumo.config import Config
from prumo.erros import Invalido, NaoEncontrado, SemPermissao
from prumo.main import criar_app
from prumo.relogio import hoje

NUMERO = "0801234-56.2025.8.20.0001"
TRECHO = "RÉU: BANCO EXEMPLO S.A."


@pytest.fixture
def site(esc: Escritorio):
    with TestClient(criar_app(Config(banco=esc.banco, url_publica="http://127.0.0.1"))) as c:
        yield c


def ler(esc: Escritorio, nota_id: str) -> dict:
    with db.leitura(esc.banco) as con:
        x = con.execute("SELECT campos_json FROM nota WHERE id = ?", (nota_id,)).fetchone()
    return json.loads(x["campos_json"])


def ocupar(esc: Escritorio, qual: str, ia: str = "Grok") -> str:
    r = assentos.ocupar(esc.banco, esc.ana, qual, ia, url_publica="http://127.0.0.1")
    return urlsplit(r["url"]).path


def outro_processo(esc: Escritorio, caso: dict, n: int) -> dict:
    corpo = f"{n:07d}{{:02d}}20258200001"
    dv = 98 - int(corpo.format(0)[:7] + "2025" + "820" + "0001" + "00") % 97
    numero = f"{n:07d}-{dv:02d}.2025.8.20.0001"
    return caderno.registrar(
        esc.banco, esc.bruno, "processo", {"numero": numero, "caso": caso["id"]}
    ) | {"numero": numero}


# ---------------------------------------------------------------- conferência no tribunal


def test_cada_processo_tem_o_dia_em_que_alguem_olhou(esc: Escritorio, monkeypatch):
    _, caso, processo = esc.caso_completo()
    with db.leitura(esc.banco) as con:
        [x] = visitas.todos(con, esc.bruno)
        # recém-cadastrado: entra na lista de quem vai olhar, mas não é aviso na tela
        assert x["atrasado"] and not x["avisar"] and x["porque"] == "nunca apareceu no diário"
        assert not any("tribunal" in c["texto"] for c in _chips(con, esc, caso))
    dia = hoje().isoformat()
    amanha = (hoje() + timedelta(days=1)).isoformat()
    with pytest.raises(Invalido):
        caderno.atualizar(esc.banco, esc.bruno, processo["id"], 1, {"conferido_em": amanha})
    caderno.atualizar(esc.banco, esc.bruno, processo["id"], 1, {"conferido_em": dia})
    with db.leitura(esc.banco) as con:
        assert visitas.resumo(con, esc.bruno) == {"processos": 1, "atrasados": 0}
        assert "olhado no tribunal hoje" in [c["texto"] for c in _chips(con, esc, caso)]
    texto = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, caso["id"]))
    assert "olhado no tribunal hoje" in texto
    assert "tribunal" not in markdown.contexto(
        contexto.contexto(esc.banco, esc.bruno, caso["id"], "cliente")
    )
    real = visitas.hoje()
    monkeypatch.setattr(visitas, "hoje", lambda: real + timedelta(days=16))
    with db.leitura(esc.banco) as con:
        [x] = visitas.atrasados(con, esc.bruno)  # nunca saiu no diário: 15 dias, e não 30
        assert (x["dias"], x["limite"]) == (16, 15)
        chip = next(c for c in _chips(con, esc, caso) if "tribunal" in c["texto"])
        assert chip["filtro"] == {"conferencia": "atrasada"} and chip["falta"]
    with db.leitura(esc.banco) as con:
        f = consultas.conferir(con, esc.bruno, {"tipo": "caso", "conferencia": "atrasada"})
        assert [i["id"] for i in consultas.rodar(con, esc.bruno, f)["itens"]] == [caso["id"]]
        assert "olhar no tribunal" in consultas.dizer(con, esc.bruno, f)


def _chips(con, esc, caso) -> list[dict]:
    return etiquetas.dos_casos(con, esc.bruno, [caso["id"]])[caso["id"]]["chips"]


def test_causa_propria_e_juizado_se_olham_mais_vezes(esc: Escritorio):
    cliente = caderno.registrar(esc.banco, esc.bruno, "cliente", {"nome": "Bruno Costa"})
    r = conexao.registrar(
        esc.banco,
        esc.bruno,
        "caso",
        campos={
            "titulo": "Bruno x Loja",
            "cliente": cliente["id"],
            "responsavel": esc.bruno.pessoa_id,
            "controlador": esc.dora.pessoa_id,
        },
    )
    assert not any("rocuração" in a for a in r.get("alertas", []))  # causa própria (R-497)
    caderno.registrar(esc.banco, esc.bruno, "processo", {"numero": NUMERO, "caso": r["id"]})
    with db.leitura(esc.banco) as con:
        [x] = visitas.todos(con, esc.bruno)
    assert (x["porque"], x["limite"]) == ("causa própria", 15)


def test_mexer_no_cadastro_nao_e_movimento(esc: Escritorio, monkeypatch):
    _, _, processo = esc.caso_completo()
    real = silencio.hoje()
    with db.transacao(esc.banco) as con:
        velho = (real - timedelta(days=100)).isoformat()
        con.execute("UPDATE nota SET criada_em = ?", (f"{velho}T10:00:00+00:00",))
    caderno.atualizar(esc.banco, esc.bruno, processo["id"], 1, {"classe": "Cumprimento"})
    with db.leitura(esc.banco) as con:
        assert len(silencio.calados(con, {"sobre": "processo", "n": 60}, "x")) == 1
    caderno.atualizar(esc.banco, esc.bruno, processo["id"], 2, {"conferido_em": real.isoformat()})
    with db.leitura(esc.banco) as con:
        assert silencio.calados(con, {"sobre": "processo", "n": 60}, "x") == []


# ---------------------------------------------------------------- assento Cadastro


def test_cadastro_sugere_e_o_socio_grava_o_lote(esc: Escritorio, site):
    _, caso, processo = esc.caso_completo()
    base = ocupar(esc, "cadastro")
    guia = site.get(base).text
    assert NUMERO in guia and "João da Silva" in guia and "parte_contraria" in guia
    assert "Trazer dados" not in guia  # só o trabalho do assento
    linhas = [
        {"processo": NUMERO, "polo": "ativo", "parte_contraria": "Banco Exemplo S.A."},
        {"processo": "0000000-00.2025.8.20.0001", "polo": "ativo", "trecho": TRECHO},
    ]
    r = site.post(f"{base}/cadastro", json={"linhas": linhas}).json()
    assert r["sugestoes"] == 0 and "trecho" in r["fora"][0]["motivo"]
    linhas[0]["trecho"] = TRECHO
    r = site.post(f"{base}/cadastro", json={"linhas": linhas}).json()
    assert (r["sugestoes"], len(r["fora"]), r["faltam"]) == (1, 1, 0)
    assert "polo" not in ler(esc, caso["id"])  # nada entra sem o ok
    [imp] = importacao.listar(esc.banco, esc.ana)
    d = importacao.ver(esc.banco, esc.ana, imp["id"])
    [s] = d["sugestoes"]
    assert (s["caso"], s["trecho"]) == ("Revisional FIES", TRECHO) and len(s["campos"]) == 2
    tela = site.get(f"{views.gerar(esc.banco, esc.ana, 'importacao')['caminho']}/{imp['id']}")
    assert TRECHO in tela.text and "data-tirar" in tela.text and "Padrões" not in tela.text
    importacao.gravar(esc.banco, esc.ana, imp["id"])
    c = ler(esc, caso["id"])
    assert (c["polo"], c["parte_contraria"]) == ("ativo", "Banco Exemplo S.A.")
    [cartao, _] = assentos.listar(esc.banco, esc.ana)
    assert (cartao["ia"], cartao["aceitas"], cartao["total"]) == ("Cadastro: Grok", 1, 1)
    # orgao e classe ainda faltam: volta à fila; o que já está preenchido não se troca
    with db.leitura(esc.banco) as con:
        assert assentos.sem_cadastro(con, esc.ana)[0]["falta"] == ["orgao", "classe"]
    r = site.post(f"{base}/cadastro", json={"linhas": linhas[:1]}).json()
    assert "preenchido" in r["fora"][0]["motivo"]
    importacao.desfazer(esc.banco, esc.ana, imp["id"])
    assert "polo" not in ler(esc, caso["id"])


def test_o_que_nao_achou_e_o_recusado_descansam(esc: Escritorio, site):
    _, caso, _ = esc.caso_completo()
    dois = outro_processo(esc, caso, 7)
    base = ocupar(esc, "cadastro")
    linhas = [
        {"processo": NUMERO, "nao_achei": "não há publicação"},
        {"processo": dois["numero"], "classe": "Apelação", "trecho": "Apelação Cível"},
    ]
    r = site.post(f"{base}/cadastro", json={"linhas": linhas}).json()
    assert (r["sugestoes"], r["nao_achados"], r["faltam"]) == (1, 1, 0)
    [imp] = importacao.listar(esc.banco, esc.ana)
    d = importacao.ajustar(esc.banco, esc.ana, imp["id"], None, {"tirar": [2]})
    d = importacao.ajustar(esc.banco, esc.ana, imp["id"], None, {"tirar": [1]})
    assert d["sugestoes"] == []
    caderno.registrar(
        esc.banco,
        esc.dora,
        "publicacao",
        {"processo": dois["id"], "data": hoje().isoformat(), "teor": TRECHO},
    )
    with db.leitura(esc.banco) as con:
        assert assentos.sem_cadastro(con, esc.ana) == []
        assert assentos.medida(con, assentos.listar(esc.banco, esc.ana)[0]["ia_id"])["total"] == 1


def test_o_assento_para_sozinho_quando_erra_muito(esc: Escritorio, site):
    _, caso, _ = esc.caso_completo()
    base = ocupar(esc, "cadastro")
    linhas = [
        {
            "processo": outro_processo(esc, caso, n)["numero"],
            "classe": "Classe",
            "trecho": "a classe é esta",
        }
        for n in range(1, 11)
    ]
    assert site.post(f"{base}/cadastro", json={"linhas": linhas}).json()["sugestoes"] == 10
    [imp] = importacao.listar(esc.banco, esc.ana)
    importacao.descartar(esc.banco, esc.ana, imp["id"])
    r = site.get(base)
    assert r.status_code == 403 and "parado" in r.text
    with db.leitura(esc.banco) as con:
        assert any("parou sozinho" in a for a in assentos.alertas(con, esc.ana))
        assert assentos.alertas(con, esc.bruno) == []
    cartao = assentos.listar(esc.banco, esc.ana)[0]
    assert cartao["parou"]
    agentes.renovar(esc.banco, esc.ana, cartao["ia_id"])


def test_sigiloso_e_sem_cliente_ficam_fora(esc: Escritorio, site):
    esc.caso_completo(sigiloso=True)
    for qual in assentos.ASSENTOS:
        assert NUMERO not in site.get(ocupar(esc, qual)).text


# ---------------------------------------------------------------- assento Tribunal


def test_tribunal_conta_tambem_quando_nao_ha_nada(esc: Escritorio, site):
    _, _, processo = esc.caso_completo()
    base = ocupar(esc, "tribunal")
    guia = site.get(base).text
    assert NUMERO in guia and "Não abra intimação" in guia and "movimentacoes" in guia
    mov = {"processo": NUMERO, "data": hoje().isoformat(), "texto": "Conclusos"}
    envio = {"sistema": "PJe TJRN", "assunto": "movimentacoes", "linhas": [mov]}
    assert site.post(f"{base}/dados", json={**envio, "ensaio": True}).json()["novos"] == 1
    assert site.post(f"{base}/dados", json=envio).json()["novos"] == 1
    r = site.post(f"{base}/visita", json={"situacao": "feita", "processos": [NUMERO, "123"]}).json()
    assert (r["olhados"], r["nao_conheco"], r["faltam"]) == (1, ["123"], 0)
    assert ler(esc, processo["id"])["conferido_em"] == hoje().isoformat()
    # conferir de novo no mesmo dia não enche o histórico
    site.post(f"{base}/visita", json={"situacao": "feita", "processos": [NUMERO]})
    with db.leitura(esc.banco) as con:
        assert [
            x["agente"]
            for x in con.execute("SELECT agente FROM evento WHERE acao = ?", (visitas.OLHOU,))
        ] == ["Tribunal: Grok"]
    assert "em dia" in site.get(base).text


# ---------------------------------------------------------------- a chave de um assento


def test_a_chave_do_assento_so_abre_o_trabalho_dele(esc: Escritorio, site):
    esc.caso_completo()
    base = ocupar(esc, "cadastro")
    clientes = {"sistema": "x", "assunto": "clientes", "linhas": [{"cliente.nome": "Zé"}]}
    assert site.post(f"{base}/dados", json=clientes).status_code == 403
    assert site.get(f"{base}/dados").status_code == 403
    assert site.post(f"{base}/visita", json={"situacao": "feita"}).status_code == 403
    assert site.post(f"{base}/sql", json={"sql": "SELECT 1"}).status_code == 403
    ia = assentos.listar(esc.banco, esc.ana)[0]["ia_id"]
    with pytest.raises(Invalido):
        agentes.mudar(esc.banco, esc.ana, ia, ["levar"], True, 50)
    # outra IA no assento: a chave da primeira fecha
    ocupar(esc, "cadastro", "Muse")
    assert site.get(base).status_code == 404
    assert assentos.listar(esc.banco, esc.ana)[0]["ia"] == "Cadastro: Muse"
    with pytest.raises(SemPermissao):
        assentos.ocupar(esc.banco, esc.bruno, "cadastro", "Grok")
    with pytest.raises(Invalido):
        assentos.ocupar(esc.banco, esc.ana, "padroes", "Grok")


def test_a_tela_oferece_o_trabalho_e_nao_a_permissao(esc: Escritorio, site):
    esc.caso_completo()
    tela = f"{views.gerar(esc.banco, esc.ana, 'equipe')['caminho']}/agentes"
    pagina = site.get(tela).text
    assert pagina.index("Cadastro") < pagina.index("Tribunal") < pagina.index("Outros agentes")
    r = site.post(f"{tela}/assento/tribunal", json={"qual": "Muse"}).json()
    assert "nunca me peça por aqui" in r["recado"] and "/agente/" in r["recado"]
    pagina = site.get(tela).text
    assert "Tribunal: Muse" in pagina and "ainda não veio" in pagina
    navegador = site.get(urlsplit(r["url"]).path, headers={"accept": "text/html"}).text
    assert "Entregar o lote" in navegador


def test_avisa_quando_a_ia_some(esc: Escritorio, monkeypatch):
    esc.caso_completo()
    ocupar(esc, "tribunal")
    with db.leitura(esc.banco) as con:
        assert assentos.alertas(con, esc.ana) == []
    real = assentos.hoje()
    monkeypatch.setattr(assentos, "hoje", lambda: real + timedelta(days=11))
    with db.leitura(esc.banco) as con:
        [a] = assentos.alertas(con, esc.ana)
    assert "não aparece desde" in a and "1 processo espera" in a


# ---------------------------------------------------------------- a IA da pessoa


def test_pegar_sem_id_mostra_a_fila_e_os_trabalhos(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    t = caderno.registrar(
        esc.banco,
        esc.dora,
        "tarefa",
        {"o_que": "Juntar extrato", "quem": esc.bruno.pessoa_id, "caso": caso["id"]},
    )
    texto = markdown.trabalho(assentos.pegar(esc.banco, esc.bruno))
    assert t["id"] in texto and "“cadastro”" in texto and "“tribunal”" in texto
    texto = markdown.trabalho(assentos.pegar(esc.banco, esc.bruno, "cadastro"))
    assert NUMERO in texto and "(versão 1)" in texto and caso["id"] in texto
    texto = markdown.trabalho(assentos.pegar(esc.banco, esc.bruno, "tribunal"))
    assert "ninguém olhou" in texto and "conferido_em" in texto
    assert "Juntar extrato" in markdown.trabalho(assentos.pegar(esc.banco, esc.bruno, t["id"]))
    texto = markdown.trabalho(assentos.pegar(esc.banco, esc.robo))
    assert "fila: 0" in texto and "Você também pode" not in texto


# ---------------------------------------------------------------- o passado, pelo número


def comunicacao(n: int, dia: str) -> dict:
    return {
        "id": n,
        "data_disponibilizacao": dia,
        "siglaTribunal": "TJRN",
        "tipoComunicacao": "Intimação",
        "nomeOrgao": "3ª VARA CÍVEL DE NATAL",
        "nomeClasse": "PROCEDIMENTO COMUM CÍVEL",
        "numeroprocessocommascara": NUMERO,
        "texto": f"Intime-se a parte autora para se manifestar, ato {n}.",
        "destinatarios": [
            {"nome": "JOÃO DA SILVA", "polo": "A"},
            {"nome": "BANCO EXEMPLO S.A.", "polo": "P"},
        ],
        "ativo": True,
    }


def test_o_cadastrado_a_mao_ganha_o_passado(esc: Escritorio):
    _, caso, processo = esc.caso_completo()
    with db.leitura(esc.banco) as con:
        assert not any(j["tipo"] == "processo" for j in captura.janelas(con))  # programa antigo
        [j] = [j for j in captura.janelas(con, True) if j["tipo"] == "processo"]
    itens = [
        comunicacao(1, (hoje() - timedelta(days=400)).isoformat()),
        comunicacao(2, hoje().isoformat()),
        {**comunicacao(3, "2025-01-01"), "numeroprocessocommascara": "1"},
    ]
    corpo = {"processo": j["processo"], "de": j["de"], "ate": j["ate"]}
    r = captura.receber(esc.banco, esc.dora, **corpo, itens=itens, total=3)
    assert (r["novas"], r["falhas"]) == (1, [])
    assert ler(esc, processo["id"])["orgao"] == "3ª VARA CÍVEL DE NATAL"
    c = ler(esc, caso["id"])
    assert c["polo"] == "ativo" and c["parte_contraria"] == "BANCO EXEMPLO S.A."
    with db.leitura(esc.banco) as con:
        [a] = con.execute("SELECT * FROM andamento").fetchall()
        assert a["texto"].startswith("Intimação: ") and a["fonte"] == "DJEN TJRN"
        assert passado.janelas(con) == []
    with pytest.raises(Invalido):  # uma vez só
        captura.receber(esc.banco, esc.dora, **corpo, itens=[], total=0)


def test_nao_achar_nada_tambem_se_anota(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    r = conexao.registrar(
        esc.banco,
        esc.bruno,
        "processo",
        campos={"numero": "0000007-19.2025.8.20.0001", "caso": ler(esc, processo["id"])["caso"]},
    )
    assert passado.AVISO in r["alertas"]
    passado.receber(esc.banco, NUMERO, [])
    with db.leitura(esc.banco) as con:
        assert NUMERO not in [x["numero"] for x in passado.faltam(con)]


def test_o_servidor_le_o_passado_por_ultimo(esc: Escritorio):
    esc.caso_completo()
    pedidos = []

    def cnj(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(dict(pedido.url.params))
        achou = [comunicacao(1, "2025-02-03")] if "numeroProcesso" in pedido.url.params else []
        return httpx.Response(200, json={"status": "success", "count": len(achou), "items": achou})

    leitor = diario.Cnj("https://cnj.example", httpx.MockTransport(cnj), lambda _: None)
    r = diario.coletar(esc.banco, leitor, tribunais="nenhum")
    assert r["falhas"] == [] and pedidos[-1]["numeroProcesso"] == "08012345620258200001"
    with db.leitura(esc.banco) as con:
        assert con.execute("SELECT count(*) AS n FROM andamento").fetchone()["n"] == 1
        assert con.execute("SELECT count(*) AS n FROM diario_fonte").fetchone()["n"] == 0


def test_publicacao_do_dia_nao_tira_a_vez_do_passado(esc: Escritorio):
    _, caso, processo = esc.caso_completo()
    caderno.registrar(
        esc.banco,
        esc.dora,
        "publicacao",
        {"processo": processo["id"], "data": hoje().isoformat(), "teor": "Intime-se."},
    )
    with db.leitura(esc.banco) as con:
        assert [x["numero"] for x in passado.faltam(con)] == [NUMERO]


# ---------------------------------------------------------------- atritos do uso real (issue 138)


def test_o_caso_com_o_numero_no_nome_nao_e_duvida(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    outro = caderno.registrar(
        esc.banco,
        esc.bruno,
        "caso",
        {
            "titulo": f"João ({NUMERO})",
            "cliente": ler(esc, caso["id"])["cliente"],
            "responsavel": esc.bruno.pessoa_id,
            "controlador": esc.dora.pessoa_id,
        },
    )
    processo = caderno.registrar(
        esc.banco,
        esc.bruno,
        "processo",
        {"numero": "0000007-19.2025.8.20.0001", "caso": outro["id"]},
    )
    caderno.atualizar(esc.banco, esc.bruno, outro["id"], 1, titulo="0000007-19.2025.8.20.0001")
    d = contexto.contexto(esc.banco, esc.bruno, "0000007-19.2025.8.20.0001")
    assert d["caso"]["id"] == outro["id"] and d["processos"][0]["id"] == processo["id"]


def test_montar_nao_repete_o_que_ja_foi_dito(esc: Escritorio):
    novo = [{"nome": "Rita Paz", "papel": "socio", "oab": "não advoga"}]
    antes = escritorio.montar_equipe(esc.banco, esc.ana, novo)
    assert any("Confirme." in a for a in antes["alertas"])
    r = escritorio.montar_equipe(esc.banco, esc.ana, novo, confirmar=True)
    assert not any("Confirme." in a or "Sem OAB" in a for a in r["alertas"])
    r = escritorio.montar_equipe(esc.banco, esc.ana, [{"nome": "Rita Paz", "papel": "socio"}])
    assert not any("Sem OAB" in a for a in r["alertas"])  # disse uma vez
    d = diario.situacao(esc.banco, esc.ana)
    assert "Rita Paz" not in d["sem_oab"] and "Ana Lima" in d["sem_oab"]
    with db.leitura(esc.banco) as con:
        assert len(pessoas.nao_advogam(con)) == 1


def test_conta_solta_usa_o_calendario_do_tribunal(esc: Escritorio):
    caderno.registrar(
        esc.banco,
        esc.dora,
        "feriado",
        {"nome": "Dia do TJ", "data": "2026-03-10", "tribunal": "TJRN"},
    )
    dizer = lambda **x: contagem.simular(  # noqa: E731
        esc.banco, esc.bruno, 5, "2026-03-04", **x
    )["opcoes"][0]
    sem, com = dizer(), dizer(tribunal="tjrn")
    assert com["data_fatal"] > sem["data_fatal"]
    with pytest.raises(Invalido):
        dizer(tribunal="tribunal da lua")
    _, _, processo = esc.caso_completo()
    with pytest.raises(Invalido):
        dizer(tribunal="TJRN", de=processo["id"])


def test_assento_que_nao_existe(esc: Escritorio):
    with pytest.raises(NaoEncontrado):
        assentos.pegar(esc.banco, esc.bruno, "tar_naoexist")


def test_publicacao_nova_reabre_cadastro_sem_prova(esc: Escritorio, site):
    _, _, processo = esc.caso_completo()
    base = ocupar(esc, "cadastro")
    dados = {"linhas": [{"processo": NUMERO, "nao_achei": "Sem prova"}]}
    assert site.post(base + "/cadastro", json=dados).json()["faltam"] == 0
    assert NUMERO not in site.get(base).text
    caderno.registrar(
        esc.banco,
        esc.dora,
        "publicacao",
        {"processo": processo["id"], "data": hoje().isoformat(), "teor": TRECHO},
    )
    guia = site.get(base).text
    assert NUMERO in guia and TRECHO in guia and "Publicação de None" not in guia
    assert site.post(base + "/cadastro", json=dados).json()["faltam"] == 0


def test_cadastro_simultaneo_gera_um_lote(esc: Escritorio, site):
    from concurrent.futures import ThreadPoolExecutor

    esc.caso_completo()
    base = ocupar(esc, "cadastro")
    dados = {
        "linhas": [{"processo": NUMERO, "parte_contraria": "Banco Exemplo S.A.", "trecho": TRECHO}]
    }

    def enviar(_):
        return site.post(base + "/cadastro", json=dados).json()["sugestoes"]

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(enviar, range(8))) == 1
    assert len(importacao.listar(esc.banco, esc.ana)) == 1
