-- Como o processo terminou: numa perda menor que a temida, quanto a defesa evitou (R-329).
ALTER TABLE fotografia ADD COLUMN evitado REAL;

-- Processos achados contra um cliente que tem radar, para não perguntar duas vezes (R-330).
CREATE TABLE radar (
    numero      TEXT NOT NULL,              -- só os dígitos
    cliente_id  TEXT NOT NULL REFERENCES nota(id),
    nota_id     TEXT REFERENCES nota(id),   -- a chegada em que alguém decide
    visto_em    TEXT NOT NULL,
    PRIMARY KEY (numero, cliente_id)
) WITHOUT ROWID;

-- O que o tribunal registrou em cada processo, trazido de fora. Nunca vira prazo sozinho (R-334).
CREATE TABLE andamento (
    id           INTEGER PRIMARY KEY,
    processo_id  TEXT NOT NULL REFERENCES nota(id),
    chave        TEXT NOT NULL,              -- código na origem, ou a marca do dia e do texto
    data         TEXT NOT NULL,              -- AAAA-MM-DD ou AAAA-MM-DDTHH:MM
    texto        TEXT NOT NULL,
    fonte        TEXT NOT NULL,
    trazido_em   TEXT NOT NULL,
    UNIQUE (processo_id, chave)
);
CREATE INDEX andamento_processo ON andamento (processo_id, data);
