-- Quando alguém do escritório entrou pela primeira vez. As chaves velhas são apagadas com o tempo; sem
-- isto, um escritório parado há meses pareceria nunca usado, e aceitaria convite de fora (R-292).
ALTER TABLE casa ADD COLUMN entrou_em TEXT;
UPDATE casa SET entrou_em = (SELECT min(quando) FROM evento WHERE acao = 'conectou a IA');
