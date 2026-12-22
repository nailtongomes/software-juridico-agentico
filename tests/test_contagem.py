"""Contagem de prazos (R-07). As datas esperadas foram contadas à mão no calendário."""

from datetime import date

import pytest
from conftest import Escritorio

from pauta import caderno, contagem
from pauta.contagem import Feriado, contar
from pauta.erros import Invalido

D = date


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-10")


@pytest.mark.parametrize(
    ("inicio", "dias", "opcoes", "fatal"),
    [
        (D(2026, 3, 10), 15, {}, D(2026, 3, 31)),
        (D(2026, 3, 13), 1, {}, D(2026, 3, 16)),  # sexta → segunda
        (D(2026, 3, 9), 15, {"contado_de": "disponibilizacao"}, D(2026, 3, 31)),
        (D(2026, 3, 13), 5, {"contado_de": "disponibilizacao"}, D(2026, 3, 23)),
        (D(2026, 3, 14), 5, {"contado_de": "intimacao"}, D(2026, 3, 23)),  # abriu no sábado
        (D(2026, 3, 10), 15, {"em_dobro": True}, D(2026, 4, 23)),  # Sexta Santa e Tiradentes
        (D(2026, 3, 13), 5, {"corridos": True}, D(2026, 3, 20)),
        (D(2026, 3, 10), 4, {"corridos": True}, D(2026, 3, 16)),  # cairia no sábado
        # recesso: publicada em 21/12, conta a partir de 21/01
        (D(2026, 12, 18), 15, {"contado_de": "disponibilizacao"}, D(2027, 2, 10)),
        (D(2026, 12, 17), 5, {}, D(2027, 1, 26)),  # 1 dia antes do recesso, 4 depois
        (D(2026, 12, 17), 5, {"corridos": True}, D(2027, 1, 25)),  # 18, 19, 21, 22, 23→25/01
        (D(2026, 12, 22), 5, {"corridos": True, "sem_recesso": True}, D(2026, 12, 28)),
    ],
)
def test_contas(inicio, dias, opcoes, fatal):
    assert contar(inicio, dias, **opcoes).fatal == fatal


def test_a_conta_se_explica():
    c = contar(D(2026, 12, 18), 15, contado_de="disponibilizacao")
    for trecho in (
        "Disponibilizada: sexta, 18/12/2026",
        "Publicada: segunda, 21/12/2026",
        "Primeiro dia: quinta, 21/01/2027",
        "15 dias úteis",
        "recesso",
        "quarta, 10/02/2027",
    ):
        assert trecho in c.memoria


def test_na_duvida_a_data_sai_antes():
    """Carnaval sem registro conta como dia útil e avisa; registrado, a data vai para depois."""
    c = contar(D(2027, 2, 3), 5)
    assert c.fatal == D(2027, 2, 10) and "Carnaval" in c.alertas[0]
    carnaval = [Feriado(D(2027, 2, 8), D(2027, 2, 10), "Carnaval")]
    c = contar(D(2027, 2, 3), 5, feriados=carnaval)
    assert c.fatal == D(2027, 2, 15) and not c.alertas and "Carnaval" in c.memoria


def test_recusa_conta_sem_sentido():
    for dias in (0, -1, 731):
        with pytest.raises(Invalido):
            contar(D(2026, 3, 10), dias)
    assert "já passou" in contar(D(2026, 1, 25), 5).alertas[-1]


def test_tribunal_pelo_numero():
    assert contagem.tribunal_do("0801234-56.2026.8.20.5001") == "TJRN"
    assert contagem.tribunal_do("0801234-56.2026.8.26.0100") == "TJSP"
    assert contagem.tribunal_do("0801234-56.2026.8.07.0001") == "TJDFT"
    assert contagem.tribunal_do("0000456-78.2026.5.21.0003") == "TRT21"
    assert contagem.tribunal_do("0812345-11.2026.4.05.0000") == "TRF5"
    assert contagem.tribunal_do("123/2026") is None


def _prazo(esc: Escritorio, processo: str, **campos):
    return caderno.registrar(
        esc.banco,
        esc.dora,
        "prazo",
        {"descricao": "Recurso", "processo": processo, "responsavel": "Bruno", **campos},
    )


def test_prazo_por_dias_com_feriado_do_tribunal(esc: Escritorio):
    _, _, proc = esc.caso_completo()  # TJRN
    for tribunal, nome in (("TJRN", "Portaria do TJRN"), ("TJSP", "Só em São Paulo")):
        caderno.registrar(
            esc.banco,
            esc.eva,
            "feriado",
            {"nome": nome, "data": "2026-03-12", "ate": "2026-03-13", "tribunal": tribunal},
        )
    r = _prazo(esc, proc["id"], dias=5, a_partir_de="2026-03-10")
    c = caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]
    assert c["data_fatal"] == "2026-03-19" and c["data_interna"] == "2026-03-17"
    assert "Portaria do TJRN" in c["memoria_calculo"] and "São Paulo" not in c["memoria_calculo"]


def test_feriado_da_comarca_e_nota_privada(esc: Escritorio):
    _, _, proc = esc.caso_completo()
    base = {"nome": "Padroeira", "data": "2026-03-12"}
    caderno.registrar(esc.banco, esc.eva, "feriado", {**base, "comarca": "Mossoró"})
    caderno.registrar(esc.banco, esc.eva, "feriado", base, visibilidade="privado")
    r = _prazo(esc, proc["id"], dias=5, a_partir_de="2026-03-10")
    fatal = caderno.ler(esc.banco, esc.bruno, r["id"])["campos"]["data_fatal"]
    assert fatal == "2026-03-17"  # nenhum dos dois vale para este processo


def test_prazo_pede_o_que_falta(esc: Escritorio):
    _, _, proc = esc.caso_completo()
    for campos in (
        {"dias": 5},  # sem saber quando começou
        {"dias": 5, "a_partir_de": "2026-03-10", "data_fatal": "2026-03-20"},
        {"dias": "cinco", "a_partir_de": "2026-03-10"},
        {"a_partir_de": "2026-03-10"},
        {"dias": 5, "a_partir_de": "10/03/2026"},
        {"dias": 5, "a_partir_de": "2026-03-10", "contado_de": "ontem"},
    ):
        with pytest.raises(Invalido):
            _prazo(esc, proc["id"], **campos)
