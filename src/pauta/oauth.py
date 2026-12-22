"""Login dos aplicativos de IA (Claude, ChatGPT…) por OAuth 2.1, com cadastro automático.

Sem senha: quem prova quem é a pessoa é o código do convite (R-121). O Pauta só devolve o login
para endereços conhecidos (R-122): sem isso, qualquer site pediria o acesso de um advogado.
O protocolo (metadados, PKCE, /register, /authorize, /token) é do SDK do MCP.
"""

import secrets
import sqlite3
import time
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import anyio
from fastmcp.server.auth.auth import AccessToken, OAuthProvider
from mcp.server.auth.provider import (
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from pauta import caderno, convites, db, pessoas
from pauta.acesso import Ator
from pauta.config import Config
from pauta.convites import daqui_a, ja, sha, venceu
from pauta.erros import NaoAutenticado, NaoEncontrado
from pauta.ids import novo_id

APPS = {"claude.ai": "Claude", "claude.com": "Claude", "chatgpt.com": "ChatGPT"}
LOCAIS = ("localhost", "127.0.0.1")
PEDIDO = timedelta(minutes=30)  # tempo de a pessoa buscar o código no convite
CODIGO = timedelta(minutes=5)
ACESSO = timedelta(hours=8)
RENOVACAO = timedelta(days=90)  # 90 dias sem usar: conecta de novo
CARENCIA = timedelta(minutes=2)  # a resposta da troca se perdeu: o app tenta outra vez


def _permitido(endereco: str, extras: tuple[str, ...]) -> bool:
    u = urlsplit(endereco)
    if u.hostname in LOCAIS:
        return u.scheme == "http"
    return u.scheme == "https" and (u.hostname in APPS or u.hostname in extras)


def nome_do_app(app: OAuthClientInformationFull, endereco: str) -> str:
    """O nome que o app se dá não prova nada: para os conhecidos, vale o endereço."""
    host = urlsplit(endereco).hostname or ""
    if host in APPS:
        return APPS[host]
    return f"{(app.client_name or 'Programa')[:40]} ({host})"


class Porteiro(OAuthProvider):
    def __init__(self, banco: Path, cfg: Config):
        self.banco = banco
        self.extras = tuple(h.strip().lower() for h in cfg.apps_ia.split(",") if h.strip())
        self.url = cfg.url_publica.rstrip("/")
        super().__init__(
            base_url=self.url,
            client_registration_options=ClientRegistrationOptions(enabled=True),
            revocation_options=RevocationOptions(enabled=True),
        )

    async def _rodar(self, funcao: Any, *args: Any) -> Any:
        return await anyio.to_thread.run_sync(partial(funcao, self.banco, *args))

    # ---- aplicativo

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        return await self._rodar(_app, client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        enderecos = [str(u) for u in client_info.redirect_uris or []]
        if not enderecos or not all(_permitido(u, self.extras) for u in enderecos):
            raise RegistrationError(
                "invalid_redirect_uri",
                "Aplicativo desconhecido. O operador do Pauta libera em PAUTA_APPS_IA.",
            )
        dados = client_info.model_dump_json(exclude_none=True)
        if len(dados) > 8_000:
            raise RegistrationError("invalid_client_metadata", "Cadastro grande demais.")
        await self._rodar(_guardar_app, client_info.client_id, dados)

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        if not _permitido(str(params.redirect_uri), self.extras):
            raise AuthorizeError("invalid_request", "Endereço de retorno desconhecido.")
        pedido = await self._rodar(_pedir, client, params.model_dump_json())
        return f"{self.url}/entrar/{pedido}"

    # ---- troca por token

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        return await self._rodar(_codigo, client.client_id, authorization_code)

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        r = await self._rodar(_trocar_codigo, client.client_id, authorization_code.code)
        if not r:
            raise TokenError("invalid_grant", "Código já usado.")
        return r

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        return await self._rodar(_renovavel, client.client_id, refresh_token)

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        r = await self._rodar(_renovar, client.client_id, refresh_token.token)
        if not r:
            raise TokenError("invalid_grant", "Conecte de novo.")
        return r

    async def load_access_token(self, token: str) -> AccessToken | None:
        """Vale para o login e para o token criado à mão: os dois são a mesma tabela."""
        try:
            ator = await self._rodar(pessoas.autenticar, token, "ia")
        except NaoAutenticado:
            return None
        return AccessToken(token=token, client_id=ator.pessoa_id, scopes=[])

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        await self._rodar(_revogar, token.token)


# ---------------------------------------------------------------- banco


def _app(banco: Path, app_id: str) -> OAuthClientInformationFull | None:
    with db.leitura(banco) as con:
        x = con.execute("SELECT dados FROM app_ia WHERE id = ?", (app_id,)).fetchone()
    return OAuthClientInformationFull.model_validate_json(x["dados"]) if x else None


def _guardar_app(banco: Path, app_id: str, dados: str) -> None:
    with db.transacao(banco) as con:
        # o cadastro é aberto por natureza: o que ninguém usou em um dia sai
        con.execute("DELETE FROM autorizacao WHERE expira_em < ?", (ja(),))
        con.execute(
            "DELETE FROM app_ia WHERE criado_em < ? AND id NOT IN (SELECT app_id FROM renovacao) "
            "AND id NOT IN (SELECT app_id FROM autorizacao)",
            (daqui_a(-timedelta(days=1)),),
        )
        con.execute("INSERT INTO app_ia VALUES (?, ?, ?)", (app_id, dados, ja()))


def _pedir(banco: Path, app: OAuthClientInformationFull, params: str) -> str:
    pedido = secrets.token_urlsafe(24)
    with db.transacao(banco) as con:
        con.execute(
            "INSERT INTO autorizacao (hash, etapa, app_id, dados, expira_em) "
            "VALUES (?, 'pedido', ?, ?, ?)",
            (sha(pedido), app.client_id, params, daqui_a(PEDIDO)),
        )
    return pedido


def _ler(
    con: sqlite3.Connection, chave: str, etapa: str
) -> tuple[sqlite3.Row, AuthorizationParams] | None:
    x = con.execute(
        "SELECT * FROM autorizacao WHERE hash = ? AND etapa = ?", (sha(chave), etapa)
    ).fetchone()
    if not x or venceu(x["expira_em"]):
        return None
    return x, AuthorizationParams.model_validate_json(x["dados"])


def _achar_pedido(
    con: sqlite3.Connection, pedido: str
) -> tuple[sqlite3.Row, AuthorizationParams, str]:
    achado = _ler(con, pedido, "pedido")
    if not achado:
        raise NaoEncontrado(
            "Esta tela de conexão venceu.", "Volte ao aplicativo da sua IA e conecte de novo."
        )
    x, params = achado
    app = con.execute("SELECT dados FROM app_ia WHERE id = ?", (x["app_id"],)).fetchone()
    nome = nome_do_app(
        OAuthClientInformationFull.model_validate_json(app["dados"]), str(params.redirect_uri)
    )
    return x, params, nome


def quem_pede(banco: Path, pedido: str) -> str:
    """Nome do aplicativo que quer entrar, para a pessoa conferir antes de digitar o código."""
    with db.leitura(banco) as con:
        return _achar_pedido(con, pedido)[2]


def aprovar(banco: Path, pedido: str, codigo: str) -> str:
    """A pessoa digitou o código do convite: devolve o endereço de volta ao aplicativo."""
    chave = secrets.token_urlsafe(32)
    with db.transacao(banco) as con:
        x, params, _ = _achar_pedido(con, pedido)
        pessoa, escopo = convites.usar_codigo(con, codigo)
        con.execute("DELETE FROM autorizacao WHERE hash = ?", (x["hash"],))
        con.execute(
            "INSERT INTO autorizacao VALUES (?, 'codigo', ?, ?, ?, ?, ?)",
            (sha(chave), x["app_id"], x["dados"], pessoa, escopo, daqui_a(CODIGO)),
        )
    return construct_redirect_uri(str(params.redirect_uri), code=chave, state=params.state)


def _codigo(banco: Path, app_id: str, chave: str) -> AuthorizationCode | None:
    with db.leitura(banco) as con:
        achado = _ler(con, chave, "codigo")
    if not achado or achado[0]["app_id"] != app_id:
        return None
    x, p = achado
    return AuthorizationCode(
        code=chave,
        scopes=p.scopes or [],
        expires_at=time.time() + 60,  # a validade de verdade já foi conferida acima
        client_id=app_id,
        code_challenge=p.code_challenge,
        redirect_uri=p.redirect_uri,
        redirect_uri_provided_explicitly=p.redirect_uri_provided_explicitly,
        resource=p.resource,
        subject=x["pessoa_id"],
    )


def _trocar_codigo(banco: Path, app_id: str, chave: str) -> OAuthToken | None:
    with db.transacao(banco) as con:
        achado = _ler(con, chave, "codigo")
        if not achado or achado[0]["app_id"] != app_id:
            return None
        x, params = achado
        con.execute("DELETE FROM autorizacao WHERE hash = ?", (x["hash"],))
        app = con.execute("SELECT dados FROM app_ia WHERE id = ?", (app_id,)).fetchone()
        nome = nome_do_app(
            OAuthClientInformationFull.model_validate_json(app["dados"]), str(params.redirect_uri)
        )
        p = con.execute("SELECT nome, papel FROM pessoa WHERE id = ?", (x["pessoa_id"],)).fetchone()
        ator = Ator(x["pessoa_id"], p["nome"], p["papel"], x["escopo"], "tela")
        caderno.evento(con, ator, "conectou a IA", None, None, {"app": nome})
        return _emitir(con, novo_id("con"), app_id, x["pessoa_id"], x["escopo"], nome)


def _emitir(
    con: sqlite3.Connection, conexao: str, app_id: str, pessoa: str, escopo: str, nome: str
) -> OAuthToken:
    acesso, renovacao = (f"pauta_{secrets.token_urlsafe(32)}" for _ in range(2))
    con.execute(
        "INSERT INTO token (hash, prefixo, pessoa_id, nome, escopo, criado_em, expira_em, conexao) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (sha(acesso), acesso[:12], pessoa, nome, escopo, ja(), daqui_a(ACESSO), conexao),
    )
    con.execute(
        "INSERT INTO renovacao VALUES (?, ?, ?, ?, ?, ?, NULL)",
        (sha(renovacao), conexao, app_id, pessoa, escopo, daqui_a(RENOVACAO)),
    )
    return OAuthToken(
        access_token=acesso,
        token_type="Bearer",
        expires_in=int(ACESSO.total_seconds()),
        refresh_token=renovacao,
    )


def _renovavel(banco: Path, app_id: str, token: str) -> RefreshToken | None:
    with db.leitura(banco) as con:
        x = con.execute("SELECT * FROM renovacao WHERE hash = ?", (sha(token),)).fetchone()
    if not x or x["app_id"] != app_id or venceu(x["expira_em"]):
        return None
    return RefreshToken(token=token, client_id=app_id, scopes=[], subject=x["pessoa_id"])


def _renovar(banco: Path, app_id: str, token: str) -> OAuthToken | None:
    with db.transacao(banco) as con:
        x = con.execute(
            "SELECT r.*, p.ativo FROM renovacao r JOIN pessoa p ON p.id = r.pessoa_id "
            "WHERE r.hash = ?",
            (sha(token),),
        ).fetchone()
        if not x or x["app_id"] != app_id or not x["ativo"]:
            return None
        if x["trocada_em"] and x["trocada_em"] < daqui_a(-CARENCIA):
            _derrubar(con, x["conexao"])  # token antigo de volta: alguém o copiou
            return None
        antigo = con.execute(
            "SELECT nome FROM token WHERE conexao = ? ORDER BY criado_em DESC", (x["conexao"],)
        ).fetchone()
        con.execute(
            "UPDATE renovacao SET trocada_em = coalesce(trocada_em, ?) WHERE hash = ?",
            (ja(), x["hash"]),
        )
        con.execute("DELETE FROM token WHERE conexao = ? AND expira_em < ?", (x["conexao"], ja()))
        con.execute(
            "DELETE FROM renovacao WHERE conexao = ? AND expira_em < ?", (x["conexao"], ja())
        )
        return _emitir(
            con, x["conexao"], app_id, x["pessoa_id"], x["escopo"], antigo["nome"] if antigo else ""
        )


def _derrubar(con: sqlite3.Connection, conexao: str) -> None:
    con.execute("DELETE FROM renovacao WHERE conexao = ?", (conexao,))
    con.execute(
        "UPDATE token SET revogado_em = ? WHERE conexao = ? AND revogado_em IS NULL",
        (ja(), conexao),
    )


def _revogar(banco: Path, token: str) -> None:
    with db.transacao(banco) as con:
        x = con.execute(
            "SELECT conexao FROM renovacao WHERE hash = :h UNION SELECT conexao FROM token "
            "WHERE hash = :h",
            {"h": sha(token)},
        ).fetchone()
        if x and x["conexao"]:
            _derrubar(con, x["conexao"])
