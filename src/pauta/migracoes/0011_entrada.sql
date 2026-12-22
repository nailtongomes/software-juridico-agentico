-- Entrada no ar: scripts só para quem o sócio liberar (R-158) e ensaio de volta da cópia (R-159).

ALTER TABLE pessoa ADD COLUMN usa_scripts INTEGER NOT NULL DEFAULT 0;
ALTER TABLE copia ADD COLUMN ensaiada_em TEXT;
