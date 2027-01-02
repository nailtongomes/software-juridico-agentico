"""O que marca na primeira vez: a audiência no dia certo, a sentença com as datas de recurso, o
processo que ninguém cadastrou, e o que ficou faltando (R-465 a R-470)."""

import pytest
from conftest import Escritorio
from test_esteira import prazos, publicar

from prumo import caderno, chegou, db, markdown, minimo, triagem
from prumo.relogio import hoje

AUDIENCIA = (
    "DESPACHO Designo audiência de instrução para o dia 09/02/2099, às 10:00 horas. Intimem-se."
)


def compromissos(esc: Escritorio) -> list[dict]:
    return caderno.buscar(esc.banco, esc.ana, tipo="compromisso")["itens"]


def test_audiencia_entra_no_dia_e_na_hora_dela(esc: Escritorio):
    _, caso, processo = esc.caso_completo(polo="ativo")
    pub = publicar(esc, processo, AUDIENCIA)
    r = chegou.validar(esc.banco, esc.dora, [pub], "prazo")
    assert r["mensagem"].startswith("1 compromisso na agenda")
    [c] = compromissos(esc)
    assert c["campos"]["quando"] == "2099-02-09T10:00" and c["campos"]["tipo"] == "audiencia"
    assert "09/02/2099 às 10:00" in markdown.validadas(r) and not prazos(esc)
    # a mesma audiência em outra intimação não vira outro compromisso
    outra = publicar(esc, processo, AUDIENCIA + " Publique-se.")
    r = chegou.validar(esc.banco, esc.dora, [outra], "prazo")
    assert len(compromissos(esc)) == 1 and "já está na agenda" in markdown.validadas(r)
    # remarcada: entra a nova, e avisa da antiga
    nova = publicar(esc, processo, "Redesigno a audiência para 16/03/2099, às 14h.")
    r = chegou.validar(esc.banco, esc.dora, [nova], "prazo")
    assert "Foi remarcada?" in markdown.validadas(r)


def test_audiencia_com_prazo_no_texto_entram_os_dois_e_voltam_juntos(esc: Escritorio):
    _, _, processo = esc.caso_completo(polo="ativo")
    pub = publicar(esc, processo, AUDIENCIA + " Rol de testemunhas em 10 dias.")
    r = chegou.validar(esc.banco, esc.dora, [pub], "prazo")
    assert r["mensagem"].startswith("1 prazo e 1 compromisso na agenda")
    [c], [_] = compromissos(esc), prazos(esc)
    assert c["id"] in markdown.validadas(r)


PAUTA = (
    "Poder Judiciário Processo nº 0800128-78.2025.8.20.0001 PROCEDIMENTO COMUM CÍVEL (7) AUTOR: A "
    "INTIMAÇÃO DE PAUTA DE JULGAMENTO De ordem do Desembargador Presidente, o presente processo "
    "foi incluído na pauta da sessão VIRTUAL do dia 25-01-2099 às 08:00, a ser realizada pelo "
    "plenário virtual. Pedidos de sustentação oral devem ser encaminhados até 24 horas antes."
)


@pytest.mark.parametrize(
    ("teor", "quando", "ato"),
    [
        (PAUTA, "2099-01-25T08:00", "Sessão de julgamento"),
        (
            "Incluído em pauta de julgamento do dia 25/01/2099, às 14h.",
            "2099-01-25T14:00",
            "Sessão",
        ),
        ("Perícia médica designada para o dia 20/01/2099.", "2099-01-20T08:00", "Perícia"),
        ("Designo audiência para 02/02/2099, às 09:30 horas.", "2099-02-02T09:30", "Audiência"),
        ("Audiência de instrução designada: 09/02/2099 10:00", "2099-02-09T10:00", "Audiência"),
    ],
)
def test_dia_e_hora_como_cada_tribunal_escreve(esc: Escritorio, teor, quando, ato):
    _, _, processo = esc.caso_completo(polo="ativo")
    chegou.validar(esc.banco, esc.dora, [publicar(esc, processo, teor)], "prazo")
    [c] = compromissos(esc)
    assert c["campos"]["quando"] == quando and c["titulo"].startswith(ato)
    assert not prazos(esc)
    if "às" not in teor and "10:00" not in teor:
        assert "confira hora" in c["titulo"]


# ---------------------------------------------------------------- a decisão que julga


@pytest.mark.parametrize(
    ("numero", "teor", "ditas"),
    [
        (None, "SENTENÇA. Julgo procedente o pedido.", [(5, "embargos"), (15, "recurso")]),
        (None, "ACÓRDÃO. Acordam em negar provimento ao recurso.", [(5, "embargos"), (15, "recu")]),
        (
            "0800100-13.2025.5.21.0001",
            "SENTENÇA. Julgo improcedente a reclamação.",
            [(5, "embargos"), (8, "recurso ordinário")],
        ),
    ],
)
def test_sentenca_traz_as_datas_de_recurso(esc: Escritorio, numero, teor, ditas):
    _, _, processo = esc.caso_completo(polo="ativo")
    if numero:
        caderno.atualizar(
            esc.banco, esc.ana, processo["id"], processo["versao"], {"numero": numero}
        )
    pub = publicar(esc, processo, teor)
    r = chegou.validar(esc.banco, esc.dora, [pub], "prazo")
    [p] = prazos(esc)
    assert p["campos"]["descricao"] == "Ver se cabe recurso"
    for dias, nome in ditas:
        assert f"{dias} dias úteis, se for {nome}" in p["campos"]["a_validar"]
    assert "preparo" not in markdown.validadas(r)  # ainda não é recurso: é ver se cabe


# ---------------------------------------------------------------- o processo que ninguém cadastrou

NUMERO = "0800555-10.2026.8.20.5001"


def achado(esc: Escritorio, partes="MARIA DE SOUZA (A); BANCO SOL S.A. (P)", **mais) -> str:
    """Uma publicação de processo fora da carteira, como o diário a deixa."""
    x = {"numero": NUMERO, "cliente": None, "provavel": None, "sigiloso": 0, **mais}
    with db.transacao(esc.banco) as con:
        oab, dia = "RN 2002", hoje().isoformat()
        con.execute(
            "INSERT INTO processo_achado (numero, tribunal, orgao, classe, partes, cliente, "
            "provavel, oab, oabs, sigiloso, primeira, ultima, publicacoes) VALUES (?, 'TJRN', "
            "'1ª Vara Cível', 'Procedimento comum cível', ?, ?, ?, ?, ?, ?, ?, ?, 1)",
            (x["numero"], partes, x["cliente"], x["provavel"], oab, oab, x["sigiloso"], dia, dia),
        )
    teor = f"Processo {x['numero']}\nIntime-se a parte autora para réplica em 15 dias."
    return publicar(esc, None, teor)


def unico(esc: Escritorio, tipo: str) -> dict:
    [x] = caderno.buscar(esc.banco, esc.ana, tipo=tipo)["itens"]
    return x


def test_processo_fora_da_carteira_nasce_com_o_minimo(esc: Escritorio):
    _oab(esc)
    pub = achado(esc, provavel="MARIA DE SOUZA")
    r = chegou.validar(esc.banco, esc.dora, [pub], "prazo", simular=True)
    assert not caderno.buscar(esc.banco, esc.ana, tipo="caso")["itens"]  # simular não grava
    r = chegou.validar(esc.banco, esc.dora, [pub], "prazo")
    assert "1 processo cadastrado" in r["mensagem"]
    caso, cliente, processo = (unico(esc, t) for t in ("caso", "cliente", "processo"))
    assert caso["titulo"] == "MARIA DE SOUZA x BANCO SOL S.A."
    assert caso["campos"]["polo"] == "ativo" and caso["campos"]["cliente"] == cliente["id"]
    assert caso["campos"]["parte_contraria"] == "BANCO SOL S.A."
    assert caso["campos"]["responsavel"] == esc.bruno.pessoa_id
    assert processo["campos"]["numero"] == NUMERO and "1ª Vara" in processo["campos"]["orgao"]
    [p] = prazos(esc)
    assert p["campos"]["responsavel"] == esc.bruno.pessoa_id and p["caso_id"] == caso["id"]


def test_sem_saber_quem_e_o_cliente_o_prazo_entra_e_a_resposta_conserta(esc: Escritorio):
    from prumo import captura

    _oab(esc)
    r = chegou.validar(esc.banco, esc.dora, [achado(esc)], "prazo")
    assert "1 sem cliente definido" in markdown.validadas(r) and len(prazos(esc)) == 1
    caso = unico(esc, "caso")
    assert caso["titulo"] == "MARIA DE SOUZA x BANCO SOL S.A." and not caso["campos"].get("polo")
    assert unico(esc, "cliente")["titulo"] == minimo.A_IDENTIFICAR
    with db.leitura(esc.banco) as con:
        [f, *_] = minimo.faltas(con, esc.ana)
    assert f["dito"] == "1 caso sem cliente definido"
    # o que já está na carteira continua sendo perguntado
    assert "BANCO SOL" in markdown.processos_achados(captura.processos(esc.banco, esc.ana))
    r = captura.trazer_processos(
        esc.banco, esc.ana, {"clientes": [], "contrarias": ["BANCO SOL S.A."]}
    )
    assert "ganhou o cliente certo" in markdown.trazidos(r)
    caso = unico(esc, "caso")
    assert caso["campos"]["polo"] == "ativo"
    assert caso["campos"]["parte_contraria"] == "BANCO SOL S.A."
    with db.leitura(esc.banco) as con:
        assert "sem cliente definido" not in str(minimo.faltas(con, esc.ana))


def test_em_segredo_quem_cadastra_e_o_socio(esc: Escritorio):
    _oab(esc)
    pub = achado(esc, sigiloso=1)
    r = chegou.validar(esc.banco, esc.dora, [pub], "prazo")
    assert not r["feitas"] and "segredo de justiça" in str(r["ficaram"])
    assert chegou.validar(esc.banco, esc.ana, [pub], "prazo")["feitas"]
    assert unico(esc, "caso")["campos"]["sigiloso"] is True


def _oab(esc: Escritorio) -> None:
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET oab = 'RN 2002' WHERE id = ?", (esc.bruno.pessoa_id,))


# ---------------------------------------------------------------- o que falta, e o próximo


def test_o_que_falta_diz_por_que_e_por_onde(esc: Escritorio):
    esc.caso_completo()
    with db.leitura(esc.banco) as con:
        d = minimo.faltas(con, esc.ana)
    dito = "\n".join(markdown.o_que_falta(d))
    assert "de que lado está o cliente" in dito and "sem telefone nem e-mail" in dito
    assert markdown.o_que_falta([]) == []


def test_agenda_vazia_diz_o_proximo_prazo(esc: Escritorio):
    from prumo import agenda

    _, _, processo = esc.caso_completo(polo="ativo")
    chegou.validar(esc.banco, esc.dora, [publicar(esc, processo)], "prazo")
    [p] = prazos(esc)
    dito = markdown.agenda(agenda.listar(esc.banco, esc.bruno, dias=1))
    assert "Nada marcado" in dito and p["id"] in dito


def test_na_lista_aparece_a_ordem_e_nao_o_cabecalho():
    teor = (
        "Poder Judiciário do Estado do Rio Grande do Norte 3ª Vara Cível Processo nº 1 AUTOR: A "
        "RÉU: B DESPACHO Defiro. Intime-se a parte autora para apresentar réplica em 15 dias."
    )
    assert triagem.ler(teor).trecho.startswith("Intime-se a parte autora para apresentar réplica")


# ---------------------------------------------------------------- a primeira conversa, pela IA


def test_uma_resposta_poe_a_carteira_em_pe(esc: Escritorio):
    from prumo import captura, importacao

    _oab(esc)
    achado(esc)
    assert captura.quem_e_cliente(esc.banco, esc.dora) is None  # quem responde é o sócio
    assert "BANCO SOL" in str(captura.quem_e_cliente(esc.banco, esc.ana)["quem"])
    dita = {"clientes": ["MARIA DE SOUZA"], "contrarias": ["BANCO SOL S.A."]}
    r = captura.trazer(esc.banco, esc.ana, dita)
    assert r["situacao"] == "gravada" and unico(esc, "caso")["campos"]["polo"] == "ativo"
    dito = markdown.trazidos(r)
    assert r["id"] in dito and "sem telefone nem e-mail" in dito and "`triar`" in dito
    assert captura.quem_e_cliente(esc.banco, esc.ana) is None  # nada mais a perguntar
    importacao.desfazer(esc.banco, esc.ana, r["id"])
    assert not caderno.buscar(esc.banco, esc.ana, tipo="caso")["itens"]


def test_quem_a_pessoa_disse_ser_a_outra_parte_deixa_de_ser_cliente(esc: Escritorio):
    from prumo import captura

    _oab(esc)
    chegou.validar(esc.banco, esc.dora, [achado(esc, provavel="BANCO SOL S.A.")], "prazo")
    assert unico(esc, "caso")["campos"]["polo"] == "passivo"
    captura.trazer(
        esc.banco, esc.ana, {"clientes": ["MARIA DE SOUZA"], "contrarias": ["BANCO SOL S.A."]}
    )
    caso = unico(esc, "caso")
    assert caso["campos"]["polo"] == "ativo" and caso["titulo"].startswith("MARIA DE SOUZA x")
