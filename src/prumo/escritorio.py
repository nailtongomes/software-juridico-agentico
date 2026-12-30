"""Montar o escritório pela conversa: equipe, jeito da casa, carteira e publicações.

A IA conduz, o sócio decide. Este módulo diz o que falta e guarda a equipe; o acesso de cada
pessoa é o convite (`convites`), que só a pessoa abre.
"""

import json
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from prumo import (
    acompanhar,
    caderno,
    convites,
    db,
    espera,
    glossario,
    ias,
    limites,
    minimo,
    pessoas,
    primeiros_dias,
    recados,
    saida,
)
from prumo.acesso import PODEM_VER_TUDO, Ator, clausula_visivel
from prumo.erros import Conflito, Invalido
from prumo.ids import novo_id
from prumo.pessoas import normalizar
from prumo.plural import conta
from prumo.relogio import agora, dizer_passado, local

# O que cada papel vê e faz, e as primeiras frases para experimentar. Um texto só para o
# convite, a tela do sócio e a IA.
PAPEIS: dict[str, dict[str, Any]] = {
    "socio": {
        "nome": "Sócio(a)",
        "pode": "Vê tudo, inclusive os casos sigilosos, e cuida da equipe e da importação.",
        "frases": ["Me ajuda a montar o escritório", "O que tem para mim?", "Me manda a agenda"],
    },
    "advogado": {
        "nome": "Advogado(a)",
        "pode": "Cuida dos próprios casos, prazos e agenda.",
        "frases": ["O que tem para mim?", "Quais prazos vencem esta semana?", "Me manda a agenda"],
    },
    "controladoria": {
        "nome": "Controladoria",
        "pode": "Vê todos os casos, menos os sigilosos. Dá destino às publicações, cadastra e "
        "confere prazos e distribui o trabalho.",
        "frases": [
            "O que chegou e está sem destino?",
            "Quais prazos falta conferir?",
            "Me manda a agenda do escritório",
        ],
    },
    "secretaria": {
        "nome": "Secretaria",
        "pode": "Cadastra clientes, registra o que chega, marca compromissos e pede documentos.",
        "frases": [
            "Cadastra um cliente novo",
            "Chegou um recado de um cliente",
            "Me manda a agenda do escritório",
        ],
    },
    "estagiario": {
        "nome": "Estagiário(a)",
        "pode": "Vê só os casos em que foi incluído e os prazos internos que recebeu.",
        "frases": ["O que tem para mim?", "Me mostra o caso desta tarefa", "Terminei a tarefa"],
    },
}
SINONIMOS = {
    "soci": "socio",
    "advog": "advogado",
    "associad": "advogado",
    "control": "controladoria",
    "secret": "secretaria",
    "recep": "secretaria",
    "estagi": "estagiario",
}
UFS = frozenset(
    ("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO").split()  # noqa: SIM905
)
# nesta ordem: em poucos minutos a pessoa vê os próprios processos; a equipe entra depois, já com
# casos para dividir (R-185)
ETAPAS = {
    "publicacoes": "Seus processos: a OAB basta para o diário mostrar o que você já tem",
    "sistema": "Sistema atual: o que está no sistema que você já usa, ou no tribunal",
    "planilha": "Planilha: a sua lista de clientes, processos e prazos",
    "equipe": "Equipe: quem divide o trabalho, o papel e a OAB de cada um",
    "ias": "As IAs que trabalham com você: Cadastro e Tribunal",
    "rotinas": "Rotinas: o que se repete toda semana ou todo mês",
    "modelos": "Pasta do escritório: modelos e peças de referência, no seu Drive, para toda peça "
    "sair com a cara da casa",
    "ferramentas": "O que você já usa: e-mail, agenda, Drive e sistema, para a IA aproveitar",
    "pastas": "Pastas e nomes: um padrão curto no Drive, igual para todos",
    "copia": "Cópia de segurança no computador do escritório, feita sozinha toda semana",
    "termos": "Jeito da casa: como o escritório chama as coisas",
}
# com estas o escritório anda, e cada uma é um prazo (R-512); as demais, quando houver tempo
ESSENCIAIS = 5
VOLTA_EM = timedelta(days=7)  # "agora não" é adiar; na segunda vez, não se pergunta mais
MODELOS = {  # os três que todo escritório usa: palavra que aparece no título do modelo
    "contrato de honorários": "honorarios",
    "procuração": "procuracao",
    "petição inicial": "inicial",
}


def guia(papel: str, ve_tudo: bool = False) -> dict[str, Any]:
    if papel not in PODEM_VER_TUDO:
        return ias.GUIA if papel == "agente" else PAPEIS[papel]
    g = PAPEIS[papel]
    return {**g, "pode": f"{alcance(papel, ve_tudo)} {g['pode']}"}


def alcance(papel: str, ve_tudo: bool) -> str:
    """O que a pessoa vê, em uma frase (R-190)."""
    if papel not in PODEM_VER_TUDO:
        return ""
    if ve_tudo:
        return "Vê todos os casos, menos os sigilosos em que não está."
    return "Vê só os casos em que está, e os clientes deles."


def _ja_e_do_papel(texto: Any, papel: str) -> bool:
    """Repete o que o papel já dá, ou não diz nada. Pedir o contrário (o estagiário vendo tudo) é
    decisão de verdade, e continua recusado."""
    if papel in PODEM_VER_TUDO:
        return False
    contrario = "todos" if papel in ("estagiario", "agente") else "dele"
    return normalizar(str(texto)) != contrario


def _acesso(texto: Any, nome: str, papel: str) -> int:
    """'todos' ou 'dele' → 1 ou 0. Só existe para advogado e secretaria."""
    t = normalizar(str(texto))
    if t not in ("todos", "dele"):
        raise Invalido(
            f"Não entendi o acesso '{texto}' de {nome}.",
            "`acesso`: dele (só os casos em que está) ou todos (menos os sigilosos).",
            regra="R-190",
        )
    if papel not in PODEM_VER_TUDO:
        raise Invalido(
            f"O acesso de {nome} vem do papel: {PAPEIS[papel]['pode']}",
            "`acesso` é só para advogado e secretaria.",
            regra="R-190",
        )
    return int(t == "todos")


def mudar_acesso(banco: Path, ator: Ator, pessoa: str, todos: bool) -> dict[str, Any]:
    """Pela tela: abre ou fecha os casos não sigilosos para uma pessoa, na hora."""
    convites.exigir_socio(ator)
    with db.transacao(banco) as con:
        x = con.execute(
            "SELECT id, nome, papel, ve_tudo FROM pessoa WHERE id = ?",
            (pessoas.resolver(con, pessoa),),
        ).fetchone()
        novo = _acesso("todos" if todos else "dele", x["nome"], x["papel"])
        if novo != x["ve_tudo"]:
            con.execute("UPDATE pessoa SET ve_tudo = ? WHERE id = ?", (novo, x["id"]))
            recados.avisar(
                con,
                ator,
                x["id"],
                f"{ator.nome} mudou o que você vê: "
                + ("todos os casos, menos os sigilosos." if todos else "só os casos em que está."),
            )
            quem = {"pessoa": x["id"]}
            caderno.evento(
                con,
                ator,
                "mudou na equipe",
                None,
                quem | {"ve_tudo": x["ve_tudo"]},
                quem | {"ve_tudo": novo},
            )
    frase = "todos os casos, menos os sigilosos" if todos else "só os casos em que está"
    return {"id": x["id"], "mensagem": f"{x['nome']} agora vê {frase}."}


def _papel(texto: Any) -> str:
    t = normalizar(str(texto or ""))
    for comeco, papel in SINONIMOS.items():
        if t.startswith(comeco):
            return papel
    raise Invalido(
        f"Não conheço o papel '{texto}'." if t else "Falta o papel.",
        "Papéis: " + ", ".join(PAPEIS) + "; ou ia.",
        regra="R-120",
    )


def ler_oab(texto: Any) -> str | None:
    """'OAB/RN 1.234', '1234-RN' ou 'RN1234' → 'RN 1234'."""
    if not (t := str(texto or "").upper().strip()) or pessoas.NAO_ADVOGA in normalizar(t):
        return None
    ufs = [u for u in re.findall(r"(?<![A-Z])[A-Z]{2}(?![A-Z])", t) if u in UFS]
    numeros = re.findall(r"\d+", re.sub(r"(?<=\d)\.(?=\d{3})", "", t))
    if len(set(ufs)) != 1 or len(numeros) != 1:
        raise Invalido(f"Não entendi a OAB '{texto}'.", "Escreva o estado e o número: RN 1234.")
    return f"{ufs[0]} {int(numeros[0])}"


def _achar(con: sqlite3.Connection, item: dict[str, Any]) -> sqlite3.Row | None:
    """Pessoa já cadastrada: pelo id, pelo e-mail ou pelo nome igual. Parecido não serve."""
    todas = con.execute(
        "SELECT id, nome, email, oab, papel, ve_tudo FROM pessoa "
        "WHERE ativo = 1 AND papel != 'agente'"
    ).fetchall()
    email = str(item.get("email") or "").strip().lower()
    for x in todas:
        if x["id"] == item.get("id") or (email and x["email"] == email):
            return x
    iguais = [x for x in todas if normalizar(x["nome"]) == normalizar(str(item.get("nome") or ""))]
    if len(iguais) > 1:
        raise Invalido(f"Há mais de uma pessoa chamada {item.get('nome')}.", "Envie o e-mail.")
    # mesmo nome com outro e-mail é outra pessoa
    if iguais and email and iguais[0]["email"] and iguais[0]["email"] != email:
        return None
    return iguais[0] if iguais else None


def montar_equipe(
    banco: Path, ator: Ator, equipe: list[dict[str, Any]], confirmar: bool = False
) -> dict[str, Any]:
    """Cadastra e muda papéis. Sem `confirmar`, só mostra como ficaria (R-120)."""
    convites.exigir_socio(ator)
    if not equipe or len(equipe) > 30:
        raise Invalido("Envie de 1 a 30 pessoas por vez.")
    itens: list[dict[str, Any]] = []
    das_ias = [x for x in equipe if ias.e_ia(x)]
    equipe = [x for x in equipe if not ias.e_ia(x)]
    with db.transacao(banco) as con:
        vistos: set[str] = set()
        do_papel: list[str] = []
        for bruto in equipe:
            sobra = set(bruto) - {"id", "nome", "papel", "email", "oab", "acesso", "saiu"}
            if sobra:
                raise Invalido(
                    f"Não conheço: {', '.join(sorted(sobra))}.",
                    "Campos: nome, papel, email, oab, acesso, saiu.",
                )
            atual = _achar(con, bruto)
            if bruto.get("saiu"):
                itens.append(_de_saida(con, ator, bruto, atual))
                vistos.add(itens[-1]["id"])
                continue
            volta = None if atual else _que_saiu(con, bruto)
            atual = atual or volta
            nome = " ".join(str(bruto.get("nome") or (atual["nome"] if atual else "")).split())
            if not nome:
                raise Invalido("Falta o nome de uma pessoa.")
            chave = atual["id"] if atual else normalizar(nome)
            if chave in vistos:
                raise Invalido(f"{nome} aparece duas vezes.", "Diferencie pelo nome completo.")
            vistos.add(chave)
            disse = pessoas.NAO_ADVOGA in normalizar(str(bruto.get("oab") or ""))
            novo = {
                "nome": nome,
                "papel": _papel(bruto.get("papel"))
                if bruto.get("papel") or not atual
                else atual["papel"],
                "email": str(bruto.get("email") or "").strip().lower()
                or (atual["email"] if atual else None),
                "oab": None
                if disse
                else ler_oab(bruto.get("oab")) or (atual["oab"] if atual else None),
            }
            if novo["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", novo["email"]):
                raise Invalido(f"O e-mail de {nome} parece errado: {novo['email']}.")
            if bruto.get("acesso") and _ja_e_do_papel(bruto["acesso"], novo["papel"]):
                # o papel já decide: recusar custava uma volta por pessoa (R-435)
                do_papel.append(
                    f"O acesso de {nome} vem do papel, e o que veio em `acesso` não muda nada: "
                    f"{PAPEIS[novo['papel']]['pode']}"
                )
                novo["ve_tudo"] = 0
            elif bruto.get("acesso"):
                novo["ve_tudo"] = _acesso(bruto["acesso"], nome, novo["papel"])
            elif novo["papel"] not in PODEM_VER_TUDO:
                novo["ve_tudo"] = 0  # mudou de papel: se voltar a ser advogado, começa fechado
            elif atual and atual["papel"] in PODEM_VER_TUDO:
                novo["ve_tudo"] = atual["ve_tudo"]
            else:
                novo["ve_tudo"] = pessoas.padrao_de_quem_entra(con, novo["papel"])
            mudou = [k for k, v in novo.items() if atual and atual[k] != v]
            itens.append(
                {
                    **novo,
                    "id": atual["id"] if atual else None,
                    "disse": disse,
                    "nao_advoga": disse or bool(atual and atual["id"] in pessoas.nao_advogam(con)),
                    "situacao": "volta"
                    if volta
                    else "muda"
                    if mudou
                    else "igual"
                    if atual
                    else "nova",
                    "antes": {k: atual[k] for k in mudou} if atual else {},
                }
            )
        depois = {x["id"]: x["papel"] for x in pessoas.listar(con) if x["papel"] != "agente"}
        depois |= {x["id"] or f"nova {i}": x["papel"] for i, x in enumerate(itens)}
        for x in itens:
            if x["situacao"] == "sai":
                del depois[x["id"]]
        if "socio" not in depois.values():
            raise Invalido("O escritório precisa de pelo menos um sócio.", regra="R-120")
        alertas = [*do_papel, *_alertas(itens, list(depois.values()), confirmar)]
        for x in itens:
            if outros := _de_outro_socio(con, ator, x):
                frase = _dizer_do_socio(x)
                if confirmar:
                    x["espera"] = espera.comecar(con, ator, "equipe", x["id"], frase, outros, x)
                    alertas.append(x["espera"])
                else:
                    alertas.append(
                        f"{frase[0].upper()}{frase[1:]} é mudança grande: só vale em 48 horas ou "
                        "mais, e os outros sócios podem segurar. Eles são avisados na hora."
                    )
            elif confirmar:
                _guardar(con, ator, x)
                if x.get("disse"):
                    caderno.evento(con, ator, pessoas.NAO_ADVOGA, None, None, {"pessoa": x["id"]})
        # depois das pessoas: quem responde pela IA pode estar entrando agora
        chegando = {normalizar(x["nome"]): x["papel"] for x in itens if not x["id"]}
        prontas = [ias.cadastrar(con, ator, x, confirmar, chegando) for x in das_ias]
    return {
        "itens": itens,
        "ias": prontas,
        "alertas": alertas,
        "confirmado": confirmar,
    }


def incluir(
    banco: Path, ator: Ator, nome: str, papel: str, escritorio: str, url_publica: str
) -> dict[str, Any]:
    """Pela tela: nome e função, e sai o convite. O resto vem da função e se ajusta depois
    (R-488)."""
    convites.exigir_socio(ator)
    nome = " ".join(nome.split())
    if not nome or not papel:
        raise Invalido("Faltam o nome e a função.")
    with db.leitura(banco) as con:
        if any(normalizar(p["nome"]) == normalizar(nome) for p in pessoas.listar(con)):
            raise Conflito(
                f"{nome} já está na equipe.",
                "Toque no nome dela, na lista. É outra pessoa? Ponha o nome completo.",
            )
    novo = {"nome": nome, "papel": papel}
    (feito,) = montar_equipe(banco, ator, [novo], confirmar=True)["itens"]
    convite = convites.convidar(
        banco, ator, feito["id"] or feito["nome"], escritorio=escritorio, url_publica=url_publica
    )
    return {**convite, "funcao": PAPEIS[feito["papel"]]["nome"]}


def mudar_funcao(banco: Path, ator: Ator, pessoa: str, papel: str) -> dict[str, Any]:
    r = montar_equipe(banco, ator, [{"id": pessoa, "papel": papel}], confirmar=True)
    (x,) = r["itens"]
    papel = PAPEIS[x["papel"]]
    return {"mensagem": x.get("espera") or f"{x['nome']}: {papel['nome']}. {papel['pode']}"}


def _de_outro_socio(con: sqlite3.Connection, ator: Ator, x: dict[str, Any]) -> list[str]:
    """Quem pode segurar, se isto tira de outro sócio o lugar que ele tem (R-387)."""
    if x["situacao"] not in ("sai", "muda") or x["id"] == ator.pessoa_id:
        return []
    papel = con.execute("SELECT papel FROM pessoa WHERE id = ?", (x["id"],)).fetchone()["papel"]
    if papel != "socio" or (x["situacao"] == "muda" and x["papel"] == "socio"):
        return []
    return espera.quem_segura(con, ator, x["id"])


def _dizer_do_socio(x: dict[str, Any]) -> str:
    if x["situacao"] == "sai":
        return f"tirar {x['nome']} da equipe"
    return f"mudar {x['nome']} de sócio(a) para {PAPEIS[x['papel']]['nome'].lower()}"


@espera.faz("equipe")
def _acabou_a_espera(con: sqlite3.Connection, ator: Ator, alvo: str, x: dict[str, Any]) -> None:
    socios = [p["id"] for p in pessoas.listar(con) if p["papel"] == "socio"]
    if alvo not in socios:
        raise Conflito("Esta pessoa já não é sócia.")
    if len(socios) < 2:
        raise Invalido("O escritório precisa de pelo menos um sócio.", regra="R-120")
    _guardar(con, ator, x)


def _de_saida(
    con: sqlite3.Connection, ator: Ator, bruto: dict[str, Any], atual: sqlite3.Row | None
) -> dict[str, Any]:
    """Deixou o escritório: some da equipe e não recebe mais nada. O nome fica no que fez."""
    if not atual:
        raise Invalido(f"Não há {bruto.get('nome') or 'essa pessoa'} na equipe.", "Veja `equipe`.")
    if atual["id"] == ator.pessoa_id:
        raise Invalido("Você não encerra a própria entrada.", "Peça a outro sócio.")
    resta = saida.dizer_o_que_tem(con, ator, atual["id"], atual["nome"])
    return {**dict(atual), "situacao": "sai", "antes": {}, "resta": resta}


def _que_saiu(con: sqlite3.Connection, item: dict[str, Any]) -> sqlite3.Row | None:
    """Voltou ao escritório: o mesmo cadastro, com o histórico. O e-mail basta; pelo nome, só se
    disserem `saiu` false, porque xará é outra pessoa."""
    email = str(item.get("email") or "").strip().lower()
    nome = normalizar(str(item.get("nome") or "")) if item.get("saiu") is False else ""
    for x in con.execute(
        "SELECT id, nome, email, oab, papel, ve_tudo FROM pessoa "
        "WHERE ativo = 0 AND papel != 'agente'"
    ):
        if x["id"] == item.get("id") or (email and x["email"] == email):
            return x
        if nome and normalizar(x["nome"]) == nome:
            return x
    return None


def _guardar(con: sqlite3.Connection, ator: Ator, x: dict[str, Any]) -> None:
    if x["situacao"] == "igual":
        return
    if x["situacao"] == "sai":
        saida.desativar_em(con, ator, x["id"])
        return
    if x["situacao"] == "volta":
        limites.exigir_vaga(con)
        con.execute("UPDATE pessoa SET ativo = 1 WHERE id = ?", (x["id"],))
        caderno.evento(con, ator, "voltou à equipe", None, None, {"pessoa": x["id"]})
    dono = con.execute(
        "SELECT ativo FROM pessoa WHERE email = ? AND id IS NOT ?", (x["email"], x["id"])
    ).fetchone()
    if dono:
        raise Invalido(f"O e-mail {x['email']} já é de outra pessoa.")
    dados = {k: x[k] for k in ("nome", "papel", "email", "oab", "ve_tudo")}
    if x["situacao"] == "nova":
        limites.exigir_vaga(con)
        x["id"] = novo_id("pes")
        con.execute(
            "INSERT INTO pessoa (id, nome, email, oab, papel, ve_tudo, criada_em) "
            "VALUES (:id, :nome, :email, :oab, :papel, :ve_tudo, :agora)",
            {**dados, "id": x["id"], "agora": agora()},
        )
        caderno.evento(con, ator, "incluiu na equipe", None, None, {"pessoa": x["id"], **dados})
        if x["papel"] == "socio":
            recados.aos_socios(
                con, ator, f"{ator.nome} incluiu {x['nome']} como sócio(a).", (x["id"],)
            )
        return
    con.execute(
        "UPDATE pessoa SET nome = :nome, papel = :papel, email = :email, oab = :oab, "
        "ve_tudo = :ve_tudo WHERE id = :id",
        {**dados, "id": x["id"]},
    )
    novo = {"pessoa": x["id"], **{k: dados[k] for k in x["antes"]}}
    caderno.evento(con, ator, "mudou na equipe", None, x["antes"], novo)
    _contar_a_quem_mudou(con, ator, x)


NO_CADASTRO = {"nome": "nome", "papel": "papel", "email": "e-mail", "oab": "OAB"}


def _contar_a_quem_mudou(con: sqlite3.Connection, ator: Ator, x: dict[str, Any]) -> None:
    """Ninguém descobre depois que mudaram o próprio cadastro (R-391)."""
    antes = x["antes"]
    ditos = [
        f"{rotulo}, de {antes[k] or 'vazio'} para {x[k] or 'vazio'}"
        for k, rotulo in NO_CADASTRO.items()
        if k in antes
    ]
    if "ve_tudo" in antes and "papel" not in antes:
        ditos.append("o que você vê, para " + ("todos os casos" if x["ve_tudo"] else "só os seus"))
    if ditos:
        recados.avisar(con, ator, x["id"], f"{ator.nome} mudou o seu cadastro: {'; '.join(ditos)}.")
    if antes.get("email"):  # quem trocou o endereço não pode calar o antigo
        recados.avisar(
            con,
            ator,
            x["id"],
            f"{ator.nome} trocou o seu e-mail no Prumo. Foi combinado? Então está tudo certo.",
            para_email=antes["email"],
            volta=json.dumps({"cadastro": antes["email"]}),
            volta_ate=espera.ate(con),
            so_email=True,
            a_mim=True,
        )
    if x["papel"] == "socio" and "papel" in antes:
        texto = f"{x['nome']} agora é sócio(a), por {ator.nome}: vê até os casos sigilosos."
        recados.aos_socios(con, ator, texto, (x["id"],))


def _alertas(itens: list[dict[str, Any]], papeis: list[str], feito: bool) -> list[str]:
    r = [x["resta"] for x in itens if x.get("resta")]
    itens = [x for x in itens if x["situacao"] != "sai"]
    socios = [
        x["nome"]
        for x in itens
        if x["papel"] == "socio" and (x["situacao"] == "nova" or "papel" in x["antes"])
    ]
    if socios:
        r.append(
            f"{', '.join(socios)}: sócio vê até os casos sigilosos e mexe na equipe."
            + ("" if feito else " Confirme.")
        )
    sem_oab = [
        x["nome"]
        for x in itens
        if x["papel"] in ("socio", "advogado") and not x["oab"] and not x["nao_advoga"]
    ]
    if sem_oab:
        r.append(
            f"Sem OAB não dá para buscar as publicações de {', '.join(sem_oab)}. Não advoga? Mande "
            "`oab`: “não advoga”."
        )
    if len(papeis) > 1 and "controladoria" not in papeis:
        r.append("Ninguém na controladoria: diga em cada caso quem controla os prazos.")
    return r


def situacao(banco: Path, ator: Ator) -> dict[str, Any]:
    """Em que pé está a montagem."""
    convites.exigir_socio(ator)
    with db.leitura(banco) as con:
        return _situacao(con, ator)


def _situacao(con: sqlite3.Connection, ator: Ator) -> dict[str, Any]:
    gente = [p for p in pessoas.listar(con) if p["papel"] != "agente"]
    ligados = convites.conectados(con)
    chamados = {k: x for k, x in convites.abertos(con).items() if k not in ligados}
    esperando = [
        f"{p['nome']} (convite {dizer_passado(local(chamados[p['id']]['quando']))})"
        for p in gente
        if convites.vale(chamados.get(p["id"]))
    ]
    erros = convites.nao_sairam(con)
    fora = [
        p["nome"]
        + (
            f" (o e-mail não saiu: {erros[p['id']]})"
            if p["id"] in erros
            else " (o convite venceu sem uso)"
            if p["id"] in chamados
            else ""
        )
        for p in gente
        if p["id"] not in ligados and not convites.vale(chamados.get(p["id"]))
    ]
    volta = (datetime.fromisoformat(agora()) - VOLTA_EM).isoformat(timespec="seconds")
    pulou = {
        x["acao"].removeprefix("pulou a etapa ")
        for x in con.execute(
            "SELECT acao FROM evento WHERE acao LIKE 'pulou a etapa %' "
            "GROUP BY acao HAVING count(*) > 1 OR max(quando) > ?",
            (volta,),
        )
    }

    def quantos(tipo: str) -> int:
        return con.execute(
            "SELECT count(*) AS n FROM nota WHERE tipo = ? AND arquivada = 0", (tipo,)
        ).fetchone()["n"]

    lidas = con.execute(
        "SELECT count(*) AS n FROM diario_fonte WHERE lida_em IS NOT NULL"
    ).fetchone()["n"]
    h = con.execute(
        "SELECT count(*) AS total, count(lida_em) AS lidas FROM diario_historico"
    ).fetchone()
    achados = con.execute("SELECT count(*) AS n FROM processo_achado").fetchone()["n"]
    if not any(p["oab"] for p in gente):
        diario = "falta a OAB"
    elif not lidas:
        diario = "OAB cadastrada; falta ler os últimos 45 dias"
    elif not h["total"]:
        diario = "últimos 45 dias lidos"
    else:
        diario = f"diário lido; histórico: {h['lidas']} de {h['total']} períodos"
    dele = usa(con, ator)
    casa = modelos(con, ator)
    ha = conta(len(casa["itens"]), "guardado")
    if casa["faltam"]:
        ha += f"; falta: {', '.join(casa['faltam'])}"
    x = con.execute(
        "SELECT titulo FROM nota WHERE tipo = 'organizacao' AND arquivada = 0 "
        "AND json_extract(campos_json, '$.arquivo') IS NOT NULL"
    ).fetchone()
    padrao = x["titulo"] if x else ""
    termos, processos, casos = quantos("termo"), quantos("processo"), quantos("caso")
    carteira = f"{conta(casos, 'caso')} e {conta(processos, 'processo')}"
    if achados > processos:
        carteira += f"; o diário já mostrou {conta(achados, 'processo')}"
    if presos := len(minimo.a_identificar(con)):
        carteira += f"; {presos} com o cliente a identificar"
    equipe = f"{len(gente)} na equipe"
    if fora:
        equipe += f"; falta convidar: {', '.join(fora)}"
    if esperando:
        equipe += f"; convite enviado, falta conectar: {', '.join(esperando)}"
    rotinas = con.execute(
        # os que já vêm com o Prumo não contam: a pergunta é o que a casa montou
        "SELECT count(*) AS n FROM fluxo WHERE ativo = 1 AND criado_por IS NOT NULL"
    ).fetchone()["n"]
    copia = next((x for x in acompanhar.fontes(con) if x["copia"]), None)
    passos, assentos = primeiros_dias.ver(con), primeiros_dias.ocupados(con)
    pronto = {
        "rotinas": (rotinas > 0, f"{rotinas} valendo"),
        "ferramentas": (bool(dele), ", ".join(dele) or "ainda não perguntado"),
        "publicacoes": (lidas > 0, diario),
        "sistema": (casos > 0, carteira),
        "planilha": (casos > 0, "" if passos else carteira),
        "ias": (bool(assentos), f"no assento: {', '.join(assentos)}" if assentos else "nenhuma"),
        "modelos": (bool(casa["itens"]), ha),
        "pastas": (bool(padrao), padrao or "ainda sem padrão"),
        "copia": (bool(copia and copia["dito"]), _da_copia(copia)),
        "termos": (termos > 0, conta(termos, "guardado")),
        "equipe": (len(gente) > 1 and not fora, equipe),
    }
    nomes, socios = pessoas.nomes(con), {p["id"] for p in gente if p["papel"] == "socio"}
    com = {k: nomes.get(p.quem, "") for k, p in passos.items() if p.quem not in socios}
    return {
        "etapas": [
            {
                "id": k,
                "titulo": titulo,
                "pronta": passos[k].feito if k in passos else pronto[k][0],
                "pulada": k in pulou,
                "com": com.get(k, ""),  # passou a outra pessoa: não é mais o passo do sócio
                "prazo": k in passos,
                "detalhe": pronto[k][1],
                # equipe já gravada: falta só chamar, e perguntar tudo de novo irrita
                "pagina": "convites" if k == "equipe" and len(gente) > 1 else k,
            }
            for k, titulo in ETAPAS.items()
        ],
        "equipe": gente,
    }


def _da_copia(copia: dict[str, Any] | None) -> str:
    if not copia:
        return "ainda não há"
    return f"a última, {copia['dito']}" if copia["dito"] else "pedida, e ainda não feita"


def etapas(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    return _situacao(con, ator)["etapas"]


def modelos(con: sqlite3.Connection, ator: Ator) -> dict[str, Any]:
    """Os modelos e as pastas da casa, e quais dos três básicos ainda faltam."""
    clausula, p = clausula_visivel(ator)
    itens = [
        {"id": x["id"], "titulo": x["titulo"], **json.loads(x["campos_json"])}
        for x in con.execute(
            f"SELECT n.id, n.titulo, n.campos_json FROM nota n WHERE {clausula} "
            "AND n.tipo = 'conhecimento' "
            "AND json_extract(n.campos_json, '$.categoria') IN ('modelo', 'pasta') "
            "ORDER BY n.titulo",
            p,
        )
    ]
    titulos = [pessoas.normalizar(x["titulo"]) for x in itens]
    return {
        "itens": itens,
        "faltam": [n for n, palavra in MODELOS.items() if not any(palavra in t for t in titulos)],
    }


def usa(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """As ferramentas que a própria pessoa disse usar."""
    clausula, p = clausula_visivel(ator)
    linhas = con.execute(
        f"SELECT n.titulo FROM nota n WHERE n.tipo = 'ferramenta' AND n.arquivada = 0 "
        f"AND n.dono_id = :dela AND {clausula} ORDER BY n.rowid LIMIT 15",
        {**p, "dela": ator.pessoa_id},
    )
    return [x["titulo"] for x in linhas]


def pular(banco: Path, ator: Ator, etapa: str) -> None:
    """Fica para depois: volta em 7 dias. Pulou de novo, não se pergunta mais (R-186)."""
    convites.exigir_socio(ator)
    if etapa not in ETAPAS:
        raise Invalido(f"Não existe a etapa '{etapa}'.", f"Etapas: {', '.join(ETAPAS)}.")
    with db.transacao(banco) as con:
        acao = f"pulou a etapa {etapa}"
        ja = con.execute("SELECT 1 FROM evento WHERE acao = ? LIMIT 1", (acao,)).fetchone()
        caderno.evento(con, ator, acao, None)
        primeiros_dias.adiar(con, ator, etapa, VOLTA_EM.days, de_vez=bool(ja))


def primeira_vez(con: sqlite3.Connection, ator: Ator) -> bool:
    """A pessoa nunca fez nada além de conectar: a IA dá as boas-vindas."""
    return not con.execute(
        "SELECT 1 FROM evento WHERE pessoa_id = ? AND acao != 'conectou a IA' "
        "AND via != 'extensao' LIMIT 1",
        (ator.pessoa_id,),
    ).fetchone()


def termos(con: sqlite3.Connection) -> list[str]:
    return glossario.dizer(glossario.do_escritorio(con))
