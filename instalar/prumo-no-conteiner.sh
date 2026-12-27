#!/bin/sh
# O comando `prumo` dentro do contêiner. Alguns provedores entregam o disco em nome do root: acerta o
# dono e segue como o usuário `prumo`, também em `docker compose exec`.
set -e
umask 077  # banco, arquivos e cópias: só o Prumo lê
if [ "$(id -u)" = 0 ]; then
    for pasta in /dados /copias; do
        [ "$(stat -c %U "$pasta")" = prumo ] || chown -R prumo: "$pasta"
    done
    export HOME=/home/prumo
    exec setpriv --reuid=prumo --regid=prumo --init-groups /app/.venv/bin/prumo "$@"
fi
exec /app/.venv/bin/prumo "$@"
