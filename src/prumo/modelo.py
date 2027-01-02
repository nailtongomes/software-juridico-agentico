"""Escritório-modelo. Só usa bancos temporários, sem credenciais de entrada."""

from datetime import timedelta
from pathlib import Path

from prumo import caderno, chegou, db, escritorio, pessoas, progresso, trabalho
from prumo.acesso import Ator
from prumo.relogio import hoje

NOME = "Nailton Gomes - Controladoria Jurídica"
PERFIS = {
    "nailton": ("Nailton Gomes", "socio", "Sócio e advogado"),
    "francisco": ("Francisco", "advogado", "Advogado"),
    "adelia": ("Adélia", "controladoria", "Controladoria"),
}


def popular(banco: Path, solo: bool = False) -> dict[str, Ator]:
    db.migrar(banco)
    equipe = {}
    for chave, (nome, papel, _) in PERFIS.items():
        if solo and chave != "nailton":
            continue
        p = pessoas.criar_pessoa(banco, nome, papel, oab="RN 13092" if chave == "nailton" else None)
        equipe[chave] = Ator(p["id"], nome, papel, via="link")
    dono = equipe["nailton"]
    controle = equipe.get("adelia", dono)
    colega = equipe.get("francisco", dono)
    escritorio.montar_equipe(
        banco,
        dono,
        [
            dict(nome=nome, papel="ia", responsavel=dono.nome, faz=faz, triagem=nome == "Clara")
            for nome, faz in (
                ("Dot", "Apoio"),
                ("Atlas", "Pesquisa"),
                ("Lívia", "Minutas"),
                ("Clara", "Prazos"),
            )
        ],
        confirmar=True,
    )

    def dia(n: int) -> str:
        return (hoje() + timedelta(days=n)).isoformat()

    for i, (nome, tema, numero, peca, adv) in enumerate(
        [
            (
                "Petrobras (simulação)",
                "Revisão de contrato de fornecimento",
                "0801234-76.2026.8.20.5001",
                "Réplica à contestação",
                dono,
            ),
            (
                "Oficina Lagoa Azul",
                "Cobrança de serviços",
                "0812345-75.2026.4.05.0000",
                "Apresentar defesa",
                colega,
            ),
            (
                "Pedro das Dunas",
                "Indenização por atraso",
                "0801235-00.2026.8.20.5001",
                "Indicar provas",
                dono,
            ),
        ]
    ):

        def reg(tipo: str, /, **campos: str) -> str:
            # a cena traz etapa já atrasada, que pela tela ninguém cria (R-580)
            with db.transacao(banco) as con:
                return caderno.registrar_em(con, dono, tipo, campos, servico=False)["id"]

        cliente = reg("cliente", nome=nome, responsavel=adv.pessoa_id)
        caso = reg(
            "caso",
            titulo=tema,
            cliente=cliente,
            area="cível",
            responsavel=adv.pessoa_id,
            controlador=controle.pessoa_id,
        )
        processo = reg(
            "processo", numero=numero, caso=caso, orgao="TJRN · Vara Cível de Natal (simulação)"
        )
        prazo = reg(
            "prazo",
            processo=processo,
            descricao=peca,
            responsavel=adv.pessoa_id,
            data_fatal=dia(3 + i * 3),
            data_interna=dia(1 + i),
        )
        reg(
            "compromisso",
            quando=dia(0) + f"T1{i}:00:00-03:00",
            dono=adv.pessoa_id,
            o_que="Reunião · " + tema,
            tipo="reuniao",
            caso=caso,
        )
        reg(
            "tarefa",
            caso=caso,
            quem=controle.pessoa_id,
            o_que="Conferir documentos · " + tema,
            ate_quando=dia(i),
        )
        publicacao = reg(
            "publicacao",
            processo=processo,
            data=dia(-1),
            teor=(
                f"DJEN · TJRN · Intimação simulada · Autos {numero} · Disponibilização {dia(-1)}. "
                "Petróleo Brasileiro S.A. — Petrobras. Advogado na simulação: Nailton Gomes, "
                "OAB-RN 13092. Intime-se a parte autora para manifestação sobre os documentos. "
                "A parte requerida juntou o contrato, os comprovantes de pagamento e a planilha "
                "com a evolução do saldo. O juízo solicita que as partes indiquem, em tópicos "
                "separados, quais lançamentos reconhecem e quais pretendem impugnar. "
                "Eventual pedido de perícia deverá informar os pontos controvertidos e os "
                "documentos que precisam de exame. Indiquem ainda se há interesse em audiência "
                "de conciliação. Após as manifestações, voltem os autos conclusos para decisão."
                if i == 0
                else "Intimação para manifestação sobre os documentos apresentados."
            ),
            fonte="DJEN",
        )
        if i == 1:
            with db.leitura(banco) as con:
                clara = next(x["id"] for x in pessoas.listar(con) if x["nome"] == "Clara")
            chegou.triar(
                banco,
                Ator(clara, "Clara", "agente"),
                publicacao,
                "prazo",
                {"descricao": "Manifestar-se sobre os documentos", "responsavel": adv.nome},
                "Conferir o prazo no processo antes de distribuir.",
            )
        if i == 0:
            for ia, acao, n in (
                ("Atlas", "Pesquisar juros abusivos", -1),
                ("Clara", "Checar a contagem", 0),
                ("Lívia", "Comparar contratos", 1),
                ("Lívia", "Preparar réplica", 1),
            ):
                etapa = reg(
                    "tarefa", caso=caso, origem=prazo, quem=ia, o_que=acao, ate_quando=dia(n)
                )
                if acao == "Comparar contratos":
                    comparar = etapa
            with db.leitura(banco) as con:
                ident = next(x["id"] for x in pessoas.listar(con) if x["nome"] == "Lívia")
            livia = Ator(ident, "Lívia", "agente")
            inicio = trabalho.assumir(banco, livia, comparar)
            progresso.salvar(
                banco,
                livia,
                comparar,
                progresso.Parcial(
                    versao=inicio["versao"],
                    feito="Comparei as cláusulas de reajuste.",
                    proximo="Conferir a multa no termo aditivo.",
                    pendencia="Falta o anexo de preços.",
                ),
            )
            trabalho.entregar(
                banco,
                livia,
                etapa,
                texto="# Réplica de exemplo\n\nRequer a memória de cálculo para perícia.",
                revisor=dono.nome,
            )
    return equipe
