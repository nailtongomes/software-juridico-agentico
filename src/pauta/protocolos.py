"""Porta `executor_tribunal/v1`: um sistema de fora protocola e o comprovante volta (R-141 a 144).

O Pauta não conhece o tribunal nem o nome do executor (R-90). Ele guarda o pedido, entrega os
arquivos a quem tem o token da porta e só encerra o prazo com o comprovante do processo certo.

Protocolar duas vezes é tão caro quanto não protocolar: há um pedido vivo por trabalho, nada é
refeito sozinho e, na dúvida, uma pessoa confere no site do tribunal.
"""

import hashlib
import json
import re
import secrets
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from pauta import avisos, caderno, contagem, convites, db, documentos, leitura, pessoas, trabalho
from pauta.acesso import Ator, clausula_visivel
from pauta.erros import Conflito, ErroPauta, Invalido, NaoAutenticado, NaoEncontrado, SemPermissao
from pauta.ids import novo_id
from pauta.relogio import agora, hoje

PORTA = "executor_tribunal/v1"
VIVOS = ("aguardando", "em_andamento", "conferir")
PAPEIS = ("socio", "advogado")
SEM_NOTICIA = timedelta(hours=1)
FRASES = {
    "aguardando": "Na fila para protocolar. Ainda não saiu.",
    "em_andamento": "Sendo protocolado agora.",
    "conferir": "Não dá para saber se saiu. Confira no site do tribunal antes de qualquer coisa.",
    "protocolado": "Protocolado.",
    "falhou": "Não foi protocolado.",
    "cancelado": "Cancelado. Nada foi enviado ao tribunal.",
}


# ---------------------------------------------------------------- ligar e desligar (R-91)


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def ligar(banco: Path, ator: Ator, nome: str) -> dict[str, Any]:
    """O sócio liga um executor. O token aparece uma vez e só vale para esta porta."""
    convites.exigir_socio(ator)
    nome = " ".join((nome or "").split())[:60]
    if not nome:
        raise Invalido("Falta o nome do sistema.")
    token = "porta_" + secrets.token_urlsafe(32)
    with db.transacao(banco) as con:
        if ligada(con):
            raise Conflito("Já há um executor ligado.", "Desligue-o antes de ligar outro.")
        con.execute(
            "INSERT INTO extensao (id, nome, porta, hash, ligada_por, ligada_em) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (novo_id("ext"), nome, PORTA, _sha(token), ator.pessoa_id, agora()),
        )
        caderno.evento(con, ator, "ligou uma extensão", None, None, {"nome": nome, "porta": PORTA})
    return {"nome": nome, "token": token}


def desligar(banco: Path, ator: Ator) -> dict[str, Any]:
    """Para na hora. O que estava na fila é cancelado; o que já saiu vira conferência."""
    convites.exigir_socio(ator)
    with db.transacao(banco) as con:
        x = ligada(con)
        if not x:
            raise NaoEncontrado("Nenhum executor ligado.")
        con.execute("UPDATE extensao SET desligada_em = ? WHERE id = ?", (agora(), x["id"]))
        for p in con.execute(
            "SELECT * FROM protocolo WHERE situacao IN ('aguardando', 'em_andamento')"
        ).fetchall():
            fila = p["situacao"] == "aguardando"
            _mudar(con, p, "cancelado" if fila else "conferir", f"{x['nome']} foi desligado.")
        caderno.evento(con, ator, "desligou uma extensão", None, None, {"nome": x["nome"]})
    return {"mensagem": f"{x['nome']} desligado. O que ele já fez continua guardado."}


def ligada(con: sqlite3.Connection) -> sqlite3.Row | None:
    return con.execute(
        "SELECT * FROM extensao WHERE porta = ? AND desligada_em IS NULL", (PORTA,)
    ).fetchone()


def autenticar(banco: Path, token: str | None) -> dict[str, Any]:
    with db.transacao(banco) as con:
        x = ligada(con)
        if not x or not token or not secrets.compare_digest(x["hash"], _sha(token)):
            raise NaoAutenticado("Token da porta inválido ou desligado.", "Peça a um sócio.")
        con.execute("UPDATE extensao SET vista_em = ? WHERE id = ?", (agora(), x["id"]))
        return dict(x)


# ---------------------------------------------------------------- a pessoa manda protocolar


def pedir(
    banco: Path,
    ator: Ator,
    guarda: documentos.Guarda,
    trabalho_id: str,
    anexos: list[str] | None = None,
    confirmar: bool = False,
) -> dict[str, Any]:
    """Sem `confirmar`, mostra o que iria ao tribunal. Protocolar não tem desfazer."""
    if ator.papel not in PAPEIS or ator.escopo != "total":
        raise SemPermissao("Quem manda protocolar é um advogado ou um sócio.", regra="R-141")
    with db.transacao(banco) as con:
        x = ligada(con)
        if not x:
            raise Invalido(
                "Nenhum sistema de protocolo está ligado.",
                "Protocole no site do tribunal e envie o comprovante.",
            )
        linha, campos = trabalho.abrir_trabalho(con, ator, trabalho_id)
        do_caso = trabalho.campos_do_caso(con, linha)
        executor = campos.get(trabalho.EXECUTOR[linha["tipo"]])
        if ator.papel != "socio" and ator.pessoa_id not in (executor, do_caso.get("responsavel")):
            raise SemPermissao(
                "Quem manda protocolar é o responsável pelo trabalho ou pelo caso, ou um sócio.",
                regra="R-141",
            )
        oab = con.execute("SELECT oab FROM pessoa WHERE id = ?", (ator.pessoa_id,)).fetchone()
        if not oab["oab"]:
            raise Invalido("Falta a sua OAB no cadastro.", "Um sócio inclui na equipe.")
        trabalho.exigir_aberto(linha, campos)
        if vivo := _do_trabalho(con, trabalho_id, VIVOS):
            raise Conflito(f"Já há um pedido. {FRASES[vivo['situacao']]}", regra="R-142")
        processo = _processo(con, ator, campos)
        peca = _peca_pronta(con, ator, trabalho_id)
        docs = [_pdf(con, ator, guarda, d, linha) for d in (peca, *(anexos or []))]
        if len({d["id"] for d in docs}) < len(docs):
            raise Invalido("O mesmo arquivo aparece duas vezes.")
        alertas = _alertas_do_pedido(linha, campos)
        if _do_trabalho(con, trabalho_id, ("protocolado",)):
            alertas.insert(0, "Este trabalho já foi protocolado uma vez. Confira antes de repetir.")
        r = {
            "processo": processo["numero"],
            "orgao": processo.get("orgao"),
            "arquivos": [d["arquivo"] for d in docs],
            "assina": f"{ator.nome} (OAB {oab['oab']})",
            "por": x["nome"],
            "confirmado": confirmar,
            "alertas": alertas,
        }
        if not confirmar:
            return r
        pedido_id = novo_id("ptc")
        con.execute(
            "INSERT INTO protocolo (id, trabalho_id, processo_id, arquivos, pedido_por, situacao, "
            "extensao_id, criado_em, mudou_em) VALUES (?, ?, ?, ?, ?, 'aguardando', ?, ?, ?)",
            (
                pedido_id,
                trabalho_id,
                campos["processo"],
                json.dumps([d["id"] for d in docs]),
                ator.pessoa_id,
                x["id"],
                agora(),
                agora(),
            ),
        )
        caderno.evento(
            con, ator, "mandou protocolar", trabalho_id, None, {"arquivos": r["arquivos"]}
        )
    return {
        **r,
        "id": pedido_id,
        "mensagem": "Está na fila. O prazo continua aberto até o comprovante chegar.",
    }


def _processo(con: sqlite3.Connection, ator: Ator, campos: dict[str, Any]) -> dict[str, Any]:
    if not campos.get("processo"):
        raise Invalido("Este trabalho não tem processo.", "Protocole à mão e envie o comprovante.")
    p = json.loads(caderno.nota_visivel(con, ator, campos["processo"])["campos_json"])
    if len(re.sub(r"\D", "", p["numero"])) != 20:
        raise Invalido("Só protocolo em processo com número do CNJ.", "Protocole à mão.")
    return p


def _peca_pronta(con: sqlite3.Connection, ator: Ator, trabalho_id: str) -> str:
    """A última versão, aprovada; ou a de quem responde, se não havia quem conferisse (R-04)."""
    entregas = trabalho.entregas_de(con, ator, trabalho_id, "entrega")
    if not entregas:
        raise Invalido("Ainda não há peça neste trabalho.", "Entregue o PDF final primeiro.")
    c = entregas[0]["campos"]
    if c["situacao"] == "recusado" or (c["situacao"] == "recebido" and c.get("revisor")):
        raise Invalido("A última versão ainda não foi aprovada.", regra="R-141")
    return entregas[0]["id"]


def _pdf(
    con: sqlite3.Connection, ator: Ator, guarda: documentos.Guarda, doc_id: str, linha: sqlite3.Row
) -> dict[str, Any]:
    doc = caderno.nota_visivel(con, ator, doc_id)
    c = json.loads(doc["campos_json"])
    if doc["tipo"] != "documento" or doc["caso_id"] != linha["caso_id"] or not doc["caso_id"]:
        raise Invalido(f"{doc['titulo']} não é um arquivo deste caso.")
    if c["situacao"] == "recusado":
        raise Invalido(f"{c['arquivo']} foi recusado.")
    if not c.get("guardado_em"):
        raise Invalido(f"{c['arquivo']} não está no Pauta.", "Envie o arquivo em PDF.")
    with guarda.abrir(c["guardado_em"]).open("rb") as f:
        if f.read(5) != b"%PDF-":
            raise Invalido(
                f"{c['arquivo']} não é PDF.",
                "Salve a versão final em PDF e entregue: o tribunal recebe o que a pessoa viu.",
                regra="R-141",
            )
    return {"id": doc_id, "arquivo": c["arquivo"]}


def _alertas_do_pedido(linha: sqlite3.Row, campos: dict[str, Any]) -> list[str]:
    if linha["tipo"] != "prazo":
        return []
    r = []
    if campos["situacao"] == "cadastrado":
        r.append("Ninguém conferiu a data deste prazo ainda.")
    if campos["data_fatal"] < hoje().isoformat():
        r.append("A data fatal já passou.")
    elif campos["data_fatal"] == hoje().isoformat():
        r.append("Vence hoje. Acompanhe: se não sair logo, protocole à mão.")
    return r


def resolver(banco: Path, ator: Ator, trabalho_id: str) -> dict[str, Any]:
    """Cancela o que está na fila, ou registra que a pessoa conferiu e o protocolo não saiu."""
    with db.transacao(banco) as con:
        linha, campos = trabalho.abrir_trabalho(con, ator, trabalho_id)
        p = _do_trabalho(con, trabalho_id, VIVOS)
        if not p:
            raise NaoEncontrado("Não há protocolo em andamento neste trabalho.")
        caso = trabalho.campos_do_caso(con, linha)
        meus = (p["pedido_por"], campos.get(trabalho.EXECUTOR[linha["tipo"]]), caso["responsavel"])
        pode = ator.papel in ("socio", "controladoria") or ator.pessoa_id in meus
        if ator.papel == "agente" or ator.escopo != "total" or not pode:
            raise SemPermissao("Quem resolve é quem pediu, a controladoria ou um sócio.")
        if p["situacao"] == "em_andamento":
            raise Conflito(
                "O protocolo já começou e não dá para parar.",
                "Espere a resposta. Se demorar, confira no site do tribunal.",
                regra="R-142",
            )
        fila = p["situacao"] == "aguardando"
        nova = "cancelado" if fila else "falhou"
        _mudar(con, p, nova, None if fila else f"{ator.nome} conferiu no tribunal: não saiu.")
        caderno.evento(con, ator, "resolveu o protocolo", trabalho_id, None, {"situacao": nova})
    return {
        "situacao": nova,
        "mensagem": "Cancelado. Nada foi enviado."
        if fila
        else "Registrado que não saiu. Você pode mandar de novo ou protocolar à mão.",
    }


# ---------------------------------------------------------------- o executor trabalha


def reservar(banco: Path, ext: dict[str, Any]) -> dict[str, Any] | None:
    """O próximo da fila, pelo prazo mais curto. A peça trocada no meio do caminho não sai."""
    with db.transacao(banco) as con:
        for p in con.execute(
            "SELECT p.* FROM protocolo p JOIN nota n ON n.id = p.trabalho_id "
            "WHERE p.situacao = 'aguardando' ORDER BY "
            "coalesce(json_extract(n.campos_json, '$.data_fatal'), '9999'), p.criado_em"
        ).fetchall():
            if motivo := _nao_vale_mais(con, p):
                _mudar(con, p, "cancelado", motivo)
                _avisar(con, p, "protocolo_falhou")
                continue
            _mudar(con, p, "em_andamento", None)
            return _para_o_executor(con, p)
    return None


def _nao_vale_mais(con: sqlite3.Connection, p: sqlite3.Row) -> str | None:
    quem = avisos.como_ator(con, p["pedido_por"])
    if not quem or not avisos.enxerga(con, quem.pessoa_id, p["trabalho_id"]):
        return "Quem pediu não tem mais acesso a este trabalho."
    linha, campos = trabalho.abrir_trabalho(con, quem, p["trabalho_id"])
    if campos["situacao"] in trabalho.ENCERRADO[linha["tipo"]]:
        return "O trabalho já foi encerrado."
    try:
        if _peca_pronta(con, quem, p["trabalho_id"]) != json.loads(p["arquivos"])[0]:
            return "Há uma versão mais nova da peça. Mande de novo."
    except ErroPauta as erro:
        return erro.mensagem
    return None


def em_andamento(banco: Path, ext: dict[str, Any]) -> list[dict[str, Any]]:
    """O que o executor reservou e não terminou: se ele cair, sabe o que conferir ao voltar."""
    with db.leitura(banco) as con:
        return [
            _para_o_executor(con, p)
            for p in con.execute(
                "SELECT * FROM protocolo WHERE situacao = 'em_andamento' AND extensao_id = ? "
                "ORDER BY criado_em",
                (ext["id"],),
            )
        ]


def _para_o_executor(con: sqlite3.Connection, p: sqlite3.Row) -> dict[str, Any]:
    def campos(nota_id: str) -> dict[str, Any]:
        x = con.execute("SELECT campos_json FROM nota WHERE id = ?", (nota_id,)).fetchone()
        return json.loads(x["campos_json"])

    processo, do_trabalho = campos(p["processo_id"]), campos(p["trabalho_id"])
    quem = con.execute("SELECT nome, oab FROM pessoa WHERE id = ?", (p["pedido_por"],)).fetchone()
    arquivos = []
    for i, d in enumerate(json.loads(p["arquivos"])):
        c = campos(d)
        arquivos.append(
            {
                "id": d,
                "nome": c["arquivo"],
                "sha256": c["sha256"],
                "tamanho": c["tamanho"],
                "papel": "anexo" if i else "peca",
            }
        )
    return {
        "id": p["id"],
        "processo": {k: processo.get(k) for k in ("numero", "orgao", "sistema")},
        "descricao": do_trabalho.get("descricao") or do_trabalho.get("o_que"),
        "data_fatal": do_trabalho.get("data_fatal"),
        "assina": dict(quem),
        "arquivos": arquivos,
        "pedido_em": p["criado_em"],
    }


def _reservado(con: sqlite3.Connection, ext: dict[str, Any], pedido_id: str) -> sqlite3.Row:
    p = con.execute(
        "SELECT * FROM protocolo WHERE id = ? AND extensao_id = ?", (pedido_id, ext["id"])
    ).fetchone()
    if not p:
        raise NaoEncontrado(f"Não há pedido {pedido_id}.")
    return p


def arquivo(
    banco: Path, ext: dict[str, Any], guarda: documentos.Guarda, pedido_id: str, doc_id: str
) -> tuple[Path, str]:
    with db.transacao(banco) as con:
        p = _reservado(con, ext, pedido_id)
        if p["situacao"] != "em_andamento" or doc_id not in json.loads(p["arquivos"]):
            raise NaoEncontrado("Este arquivo não faz parte de um pedido em andamento.")
        x = con.execute("SELECT campos_json FROM nota WHERE id = ?", (doc_id,)).fetchone()
        c = json.loads(x["campos_json"])
        quem = avisos.como_ator(con, p["pedido_por"])
        if not quem:
            raise NaoEncontrado("Quem mandou protocolar não está mais no escritório.")
        caderno.evento(con, _via(quem), "enviou ao executor", doc_id, None, {"por": ext["nome"]})
    return guarda.abrir(c["guardado_em"]), c["arquivo"]


def andamento(banco: Path, ext: dict[str, Any], pedido_id: str, texto: str) -> dict[str, Any]:
    with db.transacao(banco) as con:
        p = _reservado(con, ext, pedido_id)
        if p["situacao"] != "em_andamento":
            raise Conflito(f"Este pedido está {p['situacao']}.")
        _mudar(con, p, "em_andamento", texto.strip()[:300] or None)
    return {"situacao": "em_andamento"}


def falhou(
    banco: Path, ext: dict[str, Any], pedido_id: str, motivo: str, nao_saiu: bool
) -> dict[str, Any]:
    """`nao_saiu`: o executor tem certeza. Sem certeza, uma pessoa confere no tribunal."""
    nova = "falhou" if nao_saiu else "conferir"
    with db.transacao(banco) as con:
        p = _reservado(con, ext, pedido_id)
        if p["situacao"] == nova:
            return {"situacao": nova}
        if p["situacao"] != "em_andamento":
            raise Conflito(f"Este pedido está {p['situacao']}.")
        _mudar(con, p, nova, motivo.strip()[:300] or None)
        _avisar(con, p, "protocolo_falhou" if nao_saiu else "protocolo_conferir")
    return {"situacao": nova}


def comprovar(
    banco: Path,
    ext: dict[str, Any],
    guarda: documentos.Guarda,
    pedido_id: str,
    recebido: documentos.Arquivo,
    protocolado_em: str,
    numero: str = "",
) -> dict[str, Any]:
    """Encerra o trabalho, se o comprovante é mesmo deste processo. Repetir não duplica."""
    digito = hashlib.file_digest(recebido.conteudo, "sha256").hexdigest()
    recebido.conteudo.seek(0)
    with db.leitura(banco) as con:
        p = _reservado(con, ext, pedido_id)
        ja_veio = con.execute(
            "SELECT 1 FROM nota WHERE tipo = 'documento' AND json_extract(campos_json, "
            "'$.trabalho') = ? AND json_extract(campos_json, '$.sha256') = ?",
            (p["trabalho_id"], digito),
        ).fetchone()
        if ja_veio and p["situacao"] != "em_andamento":
            return {"situacao": p["situacao"]}
        quem = avisos.como_ator(con, p["pedido_por"])
        aberto = p["situacao"] in ("em_andamento", "conferir")
        cnj = _so_numeros(con, p["processo_id"])
    texto_numero = f" nº {numero.strip()[:80]}" if numero.strip() else ""
    if not aberto:
        # outro comprovante para o que já terminou: pode ter saído duas vezes
        return _para_conferir(
            banco, ext, p, guarda, recebido,
            f"Chegou outro comprovante{texto_numero}. Confira se não foi protocolado duas vezes.",
        )  # fmt: skip
    motivo = _nao_comprova(recebido, cnj)
    if not quem:
        motivo = "Quem mandou protocolar não está mais no escritório."
    if motivo:
        return _para_conferir(banco, ext, p, guarda, recebido, motivo)
    try:
        r = trabalho.entregar(
            banco,
            _via(quem),
            guarda,
            p["trabalho_id"],
            comprovante=True,
            arquivo=recebido,
            recado=f"Protocolo{texto_numero}, por {ext['nome']}",
            protocolado_em=protocolado_em,
        )
    except ErroPauta as erro:
        recebido.conteudo.seek(0)
        return _para_conferir(banco, ext, p, guarda, recebido, erro.mensagem)
    with db.transacao(banco) as con:
        con.execute(
            "UPDATE protocolo SET andamento = ? WHERE id = ?",
            (f"Protocolo{texto_numero}." if texto_numero else None, pedido_id),
        )
        _avisar(con, p, "protocolado")
    return {"situacao": "protocolado", **({"alertas": r["alertas"]} if r.get("alertas") else {})}


def _so_numeros(con: sqlite3.Connection, processo_id: str) -> str:
    x = con.execute("SELECT campos_json FROM nota WHERE id = ?", (processo_id,)).fetchone()
    return re.sub(r"\D", "", json.loads(x["campos_json"])["numero"])


def _nao_comprova(recebido: documentos.Arquivo, cnj: str) -> str | None:
    """Ninguém está olhando: sem o número do processo no texto, o prazo não se encerra (R-143)."""
    texto = leitura.texto_de(recebido.nome, recebido.conteudo)
    recebido.conteudo.seek(0)
    if not texto:
        return "O comprovante chegou, mas não consegui ler. Abra, confira e envie."
    if cnj not in {re.sub(r"\D", "", x) for x in contagem.CNJ.findall(texto)} | set(
        re.findall(r"\d{20}", texto)
    ):
        return "O comprovante que chegou não traz o número deste processo."
    return None


def _para_conferir(
    banco: Path,
    ext: dict[str, Any],
    p: sqlite3.Row,
    guarda: documentos.Guarda,
    recebido: documentos.Arquivo,
    motivo: str,
) -> dict[str, Any]:
    """Guarda o arquivo junto do trabalho, sem encerrar nada, e chama uma pessoa."""
    with db.transacao(banco) as con:
        linha = con.execute("SELECT * FROM nota WHERE id = ?", (p["trabalho_id"],)).fetchone()
        pasta = trabalho.campos_do_caso(con, linha).get("cliente") or ""
        g = documentos.guardar_todos(guarda, pasta, [recebido])[0]
        dono = avisos.como_ator(con, p["pedido_por"])
        if not dono or not avisos.enxerga(con, dono.pessoa_id, linha["id"]):
            dono = avisos.como_ator(con, linha["dono_id"])
        caderno.registrar_em(
            con,
            _via(dono),
            "documento",
            {
                "arquivo": g.nome,
                "guardado_em": g.onde,
                "tamanho": g.tamanho,
                "sha256": g.sha256,
                "trabalho": p["trabalho_id"],
                "caso": linha["caso_id"],
                "mensagem": f"Veio de {ext['nome']}. {motivo}",
            },
            visibilidade=linha["visibilidade"],
            origem=f"extensão {ext['nome']}",
        )
        # se já há outro pedido vivo, este não pode voltar à vida: só avisa
        vivo = _do_trabalho(con, p["trabalho_id"], VIVOS)
        nova = p["situacao"] if vivo and vivo["id"] != p["id"] else "conferir"
        _mudar(con, p, nova, motivo)
        _avisar(con, p, "protocolo_conferir")
    return {"situacao": nova, "motivo": motivo}


def ao_comprovar(con: sqlite3.Connection, ator: Ator, trabalho_id: str) -> list[str]:
    """Chamado quando o trabalho se encerra com comprovante, venha de quem vier."""
    p = _do_trabalho(con, trabalho_id, VIVOS)
    if not p:
        return []
    if ator.via == "extensao" or p["situacao"] == "conferir":
        _mudar(con, p, "protocolado", None)
    elif p["situacao"] == "aguardando":
        _mudar(con, p, "cancelado", f"{ator.nome} enviou o comprovante.")
    else:
        return ["O protocolo automático ainda está em andamento: confira se não saiu duas vezes."]
    return []


# ---------------------------------------------------------------- comum


def _via(quem: Ator) -> Ator:
    return Ator(quem.pessoa_id, quem.nome, quem.papel, "total", "extensao")


def _do_trabalho(
    con: sqlite3.Connection, trabalho_id: str, situacoes: tuple[str, ...] | None = None
) -> sqlite3.Row | None:
    onde = f"AND situacao IN ({', '.join(repr(s) for s in situacoes)})" if situacoes else ""
    return con.execute(
        f"SELECT * FROM protocolo WHERE trabalho_id = ? {onde} ORDER BY rowid DESC LIMIT 1",
        (trabalho_id,),
    ).fetchone()


def _mudar(con: sqlite3.Connection, p: sqlite3.Row, situacao: str, texto: str | None) -> None:
    con.execute(
        "UPDATE protocolo SET situacao = ?, andamento = ?, mudou_em = ? WHERE id = ?",
        (situacao, texto, agora(), p["id"]),
    )


def _avisar(con: sqlite3.Connection, p: sqlite3.Row, motivo: str) -> None:
    """Quem pediu e quem controla os prazos do caso: falha não pode depender de um só."""
    linha = con.execute("SELECT * FROM nota WHERE id = ?", (p["trabalho_id"],)).fetchone()
    # via extensão, nem quem pediu é pulado
    sistema = Ator(p["pedido_por"], "", "socio", "total", "extensao")
    for pessoa in {p["pedido_por"], trabalho.campos_do_caso(con, linha).get("controlador")} - {
        None
    }:
        avisos.avisar(con, sistema, pessoa, motivo, p["trabalho_id"])


def situacao(con: sqlite3.Connection, trabalho_id: str) -> dict[str, Any] | None:
    """O último pedido deste trabalho, em palavras."""
    p = _do_trabalho(con, trabalho_id)
    if not p:
        return None
    texto = FRASES[p["situacao"]] + (f" {p['andamento']}" if p["andamento"] else "")
    return {"situacao": p["situacao"], "texto": texto, "vivo": p["situacao"] in VIVOS}


def para_tela(banco: Path, ator: Ator, trabalho_id: str) -> dict[str, Any]:
    """O que a página do trabalho mostra: o último pedido e se dá para mandar por aqui."""
    with db.leitura(banco) as con:
        x = ligada(con)
        ultimo = situacao(con, trabalho_id)
        r = {"por": x["nome"] if x else None, "ultimo": ultimo, "anexos": [], "pode": False}
        if not x or ator.papel not in PAPEIS or ator.escopo != "total":
            return r
        linha, campos = trabalho.abrir_trabalho(con, ator, trabalho_id)
        if (
            campos["situacao"] in trabalho.ENCERRADO[linha["tipo"]]
            or not campos.get("processo")
            or (ultimo and ultimo["vivo"])
        ):
            return r
        try:
            peca = _peca_pronta(con, ator, trabalho_id)
        except ErroPauta:
            return r
        clausula, p = clausula_visivel(ator)
        docs = con.execute(
            "SELECT n.id, n.campos_json FROM nota n WHERE n.tipo = 'documento' "
            f"AND n.caso_id = :caso AND n.id != :peca AND {clausula} "
            "AND coalesce(json_extract(n.campos_json, '$.papel'), '') = '' "
            "AND json_extract(n.campos_json, '$.situacao') != 'recusado' "
            "AND json_extract(n.campos_json, '$.guardado_em') LIKE '%.pdf' "
            "ORDER BY n.rowid DESC LIMIT 30",
            {**p, "caso": linha["caso_id"], "peca": peca},
        )
        anexos = [{"id": d["id"], "nome": json.loads(d["campos_json"])["arquivo"]} for d in docs]
        return {**r, "pode": True, "anexos": anexos}


def alertas(con: sqlite3.Connection, ator: Ator) -> list[str]:
    """Pedido parado, em dúvida ou de prazo que vence hoje: aparece até alguém resolver (R-144)."""
    velho = datetime.fromisoformat(agora()) - SEM_NOTICIA
    r = []
    for p in con.execute(
        "SELECT p.*, n.titulo, json_extract(n.campos_json, '$.data_fatal') AS fatal, "
        "json_extract(c.campos_json, '$.controlador') AS controlador FROM protocolo p "
        "JOIN nota n ON n.id = p.trabalho_id LEFT JOIN nota c ON c.id = n.caso_id "
        "WHERE p.situacao IN ('aguardando', 'em_andamento', 'conferir') ORDER BY fatal"
    ).fetchall():
        meu = ator.pessoa_id in (p["pedido_por"], p["controlador"]) or ator.papel == "socio"
        if not meu or not avisos.enxerga(con, ator.pessoa_id, p["trabalho_id"]):
            continue
        parado = datetime.fromisoformat(p["mudou_em"]) < velho
        if p["situacao"] == "conferir":
            r.append(f"{p['titulo']}: {p['andamento'] or FRASES['conferir']} Confira no tribunal.")
        elif parado or (p["fatal"] and p["fatal"] <= hoje().isoformat()):
            quando = " e vence hoje" if p["fatal"] == hoje().isoformat() else ""
            fazer = (
                "Cancele o pedido e protocole à mão."
                if p["situacao"] == "aguardando"
                else "Confira no site do tribunal antes de tentar de novo."
            )
            r.append(f"{p['titulo']}: o protocolo automático ainda não saiu{quando}. {fazer}")
    return r


def equipe_ve(banco: Path) -> dict[str, Any] | None:
    """Para a tela do sócio: quem está ligado e quando deu sinal."""
    with db.leitura(banco) as con:
        x = ligada(con)
        if not x:
            return None
        return {
            "nome": x["nome"],
            "por": pessoas.nomes(con).get(x["ligada_por"]),
            "vista_em": x["vista_em"],
        }
