-- Primeiro acesso: convite, código de uso único e login dos aplicativos de IA (OAuth 2.1).
-- Códigos e tokens ficam só como sha256.

CREATE TABLE codigo_acesso (
    hash       TEXT PRIMARY KEY,
    pessoa_id  TEXT NOT NULL REFERENCES pessoa(id),
    escopo     TEXT NOT NULL CHECK (escopo IN ('total', 'leitura')),
    convite    TEXT NOT NULL REFERENCES link(hash),
    expira_em  TEXT NOT NULL,
    usado_em   TEXT
);

CREATE TABLE app_ia (                        -- Claude, ChatGPT…: cadastro automático (RFC 7591)
    id         TEXT PRIMARY KEY,
    dados      TEXT NOT NULL,
    criado_em  TEXT NOT NULL
);

CREATE TABLE autorizacao (                   -- vive minutos: do "conectar" até o token
    hash       TEXT PRIMARY KEY,
    etapa      TEXT NOT NULL CHECK (etapa IN ('pedido', 'codigo')),
    app_id     TEXT NOT NULL REFERENCES app_ia(id),
    dados      TEXT NOT NULL,
    pessoa_id  TEXT REFERENCES pessoa(id),
    escopo     TEXT,
    expira_em  TEXT NOT NULL
);

CREATE TABLE renovacao (                     -- refresh token, trocado a cada uso
    hash       TEXT PRIMARY KEY,
    conexao    TEXT NOT NULL,                -- a mesma do começo ao fim, para revogar tudo junto
    app_id     TEXT NOT NULL REFERENCES app_ia(id),
    pessoa_id  TEXT NOT NULL REFERENCES pessoa(id),
    escopo     TEXT NOT NULL,
    expira_em  TEXT NOT NULL,
    trocada_em TEXT
);
CREATE INDEX renovacao_conexao ON renovacao (conexao);

ALTER TABLE token ADD COLUMN expira_em TEXT;
ALTER TABLE token ADD COLUMN conexao TEXT;
CREATE INDEX token_conexao ON token (conexao);
CREATE INDEX token_pessoa ON token (pessoa_id);
