"""Falha nunca calada: o aviso sai do Prumo, uma vez por dia, sem dado de ninguém (R-164)."""

import json
from datetime import datetime, timedelta

import httpx
import pytest
from conftest import Escritorio
from test_diario import Falso, dia, oab  # noqa: F401

from prumo import cli, conexao, db, diario, vigia
from prumo.config import Config
from prumo.erros import Invalido

MANHA = datetime(2026, 3, 12, 9, 30)


class Canal:
    def __init__(self):
        self.status, self.chegou = 200, []

    def __call__(self, r: httpx.Request) -> httpx.Response:
        self.chegou.append(r)
        return httpx.Response(self.status)

    def textos(self) -> list[str]:
        return [json.loads(r.content)["text"] for r in self.chegou]


def ligar(esc: Escritorio, canal: Canal) -> vigia.Vigia:
    url = "https://avisos.exemplo/segredo"
    return vigia.Vigia(esc.banco, url, "Lima", lambda m: None, httpx.MockTransport(canal))


def test_avisa_uma_vez_por_dia_e_quando_resolve(esc: Escritorio, monkeypatch):
    oab(esc, esc.bruno, "RN 2002")
    canal = Canal()
    v = ligar(esc, canal)
    v.passo(MANHA)
    assert canal.chegou == []  # nada errado, nada enviado
    diario.coletar(esc.banco, Falso(status=403).cnj(), com_cadernos=False)
    v.passo(MANHA.replace(hour=7))  # cedo: o computador do escritório ainda pode ligar
    for minutos in range(5):
        v.passo(MANHA + timedelta(minutes=minutos))
    assert len(canal.chegou) == 1
    texto = canal.textos()[0]
    assert "não foram lidas" in texto and "Lima" in texto
    assert "2002" not in texto and "http" not in texto  # passa por terceiros
    monkeypatch.setenv("PRUMO_HOJE", "2026-03-13")
    v.passo(MANHA + timedelta(days=1))
    assert len(canal.chegou) == 2  # continua sem ninguém resolver
    diario.coletar(esc.banco, Falso().cnj(), com_cadernos=False)
    v.passo(MANHA + timedelta(days=1, hours=1))
    v.passo(MANHA + timedelta(days=1, hours=2))
    assert len(canal.chegou) == 3 and "voltaram a ser lidas" in canal.textos()[2]


def test_aviso_que_nao_sai_vira_alerta_na_tela(esc: Escritorio):
    oab(esc, esc.bruno, "RN 2002")
    diario.coletar(esc.banco, Falso(status=403).cnj(), com_cadernos=False)
    canal = Canal()
    canal.status = 404
    v = ligar(esc, canal)
    v.passo(MANHA)
    v.passo(MANHA + timedelta(minutes=30))
    assert len(canal.chegou) == 1  # espera uma hora
    alertas = " ".join(conexao.onde_estamos(esc.banco, esc.ana)["alertas"])
    assert "aviso de falhas não está saindo" in alertas and "segredo" not in alertas
    canal.status = 200
    v.passo(MANHA + timedelta(minutes=61))
    with db.leitura(esc.banco) as con:
        assert len(canal.chegou) == 2 and vigia.alertas(con) == []


@pytest.mark.parametrize(
    ("url", "corpo"),
    [
        ("https://ntfy.sh/tema", "Olá"),
        ("https://discord.com/api/webhooks/1/x", {"content": "Olá"}),
        ("https://hooks.slack.com/services/x", {"text": "Olá"}),
    ],
)
def test_cada_canal_recebe_do_seu_jeito(url, corpo):
    canal = Canal()
    assert vigia.enviar(url, "Olá", httpx.MockTransport(canal)) == ""
    cru = canal.chegou[0].content.decode()
    assert (json.loads(cru) if isinstance(corpo, dict) else cru) == corpo


def test_endereco_sem_https_nao_serve(esc: Escritorio, capsys, monkeypatch):
    with pytest.raises(Invalido):
        vigia.Vigia(esc.banco, "http://avisos.exemplo/x", "Lima")
    monkeypatch.setattr(cli, "config", lambda: Config(aviso_url=""))
    assert cli.main(["avisar"]) == 1 and "PRUMO_AVISO_URL" in capsys.readouterr().err


def test_o_aviso_leva_a_frase_de_quem_chama(capsys, monkeypatch):
    """O atualizar.sh avisa por aqui que uma versão falhou (D-413)."""
    foi = []
    monkeypatch.setattr(cli, "config", lambda: Config(aviso_url="https://ntfy.sh/tema"))
    monkeypatch.setattr(vigia, "enviar", lambda url, texto: foi.append(texto) or "")
    assert cli.main(["avisar", "--texto", "A 9.0.0 falhou."]) == 0
    assert cli.main(["avisar"]) == 0
    assert foi[0] == "A 9.0.0 falhou." and "teste" in foi[1]
