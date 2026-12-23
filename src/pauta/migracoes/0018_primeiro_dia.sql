-- Código curto de caso e de possível cliente, para o assunto do e-mail (R-216). O número nunca
-- volta a ser usado: um e-mail antigo não pode cair no caso de outra pessoa.
CREATE TABLE codigo_curto (
    tipo    TEXT NOT NULL,                      -- caso | lead
    numero  INTEGER NOT NULL,
    nota_id TEXT NOT NULL UNIQUE REFERENCES nota (id),
    PRIMARY KEY (tipo, numero)
);
INSERT INTO codigo_curto (tipo, numero, nota_id)
    SELECT tipo, row_number() OVER (PARTITION BY tipo ORDER BY criada_em, rowid), id
    FROM nota WHERE tipo IN ('caso', 'lead');

-- Todos os advogados nossos no processo achado, não só o da última publicação (R-215).
ALTER TABLE processo_achado ADD COLUMN oabs TEXT NOT NULL DEFAULT '';   -- "RN 1234;RN 5678"
UPDATE processo_achado SET oabs = oab;
