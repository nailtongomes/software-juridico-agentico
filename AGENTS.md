# Diretriz para agentes que desenvolvem o Prumo

Antes de propor uma funcionalidade, leia [o que entra e o que fica de fora](docs/principios.md#o-que-entra-e-o-que-fica-de-fora). Aplique a mesma diretriz ao painel, à API, ao MCP e às rotinas do servidor.

O Prumo é a memória jurídica compartilhada e a controladoria de pessoas e agentes. Preserve vínculos entre publicações, clientes, processos e prazos, continuidade, autoria, permissões, revisão e prova de cumprimento.

- Mantenha WhatsApp, caixa de e-mail, CRM, gestão financeira, timesheet, armazenamento de arquivos e execução de modelos ou subagentes fora do núcleo. Uma função popular ou barata de implementar continua sujeita a essa regra.
- Para uma necessidade específica, oriente o agente do cliente a usar a ferramenta existente, criar um miniapp ou desenvolver uma extensão de navegador no ambiente do escritório. Comece pelo [guia de trabalho externo](src/prumo/paginas/externos.md) e pela [receita de miniapp](src/prumo/receitas/miniapp.md).
- Antes de acrescentar uma rota ou campo, identifique qual decisão, compromisso ou evidência precisa sobreviver à troca de pessoa, agente ou aplicativo. Reutilize os contratos existentes. Se houver uma lacuna, proponha a menor operação geral que a resolva, com teste de autorização e sigilo.
- Ao revisar um PR de funcionalidade, explique o que o escritório precisa preservar, o que a extensão faz e se seria suficiente atualizar uma receita. Não interprete um pedido de integração como autorização para incorporar o produto externo.
