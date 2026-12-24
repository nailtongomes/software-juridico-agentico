-- Em quais ferramentas as IAs erram (R-240). Só contagem por dia: nem o que foi pedido, nem quem.

CREATE TABLE uso_mcp (
    dia        TEXT NOT NULL,
    programa   TEXT NOT NULL,              -- o aplicativo conectado: Claude, ChatGPT…
    ferramenta TEXT NOT NULL,
    resultado  TEXT NOT NULL,              -- certa | parametro | desconhecida | falhou | código do ErroPauta
    vezes      INTEGER NOT NULL,
    PRIMARY KEY (dia, programa, ferramenta, resultado)
);
