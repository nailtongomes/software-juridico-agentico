-- Base inicial pelo diário: quem deve ser o cliente, e o que a pessoa já respondeu (R-188).

ALTER TABLE processo_achado ADD COLUMN provavel TEXT;  -- a parte que o texto liga ao nosso advogado

CREATE TABLE parte_dita (                    -- "é cliente" ou "é a parte contrária", uma vez só
    nome      TEXT PRIMARY KEY,              -- sem acento e sem caixa
    cliente   INTEGER NOT NULL,
    dita_por  TEXT NOT NULL REFERENCES pessoa (id),
    dita_em   TEXT NOT NULL
);
