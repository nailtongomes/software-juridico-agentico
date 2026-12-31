-- Uma coleção pessoal por escritório. Manter a versão mesmo após excluir o último modelo.
CREATE TABLE modelos_prazo (
    pessoa_id TEXT PRIMARY KEY REFERENCES pessoa(id),
    versao INTEGER NOT NULL,
    modelos TEXT NOT NULL
);
