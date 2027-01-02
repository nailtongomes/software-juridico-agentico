#!/usr/bin/env bash
# Ensaia o atualizar.sh com contêineres de verdade: a versão boa entra; a que não sobe e a que sobe
# doente voltam sozinhas, com os dados. Uso: bash tests/instalacao/ensaio_atualizar.sh prumo:ensaio
set -euo pipefail
base="${1:?diga a imagem do Prumo a ensaiar}"
raiz=$(cd "$(dirname "$0")/../.." && pwd)
pasta=$(mktemp -d)
casa=localhost:5099/prumo
de_fora=127.0.0.1:5099/prumo # o mesmo registro, por outro nome: publicar não mexe no que está aqui
export COMPOSE_PROJECT_NAME=ensaio-atualizar PRUMO_PORTA=8099 PRUMO_ESPERA=45 PRUMO_FIRME=4

limpar() {
    (cd "$pasta" && docker compose down -v) >/dev/null 2>&1 || true
    docker rm -f ensaio-registro >/dev/null 2>&1 || true
    docker images -q --filter "reference=*/prumo:*" --format "{{.Repository}}:{{.Tag}}" | grep -F :5099/ |
        xargs -r docker rmi -f >/dev/null 2>&1 || true
    rm -rf "$pasta"
}
trap limpar EXIT

publicar() { # número, e o que estragar nela
    # shellcheck disable=SC2016
    printf 'FROM %s\nRUN f=$(/app/.venv/bin/python -c "import prumo; print(prumo.__file__)") && sed -i "s/^__version__ = .*/__version__ = \\"%s\\"/" $f\n%s\n' \
        "$base" "$1" "${2:-}" | docker build -q -t "$de_fora:$1" -t "$de_fora:latest" - >/dev/null
    docker push -q "$de_fora:$1" >/dev/null
    docker push -q "$de_fora:latest" >/dev/null
}
no_ar() { curl -fsS "localhost:$PRUMO_PORTA/saude" | grep -F "\"versao\":\"$1\"" >/dev/null || {
    echo "FALHOU: esperava a $1 no ar, e veio $(curl -sS "localhost:$PRUMO_PORTA/saude")"
    exit 1
}; }
da_equipe() { docker compose exec -T prumo prumo equipe </dev/null | grep -F "Ana Conceição" >/dev/null; }
rodar() { # código que se espera, e as opções
    local quer=$1 veio=0
    shift
    bash atualizar.sh "$@" || veio=$?
    [ "$veio" = "$quer" ] || {
        echo "FALHOU: saiu com $veio, e esperava $quer"
        exit 1
    }
}

docker run -d --name ensaio-registro -p 127.0.0.1:5099:5000 registry:2 >/dev/null
cp "$raiz/compose.yaml" "$raiz/instalar/atualizar.sh" "$pasta"
cd "$pasta"
printf 'services:\n  prumo:\n    image: %s:latest\n' "$casa" >compose.override.yaml
printf "PRUMO_ESCRITORIO='Silva'\nPRUMO_PRIMEIRO_SOCIO='Ana Conceição'\n" >.env

publicar 90.0.0
docker compose up -d --wait --pull always || { docker compose logs --tail 40; docker inspect -f "{{json .State.Health}}" "$(docker compose ps -q prumo)"; exit 1; }
echo "== nada novo"
rodar 0
no_ar 90.0.0

echo "== a boa entra"
publicar 90.0.1
rodar 0 --ver | grep 90.0.1
no_ar 90.0.0
rodar 0
no_ar 90.0.1
da_equipe

echo "== a que não sobe volta sozinha"
publicar 90.0.2 'CMD ["sh", "-c", "echo estragada; exit 1"]'
rodar 1
no_ar 90.0.1
da_equipe
grep -q estragada prumo-falha-90.0.2.log
rodar 0 # não insiste na que já falhou
no_ar 90.0.1
docker compose up -d --wait # nem um "up" à mão a traz de volta
no_ar 90.0.1

echo "== sem cópia, não começa"
publicar 90.0.3
docker compose exec -T -u root prumo sh -c 'mv /app/.venv/bin/prumo /app/.venv/bin/guardado'
rodar 1
no_ar 90.0.1
docker compose exec -T -u root prumo sh -c 'mv /app/.venv/bin/guardado /app/.venv/bin/prumo'

echo "== a que sobe e não atende também volta"
publicar 90.0.4 'CMD ["python3", "-m", "http.server", "8000"]'
rodar 1
no_ar 90.0.1

echo "== o conserto entra"
publicar 90.0.5
docker compose pull -q # baixaram à mão antes: a imagem em uso sumiu daqui
rodar 0
no_ar 90.0.5
da_equipe
[ ! -e .prumo-recusada ]
echo "Tudo certo."
