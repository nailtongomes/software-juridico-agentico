#!/bin/sh
# O comando `pauta` dentro do contêiner. Alguns provedores entregam o disco em nome do root: acerta o
# dono e segue como o usuário `pauta`, também em `docker compose exec`.
set -e
umask 077  # banco, arquivos e cópias: só o Pauta lê
if [ "$(id -u)" = 0 ]; then
    for pasta in /dados /copias; do
        [ "$(stat -c %U "$pasta")" = pauta ] || chown -R pauta: "$pasta"
    done
    export HOME=/home/pauta
    exec setpriv --reuid=pauta --regid=pauta --init-groups /app/.venv/bin/pauta "$@"
fi
exec /app/.venv/bin/pauta "$@"
