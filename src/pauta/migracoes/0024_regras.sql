-- O roteiro passa a se chamar regra: "quando chegar X, peça Y" (R-137, R-260).
ALTER TABLE roteiro DROP COLUMN revisto;
ALTER TABLE roteiro RENAME COLUMN padrao TO quando;
ALTER TABLE roteiro RENAME TO regra;
ALTER TABLE roteiro_disparo RENAME COLUMN roteiro_id TO regra_id;
ALTER TABLE roteiro_disparo RENAME TO regra_disparo;
