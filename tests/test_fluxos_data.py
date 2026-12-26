"""Rotinas por data, por silêncio e ao abrir um caso (R-274 a R-277)."""

from datetime import date, datetime, timedelta

import pytest
from conftest import Escritorio

from pauta import caderno, conexao, db, diario, fluxos, gatilhos, markdown, rotinas, silencio
from pauta.erros import Invalido, NaoEncontrado, SemPermissao
from pauta.relogio import hoje


def tarefas(esc: Escritorio, ator=None) -> list[dict]:
    return caderno.buscar(esc.banco, ator or esc.ana, tipo="tarefa", limite=100)["itens"]


def feito(esc: Escritorio, quem, tarefa_id: str) -> None:
    versao = caderno.ler(esc.banco, quem, tarefa_id)["versao"]
    caderno.atualizar(esc.banco, quem, tarefa_id, versao, {"situacao": "feito"})


def criar(esc: Escritorio, ator, quando: str, fazer: str, quem=None, **k):
    return fluxos.salvar(esc.banco, ator, quando, fazer, quem, confirmar=True, **k)


def voltar(esc: Escritorio, dias: int, nota: str | None = None) -> None:
    """Como se a rotina tivesse começado, ou a nota entrado, tantos dias antes."""
    dia = (hoje() - timedelta(days=dias)).isoformat()
    with db.transacao(esc.banco) as con:
        if nota:
            con.execute(
                "UPDATE nota SET criada_em = ?, atualizada_em = ? WHERE id = ?",
                (f"{dia}T12:00:00+00:00", f"{dia}T12:00:00+00:00", nota),
            )
        else:
            con.execute("UPDATE fluxo SET desde = ?", (dia,))


@pytest.mark.parametrize(
    ("dito", "volta"),
    [
        ("toda segunda", "toda semana: segunda"),
        ("Toda terça-feira e quinta-feira", "toda semana: terça, quinta"),
        ("todas as segundas e sextas", "toda semana: segunda, sexta"),
        ("toda semana", "toda semana: segunda"),
        ("todo dia", "todo dia útil"),
        ("todos os dias úteis", "todo dia útil"),
        ("todo dia 5", "no dia 5, todo mês"),
        ("todo dia 5 e 20", "no dia 5 e 20, todo mês"),
        ("todo dia 1º", "no dia 1, todo mês"),
        ("todo dia primeiro do mês", "no dia 1, todo mês"),
        ("todo mês no dia 10", "no dia 10, todo mês"),
        ("a cada 15 dias", "a cada 15 dias"),
        ("de quinze em quinze dias", "a cada 15 dias"),
        ("a cada duas semanas", "a cada 14 dias"),
        ("a cada 3 meses", "no mesmo dia de hoje, a cada 3 meses"),
        ("último dia útil do mês", "no último dia útil do mês"),
        (
            "Cliente sem notícia há 30 dias",
            "cliente com caso em andamento e sem notícia há 30 dias",
        ),
        (
            "quando houver cliente sem contato há mais de um mês",
            "cliente com caso em andamento e sem notícia há 30 dias",
        ),
        (
            "processo parado há noventa dias",
            "processo ativo, sem prazo aberto e sem nada novo há 90 dias",
        ),
        ("caso novo", "ao abrir um caso"),
        ("quando abrir um caso de família", "ao abrir um caso da área “familia”"),
        ("novo caso da área trabalhista", "ao abrir um caso da área “trabalhista”"),
    ],
)
def test_entende_como_a_pessoa_fala(dito, volta):
    assert gatilhos.dizer(gatilhos.entender(dito)) == volta


@pytest.mark.parametrize("dito", ["sentença improcedente", "penhora", "todos os réus citados", ""])
def test_publicacao_continua_sendo_publicacao(dito):
    assert gatilhos.entender(dito) is None


@pytest.mark.parametrize(
    "dito",
    ["toda segunda às 9h", "todo dia 32", "todo dia 5 de abril", "a cada tanto", "cliente sem dó"]
    + ["cliente sem notícia há 2 dias", "toda segunda ou terça se der", "a cada 0 dias"],
)
def test_o_que_nao_entende_diz_em_vez_de_calar(dito):
    with pytest.raises(Invalido):
        gatilhos.entender(dito)


def test_dias_em_que_cai():
    def todas(dito, desde, ate):
        r, d, achadas = gatilhos.entender(dito), date.fromisoformat(desde), []
        x = d
        while x <= date.fromisoformat(ate):
            if gatilhos.cai(r, x, d):
                achadas.append(f"{x:%d/%m}")
            x += timedelta(days=1)
        return achadas

    # 2/3/2026 é segunda. No dia em que se cria, ainda não cai
    assert todas("toda segunda", "2026-03-02", "2026-03-20") == ["09/03", "16/03"]
    assert todas("todo dia 31", "2026-01-31", "2026-04-30") == ["28/02", "31/03", "30/04"]
    assert todas("a cada 15 dias", "2026-03-02", "2026-04-02") == ["17/03", "01/04"]
    assert todas("a cada 3 meses", "2026-01-10", "2026-08-01") == ["10/04", "10/07"]
    assert todas("último dia útil do mês", "2026-05-01", "2026-06-30") == ["29/05", "30/06"]
    assert todas("primeiro dia útil do mês", "2026-04-15", "2026-06-05") == ["04/05", "01/06"]
    assert todas("todo dia", "2026-04-17", "2026-04-22") == ["20/04", "22/04"]  # 21 é feriado


def test_por_data_cria_uma_vez_e_nao_empilha(esc: Escritorio):
    previa = fluxos.salvar(esc.banco, esc.ana, "a cada 7 dias", "Conferir depósitos", "Dora")
    assert not previa["confirmado"] and len(previa["proximas"]) == 3
    assert all(x["do_pauta"] for x in fluxos.listar(esc.banco, esc.ana)["fluxos"])
    criar(esc, esc.ana, "a cada 7 dias", "Conferir depósitos\nNo extrato e no processo.", "Dora")
    assert fluxos.rodar(esc.banco) == 0  # no dia em que se cria, nada
    voltar(esc, 8)
    assert fluxos.rodar(esc.banco) == 1  # o servidor estava desligado ontem: não perde a vez
    assert fluxos.rodar(esc.banco) == 0
    (t,) = tarefas(esc, esc.dora)
    assert t["titulo"] == "Conferir depósitos" and t["campos"]["quem"] == esc.dora.pessoa_id
    assert date.fromisoformat(t["campos"]["ate_quando"]) >= hoje() - timedelta(days=1)
    # a semana virou e a de antes está aberta: outra igual só empilharia
    voltar(esc, 14)
    assert fluxos.rodar(esc.banco) == 0 and len(tarefas(esc)) == 1
    feito(esc, esc.dora, t["id"])
    voltar(esc, 21 + 5)
    assert fluxos.rodar(esc.banco) == 1


def test_pausar_e_religar_nao_cobra_o_que_passou(esc: Escritorio):
    criar(esc, esc.ana, "a cada 7 dias", "Conferir depósitos")
    voltar(esc, 8)
    assert "parado" in fluxos.ligar(esc.banco, esc.ana, "conferir depósitos", False)["mensagem"]
    assert fluxos.rodar(esc.banco) == 0
    fluxos.ligar(esc.banco, esc.ana, "Conferir depósitos", True)
    assert fluxos.rodar(esc.banco) == 0


def test_cada_um_cria_para_si_e_a_equipe_e_da_controladoria(esc: Escritorio):
    criar(esc, esc.bruno, "toda segunda", "Rever a minha pauta")
    for args in (("toda segunda", "Ligar", "Carla"), ("cliente sem notícia há 30 dias", "Avisar")):
        with pytest.raises(SemPermissao):
            criar(esc, esc.bruno, *args)
    with pytest.raises(SemPermissao):
        criar(esc, esc.robo, "toda segunda", "Ler tudo")
    with pytest.raises(SemPermissao):
        fluxos.salvar(esc.banco, esc.bruno, "sentença", "Leia")
    assert [x["nome"] for x in fluxos.listar(esc.banco, esc.bruno)["fluxos"]] == [
        "Rever a minha pauta"
    ]
    assert fluxos.listar(esc.banco, esc.carla)["fluxos"] == []
    with pytest.raises(NaoEncontrado):
        fluxos.ligar(esc.banco, esc.carla, "Rever a minha pauta", False)
    with pytest.raises(Invalido):  # nem por cima da de outra pessoa
        criar(esc, esc.carla, "toda terça", "Rever a minha pauta")


def test_cliente_sem_noticia(esc: Escritorio):
    _, caso, processo = esc.caso_completo()
    criar(esc, esc.dora, "cliente sem notícia há 30 dias", "Mandar notícia, em linguagem simples")
    assert fluxos.rodar(esc.banco) == 0  # acabou de entrar
    voltar(esc, 45, caso["id"])
    previa = fluxos.salvar(esc.banco, esc.dora, "cliente sem notícia há 30 dias", "Outra coisa")
    assert previa["total"] == 1
    assert fluxos.rodar(esc.banco) == 1
    (t,) = [x for x in tarefas(esc) if x["titulo"].startswith("Mandar notícia")]
    assert t["caso_id"] == caso["id"] and t["campos"]["quem"] == esc.bruno.pessoa_id
    assert fluxos.rodar(esc.banco) == 0
    # feita, o tempo recomeça: a notícia pode ter ido por telefone
    feito(esc, esc.bruno, t["id"])
    with db.leitura(esc.banco) as con:
        r = gatilhos.entender("cliente sem notícia há 30 dias")
        ident = con.execute("SELECT id FROM fluxo WHERE criado_por IS NOT NULL").fetchone()[0]
        assert silencio.calados(con, r, ident) == []


def test_silencio_nao_despeja_a_carteira(esc: Escritorio):
    for n in range(6):
        cli = caderno.registrar(esc.banco, esc.ana, "cliente", {"nome": f"Cliente {n}"})["id"]
        caso = caderno.registrar(
            esc.banco,
            esc.ana,
            "caso",
            {"titulo": f"Caso {n}", "cliente": cli, "responsavel": "Bruno", "controlador": "Dora"},
        )["id"]
        voltar(esc, 40 + n, caso)
    criar(esc, esc.ana, "cliente sem notícia há 30 dias", "Dar notícia")
    assert fluxos.rodar(esc.banco) == fluxos.POR_PESSOA
    assert {x["titulo"] for x in tarefas(esc)} == {  # os mais antigos primeiro
        f"Dar notícia: Cliente {n}" for n in (5, 4, 3)
    }


def test_processo_parado_so_o_esquecido(esc: Escritorio):
    _, caso, processo = esc.caso_completo()
    criar(esc, esc.dora, "processo parado há 90 dias", "Ver o andamento e dizer se peticiona")
    dados = {"descricao": "Réplica", "processo": processo["id"], "responsavel": "Bruno"}
    prazo = caderno.registrar(
        esc.banco, esc.bruno, "prazo", {**dados, "data_fatal": str(hoje() + timedelta(days=9))}
    )
    voltar(esc, 120, processo["id"])
    voltar(esc, 120, prazo["id"])
    assert fluxos.rodar(esc.banco) == 0  # há prazo aberto: não está esquecido
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE nota SET arquivada = 1 WHERE tipo = 'prazo'")
    assert fluxos.rodar(esc.banco) == 1


def test_caso_novo_ja_nasce_com_as_tarefas_da_casa(esc: Escritorio):
    criar(
        esc,
        esc.ana,
        "caso novo de família",
        "- Procuração assinada\n- Pedir documentos\n3. Redigir a inicial",
        nome="Abertura família",
    )
    cli = caderno.registrar(esc.banco, esc.ana, "cliente", {"nome": "Rita"})["id"]
    dados = {"cliente": cli, "responsavel": "Bruno", "controlador": "Dora"}
    r = caderno.registrar(
        esc.banco, esc.ana, "caso", {**dados, "titulo": "Divórcio", "area": "Família e Sucessões"}
    )
    assert any("“Pedir documentos” para Bruno" in a for a in r["alertas"])
    assert {x["titulo"] for x in tarefas(esc, esc.bruno)} == {
        "Procuração assinada",
        "Pedir documentos",
        "Redigir a inicial",
    }
    caderno.registrar(esc.banco, esc.ana, "caso", {**dados, "titulo": "X", "area": "Cível"})
    assert len(tarefas(esc)) == 3
    r = caderno.registrar(esc.banco, esc.ana, "caso", {**dados, "titulo": "Y"})
    assert any("sem `area`" in a for a in r["alertas"])  # não calar


def test_quem_saiu_nao_leva_os_outros_e_alguem_fica_sabendo(esc: Escritorio):
    criar(esc, esc.ana, "a cada 7 dias", "Do Bruno", "Bruno")
    criar(esc, esc.ana, "a cada 7 dias", "Da Dora", "Dora")
    voltar(esc, 7)
    with db.transacao(esc.banco) as con:
        con.execute("UPDATE pessoa SET ativo = 0 WHERE id = ?", (esc.bruno.pessoa_id,))
    assert fluxos.rodar(esc.banco) == 1
    alertas = conexao.onde_estamos(esc.banco, esc.ana)["alertas"]
    assert any("“Do Bruno” não rodou" in a for a in alertas), alertas


def test_tarefa_que_se_repete_aponta_a_rotina(esc: Escritorio):
    with pytest.raises(Invalido, match="o que se repete é fluxo: `fluxos`"):
        caderno.registrar(esc.banco, esc.ana, "tarefa", {"o_que": "Cobrar", "repete": "todo mês"})


def test_robo_uma_vez_por_dia_e_falha_aparece(esc: Escritorio, monkeypatch):
    robo = rotinas.DosFluxos(esc.banco, lambda _: None)
    vezes = []
    monkeypatch.setattr(fluxos, "rodar", lambda b: vezes.append(b) or 0)
    dia = datetime(2026, 3, 2, 4, 59)
    robo.passo(dia)
    assert not vezes
    for minuto in (0, 1, 2):
        robo.passo(dia.replace(hour=5, minute=minuto))
    assert len(vezes) == 1

    def quebra(_):
        raise OSError("disco cheio")

    monkeypatch.setattr(fluxos, "rodar", quebra)
    robo.passo(dia + timedelta(days=1, hours=1))
    with db.leitura(esc.banco) as con:
        assert any("disco cheio" in a for a in diario.alertas(con))


def test_a_ia_recebe_a_previa_em_portugues(esc: Escritorio):
    d = fluxos.salvar(esc.banco, esc.ana, "todo dia 5", "Cobrar os honorários do mês", "Dora")
    texto = markdown.ensaio_do_fluxo(d)
    assert "no dia 5, todo mês" in texto and "Dora" in texto and "Nada foi gravado" in texto
    criar(esc, esc.ana, "todo dia 5", "Cobrar os honorários do mês", "Dora")
    lista = markdown.fluxos(fluxos.listar(esc.banco, esc.ana))
    assert "Cobrar os honorários do mês" in lista and "Próxima:" in lista
    assert "Quando chegar" not in markdown.fluxos(fluxos.listar(esc.banco, esc.bruno))
