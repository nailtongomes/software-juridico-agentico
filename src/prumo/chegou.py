"""O que chegou e ainda precisa de destino: publicações e avulsos (WhatsApp, e-mail, papel).

Nada fica sem destino (R-10, R-11). O destino vira trabalho com nome e data, ou se explica por
que não vira. Uma IA autônoma só sugere (R-112). Publicação passa pela `esteira`: uma pessoa
valida, e só então o prazo entra na agenda (R-453).
"""

import json
import re
import sqlite3
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from prumo import (
    avisos,
    caderno,
    contagem,
    cuidados,
    db,
    espera,
    esteira,
    etapas_triagem,
    fio,
    fluxos,
    limites,
    medidas,
    mesmo_ato,
    minimo,
    pendencias,
    pessoas,
    plantao,
    radar,
    regras_plantao,
    subtipos,
    triagem,
)
from prumo.acesso import VIAS_DA_IA, Ator, clausula_visivel, exigir_decisao, exigir_escrita
from prumo.caderno import nota_visivel
from prumo.erros import Conflito, ErroPrumo, EstadoProtegido, Invalido, JaExiste, SemPermissao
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
    *,
    codigo_djen: str = "",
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
    outro_codigo = _recusar_repetida(con, ator, campos, processo, da_equipe, codigo_djen)
    visivel = bool(achado and avisos.enxerga(con, ator.pessoa_id, achado["id"]))
    for x in (*mesmo_ato.SERVICO, "motivo", "sugestao", "sugestoes"):
        if x in campos:
            raise EstadoProtegido(
                f"O campo '{x}' de publicacao é preenchido pelo sistema.",
                "Use `triar`.",
                regra="R-92",
            )
    parecida = None
    if outro_codigo:
        parecida = (outro_codigo, False, [])
    elif da_equipe:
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
    codigo_djen: str,
) -> sqlite3.Row | None:
    """Repetida é mesma fonte, mesmo dia, mesmo processo e mesmo texto. Na dúvida, entra: perder é
    pior. Veio por outra fonte, quem compara é `mesmo_ato`: recusar o diário porque já havia o aviso
    do tribunal some com uma publicação (R-280)."""
    if not campos.get("teor"):
        return
    novo = _so_letras(campos["teor"])
    if not processo and len(novo) < 80:  # "Intime-se." de dois processos não é repetição
        return
    for x in con.execute(
        "SELECT id, titulo, campos_json FROM nota WHERE tipo = 'publicacao' AND arquivada = 0 "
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
            # Códigos oficiais diferentes exigem comparação, mesmo com texto igual.
            if (
                codigo_djen
                and con.execute(
                    "SELECT 1 FROM publicacao_externa WHERE nota_id=? AND codigo<>? "
                    "AND codigo NOT LIKE '%:%'",
                    (x["id"], codigo_djen),
                ).fetchone()
            ):
                return x
            qual = f" ({x['id']})" if avisos.enxerga(con, ator.pessoa_id, x["id"]) else ""
            recusa = JaExiste(
                f"Esta publicação já foi registrada{qual}, com a data {contagem.dizer(c['data'])}.",
                "Saiu igual em outro dia? É outra, com o seu prazo: mande `disponibilizada_em` com "
                "o dia em que esta saiu no diário, sem `data`.",
                regra="R-110",
            )
            recusa.nota_id = x["id"]  # a conta do dia diz de qual ela é repetida (R-457)
            raise recusa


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
    simular: bool = False,
    *,
    versao: int | None = None,
    fila: Literal["publicacoes", "pendentes"] | None = None,
) -> dict[str, Any]:
    """Dá destino. `prazo`, `tarefa` e `compromisso` criam o item, já ligado ao que chegou.
    `simular`: faz tudo, mostra e volta atrás."""
    with db.transacao(banco) as con:
        con.execute("SAVEPOINT ensaio")
        r = triar_em(con, ator, nota_id, destino, campos, motivo, versao=versao, fila=fila)
        if simular:
            con.execute("ROLLBACK TO ensaio")
            etapas_triagem.simular(r)
            r = {**r, "id": nota_id, "mensagem": f"{ENSAIO} {r['mensagem']}"}
        con.execute("RELEASE ensaio")
        return r


def _tem_prazo(con: sqlite3.Connection, publicacao: str) -> bool:
    return bool(
        con.execute(
            "SELECT 1 FROM nota WHERE tipo = 'prazo' AND arquivada = 0 "
            "AND json_extract(campos_json, '$.publicacao') = ?",
            (publicacao,),
        ).fetchone()
    )


ENSAIO = "Simulação, nada foi gravado."


def triar_em(
    con: sqlite3.Connection,
    ator: Ator,
    nota_id: str,
    destino: str,
    campos: dict[str, Any] | None = None,
    motivo: str = "",
    dos_montes: tuple[str, ...] = (),
    *,
    versao: int | None = None,
    fila: Literal["publicacoes", "pendentes"] | None = None,
) -> dict[str, Any]:
    """O mesmo, dentro de uma transação. `dos_montes`: em bloco, recusa o que já teve destino ou não
    está num destes."""
    limites.sem_recusa(con)  # validar prazo não espera espaço (R-458)
    campos = {k: v for k, v in (campos or {}).items() if v not in (None, "")}
    destino, campos = subtipos.do_destino(destino, campos)
    motivo = motivo.strip()
    if destino not in (*DESTINOS, *REPETIDA):
        ditos = ", ".join(map(subtipos.destino_dito, DESTINOS))
        raise Invalido(f"Destino desconhecido. Use: {ditos}.", regra="R-10")
    linha = nota_visivel(con, ator, nota_id)
    if linha["tipo"] not in ESTADO or (fila == "publicacoes" and linha["tipo"] != "publicacao"):
        raise Invalido(
            "Escolha uma publicação."
            if fila
            else "Só publicação ou algo que chegou recebe destino."
        )
    if versao is not None and linha["versao"] != versao:
        raise Conflito("O item mudou. Atualize a fila e confira o histórico antes de decidir.")
    if ator.escopo == "leitura":
        exigir_decisao(ator)
    if (
        fila
        and linha["tipo"] == "publicacao"
        and destino not in REPETIDA
        and json.loads(linha["campos_json"])["destino"] != "nova"
    ):
        raise Conflito("A publicação já foi tratada. Confira o destino na ficha.")
    if ator.sozinha:
        return _sugerir(con, ator, linha, destino, campos, motivo)
    exigir_escrita(ator, linha["tipo"])
    if destino in REPETIDA:
        if linha["tipo"] != "publicacao":
            raise Invalido("Juntar e separar são para publicação.")
        return mesmo_ato.decidir(con, ator, linha, destino == "juntar", campos.get("com"))
    atuais = json.loads(linha["campos_json"])
    de_publicacao = linha["tipo"] == "publicacao"
    pela_ia = ator.via in VIAS_DA_IA
    cadastrei: dict[str, Any] | None = None
    nova = de_publicacao and atuais[ESTADO["publicacao"]] == "nova"
    solta = nova and not (atuais.get("processo") or campos.get("processo"))
    if solta and pela_ia and destino in CRIA:
        cadastrei = _cadastrar_o_minimo(con, ator, atuais)
        linha = nota_visivel(con, ator, nota_id)
        atuais = json.loads(linha["campos_json"])
    lida: dict[str, Any] = {}
    if dos_montes and atuais[ESTADO[linha["tipo"]]] != "nova":
        raise Conflito("Já tem destino: alguém passou na frente.")
    if de_publicacao and (destino == "prazo" or dos_montes):
        lida = _classificar(con, ator, linha, atuais)
        if dos_montes and lida["monte"] not in dos_montes:
            porque = f": {lida['porque']}" if lida["porque"] else ""
            raise Conflito(f"Agora está em “{esteira.NOME[lida['monte']]}”{porque}.")
    marcada: dict[str, Any] = {}
    if pela_ia and lida.get("marcada") and destino == "prazo" and not campos:  # (R-466)
        marcada = _da_hora_marcada(atuais, lida)
        if ja := _ja_na_agenda(con, linha["caso_id"], marcada):
            marcada = {}
            if not lida["opcoes"]:
                destino = "ciencia"
                motivo = motivo or f"{ja['titulo']} já está na agenda para este dia ({ja['id']})"
        elif not lida["opcoes"]:
            destino, campos, marcada = "compromisso", marcada, {}
    data_informada = bool(campos.get("data_fatal")) and campos.get("escolha") is None
    if de_publicacao and destino == "prazo":
        regra = lida.get("distribuicao", {})
        if regra.get("duvida") and not campos.get("responsavel"):
            raise Invalido(regra["motivo"])
        if regra.get("motivo") and campos.get("responsavel"):
            referido = campos["responsavel"]
            if not isinstance(referido, str) or pessoas.resolver(
                con, referido, ator.pessoa_id
            ) not in regras_plantao.disponiveis(con, atuais["processo"]):
                raise Invalido("Escolha um advogado disponível para o processo.")
        if regra.get("quem") and not campos.get("responsavel"):
            campos["responsavel"] = regra["quem"]
        perto = esteira.para_a_agenda(con, atuais, lida) if pela_ia else None
        campos = _com_a_proposta(lida, campos, perto)
        if isinstance(campos.get("descricao"), str):
            etapas_triagem.conferir_providencia(con, nota_id, campos["descricao"])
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
            **({"sugestoes": None} if atuais.get("sugestoes") else {}),
            **({"conferir": None} if atuais.get("conferir") else {}),
            **({"possivel_igual": None} if atuais.get("possivel_igual") else {}),
        },
        liberar=(
            ESTADO[linha["tipo"]],
            "motivo",
            "sugestao",
            "sugestoes",
            "caso",
            "cliente",
            "conferir",
            "possivel_igual",
        ),
        acao="deu destino",
        marca=marca,
    )
    if lida:
        medidas.da_triagem(con, lida, destino, ator.via)
    if cadastrei:
        sem = ", sem cliente" if cadastrei["sem_cliente"] else ""
        medidas.contar(con, f"cadastro mínimo: pela publicação{sem}")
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
    if aberto:
        alertas = [*aberto["alertas"], *pedidos]
        return {**aberto, "origem": nota_id, "alertas": alertas}
    if destino not in CRIA:
        return {
            "id": nota_id,
            "mensagem": f"{FEITO[destino]} {motivo}".strip() if dos_montes else FEITO[destino],
            **({"alertas": pedidos} if pedidos else {}),
        }
    validado = (
        _validar(con, ator, nota_id, lida, campos, data_informada=data_informada)
        if lida and destino == "prazo"
        else {}
    )
    criado = _criar(con, ator, linha["tipo"], nota_id, destino, campos, validado)
    if validado:
        pedidos = [*pedidos, *fluxos.validado(con, nota_id, criado["id"])]
    feito = _campos_de(con, criado["id"])
    if destino == "prazo":
        regras_plantao.registrar(
            con, ator, nota_id, criado["id"], lida.get("distribuicao", {}), feito["responsavel"]
        )
    r = {**criado, "origem": nota_id}
    if cadastrei:
        r["cadastrei"] = cadastrei["titulo"]
        r["sem_cliente"] = cadastrei["sem_cliente"]
    if destino == "compromisso":
        r["quando"] = feito["quando"]
        pedidos = [*pedidos, *_outras_marcadas(con, criado["id"], feito)]
    if marcada:
        try:
            junto = _criar(con, ator, linha["tipo"], nota_id, "compromisso", marcada, {})
            r["tambem"] = {"id": junto["id"], "titulo": junto["titulo"], **_quando(marcada)}
        except ErroPrumo as erro:
            pedidos = [*pedidos, f"{marcada['o_que']} não entrou na agenda: {erro.mensagem}"]
    if destino == "tarefa" and de_publicacao and not _tem_prazo(con, nota_id):
        lida = _classificar(con, ator, linha, atuais)
        if lida["opcoes"]:  # (R-506)
            pedidos = [
                *pedidos,
                "O texto parece abrir prazo no tribunal, e só entrou um prazo interno. Corre "
                "prazo para nós? `triar` de novo, com destino prazo.",
            ]
    if pedidos:
        r["alertas"] = [*r.get("alertas", []), *pedidos]
    if destino == "prazo":
        nomes = pessoas.nomes(con)
        r["data_fatal"], r["conta"] = feito["data_fatal"], feito.get("memoria_calculo")
        for campo in ("data_inicial", "data_interna"):
            if feito.get(campo):
                r[campo] = feito[campo]
        trabalha = contagem.data_de_trabalho({"situacao": "cadastrado", **feito})
        r["mensagem"] = (
            f"{criado['titulo']}: trabalhar com {contagem.dizer(trabalha)}; possível fatal "
            f"{contagem.dizer(feito['data_fatal'])}. Com {nomes.get(feito['responsavel'])}. "
            + (
                f"Validado por {ator.nome}."
                if "situacao" in validado
                else f"Na agenda, a validar ({validado['a_validar']}): `conferir`."
                if "a_validar" in validado
                else "Falta outra pessoa conferir a data."
            )
        )
        etapas = etapas_triagem.listar(con, ator, criado["id"], feito["data_fatal"])
        if etapas:
            r["etapas_fluxo"] = etapas
            r["mensagem"] += f" Etapas do fluxo: {len(etapas)}."
            if any(e["ajustar"] for e in etapas):
                r["mensagem"] += (
                    " Ajuste já as metas internas fora do período. A data judicial foi mantida."
                )
    return r


def _cadastrar_o_minimo(
    con: sqlite3.Connection, ator: Ator, c: dict[str, Any]
) -> dict[str, Any] | None:
    """O processo não está na carteira: nasce já, com o que o diário disse (R-468)."""
    m = contagem.CNJ.search(c.get("teor", "").split("\n", 1)[0])
    feito = minimo.cadastrar(con, ator, re.sub(r"\D", "", m[0])) if m else None
    if feito:
        ligar_ao_processo(con, ator)
    return feito


HORA_INCERTA = "08:00"


def _da_hora_marcada(c: dict[str, Any], lida: dict[str, Any]) -> dict[str, Any]:
    """A audiência, a perícia ou o julgamento que o texto marca, no dia dele (R-466)."""
    dia, _, hora = lida["marcada"].partition("T")
    ato = lida["ato"]
    return {
        "o_que": f"{ato}: {'confira hora e lugar' if not hora else 'confira o lugar'}",
        "quando": f"{dia}T{hora or HORA_INCERTA}",
        "tipo": {"Audiência": "audiencia", "Perícia": "pericia"}.get(ato, "outro"),
        "detalhes": lida["trecho"],
    }


def _ja_na_agenda(
    con: sqlite3.Connection, caso_id: str | None, marcada: dict[str, Any]
) -> sqlite3.Row | None:
    """Duas intimações da mesma audiência (uma por parte, uma por advogado) são um compromisso."""
    return con.execute(
        "SELECT id, titulo FROM nota WHERE tipo = 'compromisso' AND arquivada = 0 "
        "AND caso_id = ? AND substr(json_extract(campos_json, '$.quando'), 1, 10) = ? "
        "AND json_extract(campos_json, '$.tipo') = ?",
        (caso_id, marcada["quando"][:10], marcada["tipo"]),
    ).fetchone()


def _outras_marcadas(con: sqlite3.Connection, novo: str, c: dict[str, Any]) -> list[str]:
    """O caso já tinha outra marcada adiante: pode ser a mesma, remarcada."""
    return [
        f"Este caso já tinha {x['titulo']} em {_dia_e_hora(x['quando'])} ({x['id']}). Foi "
        "remarcada? Tire a antiga: `decidir` descartar."
        for x in con.execute(
            "SELECT id, titulo, json_extract(campos_json, '$.quando') AS quando FROM nota WHERE "
            "tipo = 'compromisso' AND arquivada = 0 AND id != ? AND caso_id = ? "
            "AND json_extract(campos_json, '$.tipo') = ? AND quando >= ?",
            (novo, c.get("caso"), c.get("tipo"), hoje().isoformat()),
        )
    ]


def _quando(c: dict[str, Any]) -> dict[str, str]:
    return {"quando": c["quando"], "dito": _dia_e_hora(c["quando"])}


def _dia_e_hora(quando: str) -> str:
    return f"{contagem.dizer(quando[:10])} às {quando[11:16]}"


def _classificar(
    con: sqlite3.Connection, ator: Ator, linha: sqlite3.Row, c: dict[str, Any]
) -> dict[str, Any]:
    """Em que monte a publicação está agora, com as datas contadas pelos feriados de agora."""
    regras = triagem.ativas(con)
    classificar = esteira.classificador(con, regras, pessoas.nomes(con))
    leitura, do_caso = triagem.ler(c["teor"], regras), _campos_de(con, linha["caso_id"])
    pergunta = linha["id"] in pendencias.por_item(con, ator)
    lida = classificar(c, linha["caso_id"], do_caso, leitura, pergunta)
    regras_plantao.aplicar(con, ator, c, do_caso, lida)
    return lida


def _com_a_proposta(
    lida: dict[str, Any], campos: dict[str, Any], perto: dict[str, Any] | None
) -> dict[str, Any]:
    """O que não foi dito vem da esteira: o que fazer, quem faz e a data, se é uma só. `perto`: a
    data da IA que não escolheu, para nada ficar fora da agenda (R-461)."""
    campos, opcoes = dict(campos), lida["opcoes"]
    n, vista = campos.pop("escolha", None), campos.pop("vista", None)
    campos.setdefault("descricao", lida["o_que"])
    if lida["quem"]:
        campos.setdefault("responsavel", lida["quem"])
    if n is None and (campos.get("dias") is not None or campos.get("data_fatal")):
        return campos
    if n is None and len(opcoes) == 1:
        n = 1
    if n is None and perto:
        return {**contagem.da_opcao(perto), **campos}
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= len(opcoes):
        quais = "; ".join(
            f"{i}) {contagem.dizer(x['data_fatal'])}, {x['leitura']}"
            for i, x in enumerate(opcoes, 1)
        )
        raise Invalido(
            "Qual data? A pessoa escolhe." if opcoes else "O texto não diz quantos dias são.",
            f"Mande `escolha` em `campos`: {quais}." if opcoes else "Pergunte e mande `dias`.",
            regra="R-304",
        )
    if vista and opcoes[n - 1]["data_fatal"] != vista:
        raise Conflito("As datas mudaram desde que esta tela abriu.", "Atualize e escolha de novo.")
    return {**contagem.da_opcao(opcoes[n - 1]), **campos}


def _validar(
    con: sqlite3.Connection,
    ator: Ator,
    pub_id: str,
    lida: dict[str, Any],
    campos: dict[str, Any],
    *,
    data_informada: bool,
) -> dict[str, Any]:
    """Pela IA, entra já na agenda, marcado com o que falta confirmar (R-461). Na tela, assina quem
    clicou: do monte “É com você”, com a data que a máquina contou, nasce conferido; o resto espera
    outra pessoa (R-03, R-455)."""
    if ator.via in VIAS_DA_IA:
        falta = lida["porque"][:300] or esteira.CLARA
        medidas.contar(con, f"{medidas.CADASTRADO}: {medidas.motivo(falta)}")
        if data_informada:
            falta += ". Data fatal informada no cadastro. Confira no processo"
        if not lida["opcoes"] and not campos.get("dias") and not data_informada:
            falta += f". Contei {esteira.SEM_DIAS} dias, o que a lei dá quando ninguém fixa"
        elif len(lida["opcoes"]) > 1:
            datas = [f"{contagem.dizer(x['data_fatal'])}, {x['leitura']}" for x in lida["opcoes"]]
            falta += f". Datas possíveis: {'; '.join(datas[:4])}"
        return {"a_validar": falta}
    por_ela = {"validado_por": ator.pessoa_id}
    if lida["monte"] != esteira.COM_VOCE:
        return por_ela
    do_prazo = {k: v for k, v in campos.items() if k != "detalhes"}
    feito, _ = contagem.preencher_prazo(con, {**do_prazo, "publicacao": pub_id})
    if feito.get("data_fatal") != lida["opcoes"][0]["data_fatal"]:
        return por_ela
    return {**por_ela, "situacao": "conferido"}


# ---------------------------------------------------------------- validar em bloco (R-455)

EM_BLOCO = {"prazo": (esteira.COM_VOCE,), "ciencia": (esteira.CIENCIA,)}


def validar(
    banco: Path,
    ator: Ator,
    ids: list[str],
    destino: str,
    motivo: str = "",
    vistas: dict[str, str] | None = None,
    simular: bool = False,
    quem: dict[str, str] | None = None,
    versoes: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Várias de uma vez. A IA põe na agenda também as que têm dúvida, pela data mais próxima;
    na tela, o clique já valida, e por isso só as claras. Cada uma é conferida de novo na hora: a
    que mudou fica para trás, e a resposta diz qual e por quê. `vistas`: a data que a tela mostrou
    de cada uma. `quem`: o advogado escolhido na tela, só para aquele prazo."""
    ids = list(dict.fromkeys(ids))
    if destino not in EM_BLOCO:
        raise Invalido("Em bloco, só prazo ou ciencia.", "O resto é uma a uma.", regra="R-455")
    if not ids or len(ids) > esteira.MAX_POR_OK:
        raise Invalido(
            f"São de 1 a {esteira.MAX_POR_OK} por vez.",
            "Mande estas primeiro; depois, as seguintes.",
            regra="R-455",
        )
    exigir_decisao(ator)
    pela_ia = destino == "prazo" and ator.via in VIAS_DA_IA
    montes = tuple(esteira.NOME) if pela_ia else EM_BLOCO[destino]
    if ator.sozinha:
        raise SemPermissao(
            "Validar é de uma pessoa.", "Dê a sua opinião, uma a uma, em `triar`.", regra="R-454"
        )
    feitas: list[dict[str, Any]] = []
    ficaram: list[dict[str, Any]] = []
    with db.transacao(banco) as con:
        con.execute("SAVEPOINT ensaio")
        for i in ids:
            con.execute("SAVEPOINT uma")
            try:
                porque = motivo or ("Só andamento, na esteira" if destino == "ciencia" else "")
                para = {"responsavel": (quem or {}).get(i)} if destino == "prazo" else {}
                if versoes is not None and i not in versoes:
                    raise Invalido("Falta a versão lida. Atualize a fila.")
                r = triar_em(
                    con, ator, i, destino, para, porque, montes, versao=(versoes or {}).get(i)
                )
                vista = (vistas or {}).get(i)
                if vista and r.get("data_fatal") != vista:
                    raise Conflito(f"A data mudou: agora é {contagem.dizer(r['data_fatal'])}.")
                feitas.append(r)
            except ErroPrumo as erro:
                con.execute("ROLLBACK TO uma")
                ficaram.append({"id": i, "porque": erro.mensagem})
            con.execute("RELEASE uma")
        for r in feitas:
            x = _campos_de(con, r["id"])
            r["responsavel"] = pessoas.nomes(con).get(x.get("responsavel") or x.get("dono"), "")
            if r.get("quando"):
                r["dito"] = _dia_e_hora(r["quando"])
            duvida = x.get("a_validar") or ""
            r["duvida"] = "" if duvida == esteira.CLARA else duvida
        if simular:
            con.execute("ROLLBACK TO ensaio")
            for r in feitas:
                etapas_triagem.simular(r)
                r["id"] = r.get("origem", r["id"])
        con.execute("RELEASE ensaio")
    n = len(feitas)
    dita = _entrou(feitas) if destino == "prazo" else f"{n} com ciência registrada"
    if pela_ia:
        dita += ", a validar em `conferir`; `decidir` desfazer tira."
    else:
        dita += f", validação de {ator.nome}."
    if ficaram:
        dita += f" {len(ficaram)} não: {'; '.join(x['porque'].rstrip('.') for x in ficaram[:3])}."
    if simular:
        dita = f"{ENSAIO} {dita}"
    return {"feitas": feitas, "ficaram": ficaram, "destino": destino, "mensagem": dita}


def _entrou(feitas: list[dict[str, Any]]) -> str:
    """O que entrou, para a IA contar à pessoa sem somar linhas."""
    prazos = sum("data_fatal" in r for r in feitas)
    marcados = sum("quando" in r or "tambem" in r for r in feitas)
    novos = sum("cadastrei" in r for r in feitas)
    vistas = len(feitas) - prazos - sum("quando" in r for r in feitas)
    partes = [f"{prazos} {'prazo' if prazos == 1 else 'prazos'}"] if prazos or not marcados else []
    if marcados:
        partes.append(f"{marcados} {'compromisso' if marcados == 1 else 'compromissos'}")
    dita = f"{' e '.join(partes)} na agenda"
    if vistas > 0:
        dita += f", {vistas} que já estava{'m' * (vistas > 1)} lá"
    if novos:
        dita += f", {novos} {'processo cadastrado' if novos == 1 else 'processos cadastrados'}"
    return dita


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


FEITO = {
    "ciencia": "Registrado: só ciência, sem providência.",
    "guardar": "Guardado na ficha.",
    "descartar": "Descartado, com o motivo guardado.",
}


def _estado(
    tipo: str, destino: str, atuais: dict[str, Any], motivo: str, onde: dict[str, Any]
) -> dict[str, str]:
    ja = atuais[ESTADO[tipo]]
    if destino in ("ciencia", "descartar"):
        if ja in ("virou_prazo", "virou_tarefa_ou_compromisso", "virou_trabalho"):
            raise Conflito("Isto já virou trabalho.", "Encerre o prazo, com a justificativa.")
        if not motivo:
            raise Invalido(
                "Falta o motivo.", "Pergunte à pessoa e envie em `motivo`.", regra="R-10"
            )
    if tipo == "publicacao":
        if destino == "guardar":
            raise Invalido(
                "Publicação não se guarda sem leitura.",
                "Use prazo, compromisso, ciencia ou descartar.",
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
    if destino == "guardar" and not (onde.keys() & {"caso", "cliente"}):
        raise Invalido("Guardar onde?", "Informe `caso` ou `cliente` em `campos`.")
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
    validado: dict[str, Any],
) -> dict[str, Any]:
    liga = "publicacao" if destino == "prazo" and veio_de == "publicacao" else "origem"
    corpo = str(campos.pop("detalhes", ""))
    return caderno.registrar_em(
        con,
        ator,
        destino,
        {**campos, liga: nota_id},
        corpo_md=corpo,
        servico=False,
        validado=validado,
    )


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
    endereco = pessoas.remetente(atuais.get("remetente"))
    dono = onde.get("cliente")
    if not endereco or not dono:
        return []
    c = _campos_de(con, dono)
    if endereco in pessoas.emails(c.get("email")):
        return []
    return [
        f"Se {endereco} é mesmo de {_titulo(con, dono)}, inclua no cadastro (`email`): o "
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
    if linha["tipo"] == "publicacao":
        for k, nome in (
            ("cliente", "Cliente"),
            ("processo", "Processo"),
            ("responsavel", "Responsável"),
            ("dias", "Dias"),
            ("data_fatal", "Data sugerida"),
        ):
            if campos.get(k):
                partes.insert(1, f"{nome} · {str(campos[k])[:80]}")
    novo: dict[str, Any] = {"sugestao": ". ".join(p for p in partes if p)[:500]}
    if linha["tipo"] == "publicacao":
        dias = campos.get("dias")
        dito = {"destino": destino, "o_que": o_que and str(o_que)[:200], "motivo": motivo[:300]}
        if isinstance(dias, int) and not isinstance(dias, bool) and 0 < dias <= 365:
            dito["dias"] = dias
        novo["sugestoes"] = esteira.sugerir(json.loads(linha["campos_json"]), ator.pessoa_id, dito)
    if linha["tipo"] == "chegada" and campos.get("caso"):
        novo["caso_sugerido"] = nota_visivel(con, ator, campos["caso"])["id"]
    caderno.aplicar_mudanca(
        con,
        ator,
        linha,
        novo,
        liberar=("sugestao", "sugestoes"),
        acao="sugeriu",
        conferir_papel=False,
    )
    return {"id": linha["id"], "mensagem": "Sugestão guardada. Uma pessoa decide."}


ROTULO = {
    "prazo": "Prazo",
    "caso": "Abrir o caso",
    "tarefa": "Prazo interno",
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
        "SELECT n.id, n.versao, n.tipo, n.titulo, n.dono_id, n.caso_id, n.campos_json, "
        "n.criada_em, "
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
    designados = plantao.ativos(con)
    regras, perguntas = triagem.ativas(con), pendencias.por_item(con, ator)
    nomes = pessoas.nomes(con)
    classificar = esteira.classificador(con, regras, nomes)
    itens = []
    distribuicoes = {}
    for x in linhas:
        c, do_caso = json.loads(x["campos_json"]), json.loads(x["caso_json"] or "{}")
        dia = date.fromisoformat(local(x["criada_em"])[:10])
        atrasada = esteira.atrasada(dia)
        if x["tipo"] == "publicacao":
            controlador = do_caso.get("controlador")
            donos = {controlador} if controlador else set(controladoria)
            donos = {d for d in donos if avisos.enxerga(con, d, x["id"])}
            responsavel = {do_caso.get("responsavel")} - {None}
            donos = donos or responsavel or socios
            if not controlador and ator.pessoa_id in designados:
                donos.add(ator.pessoa_id)
            if atrasada:
                donos |= responsavel | socios
        else:
            donos = {x["dono_id"]} | {
                i for i, papel in papel_de.items() if papel in ("controladoria", "secretaria")
            }
        sugerido = c.get("caso_sugerido")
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
        lida = {"monte": "", "porque": "", "opcoes": [], "o_que": "", "quem": None, "provavel": ""}
        if leitura:
            lida = classificar(c, x["caso_id"], do_caso, leitura, x["id"] in perguntas)
            regras_plantao.aplicar(con, ator, c, do_caso, lida, distribuicoes)
        ditas = c.get("sugestoes") or []
        itens.append(
            {
                **lida,
                "id": x["id"],
                "versao": x["versao"],
                "tipo": x["tipo"],
                "titulo": x["titulo"],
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
                "processo_novo": c.get("processo_novo"),
                "caso_sugerido": sugerido,
                "caso_sugerido_titulo": _titulo(con, sugerido),
                "distribuicao": lida.get("distribuicao", {}),
                "responsavel": None
                if lida.get("distribuicao", {}).get("duvida")
                else lida.get("distribuicao", {}).get("quem") or do_caso.get("responsavel"),
                "responsavel_nome": ""
                if lida.get("distribuicao", {}).get("duvida")
                else nomes.get(lida["quem"] or do_caso.get("responsavel"), ""),
                # cada IA da triagem cuida do que ela ainda não olhou: duas valem mais que uma
                "meu": (
                    not any(s["por"] == ator.pessoa_id for s in ditas)
                    if leitura
                    else not c.get("sugestao")
                )
                if ator.papel == "agente"
                else ator.pessoa_id in donos,
                "igual_a_de": None,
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


DIAS_A_VISTA = 7
VE_A_CONTA = ("controladoria", "socio")


def conta(con: sqlite3.Connection, ator: Ator) -> dict[str, Any]:
    if ator.papel not in VE_A_CONTA:
        return {"conta": [], "repetidas": []}
    desde = (hoje() - timedelta(days=DIAS_A_VISTA)).isoformat()
    dias = esteira.conta(con, desde)
    return {
        "conta": [{**x, "dita": esteira.dizer_conta(x)} for x in dias],
        "repetidas": esteira.repetidas(con, ator, desde),
    }


def fila_compacta(banco: Path, ator: Ator, inicio: int = 0) -> dict[str, Any]:
    """Projeção da esteira sem o teor, cadastros vinculados ou o histórico do escritório."""
    with db.leitura(banco) as con:
        itens = [
            x
            for x in pendentes(con, ator)
            if x["tipo"] == "publicacao" and (ator.papel != "agente" or x["meu"])
        ]
        itens.sort(key=lambda x: (*esteira.na_ordem(x), x["data"], x["id"]))
        fim = inicio + esteira.MAX_POR_OK
        campos = (
            "id",
            "versao",
            "data",
            "monte",
            "porque",
            "provavel",
            "atraso",
            "meu",
            "sugestao",
            "possivel_igual",
            "distribuicao",
        )
        return {
            "total": len(itens),
            "proximo": fim if fim < len(itens) else None,
            "somente_proposta": ator.sozinha,
            "itens": [{k: x[k] for k in campos} for x in itens[inicio:fim]],
        }


def ver_esteira(banco: Path, ator: Ator) -> dict[str, Any]:
    """Os três montes, com as datas, e a conta dos últimos dias."""
    with db.leitura(banco) as con:
        itens = pendentes(con, ator)
        if ator.papel == "agente":  # a que ela já olhou não volta para ela
            itens = [x for x in itens if x["meu"]]
        return {
            "montes": esteira.por_monte(itens),
            "outros": sum(x["tipo"] != "publicacao" for x in itens),
            "alarme": esteira.alarme(itens, esteira.a_validar(con, ator)),
            "a_validar": esteira.a_validar(con, ator),
            "alertas": esteira.alertas(con) if ator.papel in VE_A_CONTA else [],
            "sozinha": ator.sozinha,
            **conta(con, ator),
        }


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
        da_conta = conta(con, ator)
        alarme = esteira.alarme(itens, esteira.a_validar(con, ator))
    return {
        "itens": itens,
        "montes": esteira.por_monte(itens),
        "outros": [x for x in itens if x["tipo"] != "publicacao"],
        "por_ok": esteira.MAX_POR_OK,
        "alarme": alarme,
        **da_conta,
        "casos": [dict(x) for x in casos],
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
