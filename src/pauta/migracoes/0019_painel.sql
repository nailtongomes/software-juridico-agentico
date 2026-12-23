-- O painel de cada pessoa: só o que ela mudou no padrão do papel dela (R-222, D-117).
CREATE TABLE painel (
    pessoa_id TEXT PRIMARY KEY REFERENCES pessoa (id),
    ajuste    TEXT NOT NULL,     -- JSON: ordem, tirados, filtros e consultas fixadas
    mudado_em TEXT NOT NULL
);

-- Última vez que o link abriu a página inicial. Vira só uma contagem na semana (R-226).
ALTER TABLE link ADD COLUMN aberto_em TEXT;
