-- Regras de triagem do escritório (R-203). Sem linha ativa, vale o padrão da versão. As antigas ficam.
CREATE TABLE triagem (
    versao      INTEGER PRIMARY KEY AUTOINCREMENT,
    regras_json TEXT NOT NULL,             -- o conjunto inteiro: atualizar o Pauta não mexe nele
    base        INTEGER NOT NULL,          -- a versão do padrão que a casa já viu
    criada_por  TEXT NOT NULL REFERENCES pessoa(id),
    criada_em   TEXT NOT NULL,
    ativa       INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX triagem_ativa ON triagem (ativa) WHERE ativa = 1;

-- Roteiro passou a olhar só o dispositivo (R-204). O que já existia fica marcado até alguém salvar de
-- novo: se deixar de pedir por causa disso, aparece um aviso.
ALTER TABLE roteiro ADD COLUMN revisto INTEGER NOT NULL DEFAULT 1;
UPDATE roteiro SET revisto = 0;
