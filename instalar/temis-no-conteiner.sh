#!/bin/sh
# O comando `temis` dentro do contêiner. Alguns provedores entregam o disco em nome do root: acerta o
# dono e segue como o usuário `temis`, também em `docker compose exec`.
set -e
umask 077  # banco, arquivos e cópias: só o Têmis lê
if [ "$(id -u)" = 0 ]; then
    for pasta in /dados /copias; do
        [ "$(stat -c %U "$pasta")" = temis ] || chown -R temis: "$pasta"
    done
    export HOME=/home/temis
    exec setpriv --reuid=temis --regid=temis --init-groups /app/.venv/bin/temis "$@"
fi
exec /app/.venv/bin/temis "$@"
