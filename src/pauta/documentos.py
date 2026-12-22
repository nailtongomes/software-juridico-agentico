"""Documentos enviados pelo cliente por link: guarda o arquivo, registra e pede conferência.

Onde o arquivo fica é uma porta (`agenda_arquivos`): hoje, uma pasta por cliente no servidor
(`GuardaLocal`). Google Drive e OneDrive entram como outras implementações da mesma porta, sem
mudar este serviço (R-90).

Cada envio cria um `documento` (situação "recebido") por arquivo e uma tarefa de conferência
para o responsável (R-82).
"""

import hashlib
import json
import re
import secrets
import sqlite3
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import BinaryIO, Protocol

from pauta import caderno, db
from pauta.acesso import Ator, clausula_visivel
from pauta.erros import Invalido, NaoEncontrado
from pauta.relogio import hoje

EXTENSOES = {
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".webp",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".odt",
    ".txt",
    ".csv",
    ".mp3",
    ".m4a",
    ".ogg",
    ".mp4",
}
MAX_ARQUIVO = 25 * 1024 * 1024
MAX_ARQUIVOS = 15
BLOCO = 1024 * 1024


@dataclass
class Arquivo:
    nome: str
    conteudo: BinaryIO


class Guarda(Protocol):
    def guardar(self, cliente_id: str, nome: str, conteudo: BinaryIO) -> tuple[str, int, str]:
        """Grava e devolve (onde ficou, tamanho, sha256)."""
        ...

    def abrir(self, onde: str) -> Path: ...


def nome_seguro(nome: str) -> str:
    base = unicodedata.normalize("NFKD", Path(nome).name).encode("ascii", "ignore").decode()
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "arquivo"
    return base[-120:]


class GuardaLocal:
    """Uma pasta por cliente, fora de qualquer pasta pública; nomes com data e hash."""

    def __init__(self, raiz: Path) -> None:
        self.raiz = raiz

    def guardar(self, cliente_id: str, nome: str, conteudo: BinaryIO) -> tuple[str, int, str]:
        pasta = self.raiz / (cliente_id or "sem_cliente")
        pasta.mkdir(parents=True, exist_ok=True)
        temporario = pasta / f".recebendo-{secrets.token_hex(8)}"
        resumo = hashlib.sha256()
        tamanho = 0
        with temporario.open("wb") as saida:
            while bloco := conteudo.read(BLOCO):
                tamanho += len(bloco)
                if tamanho > MAX_ARQUIVO:
                    saida.close()
                    temporario.unlink(missing_ok=True)
                    raise Invalido(
                        f"'{nome}' passa de {MAX_ARQUIVO // (1024 * 1024)} MB.",
                        "Envie o arquivo em partes ou comprima.",
                    )
                resumo.update(bloco)
                saida.write(bloco)
        digito = resumo.hexdigest()
        final = pasta / f"{date.today().isoformat()}_{digito[:10]}_{nome_seguro(nome)}"
        temporario.replace(final)
        return str(final.relative_to(self.raiz)), tamanho, digito

    def abrir(self, onde: str) -> Path:
        caminho = (self.raiz / onde).resolve()
        if self.raiz.resolve() not in caminho.parents or not caminho.is_file():
            raise NaoEncontrado("Arquivo não encontrado.")
        return caminho


@dataclass(frozen=True)
class Guardado:
    nome: str
    onde: str
    tamanho: int
    sha256: str


def guardar_todos(guarda: Guarda, pasta: str, arquivos: Iterable[Arquivo]) -> list[Guardado]:
    """Confere quantidade e extensão antes de gravar qualquer coisa."""
    lista = [a for a in arquivos if a.nome]
    if not lista:
        raise Invalido("Nenhum arquivo enviado.", "Escolha ao menos um arquivo.")
    if len(lista) > MAX_ARQUIVOS:
        raise Invalido(f"Envie no máximo {MAX_ARQUIVOS} arquivos por vez.")
    for a in lista:
        if Path(a.nome).suffix.lower() not in EXTENSOES:
            raise Invalido(
                f"'{a.nome}': este tipo de arquivo não é aceito.",
                "Aceitos: PDF, imagens, Word, Excel, texto, áudio e vídeo.",
            )
    return [
        Guardado(Path(a.nome).name[-200:], *guarda.guardar(pasta, a.nome, a.conteudo))
        for a in lista
    ]


def quem_cuida(con: sqlite3.Connection, ator: Ator, cliente_id: str) -> str | None:
    """Quem responde ao cliente: o responsável por ele ou por um caso ativo dele, se ainda está
    na equipe."""
    clausula, p = clausula_visivel(ator)
    achado = con.execute(
        "SELECT p.id FROM nota n JOIN pessoa p ON p.ativo = 1 "
        "AND p.id = json_extract(n.campos_json, '$.responsavel') "
        f"WHERE {clausula} AND (n.id = :c OR (n.tipo = 'caso' "
        "AND json_extract(n.campos_json, '$.cliente') = :c "
        "AND json_extract(n.campos_json, '$.situacao') = 'ativo')) "
        "ORDER BY n.id != :c, n.atualizada_em DESC LIMIT 1",
        {**p, "c": cliente_id},
    ).fetchone()
    return achado["id"] if achado else None


def receber(
    banco: Path,
    guarda: Guarda,
    ator: Ator,
    parametros: dict,
    arquivos: Iterable[Arquivo],
    enviado_por: str,
    mensagem: str = "",
) -> dict:
    """Recebe um envio pelo link: `ator` é quem gerou o link (via 'link')."""
    remetente = (enviado_por or "").strip()[:120] or "cliente (não informado)"
    cliente_id = parametros.get("cliente")
    caso_id = parametros.get("caso")
    guardados = guardar_todos(guarda, cliente_id or "", arquivos)

    with db.transacao(banco) as con:
        responsavel = ator.pessoa_id
        if caso_id:
            caso = caderno.nota_visivel(con, ator, caso_id)
            responsavel = json.loads(caso["campos_json"]).get("responsavel") or responsavel
        elif cliente_id:
            caderno.nota_visivel(con, ator, cliente_id)
            responsavel = quem_cuida(con, ator, cliente_id) or responsavel
        origem = f"{ator.pessoa_id} via link (enviado por: {remetente})"
        docs = []
        for g in guardados:
            campos = {
                "arquivo": g.nome,
                "cliente": cliente_id,
                "caso": caso_id,
                "tamanho": g.tamanho,
                "sha256": g.sha256,
                "guardado_em": g.onde,
                "enviado_por": remetente,
                "mensagem": mensagem.strip()[:2000] or None,
            }
            docs.append(caderno.registrar_em(con, ator, "documento", campos, origem=origem))
        lista_md = "\n".join(f"- {d['titulo']} (`{d['id']}`)" for d in docs)
        tarefa = caderno.registrar_em(
            con,
            ator,
            "tarefa",
            {
                "o_que": f"Conferir {len(docs)} documento(s) enviado(s) por {remetente}",
                "quem": responsavel,
                "ate_quando": hoje().isoformat(),
                "caso": caso_id,
                "cliente": None if caso_id else cliente_id,
            },
            corpo_md=(f"Recado: {mensagem.strip()}\n\n" if mensagem.strip() else "") + lista_md,
            origem=origem,
        )
        for d in docs:
            con.execute(
                "INSERT OR IGNORE INTO vinculo (origem_id, destino_id, rotulo, automatico, "
                "criado_por, criado_em) VALUES (?, ?, 'conferir', 0, ?, datetime('now'))",
                (tarefa["id"], d["id"], ator.pessoa_id),
            )
    return {
        "documentos": [d["id"] for d in docs],
        "tarefa": tarefa["id"],
        "mensagem": f"Recebemos {len(docs)} arquivo(s). Obrigado!",
    }
