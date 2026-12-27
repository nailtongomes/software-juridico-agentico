-- O boletim lê o histórico de um dia (R-397): sem índice, leria o histórico inteiro a cada abertura.
CREATE INDEX IF NOT EXISTS evento_quando ON evento (quando);
