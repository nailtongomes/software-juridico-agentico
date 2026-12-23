"""A rotina do dia (R-180 a R-184): fechar em um minuto e subir o que ficou parado."""

import json
from datetime import date, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from pauta import caderno, conexao, db, fechamento, markdown, painel, trabalho, views, vigia
from pauta.config import Config
from pauta.erros import EstadoProtegido, Invalido, SemPermissao
from pauta.main import criar_app

QUINTA, SEXTA, SEGUNDA = "2026-03-12", "2026-03-13", "2026-03-16"


@pytest.fixture(autouse=True)
def quinta(monkeypatch):
    monkeypatch.setenv("PAUTA_HOJE", QUINTA)


def tarefa(esc, quem, ate=QUINTA, **campos):
    campos = {"o_que": "Pedir os boletos", "quem": quem.pessoa_id, "ate_quando": ate, **campos}
    campos = {k: v for k, v in campos.items() if v is not None}
    return caderno.registrar(esc.banco, esc.ana, "tarefa", campos)["id"]


def prazo(esc, fatal, processo=None, **campos):
    processo = processo or esc.caso_completo()[2]["id"]
    base = {
        "descricao": "Contestação",
        "processo": processo,
        "responsavel": esc.bruno.pessoa_id,
        "data_fatal": fatal,
    }
    return caderno.registrar(esc.banco, esc.dora, "prazo", {**base, **campos})["id"]


def campos_de(esc, i):
    return caderno.ler(esc.banco, esc.ana, i)["campos"]


def faltam(esc, quem=None):
    d = conexao.onde_estamos(esc.banco, quem or esc.bruno)["fechar"]
    return [x["id"] for x in d["itens"]]


def alertas(esc, quem):
    return [a for a in conexao.onde_estamos(esc.banco, quem)["alertas"] if "arado" in a]


def responder(esc, i, resposta, motivo="", quem=None):
    return fechamento.responder(esc.banco, quem or esc.bruno, i, resposta, motivo)


def entregar(esc, i, **mais):
    """O arquivo fica no Drive: aqui, só o link."""
    link = {"link": "https://example.com/drive/peca", "nome": "Peça.docx"}
    trabalho.entregar(esc.banco, esc.bruno, None, i, **link, **mais)


def test_so_pergunta_do_que_era_para_hoje(esc):
    hoje_, ontem = tarefa(esc, esc.bruno), tarefa(esc, esc.bruno, "2026-03-11", o_que="Ligar")
    tarefa(esc, esc.bruno, SEXTA, o_que="Amanhã")
    tarefa(esc, esc.carla, o_que="Da Carla")
    tarefa(esc, esc.bruno, None, o_que="Sem data, de hoje")
    assert faltam(esc) == [ontem, hoje_]
    texto = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.bruno), "Lima")
    assert "## Fechar o dia" in texto and f"para {SEXTA}" in texto
    responder(esc, hoje_, "feito")
    r = responder(esc, ontem, "amanha")
    assert "amanhã" in r["mensagem"] and campos_de(esc, ontem)["ate_quando"] == SEXTA
    assert faltam(esc) == []
    texto = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.bruno), "Lima")
    assert "Fechar o dia" not in texto


def test_sexta_passa_para_segunda_e_feriado_tambem_pula(esc, monkeypatch):
    monkeypatch.setenv("PAUTA_HOJE", SEXTA)
    i = tarefa(esc, esc.bruno, SEXTA)
    responder(esc, i, "amanha")
    assert campos_de(esc, i)["ate_quando"] == SEGUNDA
    caderno.registrar(esc.banco, esc.eva, "feriado", {"data": SEGUNDA, "nome": "Municipal"})
    i = tarefa(esc, esc.bruno, SEXTA, o_que="Outra")
    responder(esc, i, "amanha")
    assert campos_de(esc, i)["ate_quando"] == "2026-03-17"


def test_tarefa_sem_data_nao_e_esquecida(esc, monkeypatch):
    i = tarefa(esc, esc.bruno, None)
    assert faltam(esc) == []
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-19")
    assert faltam(esc) == [i]


def test_prazo_do_dia_nao_fica_para_depois(esc):
    i = prazo(esc, QUINTA)
    x = conexao.onde_estamos(esc.banco, esc.bruno)["fechar"]["itens"][0]
    assert x["id"] == i and x["urgente"] and not x["pode_adiar"]
    with pytest.raises(Invalido, match="não pode ficar para depois"):
        responder(esc, i, "amanha")
    with pytest.raises(Invalido, match="comprovante"):
        responder(esc, i, "feito")


def test_prazo_adiado_ate_o_ultimo_dia_avisa(esc):
    i = prazo(esc, SEXTA, data_interna=QUINTA)
    r = responder(esc, i, "amanha")
    assert "último dia" in r["mensagem"] and campos_de(esc, i)["data_interna"] == SEXTA
    assert campos_de(esc, i)["data_fatal"] == SEXTA  # a fatal nunca se mexe


def test_o_que_espera_outra_pessoa_nao_e_perguntado(esc):
    i = prazo(esc, "2026-03-20", data_interna=QUINTA)
    entregar(esc, i, revisor="Carla")
    assert faltam(esc) == []


def test_travou_sobe_para_quem_controla_e_no_dia_seguinte_ao_socio(esc, monkeypatch):
    i = prazo(esc, "2026-03-25", data_interna=QUINTA)
    with pytest.raises(Invalido):
        responder(esc, i, "travou", " ")
    r = responder(esc, i, "travou", "Falta o laudo")
    assert "Dora vai ver" in r["mensagem"]
    assert faltam(esc) == []  # já respondeu hoje
    assert "Falta o laudo" in alertas(esc, esc.dora)[0]
    assert alertas(esc, esc.ana) == alertas(esc, esc.carla) == alertas(esc, esc.bruno) == []
    grupos = {g["titulo"]: g["itens"] for g in painel.ver(esc.banco, esc.ana)["atencao"]}
    assert grupos["Travado, precisa de ajuda"][0]["id"] == i
    monkeypatch.setenv("PAUTA_HOJE", SEXTA)
    assert faltam(esc) == [i] and "Falta o laudo" in alertas(esc, esc.ana)[0]
    responder(esc, i, "amanha")
    assert "travou" not in campos_de(esc, i) and alertas(esc, esc.dora) == []


def test_travado_na_vespera_ja_chega_ao_socio(esc):
    i = prazo(esc, SEXTA, data_interna=QUINTA)
    responder(esc, i, "travou", "Sem acesso ao sistema")
    assert alertas(esc, esc.ana) and alertas(esc, esc.dora)


def test_vespera_sem_peca_e_dia_sem_protocolo(esc, monkeypatch):
    i = prazo(esc, SEXTA)
    assert "Sem peça pronta" in alertas(esc, esc.dora)[0] and not alertas(esc, esc.ana)
    entregar(esc, i)
    assert not alertas(esc, esc.dora)
    monkeypatch.setenv("PAUTA_HOJE", SEXTA)
    assert "Falta protocolar" in alertas(esc, esc.ana)[0]


def test_tarefa_atrasada_sobe_sozinha(esc, monkeypatch):
    tarefa(esc, esc.bruno)
    monkeypatch.setenv("PAUTA_HOJE", SEGUNDA)  # dois dias úteis depois
    assert "Parada há 2 dias úteis" in alertas(esc, esc.dora)[0] and not alertas(esc, esc.ana)
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-19")
    assert alertas(esc, esc.ana)
    grupos = {g["titulo"] for g in painel.ver(esc.banco, esc.ana)["atencao"]}
    assert "Tarefa parada" in grupos


def test_adiar_todo_dia_aparece(esc, monkeypatch):
    i = tarefa(esc, esc.bruno)
    for dia in (QUINTA, SEXTA, SEGUNDA):
        monkeypatch.setenv("PAUTA_HOJE", dia)
        assert not alertas(esc, esc.dora)
        responder(esc, i, "amanha")
    assert "Adiada 3 vezes" in alertas(esc, esc.dora)[0]


def test_quem_controla_nao_escala_para_si(esc):
    """Item da própria controladoria sobe direto para o sócio."""
    i = tarefa(esc, esc.dora)
    responder(esc, i, "travou", "Sem resposta do cartório", esc.dora)
    assert not alertas(esc, esc.dora) and alertas(esc, esc.ana)


def test_carteira_grande_nao_esconde_nada(esc):
    with db.transacao(esc.banco) as con:
        for n in range(1200):
            campos = {"o_que": f"T{n}", "quem": esc.bruno.pessoa_id, "ate_quando": "2026-05-01"}
            campos |= {"ate_quando": QUINTA} if n < 20 else {}
            caderno.registrar_em(con, esc.ana, "tarefa", campos, avisar=False)
    assert len(faltam(esc)) == 20
    texto = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.bruno), "Lima")
    assert "e mais 5" in texto


def test_muitos_parados_viram_uma_frase(esc, monkeypatch):
    for n in range(5):
        tarefa(esc, esc.bruno, o_que=f"Tarefa {n}")
    monkeypatch.setenv("PAUTA_HOJE", SEGUNDA)
    assert len(alertas(esc, esc.dora)) == 1 and "5 trabalhos parados" in alertas(esc, esc.dora)[0]


def test_pela_ia_e_campos_do_sistema(esc):
    i = tarefa(esc, esc.bruno)
    v = caderno.ler(esc.banco, esc.bruno, i)["versao"]
    r = caderno.atualizar(esc.banco, esc.bruno, i, v, campos={"travou": "Falta a senha"})
    assert campos_de(esc, i)["travou_em"] == QUINTA and faltam(esc) == []
    for campos in ({"travou_em": "2026-01-01"}, {"adiada": 0}):
        with pytest.raises(EstadoProtegido):
            caderno.atualizar(esc.banco, esc.bruno, i, r["versao"], campos=campos)
    conexao.concluir_tarefa(esc.banco, esc.bruno, i)
    assert not {"travou", "travou_em"} & set(campos_de(esc, i))
    nova = tarefa(esc, esc.bruno, travou="Já nasceu travada")
    assert campos_de(esc, nova)["travou_em"] == QUINTA


def test_cada_um_responde_o_seu_e_quem_cobre_responde_o_do_ausente(esc):
    i = tarefa(esc, esc.bruno)
    with pytest.raises(SemPermissao):
        responder(esc, i, "feito", quem=esc.carla)
    ausencia = {
        "pessoa": esc.bruno.pessoa_id,
        "inicio": QUINTA,
        "fim": SEXTA,
        "cobre": esc.carla.pessoa_id,
    }
    caderno.registrar(esc.banco, esc.bruno, "ausencia", ausencia)
    assert faltam(esc, esc.carla) == [i]
    responder(esc, i, "feito", quem=esc.carla)


def test_sigiloso_sobe_so_para_quem_ve(esc):
    """Quem controla o caso não o enxerga: em vez de se perder, sobe direto para a sócia."""
    processo = esc.caso_completo(sigiloso=True)[2]["id"]
    campos = {
        "descricao": "Contestação",
        "processo": processo,
        "responsavel": esc.bruno.pessoa_id,
        "data_fatal": SEXTA,
    }
    caderno.registrar(esc.banco, esc.bruno, "prazo", campos)
    assert not alertas(esc, esc.carla) and not alertas(esc, esc.dora) and alertas(esc, esc.ana)


def test_painel_conta_os_quase_perdidos(esc):
    processo = esc.caso_completo()[2]["id"]
    for n, fatal in enumerate((QUINTA, SEXTA)):
        i = prazo(esc, fatal, processo, descricao=f"Peça {n}")
        entregar(esc, i, comprovante=True, protocolado_em=QUINTA)
    semana = {x["nome"]: x["valor"] for x in painel.ver(esc.banco, esc.ana)["semana"]}
    assert semana["Prazos cumpridos"] == "2" and semana["Prazos quase perdidos"] == "1"


class Canal:
    def __init__(self):
        self.textos, self.status = [], 200

    def __call__(self, r):
        self.textos.append(json.loads(r.content)["text"])
        return httpx.Response(self.status)


def ligar(esc, canal, lembretes="08:00,18:00"):
    url, mudo = "https://avisos.exemplo/x", lambda m: None
    return vigia.Vigia(esc.banco, url, "Lima", mudo, httpx.MockTransport(canal), lembretes)


def test_lembrete_so_sai_se_houver_o_que_responder(esc, monkeypatch):
    canal = Canal()
    v = ligar(esc, canal)
    quinta = datetime(2026, 3, 12)
    v.passo(quinta.replace(hour=8))
    assert canal.textos == []
    i = tarefa(esc, esc.bruno, o_que="Ligar para Maria")
    for hora in (7, 8, 8, 12, 18, 18, 19):
        v.passo(quinta.replace(hour=hora, minute=5))
    assert len(canal.textos) == 2
    assert "Bom dia" in canal.textos[0] and "fechar o dia" in canal.textos[1]
    assert "Maria" not in " ".join(canal.textos)
    monkeypatch.setenv("PAUTA_HOJE", "2026-03-14")  # sábado
    v.passo(datetime(2026, 3, 14, 8, 5))
    responder(esc, i, "feito")
    monkeypatch.setenv("PAUTA_HOJE", SEGUNDA)
    v.passo(datetime(2026, 3, 16, 8, 5))
    assert len(canal.textos) == 2


def test_lembrete_que_nao_saiu_tenta_de_novo_e_aparece(esc):
    canal = Canal()
    v, oito = ligar(esc, canal), datetime(2026, 3, 12, 8)
    tarefa(esc, esc.bruno)
    canal.status = 500
    v.passo(oito)
    v.passo(oito + timedelta(minutes=5))
    with db.leitura(esc.banco) as con:
        assert len(canal.textos) == 1 and vigia.alertas(con)
    canal.status = 200
    v.passo(oito + timedelta(minutes=11))
    with db.leitura(esc.banco) as con:
        assert len(canal.textos) == 2 and not vigia.alertas(con)


def test_prazo_do_dia_vira_aviso_no_comeco_da_tarde(esc, monkeypatch):
    canal = Canal()
    v, dia = ligar(esc, canal, "nenhum"), datetime(2026, 3, 12)
    i = prazo(esc, QUINTA)
    v.passo(dia.replace(hour=10))
    assert canal.textos == []
    v.passo(dia.replace(hour=13))
    v.passo(dia.replace(hour=14))
    assert len(canal.textos) == 1 and "vence hoje" in canal.textos[0]
    assert "Contestação" not in canal.textos[0]
    with db.transacao(esc.banco) as con:
        caderno.regravar(con, esc.bruno, i, {"situacao": "cumprido"}, "cumpriu")
    v.passo(dia.replace(hour=15))
    assert len(canal.textos) == 2 and "Nenhum prazo" in canal.textos[1]


@pytest.mark.parametrize("texto", ["8h", "08:00", "08:00,12:00,18:00"])
def test_hora_mal_escrita_aparece_ao_subir(texto):
    with pytest.raises(Invalido):
        vigia.ler_lembretes(texto)


def test_dias_uteis_contam_certo(monkeypatch):
    monkeypatch.setenv("PAUTA_HOJE", SEGUNDA)
    assert fechamento._uteis_desde(SEXTA, []) == 1 and fechamento._uteis_desde(SEGUNDA, []) == 0
    assert fechamento.proximo_util(date(2026, 3, 13), []) == date(2026, 3, 16)


def test_tela(esc, tmp_path):
    web = TestClient(criar_app(Config(banco=esc.banco, pasta_arquivos=tmp_path / "arq")))
    base = "/v/" + views.gerar(esc.banco, esc.bruno, "caixa")["url"].split("/")[2]
    assert "Fechar o dia" not in web.get(base + "/caixa").text
    assert "Tudo respondido" in web.get(base + "/fechar").text
    i, p = tarefa(esc, esc.bruno), prazo(esc, QUINTA)
    assert "Faltam 2 respostas" in web.get(base + "/caixa").text
    pagina = web.get(base + "/fechar").text
    assert "Fica para amanhã" in pagina and f"{base}/trabalho/{p}" in pagina
    r = web.post(base + "/fechar", json={"id": i, "resposta": "travou", "motivo": "Sem dado"})
    assert r.status_code == 200
    assert web.post(base + "/fechar", json={"id": p, "resposta": "amanha"}).status_code == 422
    assert web.post(base + "/fechar", json={"id": p, "resposta": "sumiu"}).status_code == 422
    assert "Falta uma resposta" in web.get(base + "/fechar").text
