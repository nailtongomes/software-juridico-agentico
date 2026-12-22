-- Links das views: agenda no celular, envio de documentos pelo cliente.
-- O link é uma chave de acesso: fica o sha256, com validade, limite de usos e revogação.

CREATE TABLE link (
    hash         TEXT PRIMARY KEY,
    prefixo      TEXT NOT NULL,
    modelo       TEXT NOT NULL,              -- agenda | envio_documentos
    pessoa_id    TEXT NOT NULL REFERENCES pessoa(id),  -- quem gerou; as ações valem em nome dela
    escopo       TEXT NOT NULL,              -- escopo do token de quem gerou
    parametros   TEXT NOT NULL DEFAULT '{}',
    criado_em    TEXT NOT NULL,
    expira_em    TEXT NOT NULL,
    max_usos     INTEGER,                    -- envios aceitos (envio_documentos)
    usos         INTEGER NOT NULL DEFAULT 0,
    revogado_em  TEXT
);
CREATE INDEX link_pessoa ON link (pessoa_id, criado_em);
