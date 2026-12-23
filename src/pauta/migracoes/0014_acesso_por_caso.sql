-- Acesso por caso (R-190): quem entra vê só os casos em que está, até um sócio abrir.

ALTER TABLE pessoa ADD COLUMN ve_tudo INTEGER NOT NULL DEFAULT 0;

-- quem já estava no escritório continua vendo o que via; fechar é decisão do sócio, na tela Equipe
UPDATE pessoa SET ve_tudo = 1 WHERE papel IN ('advogado', 'secretaria');
