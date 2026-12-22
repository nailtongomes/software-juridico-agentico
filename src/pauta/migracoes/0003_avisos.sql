-- Novidades da caixa de entrada: o que os outros fizeram e interessa a uma pessoa.
-- É passivo (R-31): nada é disparado, a pessoa vê quando abre a IA ou a tela.

CREATE TABLE aviso (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    pessoa_id  TEXT NOT NULL REFERENCES pessoa(id),
    motivo     TEXT NOT NULL,
    nota_id    TEXT NOT NULL REFERENCES nota(id),
    por        TEXT NOT NULL REFERENCES pessoa(id),
    quando     TEXT NOT NULL,
    visto_em   TEXT
);
CREATE UNIQUE INDEX aviso_novo ON aviso (pessoa_id, motivo, nota_id) WHERE visto_em IS NULL;
