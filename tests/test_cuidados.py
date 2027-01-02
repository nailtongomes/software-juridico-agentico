"""Avisar sem proibir: data sem expediente, agenda em choque e prazo mexido depois de vencer."""

import json

import pytest
from conftest import trazer
from fastmcp import Client
from fastmcp.exceptions import ToolError
from test_mcp import servir, texto

from prumo import (
    agenda,
    avisos,
    caderno,
    conexao,
    contagem,
    cuidados,
    db,
    demonstracao,
    fluxos,
    markdown,
    novidades,
    painel,
    trabalho,
    voltar,
)
from prumo.erros import Conflito

NOTA = {k: "Tudo certo, sem novidade." for k in conexao.PARTES_DA_NOTA}


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2027-03-10")  # quarta


def prazo(esc, fatal: str, quem=None, **extra) -> dict:
    if not hasattr(esc, "processo"):
        _, esc.caso, esc.processo = esc.caso_completo()
    campos = {
        "descricao": "Contestação",
        "processo": esc.processo["id"],
        "data_fatal": fatal,
        "responsavel": esc.bruno.pessoa_id,
        **extra,
    }
    return trazer(esc.banco, quem or esc.dora, "prazo", campos)


def vencido(esc, monkeypatch) -> dict:
    p = prazo(esc, "2027-03-09")
    for quem in (esc.ana, esc.bruno, esc.dora, esc.carla):
        conexao.marcar_visto(esc.banco, quem)
    return p


def mudar(esc, quem, p, **campos) -> dict:
    if "data_fatal" in campos:
        campos.setdefault("causa_da_data", "conta_refeita")
    versao = caderno.ler(esc.banco, quem, p["id"])["versao"]
    return caderno.atualizar(esc.banco, quem, p["id"], versao, campos)


def urgentes(esc, quem) -> list[dict]:
    with db.leitura(esc.banco) as con:
        return [n for n in avisos.novos(con, quem) if n["motivo"] == "mexeu_vencido"]


# ---------------------------------------------------------------- datas (R-346)


@pytest.mark.parametrize(
    "fatal, motivo, seguinte",
    [
        ("2027-03-14", "fim de semana", "15/03/2027"),
        ("2027-04-21", "feriado (Tiradentes)", "22/04/2027"),
        ("2027-03-26", "Sexta-feira Santa", "29/03/2027"),
        ("2027-12-28", "recesso", "21/01/2028"),
    ],
)
def test_data_fatal_sem_expediente_entra_e_avisa(esc, fatal, motivo, seguinte):
    r = prazo(esc, fatal)
    dito = " ".join(r["alertas"])
    assert motivo in dito and seguinte in dito
    nota = caderno.ler(esc.banco, esc.bruno, r["id"])
    assert nota["campos"]["data_fatal"] == fatal  # avisa, e não troca
    assert nota["historico"][0]["avisado"]
    assert "foi avisado" in markdown.nota(nota)


def test_dia_util_nao_avisa_e_o_feriado_do_escritorio_conta(esc):
    assert "sem expediente" not in " ".join(prazo(esc, "2027-03-19").get("alertas", []))
    caderno.registrar(
        esc.banco, esc.dora, "feriado", {"nome": "Aniversário da cidade", "data": "2027-03-23"}
    )
    p = prazo(esc, "2027-03-22", descricao="Outro")
    assert "Aniversário da cidade" in " ".join(
        mudar(esc, esc.bruno, p, data_fatal="2027-03-23")["alertas"]
    )


def test_data_que_ja_passou_nao_vira_alerta(esc):
    assert "sem expediente" not in " ".join(prazo(esc, "2027-03-07").get("alertas", []))


def test_data_interna_escolhida_em_dia_parado_avisa(esc):
    r = prazo(esc, "2027-03-17", data_interna="2027-03-14")
    assert "data de deixar pronto" in " ".join(r["alertas"])


# ------------------------------------------------------------ deixar pronto até, sugerida (R-02)


@pytest.mark.parametrize("hoje", ["2026-12-26", "2027-01-05", "2027-01-20"])
def test_data_interna_nunca_cai_no_recesso(monkeypatch, hoje):
    monkeypatch.setenv("PRUMO_HOJE", hoje)
    trt = contagem.suspensoes("TRT21")
    d = contagem.date.fromisoformat
    # 21 e 22/01/2027 suspensos na Justiça do Trabalho: o primeiro dia útil é a própria fatal
    assert contagem.interna(d("2027-01-25"), trt) == d("2027-01-25")
    assert contagem.interna(d("2027-01-27"), trt) == d("2027-01-25")
    assert contagem.interna(d("2027-01-22"), []) == d("2027-01-21")


def test_prazo_que_corre_no_recesso_se_prepara_no_recesso(monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2026-12-26")
    d = contagem.date.fromisoformat
    assert contagem.interna(d("2027-01-13"), []) == d("2027-01-11")


def test_carnaval_e_janeiro_nao_sao_chamados_de_seguros():
    import inspect

    assert "segura" not in inspect.getsource(contagem)


# ---------------------------------------------------------------- agenda (R-347)


def marcar(esc, quem, quando, **extra) -> dict:
    return caderno.registrar(
        esc.banco,
        quem,
        "compromisso",
        {"o_que": "Reunião", "quando": quando, "dono": esc.bruno.pessoa_id, **extra},
        titulo=f"Reunião {quando}",
    )


def test_dois_na_mesma_hora_diz_qual(esc):
    um = marcar(esc, esc.bruno, "2027-03-11T14:00")
    r = marcar(esc, esc.bruno, "2027-03-11T14:30")
    assert um["id"] in " ".join(r["alertas"]) and "14:00" in " ".join(r["alertas"])
    assert "alertas" not in marcar(esc, esc.bruno, "2027-03-11T16:00")
    # acaba às 14h: não choca
    assert "alertas" not in marcar(esc, esc.bruno, "2027-03-11T13:30", duracao_min=30)


def test_mover_confere_e_o_proprio_nao_conta(esc):
    marcar(esc, esc.bruno, "2027-03-11T14:00")
    r = marcar(esc, esc.bruno, "2027-03-12T14:00")
    assert "um em cima do outro" in " ".join(
        agenda.mover(esc.banco, esc.bruno, r["id"], "2027-03-11T14:30")["alertas"]
    )
    assert "alertas" not in agenda.mover(esc.banco, esc.bruno, r["id"], "2027-03-11T15:15")


def test_ausencia_fim_de_semana_e_recesso(esc):
    caderno.registrar(
        esc.banco,
        esc.bruno,
        "ausencia",
        {"pessoa": esc.bruno.pessoa_id, "inicio": "2027-03-15", "fim": "2027-03-17"},
    )
    assert "estará fora" in " ".join(marcar(esc, esc.bruno, "2027-03-16T10:00")["alertas"])
    assert "fim de semana" in " ".join(marcar(esc, esc.bruno, "2027-03-20T10:00")["alertas"])
    # reunião no recesso é comum; audiência, não
    assert "alertas" not in marcar(esc, esc.bruno, "2027-12-28T10:00")
    r = marcar(esc, esc.bruno, "2027-12-29T10:00", tipo="audiencia")
    assert "recesso" in " ".join(r["alertas"])


def test_o_que_nao_se_ve_so_aparece_como_ocupado(esc):
    _, caso, _ = esc.caso_completo(sigiloso=True)
    marcar(esc, esc.bruno, "2027-03-11T09:00", caso=caso["id"])
    dito = " ".join(marcar(esc, esc.dora, "2027-03-11T09:30").get("alertas", []))
    assert "09:00" not in dito  # sigiloso: nem que existe
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ve_tudo = 0 WHERE id = ?", (esc.eva.pessoa_id,))
    outro = esc.caso_completo()[1]
    x = marcar(esc, esc.bruno, "2027-03-11T17:00", caso=outro["id"])
    dito = " ".join(marcar(esc, esc.eva, "2027-03-11T17:30")["alertas"])
    assert "outro compromisso" in dito and x["id"] not in dito


def test_arrastar_confere_so_no_fim(esc):
    a = marcar(esc, esc.bruno, "2027-03-11T09:00")
    b = marcar(esc, esc.bruno, "2027-03-11T10:00")
    r = agenda.reorganizar(esc.banco, esc.bruno, "2027-03-11", [b["id"], a["id"]])
    assert "alertas" not in r


# ---------------------------------------------------------------- mexer depois de vencer (R-348)


def test_mudar_a_data_depois_de_vencer_avisa_com_urgencia(esc, monkeypatch):
    p = vencido(esc, monkeypatch)
    r = mudar(esc, esc.bruno, p, data_fatal="2027-03-19")
    dito = " ".join(r["alertas"])
    assert "venceu em 09/03/2027" in dito and "sem motivo" in dito
    (n,) = urgentes(esc, esc.dora)  # controla o caso
    assert "era 09/03/2027, ficou 19/03/2027, sem motivo" in n["trecho"]
    vistas = novidades.consultar(esc.banco, esc.dora)["avisos"]
    assert [x["urgente"] for x in vistas if x["id"] == p["id"]].count(True) >= 1
    assert not urgentes(esc, esc.ana) and not urgentes(esc, esc.carla)
    nota = markdown.nota(caderno.ler(esc.banco, esc.ana, p["id"]))
    assert "2027-03-09 → 2027-03-19" in nota and "depois de vencer" in nota and "sem motivo" in nota


def test_se_foi_quem_controla_os_socios_sabem(esc, monkeypatch):
    p = vencido(esc, monkeypatch)
    mudar(esc, esc.dora, p, data_fatal="2027-03-19")
    assert urgentes(esc, esc.ana) and not urgentes(esc, esc.dora)


def test_com_motivo_o_motivo_vai_junto(esc, monkeypatch):
    p = vencido(esc, monkeypatch)
    mudar(esc, esc.bruno, p, data_fatal="2027-03-19", motivo_da_data="Portaria suspendeu")
    assert "Portaria suspendeu" in urgentes(esc, esc.dora)[0]["trecho"]


def test_o_resto_que_importa_tambem_avisa(esc, monkeypatch):
    p = vencido(esc, monkeypatch)
    mudar(esc, esc.bruno, p, descricao="Outra coisa")
    assert "ficou" in urgentes(esc, esc.dora)[0]["trecho"]


def test_em_dia_ou_so_trabalhando_nele_nao_e_urgente(esc, monkeypatch):
    p = prazo(esc, "2027-03-17")
    mudar(esc, esc.bruno, p, data_fatal="2027-03-18", motivo_da_data="Contei errado")
    assert not urgentes(esc, esc.dora)
    v = prazo(esc, "2027-03-09", descricao="Réplica")
    trabalho.entregar(esc.banco, esc.bruno, v["id"], texto="Minuta da réplica.", nome="Réplica")
    assert not urgentes(esc, esc.dora)


def test_dispensar_vencido_avisa(esc, monkeypatch):
    p = vencido(esc, monkeypatch)
    trabalho.encerrar(esc.banco, esc.bruno, p["id"], "dispensado", "Houve acordo")
    assert "dispensado: Houve acordo" in urgentes(esc, esc.dora)[0]["trecho"]


def test_comprovante_que_so_veio_depois(esc, monkeypatch):
    p = vencido(esc, monkeypatch)
    trabalho.entregar(
        esc.banco,
        esc.bruno,
        p["id"],
        link="https://example.com/recibo",
        comprovante=True,
        protocolado_em="2027-03-08",
    )
    (n,) = urgentes(esc, esc.dora)
    assert "protocolo declarado em 08/03/2027, comprovante registrado em 10/03/2027" in n["trecho"]
    with db.leitura(esc.banco) as con:
        semana = {x["nome"]: x for x in painel._semana(con, esc.ana)}
    assert "1 com comprovante só depois" in semana["Prazos perdidos"]["nota"]
    assert semana["Prazos cumpridos"]["nota"] == "0 antes do último dia"  # não prova folga


def test_passar_vencido_avisa_dos_dois_lados(esc, monkeypatch):
    p = vencido(esc, monkeypatch)
    r = conexao.passar(esc.banco, esc.bruno, item=p["id"], para="Carla", **NOTA)
    assert "Já venceu" in " ".join(r["alertas"])
    conexao.passar(esc.banco, esc.bruno, confirmar=r["id"])
    assert "responsável era Bruno Costa, ficou Carla Dias" in urgentes(esc, esc.dora)[0]["trecho"]
    with db.leitura(esc.banco) as con:
        dela = " ".join(x["trecho"] for x in avisos.novos(con, esc.carla))
    assert "venceu em 09/03/2027 e segue aberto" in dela


def test_painel_do_socio_mostra_por_pessoa(esc, monkeypatch):
    p = vencido(esc, monkeypatch)
    mudar(esc, esc.bruno, p, data_fatal="2027-03-19")
    d = json.dumps(painel.ver(esc.banco, esc.ana), ensure_ascii=False)
    assert "Mexido depois de vencer" in d and "1 com a data mudada" in d


def test_a_marca_nao_volta_no_desfazer(esc, monkeypatch):
    p = vencido(esc, monkeypatch)
    mudar(esc, esc.bruno, p, data_fatal="2027-03-21")
    voltar.itens(esc.banco, esc.bruno, [p["id"]])
    campos = caderno.ler(esc.banco, esc.bruno, p["id"])["campos"]
    assert campos["data_fatal"] == "2027-03-09" and not any(c.startswith("_") for c in campos)


def test_vigiados_existem_no_tipo():
    from prumo import catalogo

    assert set(cuidados.VIGIADOS) <= set(catalogo.tipo("prazo").schema["properties"])


# ---------------------------------------------------------------- importação e demonstração


def test_a_planilha_junta_os_alertas_de_data_num_so(esc, monkeypatch):
    from test_importacao import PRAZOS, carteira, trazer

    monkeypatch.setenv("PRUMO_HOJE", "2026-03-10")
    carteira(esc)
    tabela = PRAZOS.replace("25/03/2026", "28/03/2026").replace("30/03/2026", "03/04/2026")
    d = trazer(esc, tabela, "prazos.csv")
    (dito,) = [x for x in d["resultado"]["alertas"] if "Data fatal em fim de semana" in x["texto"]]
    assert dito["linhas"] == 2 and "28/03/2026" in dito["texto"] and "03/04/2026" in dito["texto"]


@pytest.mark.parametrize("hoje", ["2026-12-26", "2027-01-10", "2027-03-13", "2027-03-10"])
def test_a_demonstracao_nasce_em_dia_de_forum(banco, monkeypatch, hoje):
    monkeypatch.setenv("PRUMO_HOJE", hoje)
    gente, _ = demonstracao.criar_equipe(banco)
    demonstracao.popular(banco, gente)
    with db.leitura(banco) as con:
        assert not con.execute(
            "SELECT count(*) FROM evento WHERE json_extract(antes_json, '$._avisou') IS NOT NULL"
        ).fetchone()[0]
        for x in con.execute(
            "SELECT json_extract(campos_json, '$.data_fatal') AS a, "
            "json_extract(campos_json, '$.data_interna') AS b, "
            "json_extract(campos_json, '$.data') AS c FROM nota "
            "WHERE tipo IN ('prazo', 'publicacao')"
        ):
            for d in filter(None, x):
                assert not cuidados.sem_expediente(contagem.date.fromisoformat(d), [])


# ---------------------------------------------------------------- menos chamadas perdidas (R-349)


def devolvida(esc) -> tuple[dict, dict]:
    _, caso, _ = esc.caso_completo()
    t = caderno.registrar(
        esc.banco,
        esc.bruno,
        "tarefa",
        {"o_que": "Minutar", "quem": esc.carla.pessoa_id, "caso": caso["id"]},
    )
    e = trabalho.entregar(esc.banco, esc.carla, t["id"], texto="Primeira versão.", nome="Minuta")
    trabalho.conferir(esc.banco, esc.bruno, e["id"], False, "Falta o pedido de custas")
    return t, e


def test_devolucao_e_urgente_para_quem_fez(esc):
    t, e = devolvida(esc)
    itens = novidades.consultar(esc.banco, esc.carla)["avisos"]
    (x,) = [x for x in itens if "devolv" in x["frase"].lower() and x["id"] == e["id"]]
    assert x["urgente"] and "custas" in x["texto"]
    # na caixa, só uma vez
    with db.leitura(esc.banco) as con:
        assert avisos.novos(con, esc.carla)
    inicio = conexao.onde_estamos(esc.banco, esc.carla)
    assert not [n for n in inicio["novidades"] if n["motivo"] == "devolvida"]
    trabalho.entregar(esc.banco, esc.carla, t["id"], texto="Segunda versão.", nome="Minuta 2")
    with db.leitura(esc.banco) as con:
        assert "devolvida" not in [n["motivo"] for n in avisos.novos(con, esc.carla)]


def test_conferir_a_versao_velha_aponta_a_nova(esc):
    t, velha = devolvida(esc)
    nova = trabalho.entregar(
        esc.banco, esc.carla, t["id"], texto="Segunda versão.", nome="Minuta 2"
    )
    with pytest.raises(Conflito) as erro:
        trabalho.conferir(esc.banco, esc.bruno, velha["id"], True)
    assert nova["id"] in erro.value.como_texto()


async def test_nome_parecido_de_parametro_e_nome_do_caso(esc):
    _, caso, _ = esc.caso_completo()
    caderno.registrar(
        esc.banco, esc.bruno, "tarefa", {"o_que": "Calcular a revisional", "caso": caso["id"]}
    )
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as c:
            lido = texto(await c.call_tool("ler", {"id": "revisional"}))
            assert caso["id"] in lido and "“revisional” é" in lido
            r = texto(await c.call_tool("passar", {"id": caso["id"], "para": "Carla", **NOTA}))
            assert "rascunho" in r.lower()
            with pytest.raises(ToolError, match="Não encontrei a nota"):  # chegou ao serviço
                await c.call_tool("conferir", {"id": "doc_00000000", "aprovado": True})
            with pytest.raises(ToolError, match="não existe aqui"):  # os dois: não adivinha
                await c.call_tool("conferir", {"id": "x", "certo": True, "aprovado": False})


def test_tarefa_do_fluxo_diz_qual_e_de_onde(esc):
    from test_fluxos import publicar

    _, _, processo = esc.caso_completo()
    fluxos.salvar(
        esc.banco,
        esc.dora,
        "réplica",
        passos=[{"o_que": "Avisar o cliente", "quem": "Carla"}],
        nome="Publicação nova",
        confirmar=True,
    )
    publicar(esc, processo)
    with db.leitura(esc.banco) as con:
        (n,) = [n for n in avisos.novos(con, esc.carla) if n["motivo"] == "tarefa"]
    assert "fluxo" in n["frase"].lower()
    assert "Publicação nova" in n["trecho"] and "a partir de" in n["trecho"]


def test_encerrar_caso_com_prazo_correndo_avisa(esc):
    p = prazo(esc, "2027-03-22")
    n = caderno.ler(esc.banco, esc.bruno, esc.caso["id"])
    r = caderno.atualizar(
        esc.banco, esc.bruno, esc.caso["id"], n["versao"], {"situacao": "encerrado"}
    )
    dito = " ".join(r["alertas"])
    assert f"prazo correndo: Contestação, 22/03/2027 ({p['id']})" in dito
    assert p["id"] in str(conexao.onde_estamos(esc.banco, esc.bruno))  # e não some da agenda

    n = caderno.ler(esc.banco, esc.bruno, esc.processo["id"])
    campos = {"situacao": "arquivado"}
    r = caderno.atualizar(esc.banco, esc.bruno, esc.processo["id"], n["versao"], campos)
    assert "prazo correndo" in " ".join(r["alertas"])


def test_encerrar_caso_sem_prazo_nao_fala_em_prazo(esc):
    _, caso, _ = esc.caso_completo()
    n = caderno.ler(esc.banco, esc.bruno, caso["id"])
    r = caderno.atualizar(esc.banco, esc.bruno, caso["id"], n["versao"], {"situacao": "encerrado"})
    assert "prazo correndo" not in " ".join(r.get("alertas", []))


# ---------------------------------------------------------- prazo antigo só por importação (R-580)


def test_prazo_ja_vencido_nao_se_digita(esc):
    from prumo import central_prazos, chegou
    from prumo.erros import Invalido

    _, caso, processo = esc.caso_completo()
    campos = {"descricao": "Réplica", "processo": processo["id"], "responsavel": "Bruno"}
    for fatal in ("2027-03-09", "2020-01-01"):
        with pytest.raises(Invalido, match="já passou"):
            caderno.registrar(esc.banco, esc.ana, "prazo", {**campos, "data_fatal": fatal})
    for tipo, vinculo in (("prazo", "processo"), ("tarefa", "caso")):
        alvo = {"processo": processo["id"], "caso": caso["id"]}[vinculo]
        pedido = central_prazos.Pedido(
            tipo=tipo, descricao="Réplica", data="2020-01-01", quem=esc.ana.pessoa_id,
            **{vinculo: alvo},
        )  # fmt: skip
        with pytest.raises(Invalido, match="já passou"):
            central_prazos.executar(esc.banco, esc.ana, pedido)
    # o de hoje entra
    caderno.registrar(esc.banco, esc.ana, "prazo", {**campos, "data_fatal": "2027-03-10"})
    # a publicação lida tarde entra, e diz alto: recusar seria esconder
    pub = chegou.registrar_publicacao(
        esc.banco, esc.ana, campos={"processo": processo["id"], "teor": "Intime-se para réplica.",
                                    "data": "2027-02-01"},
    )  # fmt: skip
    r = chegou.triar(esc.banco, esc.ana, pub["id"], "prazo",
                     {"descricao": "Réplica", "data_fatal": "2027-03-01"})  # fmt: skip
    assert "data fatal já passou" in " ".join(r["alertas"])


def test_corrigir_para_uma_data_passada_avisa(esc):
    p = prazo(esc, "2027-03-17")
    r = mudar(esc, esc.ana, p, data_fatal="2027-03-08", data_interna="2027-03-08")
    assert "data fatal já passou" in " ".join(r["alertas"])
