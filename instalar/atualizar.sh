#!/usr/bin/env bash
# Põe a versão publicada mais nova, ou a que você disser. Faz cópia de segurança antes.
#
#   bash instalar/atualizar.sh            a mais nova
#   bash instalar/atualizar.sh v1.0.0     esta (serve para voltar)
#   bash instalar/atualizar.sh --lista    as que existem
set -euo pipefail

parar() { printf '\nPAREI: %s\n' "$*" >&2; exit 1; }

# tudo numa função: o git troca este arquivo enquanto ele roda
principal() {
    cd "$(dirname "${BASH_SOURCE[0]}")/.."
    git fetch --quiet --tags --force origin || parar "Não consegui falar com o GitHub. Nada mudou."
    local versao="${1:-}" existem
    existem="$(git tag --list 'v[0-9]*' --sort=-version:refname | grep -v -- '-' || true)"
    if [ "$versao" = "--lista" ]; then
        printf '%s\n' "${existem:-Nenhuma versão publicada ainda.}"
        return
    fi
    versao="${versao:-$(head -n 1 <<<"$existem")}"
    [ -n "$versao" ] || parar "Ainda não há versão publicada. Nada mudou."
    git rev-parse --quiet --verify "refs/tags/$versao" >/dev/null \
        || parar "Não conheço a versão $versao. Nada mudou. As que existem: bash instalar/atualizar.sh --lista"
    git diff --quiet HEAD -- || parar "Há arquivo do Pauta mudado à mão nesta pasta. Nada mudou. Veja com: git status"
    printf '\n== Pauta %s\n' "$versao"
    git -c advice.detachedHead=false checkout --quiet "$versao"
    exec bash instalar/servidor.sh
}

principal "$@"
