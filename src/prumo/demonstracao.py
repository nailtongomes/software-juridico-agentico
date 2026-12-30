"""Escritório fictício com uma semana realista, relativa a "hoje" (para demo e capturas de tela).

Tudo passa pelos serviços, como faria a IA de cada pessoa. Nomes e números são inventados.
"""

from datetime import date, timedelta
from pathlib import Path
from typing import Any

from prumo import (
    caderno,
    chegou,
    conexao,
    contagem,
    cuidados,
    db,
    diario,
    documentos,
    pessoas,
    radar,
    remessas,
    sorteio,
    trabalho,
)
from prumo.acesso import Ator
from prumo.relogio import hoje, registrando_em

EQUIPE = [
    ("ana", "Ana Lima", "socio", "ana@demo.adv.br", "RN 1001"),
    ("nailton", "Nailton Gomes", "advogado", "nailton@demo.adv.br", "RN 13092"),
    ("carla", "Carla Dias", "advogado", "carla@demo.adv.br", "RN 3003"),
    ("dora", "Dora Melo", "controladoria", "dora@demo.adv.br", None),
    ("eva", "Eva Rocha", "secretaria", "eva@demo.adv.br", None),
    ("caio", "Caio Nunes", "estagiario", "caio@demo.adv.br", None),
]


QUESITOS = """# QUESITOS DO AUTOR

1. Qual a taxa de juros aplicada ao contrato em cada período?
2. Houve capitalização mensal de juros?
3. Qual seria o saldo devedor com juros de 3,4% ao ano?"""


def _dia_util(base: date, n: int) -> date:
    """`n` dias de fórum aberto adiante, ou atrás se negativo. Zero: a própria base, se estiver
    aberto, ou o seguinte. A demonstração criada no recesso tem de parecer um escritório de
    verdade, e não um cheio de alertas (R-346)."""
    parados = contagem.suspensoes("TRT")
    d, passo = base, 1 if n >= 0 else -1
    while n or cuidados.sem_expediente(d, parados):
        d += timedelta(days=passo)
        if not cuidados.sem_expediente(d, parados):
            n -= passo if n else 0
    return d


def criar_equipe(
    banco: Path, ids: dict[str, str] | None = None, trocas: dict[str, str] | None = None
) -> tuple[dict[str, Ator], dict[str, str]]:
    """`ids`: os que cada um já tinha, quando a mesma equipe volta (R-350). `trocas`: os nomes que
    o teste cego sorteou no lugar destes (R-478)."""
    atores, tokens, t = {}, {}, sorteio.trocador(trocas)
    for chave, nome, papel, email, oab in EQUIPE:
        nome, email = t(nome), t(email)
        p = pessoas.criar_pessoa(banco, nome, papel, email, oab)
        if ids:
            with db.transacao(banco) as con:
                con.execute("UPDATE pessoa SET id = ? WHERE id = ?", (ids[chave], p["id"]))
            p["id"] = ids[chave]
        tokens[chave] = pessoas.criar_token(banco, p["id"], nome="IA da demonstração")
        atores[chave] = Ator(p["id"], nome, papel, "total", "ia")
    with db.transacao(banco) as con:  # a secretaria marca a agenda de todos (R-190)
        con.execute("UPDATE pessoa SET ve_tudo = 1 WHERE papel = 'secretaria'")
    return atores, tokens


def popular(
    banco: Path, gente: dict[str, Ator], trocas: dict[str, str] | None = None
) -> dict[str, Any]:
    """Clientes, casos, processos, prazos, publicações e uma semana de agenda."""
    t = sorteio.trocador(trocas)
    ana, nailton, carla, dora, eva = (gente[k] for k in ("ana", "nailton", "carla", "dora", "eva"))
    h = _dia_util(hoje(), 0)
    # o diário não publica no fim de semana nem no recesso
    publicado = min(h, _dia_util(hoje() + timedelta(days=1), -1))

    def reg(quem: Ator, tipo: str, campos: dict[str, Any], **kw: Any) -> dict[str, Any]:
        return conexao.registrar(banco, quem, tipo, campos=t(campos), **t(kw))

    ontem = hoje() - timedelta(days=1)

    def em(d: date, hora: str) -> str:
        return f"{d.isoformat()}T{hora}"

    joao = reg(
        eva,
        "cliente",
        {
            "nome": "João Batista Silva",
            "telefone": "(84) 99999-0001",
            "pasta_envio": "https://drive.exemplo.com/envio-joao-batista",
            "noticias": "mensal",
            "responsavel": nailton.pessoa_id,
        },
    )
    maria = reg(
        eva,
        "cliente",
        {
            "nome": "Maria Aparecida Souza",
            "telefone": "(84) 99999-0002",
            "noticias": "quinzenal",
            "responsavel": carla.pessoa_id,
        },
    )
    constr = reg(
        eva,
        "cliente",
        {
            "nome": "Construtora Atlântico Ltda.",
            "radar": ["Construtora Atlântico Ltda"],
        },
    )
    pedro = reg(eva, "cliente", {"nome": "Pedro Henrique Alves"})

    fies = reg(
        nailton,
        "caso",
        {
            "titulo": "Revisional do contrato FIES",
            "cliente": joao["id"],
            "polo": "ativo",
            "parte_contraria": "Banco Exemplo S.A.",
            "area": "cível",
            "responsavel": nailton.pessoa_id,
            "controlador": dora.pessoa_id,
            "participantes": [gente["caio"].pessoa_id],
        },
        corpo_md=(
            "Cliente pede revisão dos juros do FIES e suspensão das cobranças. Liminar negada; "
            "agravo interposto. Perícia contábil deferida."
        ),
    )
    p_fies = reg(
        nailton,
        "processo",
        {
            "numero": "0801234-76.2026.8.20.5001",
            "caso": fies["id"],
            "orgao": "3ª Vara Federal de Natal",
            "com_quem": "terceiro",
            "proxima_revisao": _dia_util(h, 3).isoformat(),
        },
    )
    agravo = reg(
        nailton,
        "processo",
        {
            "numero": "0812345-75.2026.4.05.0000",
            "caso": fies["id"],
            "orgao": "TRF5 — 2ª Turma",
            "processo_pai": p_fies["id"],
            "tipo_desdobramento": "recurso",
            "com_quem": "juizo",
        },
    )
    trab = reg(
        carla,
        "caso",
        {
            "pasta": "https://example.com/drive/maria-aparecida",
            "titulo": "Reclamação trabalhista — horas extras",
            "polo": "ativo",
            "cliente": maria["id"],
            "area": "trabalhista",
            "responsavel": carla.pessoa_id,
            "controlador": dora.pessoa_id,
            "participantes": [gente["caio"].pessoa_id],
        },
        corpo_md="Horas extras e intervalo intrajornada, 2021–2025. Testemunhas: 2.",
    )
    p_trab = reg(
        carla,
        "processo",
        {
            "numero": "0000456-23.2026.5.21.0003",
            "caso": trab["id"],
            "orgao": "3ª Vara do Trabalho de Natal",
            "com_quem": "parte_contraria",
        },
    )
    obra = reg(
        ana,
        "caso",
        {
            "titulo": "Atraso na entrega — Residencial Mar Azul",
            "cliente": constr["id"],
            "polo": "passivo",
            "area": "cível",
            "responsavel": ana.pessoa_id,
            "controlador": dora.pessoa_id,
            "participantes": [nailton.pessoa_id],
        },
    )
    p_obra = reg(
        ana,
        "processo",
        {
            "numero": "0855555-61.2026.8.20.5001",
            "caso": obra["id"],
            "orgao": "8ª Vara Cível",
            "valor_da_causa": 320000.0,
        },
    )
    risco = reg(
        nailton,
        "risco",
        {
            "processo": p_obra["id"],
            "chance": "possivel",
            "valor": 90000.0,
            "por_que": "A entrega atrasou cinco meses, dois além da tolerância. Falta o laudo.",
        },
    )
    trabalho.conferir(banco, ana, risco["id"], True)
    reg(  # ação ainda não proposta: a data limite é o que não se pode perder
        carla,
        "caso",
        {
            "titulo": "Verbas rescisórias — Maria Aparecida x Padaria Sol",
            "cliente": maria["id"],
            "polo": "ativo",
            "area": "trabalhista",
            "responsavel": carla.pessoa_id,
            "controlador": dora.pessoa_id,
            "propor_ate": (h + timedelta(days=45)).isoformat(),
            "propor_porque": "2 anos do fim do contrato de trabalho (CF, art. 7º, XXIX)",
        },
    )
    sigilo = reg(
        ana,
        "caso",
        {
            "titulo": "Inventário — família Alves",
            "cliente": pedro["id"],
            "area": "família",
            "responsavel": ana.pessoa_id,
            "controlador": dora.pessoa_id,
            "sigiloso": True,
        },
    )

    replica = reg(
        dora,
        "prazo",
        {
            "descricao": "Réplica à contestação",
            "processo": p_trab["id"],
            "responsavel": carla.pessoa_id,
            "data_fatal": _dia_util(h, 1).isoformat(),
            "data_interna": h.isoformat(),
        },
    )
    do_agravo = reg(
        dora,
        "publicacao",
        {
            "processo": agravo["id"],
            "data": _dia_util(h, -2).isoformat(),
            "teor": "Agravo recebido sem efeito suspensivo. Intime-se a parte agravada.",
            "fonte": "DJEN",
        },
    )
    # o mesmo ato, pelo aviso do tribunal: curto demais para juntar sozinho
    chegou.registrar_publicacao(
        banco,
        dora,
        {
            "processo": agravo["id"],
            "data": _dia_util(h, -2).isoformat(),
            "teor": "Expedida intimação para a parte agravada.",
            "fonte": "push do PJe",
        },
    )
    pericia = reg(
        dora,
        "publicacao",
        {
            "processo": p_fies["id"],
            "data": _dia_util(h, -5).isoformat(),
            # duas datas: cai em Dúvida, e a escolhida espera outra pessoa conferir
            "teor": (
                "Defiro a perícia contábil. Nomeio perito. Partes: quesitos em 7 dias. "
                "Com o laudo, manifestem-se em 15 dias."
            ),
            "fonte": "DJEN",
        },
    )
    chegou.triar(
        banco,
        dora,
        pericia["id"],
        "prazo",
        {
            "descricao": "Quesitos e assistente técnico",
            "dias": 7,
            "responsavel": nailton.pessoa_id,
            "data_interna": h.isoformat(),
        },
    )
    reg(
        dora,
        "publicacao",
        {
            "data": publicado.isoformat(),
            "teor": (
                "Processo 0000456-23.2026.5.21.0003. Julgo parcialmente procedentes os pedidos "
                "para condenar a reclamada ao pagamento de horas extras de 2021 a 2024, com "
                "reflexos. Improcedente o pedido relativo ao intervalo intrajornada. Custas pela "
                "reclamada. Intimem-se as partes. Prazo de 8 dias para recurso."
            ),
            "fonte": "DJEN",
        },
    )
    # a esteira mostra os três montes: estas não deixam dúvida
    for processo, teor in (
        (p_obra, "Ficam as partes intimadas para, no prazo de 15 dias, especificar provas."),
        (p_fies, "Intime-se a parte autora para, em 10 dias, juntar o contrato do FIES."),
        (p_trab, "Certifico a juntada aos autos do aviso de recebimento."),
        (p_obra, "Certifico a habilitação do novo advogado da parte contrária."),
    ):
        ato = {"processo": processo["id"], "data": publicado.isoformat(), "teor": teor}
        chegou.registrar_publicacao(banco, dora, {**ato, "fonte": "DJEN"})
    reg(
        nailton,
        "conhecimento",
        {
            "titulo": "FIES: juros acima de 3,4% a.a. após a Lei 12.202",
            "categoria": "tese",
            "caso": fies["id"],
        },
        corpo_md="Precedentes do TRF5 favoráveis; cuidado com contratos anteriores a 2010.",
    )
    reg(
        carla,
        "conhecimento",
        {
            "titulo": "Modelo de réplica trabalhista",
            "categoria": "modelo",
            "link": "https://example.com/drive/modelo-replica",
        },
    )
    reg(
        carla,
        "tarefa",
        {
            "o_que": "Separar cartões de ponto 2023",
            "quem": gente["caio"].pessoa_id,
            "ate_quando": _dia_util(h, 1).isoformat(),
            "caso": trab["id"],
        },
    )

    # ---- notícias: uma já lida pelo João no mês passado, outra à espera do ok do Nailton
    antiga = reg(
        nailton,
        "noticia",
        {
            "caso": fies["id"],
            "texto": (
                "O pedido para suspender as cobranças foi negado, por enquanto. Já recorremos ao "
                "tribunal.\n\nO próximo passo é a perícia, em que um contador confere os juros."
            ),
        },
    )
    trabalho.conferir(banco, nailton, antiga["id"], True)
    with db.transacao(banco) as con:
        mes_passado = (h - timedelta(days=33)).isoformat()
        caderno.regravar(
            con,
            nailton,
            antiga["id"],
            {"aprovada_em": mes_passado, "enviada_em": mes_passado},
            "mandou ao cliente",
        )
    reg(
        gente["caio"],
        "noticia",
        {
            "caso": fies["id"],
            "texto": (
                "O juiz autorizou a perícia: um contador vai conferir os juros do seu contrato. "
                "Você não precisa ir.\n\nO recurso sobre as cobranças foi recebido e aguarda "
                "decisão. Até lá, elas continuam valendo."
            ),
            "falta": "Mandar os boletos de 2025, em foto ou PDF.",
        },
    )

    for pessoa in gente.values():
        for nome in ("Gmail", "Google Agenda", "Google Drive"):
            reg(pessoa, "ferramenta", {"nome": nome})

    # ---- modelos: o arquivo fica no Drive, aqui só o link
    drive = "https://example.com/drive/"
    for titulo, categoria in (
        ("Contrato de honorários", "modelo"),
        ("Procuração", "modelo"),
        ("Pasta de modelos", "pasta"),
    ):
        link = drive + pessoas.normalizar(titulo).replace(" ", "-")
        reg(nailton, "conhecimento", {"titulo": titulo, "categoria": categoria, "link": link})
    reg(
        nailton,
        "documento",
        {
            "arquivo": "Contrato de honorários",
            "cliente": constr["id"],
            "link": drive + "honorarios-construtora",
        },
    )

    agenda_semana = [  # dias relativos a hoje (dias úteis)
        (nailton, -1, "15:00", "Atendimento — Pedro Henrique", "atendimento", "Sala 2", None),
        (ana, 0, "08:30", "Reunião de sócios", "reuniao", "Sala 1", None),
        (nailton, 0, "10:00", "Atendimento — João Batista (FIES)", "atendimento", "Sala 2", fies),
        (
            carla,
            0,
            "14:00",
            "Audiência de instrução — Maria Aparecida",
            "audiencia",
            "3ª VT Natal, sala 4",
            trab,
        ),
        (nailton, 0, "14:30", "Reunião com a Construtora Atlântico", "reuniao", "Online", obra),
        (nailton, 0, "16:30", "Ligação com o perito contábil", "outro", None, fies),
        (ana, 1, "09:00", "Despacho com o juiz — Mar Azul", "audiencia", "8ª Vara Cível", obra),
        (
            carla,
            1,
            "15:00",
            "Atendimento — novo cliente (indicação)",
            "atendimento",
            "Sala 2",
            None,
        ),
        (
            nailton,
            2,
            "09:30",
            "Perícia contábil — vistoria de documentos",
            "pericia",
            "Escritório do perito",
            fies,
        ),
        (ana, 2, "14:00", "Inventário — reunião com herdeiros", "reuniao", "Sala 1", sigilo),
        (carla, 3, "10:00", "Sustentação oral — TRT21", "audiencia", "TRT21, Pleno", trab),
        (ana, 3, "12:00", "Almoço com parceiro (indicações)", "outro", "Restaurante", None),
    ]
    for dono, desloc, hora, o_que, tipo, local, caso in agenda_semana:
        d = _dia_util(h, desloc)
        quem = eva if dono is not ana else ana
        campos = {"o_que": o_que, "quando": em(d, hora), "dono": dono.pessoa_id, "tipo": tipo}
        if local:
            campos["local"] = local
        if caso:
            campos["caso"] = caso["id"]
        with registrando_em(ontem):  # para o boletim de hoje ter o que mostrar
            reg(quem, "compromisso", campos)

    # ---- trabalho: arquivos do caso, uma data já conferida e uma minuta feita pelo estagiário
    for quem, cliente, caso, nome, onde in (
        (eva, joao, fies, "Contrato FIES.pdf", "joao/contrato-fies.pdf"),
        (carla, maria, trab, "Contestação da empresa.pdf", "maria/contestacao.pdf"),
    ):
        link = f"https://drive.exemplo.com/{onde}"
        reg(
            quem,
            "documento",
            {"arquivo": nome, "link": link, "cliente": cliente["id"], "caso": caso["id"]},
        )
    trabalho.conferir(banco, carla, replica["id"], True)
    # o que já se fez: sem isto, o relatório do mês nasce vazio
    for quem, o_que, caso, minutos in (
        (nailton, "Conferir os extratos do contrato", fies, 120),
        (eva, "Pedir ao banco a planilha do saldo devedor", fies, 30),
        (carla, "Ouvir a testemunha do turno da noite", trab, 60),
        (nailton, "Responder à consulta sobre o distrato", obra, 240),
        (ana, "Revisar a proposta de acordo da obra", obra, 180),
    ):
        campos = {"o_que": o_que, "quem": quem.pessoa_id, "caso": caso["id"], "situacao": "feito"}
        campos["duracao_min"] = minutos
        with registrando_em(ontem if quem in (eva, carla) else hoje()):
            reg(quem, "tarefa", campos)
    quesitos = reg(
        nailton,
        "tarefa",
        {
            "o_que": "Minutar os quesitos da perícia",
            "quem": gente["caio"].pessoa_id,
            "ate_quando": h.isoformat(),
            "caso": fies["id"],
        },
    )

    # ---- conexão: o que já foi visto sai da caixa; o resto é o dia de hoje
    for pessoa in gente.values():
        conexao.marcar_visto(banco, pessoa)
    dia = h.isoformat()
    trabalho.entregar(
        banco,
        gente["caio"],
        quesitos["id"],
        texto=QUESITOS,
        nome="Quesitos da perícia",
        recado="Fiquei em dúvida no terceiro.",
    )
    reg(
        carla,
        "tarefa",
        {
            "o_que": "Juntar os recibos de aluguel",
            "quem": carla.pessoa_id,
            "ate_quando": dia,
            "caso": trab["id"],
            "travou": "O cliente ainda não mandou os recibos",
        },
    )
    documentos.link_de_envio(
        banco, carla, trab["id"], "recibos de aluguel; carteira de trabalho", canal="WhatsApp"
    )
    reg(
        carla,
        "pedido",
        {
            "o_que": "Revisar a minuta das horas extras",
            "para": nailton.pessoa_id,
            "ate_quando": dia,
            "origem": replica["id"],
            "link": "https://example.com/drive/maria-aparecida/horas-extras",
        },
        corpo_md="Só a parte do intervalo. São duas páginas.",
    )
    procuracao = reg(
        nailton,
        "pedido",
        {
            "o_que": "Colher a assinatura do João na procuração",
            "para": eva.pessoa_id,
            "ate_quando": dia,
            "caso": fies["id"],
        },
    )
    trabalho.entregar(
        banco,
        eva,
        procuracao["id"],
        link=t("https://example.com/drive/joao/procuracao-assinada"),
        texto="Assinada hoje, no balcão.",
    )
    reg(
        nailton,
        "pedido",
        {
            "o_que": "Conseguir a matrícula atualizada do imóvel",
            "para": eva.pessoa_id,
            "ate_quando": _dia_util(h, -1).isoformat(),
            "caso": obra["id"],
        },
    )
    with registrando_em(ontem):
        reg(
            dora,
            "tarefa",
            {
                "o_que": "Confirmar o assistente técnico",
                "quem": nailton.pessoa_id,
                "ate_quando": dia,
                "caso": fies["id"],
            },
        )
    reg(
        ana,
        "comentario",
        {"sobre": obra["id"]},
        corpo_md="@Nailton Gomes, a construtora aceita conversar sobre acordo.",
    )
    reg(
        carla,
        "ausencia",
        {
            "pessoa": carla.pessoa_id,
            "inicio": _dia_util(h, 1).isoformat(),
            "fim": _dia_util(h, 3).isoformat(),
            "cobre": nailton.pessoa_id,
            "motivo": "viagem",
        },
    )
    passagem = conexao.passar(
        banco,
        nailton,
        fies["id"],
        t("Carla"),
        quadro="Perícia contábil marcada. O agravo está no TRF5, sem efeito suspensivo.",
        pendencias="Quesitos e nome do assistente técnico.",
        riscos="O prazo dos quesitos é curto.",
        proximos_passos=t("Ligar para o perito e fechar os quesitos com o João."),
    )

    reg(
        eva,
        "chegada",
        {
            "resumo": "Dra., consegui o boleto de fevereiro do FIES. Mando a foto amanhã.",
            "de": "João Batista, WhatsApp",
            "caso_sugerido": fies["id"],
        },
    )
    # o radar achou no diário uma ação contra a construtora: é nosso?
    com = {
        "numero": "08177775720268205001",
        "dia": _dia_util(publicado, -1).isoformat(),
        "orgao": "TJRN · 12ª Vara Cível de Natal",
        "classe": "Procedimento comum cível",
        "partes": "Sérgio Lima Rocha (autor); Construtora Atlântico Ltda (réu)",
    }
    with db.transacao(banco) as con:
        robo = diario.quem_registra(con)
        radar.descobrir(con, robo, constr["id"], [t(com)], "diário (DJEN)")
    # quem ainda não contratou, e um documento por e-mail que alguém precisa conferir
    reg(
        eva,
        "tarefa",
        {
            "o_que": "Retornar a Rita Alves: divórcio com partilha",
            "quem": nailton.pessoa_id,
            "ate_quando": (h + timedelta(days=2)).isoformat(),
            "duracao_min": 15,
        },
    )
    reg(
        nailton,
        "tarefa",
        {
            "o_que": "Enviar procuração e contrato",
            "quem": eva.pessoa_id,
            "ate_quando": (h + timedelta(days=1)).isoformat(),
            "caso": fies["id"],
        },
        corpo_md=f"Contrato anterior: {drive}honorarios-construtora. "
        f"Modelo: {drive}contrato-de-honorarios.",
    )
    remessas.guardar_email(banco, ana, "documentos@limaecosta.example")
    codigo = caderno.ler(banco, ana, fies["id"])["codigo"]
    remessas.receber(
        banco,
        eva,
        {
            "assunto": f"Re: {codigo} - Documentos",
            "remetente": t("filha.do.joao@exemplo.com"),
            "resumo": "Manda o comprovante de renda do pai.",
            "arquivos": [
                {
                    "nome": "Comprovante de renda.pdf",
                    "link": "https://drive.google.com/file/d/renda",
                }
            ],
        },
    )
    antes = _dia_util(h, -2)
    with db.transacao(banco) as con:  # a do agravo ficou sem leitura de um dia para o outro
        con.execute(
            "UPDATE nota SET criada_em = ? WHERE id = ?",
            (f"{antes.isoformat()}T12:00:00+00:00", do_agravo["id"]),
        )

    reg(  # a dúvida que a IA da Dora não resolveu sozinha
        dora,
        "pendencia",
        {
            "o_que": "O ofício do banco é do caso do FIES ou de outro contrato?",
            "sobre": fies["id"],
            "opcoes": ["É do FIES", "É de outro contrato"],
            "sugestao": "É do FIES: o valor é o da última parcela",
            "para": nailton.pessoa_id,
        },
        corpo_md="Veio sem número de processo e cita dois contratos.",
    )

    return {
        "passagem": passagem,
        "clientes": {"joao": joao, "maria": maria, "construtora": constr, "pedro": pedro},
        "casos": {"fies": fies, "trabalhista": trab, "obra": obra, "inventario": sigilo},
    }


_cnj = sorteio.cnj


# como sai de uma anotação: com e sem nome, um repetido e um com número trocado
LISTA_EXEMPLO = "\n".join(
    (
        _cnj(655321, 2025, "820", "5001"),
        f"{_cnj(655987, 2025, '820', '5001')} Sandra Melo",
        _cnj(611, 2024, "521", "0007"),
        _cnj(655321, 2025, "820", "5001"),
        "0655400-00.2025.8.20.5001",
    )
)


def planilha_exemplo() -> bytes:
    """Relatório de processos de um sistema antigo, como sai do Excel em português. Tudo inventado,
    com os tropeços de sempre: nome fora da equipe, linha sem número, processo arquivado."""
    linhas = [
        "Código;Pasta;Número do processo;Cliente;Área;Vara;Situação;Advogado;Parte contrária",
        f"101;A-17;{_cnj(811200, 2024, '820', '5001')};Helena Prado;Família;2ª Vara de Família;"
        "Em andamento;Nailton Gomes;Otávio Prado",
        f"102;A-17;{_cnj(811944, 2025, '820', '5001')};Helena Prado;Família;1ª Câmara Cível;"
        "Em andamento;Nailton Gomes;Otávio Prado",
        f"103;A-22;{_cnj(512, 2023, '521', '0007')};Oficina Três Irmãos;Trabalhista;"
        "7ª Vara do Trabalho;Em andamento;Carla Dias;Davi Lopes",
        f"104;B-03;{_cnj(730018, 2021, '820', '5106')};Condomínio Mar Azul;Cível;4ª Vara Cível;"
        "Arquivado;Carla Dias;Construtora Farol",
        f"105;B-09;{_cnj(702345, 2025, '820', '5001')};Teresa Nunes;Consumidor;"
        "3º Juizado Especial;Em andamento;Dr. Fábio (saiu);Loja Boa Compra",
        "106;B-11;;Marcos Vieira;Cível;;Em andamento;Nailton Gomes;",
    ]
    return "\n".join(linhas).encode("cp1252")
