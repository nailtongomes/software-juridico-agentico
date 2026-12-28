"""O que chegou e ainda precisa de destino: publicações e avulsos (WhatsApp, e-mail, papel).

Nada fica sem destino (R-10, R-11). O destino vira trabalho com nome e data, ou se explica por
que não vira. Uma IA autônoma só sugere (R-112).
"""

import json
import re
import sqlite3
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from prumo import (
    avisos,
    caderno,
    contagem,
    cuidados,
    db,
    espera,
    fio,
    fluxos,
    leads,
    mesmo_ato,
    pendencias,
    pessoas,
    radar,
    triagem,
)
from prumo.acesso import Ator, clausula_visivel, exigir_escrita
from prumo.caderno import nota_visivel
from prumo.erros import Conflito, EstadoProtegido, Invalido, JaExiste
from prumo.relogio import MESES, hoje, local

ESTADO = {"publicacao": "destino", "chegada": "situacao"}
CRIA = ("prazo", "tarefa", "compromisso")
DESTINOS = (*CRIA, "caso", "ciencia", "guardar", "descartar")
REPETIDA = ("juntar", "separar")  # é o mesmo ato de outra publicação, ou não é (R-206)
QUEM_FAZ = {"prazo": "responsavel", "tarefa": "quem", "compromisso": "dono"}


# ---------------------------------------------------------------- registrar


def registrar_publicacao(
    banco: Path,
    ator: Ator,
    campos: dict[str, Any] | None = None,
    numero: str = "",
    **dados: Any,
) -> dict[str, Any]:
    """Acha o processo pelo número no texto, recusa repetida e não deixa sigilosa sem dono.

    `numero`: o processo que o próprio diário informa; vale mais que os citados no texto."""
    with db.transacao(banco) as con:
        return registrar_publicacao_em(con, ator, campos, numero, **dados)


def registrar_publicacao_em(
    con: sqlite3.Connection,
    ator: Ator,
    campos: dict[str, Any] | None = None,
    numero: str = "",
    **dados: Any,
) -> dict[str, Any]:
    """O mesmo, dentro de uma transação que já existe."""
    campos = {k: v for k, v in (campos or {}).items() if v is not None}
    alertas = []
    achado = None if campos.get("processo") else _processo_citado(con, campos, numero)
    processo = campos.get("processo") or (achado["id"] if achado else None)
    if campos.get("disponibilizada_em") and not campos.get("data"):
        campos["data"] = _publicada_em(con, campos, processo)
        if ator.via != "extensao":  # o que alguém digitou; o diário não erra o próprio dia
            alertas += cuidados.da_publicacao(con, campos["disponibilizada_em"])
    da_equipe = dados.get("visibilidade", "escritorio") == "escritorio"
    _recusar_repetida(con, ator, campos, processo, da_equipe)
    visivel = bool(achado and avisos.enxerga(con, ator.pessoa_id, achado["id"]))
    for x in (*mesmo_ato.SERVICO, "motivo", "sugestao"):
        if x in campos:
            raise EstadoProtegido(
                f"O campo '{x}' de publicacao é preenchido pelo sistema.",
                "Use `triar`.",
                regra="R-92",
            )
    parecida = None
    if da_equipe:
        parecida = mesmo_ato.procurar(con, campos, processo, numero)
    if parecida and parecida[1]:
        return _mesma(con, ator, parecida[0], campos)
    if mesmo_ato.so_aviso(campos.get("fonte")):
        campos["data_incerta"] = True
        alertas.append(contagem.INCERTA)
    if parecida:
        campos["possivel_igual"] = parecida[0]["id"]
        if avisos.enxerga(con, ator.pessoa_id, parecida[0]["id"]):
            alertas.append(
                _escolha([parecida[0], *parecida[2]])
                if parecida[2]
                else f"Pode ser o mesmo ato de {parecida[0]['titulo']} ({parecida[0]['id']}). "
                "Mostre as duas: `triar` com juntar ou separar."
            )
    if visivel:
        campos["processo"] = achado["id"]
    r = caderno.registrar_em(con, ator, "publicacao", campos, servico=True, **dados)
    if not parecida:
        alertas += _igual_de_outro_dia(con, ator, r["id"], campos, processo)
    if achado and not visivel:
        _encaminhar(con, ator, r["id"], achado)
        alertas.append("É de um caso restrito: a equipe dele foi avisada e dá o destino.")
    elif not campos.get("processo"):
        alertas.append(
            "Não achei o processo pelo número. Confira antes de descartar: pode ser um "
            "processo ainda não cadastrado."
        )
    pedidos = fluxos.disparar(con, ator, r["id"])
    if visivel or not achado:  # de caso restrito, nem o nome de quem recebeu
        alertas += pedidos
    if alertas:
        r["alertas"] = [*r.get("alertas", []), *alertas]
    return r


def _mesma(
    con: sqlite3.Connection, ator: Ator, fica: sqlite3.Row, campos: dict[str, Any]
) -> dict[str, Any]:
    """O mesmo ato por outra fonte: soma à que existe. O texto completo pode chamar uma regra."""
    alertas = mesmo_ato.juntar(con, ator, fica, campos)
    pedidos = fluxos.disparar(con, ator, fica["id"])
    r: dict[str, Any] = {"id": fica["id"], "juntou": True}
    if avisos.enxerga(con, ator.pessoa_id, fica["id"]):
        r["titulo"], alertas = fica["titulo"], [*alertas, *pedidos]
        r["mensagem"] = "Já estava aqui por outra fonte: ficou uma publicação só, com as duas."
    else:
        r["mensagem"] = "Já estava aqui, num caso restrito. A equipe dele cuida."
    if alertas:
        r["alertas"] = alertas
    return r


def _publicada_em(con: sqlite3.Connection, campos: dict[str, Any], processo: str | None) -> str:
    try:
        d = date.fromisoformat(campos["disponibilizada_em"])
    except ValueError:
        raise Invalido("`disponibilizada_em` deve ser AAAA-MM-DD.") from None
    feriados = contagem.feriados_de(con, _campos_de(con, processo))
    d += timedelta(days=1)
    while contagem.nao_util(d, feriados):
        d += timedelta(days=1)
    return d.isoformat()


@lru_cache(maxsize=1024)  # no primeiro dia chegam centenas de uma vez, comparadas entre si
def _so_letras(texto: str) -> str:
    return re.sub(r"\W+", "", pessoas.normalizar(texto))


def _igual_de_outro_dia(
    con: sqlite3.Connection, ator: Ator, nova: str, campos: dict[str, Any], processo: str | None
) -> list[str]:
    """Sem isto, a IA vê o mesmo texto, acha que é repetida e junta: some um prazo (R-311)."""
    texto = _so_letras(campos["teor"])
    if not processo and len(texto) < mesmo_ato.LONGO:
        return []
    clausula, p = clausula_visivel(ator)
    dias = {
        c.get("disponibilizada_em") or c["data"]
        for x in con.execute(
            f"SELECT n.campos_json FROM nota n WHERE n.tipo = 'publicacao' AND n.id != :nova "
            f"AND json_extract(n.campos_json, '$.processo') IS :processo AND {clausula}",
            {**p, "nova": nova, "processo": processo},
        )
        if _so_letras((c := json.loads(x["campos_json"]))["teor"]) == texto
    } - {campos.get("disponibilizada_em") or campos["data"]}
    if not dias:
        return []
    return [
        f"O texto é igual ao da publicação de {contagem.dizer(max(dias))}, mas esta é de outro "
        "dia: é outra, com o seu próprio prazo. Conte o prazo desta e não junte as duas."
    ]


def _escolha(iguais: list[sqlite3.Row]) -> str:
    quais = "; ".join(f"{x['titulo']} ({x['id']})" for x in iguais)
    return (
        f"Há {len(iguais)} publicações iguais, cada uma com o seu prazo, e esta pode ser de "
        f"qualquer uma: {quais}. Pergunte de qual é: `triar` com juntar e `campos` {{com: id}}. "
        "Se é outra, separar."
    )


def _recusar_repetida(
    con: sqlite3.Connection,
    ator: Ator,
    campos: dict[str, Any],
    processo: str | None,
    da_equipe: bool,
) -> None:
    """Repetida é mesma fonte, mesmo dia, mesmo processo e mesmo texto. Na dúvida, entra: perder é
    pior. Veio por outra fonte, quem compara é `mesmo_ato`: recusar o diário porque já havia o aviso
    do tribunal some com uma publicação (R-280)."""
    if not campos.get("teor"):
        return
    novo = _so_letras(campos["teor"])
    if not processo and len(novo) < 80:  # "Intime-se." de dois processos não é repetição
        return
    for x in con.execute(
        "SELECT id, campos_json FROM nota WHERE tipo = 'publicacao' AND arquivada = 0 "
        "AND (visibilidade = 'escritorio' OR dono_id = ?) "  # a particular de um colega não conta
        "AND (json_extract(campos_json, '$.data') = ? "
        "OR instr(json_extract(campos_json, '$.evidencias'), ?))",
        (ator.pessoa_id, campos.get("data"), campos.get("data")),
    ):
        nota = json.loads(x["campos_json"])
        if nota.get("processo") != processo:
            continue
        for c in mesmo_ato.registros(nota, (campos.get("fonte") or "") if da_equipe else None):
            # disponibilizadas em dias diferentes, o feriado põe as duas na mesma data: são duas
            dias = {c.get("disponibilizada_em"), campos.get("disponibilizada_em")}
            if c["data"] != campos["data"] or (None not in dias and len(dias) > 1):
                continue
            if _so_letras(c["teor"]) != novo:
                continue
            qual = f" ({x['id']})" if avisos.enxerga(con, ator.pessoa_id, x["id"]) else ""
            raise JaExiste(
                f"Esta publicação já foi registrada{qual}, com a data {contagem.dizer(c['data'])}.",
                "Saiu igual em outro dia? É outra, com o seu prazo: mande `disponibilizada_em` com "
                "o dia em que esta saiu no diário, sem `data`.",
                regra="R-110",
            )


def _processo_citado(
    con: sqlite3.Connection, campos: dict[str, Any], numero: str = ""
) -> sqlite3.Row | None:
    if numero and (certo := _com_numeros(con, {re.sub(r"\D", "", numero)})):
        return certo
    citados = {re.sub(r"\D", "", n) for n in contagem.CNJ.findall(campos.get("teor", ""))}
    return _com_numeros(con, citados)


def _com_numeros(con: sqlite3.Connection, citados: set[str]) -> sqlite3.Row | None:
    if not citados:
        return None
    achados = [
        x
        for x in con.execute(
            "SELECT id, titulo, caso_id, campos_json FROM nota "
            "WHERE tipo = 'processo' AND arquivada = 0"
        )
        if re.sub(r"\D", "", json.loads(x["campos_json"])["numero"]) in citados
    ]
    # cita dois processos nossos (ex.: principal e recurso): quem tria escolhe
    return achados[0] if len(achados) == 1 else None


def ligar_ao_processo(con: sqlite3.Connection, ator: Ator) -> int:
    """Depois de importar a carteira: o que esperava destino sem processo encontra o seu (R-189)."""
    soltas = con.execute(
        "SELECT id, campos_json FROM nota WHERE tipo = 'publicacao' AND arquivada = 0 "
        "AND caso_id IS NULL AND json_extract(campos_json, '$.destino') = 'nova'"
    ).fetchall()
    if not soltas:
        return 0
    por_numero: dict[str, list[sqlite3.Row]] = {}
    for x in con.execute(
        "SELECT id, caso_id, json_extract(campos_json, '$.numero') AS numero FROM nota "
        "WHERE tipo = 'processo' AND arquivada = 0"
    ):
        por_numero.setdefault(re.sub(r"\D", "", x["numero"] or ""), []).append(x)
    ligadas = 0
    for x in soltas:
        c = json.loads(x["campos_json"])
        citados = [re.sub(r"\D", "", n) for n in contagem.CNJ.findall(c.get("teor", ""))]
        # o do cabeçalho é o que o diário informa; sem ele, só se todos os citados derem num só
        do_topo = contagem.CNJ.search(c.get("teor", "").split("\n", 1)[0])
        quais = [re.sub(r"\D", "", do_topo[0])] if c.get("achada_por") and do_topo else citados
        destes = {p["id"]: p for n in quais for p in por_numero.get(n, [])}
        if len(destes) != 1:
            continue
        processo = next(iter(destes.values()))
        _por_no_processo(con, ator, x["id"], processo)
        fluxos.disparar(con, ator, x["id"])
        ligadas += 1
    return ligadas


def soltar_do_processo(con: sqlite3.Connection, importacao_id: str) -> None:
    """Antes de desfazer: publicação ainda sem destino não segura o processo importado."""
    presas = con.execute(
        "SELECT n.id FROM nota n JOIN importacao_item i ON i.importacao_id = ? AND i.criou "
        "AND i.nota_id = json_extract(n.campos_json, '$.processo') WHERE n.tipo = 'publicacao' "
        "AND json_extract(n.campos_json, '$.destino') = 'nova'",
        (importacao_id,),
    ).fetchall()
    for x in presas:
        con.execute(
            "UPDATE nota SET caso_id = NULL, campos_json = json_remove(campos_json, "
            "'$.processo') WHERE id = ?",
            (x["id"],),
        )
        con.execute("DELETE FROM vinculo WHERE origem_id = ? AND automatico = 1", (x["id"],))


def _por_no_processo(
    con: sqlite3.Connection, ator: Ator, pub_id: str, processo: sqlite3.Row
) -> None:
    con.execute(
        "UPDATE nota SET caso_id = :caso, campos_json = json_set(campos_json, '$.processo', :p) "
        "WHERE id = :id",
        {"caso": processo["caso_id"], "p": processo["id"], "id": pub_id},
    )
    con.execute(
        "INSERT OR IGNORE INTO vinculo (origem_id, destino_id, rotulo, automatico, criado_por, "
        "criado_em) SELECT :id, :p, 'processo', 1, :eu, criada_em FROM nota WHERE id = :id",
        {"id": pub_id, "p": processo["id"], "eu": ator.pessoa_id},
    )


def _encaminhar(con: sqlite3.Connection, ator: Ator, pub_id: str, processo: sqlite3.Row) -> None:
    """Sigilosa registrada por quem não vê o caso: vai à equipe, sem contar qual é (R-111)."""
    _por_no_processo(con, ator, pub_id, processo)
    _entregar_a_equipe(con, ator, pub_id, processo["caso_id"])


def _entregar_a_equipe(con: sqlite3.Connection, ator: Ator, nota_id: str, caso_id: str) -> None:
    responsavel = _campos_de(con, caso_id).get("responsavel")
    con.execute(
        "UPDATE nota SET caso_id = ?, dono_id = coalesce(?, dono_id) WHERE id = ?",
        (caso_id, responsavel, nota_id),
    )
    caderno.evento(con, ator, "encaminhou à equipe do caso", nota_id)
    if responsavel:
        avisos.avisar(con, ator, responsavel, "chegou", nota_id)


def registrar_ilegivel(con: sqlite3.Connection, ator: Ator, resumo: str, numero: str) -> None:
    """Publicação do diário sem data ou texto que se leia: espera destino como o que chegou por
    fora, e quem dá o destino informa o dia (R-279)."""
    registrar_do_caso(
        con, ator, resumo, "Diário (DJEN)", _processo_citado(con, {"teor": resumo}, numero)
    )


def registrar_do_caso(
    con: sqlite3.Connection, ator: Ator, resumo: str, de: str, processo: sqlite3.Row | None
) -> None:
    """Algo que o servidor trouxe sobre um processo: chega à equipe do caso e espera destino."""
    campos = {"resumo": resumo, "de": de}
    caso = (
        processo
        and con.execute(
            "SELECT id, sigiloso FROM nota WHERE id = ?", (processo["caso_id"],)
        ).fetchone()
    )
    # quem trouxe pode ser um sócio, que vê tudo: o que conta é o caso ser de todos
    aberto = caso and not caso["sigiloso"] and avisos.enxerga(con, ator.pessoa_id, processo["id"])
    if aberto:
        campos["caso_sugerido"] = caso["id"]
    r = caderno.registrar_em(con, ator, "chegada", campos, servico=True)
    if caso and not aberto:  # de caso restrito: só a equipe dele vê
        _entregar_a_equipe(con, ator, r["id"], caso["id"])


def _campos_de(con: sqlite3.Connection, nota_id: str | None) -> dict[str, Any]:
    x = con.execute("SELECT campos_json FROM nota WHERE id = ?", (nota_id,)).fetchone()
    return json.loads(x["campos_json"]) if x else {}


# ---------------------------------------------------------------- dar destino (R-10, R-12)


def triar(
    banco: Path,
    ator: Ator,
    nota_id: str,
    destino: str,
    campos: dict[str, Any] | None = None,
    motivo: str = "",
) -> dict[str, Any]:
    """Dá destino. `prazo`, `tarefa` e `compromisso` criam o item, já ligado ao que chegou."""
    campos = {k: v for k, v in (campos or {}).items() if v not in (None, "")}
    motivo = motivo.strip()
    if destino not in (*DESTINOS, *REPETIDA):
        raise Invalido(f"Destino desconhecido. Use: {', '.join(DESTINOS)}.", regra="R-10")
    with db.transacao(banco) as con:
        linha = nota_visivel(con, ator, nota_id)
        if linha["tipo"] not in ESTADO:
            raise Invalido("Só publicação ou algo que chegou recebe destino.")
        if ator.sozinha:
            return _sugerir(con, ator, linha, destino, campos, motivo)
        exigir_escrita(ator, linha["tipo"])
        if destino in REPETIDA:
            if linha["tipo"] != "publicacao":
                raise Invalido("Juntar e separar são para publicação.")
            return mesmo_ato.decidir(con, ator, linha, destino == "juntar", campos.get("com"))
        atuais = json.loads(linha["campos_json"])
        aberto: dict[str, Any] = {}
        if destino == "caso":  # o radar achou, ou chegou uma citação: caso, processo e tarefa
            radar.exigir_chegada(linha["tipo"])
            aberto = radar.habilitar(con, ator, atuais, campos)
            campos = {"caso": aberto["id"]}
        do_que_chegou = _onde_pertence(con, ator, linha, atuais, destino, campos)
        novo = _estado(linha["tipo"], destino, atuais, motivo, do_que_chegou)
        marca = _de_outra_pessoa(con, ator, linha, destino)
        caderno.aplicar_mudanca(
            con,
            ator,
            linha,
            {
                **do_que_chegou,
                **novo,
                "motivo": motivo or None,
                "sugestao": None,
                **({"conferir": None} if atuais.get("conferir") else {}),
                **({"possivel_igual": None} if atuais.get("possivel_igual") else {}),
            },
            liberar=(
                ESTADO[linha["tipo"]],
                "motivo",
                "sugestao",
                "caso",
                "cliente",
                "lead",
                "conferir",
                "possivel_igual",
            ),
            acao="deu destino",
            marca=marca,
        )
        if linha["tipo"] == "chegada" and destino != "descartar":
            _levar_arquivo(con, ator, atuais, do_que_chegou)
        # a que chegou sem processo só agora sabe de que caso é
        pedidos = (
            fluxos.disparar(con, ator, nota_id)
            if linha["tipo"] == "publicacao" and not linha["caso_id"] and destino != "descartar"
            else []
        )
        avisos.visto(con, ator, nota_id)
        if linha["tipo"] == "chegada" and destino != "descartar":
            pedidos = [*pedidos, *_proximo_vai_direto(con, ator, atuais, do_que_chegou)]
        if destino in ("ciencia", "descartar") and fluxos.desistir(con, ator, nota_id):
            pedidos = [*pedidos, "O prazo que tinha aberto sozinho saiu da agenda."]
        if aberto:
            alertas = [*aberto["alertas"], *pedidos]
            return {**aberto, "origem": nota_id, "alertas": alertas}
        if destino not in CRIA:
            return {
                "id": nota_id,
                "mensagem": FEITO[destino],
                **({"alertas": pedidos} if pedidos else {}),
            }
        criado = _criar(con, ator, linha["tipo"], nota_id, destino, campos)
        feito = _campos_de(con, criado["id"])
    r = {**criado, "origem": nota_id}
    if pedidos:
        r["alertas"] = [*r.get("alertas", []), *pedidos]
    if destino == "prazo":
        nomes = _nomes(banco)
        r["data_fatal"], r["conta"] = feito["data_fatal"], feito.get("memoria_calculo")
        for campo in ("data_inicial", "data_interna"):
            if feito.get(campo):
                r[campo] = feito[campo]
        trabalha = contagem.data_de_trabalho({"situacao": "cadastrado", **feito})
        r["mensagem"] = (
            f"{criado['titulo']}: trabalhar com {contagem.dizer(trabalha)}; possível fatal "
            f"{contagem.dizer(feito['data_fatal'])}. Com {nomes.get(feito['responsavel'])}. "
            "Falta outra pessoa conferir a data."
        )
    return r


def _de_outra_pessoa(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, destino: str
) -> dict[str, str]:
    """Dar por lida a publicação do caso de um colega: ele fica sabendo. Triar é o trabalho da
    controladoria e da secretaria, e um sócio faz isso pelos outros todo dia: a esses o freio não se
    aplica (R-389)."""
    if linha["tipo"] != "publicacao" or destino not in ("ciencia", "descartar"):
        return {}
    dele = _campos_de(con, linha["caso_id"]).get("responsavel")
    if dele in (None, ator.pessoa_id) or ator.papel in ("controladoria", "secretaria"):
        return {}
    marca = espera.frear(con, ator, dele) if ator.papel != "socio" else {}
    avisos.avisar(con, ator, dele, "ciencia", linha["id"])
    return marca


DA_REDE = "rede:"  # no `id_externo` do que outro advogado mandou: por ele a resposta volta (R-431)
FEITO = {
    "ciencia": "Registrado: só ciência, sem providência.",
    "guardar": "Guardado na ficha.",
    "descartar": "Descartado, com o motivo guardado.",
}


def _nomes(banco: Path) -> dict[str, str]:
    with db.leitura(banco) as con:
        return pessoas.nomes(con)


def _estado(
    tipo: str, destino: str, atuais: dict[str, Any], motivo: str, onde: dict[str, Any]
) -> dict[str, str]:
    ja = atuais[ESTADO[tipo]]
    if destino in ("ciencia", "descartar"):
        if ja in ("virou_prazo", "virou_tarefa_ou_compromisso", "virou_trabalho"):
            raise Conflito(
                "Isto já virou trabalho.", "Encerre o prazo ou a tarefa, com a justificativa."
            )
        if not motivo:
            raise Invalido(
                "Falta o motivo.", "Pergunte à pessoa e envie em `motivo`.", regra="R-10"
            )
    if tipo == "publicacao":
        if destino == "guardar":
            raise Invalido(
                "Publicação não se guarda sem leitura.",
                "Use prazo, tarefa, compromisso, ciencia ou descartar.",
                regra="R-10",
            )
        novo = {
            "prazo": "virou_prazo",
            "ciencia": "ciencia_sem_providencia",
            "descartar": "descartada",
        }.get(destino, "virou_tarefa_ou_compromisso")
        # uma publicação pode gerar prazo e tarefa: o prazo é o que importa mostrar
        return {"destino": ja if ja == "virou_prazo" and destino in CRIA else novo}
    if destino == "ciencia":
        raise Invalido("Ciência é para publicação.", "Use guardar, com o caso ou o cliente.")
    if destino == "guardar" and not (onde.keys() & {"caso", "cliente", "lead"}):
        raise Invalido(
            "Guardar onde?", "Informe `caso`, `cliente` ou `lead` (possível cliente) em `campos`."
        )
    return {
        "situacao": {"guardar": "guardada", "descartar": "descartada"}.get(
            destino, "virou_trabalho"
        )
    }


def _onde_pertence(
    con: sqlite3.Connection,
    ator: Ator,
    linha: sqlite3.Row,
    atuais: dict[str, Any],
    destino: str,
    campos: dict[str, Any],
) -> dict[str, Any]:
    """Processo da publicação; caso e cliente do avulso. Também completa os campos do item novo."""
    onde: dict[str, Any] = {}
    if linha["tipo"] == "publicacao":
        processo = atuais.get("processo") or campos.get("processo")
        if processo:
            onde["processo"] = processo
            if destino in CRIA:
                campos.setdefault("processo", processo)
        elif destino == "prazo":
            raise Invalido(
                "De qual processo é esta publicação?",
                "Busque pelo número e envie `processo` em `campos`; se não existir, registre.",
            )
        caso_id = nota_visivel(con, ator, processo)["caso_id"] if processo else None
    else:
        caso_id = campos.get("caso") or atuais.get("caso")
        if campos.get("processo") and not caso_id:
            caso_id = nota_visivel(con, ator, campos["processo"])["caso_id"]
        cliente = campos.pop("cliente", None) or atuais.get("cliente")
        if caso_id:
            onde["caso"] = caso_id
            cliente = cliente or _campos_de(con, caso_id).get("cliente")
        if cliente and avisos.enxerga(con, ator.pessoa_id, cliente):
            onde["cliente"] = cliente
        lead = campos.pop("lead", None) or atuais.get("lead")
        if lead and not caso_id:
            onde["lead"] = caderno.achar(con, ator, lead, ("lead",))["id"]
        if destino == "prazo" and caso_id and not campos.get("processo"):
            campos["processo"] = _unico_processo(con, ator, caso_id)
    if destino in CRIA:
        campos.pop("caso", None)
        if caso_id and destino != "prazo":
            campos["caso"] = caso_id
        if not campos.get(QUEM_FAZ[destino]):
            campos[QUEM_FAZ[destino]] = _campos_de(con, caso_id).get("responsavel") or (
                ator.pessoa_id
            )
    return onde


def _unico_processo(con: sqlite3.Connection, ator: Ator, caso_id: str) -> str:
    clausula, p = clausula_visivel(ator)
    achados = con.execute(
        f"SELECT n.id FROM nota n WHERE n.tipo = 'processo' AND n.caso_id = :caso AND {clausula}",
        {**p, "caso": caso_id},
    ).fetchall()
    if len(achados) != 1:
        raise Invalido("De qual processo é o prazo?", "Envie `processo` em `campos`.")
    return achados[0]["id"]


def _criar(
    con: sqlite3.Connection,
    ator: Ator,
    veio_de: str,
    nota_id: str,
    destino: str,
    campos: dict[str, Any],
) -> dict[str, Any]:
    liga = "publicacao" if destino == "prazo" and veio_de == "publicacao" else "origem"
    corpo = str(campos.pop("detalhes", ""))
    if liga == "publicacao" and (proposto := fluxos.proposto(con, nota_id)):
        return _assumir(con, ator, proposto, campos, corpo)
    return caderno.registrar_em(
        con, ator, destino, {**campos, liga: nota_id}, corpo_md=corpo, servico=False
    )


def _assumir(
    con: sqlite3.Connection,
    ator: Ator,
    proposto: sqlite3.Row,
    campos: dict[str, Any],
    corpo: str,
) -> dict[str, Any]:
    """O fluxo já abriu o prazo desta publicação: a decisão vale nele, sem criar outro (R-304)."""
    atuais = json.loads(proposto["campos_json"])
    if "escolha" in campos:
        novos = contagem.escolher(con, atuais, campos)
        contou: list[str] = []
    else:
        base = {k: atuais[k] for k in ("processo", "publicacao")}
        novos, contou = contagem.preencher_prazo(con, {**base, **campos})
        if not novos.get("data_fatal"):
            raise Invalido("Qual data?", "Mande `escolha`, `dias` ou `data_fatal`.", regra="R-304")
    novos = {"data_inicial": None, "memoria_calculo": None, **novos, "opcoes": None}
    r = caderno.aplicar_mudanca(
        con,
        ator,
        proposto,
        novos,
        acrescentar_ao_corpo=corpo or None,
        liberar=("opcoes", "responsavel"),
        acao="escolheu a data",
    )
    if alertas := [*contou, *r.get("alertas", [])]:
        r["alertas"] = alertas
    return r


def _levar_arquivo(
    con: sqlite3.Connection, ator: Ator, atuais: dict[str, Any], onde: dict[str, Any]
) -> None:
    """O arquivo acompanha: quem deu destino já olhou, então ele fica conferido (R-82)."""
    if not onde:
        return
    for i in _arquivos(atuais):
        doc = _veio_junto(con, ator, atuais, i)
        if not doc:
            continue
        novo: dict[str, Any] = dict(onde)
        if json.loads(doc["campos_json"])["situacao"] == "recebido":
            novo["situacao"] = "conferido"
        caderno.aplicar_mudanca(
            con, ator, doc, novo, liberar=("situacao",), acao="guardou", conferir_papel=False
        )


def _arquivos(c: dict[str, Any]) -> list[str]:
    return list(dict.fromkeys(filter(None, (c.get("arquivo"), *c.get("arquivos", [])))))


def _veio_junto(
    con: sqlite3.Connection, ator: Ator, c: dict[str, Any], doc_id: str
) -> sqlite3.Row | None:
    """O anexo de um e-mail se abre com ele: quem vê o que chegou precisa ver o que veio junto."""
    if not avisos.enxerga(con, ator.pessoa_id, doc_id) and doc_id not in c.get("arquivos", []):
        return None
    return con.execute(
        "SELECT * FROM nota WHERE id = ? AND arquivada = 0 AND visibilidade = 'escritorio'",
        (doc_id,),
    ).fetchone()


def _proximo_vai_direto(
    con: sqlite3.Connection, ator: Ator, atuais: dict[str, Any], onde: dict[str, Any]
) -> list[str]:
    """Uma pessoa disse de quem era: com o endereço no cadastro, o próximo não para aqui."""
    endereco = leads.remetente(atuais.get("remetente"))
    dono = onde.get("lead") or onde.get("cliente")
    if not endereco or not dono:
        return []
    c = _campos_de(con, dono)
    if endereco in leads.emails(c.get("email") or c.get("contato")):
        return []
    campo = "contato" if onde.get("lead") else "email"
    return [
        f"Se {endereco} é mesmo de {_titulo(con, dono)}, inclua no cadastro (`{campo}`): o "
        "próximo e-mail com o código vai direto."
    ]


def _sugerir(
    con: sqlite3.Connection,
    ator: Ator,
    linha: sqlite3.Row,
    destino: str,
    campos: dict[str, Any],
    motivo: str,
) -> dict[str, Any]:
    if json.loads(linha["campos_json"])[ESTADO[linha["tipo"]]] != "nova":
        raise Conflito("Isto já tem destino.")
    o_que = campos.get("descricao") or campos.get("o_que")
    partes = [ROTULO[destino] + (f": {o_que}" if o_que else ""), motivo]
    novo: dict[str, Any] = {"sugestao": ". ".join(p for p in partes if p)[:500]}
    if linha["tipo"] == "chegada" and campos.get("caso"):
        novo["caso_sugerido"] = nota_visivel(con, ator, campos["caso"])["id"]
    caderno.aplicar_mudanca(
        con, ator, linha, novo, liberar=("sugestao",), acao="sugeriu", conferir_papel=False
    )
    return {"id": linha["id"], "mensagem": "Sugestão guardada. Uma pessoa decide."}


ROTULO = {
    "prazo": "Prazo",
    "caso": "Abrir o caso",
    "tarefa": "Tarefa",
    "compromisso": "Compromisso",
    "ciencia": "Só ciência",
    "guardar": "Guardar no caso",
    "descartar": "Descartar",
    "juntar": "É o mesmo ato de outra",
    "separar": "É outro ato",
}


# ---------------------------------------------------------------- o que espera destino (R-11)


def pendentes(con: sqlite3.Connection, ator: Ator) -> list[dict[str, Any]]:
    """Tudo que a pessoa vê e ainda não tem destino; `meu`: é ela quem deve dar.

    Publicação é do controlador do caso (ou da controladoria). No dia útil seguinte, passa a
    aparecer também para o responsável e os sócios. Quem não vê o caso não é cobrado por ele.
    """
    clausula, p = clausula_visivel(ator)
    linhas = con.execute(
        "SELECT n.id, n.tipo, n.titulo, n.dono_id, n.caso_id, n.campos_json, n.criada_em, "
        "c.titulo AS caso, c.campos_json AS caso_json "
        "FROM nota n LEFT JOIN nota c ON c.id = n.caso_id "
        f"WHERE n.tipo IN ('publicacao', 'chegada') AND {clausula} AND coalesce("
        "json_extract(n.campos_json, '$.destino'), json_extract(n.campos_json, '$.situacao')"
        ") = 'nova' ORDER BY n.tipo DESC, n.criada_em, n.rowid",
        p,
    ).fetchall()
    papel_de = {x["id"]: x["papel"] for x in pessoas.listar(con)}
    controladoria = {i for i, papel in papel_de.items() if papel == "controladoria"}
    socios = {i for i, papel in papel_de.items() if papel == "socio"}
    regras, perguntas = triagem.ativas(con), pendencias.por_item(con, ator)
    itens = []
    for x in linhas:
        c, do_caso = json.loads(x["campos_json"]), json.loads(x["caso_json"] or "{}")
        dia = date.fromisoformat(local(x["criada_em"])[:10])
        atrasada = dia < hoje()
        if x["tipo"] == "publicacao":
            controlador = do_caso.get("controlador")
            donos = {controlador} if controlador else set(controladoria)
            donos = {d for d in donos if avisos.enxerga(con, d, x["id"])}
            responsavel = {do_caso.get("responsavel")} - {None}
            donos = donos or responsavel or socios
            if atrasada:
                donos |= responsavel | socios
        else:
            donos = {x["dono_id"]} | {
                i for i, papel in papel_de.items() if papel in ("controladoria", "secretaria")
            }
        sugerido = c.get("caso_sugerido") or c.get("lead_sugerido")
        if sugerido:
            quem_cuida = _campos_de(con, sugerido).get("responsavel")
            if quem_cuida and avisos.enxerga(con, quem_cuida, x["id"]):
                donos.add(quem_cuida)
        if sugerido and not avisos.enxerga(con, ator.pessoa_id, sugerido):
            sugerido = None
        leitura = triagem.ler(c.get("teor") or "", regras) if x["tipo"] == "publicacao" else None
        igual = c.get("possivel_igual")
        if igual and not avisos.enxerga(con, ator.pessoa_id, igual):
            igual = None
        itens.append(
            {
                "id": x["id"],
                "tipo": x["tipo"],
                "texto": c.get("teor") or c.get("resumo"),
                "sinal": leitura.rotulo if leitura else "",
                "grupo": leitura.grupo if leitura else "",
                "ordem": regras.ordem.index(leitura.grupo) if leitura else -1,
                "possivel_igual": igual,
                "possivel_igual_titulo": _titulo(con, igual),
                "outras": _outras(con, ator, c) if igual else [],
                "data_incerta": bool(c.get("data_incerta")),
                "fontes": [
                    *([c["fonte"]] if c.get("fonte") else []),
                    *(e["fonte"] for e in c.get("evidencias") or [] if e.get("fonte")),
                ],
                "de": c.get("fonte") or c.get("de"),
                "data": c.get("data") or dia.isoformat(),
                "atraso": f"sem destino desde {_desde(dia)}" if atrasada else "",
                "caso": x["caso"],
                "caso_id": x["caso_id"],
                "processo": c.get("processo"),
                "links": _links(con, ator, c),
                "assunto": c.get("assunto"),
                "conferir": c.get("conferir"),
                "sugestao": c.get("sugestao"),
                "na_agenda": _na_agenda(con, ator, c.get("resumo") or "")
                if x["tipo"] == "chegada"
                else "",
                "da_rede": str(c.get("id_externo") or "").startswith(DA_REDE),
                "processo_novo": c.get("processo_novo"),
                "caso_sugerido": sugerido,
                "caso_sugerido_titulo": _titulo(con, sugerido),
                "responsavel": do_caso.get("responsavel"),
                # a IA da triagem cuida do que ainda não tem sugestão
                "meu": not c.get("sugestao") if ator.papel == "agente" else ator.pessoa_id in donos,
                "igual_a_de": None,
                "proposto": _proposto(con, ator, x["id"]) if leitura else None,
                "pergunta": perguntas.get(x["id"]),
            }
        )
    _iguais(con, ator, itens)
    return itens


_DATA = re.compile(
    r"\b(\d{1,2})(?:/(\d{1,2})(?:/(\d{4}|\d{2}))?|º? de ("
    + "|".join(MESES)
    + r")(?: de (\d{4}))?)\b",
    re.I,
)


def _na_agenda(con: sqlite3.Connection, ator: Ator, texto: str) -> str:
    """O convite cita um dia: o que a pessoa já tem nele, antes de ela dizer que sim (R-443)."""
    dias, achados = [], []
    for m in _DATA.finditer(texto):
        mes = int(m[2]) if m[2] else MESES.index(m[4].lower()) + 1
        ano = int(m[3] or m[5] or 0)
        try:
            d = date(2000 + ano if 0 < ano < 100 else ano or hoje().year, mes, int(m[1]))
            if not ano and d < hoje():  # "12/01", dito em dezembro, é do ano que vem
                d = d.replace(year=d.year + 1)
        except ValueError:
            continue
        if hoje() <= d <= hoje() + timedelta(days=365) and d.isoformat() not in dias:
            dias.append(d.isoformat())
    clausula, p = clausula_visivel(ator)
    for dia in dias[:3]:
        tem = con.execute(
            "SELECT n.titulo, json_extract(n.campos_json, '$.quando') AS q FROM nota n "
            "WHERE n.tipo = 'compromisso' AND json_extract(n.campos_json, '$.dono') = :eu "
            f"AND substr(json_extract(n.campos_json, '$.quando'), 1, 10) = :dia AND {clausula} "
            "ORDER BY q LIMIT 3",
            {**p, "dia": dia},
        ).fetchall()
        if tem:
            ditos = "; ".join(f"{x['q'][11:16]} {x['titulo']}".strip() for x in tem)
            achados.append(f"{dia[8:]}/{dia[5:7]} já tem {ditos}")
    return f"na sua agenda, {'. '.join(achados)}" if achados else ""


def _outras(con: sqlite3.Connection, ator: Ator, c: dict[str, Any]) -> list[dict[str, str]]:
    """As publicações iguais entre as quais uma pessoa escolhe de qual é o aviso (R-280)."""
    r = mesmo_ato.procurar(con, c, c.get("processo"))
    if not r or not r[2]:
        return []
    iguais = [x for x in (r[0], *r[2]) if avisos.enxerga(con, ator.pessoa_id, x["id"])]
    todas = [{"id": x["id"], **json.loads(x["campos_json"])} for x in iguais]
    return [{"id": x["id"], "data": x["data"]} for x in sorted(todas, key=lambda x: x["data"])]


def _iguais(con: sqlite3.Connection, ator: Ator, itens: list[dict[str, Any]]) -> None:
    """Saiu de novo, igual, em outro dia: só um recado. Cada publicação tem o seu prazo (R-280)."""
    pubs = [x for x in itens if x["tipo"] == "publicacao" and x["processo"]]
    pubs = [x for x in pubs if not x["possivel_igual"]]  # aí a pergunta é outra
    if not pubs:
        return
    marcas = ", ".join("?" * len({x["processo"] for x in pubs}))
    do_processo: dict[str, list[tuple[str, str, str]]] = {}
    dia_de: dict[str, str] = {}
    for x in con.execute(
        "SELECT id, campos_json FROM nota WHERE tipo = 'publicacao' AND arquivada = 0 "
        f"AND json_extract(campos_json, '$.processo') IN ({marcas})",
        sorted({x["processo"] for x in pubs}),
    ):
        c = json.loads(x["campos_json"])
        if c.get("possivel_igual"):
            continue
        dia_de[x["id"]] = c.get("disponibilizada_em") or c["data"]
        do_processo.setdefault(c["processo"], []).append((dia_de[x["id"]], x["id"], c["teor"]))
    for x in pubs:
        antes = [
            (dia, ident)
            for dia, ident, teor in do_processo[x["processo"]]
            if dia < dia_de[x["id"]] and _so_letras(teor) == _so_letras(x["texto"])
        ]
        if antes and avisos.enxerga(con, ator.pessoa_id, max(antes)[1]):
            x["igual_a_de"] = max(antes)[0]


def _proposto(con: sqlite3.Connection, ator: Ator, pub_id: str) -> dict[str, Any] | None:
    """O prazo que um fluxo já pôs na agenda e que espera alguém escolher a data."""
    x = fluxos.proposto(con, pub_id)
    if not x or not avisos.enxerga(con, ator.pessoa_id, x["id"]):
        return None
    c = json.loads(x["campos_json"])
    return {"id": x["id"], "data_fatal": c["data_fatal"], "opcoes": len(c["opcoes"])}


def _links(con: sqlite3.Connection, ator: Ator, c: dict[str, Any]) -> list[dict[str, str]]:
    r = [{"nome": "o arquivo", "url": c["link"]}] if c.get("link") else []
    for i in _arquivos(c):
        doc = _veio_junto(con, ator, c, i)
        campos = json.loads(doc["campos_json"]) if doc else {}
        if campos.get("link"):
            r.append({"nome": campos["arquivo"], "url": campos["link"]})
    return r


def _desde(d: date) -> str:
    dias = (hoje() - d).days
    return "ontem" if dias == 1 else f"{d:%d/%m}, há {dias} dias"


def _titulo(con: sqlite3.Connection, nota_id: str | None) -> str | None:
    x = con.execute("SELECT titulo FROM nota WHERE id = ?", (nota_id,)).fetchone()
    return x["titulo"] if x else None


def painel(banco: Path, ator: Ator) -> dict[str, Any]:
    """A tela "Chegou": o que falta destino, os casos para escolher e no que deu o resto."""
    clausula, p = clausula_visivel(ator)
    with db.leitura(banco) as con:
        itens = pendentes(con, ator)
        for x in itens:
            x["leituras"] = []
            if x["processo_novo"]:
                x["novo"] = radar.sugerir(con, x["processo_novo"])
            if x["tipo"] == "publicacao" and x["grupo"] == triagem.COM_PRAZO:
                pub = {"teor": x["texto"], "processo": x["processo"]}
                x["leituras"] = contagem.leituras(con, pub)
            if x["possivel_igual"]:
                x["outra"] = _campos_de(con, x["possivel_igual"])
        casos = con.execute(
            "SELECT n.id, n.titulo, (SELECT titulo FROM nota WHERE id = "
            "json_extract(n.campos_json, '$.cliente')) AS cliente FROM nota n "
            f"WHERE n.tipo = 'caso' AND {clausula} "
            "AND json_extract(n.campos_json, '$.situacao') = 'ativo' ORDER BY n.titulo",
            p,
        ).fetchall()
        possiveis = con.execute(
            f"SELECT n.id, n.titulo FROM nota n WHERE n.tipo = 'lead' AND {clausula} "
            "AND json_extract(n.campos_json, '$.etapa') NOT IN ('virou_cliente', 'perdido') "
            "ORDER BY n.titulo",
            p,
        ).fetchall()
        processos = con.execute(
            "SELECT n.id, n.titulo, c.titulo AS caso FROM nota n JOIN nota c ON c.id = n.caso_id "
            f"WHERE n.tipo = 'processo' AND {clausula} ORDER BY c.titulo, n.titulo",
            p,
        ).fetchall()
        tratadas = con.execute(
            "SELECT n.id, n.tipo, n.titulo, n.campos_json, c.titulo AS caso "
            "FROM nota n LEFT JOIN nota c ON c.id = n.caso_id "
            f"WHERE n.tipo IN ('publicacao', 'chegada') AND {clausula} AND coalesce("
            "json_extract(n.campos_json, '$.destino'), json_extract(n.campos_json, '$.situacao')"
            ") != 'nova' ORDER BY n.atualizada_em DESC, n.rowid DESC LIMIT 10",
            p,
        ).fetchall()
        deu = []
        for x in tratadas:
            c = json.loads(x["campos_json"])
            passos = fio.fio(con, ator, x["id"])[1:]
            deu.append(
                {
                    "texto": c.get("teor") or c.get("resumo"),
                    "caso": x["caso"],
                    "destino": fio.DESTINO[c[ESTADO[x["tipo"]]]],
                    "motivo": c.get("motivo"),
                    "passos": passos,
                }
            )
        equipe = [
            {"id": x["id"], "nome": x["nome"]}
            for x in pessoas.listar(con)
            if x["papel"] != "agente"
        ]
    return {
        "itens": itens,
        "casos": [dict(x) for x in casos],
        "possiveis": [dict(x) for x in possiveis],
        "processos": [dict(x) for x in processos],
        "tratadas": deu,
        "equipe": equipe,
    }


# ---------------------------------------------------------------- guardar algo que chegou


def guardar(banco: Path, ator: Ator, resumo: str, de: str = "", link: str = "") -> dict[str, Any]:
    """Texto colado, link do arquivo ou os dois. Entra na lista e espera destino."""
    resumo, link = resumo.strip()[:20_000], link.strip()
    if not resumo:
        raise Invalido("Escreva o que chegou." if link else "Escreva ou cole o que chegou.")
    exigir_escrita(ator, "chegada")
    with db.transacao(banco) as con:
        campos: dict[str, Any] = {"resumo": resumo}
        if de.strip():
            campos["de"] = de.strip()[:200]
        if link:
            exigir_escrita(ator, "documento")
            nome = " ".join(resumo.split())[:120]
            doc = caderno.registrar_em(con, ator, "documento", {"arquivo": nome, "link": link})
            campos["arquivo"] = doc["id"]
        r = caderno.registrar_em(con, ator, "chegada", campos)
    return {**r, "mensagem": "Guardado. Falta dizer para onde vai."}


def contar(banco: Path, ator: Ator, nota_id: str, campos: dict[str, Any]) -> dict[str, Any]:
    """As datas de um prazo que viria deste item, antes de criar."""
    with db.leitura(banco) as con:
        linha = nota_visivel(con, ator, nota_id)
        atuais = json.loads(linha["campos_json"])
    dias = campos.get("dias")
    r = contagem.simular(
        banco,
        ator,
        dias if dias is not None else 0,
        campos.get("a_partir_de") or atuais.get("data") or "",
        campos.get("contado_de", "publicacao"),
        atuais.get("processo") or campos.get("processo"),
        bool(campos.get("corridos")),
        bool(campos.get("em_dobro")),
        bool(campos.get("sem_recesso")),
    )
    x = r["opcoes"][0]
    alertas = [*([contagem.INCERTA] if atuais.get("data_incerta") else []), *x["avisos"]]
    return {
        **{k: x[k] for k in ("data_inicial", "data_interna", "data_fatal", "conta")},
        "dias_ditos": {q: contagem.dizer(x[f"data_{q}"]) for q in contagem.COM_QUAL},
        "alertas": alertas,
    }
