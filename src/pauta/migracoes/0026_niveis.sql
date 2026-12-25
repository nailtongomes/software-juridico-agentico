-- Um nível entre "faz" e "só lê": a conexão que prepara, e a pessoa decide (R-271).
-- O SQLite não muda um CHECK: a tabela é refeita com os mesmos dados.

CREATE TABLE token_novo (
    hash        TEXT PRIMARY KEY,            -- sha256 do token; o token em si nunca é guardado
    prefixo     TEXT NOT NULL,               -- primeiros caracteres, para identificar e revogar
    pessoa_id   TEXT NOT NULL REFERENCES pessoa(id),
    nome        TEXT NOT NULL DEFAULT '',
    escopo      TEXT NOT NULL CHECK (escopo IN ('total', 'prepara', 'leitura')),
    criado_em   TEXT NOT NULL,
    ultimo_uso  TEXT,
    revogado_em TEXT,
    expira_em   TEXT,
    conexao     TEXT                         -- a mesma da `renovacao`, para revogar tudo junto
);
INSERT INTO token_novo SELECT hash, prefixo, pessoa_id, nome, escopo, criado_em, ultimo_uso,
    revogado_em, expira_em, conexao FROM token;
DROP TABLE token;
ALTER TABLE token_novo RENAME TO token;
CREATE INDEX token_conexao ON token (conexao);
CREATE INDEX token_pessoa ON token (pessoa_id);

DROP TABLE codigo_acesso;                    -- vive 30 minutos: quem estava conectando pede outro
CREATE TABLE codigo_acesso (
    hash       TEXT PRIMARY KEY,
    pessoa_id  TEXT NOT NULL REFERENCES pessoa(id),
    escopo     TEXT NOT NULL CHECK (escopo IN ('total', 'prepara', 'leitura')),
    convite    TEXT NOT NULL REFERENCES link(hash),
    expira_em  TEXT NOT NULL,
    usado_em   TEXT
);

-- "a mesma nota, da mesma pessoa" é conferida a cada registro (R-270)
CREATE INDEX nota_igual ON nota (dono_id, tipo, titulo);
