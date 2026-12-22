# Piloto: do sistema antigo ao Pauta

O caminho até o primeiro dia está em [entrada-no-ar.md](entrada-no-ar.md). Aqui: o dia a dia, o que medir e as
cópias de segurança.

Para 3 a 10 pessoas. Os dois sistemas andam juntos por 2 a 4 semanas; o antigo só sai quando os números
baterem.

## Antes do primeiro dia

| O quê | Como | Pronto quando |
|---|---|---|
| Servidor com HTTPS | [instalacao.md](instalacao.md) | `pauta conferir` não mostra FALTA |
| Diário | um computador do escritório lendo: [instalacao.md](instalacao.md#o-diário) | aparece uma publicação que vocês já conhecem |
| Cópia de segurança | `docker compose exec pauta pauta copiar` | diz "Cópia pronta e conferida" |
| Cópia fora do servidor | seção abaixo | o aviso some do Painel |
| **Ensaio de volta** | `docker compose exec pauta pauta ensaiar` | diz "volta inteira" |
| Equipe, papéis e OABs | "me ajuda a montar o escritório" | todos "Conectado" na tela Equipe |
| Carteira | "trazer os dados do outro sistema" | os totais batem com o sistema antigo |

Não comece sem o ensaio de volta. Cópia que ninguém testou não é cópia.

## O primeiro dia

1. **Cedo.** A controladoria abre **Chegou** e dá destino a cada publicação. Outra pessoa confere a data.
2. **Manhã.** Cada um pergunta à IA: "o que tem para mim?". Quem não quiser conversar abre o link pessoal.
3. **Trabalho.** "Vamos fazer o prazo X": a IA lê, minuta, e outra pessoa confere.
4. **Protocolo.** No site do tribunal, como sempre. O comprovante encerra o prazo.
5. **Fim do dia.** O sócio olha o **Painel** por dois minutos e pergunta: o que ficou só no sistema antigo?

Prazo e agenda continuam **também** no sistema antigo até a decisão final.

## O que medir

Os três primeiros estão no Painel, nos últimos 7 dias.

| Medida | Meta em 2 semanas | Se não chegar |
|---|---|---|
| Publicações com destino em até 1 dia | todas | ver quem é o controlador e quem cobre a falta dele |
| Prazos cumpridos antes do último dia | 8 em cada 10 | olhar a data interna e a carga de cada um |
| Prazos perdidos | nenhum | parar e entender antes de seguir |
| Publicações que só um dos sistemas achou | nenhuma | comparar toda sexta e anotar o motivo |
| Pessoas que usaram na semana | todas | conversar uma a uma; ver "usou" na tela Equipe |

**Decisão:** duas semanas seguidas sem publicação perdida e sem prazo que só o sistema antigo tinha. Aí o
antigo fica só para consulta. Se não der, a exportação leva tudo embora.

## Onde costuma haver resistência

| O que se ouve | O que fazer |
|---|---|
| "Mais um sistema para alimentar" | nas primeiras semanas, só a controladoria lança; os outros recebem |
| "Não confio na IA com prazo" | mostrar que a conta aparece inteira e que outra pessoa confere |
| "O painel é para vigiar a gente" | dizer antes: mostra trabalho parado e quem está cheio; não mede horas nem uso |
| "Prefiro meu calendário" | Agenda → "Ver a agenda no calendário do celular" |

## Cópia de segurança

O serviço `copia` roda todo dia às 2h (`PAUTA_COPIA_HORA`): copia o banco e os arquivos novos, abre a
cópia e confere. Ficam 14 diárias, 8 semanais e 12 mensais. Se passar de um dia e meio sem cópia boa, os
sócios e a controladoria veem o alerta.

### Fora do servidor

Escolha um destino que o [rclone](https://rclone.org) aceite (Google Drive, S3, Backblaze B2) e crie dois
destinos na configuração: o do serviço e, por cima, um do tipo `crypt` chamado `pauta`. Assim a cópia sai
cifrada. **Guarde a senha do `crypt` fora do servidor**: sem ela, a cópia não abre.

```bash
docker compose --profile fora run --rm --entrypoint rclone fora config
```

```bash
docker compose --profile fora up -d
```

### Ensaio de volta

Não toca no banco em uso: abre a cópia mais nova à parte, confere cada arquivo e apaga o ensaio.

```bash
docker compose exec pauta pauta ensaiar
```

Para voltar de verdade, pare os serviços, **mova** o banco
quebrado para outro nome e rode `pauta restaurar` com o caminho de sempre.

## Levar tudo embora

```bash
docker compose exec pauta pauta exportar --para /dados/escritorio.zip
```

Uma planilha por tipo (abre no Excel), tudo em JSON e os arquivos. Inclui casos sigilosos e dados de
clientes: guarde e apague com cuidado.
