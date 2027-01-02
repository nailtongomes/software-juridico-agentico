"""A esteira: chega classificada, uma pessoa valida, e só então vira prazo (R-453 a R-460)."""

import json
import time
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from test_diario import Falso, item, oab
from test_limites import encher

from prumo import (
    agenda,
    caderno,
    captura,
    chegou,
    conexao,
    contagem,
    correio,
    db,
    diario,
    escritorio,
    esteira,
    fluxos,
    leitura_sql,
    markdown,
    pessoas,
    textos,
    trabalho,
    views,
    voltar,
)
from prumo.config import Config
from prumo.erros import Conflito, Invalido, SemPermissao
from prumo.main import criar_app
from prumo.relogio import FUSO, hoje

REPLICA = "Intime-se a parte autora para, no prazo de 15 dias, apresentar réplica."


def publicar(esc: Escritorio, processo, teor=REPLICA, dias=0, **mais) -> str:
    campos = {"teor": teor, "data": str(hoje() - timedelta(days=dias)), **mais}
    if processo:
        campos["processo"] = processo["id"]
    return chegou.registrar_publicacao(esc.banco, esc.dora, campos)["id"]


def na_tela(ator):
    """Na tela, quem clica é a própria pessoa."""
    return replace(ator, via="tela")


def ver(esc: Escritorio, quem=None) -> dict:
    return {x["id"]: x for m in montes(esc, quem).values() for x in m}


def montes(esc: Escritorio, quem=None) -> dict:
    return chegou.ver_esteira(esc.banco, quem or esc.dora)["montes"]


def prazos(esc: Escritorio) -> list[dict]:
    return caderno.buscar(esc.banco, esc.ana, tipo="prazo processual", limite=100)["itens"]


def ler(esc: Escritorio, nota_id: str) -> dict:
    return caderno.ler(esc.banco, esc.ana, nota_id)["campos"]


# ---------------------------------------------------------------- os três montes


@pytest.mark.parametrize(
    ("teor", "monte", "porque"),
    [
        (REPLICA, "com_voce", ""),
        ("Intimem-se as partes para, em 10 dias, especificar provas.", "com_voce", ""),
        ("Intime-se o réu para, no prazo de 15 dias, contestar.", "duvida", "a outra parte"),
        ("Intime-se o perito para, no prazo de 10 dias, entregar o laudo.", "duvida", "perito"),
        ("Intime-se o apelado para contrarrazões em 15 dias.", "duvida", "recurso"),
        ("Cite-se o réu para contestar no prazo legal.", "duvida", "prazo legal"),
        ("Intime-se a parte autora em 48 horas para pagar.", "duvida", "horas"),
        (
            "SENTENÇA. Ante o exposto, julgo procedente o pedido. Prazo de 15 dias.",
            "duvida",
            "recurso",
        ),
        (
            "Designo audiência de instrução para 10/03/2099, às 14h.",
            "duvida",
            "audiência",
        ),
        ("Certifico a juntada do aviso de recebimento.", "ciencia", ""),
        ("Ficam as partes cientes da sentença de id 123.", "duvida", "está no processo"),
    ],
)
def test_em_que_monte_cai(esc: Escritorio, teor, monte, porque):
    _, _, processo = esc.caso_completo(polo="ativo")
    i = publicar(esc, processo, teor)
    x = ver(esc)[i]
    assert (x["monte"], porque in x["porque"]) == (monte, True), x["porque"]
    assert x["monte"] != "duvida" or x["porque"], i
    assert x["monte"] != "com_voce" or len(x["opcoes"]) == 1
    assert prazos(esc) == []  # nada entra na agenda sozinho


def test_fora_da_carteira_e_lado_desconhecido_sao_duvida(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    i = publicar(esc, processo)
    x = ver(esc)[i]
    assert x["monte"] == "duvida" and "`polo`" in x["porque"]
    i = publicar(esc, None, "Intime-se em 5 dias.")
    x = ver(esc)[i]
    assert "não está na carteira" in x["porque"]


def test_achada_so_pelo_processo_pergunta_se_e_conosco(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    teor = "Intime-se para, em 10 dias, juntar os documentos."
    i = publicar(esc, processo, teor)
    x = ver(esc)[i]
    assert x["monte"] == "com_voce" and x["o_que"] == "Juntar documentos"
    with db.transacao(esc.banco) as con:
        con.execute(
            "UPDATE nota SET campos_json = json_set(campos_json, '$.achada_por', "
            "'processo da carteira') WHERE id = ?",
            (x["id"],),
        )
    assert "sem o nome de um advogado" in ver(esc)[x["id"]]["porque"]


def test_a_data_ja_passou_e_duvida(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    i = publicar(esc, processo, dias=60)
    x = ver(esc)[i]
    assert x["monte"] == "duvida" and "já passou" in x["porque"]


# ---------------------------------------------------------------- validar


def test_valida_em_bloco_e_nasce_conferido(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    ids = [
        publicar(esc, processo, REPLICA),
        publicar(esc, processo, "Intimem-se as partes para, em 10 dias, especificar provas."),
    ]
    vistas = {i: ver(esc)[i]["provavel"] for i in ids}
    r = chegou.validar(esc.banco, na_tela(esc.dora), ids, "prazo", "", vistas)
    assert "2 prazos na agenda" in r["mensagem"] and not r["ficaram"]
    dito = markdown.validadas(r)
    assert "Réplica" in dito and "Bruno Costa" in dito
    for p in prazos(esc):
        c = p["campos"]
        assert c["situacao"] == "conferido" and c["validado_por"] == esc.dora.pessoa_id
        assert c["data_fatal"] == vistas[c["publicacao"]] and c["responsavel"]
    assert not any(montes(esc).values())
    assert "sem destino" not in str(conexao.onde_estamos(esc.banco, esc.dora)["alertas"])


def test_no_bloco_so_entra_o_que_ainda_e_daquele_monte(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    certa = publicar(esc, processo, REPLICA)
    outra = publicar(esc, processo, "SENTENÇA. Julgo procedente o pedido.")
    mudou = publicar(esc, processo, "Intimem-se as partes para, em 10 dias, especificar provas.")
    ids = [certa, outra, mudou, certa]
    r = chegou.validar(esc.banco, na_tela(esc.dora), ids, "prazo", "", {mudou: "2020-01-01"})
    assert [x["origem"] for x in r["feitas"]] == [certa]
    ficou = {x["id"]: x["porque"] for x in r["ficaram"]}
    assert "Dúvida" in ficou[outra] and "A data mudou" in ficou[mudou]
    assert ler(esc, mudou)["destino"] == "nova" and len(prazos(esc)) == 1  # desfez só aquela
    # alguém passou na frente
    r = chegou.validar(esc.banco, na_tela(esc.ana), [certa], "prazo")
    assert not r["feitas"] and "Já tem destino" in r["ficaram"][0]["porque"]


def test_bloco_tem_limite_e_precisa_de_quem_decide(esc: Escritorio):
    with pytest.raises(Invalido, match="1 a 20"):
        chegou.validar(esc.banco, esc.dora, [f"pub_{n}" for n in range(21)], "prazo")
    with pytest.raises(Invalido, match="Em bloco"):
        chegou.validar(esc.banco, esc.dora, ["pub_1"], "descartar")
    with pytest.raises(SemPermissao):
        chegou.validar(esc.banco, esc.robo, ["pub_1"], "ciencia")


def test_ciencia_em_bloco_guarda_quem_e_por_que(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    ids = [publicar(esc, processo, f"Certifico a juntada do AR de número {n}.") for n in (1, 2)]
    chegou.validar(esc.banco, esc.dora, ids, "ciencia")
    c = ler(esc, ids[0])
    assert c["destino"] == "ciencia_sem_providencia" and "andamento" in c["motivo"]


def test_da_duvida_a_pessoa_escolhe_e_outra_confere(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    teor = "Intime-se a parte autora para, em 5 dias, emendar, e em 15 dias, juntar documentos."
    i = publicar(esc, processo, teor)
    x = ver(esc)[i]
    assert x["monte"] == "duvida" and "2 datas" in x["porque"]
    with pytest.raises(Invalido, match="Qual data") as erro:
        chegou.triar(esc.banco, na_tela(esc.bruno), i, "prazo")
    assert "`escolha`" in erro.value.como_texto()
    with pytest.raises(Conflito, match="As datas mudaram"):
        chegou.triar(
            esc.banco, na_tela(esc.bruno), i, "prazo", {"escolha": 1, "vista": "2020-01-01"}
        )
    r = chegou.triar(esc.banco, na_tela(esc.bruno), i, "prazo", {"escolha": 2})
    assert "Falta outra pessoa conferir" in r["mensagem"]
    assert r["data_fatal"] == x["opcoes"][1]["data_fatal"]
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.bruno, r["id"], True)
    trabalho.conferir(esc.banco, esc.dora, r["id"], True)


def test_ninguem_assina_a_validacao_por_fora(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    campos = {
        "descricao": "Réplica",
        "processo": processo["id"],
        "responsavel": "Bruno",
        "data_fatal": str(hoje() + timedelta(days=9)),
        "validado_por": "Ana Silva",
    }
    with pytest.raises(Exception, match="validado_por"):
        caderno.registrar(esc.banco, esc.bruno, "prazo", campos)


# ---------------------------------------------------------------- os fluxos


def test_o_fluxo_so_abre_os_outros_passos_quando_alguem_valida(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    passos = [
        {"o_que": "Replicar", "prazo": True, "quem": "Carla Dias"},
        {"o_que": "Minuta", "antes_do_fatal": 3},
    ]
    fluxos.salvar(esc.banco, esc.ana, "réplica", passos=passos, confirmar=True)
    i = publicar(esc, processo)
    assert prazos(esc) == [] and not caderno.buscar(esc.banco, esc.ana, tipo="tarefa")["itens"]
    assert ver(esc)[i]["o_que"] == "Replicar"
    r = chegou.validar(esc.banco, esc.dora, [i], "prazo")
    (p,) = prazos(esc)
    assert "Replicar" in p["titulo"] and r["feitas"][0]["responsavel"] == "Carla Dias"
    (t,) = caderno.buscar(esc.banco, esc.ana, tipo="tarefa")["itens"]
    assert t["titulo"] == "Minuta" and t["campos"]["origem"] == p["id"]
    assert t["campos"]["ate_quando"] < p["campos"]["data_fatal"]


def test_so_ciencia_nao_abre_nada_do_fluxo(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    passos = [{"o_que": "Replicar", "prazo": True}, {"o_que": "Minuta", "antes_do_fatal": 3}]
    fluxos.salvar(esc.banco, esc.dora, "réplica", passos=passos, confirmar=True)
    chegou.triar(esc.banco, esc.dora, publicar(esc, processo), "ciencia", {}, "Já respondida.")
    assert prazos(esc) == [] and not caderno.buscar(esc.banco, esc.ana, tipo="tarefa")["itens"]


# ---------------------------------------------------------------- mais de uma IA (R-454)


def outra_ia(esc: Escritorio):
    """As duas com a triagem ligada; devolve a segunda."""
    nomes = (esc.robo.nome, "Segunda IA")
    gente = [
        {
            "nome": n,
            "papel": "ia",
            "triagem": True,
            "responsavel": "Bruno",
            "faz": "Lê o que chega.",
        }
        for n in nomes
    ]
    escritorio.montar_equipe(esc.banco, esc.ana, gente, confirmar=True)
    with db.leitura(esc.banco) as con:
        quem = next(p for p in pessoas.listar(con) if p["nome"] == "Segunda IA")
    return pessoas.autenticar(esc.banco, pessoas.criar_token(esc.banco, quem["id"]), "ia")


def test_ias_que_discordam_levam_para_a_duvida(esc: Escritorio):
    segunda = outra_ia(esc)
    _, _, processo = esc.caso_completo(polo="ativo")
    i = publicar(esc, processo)
    assert i in ver(esc, esc.robo)
    chegou.triar(esc.banco, esc.robo, i, "prazo", {"dias": 15}, "É réplica.")
    assert i not in ver(esc, esc.robo) and i in ver(esc, segunda)  # cada uma olha uma vez
    assert ver(esc)[i]["monte"] == "com_voce"  # concordou com a regra
    chegou.triar(esc.banco, segunda, i, "ciencia", {}, "Já foi apresentada.")
    x = ver(esc)[i]
    assert x["monte"] == "duvida" and "não concordam" in x["porque"] and "Segunda IA" in x["porque"]
    assert prazos(esc) == [] and ler(esc, i)["destino"] == "nova"


def test_dias_que_a_ia_disse_viram_opcao_e_nao_decisao(esc: Escritorio):
    outra_ia(esc)
    _, _, processo = esc.caso_completo(polo="ativo")
    i = publicar(esc, processo, "SENTENÇA. Julgo improcedente o pedido.")
    chegou.triar(
        esc.banco, esc.robo, i, "prazo", {"dias": 15, "descricao": "Apelação"}, "Perdemos."
    )
    x = ver(esc)[i]
    assert x["monte"] == "duvida" and x["o_que"] == "Apelação"
    assert "diz Agente do Escritório" in x["opcoes"][-1]["leitura"]
    r = chegou.triar(esc.banco, esc.bruno, i, "prazo", {"escolha": 2})
    assert "Apelação" in r["mensagem"] and "sugestoes" not in ler(esc, i)


# ---------------------------------------------------------------- a conta do dia (R-457)


def test_a_conta_fecha_e_diz_a_repetida(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    saiu = {"data_disponibilizacao": str(hoje())}
    itens = [
        item(1, "Intime-se em 5 dias.", **saiu),
        item(2, "Juntem-se aos autos os documentos.", **saiu),
    ]
    itens.append(item(4, "h", **saiu))
    diario.coletar(esc.banco, Falso({"2002": itens}).cnj())
    itens.append(
        item(3, "Juntem-se aos autos os documentos.", **saiu)
    )  # o mesmo texto e dia, com outro código
    r = diario.coletar(esc.banco, Falso({"2002": itens}).cnj())
    assert r["novas"] == 1
    with db.leitura(esc.banco) as con:
        (nova,) = [x for x in chegou.pendentes(con, esc.dora) if x.get("possivel_igual")]
    chegou.triar(esc.banco, esc.dora, nova["id"], "juntar")
    d = chegou.ver_esteira(esc.banco, esc.dora)
    (hoje_,) = d["conta"]
    assert hoje_["lidas"] == 4 and hoje_["validar"] == 2
    assert hoje_["repetidas"] == 1 and hoje_["conferir"] == 1 and not hoje_["perdidas"]
    assert d["repetidas"][0]["id"] and "Repetidas" in markdown.ver_esteira(d)
    assert "lidas =" in markdown.diario(captura.situacao(esc.banco, esc.dora))
    assert not chegou.ver_esteira(esc.banco, esc.bruno)["conta"]  # é de quem controla


def test_publicacao_que_some_da_esteira_vira_alarme(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    i = publicar(esc, processo)
    with db.transacao(esc.banco) as con:
        assert esteira.alertas(con) == []
        con.execute("UPDATE nota SET arquivada = 1 WHERE id = ?", (i,))
    alertas = conexao.onde_estamos(esc.banco, esc.dora)["alertas"]
    assert any("não fecha" in a and "comunica.pje.jus.br" in a for a in alertas)


def test_diario_que_nao_gravou_falha_em_vez_de_calar(esc: Escritorio, monkeypatch):
    oab(esc, esc.bruno, "RN 2002")
    monkeypatch.setattr(diario, "_guardar_uma", lambda *a: True)
    cnj = Falso({"2002": [item(1, "Intime-se.", data_disponibilizacao=str(hoje()))]}).cnj()
    r = diario.coletar(esc.banco, cnj)
    assert any("não ficaram gravadas" in f for f in r["falhas"])


def test_a_juntada_conta_como_repetida(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    with db.transacao(esc.banco) as con:
        for n, fonte in enumerate(("DJEN", "e-mail do tribunal")):
            r = chegou.registrar_publicacao_em(
                con,
                esc.dora,
                {
                    "teor": REPLICA + " " * n,
                    "data": str(hoje()),
                    "fonte": fonte,
                    "processo": processo["id"],
                },
            )
            con.execute(
                "INSERT INTO publicacao_externa (codigo, nota_id, achada_por, lida_em, dia, "
                "porque) VALUES (?, ?, 'x', '', ?, ?)",
                (str(n), r["id"], str(hoje()), "repetida" if r.get("juntou") else None),
            )
        (d,) = esteira.conta(con, str(hoje()))
        assert (d["lidas"], d["validar"], d["repetidas"]) == (2, 1, 1)


# ---------------------------------------------------------------- parada (R-456)


@pytest.mark.parametrize(
    ("entrou", "agora", "passou"),
    [
        ("2026-03-06", "2026-03-08", False),  # sexta: no domingo ainda não
        ("2026-03-06", "2026-03-09", True),  # na segunda, sim
        ("2026-03-10", "2026-03-10", False),
        ("2026-03-10", "2026-03-11", True),
    ],
)
def test_um_dia_util_sem_validar(monkeypatch, entrou, agora, passou):
    monkeypatch.setattr(esteira, "hoje", lambda: date.fromisoformat(agora))
    assert esteira.atrasada(date.fromisoformat(entrou)) is passou


def test_parada_vira_alarme_com_a_data_provavel(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    i = publicar(esc, processo)
    fatal = ver(esc)[i]["provavel"]
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE nota SET criada_em = '2020-01-06T10:00:00+00:00' WHERE id = ?", (i,))
    for quem in (esc.dora, esc.bruno, esc.ana):
        (a,) = [
            x for x in conexao.onde_estamos(esc.banco, quem)["alertas"] if "espera destino" in x
        ]
        assert contagem.dizer(fatal) in a and "espera destino há mais de um dia útil" in a
    dados = conexao.onde_estamos(esc.banco, esc.bruno)
    with db.leitura(esc.banco) as con:
        _, texto = correio.escrever_resumo(con, Config(_env_file=None), dados, "https://x")
    assert "ATENÇÃO" in texto and contagem.dizer(fatal) in texto and "Revisional" not in texto


# ---------------------------------------------------------------- nunca recusa, e fica leve


def test_com_tudo_cheio_a_publicacao_e_o_prazo_entram(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    encher(esc, 1.4)  # além da reserva: agenda e tarefa já não entram
    longa = REPLICA + " Cumpra-se com urgência." * 4_000
    i = publicar(esc, processo, longa)
    chegou.triar(esc.banco, esc.dora, i, "prazo", {"dias": 15})
    assert len(prazos(esc)) == 1


def test_texto_antigo_fica_comprimido_e_volta_inteiro(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    longo = "Certifico a juntada. " + "O autor sustenta a tese da supressio. " * 200 + "FIM"
    i = publicar(esc, processo, longo, dias=200)
    nova = publicar(esc, processo, longo.replace("autor", "réu"), dias=300)  # ninguém tratou
    chegou.triar(esc.banco, esc.dora, i, "ciencia", {}, "Só juntada.")
    assert textos.comprimir(esc.banco) == 1 and textos.comprimir(esc.banco) == 0
    with db.leitura(esc.banco) as con:
        guardado = json.loads(
            con.execute("SELECT campos_json FROM nota WHERE id = ?", (i,)).fetchone()[0]
        )
        sql = "SELECT teor FROM publicacao WHERE length(teor) > 5000"
        assert len(leitura_sql.perguntar(con, esc.ana, sql)["linhas"]) == 2
    assert len(guardado["teor"]) < 700 and ler(esc, nova)["teor"].endswith("FIM")
    assert ler(esc, i)["teor"] == longo
    achadas = caderno.buscar(esc.banco, esc.ana, "supressio", tipo="publicacao")["itens"]
    assert i in {x["id"] for x in achadas}  # a busca continua no texto todo
    v = caderno.ler(esc.banco, esc.ana, i)["versao"]
    caderno.atualizar(esc.banco, esc.dora, i, v, {"link": "https://exemplo.com/ar"})
    with db.leitura(esc.banco) as con:
        assert not con.execute("SELECT 1 FROM texto_guardado").fetchone()
    assert ler(esc, i)["teor"] == longo


def test_uma_manha_de_quinhentas_cabe_na_tela(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    with db.transacao(esc.banco) as con:
        for n in range(500):
            teor = f"Ato {n}. {REPLICA if n % 2 else 'Certifico a juntada.'} " + f"peça {n} " * 200
            dia = str(hoje() - timedelta(days=n % 5))
            campos = {"teor": teor, "data": dia, "processo": processo["id"], "fonte": f"F{n}"}
            caderno.registrar_em(con, esc.dora, "publicacao", campos, avisar=False)
    comeco = time.perf_counter()
    d = chegou.ver_esteira(esc.banco, esc.dora)
    levou = time.perf_counter() - comeco
    assert sum(len(x) for x in d["montes"].values()) == 500
    assert len(markdown.ver_esteira(d)) < 60_000
    assert levou < 8, levou


# ---------------------------------------------------------------- a tela


def test_validar_pela_tela(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    i = publicar(esc, processo)
    duvida = publicar(esc, processo, "Intime-se o autor em 5 dias, e o réu em 15 dias.")
    site = TestClient(criar_app(Config(banco=esc.banco, _env_file=None)))
    link = views.gerar(esc.banco, esc.dora, "chegou")["caminho"]
    html = site.get(link).text
    assert "É com você" in html and "Colocar na agenda" in html and "Por que está em dúvida" in html
    assert "A conta dos últimos dias" in html and 'data-escolha="2"' in html
    base = link.removesuffix("/chegou")
    vista = ver(esc)[i]["provavel"]
    pedido = {"destino": "prazo", "itens": [{"id": i, "data": vista}, {"id": duvida, "data": ""}]}
    r = site.post(f"{base}/validar", json=pedido).json()
    assert len(r["feitas"]) == 1 and "1 não" in r["mensagem"]
    assert "É com você" not in site.get(link).text


# ---------------------------------------------------------------- quem vem de antes (0039)


def test_prazo_que_ninguem_escolheu_volta_para_a_esteira(tmp_path, monkeypatch):
    banco, todas = tmp_path / "prumo.db", db._migracoes()
    monkeypatch.setattr(db, "_migracoes", lambda: [m for m in todas if m[0] < 39])
    db.migrar(banco)
    nova = {"teor": "Intime-se.", "data": "2026-03-02", "destino": "nova"}
    proposto = {"publicacao": "b1", "opcoes": [{"data_fatal": "x"}], "situacao": "cadastrado"}
    tarefa = {"origem": "p1", "situacao": "a_fazer"}
    notas = (
        ("b1", "publicacao", nova),
        ("b2", "publicacao", {**nova, "destino": "virou_prazo"}),
        ("p1", "prazo", proposto),
        ("p2", "prazo", {**proposto, "publicacao": "b2"}),
        ("t1", "tarefa", tarefa),
        ("t2", "tarefa", {**tarefa, "situacao": "feito"}),
    )
    with db.transacao(banco) as con:
        con.execute(
            "INSERT INTO pessoa (id, nome, papel, criada_em) VALUES ('p', 'A', 'socio', '')"
        )
        for i, tipo, c in notas:
            con.execute(
                "INSERT INTO nota (id, tipo, titulo, dono_id, origem, campos_json, versao, "
                "criada_em, atualizada_em) VALUES (?, ?, 'x', 'p', 't', ?, 1, '2026', '2026')",
                (i, tipo, json.dumps(c)),
            )
        for codigo, nota, por in (
            ("1", "b1", "OAB RN 1"),
            ("2", None, "OAB RN 1"),
            ("3", None, "sem texto: 0800"),
            ("4", None, "histórico OAB RN 1"),
        ):
            con.execute(
                "INSERT INTO publicacao_externa VALUES (?, ?, ?, '2026')", (codigo, nota, por)
            )
    monkeypatch.setattr(db, "_migracoes", lambda: todas)
    db.migrar(banco)
    with db.leitura(banco) as con:
        fora = {x["id"] for x in con.execute("SELECT id FROM nota WHERE arquivada = 1")}
        assert fora == {"p1", "t1"}  # o que alguém fez, ou validou, fica
        assert "opcoes" not in str(con.execute("SELECT * FROM nota WHERE id = 'p2'").fetchone()[4])
        porque = [x["porque"] for x in con.execute("SELECT * FROM publicacao_externa")]
        assert porque == [None, "repetida", "vazia", "historico"]
        nomes = {x["nome"] for x in con.execute("SELECT nome FROM fluxo")}
        assert nomes == {"Preparo do recurso"}


# ---------------------------------------------------------------- servidor leve (R-460)


def test_por_padrao_o_servidor_nao_baixa_cadernos_nem_historico(esc: Escritorio, monkeypatch):
    monkeypatch.setenv("PRUMO_HOJE", "2027-03-10")  # quarta: no fim de semana não há caderno
    oab(esc, esc.bruno, "RN 2002")
    esc.caso_completo()
    cfg = Config(banco=esc.banco, _env_file=None)
    assert Config(banco=esc.banco, diario_tribunais="", _env_file=None).diario_tribunais == (
        "computador"
    )
    captura.pedir_historico(esc.banco, esc.dora)
    falso = Falso()
    robo = captura.Robo(
        esc.banco,
        falso.cnj(),
        "00:00",
        cfg.diario_tribunais,
        lambda m: None,
        cfg.diario_historico,
    )
    robo.passo(datetime.now(FUSO))
    assert falso.pedidos and not any("/caderno/" in str(p.url) for p in falso.pedidos)
    por_oab = [p for p in falso.pedidos if "numeroOab" in p.url.params]
    assert len(por_oab) == 1  # uma OAB, uma pergunta: sem os 5 anos
    assert len(falso.pedidos) == 2  # e o passado do processo cadastrado à mão (R-495)
    with db.leitura(esc.banco) as con:  # o computador do escritório continua sabendo o que ler
        assert captura.procura(con, cfg.diario_tribunais)["cadernos"]
    assert len(diario.alvos(db.conectar(esc.banco), "carteira")["tribunais"]) == 1


# ---------------------------------------------------------------- a IA cadastra, valida e desfaz

DUAS_DATAS = "Intime-se a parte autora para, em 5 dias, emendar, e em 15 dias, juntar documentos."
SENTENCA = "SENTENÇA. Julgo procedente o pedido."
LEGAL = "Manifeste-se o autor em réplica no prazo legal."


def test_pela_ia_a_duvida_tambem_entra_pela_data_mais_proxima(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    clara, duas, sem_dias, andamento = (
        publicar(esc, processo, t)
        for t in (REPLICA, DUAS_DATAS, LEGAL, "Certifico a juntada do AR.")
    )
    antes = ver(esc)
    r = chegou.validar(esc.banco, esc.dora, [clara, duas, sem_dias, andamento], "prazo")
    assert len(r["feitas"]) == 4 and not r["ficaram"]
    de = {p["campos"]["publicacao"]: p["campos"] for p in prazos(esc)}
    assert all(c["situacao"] == "cadastrado" and not c.get("validado_por") for c in de.values())
    assert de[clara]["a_validar"] == esteira.CLARA and "2 datas" in de[duas]["a_validar"]
    assert de[duas]["data_fatal"] == antes[duas]["opcoes"][0]["data_fatal"]
    # sem dias no texto: os 5 que a lei dá, e nunca fora da agenda
    cinco = contagem.simular(esc.banco, esc.dora, 5, de=sem_dias)["opcoes"][0]["data_fatal"]
    assert de[sem_dias]["data_fatal"] == cinco
    assert "A confirmar: há 2 datas possíveis" in markdown.validadas(r)
    assert "Contei 5 dias" in de[sem_dias]["a_validar"]
    dito = markdown.ver_esteira(chegou.ver_esteira(esc.banco, esc.dora))
    assert "Já na agenda, a validar: 4" in dito and "Nenhuma sem destino" in dito


def test_quem_cadastrou_pela_ia_valida_varios(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    ids = [publicar(esc, processo, t) for t in (REPLICA, SENTENCA)]
    chegou.validar(esc.banco, esc.bruno, ids, "prazo")
    with pytest.raises(SemPermissao):  # quem não cadastrou nem responde por ele, não
        trabalho.conferir(esc.banco, esc.carla, prazos(esc)[0]["id"], True)
    feitos = [p["id"] for p in prazos(esc)]
    assert {x["id"] for x in trabalho.para_conferir(*_com(esc, esc.bruno))} == set(feitos)
    r = trabalho.conferir_varios(esc.banco, esc.bruno, [*feitos, ids[0]])
    assert "2 datas conferidas" in r["mensagem"] and [x["id"] for x in r["ficaram"]] == [ids[0]]
    for i in feitos:
        c = ler(esc, i)
        assert c["situacao"] == "conferido" and c["validado_por"] == esc.bruno.pessoa_id
        assert "a_validar" not in c
    # e a validação também se desfaz: volta a esperar
    r = voltar.itens(esc.banco, esc.bruno, feitos)
    assert len(r["voltam"]) == 2 and ler(esc, feitos[0])["a_validar"]


def _com(esc: Escritorio, ator):
    return db.conectar(esc.banco), ator


def test_simular_mostra_e_nao_grava(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    ids = [publicar(esc, processo, t) for t in (REPLICA, DUAS_DATAS)]
    r = chegou.validar(esc.banco, esc.dora, ids, "prazo", simular=True)
    assert r["mensagem"].startswith("Simulação") and [x["id"] for x in r["feitas"]] == ids
    um = chegou.triar(esc.banco, esc.dora, ids[1], "prazo", {"escolha": 2}, simular=True)
    assert um["mensagem"].startswith("Simulação") and um["id"] == ids[1]
    assert prazos(esc) == [] and len(ver(esc)) == 2


def test_desfazer_em_lote_devolve_a_publicacao_e_tira_o_que_abriu(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    passos = [{"o_que": "Replicar", "prazo": True}, {"o_que": "Minuta", "antes_do_fatal": 3}]
    fluxos.salvar(esc.banco, esc.ana, "réplica", passos=passos, confirmar=True)
    a, b = publicar(esc, processo), publicar(esc, processo, "Certifico a juntada do AR.")
    chegou.validar(esc.banco, esc.dora, [a], "prazo")
    chegou.validar(esc.banco, esc.dora, [b], "ciencia")
    r = voltar.itens(esc.banco, esc.dora, [a, b, "prz_nada"])
    assert len(r["voltam"]) == 2 and [x["id"] for x in r["ficam"]] == ["prz_nada"]
    assert prazos(esc) == [] and not caderno.buscar(esc.banco, esc.ana, tipo="tarefa")["itens"]
    assert {ler(esc, i)["destino"] for i in (a, b)} == {"nova"}
    assert "voltou para cá" in ver(esc)[a]["porque"]  # e nenhuma volta para “Só ciência”
    with pytest.raises(Conflito, match="à espera de destino"):
        voltar.itens(esc.banco, esc.dora, [a])
    # quem tinha o prazo fica sabendo, e de novo o fluxo abre com o prazo certo
    assert "tirou da sua agenda" in str(conexao.onde_estamos(esc.banco, esc.bruno)["recados"])
    chegou.validar(esc.banco, esc.dora, [a], "prazo")
    assert [t["titulo"] for t in caderno.buscar(esc.banco, esc.ana, tipo="tarefa")["itens"]] == [
        "Minuta"
    ]


def test_desfazer_so_o_que_e_seu_e_ainda_esta_aberto(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    i = publicar(esc, processo)
    p = chegou.triar(esc.banco, esc.dora, i, "prazo")["id"]
    with pytest.raises(SemPermissao, match="outra pessoa"):
        voltar.itens(esc.banco, esc.bruno, [p])
    trabalho.encerrar(esc.banco, esc.ana, p, "dispensado", "o cliente desistiu")
    with pytest.raises(Conflito):
        voltar.itens(esc.banco, esc.dora, [i])
    assert ler(esc, i)["destino"] == "virou_prazo"


def test_desfazer_o_periodo_tambem_devolve_a_publicacao(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    i = publicar(esc, processo)
    comeco = datetime.now(FUSO).isoformat(timespec="seconds")
    chegou.validar(esc.banco, esc.bruno, [i], "prazo")
    r = voltar.desfazer(esc.banco, esc.bruno, f"Bruno Costa desde {comeco}")
    (p,) = prazos(esc)
    assert not r["gravado"]
    r = voltar.desfazer(esc.banco, esc.bruno, f"Bruno Costa desde {comeco}", True)
    assert (
        not {x["id"] for x in r["ficam"]} & {i, p["id"]}
        and prazos(esc) == []
        and ler(esc, i)["destino"] == "nova"
    )


def test_nao_esta_certo_volta_para_a_duvida_com_o_motivo(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    i = publicar(esc, processo)
    p = chegou.triar(esc.banco, esc.bruno, i, "prazo")["id"]
    r = trabalho.conferir(esc.banco, esc.bruno, p, False, "É do réu")
    assert r["id"] == i and "É do réu" in ver(esc)[i]["porque"]


def test_a_data_posta_na_duvida_muda_sem_pedir_causa(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    i = publicar(esc, processo, DUAS_DATAS)
    p = chegou.triar(esc.banco, esc.bruno, i, "prazo")["id"]
    n = caderno.ler(esc.banco, esc.bruno, p)
    outra = str(hoje() + timedelta(days=60))
    caderno.atualizar(esc.banco, esc.bruno, p, n["versao"], {"data_fatal": outra})
    assert ler(esc, p)["data_fatal"] == outra and ler(esc, p)["a_validar"]


def test_a_publicacao_sem_destino_aparece_na_agenda(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    i = publicar(esc, processo, SENTENCA)
    publicar(esc, processo, "Certifico a juntada do AR.")  # só ciência não enche a agenda
    x = ver(esc)[i]
    for quem in (esc.dora, esc.bruno):
        dia = date.fromisoformat(x["provavel"])
        d = agenda.listar(esc.banco, quem, inicio=dia.isoformat())
        itens = [p for y in d["dias"] for p in y["prazos"]]
        assert [p["id"] for p in itens] == [i]
        assert "PUBLICAÇÃO SEM DESTINO" in markdown.agenda(d)
    chegou.triar(esc.banco, esc.dora, i, "ciencia", {}, "sem recurso, o cliente ganhou")
    d = agenda.listar(esc.banco, esc.dora, inicio=x["provavel"])
    assert not [p for y in d["dias"] for p in y["prazos"]]


def test_prazo_da_ia_sem_validar_um_dia_util_vira_alarme(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    p = chegou.triar(esc.banco, esc.dora, publicar(esc, processo), "prazo")["id"]
    assert "que a IA cadastrou" not in str(conexao.onde_estamos(esc.banco, esc.bruno)["alertas"])
    with db.transacao(esc.banco) as con:
        antes = (datetime.now(FUSO) - timedelta(days=9)).isoformat(timespec="seconds")
        con.execute("UPDATE nota SET criada_em = ? WHERE id = ?", (antes, p))
    dito = str(conexao.onde_estamos(esc.banco, esc.bruno)["alertas"])
    assert "1 prazo que a IA cadastrou espera validação" in dito and p in dito
    trabalho.conferir(esc.banco, esc.bruno, p, True)
    assert "que a IA cadastrou" not in str(conexao.onde_estamos(esc.banco, esc.bruno)["alertas"])
