-- O pedido a quem faz o Pauta tem para onde ir e tem resposta (R-287, R-288).
ALTER TABLE chamado ADD COLUMN destino TEXT;          -- mestre ou github; vazio: ainda não saiu
ALTER TABLE chamado ADD COLUMN andamento TEXT;        -- vou_fazer, nao_vou, pronto
ALTER TABLE chamado ADD COLUMN resposta TEXT;
ALTER TABLE chamado ADD COLUMN na_versao TEXT;
ALTER TABLE chamado ADD COLUMN respondido_em TEXT;
ALTER TABLE chamado ADD COLUMN visto_em TEXT;         -- quem pediu já viu a resposta
