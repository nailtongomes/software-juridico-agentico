-- Mudança grande espera 48 horas, e quem é atingido pode segurar (R-387).
CREATE TABLE espera (
    id           TEXT PRIMARY KEY,
    ato          TEXT NOT NULL,               -- equipe | saida | passar | sigilo | dados | serie
    alvo         TEXT NOT NULL,               -- a pessoa, a nota ou quem pediu
    frase        TEXT NOT NULL,               -- "tirar Nilo Reis da equipe"
    fora         TEXT NOT NULL,               -- o mesmo, como pode ir num e-mail (R-199)
    dados        TEXT NOT NULL DEFAULT '{}',  -- o que fazer quando a contagem acabar
    quem         TEXT NOT NULL,               -- quem pode segurar ou liberar: escolhido no começo
    pedido_por   TEXT NOT NULL REFERENCES pessoa(id),
    papel        TEXT NOT NULL,               -- o de quem pediu: mudou no meio, o pedido cai
    via          TEXT NOT NULL,
    agente       TEXT,
    criada_em    TEXT NOT NULL,
    vale_em      TEXT NOT NULL,
    situacao     TEXT NOT NULL DEFAULT 'contando'
                 CHECK (situacao IN ('contando', 'segurada', 'desistiu', 'feita', 'falhou')),
    decidida_por TEXT REFERENCES pessoa(id),  -- vazio: a contagem chegou ao fim
    decidida_em  TEXT,
    motivo       TEXT
);
CREATE INDEX espera_situacao ON espera (situacao, vale_em);
CREATE UNIQUE INDEX espera_uma ON espera (ato, alvo, pedido_por) WHERE situacao = 'contando';

-- O que mexeram com a pessoa e não é de uma nota: papel, OAB, e-mail, acesso (R-390, R-391).
CREATE TABLE recado (
    id         TEXT PRIMARY KEY,
    pessoa_id  TEXT NOT NULL REFERENCES pessoa(id),
    texto      TEXT NOT NULL,
    fora       TEXT NOT NULL DEFAULT '',      -- o que vai no e-mail, se for diferente
    por        TEXT REFERENCES pessoa(id),
    quando     TEXT NOT NULL,
    urgente    INTEGER NOT NULL DEFAULT 0,
    evento_id  INTEGER NOT NULL,              -- a linha do histórico: o `cursor` anda por ela
    visto_em   TEXT,
    acesso     TEXT,                          -- a conexão que "não fui eu" corta
    para_email TEXT,                          -- vai a este endereço, tenha ou não ligado os avisos
    volta      TEXT,                          -- o e-mail de antes, que o link do e-mail devolve
    volta_ate  TEXT,                          -- até quando dá para voltar pelo e-mail
    enviado_em TEXT,
    falhas     INTEGER NOT NULL DEFAULT 0,
    tentar_em  TEXT
);
CREATE INDEX recado_pessoa ON recado (pessoa_id, visto_em);
CREATE INDEX recado_carta ON recado (tentar_em) WHERE para_email IS NOT NULL AND enviado_em IS NULL;

-- O histórico só cresce. Nem o próprio programa muda ou apaga uma linha (R-393).
CREATE TRIGGER evento_nao_muda BEFORE UPDATE ON evento
BEGIN
    SELECT RAISE(ABORT, 'O histórico não muda.');
END;
CREATE TRIGGER evento_nao_sai BEFORE DELETE ON evento
BEGIN
    SELECT RAISE(ABORT, 'O histórico não se apaga.');
END;
