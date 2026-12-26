-- A fotografia do risco no fim de cada mês: não muda depois, mesmo que o caso mude (R-327).
CREATE TABLE fotografia (
    mes          TEXT NOT NULL,             -- AAAA-MM
    processo_id  TEXT NOT NULL REFERENCES nota(id),
    caso_id      TEXT NOT NULL REFERENCES nota(id),
    cliente_id   TEXT REFERENCES nota(id),
    risco_id     TEXT REFERENCES nota(id),  -- vazio: ninguém avaliou
    chance       TEXT,
    valor        REAL,
    causa        REAL,
    PRIMARY KEY (mes, processo_id)
) WITHOUT ROWID;

CREATE TABLE mes_fechado (
    mes         TEXT PRIMARY KEY,
    fechado_em  TEXT NOT NULL
) WITHOUT ROWID;
