"""O mesmo ato pelo aviso do tribunal e pelo diário (R-206) e as opções de data (R-205)."""

import httpx
import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir, texto

from pauta import (
    agenda,
    caderno,
    chegou,
    conexao,
    contagem,
    db,
    fechamento,
    markdown,
    triagem,
    views,
)
from pauta.config import Config
from pauta.erros import Conflito, EstadoProtegido, Invalido, JaExiste
from pauta.main import criar_app

N = "0801234-56.2025.8.20.0001"
LIMINAR = (
    f"Processo {N}. Defiro a tutela de urgência para suspender a cobrança das parcelas vencidas do "
    "contrato discutido. Intime-se a parte ré para cumprir em 5 dias."
)
AUDIENCIA = f"Processo {N}. Designo audiência de conciliação para 10/06/2026, às 14h30, na sala 2."


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-12")


def pub(esc, teor=LIMINAR, data="2026-03-12", fonte="push PJe", quem=None, **mais):
    campos = {"teor": teor, "data": data, "fonte": fonte, **mais}
    return chegou.registrar_publicacao(esc.banco, quem or esc.dora, campos)


def fila(esc, quem=None):
    return conexao.onde_estamos(esc.banco, quem or esc.dora)["chegou"]


def campos(esc, ident):
    return caderno.ler(esc.banco, esc.ana, ident)["campos"]


# ---------------------------------------------------------------- os três cenários da issue 31


@pytest.mark.parametrize("primeiro", ["push", "diario"])
def test_push_e_diario_viram_uma_com_as_duas_fontes(esc, primeiro):
    esc.caso_completo()
    completo = LIMINAR + " Publique-se. Registre-se."
    push = {"data": "2026-03-11", "fonte": "push PJe"}
    djen = {"teor": completo, "data": "2026-03-12", "fonte": "DJEN"}
    ordem = [push, djen] if primeiro == "push" else [djen, push]
    a = pub(esc, **ordem[0])
    b = pub(esc, **ordem[1])
    assert b["id"] == a["id"] and "duas" in b["mensagem"]
    (x,) = fila(esc)
    assert sorted(x["fontes"]) == ["DJEN", "push PJe"] and not x["data_incerta"]
    c = campos(esc, a["id"])
    assert (c["teor"], c["data"], c["fonte"]) == (completo, "2026-03-12", "DJEN")
    assert c["evidencias"][0]["teor"] == LIMINAR and c["evidencias"][0]["data"] == "2026-03-11"


def test_dois_atos_no_mesmo_dia_ficam_separados(esc):
    esc.caso_completo()
    pub(esc)
    r = pub(esc, AUDIENCIA, fonte="DJEN")
    assert len(fila(esc)) == 2 and not campos(esc, r["id"]).get("possivel_igual")


def test_parecida_fica_marcada_e_a_pessoa_decide(esc):
    esc.caso_completo()
    a = pub(esc, f"Processo {N}. Expedida intimação.")
    b = pub(esc, fonte="DJEN")
    assert any("Pode ser o mesmo ato" in x for x in b["alertas"]) and len(fila(esc)) == 2
    assert any(x["possivel_igual"] == a["id"] for x in fila(esc))
    r = chegou.triar(esc.banco, esc.dora, b["id"], "juntar")
    assert r["id"] == a["id"] and len(fila(esc)) == 1
    c = campos(esc, a["id"])
    assert c["fonte"] == "DJEN" and c["teor"] == LIMINAR and not c.get("data_incerta")
    # e dá para voltar atrás: a outra volta para a fila
    chegou.triar(esc.banco, esc.dora, a["id"], "separar")
    assert len(fila(esc)) == 2


def test_sao_diferentes(esc):
    esc.caso_completo()
    pub(esc, f"Processo {N}. Expedida intimação.")
    b = pub(esc, fonte="DJEN")
    chegou.triar(esc.banco, esc.dora, b["id"], "separar")
    assert len(fila(esc)) == 2 and not any(x["possivel_igual"] for x in fila(esc))
    with pytest.raises(Conflito):
        chegou.triar(esc.banco, esc.dora, b["id"], "separar")


def test_nao_junta_longe_no_tempo_nem_com_prazo_diferente(esc):
    esc.caso_completo()
    pub(esc, data="2026-03-04")
    pub(esc, LIMINAR.replace("5 dias", "15 dias"), data="2026-03-04", fonte="DJEN")
    pub(esc, fonte="DJEN")
    assert len(fila(esc)) == 3


def test_quem_informa_nao_finge_a_uniao(esc):
    with pytest.raises(EstadoProtegido):
        pub(esc, evidencias=[{"fonte": "DJEN"}])


def test_diario_corrige_a_data_e_avisa_quem_tem_o_prazo(esc):
    esc.caso_completo()
    a = pub(esc, data="2026-03-11")
    assert any("a confirmar" in x for x in a["alertas"])
    quer = {"descricao": "Cumprir liminar", "dias": 5}
    p = chegou.triar(esc.banco, esc.dora, a["id"], "prazo", quer)
    assert campos(esc, p["id"])["memoria_calculo"].startswith("Data a confirmar")
    r = pub(esc, fonte="DJEN")
    assert any("data oficial" in x for x in r["alertas"])
    novidades = conexao.onde_estamos(esc.banco, esc.bruno)["novidades"]
    assert any("outra data" in str(n) for n in novidades)


# ---------------------------------------------------------------- as opções de data


def test_o_texto_vira_opcoes_e_nada_e_gravado(esc):
    esc.caso_completo()
    a = pub(esc, f"Processo {N}. Manifestem-se em 10 dias, em dobro.", fonte="DJEN")
    d = contagem.simular(esc.banco, esc.bruno, de=a["id"])
    assert [x["leitura"] for x in d["opcoes"]] == [
        "10 dias úteis, em dobro",
        "10 dias úteis, sem o dobro",
    ]
    for x in d["opcoes"]:
        assert "2026-03-12" < x["data_inicial"] <= x["data_interna"] < x["data_fatal"]
    assert d["opcoes"][0]["data_fatal"] > d["opcoes"][1]["data_fatal"]
    assert len(fila(esc)) == 1

    legal = pub(esc, f"Processo {N}. Apresente contestação no prazo legal.", fonte="DJEN")
    (x,) = contagem.simular(esc.banco, esc.bruno, de=legal["id"])["opcoes"]
    assert x["dias"] is None and "data_fatal" not in x  # não adivinha


def test_no_criminal_a_duvida_vira_duas_opcoes(esc):
    _, _, processo = esc.caso_completo()
    v = caderno.ler(esc.banco, esc.bruno, processo["id"])["versao"]
    caderno.atualizar(esc.banco, esc.bruno, processo["id"], v, {"classe": "Ação Penal"})
    a = pub(esc, f"Processo {N}. Apresente alegações finais em 5 dias.", fonte="DJEN")
    d = contagem.simular(esc.banco, esc.bruno, de=a["id"])
    assert [x["leitura"] for x in d["opcoes"]] == ["5 dias corridos", "5 dias úteis"]


@pytest.mark.parametrize("qual", ["inicial", "interna", "fatal", None])
def test_a_pessoa_escolhe_com_qual_data_trabalhar(esc, qual, monkeypatch):
    esc.caso_completo()
    a = pub(esc, LIMINAR.replace("5 dias", "15 dias"), fonte="DJEN")
    quer = {"descricao": "Contestação", "dias": 15}
    if qual:
        quer["trabalhar_com"] = qual
    p = chegou.triar(esc.banco, esc.dora, a["id"], "prazo", quer)["id"]
    c = campos(esc, p)
    certa = c[f"data_{qual or 'interna'}"]
    assert c["situacao"] == "cadastrado"  # outra pessoa ainda confere
    (x,) = conexao.onde_estamos(esc.banco, esc.bruno)["meus_prazos"]
    assert x["interna"] == certa and x["data"] == c["data_fatal"]

    dias = agenda.listar(esc.banco, esc.bruno, dias=31)["dias"]
    marcas = {e["marca"] for d in dias for e in d["prazos"]}
    outras = {"fatal": set(), "inicial": {"interna", "inicial"}}.get(qual, {"interna"})
    assert marcas == {"fatal", *outras}  # a fatal sempre à vista

    # no Fechar o dia, só cobra na data que ela escolheu
    def cobra(em):
        monkeypatch.setenv("PAUTA_HOJE", em)
        with db.leitura(esc.banco) as con:
            return [i["id"] for i in fechamento.para_fechar(con, esc.bruno)["itens"]]

    assert (p in cobra(c["data_inicial"])) == (qual == "inicial")
    assert p in cobra(certa)


def test_comecou_o_trabalho_vale_a_interna():
    c = {
        "data_inicial": "2026-03-16",
        "data_interna": "2026-03-30",
        "data_fatal": "2026-04-02",
        "trabalhar_com": "inicial",
        "situacao": "conferido",
    }
    assert contagem.data_de_trabalho(c) == "2026-03-16"
    assert contagem.data_de_trabalho({**c, "situacao": "em_andamento"}) == "2026-03-30"


def test_inicial_depois_da_interna_e_recusada(esc):
    esc.caso_completo()
    a = pub(esc, fonte="DJEN")
    quer = {"descricao": "X", "dias": 15, "data_inicial": "2026-12-01"}
    with pytest.raises(Invalido):
        chegou.triar(esc.banco, esc.dora, a["id"], "prazo", quer)


async def test_pela_ia_e_pela_tela(esc):
    esc.caso_completo()
    pub(esc, f"Processo {N}. Expedida intimação.")
    b = pub(esc, fonte="DJEN")
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["dora"]) as dora:
            r = texto(await dora.call_tool("contar_prazo", {"de": b["id"]}))
            assert "Providências iniciais" in r and "se não houver feriado" in r
            assert "possível repetida de" in texto(await dora.call_tool("onde_estamos"))
        base = url.removesuffix("/mcp")
        link = views.gerar(esc.banco, esc.dora, "caixa", url_publica=base)["url"]
        t = "/".join(link.split("/")[:5])
        pagina = httpx.get(f"{t}/chegou").text
        assert "Parece repetida" in pagina and "É a mesma" in pagina
        assert 'data-dias="5"' in pagina and "Só veio pelo aviso" in pagina
        r = httpx.post(f"{t}/contar", json={"id": b["id"], "campos": {"dias": 5}}).json()
        assert set(r["dias_ditos"]) == {"inicial", "interna", "fatal"}
        r = httpx.post(f"{t}/triar", json={"id": b["id"], "destino": "juntar"})
        assert r.status_code == 200 and "Juntas" in r.json()["mensagem"]
    assert triagem.PADRAO.dados["versao"] == 1


# ---------------------------------------------------------------- duas iguais, um aviso (issue 54)


def djen(dia):
    return {"disponibilizada_em": dia, "data": None, "fonte": "DJEN"}


def push(dia):
    return {"data": dia, "fonte": "push PJe"}


@pytest.mark.parametrize(
    "ordem",
    [
        [push("2026-03-10"), djen("2026-03-09"), djen("2026-03-10")],  # some com a do dia 9 (1.0.0)
        [push("2026-03-09"), push("2026-03-10"), djen("2026-03-09"), djen("2026-03-10")],
        [djen("2026-03-09"), djen("2026-03-10"), push("2026-03-09"), push("2026-03-10")],
        [djen("2026-03-09"), push("2026-03-09"), push("2026-03-10"), djen("2026-03-10")],
        [push("2026-03-10"), djen("2026-03-10"), djen("2026-03-09")],
    ],
)
def test_duas_iguais_sao_duas_em_qualquer_ordem_do_aviso(esc, ordem):
    esc.caso_completo()
    for x in ordem:
        pub(esc, **x)
    na_fila = [campos(esc, x["id"]) for x in fila(esc)]
    assert sorted(c["data"] for c in na_fila) == ["2026-03-10", "2026-03-11"]
    assert all(c["fonte"] == "DJEN" and not c.get("data_incerta") for c in na_fila)


def test_o_aviso_vai_para_a_do_mesmo_dia(esc):
    esc.caso_completo()
    a, b = pub(esc, **djen("2026-03-09")), pub(esc, **djen("2026-03-10"))
    assert pub(esc, **push("2026-03-10"))["id"] == b["id"]
    assert pub(esc, **push("2026-03-09"))["id"] == a["id"]


def test_no_empate_a_pessoa_escolhe(esc):
    esc.caso_completo()
    a = pub(esc, data="2026-03-10", fonte="DJEN")
    b = pub(esc, **djen("2026-03-10"))
    c = pub(esc, **push("2026-03-10"))
    (dito,) = [x for x in c["alertas"] if "iguais" in x]
    assert a["id"] in dito and b["id"] in dito and len(fila(esc)) == 3
    na_caixa = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.dora), "X")
    assert f"`{a['id']}` ou 11/03/2026 `{b['id']}`? pergunte" in na_caixa
    web = TestClient(criar_app(Config(banco=esc.banco, url_publica="http://localhost")))
    tela = web.get(views.gerar(esc.banco, esc.dora, "chegou")["caminho"]).text
    assert "De qual destas é este aviso?" in tela
    assert f'data-com="{a["id"]}"' in tela and f'data-com="{b["id"]}"' in tela
    r = chegou.triar(esc.banco, esc.dora, c["id"], "juntar", {"com": a["id"]})
    assert r["id"] == a["id"] and len(fila(esc)) == 2


def test_texto_curto_e_identico_no_mesmo_dia_e_o_mesmo_ato(esc):
    esc.caso_completo()
    a = pub(esc, f"Processo {N}. Cite-se.")
    assert pub(esc, f"Processo {N}. Cite-se.", fonte="DJEN")["id"] == a["id"]


def test_sem_processo_so_o_texto_longo_e_identico_junta(esc):
    longo = LIMINAR.replace(f"Processo {N}. ", "")
    a = pub(esc, longo)
    assert pub(esc, longo, fonte="DJEN")["id"] == a["id"]
    pub(esc, "Intime-se.")
    pub(esc, "Intime-se.", fonte="DJEN")
    assert len(fila(esc)) == 3


def test_aviso_descartado_nao_segura_o_diario(esc):
    esc.caso_completo()
    a = pub(esc)
    chegou.triar(esc.banco, esc.dora, a["id"], "descartar", motivo="espero sair no diário")
    assert pub(esc, fonte="DJEN")["id"] != a["id"] and len(fila(esc)) == 1


def test_a_particular_de_um_colega_nao_recusa_a_da_equipe(esc):
    esc.caso_completo()
    dados = {"teor": LIMINAR, "data": "2026-03-12", "fonte": "DJEN"}
    chegou.registrar_publicacao(esc.banco, esc.bruno, dados, visibilidade="privado")
    pub(esc, fonte="DJEN")
    assert len(fila(esc)) == 1


def test_a_recusa_ensina_a_registrar_a_de_outro_dia(esc):
    esc.caso_completo()
    pub(esc, fonte="DJEN")
    with pytest.raises(JaExiste) as e:
        pub(esc, fonte="DJEN")
    assert "disponibilizada_em" in e.value.proximo_passo
    pub(esc, **djen("2026-03-12"))
    assert len(fila(esc)) == 2


def test_o_mesmo_aviso_de_novo_nao_vira_outra(esc):
    esc.caso_completo()
    pub(esc, **push("2026-03-09"))
    pub(esc, **djen("2026-03-09"))  # a data oficial é outra: 10
    for de_novo in (push("2026-03-09"), djen("2026-03-09")):
        with pytest.raises(JaExiste):
            pub(esc, **de_novo)
    assert len(fila(esc)) == 1
