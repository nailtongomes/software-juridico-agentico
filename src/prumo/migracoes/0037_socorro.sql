-- O banco teve defeito e se consertou (R-413): todos precisam saber o que pode ter ficado para trás.
CREATE TABLE socorro (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    quando   TEXT NOT NULL,
    copia_de TEXT NOT NULL,   -- a hora da cópia que voltou
    guardado TEXT NOT NULL    -- o nome do arquivo com defeito, que fica ao lado do banco
);
