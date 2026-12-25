"""Login dos aplicativos de IA (Claude, ChatGPT…) por OAuth 2.1, com cadastro automático.

Dois jeitos de o aplicativo se apresentar (D-147): o `/register` de sempre, ou o endereço de uma
página dele com os dados (Client ID Metadata Document), que o Pauta busca e confere.

Sem senha: quem prova quem é a pessoa é o código do convite (R-121). Qualquer aplicativo de IA
pode pedir; se o Pauta não o conhece, a tela mostra o endereço para a pessoa conferir (R-122).
O protocolo (metadados, PKCE, /register, /authorize, /token) é do SDK do MCP.
"""

import sqlite3
import time
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import anyio
from fastmcp.server.auth.auth import (
    AccessToken,
    OAuthProvider,
    PrivateKeyJWTClientAuthenticator,
    TokenHandler,
)
from fastmcp.server.auth.cimd import CIMDClientManager, CIMDDocument
from fastmcp.server.auth.oauth_proxy.models import ProxyDCRClient
from mcp.server.auth.handlers.metadata import MetadataHandler
from mcp.server.auth.provider import (
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.server.auth.routes import build_metadata, cors_middleware
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyHttpUrl
from starlette.routing import Route

from pauta import caderno, chaves, convites, db, pessoas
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


PERIGOSOS = ("javascript", "data", "vbscript", "file", "blob", "about", "intent", "view-source")


def _permitido(endereco: str) -> bool:
    """Qualquer aplicativo pode pedir (R-122): quem libera é a pessoa, com o código dela."""
    u = urlsplit(endereco)
    if u.username or u.password:
        return False
    if u.scheme == "http":  # sem cifra, só dentro do próprio computador
        return u.hostname in LOCAIS
    if u.scheme == "https":
        return bool(u.hostname)
    return bool(u.scheme) and u.scheme not in PERIGOSOS  # programa instalado: cursor://…


def nome_do_app(app: OAuthClientInformationFull, endereco: str) -> str:
    """O nome que o app se dá não prova nada: para os conhecidos, vale o endereço."""
    host = urlsplit(endereco).hostname or ""
    if conhecido(endereco):
        return APPS[host]
    return f"{(app.client_name or 'Programa')[:40]} ({host or 'programa instalado'})"


def emissor(url_publica: str) -> str:
    """Quem somos, letra por letra como na apresentação: o aplicativo compara os dois."""
    return str(AnyHttpUrl(url_publica.rstrip("/")))


def conhecido(endereco: str) -> bool:
    u = urlsplit(endereco)
    return u.scheme == "https" and u.hostname in APPS


def para_onde(endereco: str) -> str:
    """O que a pessoa precisa conferir quando o aplicativo não é dos conhecidos."""
    u = urlsplit(endereco)
    if u.hostname in LOCAIS or u.scheme not in ("http", "https"):
        return "um programa neste computador"
    return u.hostname or ""


class Porteiro(OAuthProvider):
    def __init__(self, banco: Path, cfg: Config):
        self.banco = banco
        self.url = cfg.url_publica.rstrip("/")
        super().__init__(
            base_url=self.url,
            client_registration_options=ClientRegistrationOptions(enabled=True),
            revocation_options=RevocationOptions(enabled=True),
        )

        self.fichas = CIMDClientManager(valid_scopes=[])

    def get_routes(self, mcp_path: str | None = None) -> list[Route]:
        """As rotas do SDK; a troca de token e a apresentação conhecem o cadastro por endereço."""
        rotas = super().get_routes(mcp_path)
        for i, r in enumerate(rotas):
            if r.path == "/token":
                quem = PrivateKeyJWTClientAuthenticator(self, self.fichas, f"{self.url}/token")
                troca = TokenHandler(provider=self, client_authenticator=quem)
                rotas[i] = _rota(r, troca.handle, ["POST", "OPTIONS"])
            elif r.path.startswith("/.well-known/oauth-authorization-server"):
                sobre = build_metadata(
                    self.base_url,
                    self.service_documentation_url,
                    self.client_registration_options,
                    self.revocation_options,
                )
                sobre.issuer = self.issuer_url
                sobre.client_id_metadata_document_supported = True
                sobre.authorization_response_iss_parameter_supported = True
                sobre.token_endpoint_auth_methods_supported = [
                    *(sobre.token_endpoint_auth_methods_supported or []),
                    "private_key_jwt",
                ]
                rotas[i] = _rota(r, MetadataHandler(sobre).handle, ["GET", "OPTIONS"])
        return rotas

    async def _rodar(self, funcao: Any, *args: Any) -> Any:
        return await anyio.to_thread.run_sync(partial(funcao, self.banco, *args))

    # ---- aplicativo

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        if not self.fichas.is_cimd_client_id(client_id):
            return await self._rodar(_app, client_id)
        app = await self.fichas.get_client(client_id) if len(client_id) <= 500 else None
        guardado = await self._rodar(_app, client_id)
        if not app:  # o site do aplicativo está fora do ar: quem já se ligou continua
            return guardado
        if not all(_permitido(u.replace("*", "0")) for u in app.cimd_document.redirect_uris):
            return None
        # a ficha é o que se guarda: o resto vem dela. Só grava quando muda
        if not guardado or guardado.cimd_document != app.cimd_document:
            await self._rodar(_guardar_app, client_id, app.cimd_document.model_dump_json())
        return app

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        enderecos = [str(u) for u in client_info.redirect_uris or []]
        if not enderecos or not all(_permitido(u) for u in enderecos):
            raise RegistrationError(
                "invalid_redirect_uri",
                "O endereço de retorno precisa ser https, ou http em localhost.",
            )
        dados = client_info.model_dump_json(exclude_none=True)
        if len(dados) > 8_000:
            raise RegistrationError("invalid_client_metadata", "Cadastro grande demais.")
        await self._rodar(_guardar_app, client_info.client_id, dados)

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        if not _permitido(str(params.redirect_uri)):
            raise AuthorizeError("invalid_request", "Endereço de retorno inválido.")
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
        # com o dono certo, o aplicativo que se desliga com este token é atendido
        dono = await self._rodar(_app_do_token, token)
        return AccessToken(token=token, client_id=dono or ator.pessoa_id, scopes=[])

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        await self._rodar(_revogar, token.token)


# ---------------------------------------------------------------- banco


def _app(banco: Path, app_id: str) -> OAuthClientInformationFull | None:
    with db.leitura(banco) as con:
        x = con.execute("SELECT dados FROM app_ia WHERE id = ?", (app_id,)).fetchone()
    return _abrir_app(app_id, x["dados"]) if x else None


def _abrir_app(app_id: str, dados: str) -> OAuthClientInformationFull:
    if not app_id.startswith("https://"):
        return OAuthClientInformationFull.model_validate_json(dados)
    ficha = CIMDDocument.model_validate_json(dados)
    return ProxyDCRClient(
        client_id=app_id,
        redirect_uris=None,
        grant_types=ficha.grant_types,
        token_endpoint_auth_method=ficha.token_endpoint_auth_method,
        client_name=ficha.client_name,
        cimd_document=ficha,
    )


def _rota(r: Route, funcao: Any, metodos: list[str]) -> Route:
    return Route(r.path, endpoint=cors_middleware(funcao, metodos), methods=metodos, name=r.name)


def _guardar_app(banco: Path, app_id: str, dados: str) -> None:
    with db.transacao(banco) as con:
        # o cadastro é aberto por natureza: o que ninguém usou em um dia sai
        con.execute("DELETE FROM autorizacao WHERE expira_em < ?", (ja(),))
        con.execute(
            "DELETE FROM app_ia WHERE criado_em < ? AND usado_em IS NULL "
            "AND id NOT IN (SELECT app_id FROM renovacao) "
            "AND id NOT IN (SELECT app_id FROM autorizacao)",
            (daqui_a(-timedelta(days=1)),),
        )
        con.execute(
            "INSERT INTO app_ia (id, dados, criado_em) VALUES (?, ?, ?) "
            "ON CONFLICT (id) DO UPDATE SET dados = excluded.dados",
            (app_id, dados, ja()),
        )


def _pedir(banco: Path, app: OAuthClientInformationFull, params: str) -> str:
    with db.transacao(banco) as con:
        pedido = chaves.nova(con)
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
    nome = nome_do_app(_abrir_app(x["app_id"], app["dados"]), str(params.redirect_uri))
    return x, params, nome


def quem_pede(banco: Path, pedido: str) -> tuple[str, str]:
    """(nome do aplicativo, endereço a conferir ou vazio se é um conhecido)."""
    with db.leitura(banco) as con:
        _, params, nome = _achar_pedido(con, pedido)
    volta = str(params.redirect_uri)
    return nome, "" if conhecido(volta) else para_onde(volta)


def aprovar(
    banco: Path, pedido: str, codigo: str, emissor: str = "", entrada: Path | None = None
) -> str:
    """A pessoa digitou o código do convite: devolve o endereço de volta ao aplicativo.

    `entrada`: onde o pedido nasceu, quando o endereço é de vários escritórios. Só o código diz de
    qual deles a pessoa é; daqui em diante o aplicativo está cadastrado no banco dela (R-289)."""
    entrada = entrada or banco
    with db.leitura(entrada) as con:
        x, params, _ = _achar_pedido(con, pedido)
        dados = con.execute("SELECT dados FROM app_ia WHERE id = ?", (x["app_id"],)).fetchone()
    with db.transacao(banco) as con:
        pessoa, escopo = convites.usar_codigo(con, codigo)
        chave = chaves.nova(con, bytes_=32)
        con.execute(
            "INSERT INTO app_ia (id, dados, criado_em) VALUES (?, ?, ?) "
            "ON CONFLICT (id) DO UPDATE SET dados = excluded.dados",
            (x["app_id"], dados["dados"], ja()),
        )
        con.execute(
            "INSERT INTO autorizacao VALUES (?, 'codigo', ?, ?, ?, ?, ?)",
            (sha(chave), x["app_id"], x["dados"], pessoa, escopo, daqui_a(CODIGO)),
        )
    with db.transacao(entrada, sem_teto=True) as con:
        con.execute("DELETE FROM autorizacao WHERE hash = ?", (x["hash"],))
        con.execute("UPDATE app_ia SET usado_em = ? WHERE id = ?", (ja(), x["app_id"]))
    # `iss`: o aplicativo confere que a resposta é deste escritório, e não de outro (RFC 9207)
    return construct_redirect_uri(
        str(params.redirect_uri), code=chave, state=params.state, iss=emissor or None
    )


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
        nome = nome_do_app(_abrir_app(app_id, app["dados"]), str(params.redirect_uri))
        p = con.execute("SELECT nome, papel FROM pessoa WHERE id = ?", (x["pessoa_id"],)).fetchone()
        ator = Ator(x["pessoa_id"], p["nome"], p["papel"], x["escopo"], "tela")
        caderno.evento(con, ator, "conectou a IA", None, None, {"app": nome})
        return _emitir(con, novo_id("con"), app_id, x["pessoa_id"], x["escopo"], nome)


def _emitir(
    con: sqlite3.Connection, conexao: str, app_id: str, pessoa: str, escopo: str, nome: str
) -> OAuthToken:
    acesso, renovacao = (chaves.nova(con, "pauta_", 32) for _ in range(2))
    con.execute(
        "INSERT INTO token (hash, prefixo, pessoa_id, nome, escopo, criado_em, expira_em, conexao) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (sha(acesso), chaves.comeco(acesso), pessoa, nome, escopo, ja(), daqui_a(ACESSO), conexao),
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


def _app_do_token(banco: Path, token: str) -> str:
    with db.leitura(banco) as con:
        x = con.execute(
            "SELECT r.app_id FROM token t JOIN renovacao r ON r.conexao = t.conexao "
            "WHERE t.hash = ? LIMIT 1",
            (sha(token),),
        ).fetchone()
    return x["app_id"] if x else ""


def _revogar(banco: Path, token: str) -> None:
    with db.transacao(banco) as con:
        x = con.execute(
            "SELECT conexao FROM renovacao WHERE hash = :h UNION SELECT conexao FROM token "
            "WHERE hash = :h",
            {"h": sha(token)},
        ).fetchone()
        if x and x["conexao"]:
            _derrubar(con, x["conexao"])
