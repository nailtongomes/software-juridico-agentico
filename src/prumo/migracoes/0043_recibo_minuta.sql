-- Só identificadores e impressões, sem texto de peça, URL ou credencial.
CREATE TABLE recibo_minuta (
    pessoa_id TEXT NOT NULL,
    tentativa TEXT NOT NULL,
    trabalho TEXT NOT NULL REFERENCES nota(id) ON DELETE CASCADE,
    versao INTEGER NOT NULL,
    conteudo TEXT NOT NULL,
    documento TEXT NOT NULL REFERENCES nota(id) ON DELETE CASCADE,
    PRIMARY KEY (pessoa_id, tentativa),
    UNIQUE (trabalho, versao)
);
