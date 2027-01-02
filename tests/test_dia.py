"""A lista do dia: três blocos, iguais na conversa e na tela, e nada entra sem dono."""

import re
from datetime import timedelta

import pytest
from conftest import Escritorio
from fastapi.testclient import TestClient
from fastmcp import Client
from test_mcp import servir, texto

from prumo import (
    agentes,
    caderno,
    chegou,
    conexao,
    correio,
    db,
    demonstracao,
    dia,
    documentos,
    fora,
    markdown,
    trabalho,
    views,
)
from prumo.config import Config
from prumo.erros import SemPermissao
from prumo.main import criar_app
from prumo.relogio import hoje

HOST = "http://127.0.0.1"
PECA = "# Notificação\n\nComunicamos o que segue." + " Texto da peça." * 40


def em(n: int) -> str:
    return (hoje() + timedelta(days=n)).isoformat()


def reg(esc, autor, tipo, /, **campos) -> str:
    return caderno.registrar(esc.banco, autor, tipo, campos)["id"]


def lista(esc, quem) -> dict:
    return conexao.onde_estamos(esc.banco, quem)


def fios(d: dict) -> list[dict]:
    return [f for bloco in d["dia"].values() if isinstance(bloco, list) for f in bloco]


def conversa(esc, quem) -> str:
    return markdown.onde_estamos(lista(esc, quem), "Teste")


@pytest.fixture
def site(esc: Escritorio):
    with TestClient(criar_app(Config(banco=esc.banco, url_publica=HOST))) as c:
        yield c


def coletor(esc) -> str:
    r = agentes.criar(esc.banco, esc.ana, {"nome": "Coletor"}, pode=["tribunal"])
    return "/agente/" + r["url"].split("/agente/")[1].split("/")[0]


def mandar(site, base: str, assunto: str, linhas: list[dict]) -> str:
    """O que a IA de fora recebe de volta."""
    r = site.post(f"{base}/dados", json={"sistema": "PJe", "assunto": assunto, "linhas": linhas})
    assert r.status_code == 200, r.text
    assert not r.json()["fora"], r.text
    return r.text


def tela(esc, site, quem) -> str:
    return site.get(views.gerar(esc.banco, quem, "caixa")["caminho"]).text


# ---------------------------------------------------------------- a mesma lista, nos dois lugares


def test_a_conversa_e_a_tela_trazem_os_mesmos_assuntos(tmp_path):
    """Duas listas diferentes foi o que mais confundiu as IAs no teste cego."""
    banco = tmp_path / "demo.db"
    db.migrar(banco)
    gente, _ = demonstracao.criar_equipe(banco)
    demonstracao.popular(banco, gente)
    cheio = 0
    with TestClient(criar_app(Config(banco=banco))) as site:
        for quem in gente.values():
            if quem.papel == "agente":
                continue
            d = conexao.onde_estamos(banco, quem)
            dito = markdown.onde_estamos(d, "Demo")
            pagina = site.get(views.gerar(banco, quem, "caixa")["caminho"]).text
            assert re.findall(r"^## (Vence logo|Decidir agora|Mudou)\b", dito, re.M) == [
                *("Vence logo", "Decidir agora", "Mudou")
            ]
            assert len(re.findall(r"^## ", dito, re.M)) <= 4  # a quarta é a montagem do escritório
            ids = [f["id"] for f in fios(d)]
            assert len(ids) == len(set(ids)), "um assunto aparece uma vez só"
            for f in fios(d):
                cheio += 1
                if f["tipo"] != "aviso":
                    assert f'data-fio="{f["id"]}"' in pagina, (quem.nome, f["titulo"])
                if re.match(r"[a-z]+_\w{8}$", f["id"]):
                    assert f"`{f['id']}`" in dito, (quem.nome, f["titulo"])
    assert cheio > 30, "a demonstração precisa encher os blocos, senão o teste não prova nada"


def test_o_que_falta_no_prazo_fica_no_prazo(esc: Escritorio, site):
    _, _, processo = esc.caso_completo()
    p = reg(
        *(esc, esc.dora, "prazo"),
        **{"descricao": "Contestação", "processo": processo["id"], "data_fatal": em(9)},
        responsavel=esc.bruno.pessoa_id,
    )
    d = lista(esc, esc.bruno)
    (fio,) = [f for f in fios(d) if f["id"] == p]
    assert fio["pede"] == "falta você confirmar a data" and fio["primeiro"]
    assert not [f for f in d["dia"]["espera"] if f["tipo"] == "conferir"]
    dito = conversa(esc, esc.bruno)
    assert dito.count(p) == 1 and "falta conferir (`conferir`)" in dito
    pagina = tela(esc, site, esc.bruno)
    assert "Falta você confirmar a data" in pagina and "Sim, a data está certa" in pagina
    # um comentário sobre ele também não abre outra linha
    caderno.registrar(esc.banco, esc.dora, "comentario", {"sobre": p}, corpo_md="Falta o laudo.")
    d = lista(esc, esc.bruno)
    if d["novidades"]:
        assert [f for f in fios(d) if f["id"] == p][0]["novas"]


def test_o_proximo_prazo_abre_a_lista_e_o_que_pede_nunca_se_dobra(esc: Escritorio):
    _, _, processo = esc.caso_completo()
    for n in range(12):
        reg(esc, esc.bruno, "tarefa", o_que=f"Tarefa {n}", quem="Bruno", ate_quando=em(1))
    p = reg(
        *(esc, esc.dora, "prazo"),
        **{"descricao": "Recurso", "processo": processo["id"], "data_fatal": em(40)},
        responsavel=esc.bruno.pessoa_id,
    )
    d = lista(esc, esc.bruno)["dia"]
    assert d["vence"][0]["id"] == p
    assert len(d["vence"]) == dia.NO_BLOCO and d["vence_depois"]
    dito = conversa(esc, esc.bruno)
    assert "mais adiante:" in dito and "e mais 2 prazos internos fora desta lista" in dito


# ---------------------------------------------------------------- nada entra sem cair em alguém


def _publicacao(esc, site, base):
    linha = {"processo": base["numero"], "teor": "Intime-se a parte autora. Prazo de 5 dias."}
    mandar(site, base["url"], "publicacoes", [{**linha, "disponibilizada_em": em(0)}])


def _movimentacao(esc, site, base):
    linha = {"processo": base["numero"], "texto": "Juntada de petição de acordo", "data": em(-1)}
    r = mandar(site, base["url"], "movimentacoes", [linha])
    assert "“Mudou”" in r


def _processo_novo(esc, site, base):
    linha = {"numero": "0801234-02.2026.8.20.5001", "cliente": "João da Silva"}
    mandar(site, base["url"], "processos_novos", [linha])


def _documento_do_cliente(esc, site, base):
    ver = {"caso": base["caso"]["id"]}
    documentos.receber(esc.banco, esc.bruno, ver, "João", "Segue", "https://example.com/drive/rg")


def _de_fora(esc, site, base):
    r = fora.levar(esc.banco, esc.bruno, base["tarefa"], HOST)
    site.post(f"{r['url']}/{base['tarefa']}", json={"texto": PECA})


def _da_agente(esc, site, base):
    reg(esc, esc.robo, "chegada", resumo="O cliente mandou o boleto")


def _do_colega(esc, site, base):
    reg(esc, esc.carla, "pedido", o_que="Revisar a minuta", para="Bruno")


PORTAS = {
    f.__name__.strip("_"): f
    for f in (
        *(_publicacao, _documento_do_cliente, _movimentacao, _processo_novo),
        *(_de_fora, _da_agente, _do_colega),
    )
}


@pytest.mark.parametrize("porta", PORTAS)
def test_cada_porta_de_entrada_cai_na_lista_de_alguem(esc: Escritorio, site, porta):
    """O andamento mandado pela IA do Astrea sumia: ninguém o via (R-441)."""
    _, caso, processo = esc.caso_completo()
    base = {
        "caso": caso,
        "numero": caderno.ler(esc.banco, esc.ana, processo["id"])["titulo"],
        "tarefa": reg(esc, esc.bruno, "tarefa", o_que="Minutar", quem="Bruno", caso=caso["id"]),
        "url": coletor(esc),
    }
    gente = (esc.ana, esc.bruno, esc.carla, esc.dora, esc.eva, esc.caio)

    def retrato() -> list[str]:
        r = []
        for p in gente:
            for f in fios(lista(esc, p)):
                resto = [f["pede"], len(f["confere"]), len(f["novas"])]
                r.append(f"{p.nome} {f['tipo']} {f['titulo']} {resto}")
        return r

    antes = retrato()
    PORTAS[porta](esc, site, base)
    assert [x for x in retrato() if x not in antes], "entrou e ninguém ficou sabendo"


def test_andamento_vai_ao_responsavel_e_o_antigo_so_ao_historico(esc: Escritorio, site):
    _, _, processo = esc.caso_completo()
    numero = caderno.ler(esc.banco, esc.ana, processo["id"])["titulo"]
    url = coletor(esc)
    r = mandar(
        site, url, "movimentacoes", [{"processo": numero, "texto": "Conclusos", "data": em(-90)}]
    )
    assert "só no histórico" in r and not lista(esc, esc.bruno)["novidades"]
    varios = [
        {"processo": numero, "texto": f"Juntada de petição {n}", "data": em(-n)}
        for n in range(1, 4)
    ]
    r = mandar(site, url, "movimentacoes", varios)
    assert "lista de quem responde" in r
    (n,) = lista(esc, esc.bruno)["novidades"]  # um por processo, com os últimos
    assert n["motivo"] == "andamento" and "Juntada de petição 1" in n["trecho"]
    assert "Andamento novo no tribunal" in tela(esc, site, esc.bruno)
    # repetido não avisa outra vez
    conexao.marcar_visto(esc.banco, esc.bruno)
    assert "Nada de novo" in mandar(site, url, "movimentacoes", varios)
    assert not lista(esc, esc.bruno)["novidades"]


def test_o_que_voltou_de_outra_ia_espera_quem_levou(esc: Escritorio, site):
    """No prazo do próprio advogado, a peça voltava e ninguém tinha como conferir (R-442)."""
    _, _, processo = esc.caso_completo()
    p = reg(
        *(esc, esc.dora, "prazo"),
        **{"descricao": "Réplica", "processo": processo["id"], "data_fatal": em(9)},
        responsavel=esc.bruno.pessoa_id,
    )
    r = fora.levar(esc.banco, esc.bruno, p, HOST)
    assert site.post(f"{r['url']}/{p}", json={"texto": PECA}).status_code == 200
    (doc,) = trabalho.ficha(esc.banco, esc.bruno, p)["entregas"]
    (c,) = [x for x in lista(esc, esc.bruno)["para_conferir"] if x["tipo"] == "documento"]
    assert c["id"] == doc["id"] and c["de_fora"]
    assert "a pessoa lê antes de usar" in conversa(esc, esc.bruno)
    trabalho.conferir(esc.banco, esc.bruno, doc["id"], True)
    # o que a própria pessoa entrega continua sem poder conferir (R-04)
    seu = trabalho.entregar(esc.banco, esc.bruno, p, texto=PECA + " Outra versão.")
    with pytest.raises(SemPermissao):
        trabalho.conferir(esc.banco, esc.bruno, seu["id"], True)


# ---------------------------------------------------------------- dois avisos que faltavam


def test_tarefa_depois_do_fatal_avisa(esc: Escritorio):
    _, caso, processo = esc.caso_completo()
    p = reg(
        *(esc, esc.dora, "prazo"),
        **{"descricao": "Quesitos", "processo": processo["id"], "data_fatal": em(9)},
        responsavel=esc.bruno.pessoa_id,
    )
    campos = {"o_que": "Falar com o perito", "quem": "Bruno", "ate_quando": em(5)}
    t = caderno.registrar(esc.banco, esc.bruno, "tarefa", campos | {"origem": p})
    assert "Passa da data fatal" not in str(t.get("alertas"))
    r = caderno.atualizar(esc.banco, esc.bruno, t["id"], t["versao"], {"ate_quando": em(12)})
    assert "Passa da data fatal" in r["alertas"][0] and "Quesitos" in r["alertas"][0]
    # adiar de novo já não pula prazo nenhum além do que ela serve; a solta, no mesmo caso, sim
    solta = campos | {"caso": caso["id"]}
    s = caderno.registrar(esc.banco, esc.bruno, "tarefa", solta)
    r = caderno.atualizar(esc.banco, esc.bruno, s["id"], s["versao"], {"ate_quando": em(12)})
    assert "Passa da data fatal" in r["alertas"][0]


def test_o_convite_de_fora_mostra_o_choque_na_agenda(esc: Escritorio):
    d = hoje() + timedelta(days=6)
    reg(esc, esc.bruno, "compromisso", o_que="Perícia", quando=f"{d}T14:00", dono="Bruno")
    for texto_, choca in (
        (f"Pode fazer uma audiência no dia {d:%d/%m/%Y}, às 14h?", True),
        (f"Pode fazer uma audiência em {d:%d/%m}?", True),
        (f"Pode ser em {d + timedelta(days=1):%d/%m/%Y}?", False),
        ("Processo 0801234-02.2026, valor 31/02", False),
    ):
        with db.leitura(esc.banco) as con:
            dito = chegou._na_agenda(con, esc.bruno, texto_)
        assert ("14:00 Perícia" in dito) is choca, texto_


def test_sem_email_no_servidor_a_ia_nao_insiste(esc: Escritorio):
    cfg = Config(banco=esc.banco, _env_file=None)
    r = correio.configurar(esc.banco, esc.bruno, cfg, "b@exemplo.com", "urgente")
    assert not r["ligado"] and "não tente de novo" in r["mensagem"]


# ---------------------------------------------------------------- pela IA


async def test_o_que_a_novidades_fazia_continua_a_uma_chamada(esc: Escritorio):
    _, caso, _ = esc.caso_completo()
    reg(esc, esc.dora, "tarefa", o_que="Ligar ao perito", quem="Bruno", caso=caso["id"])
    reg(esc, esc.eva, "compromisso", o_que="Visita", quando=f"{em(2)}T09:00", dono="Bruno")

    async def _(ia, nome, **dados):
        return texto(await ia.call_tool(nome, dados))

    with servir(esc) as url:
        async with Client(url, auth=esc.tokens["bruno"]) as ia:
            assert "novidades" not in {f.name for f in await ia.list_tools()}
            r = await _(ia, "onde_estamos", desde=em(-1))
            assert "cursor" in r and "Visita" in r and "## Vence logo" not in r
            assert "Contou" in await _(ia, "onde_estamos")
            await _(ia, "conferir", id="mudou", certo=True)
            assert "Contou" not in await _(ia, "onde_estamos")
            r = await _(ia, "painel", relatorio={"tipo": "historico", "caso": caso["id"]})
            assert "Linha do tempo" in r and "Dora Melo" in r
            with pytest.raises(Exception, match="não tem cliente"):
                await _(ia, "painel", relatorio={"tipo": "historico", "cliente": "x"})
            # os nomes que a IA costuma trocar
            r = await _(ia, "agenda", de=em(0), ate=em(3))
            assert "Visita" in r
            assert "Revisional" in await _(ia, "buscar", texto="FIES", campos={"tipo": "caso"})


def test_o_processo_a_rever_diz_o_que_fazer_e_nao_mostra_zero(esc: Escritorio):
    """Só o número do processo, com "0 min", não dizia nada a quem cobre as férias do colega."""
    _, _, processo = esc.caso_completo()
    v = caderno.ler(esc.banco, esc.bruno, processo["id"])["versao"]
    amanha = (hoje() + timedelta(days=1)).isoformat()
    caderno.atualizar(esc.banco, esc.bruno, processo["id"], v, {"proxima_revisao": amanha})
    falta = {"pessoa": "Bruno", "inicio": hoje().isoformat(), "fim": amanha, "cobre": "Ana"}
    conexao.registrar(esc.banco, esc.bruno, "ausencia", campos=falta)
    dela = conexao.onde_estamos(esc.banco, esc.ana)
    rever = next(f for f in dela["dia"]["vence"] if f["id"] == processo["id"])
    assert rever["titulo"].startswith("Rever o processo") and not rever["tempo"]
    assert "0 min" not in markdown.onde_estamos(dela, "Teste")
