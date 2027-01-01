# Manutenção e personalização do Prumo

## Onde mexer

O risco mais imediato é uma preferência de um escritório mudar o trabalho de outro ou alterar uma regra de prazo. Antes de adicionar uma opção, defina quem pode alterá-la, onde ela fica e o que acontece quando está ausente. Mantenha a instalação sem personalizações como referência nos testes.

| Mudança | Ponto de entrada | O que proteger |
| --- | --- | --- |
| Campos de formulários | `formularios_web.py` | Validar na entrada. As permissões e a decisão de gravar pertencem ao serviço. |
| Aparência das páginas | `paginas_web.py`, `telas/`, `estatico/` | Produção e demonstração compartilham a renderização. O contexto da requisição leva os dados do escritório. |
| Rotas | Grupos `_rotas_*` em `web.py` | Manter escopo do link, autenticação, ordem das rotas e respostas sem cache. |
| Fluxos personalizados | `passos_fluxo.py` valida e apresenta. `fluxos.py` ensaia, salva e executa. | Manter a prévia, o limite de passos, a identidade de quem executa e a conferência humana. |
| Respostas aos agentes | `markdown_base.py`, `markdown_fluxos.py`, `markdown_importacao.py` e `markdown_relatorios.py` | Preservar avisos de conteúdo externo, máscaras e limites. `markdown.py` mantém as chamadas existentes. |
| Timbre e tipografia de peças | `escritorios.config_de` e `minuta.montar` | A instalação com vários escritórios usa o arquivo local `modelo.docx` de cada pasta. A ausência usa o padrão do Prumo. Ver [instalação](varios-escritorios.md). |

## O que mudou na 2.59.0

A referência é o commit `5d53f9a` (2.58.0). As contagens incluem comentários e linhas em branco. O tamanho de uma função inclui as definições aninhadas. São indicadores para localizar riscos, sem limite obrigatório para aprovação.

| Unidade | Antes | Depois | Resultado |
| --- | ---: | ---: | --- |
| `web.py` | 2.384 | 1.338 | 42 modelos de entrada separados da apresentação e das rotas |
| `rotas_web` | 1.086 | 11 | Oito grupos de registro, o maior com 191 linhas. As 111 rotas mantiveram ordem, métodos, caminhos e parâmetros. |
| `markdown.py` | 2.993 | 2.397 | Respostas especializadas podem mudar sem editar a montagem da conversa inicial |
| `fluxos.py` | 1.055 | 873 | Uma validação compartilhada entre ensaio e gravação |
| Módulos Python com mais de mil linhas | 11 | 10 | Permanecem dez candidatos a revisão |

Os módulos Python de produção passaram de 149 para 156 e de 60.022 para 60.226 linhas. A separação acrescentou declarações, importações e validações. Para repetir o levantamento, rode `uv run python scripts/manutencao.py`. O script analisa o código local sem iniciar o serviço. A contagem de importadores considera referências estáticas diretas nos módulos de produção. Não mede chamadas em execução.

**Correção de prazos internos.** Em um passo, `antes_do_fatal: 0` mantém o vínculo com a data fatal. `dias: 0` não acrescenta dias e segue o calendário útil do fluxo. O filtro antigo confundia zero com falso. Valores como `"false"` em opções booleanas e `false` em campos numéricos são recusados. Revise os fluxos antigos que precisavam de zero e simule antes de salvá-los de novo. O valor descartado não pode ser deduzido com segurança. Nenhum fluxo ou prazo anterior foi reescrito.

**Geração de documentos.** Cada documento consulta uma vez os nomes de seus estilos. A mediana local de cinco gerações de 300 parágrafos passou de 409 para 115 ms. A amostra repetiu 75 vezes um parágrafo com ênfase, um item, uma citação e um título, sem timbre. É uma medição de geração do DOCX em memória. O tempo de rede e o de abertura no Word ficam fora da medida.

## Dívidas e ordem sugerida

O número entre parênteses é a quantidade de commits que tocaram o arquivo nos 50 commits até a referência. Reproduza com `git log -50 --format= --name-only 5d53f9a`. História curta e tamanho ajudam a priorizar. A consequência de uma falha pesa mais.

| Quando tratar | Risco observado | Próxima mudança e critério de conclusão |
| --- | --- | --- |
| Antes de expor marca por escritório | Jinja tem globais compartilhadas. A mesa guarda preferências no navegador por perfil. | Testar dois escritórios no mesmo navegador, perfis alternados, valores antigos e retorno ao padrão. |
| Antes de ampliar workflows | `caderno.py` tem 2.076 linhas (11) e 57 importadores diretos. Registro e alteração concentram vínculos, permissões e eventos. | Criar testes de caracterização para incluir e editar a mesma entidade. Extrair validadores puros por entidade, mantendo a escrita e os eventos na mesma transação. Uma falha no último passo precisa desfazer tudo. |
| Antes de ampliar atuação autônoma | `trabalho.py` tem 1.957 linhas (17). `chegou.py` tem 1.410 (11). A triagem, a entrega e a revisão têm efeitos jurídicos diferentes. | Isolar a decisão de transição da persistência. Repetir envio concorrente, perda de acesso e devolução. Aprovar minuta deve manter o prazo judicial aberto. |
| Antes de importar configurações | `importacao.py` tem 2.011 linhas (10). Misturar prévia e gravação dificulta a reversão. | Separar validação de leitura e aplicação. Testar arquivos inválidos, campos desconhecidos, reenvio, cancelamento e restauração da versão anterior. |
| Antes de adicionar ferramentas | `criar_mcp` ocupa 766 linhas em `servidor_mcp.py` (19). `markdown.py` mudou em 21 commits. | Agrupar ferramentas por domínio e mover as respostas restantes aos poucos. Verificar a [matriz de canais](canais.md), as ferramentas visíveis por papel e `test_mcp_enxuto`. |
| Antes do piloto com várias organizações | Na rodada anterior houve aviso intermitente do Pydantic ao abrir escritórios em paralelo. A causa segue em investigação. | Repetir `test_muita_gente_ao_mesmo_tempo_abre_um_app_so` com avisos de atributo inválido tratados como erro. Comparar a montagem de rotas e verificar isolamento de cada requisição. |

## Como estender com segurança

Estas são decisões propostas para as próximas extensões. Esta versão não inclui editor de identidade visual nem instalação de plugins.

1. **Base e sobrescritas.** Mantenha uma base versionada. Guarde no banco do escritório apenas as opções que ele alterou. Aplique preferências pessoais somente em campos permitidos. Restaurar o padrão remove a sobrescrita. Mostre o valor efetivo e a origem na prévia.
2. **Limites por escritório.** Resolva o escritório pela sessão e pelo banco já autorizado. Use um objeto de configuração por requisição. Não coloque logotipo, credenciais, permissões ou tipografia nas globais do Jinja. Identifique caches pelo escritório e pela versão, além da pessoa quando necessário.
3. **Identidade visual.** Comece por fontes locais aprovadas e uma imagem com tipo, dimensões e tamanho verificados. Rejeite código, URLs arbitrárias, HTML, CSS livre e SVG ativo. A marca da interface e o timbre de um documento devem poder mudar separadamente. O DOCX instalado hoje é um arquivo de administração confiável. Um futuro upload precisa de validação própria.
4. **Fluxos declarativos.** Aceite gatilhos e ações conhecidos, com limites de volume e checagem de permissões também na execução. Scripts e integrações ficam no agente externo. Personalização não pode conceder acesso, eliminar revisão, protocolar ou alterar a trilha de auditoria.
5. **Evolução e reversão.** Ao salvar uma mudança compartilhada, exigir autorização, versão esperada, prévia e histórico. Simular em cópia, testar restauração e definir o efeito sobre trabalhos em curso. Aplicar mudanças novas a trabalhos futuros por padrão. Preservar a versão usada em documentos já aprovados é uma dívida, pois o Word atual é reconstruído com o modelo disponível na hora de baixar.

Para cada extensão, valide o padrão sem configuração, dois escritórios com escolhas opostas, uma tentativa sem permissão e a volta ao padrão. Repita os casos nos canais envolvidos. A referência de piloto continua em [entrada no ar](entrada-no-ar.md).


## Mesa modular em 2.60.0

O navegador carrega `estacao.js` como módulo nativo. Ele monta a mesa, coordena eventos e atualizações. Os módulos irmãos em `src/prumo/estatico` separam as responsabilidades.

- `estacao-dados.js` troca os índices a cada resposta aceita. As importações acompanham a atualização.
- `estacao-filas.js` renderiza listas, filtros e contagens. `estacao-formato.js` reúne escape e apresentação.
- `estacao-editor.js` mantém rascunho, modelos e estimativas mesmo ao trocar de fila. `estacao-equipe.js` organiza equipe e sigilo.
- `estacao-preferencias.js` preserva as chaves por perfil. Reservar o armazenamento local para preferências visuais. Permissões continuam no servidor.

Publicar todos os arquivos juntos. Exercitar filas e distribuição com os testes de navegador de `scripts/telas.py`. Evitar importar o ponto de entrada nos módulos filhos.
