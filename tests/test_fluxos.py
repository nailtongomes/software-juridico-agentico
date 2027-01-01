"""Fluxos: passos, prazo que espera validação, preparo, ordem e aviso (R-302 a R-309)."""

import sqlite3
from datetime import date, timedelta

import pytest
from conftest import Escritorio, envelhecer_banco

from prumo import (
    agenda,
    avisos,
    caderno,
    chegou,
    colunas,
    contagem,
    db,
    fluxos,
    gatilhos,
    ias,
    importacao,
    markdown,
    trabalho,
)
from prumo.erros import Invalido
from prumo.relogio import hoje

TEOR = "DESPACHO. Intime-se a parte autora para, no prazo de 15 dias, apresentar réplica."


def ler(esc: Escritorio, nota_id: str) -> dict:
    return caderno.ler(esc.banco, esc.ana, nota_id)


def mudar(esc: Escritorio, quem, nota_id: str, **campos) -> dict:
    if "data_fatal" in campos:
        campos.setdefault("causa_da_data", "conta_refeita")
    return caderno.atualizar(esc.banco, quem, nota_id, ler(esc, nota_id)["versao"], campos)


def do_tipo(esc: Escritorio, tipo: str) -> list[dict]:
    tipo = {"prazo": "prazo processual"}.get(tipo, tipo)
    return caderno.buscar(esc.banco, esc.ana, tipo=tipo, limite=100)["itens"]


def tarefas(esc: Escritorio) -> dict[str, dict]:
    return {x["titulo"]: x["campos"] | {"id": x["id"]} for x in do_tipo(esc, "tarefa")}


def publicar(esc: Escritorio, processo: dict, teor: str = TEOR, dia: date | None = None) -> dict:
    campos = {"teor": teor, "data": str(dia or hoje()), "processo": processo["id"]}
    return chegou.registrar_publicacao(esc.banco, esc.dora, campos)


def prazo(esc: Escritorio, processo: dict, descricao: str = "Apelação", **mais) -> dict:
    return caderno.registrar(
        esc.banco,
        esc.bruno,
        "prazo",
        {
            "descricao": descricao,
            "processo": processo["id"],
            "responsavel": "Bruno",
            "data_fatal": f"{hoje().year + 1}-06-15",  # longe do recesso
            **mais,
        },
    )


def motivos(esc: Escritorio, quem) -> list[str]:
    with db.leitura(esc.banco) as con:
        return [x["motivo"] for x in avisos.novos(con, quem)]


# ---------------------------------------------------------------- o banco de antes


def test_regras_e_rotinas_de_antes_viram_fluxos(esc: Escritorio, tmp_path):
    _, caso, _ = esc.caso_completo()
    t = caderno.registrar(esc.banco, esc.ana, "tarefa", {"o_que": "Feita", "quem": "Bruno"})["id"]
    velho = [esc.ana.pessoa_id, "2026-01-02T10:00:00+00:00"]
    with db.transacao(esc.banco) as con:
        envelhecer_banco(con)
        for i, nome in (("r1", "Penhora"), ("r2", "PENHORA")):
            con.execute(
                "INSERT INTO regra VALUES (?, ?, 'sentença', 'Resuma.', ?, ?, 2, 1, ?, ?)",
                (i, nome, esc.robo.pessoa_id, esc.carla.pessoa_id, *velho),
            )
        con.execute("INSERT INTO regra_disparo VALUES ('r1', ?, ?, ?)", (caso["id"], t, velho[1]))
        for i, nome, quando, fazer, dias in (
            ("c1", "Penhora", "todo dia 5", "Penhora", 0),
            ("c2", "Lista", "caso novo de família", "- Procuração\n2. Pedir documentos\n", 5),
        ):
            con.execute(
                "INSERT INTO ciclo VALUES (?, ?, ?, ?, NULL, ?, 1, '2026-01-02', ?, ?)",
                (i, nome, quando, fazer, dias, *velho),
            )
        con.execute("INSERT INTO ciclo_vez VALUES ('c1', '2026-02-05', ?, ?)", (t, velho[1]))
        for n in (0, 1):
            con.execute(
                "INSERT INTO ciclo_vez VALUES ('c2', ?, ?, ?)", (f"{caso['id']}:{n}", t, velho[1])
            )
    assert db.migrar(esc.banco) == db.ultima_versao()
    lista = {x["nome"]: x for x in fluxos.listar(esc.banco, esc.ana)["fluxos"]}
    assert set(lista) == {
        *("Penhora", "PENHORA (2)", "Penhora (rotina)", "Lista"),
        "Preparo do recurso",
    }
    s = lista["Penhora"]
    assert (s["quem_confere"], s["vezes"]) == ("Carla Dias", 1)
    assert s["passos"][0]["instrucoes"] == "Resuma." and s["passos"][0]["ate"] == "em 2 dias"
    assert [p["o_que"] for p in lista["Lista"]["passos"]] == ["Procuração", "Pedir documentos"]
    assert (
        lista["Lista"]["vezes"] == 1 and lista["Penhora (rotina)"]["passos"][0]["instrucoes"] == ""
    )
    assert lista["Preparo do recurso"]["ativo"]


# ---------------------------------------------------------------- passos


def test_dois_fluxos_na_mesma_publicacao_dividem_um_prazo(esc: Escritorio):
    """O geral e o específico ligados: um prazo só, e as tarefas dos dois presas a ele."""
    _, _, processo = esc.caso_completo(polo="ativo")
    for quando, nome, minuta in (
        ("com prazo no texto", "Cumprir", "Avisar o cliente"),
        ("réplica", "Replicar", "Minuta"),
    ):
        passos = [{"o_que": nome, "prazo": True}, {"o_que": minuta, "antes_do_fatal": 3}]
        fluxos.salvar(esc.banco, esc.dora, quando, passos=passos, confirmar=True)
    pub = publicar(esc, processo)
    assert do_tipo(esc, "prazo") == [] and tarefas(esc) == {}
    chegou.triar(esc.banco, esc.dora, pub["id"], "prazo", {"escolha": 1})
    (p,) = do_tipo(esc, "prazo")
    feitas = tarefas(esc)
    assert {feitas["Avisar o cliente"]["origem"], feitas["Minuta"]["origem"]} == {p["id"]}


def test_fluxo_diz_os_dias_quando_o_texto_nao_diz(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    passos = [{"o_que": "Réplica", "prazo": True, "dias": 5}]
    fluxos.salvar(esc.banco, esc.dora, "réplica", passos=passos, confirmar=True)
    pub = publicar(esc, processo)
    (x,) = [x for m in chegou.ver_esteira(esc.banco, esc.dora)["montes"].values() for x in m]
    ditas = [o["leitura"] for o in x["opcoes"]]  # as do texto não somem
    assert x["id"] == pub["id"] and x["monte"] == "duvida"
    assert any("fluxo do escritório" in d for d in ditas) and any("15" in d for d in ditas)


def test_passo_que_nao_faz_sentido_e_recusado(esc: Escritorio):
    ruins = [
        ("todo dia 5", [{"o_que": "x", "prazo": True}], "só nasce de publicação"),
        ("todo dia 5", [{"o_que": "x", "antes_do_fatal": 2}], "antes de qual prazo"),
        ("todo dia 5", [{"o_que": "x", "quem": "controlador"}], "não há caso"),
        ("caso novo", [{"o_que": "x", "depois": True}], "que venha antes"),
        ("caso novo", [{"o_que": "x", "cor": "azul"}], "não conheço cor"),
        ("caso novo", [{"quem": "Bruno"}], "falta `o_que`"),
        ("caso novo", [{"o_que": "x"}] * 13, "mais de 12"),
        ("sentença", [{"o_que": "x", "prazo": True, "quem": "Agente do Escritório"}], "pessoa"),
        ("prazo novo", [{"o_que": "x", "antes_do_fatal": 99}], "vai de 0 a 30"),
    ]
    for quando, passos, dito in ruins:
        with pytest.raises(Invalido, match=dito):
            fluxos.salvar(esc.banco, esc.ana, quando, passos=passos)


def test_um_passo_espera_o_outro_e_a_ia_so_ve_na_sua_vez(esc: Escritorio):
    fluxos.salvar(
        esc.banco,
        esc.ana,
        "caso novo",
        passos=[
            {"o_que": "Pedir documentos", "quem": "controlador"},
            {"o_que": "Minutar a inicial", "quem": "Agente do Escritório", "depois": True},
        ],
        confirmar=True,
    )
    esc.caso_completo()
    t = tarefas(esc)
    assert t["Pedir documentos"]["quem"] == esc.dora.pessoa_id
    ia = esc.robo.pessoa_id
    with db.leitura(esc.banco) as con:
        assert ias.na_fila(con, ia) == set()
    mudar(esc, esc.dora, t["Pedir documentos"]["id"], situacao="feito")
    with db.leitura(esc.banco) as con:
        assert ias.na_fila(con, ia) == {t["Minutar a inicial"]["id"]}
    with pytest.raises(Invalido, match="por ele mesmo"):
        i, j = t["Pedir documentos"]["id"], t["Minutar a inicial"]["id"]
        mudar(esc, esc.dora, i, depois_de=j)


def test_ia_recebe_por_data_e_nunca_de_caso_sigiloso(esc: Escritorio):
    fluxos.salvar(
        esc.banco, esc.ana, "caso novo", "Resumir", "Agente do Escritório", confirmar=True
    )
    fluxos.salvar(
        esc.banco, esc.ana, "a cada 7 dias", "Conferir", "Agente do Escritório", confirmar=True
    )
    cliente = caderno.registrar(esc.banco, esc.ana, "cliente", {"nome": "Rita"})["id"]
    dados = {"titulo": "Guarda", "cliente": cliente, "responsavel": "Bruno", "controlador": "Dora"}
    caderno.registrar(esc.banco, esc.ana, "caso", {**dados, "sigiloso": True})
    assert tarefas(esc)["Resumir"]["quem"] == esc.bruno.pessoa_id
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE fluxo SET desde = ?", (str(hoje() - timedelta(days=8)),))
    assert fluxos.rodar(esc.banco) == 1
    assert tarefas(esc)["Conferir"]["quem"] == esc.robo.pessoa_id


# ---------------------------------------------------------------- preparo


def test_recurso_pergunta_do_preparo_e_abre_as_guias(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = prazo(esc, processo)
    assert any("tem preparo?" in a for a in p["alertas"])
    r = mudar(esc, esc.bruno, p["id"], preparo="exigido")
    assert any("Preparo do recurso" in a for a in r["alertas"])
    t = tarefas(esc)
    gerar, pagar = t["Gerar a guia do preparo"], t["Pagar a guia do preparo"]
    fatal = ler(esc, p["id"])["campos"]["data_fatal"]
    assert gerar["ate_quando"] < pagar["ate_quando"] < fatal
    assert pagar["depois_de"] == gerar["id"]
    # a data do prazo muda, a das guias acompanha
    nova = str(date.fromisoformat(fatal) + timedelta(days=14))
    r = mudar(esc, esc.bruno, p["id"], data_fatal=nova, motivo_da_data="Prazo em dobro")
    assert any("Mudou junto" in a for a in r["alertas"])
    assert tarefas(esc)["Pagar a guia do preparo"]["ate_quando"] > pagar["ate_quando"]
    # quem escolhe outro dia para a tarefa a solta do prazo
    mudar(esc, esc.bruno, gerar["id"], ate_quando=str(hoje() + timedelta(days=1)))
    assert "antes_do_fatal" not in tarefas(esc)["Gerar a guia do preparo"]
    # gratuidade deferida: saem as duas; se voltar, abre de novo
    r = mudar(esc, esc.bruno, p["id"], preparo="dispensado")
    assert any("Saiu da lista" in a for a in r["alertas"]) and tarefas(esc) == {}
    mudar(esc, esc.bruno, p["id"], preparo="exigido")
    assert len(tarefas(esc)) == 2


def test_fluxo_de_preparo_mais_especifico_substitui_o_geral(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    fluxos.salvar(
        esc.banco,
        esc.ana,
        "prazo com preparo de recurso inominado",
        passos=[{"o_que": "Pagar em 48 horas", "antes_do_fatal": 0}],
        confirmar=True,
    )
    prazo(esc, processo, "Recurso inominado", preparo="exigido")
    assert set(tarefas(esc)) == {"Pagar em 48 horas"}
    prazo(esc, processo, "Apelação", preparo="exigido")
    assert len(tarefas(esc)) == 3


def test_protocolar_com_a_guia_em_aberto_alerta_sem_travar(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = prazo(esc, processo, preparo="exigido")
    r = trabalho.entregar(
        esc.banco,
        esc.bruno,
        p["id"],
        comprovante=True,
        link="https://drive.google.com/file/d/abc/view",
    )
    assert any("deserto" in a for a in r["alertas"])
    assert ler(esc, p["id"])["campos"]["situacao"] == "cumprido"


@pytest.mark.parametrize(
    ("dito", "e"),
    [
        ("Apelação", True),
        ("Recurso ordinário", True),
        ("Agravo de instrumento", True),
        ("Contrarrazões de apelação", False),
        ("Contraminuta ao agravo", False),
        ("Embargos de declaração", False),
        ("Réplica", False),
    ],
)
def test_o_que_e_recurso(dito, e):
    assert gatilhos.recurso(dito) is e


# ---------------------------------------------------------------- data que muda e comprovante


def test_mudar_a_data_fatal_avisa_quem_controla(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = prazo(esc, processo, "Réplica")
    ano = hoje().year + 1
    fatal = f"{ano}-06-21"
    r = mudar(esc, esc.bruno, p["id"], data_fatal=fatal)
    assert any("Pergunte por que mudou" in a for a in r["alertas"])
    assert "data_mudou" in motivos(esc, esc.dora)
    with db.leitura(esc.banco) as con:
        (x,) = [a for a in avisos.novos(con, esc.dora) if a["motivo"] == "data_mudou"]
    assert f"{fatal[8:10]}/{fatal[5:7]}" in str(x)
    # quem controla foi quem mudou: sabem os sócios e o responsável
    outra = f"{ano}-06-28"
    r = mudar(esc, esc.dora, p["id"], data_fatal=outra, motivo_da_data="Feriado local")
    assert not any("Pergunte por que mudou" in a for a in r["alertas"])
    assert "data_mudou" in motivos(esc, esc.bruno) and "data_mudou" in motivos(esc, esc.ana)
    # o motivo é daquela mudança, e não vale para a seguinte
    mudar(esc, esc.bruno, p["id"], data_fatal=f"{ano}-07-05")
    assert "motivo_da_data" not in ler(esc, p["id"])["campos"]


@pytest.mark.parametrize(
    ("recado", "alerta"),
    [
        ("Protocolado sem anexo, sistema instável", True),
        ("O sistema estava indisponível", True),
        ("Pagamento agendado", True),
        ("Não foi protocolado", True),
        ("Protocolo 123, tudo certo", False),
        ("Segue o comprovante, com todos os anexos", False),
    ],
)
def test_comprovante_com_cara_de_problema_alerta(esc: Escritorio, recado, alerta):
    _, _, processo = esc.caso_completo()
    p = prazo(esc, processo, "Réplica")
    r = trabalho.entregar(
        esc.banco,
        esc.bruno,
        p["id"],
        comprovante=True,
        link="https://drive.google.com/file/d/abc/view",
        recado=recado,
    )
    assert any("saiu inteiro" in a for a in r.get("alertas", [])) is alerta


# ---------------------------------------------------------------- janeiro


def test_suspensao_da_justica_do_trabalho(esc: Escritorio):
    trt, tst, tj = (contagem.suspensoes(x) for x in ("TRT2", "TST", None))
    assert len(trt) == len(tst) == 1 and tj == []
    pub = date(2027, 1, 18)
    feita = contagem.contar(pub, 5, feriados=trt)
    assert feita.fatal == date(2027, 1, 29) and "TST.CSJT" in feita.memoria
    comum = contagem.contar(pub, 5)
    assert comum.fatal == date(2027, 1, 27)
    # em outro ano ninguém confirmou: conta, e avisa
    outro = contagem.contar(date(2028, 1, 14), 5)
    assert "TRT" in contagem.do_tribunal("TRT4", outro, [])[0]
    assert contagem.do_tribunal(None, outro, []) == []
    assert "fevereiro" in contagem.do_tribunal("STJ", outro, [])[0]


def test_dois_processos_nao_reaplicam_a_migracao(tmp_path):
    banco = tmp_path / "prumo.db"
    ultima = db.migrar(banco)
    con = sqlite3.connect(banco, isolation_level=None)
    db._aplicar(con, 25, "CREATE TABLE x (y);")
    assert con.execute("PRAGMA user_version").fetchone()[0] == ultima
    assert not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'x'").fetchone()
    con.close()


def test_volta_do_recesso_aparece_na_agenda(esc: Escritorio):
    dias = {d: contagem.voltam_a_correr(date(2027, 1, d)) for d in range(1, 32)}
    assert {d for d, x in dias.items() if x} == {21, 25}
    assert "Trabalho" in dias[25] and contagem.voltam_a_correr(date(2028, 1, 21))
    r = agenda.listar(esc.banco, esc.bruno, None, "2027-01-21", 1)
    assert "Voltam a correr" in markdown.agenda(r)


# ---------------------------------------------------------------- feriados em lista


def test_feriados_por_planilha_sem_repetir_e_com_os_prazos_que_mudam(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    ano = hoje().year + 1
    publicar(esc, processo)
    provavel = lambda: chegou.ver_esteira(esc.banco, esc.dora)["montes"]["com_voce"][0]["provavel"]  # noqa: E731, E501
    fatal = provavel()
    p = prazo(esc, processo, "Réplica")
    dia = date(ano, 6, 7)
    while contagem.nao_util(dia, []):
        dia += timedelta(days=1)
    tabela = (
        "Feriado;Dia;Até;Tribunal\n"
        f"Suspensão da chuva;{dia:%d/%m/%Y};;TJRN\n"
        f"Obra no fórum;{date.fromisoformat(fatal):%d/%m/%Y};;tj-rn\n"
        f"Natal;25/12/{ano};;\n"
        f"Outro lugar;{dia:%d/%m/%Y};;TRT da 21ª Região\n"
        "Antigo;02/03/2020;;TJRN\n"
        f"Sem tribunal que exista;{dia:%d/%m/%Y};;Junta\n"
    ).replace("tj-rn", "TJRN")
    r = importacao.transcrever(esc.banco, esc.ana, "calendário", tabela)
    assert r["assunto"] == "feriados", r
    assert r["resultado"]["entram"] == 3 and r["resultado"]["fora"] == 3
    assert any("Réplica" in a["texto"] for a in r["resultado"]["alertas"])
    assert do_tipo(esc, "feriado") == []  # ainda é prévia
    importacao.gravar(esc.banco, esc.ana, r["id"])
    assert len(do_tipo(esc, "feriado")) == 3
    # a que espera validação é contada de novo a cada vez; na escolhida, ninguém mexeu
    assert provavel() > fatal
    assert ler(esc, p["id"])["campos"]["data_fatal"] == f"{ano}-06-15"
    # a mesma lista outra vez não repete
    r = importacao.transcrever(esc.banco, esc.ana, "calendário", tabela)
    assert r["resultado"]["tipos"]["feriado"]["novos"] == 0


@pytest.mark.parametrize(
    ("dito", "sigla"),
    [
        ("TRT da 21ª Região", "TRT21"),
        ("trt-02", "TRT2"),
        ("Tribunal de Justiça (TJSP)", "TJSP"),
        ("TRE-RN", "TRERN"),
        ("Junta", None),
    ],
)
def test_sigla_do_tribunal(dito, sigla):
    assert colunas.tribunal(dito) == sigla


def test_zero_explicito_na_previa_e_na_execucao(esc):
    _, _, processo = esc.caso_completo()
    passos = [
        {"o_que": "Conferir agora", "dias": 0},
        {"o_que": "Última conferência", "antes_do_fatal": 0},
    ]
    for confirmar in (False, True):
        resultado = fluxos.salvar(
            esc.banco, esc.ana, "prazo novo", passos=passos, confirmar=confirmar
        )
        assert [x["ate"] for x in resultado["passos"]] == ["no mesmo dia", "no dia do fatal"]
    p = prazo(esc, processo)
    ultima = tarefas(esc)["Última conferência"]
    assert ultima["origem"] == p["id"]
    assert ultima["antes_do_fatal"] == 0
    assert ultima["ate_quando"] == f"{hoje().year + 1}-06-15"


@pytest.mark.parametrize(
    "extra",
    [
        {"dias": False},
        {"antes_do_fatal": False},
        {"prazo": "false"},
        {"instrucoes": ["texto"]},
        {"depois": 1},
        {"o_que": {"texto": "A"}},
    ],
)
def test_fluxo_recusa_tipos_ambiguos_sem_gravar(esc, extra):
    antes = fluxos.listar(esc.banco, esc.ana)
    with pytest.raises(Invalido, match="Passo 1"):
        fluxos.salvar(
            esc.banco, esc.ana, "prazo novo", passos=[{"o_que": "Ver"} | extra], confirmar=True
        )
    assert fluxos.listar(esc.banco, esc.ana) == antes
