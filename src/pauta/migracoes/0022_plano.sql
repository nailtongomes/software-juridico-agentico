-- Limites deste escritório (R-244). Só quem cuida do servidor muda, com `pauta plano`.
-- Sem linha: servidor do próprio escritório, sem cota. Em qualquer número, 0 é sem limite.
CREATE TABLE plano (
    unico      INTEGER PRIMARY KEY CHECK (unico = 1),
    nome       TEXT NOT NULL,
    banco_mb   INTEGER NOT NULL,
    pessoas    INTEGER NOT NULL,
    por_minuto INTEGER NOT NULL,
    por_dia    INTEGER NOT NULL,
    desde      TEXT NOT NULL
);
