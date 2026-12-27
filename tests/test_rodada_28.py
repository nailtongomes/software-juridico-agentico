"""O que cinco IAs erraram, ou fizeram a pessoa errar, na rodada da versão 2.8.0 (R-401 a R-411).
As frases são as que elas mandaram."""

from datetime import timedelta

import pytest
from conftest import Escritorio
from fastmcp import Client
from test_mcp import servir
from test_rodada_cega import abertura, dia, novo_prazo, outro_caso

from temis import (
    agenda,
    caderno,
    conexao,
    contexto,
    correio,
    db,
    fluxos,
    importacao,
    leitura_sql,
    markdown,
    meu_painel,
    pendencias,
    pessoas,
    trabalho,
    web,
)
from temis.config import Config
from temis.erros import Invalido, NaoEncontrado
from temis.relogio import hoje


def texto(r) -> str:
    return r.content[0].text


# ---------------------------------------------------------------- "já mandei a peça" (R-401)


@pytest.mark.parametrize(
    "dito",
    [
        "Carla informa que já protocolou a réplica; comprovante no e-mail dela.",
        "A Carla já protocolou a réplica da Maria Aparecida. Falta o comprovante, que está no "
        "e-mail dela.",
        "Réplica já enviada, segundo a Carla.",
        "Resolvido por ela na sexta",
    ],
)
def test_recado_no_prazo_nunca_vira_peca(esc: Escritorio, dito):
    _, _, processo = esc.caso_completo()
    p = novo_prazo(esc, processo)
    r = trabalho.entregar(esc.banco, esc.bruno, p["id"], texto=dito)
    assert "Nenhum arquivo foi criado" in r["mensagem"] and "comprovante" in r["mensagem"]
    assert not caderno.buscar(esc.banco, esc.ana, tipo="documento")["itens"]
    assert caderno.ler(esc.banco, esc.ana, p["id"])["campos"]["situacao"] == "cadastrado"


def test_na_tarefa_texto_curto_pode_ser_o_trabalho(esc: Escritorio):
    campos = {"o_que": "Escrever o aviso ao condomínio", "quem": esc.bruno.pessoa_id}
    um = caderno.registrar(esc.banco, esc.ana, "tarefa", campos)
    trabalho.entregar(esc.banco, esc.bruno, um["id"], texto="Prezados, a obra começa segunda.")
    assert len(caderno.buscar(esc.banco, esc.ana, tipo="documento")["itens"]) == 1
    campos["o_que"] = "Pedir a certidão"
    outra = caderno.registrar(esc.banco, esc.ana, "tarefa", campos)
    r = trabalho.entregar(esc.banco, esc.bruno, outra["id"], texto="O estagiário já enviou.")
    assert "Nenhum arquivo" in r["mensagem"]


# ---------------------------------------------------------------- o nome da pessoa (R-402)


def test_pedaco_de_nome_nao_escolhe_ninguem(esc: Escritorio):
    pessoas.criar_pessoa(esc.banco, "Juliana Prado", "advogado", "juliana@teste.adv.br")
    pessoas.criar_pessoa(esc.banco, "Anabela Reis", "advogado", "anabela@teste.adv.br")
    with db.leitura(esc.banco) as con:
        assert pessoas.resolver(con, "Ana") == esc.ana.pessoa_id  # nem Juliana, nem Anabela
        assert pessoas.resolver(con, "dra. carla") == esc.carla.pessoa_id
        assert pessoas.resolver(con, "Bru") == esc.bruno.pessoa_id
        assert pessoas.resolver(con, "costa") == esc.bruno.pessoa_id
        for dito in ("IA", "ia", "ias", "Dr.", "ulia", "elo"):  # "IA" era Carla D-ia-s
            with pytest.raises(NaoEncontrado):
                pessoas.resolver(con, dito)


# ---------------------------------------------------------------- número errado (R-403)

PLANILHA = (
    "Processo;Cliente;Prazo;O que fazer;Advogado\n"
    "0801234-56.2025.8.20.0001;Josué Pereira;{fatal};Recurso;Bruno Costa\n"
)


def test_digito_errado_nao_derruba_o_prazo(esc: Escritorio):
    fatal = hoje() + timedelta(days=20)
    tabela = PLANILHA.format(fatal=f"{fatal:%d/%m/%Y}")
    d = importacao.transcrever(esc.banco, esc.ana, "planilha", tabela)
    assert d["resultado"]["entram"] == 1 and not d["resultado"]["fora"]
    assert "abre uma pergunta" in markdown.importacao(d)
    importacao.gravar(esc.banco, esc.ana, d["id"])
    [prazo] = caderno.buscar(esc.banco, esc.ana, tipo="prazo")["itens"]
    assert prazo["campos"]["data_fatal"] == fatal.isoformat()
    with db.leitura(esc.banco) as con:
        [p] = pendencias.abertas(con, esc.bruno)
    assert "0801234-56.2025.8.20.0001" in p["o_que"]
    importacao.desfazer(esc.banco, esc.ana, d["id"])  # a pergunta sai junto
    with db.leitura(esc.banco) as con:
        assert not pendencias.abertas(con, esc.bruno)
    assert not caderno.buscar(esc.banco, esc.ana, tipo="processo")["itens"]


def test_coluna_inteira_errada_nao_vira_uma_pergunta_por_linha(esc: Escritorio):
    linhas = "".join(
        f"08{n:05d}-00.2025.8.20.0001;Cliente {n};Bruno Costa\n" for n in range(1000, 1030)
    )
    d = importacao.transcrever(esc.banco, esc.ana, "x", f"Processo;Cliente;Advogado\n{linhas}")
    assert d["resultado"]["entram"] == 30
    assert any("Só os 10 primeiros" in a["texto"] for a in d["resultado"]["alertas"])
    importacao.gravar(esc.banco, esc.ana, d["id"])
    with db.leitura(esc.banco) as con:
        assert len(pendencias.abertas(con, esc.bruno)) == 10


# ---------------------------------------------------------------- a chamada como a IA faz (R-404)


async def test_nome_trocado_e_campo_solto_vao_para_o_lugar(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as ia:
            assert "Revisional FIES" in texto(await ia.call_tool("buscar", {"q": "revisional"}))
            r = await ia.call_tool("contexto_do_caso", {"caso": caso["id"]})
            assert "Contexto do caso" in texto(r)
            solto = {"tipo": "tarefa", "o_que": "Ligar ao perito", "ate_quando": dia(9)}
            await ia.call_tool("registrar", {**solto, "campos": {"quem": "Bruno"}})
            [t] = caderno.buscar(esc.banco, esc.bruno, tipo="tarefa")["itens"]
            assert t["campos"]["quem"] == esc.bruno.pessoa_id
            pub = {"tipo": "publicacao", "teor": "Manifeste-se em 15 dias.", "data": dia(0)}
            await ia.call_tool("registrar", pub)
            [p] = caderno.buscar(esc.banco, esc.bruno, tipo="publicacao")["itens"]
            r = await ia.call_tool(
                "triar", {"id": p["id"], "destino": "tarefa", "o_que": "Ver o laudo"}
            )
            assert "Ver o laudo" in str(caderno.buscar(esc.banco, esc.bruno, tipo="tarefa"))


async def test_o_relato_dentro_de_campos_nao_se_perde(esc: Escritorio):
    campos = {
        "para": "temis",
        "tipo": "ideia",
        "o_que": "Avisar no WhatsApp quem precisa de atenção",
        "corpo_md": "Tentei o resumo por e-mail; esperava receber na segunda cedo.",
    }
    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["ana"]) as ia:
            r = await ia.call_tool("registrar", {"tipo": "pendencia", "campos": campos})
            assert "esperava receber na segunda cedo" in texto(r)
            nota = {"tipo": "tarefa", "campos": {"o_que": "Rever", "corpo_md": "Três pontos."}}
            await ia.call_tool("registrar", nota)
    [t] = caderno.buscar(esc.banco, esc.ana, tipo="tarefa")["itens"]
    assert caderno.ler(esc.banco, esc.ana, t["id"])["corpo_md"] == "Três pontos."


# ---------------------------------------------------------------- a carga da equipe (R-406)

PEDIDO = (
    "Resumo da carga da equipe: listar para mim quem da equipe está com mais trabalho nos "
    "próximos dias"
)


def test_o_fluxo_diz_que_a_segunda_ja_traz_a_carga(esc: Escritorio):
    d = fluxos.salvar(esc.banco, esc.ana, "toda segunda cedo", PEDIDO)
    dito = markdown.ensaio_do_fluxo(d)
    assert "sem fluxo" in dito and "segunda 08:00" in dito
    assert "Quem confere" not in dito  # não há caso
    assert d["nome"].endswith("…") and d["nome"][:-1] in PEDIDO
    assert PEDIDO[len(d["nome"]) - 1] in " ,.:"  # cortou entre palavras
    outro = fluxos.salvar(esc.banco, esc.ana, "todo dia 5", "Pagar as custas")
    assert not outro["ja_tem"]


@pytest.mark.parametrize(
    ("dito", "ficou"),
    [
        ("segunda", "segunda 08:00"),
        ("segunda cedo", "segunda 08:00"),
        ("toda segunda às 7h30", "segunda 07:30"),
        ("só segunda-feira 9:00", "segunda 09:00"),
        ("8:30", "08:30"),
        ("terça", ""),
        ("segunda 23:00", ""),
    ],
)
def test_ler_o_resumo_do_jeito_que_se_fala(dito, ficou):
    assert correio._ler_resumo(dito) == ficou


# ---------------------------------------------------------------- a agenda e o painel (R-407)


def test_no_domingo_a_agenda_nao_abre_na_semana_que_acabou(esc: Escritorio, monkeypatch):
    monkeypatch.setenv("TEMIS_HOJE", "2026-12-27")
    assert agenda.primeiro_dia().isoformat() == "2026-12-27"
    monkeypatch.setenv("TEMIS_HOJE", "2026-12-30")
    assert agenda.primeiro_dia().isoformat() == "2026-12-28"


def test_agenda_vazia_diz_qual_e_o_proximo(esc: Escritorio, monkeypatch):
    monkeypatch.setenv("TEMIS_HOJE", "2026-12-27")
    campos = {"o_que": "Reunião", "quando": "2027-01-25T14:30", "dono": esc.bruno.pessoa_id}
    c = caderno.registrar(esc.banco, esc.bruno, "compromisso", campos)
    dito = markdown.agenda(agenda.listar(esc.banco, esc.bruno))
    assert "Próximo: 25/01/2027, Reunião" in dito and c["id"] in dito
    bloco = next(
        b for b in meu_painel.ver(esc.banco, esc.bruno)["blocos"] if b["chave"] == "agenda"
    )
    assert bloco["lista"]["vazia"].startswith("Nada até 03/01. Próximo: segunda")
    assert "Reunião" in bloco["lista"]["vazia"]


def test_a_tarefa_mais_proxima_sai_de_para_depois(esc: Escritorio):
    def t(n, dias):
        return {"titulo": n, "data": dia(dias), "esperando": False}

    lista = [t("a", 29), t("b", 29), t("c", 60)]
    assert [x["titulo"] for x in web._as_proximas(lista)] == ["a", "b"]
    assert [x["titulo"] for x in web._as_proximas([t("a", 2), t("b", 6), t("c", 9)])] == ["a", "b"]
    assert web._as_proximas([{**t("a", 3), "esperando": True}]) == []


# ---------------------------------------------------------------- busca, contexto e aviso


def test_busca_junta_a_palavra_do_prazo_com_a_do_caso(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    p = novo_prazo(esc, processo, "Quesitos e assistente técnico")
    r = caderno.buscar(esc.banco, esc.bruno, "quesitos FIES")
    assert p["id"] in [x["id"] for x in r["itens"]]
    # só o nome do caso: vem o caso, e o que vence nele
    dito = markdown.busca(caderno.buscar(esc.banco, esc.bruno, "FIES"))
    assert "Próximo prazo aberto" in dito and p["id"] in dito
    # quem não vê o caso não fica sabendo dele
    _, sigiloso = outro_caso(esc, "Divórcio Farol", sigiloso=True)
    campos = {"descricao": "Contestação do divórcio", "processo": sigiloso["id"]}
    campos |= {"responsavel": esc.bruno.pessoa_id, "data_fatal": dia(9)}
    caderno.registrar(esc.banco, esc.bruno, "prazo", campos)
    assert caderno.buscar(esc.banco, esc.bruno, "contestação farol")["itens"]
    assert not caderno.buscar(esc.banco, esc.eva, "contestação farol")["itens"]


def test_contexto_mostra_o_que_ja_foi_entregue(esc: Escritorio):
    _, caso, _ = esc.caso_completo(participantes=[esc.caio.pessoa_id])
    campos = {"o_que": "Minutar os quesitos", "quem": esc.caio.pessoa_id, "caso": caso["id"]}
    t = caderno.registrar(esc.banco, esc.bruno, "tarefa", campos)
    trabalho.entregar(esc.banco, esc.caio, t["id"], texto="# Quesitos\n\n1. O perito pode dizer?")
    dito = markdown.contexto(contexto.contexto(esc.banco, esc.bruno, caso["id"]))
    assert "Caio Nunes já entregou" in dito and "falta Bruno Costa conferir" in dito


def test_quem_responde_pelo_caso_sabe_do_que_marcaram_nele(esc: Escritorio):
    _, caso, _ = esc.caso_completo(participantes=[esc.carla.pessoa_id])
    campos = {"o_que": "Reunião com a cliente", "quando": f"{dia(9)}T10:00", "caso": caso["id"]}
    caderno.registrar(esc.banco, esc.carla, "compromisso", campos | {"dono": esc.carla.pessoa_id})
    d = conexao.onde_estamos(esc.banco, esc.bruno)
    assert "marcou algo num caso seu" in str(d["novidades"])
    assert "Reunião com a cliente" in abertura(esc, esc.bruno)


# ---------------------------------------------------------------- arquivo e data


def test_csv_com_virgula_vai_sem_a_marca_do_excel():
    d = {"colunas": ["NR_PROCESSO"], "linhas": [["1"]]}
    assert leitura_sql.em_csv(d, ",").startswith(b"NR_PROCESSO")
    assert leitura_sql.em_csv(d, ";").startswith(b"\xef\xbb\xbfNR_PROCESSO")


def test_publicacao_de_domingo_pede_para_confirmar(esc: Escritorio):
    campos = {"teor": "Manifeste-se em 15 dias.", "disponibilizada_em": "2026-12-27"}
    r = conexao.registrar(esc.banco, esc.dora, "publicacao", campos=campos)
    dito = str(r["alertas"])
    assert "fim de semana" in dito and "recesso" in dito and "confirme com a pessoa" in dito
    campos = {"teor": "Vista por 5 dias.", "disponibilizada_em": "2026-11-26"}
    r = conexao.registrar(esc.banco, esc.dora, "publicacao", campos=campos)
    assert "sem expediente" not in str(r.get("alertas"))


def test_resumo_so_na_segunda(esc: Escritorio, monkeypatch):
    cfg = Config(
        banco=esc.banco, email_servidor="localhost:25", email_de="t@x.example", _env_file=None
    )
    enviados = []
    monkeypatch.setattr(correio, "por_smtp", lambda *a: enviados.append(a[1:]) or "")
    with pytest.raises(Invalido, match="só na segunda"):
        correio.configurar(esc.banco, esc.ana, cfg, resumo="terça cedo")
    r = correio.configurar(esc.banco, esc.ana, cfg, email="ana@teste.adv.br", resumo="segunda")
    assert r["resumo"] == "segunda 08:00" and "toda segunda" in r["mensagem"]
