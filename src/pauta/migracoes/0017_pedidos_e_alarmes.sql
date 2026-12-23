-- A posição de cada aviso, que só cresce: quem consulta diz até onde já leu (R-209).
-- A linha é regravada quando o assunto se repete, então o `id` não serve para isso.
ALTER TABLE aviso ADD COLUMN ordem INTEGER NOT NULL DEFAULT 0;
ALTER TABLE aviso ADD COLUMN via TEXT;
ALTER TABLE aviso ADD COLUMN agente TEXT;    -- qual IA da pessoa fez (R-197)
UPDATE aviso SET ordem = id;
CREATE INDEX aviso_ordem ON aviso (ordem);

-- Resumo da manhã, para quem não tem IA que consulte sozinha (R-211): HH:MM, ou nada.
ALTER TABLE canal ADD COLUMN resumo TEXT;
