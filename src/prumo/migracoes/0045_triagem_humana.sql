ALTER TABLE pessoa ADD COLUMN triagem_humana INTEGER NOT NULL DEFAULT 0;
ALTER TABLE pessoa ADD COLUMN versao_triagem INTEGER NOT NULL DEFAULT 0;

CREATE TRIGGER retirar_triagem AFTER UPDATE OF ativo, papel ON pessoa
WHEN OLD.ativo <> NEW.ativo OR OLD.papel <> NEW.papel
BEGIN
    UPDATE pessoa SET triagem_humana=0, versao_triagem=versao_triagem+1 WHERE id=NEW.id;
END;
