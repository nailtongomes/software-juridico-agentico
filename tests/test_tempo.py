"""O tempo de cada item, quem está mais livre e o que mudou de lugar com o corte (R-447 a R-449)."""

import json
from datetime import timedelta

from conftest import Escritorio

from prumo import caderno, conexao, db, markdown, tempo
from prumo.relogio import hoje


def dia(n: int) -> str:
    return (hoje() + timedelta(days=n)).isoformat()


def reg(esc, autor, tipo, /, **campos) -> dict:
    return conexao.registrar(esc.banco, autor, tipo, campos=campos)


def equipe(esc, quem) -> dict[str, dict]:
    with db.leitura(esc.banco) as con:
        return {x["nome"].split()[0]: x for x in tempo.equipe(con, quem)}


def test_minutos_e_como_se_diz():
    assert tempo.minutos("tarefa", {}) == 30 and tempo.minutos("prazo", {}) == 60
    assert tempo.minutos("tarefa", {"duracao_min": 90}) == 90
    assert [tempo.dizer(n) for n in (5, 60, 90, 125)] == ["5 min", "1h", "1h30", "2h05"]


def test_quem_esta_livre_vem_primeiro_e_quem_esta_fora_por_ultimo(esc: Escritorio):
    for n in range(3):
        reg(esc, esc.bruno, "tarefa", o_que=f"Minutar {n}", quem="Bruno", ate_quando=dia(1))
    reg(esc, esc.carla, "tarefa", o_que="Ligar", quem="Carla", ate_quando=dia(0), duracao_min=10)
    reg(esc, esc.ana, "ausencia", pessoa="Ana", inicio=dia(0), fim=dia(3))
    e = equipe(esc, esc.dora)
    assert e["Bruno"]["semana"] == "1h30" and e["Carla"]["hoje"] == "10 min"
    nomes = list(e)
    assert nomes.index("Carla") < nomes.index("Bruno") and nomes[-1] == "Ana"
    assert e["Ana"]["fora"].startswith("fora de")
    # o atrasado também ocupa hoje; o de depois da semana, não
    reg(esc, esc.carla, "tarefa", o_que="Atrasada", quem="Carla", ate_quando=dia(20))
    assert equipe(esc, esc.dora)["Carla"]["semana"] == "10 min"


def test_ocupado_sem_dizer_com_o_que(esc: Escritorio):
    """O estagiário vê o tempo, e não o caso; do privado e do sigiloso, nem isso."""
    _, caso, _ = esc.caso_completo()
    dados = {"o_que": "Do caso", "quem": "Bruno", "caso": caso["id"], "ate_quando": dia(0)}
    reg(esc, esc.bruno, "tarefa", **dados)
    assert equipe(esc, esc.caio)["Bruno"]["hoje"] == "30 min"
    n = caderno.ler(esc.banco, esc.bruno, caso["id"])
    caderno.atualizar(esc.banco, esc.bruno, caso["id"], n["versao"], {"sigiloso": True})
    assert equipe(esc, esc.caio)["Bruno"]["hoje"] == "nada marcado"
    assert equipe(esc, esc.bruno)["Bruno"]["hoje"] == "30 min"


def test_a_lista_do_dia_diz_quanto_leva(esc: Escritorio):
    reg(esc, esc.bruno, "tarefa", o_que="Ligar", quem="Bruno", ate_quando=dia(0), duracao_min=15)
    reg(esc, esc.bruno, "tarefa", o_que="Minutar", quem="Bruno", ate_quando=dia(0))
    dito = markdown.onde_estamos(conexao.onde_estamos(esc.banco, esc.bruno), "Teste")
    assert "hoje, cerca de 45 min" in dito and "· 15 min" in dito


def test_caso_novo_lembra_procuracao_e_contrato_com_os_anteriores(esc: Escritorio):
    drive = "https://drive.google.com/file/d/"
    c = reg(esc, esc.bruno, "cliente", nome="Célia Prado")["id"]
    modelo = {"titulo": "Procuração", "categoria": "modelo", "link": drive + "modelo"}
    caderno.registrar(esc.banco, esc.bruno, "conhecimento", modelo)
    reg(esc, esc.bruno, "documento", arquivo="Contrato de honorários", cliente=c, link=drive + "h")
    dito = str(reg(esc, esc.bruno, "caso", titulo="Verbas", cliente=c)["alertas"])
    assert "Enviar procuração e contrato" in dito and drive + "modelo" in dito
    assert drive + "h" in dito


def test_o_que_saiu_vira_nota_sem_perder_nada(tmp_path, monkeypatch):
    """Quem já tinha possível cliente, contrato ou valor continua lendo tudo (migração 0038)."""
    banco = tmp_path / "prumo.db"
    todas = db._migracoes()
    antes = [m for m in todas if m[0] < 38]
    monkeypatch.setattr(db, "_migracoes", lambda: antes)
    db.migrar(banco)
    campos = json.dumps({"nome": "Rita Alves", "contato": "84 99999-1111"})
    tarefa = json.dumps({"o_que": "Minuta", "situacao": "feito", "horas": 3, "estimativa": 2})
    with db.transacao(banco) as con:
        con.execute(
            "INSERT INTO pessoa (id, nome, papel, criada_em) VALUES ('p1', 'A', 'socio', '')"
        )
        for i, tipo, c in (("l1", "lead", campos), ("t1", "tarefa", tarefa)):
            con.execute(
                "INSERT INTO nota (id, tipo, titulo, dono_id, origem, campos_json, corpo_md, "
                "versao, criada_em, atualizada_em) "
                "VALUES (?, ?, 'x', 'p1', 'teste', ?, 'Ligou ontem.', 1, '2026', '2026')",
                (i, tipo, c),
            )
    monkeypatch.setattr(db, "_migracoes", lambda: todas)
    db.migrar(banco)
    with db.leitura(banco) as con:
        nota, feita = con.execute("SELECT * FROM nota WHERE id IN ('l1', 't1') ORDER BY id")
    assert json.loads(nota["campos_json"]) == {"titulo": "x"} and nota["tipo"] == "nota"
    assert "Ligou ontem." in nota["corpo_md"]
    assert "Era lead" in nota["corpo_md"] and "84 99999-1111" in nota["corpo_md"]
    assert json.loads(feita["campos_json"]) == {"o_que": "Minuta", "situacao": "feito"}


def test_a_lista_e_a_equipe_dizem_o_mesmo_tempo(esc: Escritorio):
    """Prazo que vence depois, mas precisa ficar pronto hoje, é trabalho de hoje nas duas contas."""
    _, _, processo = esc.caso_completo()
    dados = {"processo": processo["id"], "descricao": "Recorrer", "responsavel": "Bruno"}
    datas = {"data_fatal": dia(3), "data_interna": dia(0)}
    reg(esc, esc.bruno, "prazo", **dados, **datas)
    assert conexao.onde_estamos(esc.banco, esc.bruno)["dia"]["tempo_de_hoje"] == "1h"
    assert equipe(esc, esc.bruno)["Bruno"]["hoje"] == "1h"
