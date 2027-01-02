#!/usr/bin/env bash
# Atualiza o Prumo no servidor com Docker e volta sozinho se a versão nova não atender (D-413).
# Fica na mesma pasta do compose.yaml. Uso: bash atualizar.sh [--ver | --insistir]
#   --ver       só diz se há versão nova; não muda nada
#   --insistir  tenta de novo uma versão que já falhou aqui
set -euo pipefail
umask 077 # o registro de uma falha pode ter endereço de convite
cd "$(dirname "${BASH_SOURCE[0]}")"

MODO="${1:-}"
ESPERA="${PRUMO_ESPERA:-180}" # segundos até desistir da versão nova
FIRME="${PRUMO_FIRME:-20}"    # segundos seguidos atendendo para dar por boa
RECUSADA=.prumo-recusada
EM_USO=prumo:em-uso # sem um nome próprio, o Docker apaga a imagem atual quando baixa a nova

case "$MODO" in "" | --ver | --insistir) ;; *)
    echo "Não conheço $MODO. Uso: bash atualizar.sh [--ver | --insistir]" >&2
    exit 2
    ;;
esac
[ -f compose.yaml ] || {
    echo "Não achei o compose.yaml. Ponha este arquivo na pasta do Prumo." >&2
    exit 2
}
exec 9>.prumo-atualizando
flock -n 9 || {
    echo "Já há uma atualização em andamento." >&2
    exit 1
}

prumo() { docker compose exec -T prumo prumo "$@" </dev/null; }
versao_de() {
    docker run --rm --network none --entrypoint /app/.venv/bin/python "$1" \
        -c 'import prumo; print(prumo.__version__)' </dev/null
}
avisar() { # no celular ou no grupo, se PRUMO_AVISO_URL estiver ligado
    prumo avisar --texto "$1" >/dev/null 2>&1 || echo "(O aviso não saiu: PRUMO_AVISO_URL está vazio ou não respondeu.)"
}
atende() { # atende a versão pedida, por um tempo seguido
    local limite=$((SECONDS + ESPERA)) desde="" porta dito
    while [ "$SECONDS" -lt "$limite" ]; do
        porta=$(docker compose port prumo 8000 2>/dev/null) || porta=""
        if dito=$(curl -fsS --max-time 10 "http://$porta/saude" 2>/dev/null) &&
            [[ "$dito" == *"\"versao\":\"$1\""* ]]; then
            desde="${desde:-$SECONDS}"
            [ $((SECONDS - desde)) -ge "$FIRME" ] && return 0
        else
            desde=""
        fi
        sleep 2
    done
    return 1
}

caixa=$(docker compose ps -q prumo)
[ -n "$caixa" ] || {
    echo "O Prumo não está ligado. Ligue com: docker compose up -d" >&2
    exit 1
}
nome=$(docker inspect -f '{{.Config.Image}}' "$caixa")
antes=$(docker inspect -f '{{.Image}}' "$caixa")
if ! docker tag "$antes" "$EM_USO" 2>/dev/null; then # alguém já baixou a nova: busca a atual pelo número
    no_ar=$(curl -fsS --max-time 10 "http://$(docker compose port prumo 8000)/saude" |
        sed -n 's/.*"versao":"\([0-9.]*\)".*/\1/p') || no_ar=""
    if [ -z "$no_ar" ] || ! docker pull -q "${nome%:*}:$no_ar" >/dev/null; then
        echo "Não achei a imagem da versão em uso, e sem ela não há volta. Nada mudou." >&2
        exit 1
    fi
    docker tag "${nome%:*}:$no_ar" "$EM_USO"
fi
docker compose pull -q prumo
nova=$(docker image inspect -f '{{.Id}}' "$nome")
if [ "$nova" = "$antes" ]; then
    echo "Nada a fazer: é a versão $(versao_de "$EM_USO")."
    exit 0
fi
de=$(versao_de "$EM_USO")
para=$(versao_de "$nome")

if [ "$MODO" = --ver ]; then
    echo "Há versão nova: $para. Aqui está a $de."
    exit 0
fi
if [ "$MODO" != --insistir ] && [ "$(cat "$RECUSADA" 2>/dev/null)" = "$nova" ]; then
    echo "A $para já falhou aqui, e a $de continua no ar. Para tentar de novo: bash atualizar.sh --insistir"
    docker tag "$EM_USO" "$nome" # um "docker compose up -d" não pode trazer a que falhou
    exit 0
fi

echo "Cópia de segurança antes de mudar…"
if ! prumo copiar; then
    docker tag "$EM_USO" "$nome"
    avisar "Prumo: a atualização para a $para não começou, porque a cópia de segurança falhou. Continua na $de."
    echo "A cópia falhou. Nada mudou: continua a $de." >&2
    exit 1
fi

echo "Da $de para a $para…"
if docker compose up -d --no-deps prumo && atende "$para"; then
    rm -f "$RECUSADA"
    docker tag "$EM_USO" prumo:anterior
    echo "Pronto: a $para está no ar e atendendo."
    exit 0
fi

registro="prumo-falha-$para.log"
docker compose logs --no-color --tail 200 prumo >"$registro" 2>&1 || true
echo "A $para não atendeu. Voltando para a $de…" >&2
echo "$nova" >"$RECUSADA"
docker tag "$EM_USO" "$nome"
if docker compose up -d --no-deps prumo && atende "$de"; then
    avisar "Prumo: a atualização para a $para falhou, e a $de voltou ao ar. O motivo está em $registro, no servidor."
    echo "A $de voltou ao ar, com os dados. O motivo está em $registro." >&2
    exit 1
fi
echo "ATENÇÃO: a $de também não atendeu. Veja $registro e rode: docker compose logs --tail 50 prumo" >&2
exit 3
