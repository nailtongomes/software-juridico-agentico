"""Os comandos prontos: o que a pessoa copia e cola na IA dela (R-532, R-533).

A tela diz o que está esperando; o comando leva a pessoa a resolver com a IA. É só texto: nada aqui
lê banco nem decide. O código da nota vai junto, para a IA abrir a certa mesmo com nomes parecidos.
"""

from typing import Any

DISTRIBUIR = "Vê no Prumo o que falta distribuir e vamos dizer de que advogado é cada cliente."
PUBLICACOES = "Vê as publicações pendentes no Prumo e vamos dar destino a cada uma."
MONTAR = "Vê o que falta para montar o meu escritório no Prumo e vamos fazer o próximo passo."
CADASTROS = (
    "Vê os casos incompletos no Prumo e completa com o que achar nas publicações. "
    "Me pergunta só o que faltar."
)
TRIBUNAL = (
    "Pega no Prumo os processos que ninguém olha há mais tempo, abre cada um no site do tribunal "
    "e anota o que houver de novo. Se tiver intimação ou citação pendente, não abre: me avisa."
)

# os cinco primeiros dias, na ordem de `primeiros_dias.PASSOS`
PRIMEIROS = {
    "publicacoes": "Pega as publicações da minha OAB no Prumo e vamos dar destino a cada uma.",
    "sistema": "Traz para o Prumo os dados do [nome do sistema]. Antes de gravar, me mostra a "
    "lista.",
    "planilha": "Lê a planilha que anexei e prepara no Prumo os clientes e processos. Antes de "
    "gravar, me mostra a lista.",
    "equipe": "Convida para o Prumo [nome], [função], e-mail [endereço].",
    "ias": "Me ajuda a escolher uma IA para cuidar dos cadastros ou do tribunal no Prumo.",
}

_DO_ITEM = {
    "prazo": "Organize o prazo {qual} no Prumo. Confira o que já foi feito, sugira as próximas "
    "entregas e reserve tempo para eu revisar. Mostre quem faz o quê e até quando. "
    "Só registre depois do meu ok.",
    "tarefa": "Pega o prazo interno {qual} no Prumo e vamos resolver.",
    "compromisso": "Pega o compromisso {qual} no Prumo e me prepara: o caso em resumo e o que "
    "levar.",
    "publicacao": "Pega a publicação {qual} no Prumo. Lê o texto, confere as datas possíveis e me "
    "diz o que fazer e por quê.",
    "chegada": "Pega o recado {qual}, que chegou no Prumo, e vamos dar destino.",
    "pergunta": "Pega a pergunta {qual} no Prumo, lê o caso e me diz o que você responderia e por "
    "quê.",
    "pedido": "Pega o pedido {qual} no Prumo e vamos resolver.",
    "processo": "Pega o processo {qual} no Prumo e me diz em que pé está e o que falta.",
}


def do_item(tipo: str, nota_id: str, nome: str = "") -> str:
    """O pedido para um item. Vazio se não há o que pedir sobre ele."""
    nome = " ".join(nome.replace('"', "").split())[:80]
    qual = f"“{nome}” ({nota_id})" if nome else nota_id
    return _DO_ITEM[tipo].format(qual=qual) if tipo in _DO_ITEM and nota_id else ""


# ---------------------------------------------------------------- a página

_PUBLICA = ("socio", "advogado", "controladoria", "secretaria")
_CONTROLA = ("socio", "controladoria")

# nome, quem vê (vazio: todos), comandos
GRUPOS: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    (
        "Todo dia",
        (),
        (
            "Me diz o que eu tenho hoje no Prumo, começando pelo mais urgente.",
            "O que eu resolvo em dez minutos no Prumo? Vamos começar pelo primeiro.",
            "Vamos fechar o meu dia no Prumo. Me pergunta uma coisa por vez.",
        ),
    ),
    (
        "Publicações",
        _PUBLICA,
        (
            PUBLICACOES,
            DISTRIBUIR,
            "Confere no Prumo se alguma publicação ficou sem destino, e me mostra a que vence "
            "primeiro.",
        ),
    ),
    (
        "Resolver um prazo",
        (),
        (
            "Pega o prazo [nome ou código] no Prumo e vamos resolver.",
            "Organize o prazo [nome ou código] no Prumo. Sugira as etapas e datas para mim. "
            "Antes de registrar, me mostre o plano.",
            "No Prumo, divida o trabalho do prazo [nome ou código] entre as IAs que eu indicar. "
            "Sugira quem está com menos trabalho e espere meu ok.",
            "Escreve a minuta do prazo [nome ou código] do Prumo, usando os modelos do escritório.",
            "Refaz a conta do prazo [nome ou código] do Prumo: em que dia começa, quantos dias e "
            "quais feriados.",
        ),
    ),
    (
        "Trazer para o Prumo",
        (),
        (
            "Procura nos meus e-mails números de processo no padrão do CNJ e cadastra no Prumo os "
            "que ainda não estão lá. Antes de gravar, me mostra a lista.",
            "Lê o arquivo que anexei e cadastra no Prumo o que ainda não está lá. Antes de gravar, "
            "me mostra a lista.",
            CADASTROS,
        ),
    ),
    (
        "Clientes",
        _PUBLICA,
        (
            "Que cliente está há mais tempo sem notícia no Prumo? Prepara a mensagem dele.",
            "Resume o caso [nome] do Prumo em cinco linhas que o cliente entenda.",
            "Vê no Prumo que documentos o cliente [nome] deve e escreve a cobrança. Eu mando.",
        ),
    ),
    (
        "Equipe",
        _CONTROLA,
        (
            "Vê no Prumo quem está mais livre esta semana para pegar o caso [nome].",
            "O que está parado no Prumo, e com quem?",
            "Quando sair uma sentença, abre no Prumo um prazo interno para avaliar o recurso.",
        ),
    ),
)

# o que fazer, por quê ou como
DICAS = (
    (
        "Diga qual.",
        "Nome do caso, número do processo ou o código que vem no comando. Com nomes parecidos, só "
        "o código não erra.",
    ),
    ("Peça para ver antes.", "“Antes de gravar, me mostra a lista.” Vale para tudo que é em lote."),
    ("Um assunto por conversa.", "Conversa comprida faz a IA misturar os casos."),
    ("Anexe o que tiver.", "Planilha, print ou PDF vai junto, na mesma mensagem."),
    ("Confira a data.", "A IA sugere, e quem confirma o prazo é você, com a publicação à vista."),
    ("Errou? Peça para desfazer.", "“Desfaz o que você acabou de gravar no Prumo.”"),
    (
        "Ela diz que não conhece o Prumo?",
        "O conector está desligado nessa conversa. Ligue nos conectores da sua IA e peça de novo.",
    ),
    (
        "Para o e-mail e o Drive, ligue os conectores deles.",
        "Quem lê o seu e-mail é a sua IA. O Prumo só recebe o que ela cadastra.",
    ),
)


def pagina(papel: str) -> list[dict[str, Any]]:
    return [
        {"nome": nome, "comandos": lista}
        for nome, quem, lista in GRUPOS
        if not quem or papel in quem
    ]
