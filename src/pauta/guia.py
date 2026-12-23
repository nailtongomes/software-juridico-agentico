"""O norte da IA: um passo de cada vez, do primeiro acesso ao escritório andando (R-185 a R-187).

O passo sai do que já existe no Pauta, na hora da leitura: não há questionário para manter nem
estado para ficar errado. O texto de cada passo é lido pela IA, e diz como conduzir a conversa.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any

from pauta import db, escritorio, glossario
from pauta.acesso import Ator
from pauta.erros import Conflito

NENHUMA = "nenhuma"

COMO = {
    "ferramentas": """\
Pergunte, numa frase só, o que a pessoa já usa: e-mail, agenda, Drive ou OneDrive, sistema \
jurídico, planilha, WhatsApp. Grave cada uma com `registrar` tipo \
ferramenta (`nome`). Não usa ou não quer dizer: uma só, com nome "nenhuma".
Depois veja o que você mesma acessa nesta conversa e ofereça o próximo passo: "já consigo ver \
seu e-mail e seu Drive; quer que eu procure lá clientes, contratos e audiências?". Só com o ok, \
um lugar por vez, últimos 90 dias, e mostre a lista antes de gravar. O que ela usa e você não \
acessa: diga que dá para ligar nas configurações do seu aplicativo, sem insistir. Nunca peça \
senha.""",
    "publicacoes": """\
É o jeito mais rápido de montar a base: o diário mostra os processos, e quase sempre os clientes.
1. Pergunte a OAB (estado e número) de cada advogado que divide a carteira, não só a de quem \
fala com você, e grave todas de uma vez: `montar_escritorio` com equipe [{nome, papel, oab}] e \
confirmar=true. Processo que é de dois entra uma vez só, com os dois nele.
2. `diario` com ler="pelo_computador" lê os últimos 45 dias, onde ainda pode haver prazo aberto.
3. Ofereça ir mais longe: `diario` com ler="cinco_anos" põe 5 anos na fila; leia de novo \
pelo computador.
Vieram muitas? Não despeje a lista. Diga quantas são de cada tipo e comece pelas que têm prazo no \
texto. As "a conferir" e as que mandam fazer algo se leem uma a uma. As de "só andamento": \
mostre a lista, uma linha cada, e, com o ok da pessoa, dê ciência.
Depois, pergunte o que mais vigiar (nome de cliente, empresa do grupo): `vigiar_termo`.""",
    "carteira": """\
Traga clientes, processos e prazos que já existem, e também os possíveis clientes e propostas em \
aberto. Comece pelo que der menos trabalho à pessoa:
- O diário já foi lido: `processos_do_diario` mostra o que achou e poucas perguntas de "é seu \
cliente ou é a parte contrária?". Leve as respostas em `trazer`.
- Você acessa o e-mail, a agenda ou o Drive dela: ofereça procurar lá o que falta (contratos, \
pastas de clientes, audiências marcadas).
- Outro sistema ou planilha (Excel, CSV, página salva .html): `importar` dá o link de envio. \
Coluna com o link da pasta no Drive ou do contrato de honorários entra como link.
- Só tem os números dos processos: cole em `importar`, um por linha. Ele aponta os errados e os \
repetidos, e pergunta de quem é cada um.
- Print, foto ou página na conversa: transcreva em CSV, uma linha por item, só o que está escrito, \
e envie em `importar`. Dígito ilegível fica em branco: nunca complete número, \
data ou nome.
- Nada disso: `registrar` os casos mais urgentes primeiro.
Depois pergunte: "tem gente que procurou o escritório e ainda não fechou?". Cada um é `registrar` \
tipo lead (nome, contato, canal, etapa, responsavel, participantes), ou uma planilha em \
`importar`. Fechou: `registrar` cliente e caso com `lead_origem`.""",
    "modelos": """\
O arquivo fica onde já está, no Drive ou OneDrive: aqui entra só o link. Se você tem acesso, \
procure e mostre o que achou antes de gravar; se não tem, peça os links.
- Modelos que a casa usa: contrato de honorários, procuração, petição inicial (um por área). \
`registrar` tipo conhecimento, categoria modelo. A pasta deles: categoria pasta.
- Contratos de honorários dos clientes: `registrar` tipo contrato, com `casos` ou `abrange`.
- Pasta de cada cliente ou caso: `atualizar` o campo `pasta`.
- Confira se a equipe consegue abrir. Se não, peça à pessoa que compartilhe: não mude você.""",
    "pastas": """\
Pergunte se cada um guarda de um jeito. Se você vê o Drive, olhe 3 ou 4 pastas de clientes e os \
arquivos recentes e diga o que mais se repete. Proponha um padrão curto, o mais perto possível do \
que já fazem, e mostre um exemplo real de antes e depois. Sem nada para seguir: pasta \
"{cliente}/{caso}", arquivo "{data} {peca} - {cliente}".
Com o ok, `registrar` tipo organizacao (`pasta`, `arquivo`). Vale para o que for criado daqui em \
diante: não mova nem renomeie nada. A equipe recebe o aviso e comenta o que não serve.
Pergunte também em qual e-mail o escritório recebe documentos de clientes e grave ali mesmo, em \
`email_documentos`. Se você acessa esse e-mail, `tipos` "email" diz como trazer os anexos.""",
    "termos": """\
Pergunte como chamam as coisas ("pasta", "push", "fatal"…) e o que não pode faltar no dia a dia. \
Guarde o que for próprio da casa com `registrar` tipo termo. O comum você já sabe:
{glossario}""",
    "equipe": """\
Pergunte com quem ela divide o trabalho, o que cada um faz e quem controla os prazos; você \
escolhe o papel ({papeis}). Advogado e secretaria veem só os casos em que estão; receber \
trabalho num caso já inclui a pessoa. Quem precisa ver todos, menos os sigilosos: `acesso` \
todos. Sugira chamar 2 ou 3 pessoas primeiro, depois de uma semana de uso só dela. Envie tudo \
em `equipe`, mostre como fica e, com o ok, repita com confirmar=true. \
Entregue o link da equipe: \
lá ela prepara todos os convites de uma vez, um link para cada pessoa. Trabalha sozinha, ou ainda \
não é hora: `pular`.""",
}

ROTINA = """\
Quando os passos acabarem, combine a rotina: às 8h cada um pergunta à própria IA o que tem para \
hoje; às 18h fecha o dia, em um minuto. Travou, quem controla o caso vê na hora; sem solução, o \
sócio vê no dia útil seguinte. Uma pessoa, em geral a controladoria, cuida para isso acontecer. \
Se você consegue agendar conversas, ofereça deixar as duas marcadas. Ofereça também `avisos`: \
prazo vencendo chega por e-mail."""

# o que só faz sentido quando já existe cliente, caso ou publicação
SO_COM_TRABALHO = {
    "triar",
    "pegar_trabalho",
    "entregar",
    "conferir",
    "encerrar_prazo",
    "protocolar",
    "passar",
    "contexto_do_caso",
    "responder_pedido",
    "mover_compromisso",
    "vincular",
    "arrumar",
    "regras_de_triagem",
    "painel",
}
_DA_CASA = ("conhecimento", "ferramenta", "termo", "feriado", "ausencia")


def como(passo: str) -> str:
    texto = COMO[passo]
    if passo == "termos":
        return texto.replace("{glossario}", "\n".join(f"- {a} → {b}" for a, b in glossario.COMUNS))
    return texto.replace("{papeis}", ", ".join(escritorio.PAPEIS))


def passo(
    con: sqlite3.Connection, ator: Ator, etapas: list[dict[str, Any]] | None = None
) -> dict[str, Any] | None:
    """O próximo passo desta pessoa, ou nada. O sócio monta o escritório; os outros, a si mesmos."""
    if ator.papel == "agente" or ator.escopo != "total":
        return None
    if ator.papel != "socio":
        if escritorio.usa(con, ator):
            return None
        titulo = "O que você já usa"
        return {"id": "ferramentas", "titulo": titulo, "detalhe": "", "n": 1, "de": 1}
    etapas = etapas or escritorio.etapas(con, ator)
    for n, e in enumerate(etapas, 1):
        if not e["pronta"] and not e["pulada"]:
            titulo = e["titulo"].split(":")[0]
            return {k: e[k] for k in ("id", "detalhe")} | {
                "titulo": titulo,
                "n": n,
                "de": len(etapas),
            }
    return None


def vazio(con: sqlite3.Connection) -> bool:
    """Ainda não entrou nenhum cliente, caso, publicação ou tarefa."""
    return not con.execute(
        "SELECT 1 FROM nota WHERE arquivada = 0 AND tipo NOT IN (SELECT value FROM json_each(?)) "
        "LIMIT 1",
        (json.dumps(_DA_CASA),),
    ).fetchone()


def exigir_fase(banco: Path, ator: Ator, ferramenta: str) -> None:
    """Escritório vazio: ferramenta que não teria sobre o que agir devolve o passo de agora."""
    if ferramenta not in SO_COM_TRABALHO:
        return
    with db.leitura(banco) as con:
        if not vazio(con):
            return
        agora = passo(con, ator)
    fazer = "`onde_estamos` diz como conduzir."
    if agora:
        fazer = f"o passo de agora é “{agora['titulo']}”; {fazer}"
    raise Conflito(
        "O escritório ainda está vazio: não há cliente, caso nem publicação para isto.",
        fazer[0].upper() + fazer[1:],
        regra="R-187",
    )
