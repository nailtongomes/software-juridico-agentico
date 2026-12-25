#!/usr/bin/env bash
# Instala o Pauta num servidor (VPS) com Ubuntu ou Debian: Docker, HTTPS, diário e cópia de segurança.
# Rodar de novo monta o que está na pasta (versão nova: instalar/atualizar.sh): faz uma cópia de segurança antes e não mexe nas configurações.
#
#   sudo bash instalar/servidor.sh
#   sudo bash instalar/servidor.sh --dominio pauta.silva.adv.br --escritorio "Silva Advogados" --socio "Ana Silva"
#   sudo bash instalar/servidor.sh --varios     vários escritórios num endereço só, cada um com o seu banco
set -euo pipefail

PASTA="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DOMINIO="" ESCRITORIO="" SOCIO="" VARIOS="" RESPONSAVEL="" CONTATO="" CONTAS=""
PEDIDOS=("$@")

passo() { printf '\n== %s\n' "$*"; }
aviso() { printf 'ATENÇÃO: %s\n' "$*"; }
parar() { printf '\nPAREI: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        --dominio) DOMINIO="${2:-}"; shift 2 || parar "Faltou o domínio." ;;
        --escritorio) ESCRITORIO="${2:-}"; shift 2 || parar "Faltou o nome do escritório." ;;
        --socio) SOCIO="${2:-}"; shift 2 || parar "Faltou o nome do sócio." ;;
        --varios) VARIOS=1; shift ;;
        --responsavel) RESPONSAVEL="${2:-}"; shift 2 || parar "Faltou quem hospeda." ;;
        --contato) CONTATO="${2:-}"; shift 2 || parar "Faltou o contato." ;;
        --contas) CONTAS="${2:-}"; shift 2 || parar "Faltou quantas contas." ;;
        -h | --help) sed -n '2,8s/^# \{0,1\}//p' "$0"; exit 0 ;;
        *) parar "Não conheço a opção $1." ;;
    esac
done

if [ "$(id -u)" != 0 ]; then
    command -v sudo >/dev/null || parar "Rode como root."
    exec sudo -- bash "$0" "${PEDIDOS[@]}"
fi
cd "$PASTA"

perguntar() { # variável, pergunta
    local resposta=""
    [ -n "${!1}" ] && return
    [ -t 0 ] || parar "Faltou responder: $2"
    read -r -p "$2 " resposta
    printf -v "$1" '%s' "$resposta"
}

# aspas simples: nem o compose nem o Python interpretam o que está dentro
entre_aspas() { printf "'%s'" "$(printf '%s' "$1" | tr -d '\r\n' | sed "s/'/’/g")"; }

ip_publico() {
    curl -4fsS -m 8 https://checkip.amazonaws.com 2>/dev/null | tr -d '[:space:]' || true
}

instalar_docker() {
    if docker compose version >/dev/null 2>&1; then return; fi
    passo "Instalando o Docker"
    # shellcheck disable=SC1091
    . /etc/os-release
    case "$ID" in ubuntu | debian) ;; *) parar "Este instalador é para Ubuntu ou Debian, e aqui é $ID." ;; esac
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq
    apt-get install -y -qq ca-certificates curl >/dev/null
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL "https://download.docker.com/linux/$ID/gpg" -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc]" \
        "https://download.docker.com/linux/$ID $VERSION_CODENAME stable" >/etc/apt/sources.list.d/docker.list
    apt-get update -qq
    apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin >/dev/null
    docker compose version >/dev/null || parar "O Docker não instalou direito."
}

porta_livre() {
    command -v ss >/dev/null || return 0
    local ocupada quem
    ocupada=$(ss -Hltnp "sport = :$1")
    [ -n "$ocupada" ] || return 0
    quem=$(sed -n 's/.*users:(("\([^"]*\)".*/\1/p;q' <<<"$ocupada")
    parar "A porta $1 já está em uso${quem:+ pelo programa “$quem”} neste servidor. O Pauta precisa da 80 e da 443."
}

configurar() {
    passo "Configuração"
    if [ -n "$VARIOS" ]; then
        perguntar RESPONSAVEL "Quem hospeda, como aparece nos termos (empresa ou pessoa):"
        perguntar CONTATO "Contato de quem hospeda (e-mail ou telefone):"
        perguntar CONTAS "Quantas contas o público cria sozinho (0: só por convite seu):"
        [ -n "$RESPONSAVEL" ] && [ -n "$CONTATO" ] || parar "Preciso de quem hospeda e do contato."
        [[ "$CONTAS" =~ ^[0-9]{1,5}$ ]] || parar "Quantas contas? Responda com um número, como 100."
    else
        perguntar ESCRITORIO "Nome do escritório:"
        perguntar SOCIO "Nome completo do primeiro sócio:"
        [ -n "$ESCRITORIO" ] && [ -n "$SOCIO" ] || parar "Preciso do nome do escritório e do sócio."
    fi
    if [ -z "$DOMINIO" ] && [ -t 0 ]; then
        echo "Endereço do Pauta, já apontando para este servidor. Exemplo: pauta.silva.adv.br"
        read -r -p "Endereço (vazio: um provisório, só para testar): " DOMINIO
    fi
    DOMINIO="${DOMINIO#https://}"
    DOMINIO="${DOMINIO%%/*}"
    local ip
    ip="$(ip_publico)"
    if [ -z "$DOMINIO" ]; then
        [ -n "$ip" ] || parar "Não descobri o IP deste servidor. Informe --dominio."
        DOMINIO="pauta.${ip//./-}.sslip.io"
        aviso "Endereço provisório: $DOMINIO. Troque pelo do escritório antes de pôr dados de clientes."
    fi
    [[ "$DOMINIO" =~ ^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$ ]] || parar "'$DOMINIO' não parece um endereço."
    if [ -n "$ip" ] && ! grep -q "^$ip " <<<"$(getent ahostsv4 "$DOMINIO")"; then
        aviso "$DOMINIO ainda não aponta para este servidor ($ip). No painel do domínio, crie um registro A."
    fi
    porta_livre 80
    porta_livre "${PAUTA_PORTA_HTTPS:-443}"
    (
        umask 077
        cat >.env <<FIM
# Criado por instalar/servidor.sh. Mais opções: .env.example
COMPOSE_PROFILES=https
PAUTA_DOMINIO=$DOMINIO
PAUTA_URL_PUBLICA=https://$DOMINIO
PAUTA_PORTA_HTTPS=${PAUTA_PORTA_HTTPS:-443}
FIM
        if [ -n "$VARIOS" ]; then
            cat >>.env <<FIM
PAUTA_ESCRITORIOS=/dados/escritorios
PAUTA_CONTAS=$((10#$CONTAS))
PAUTA_RESPONSAVEL=$(entre_aspas "$RESPONSAVEL")
PAUTA_CONTATO=$(entre_aspas "$CONTATO")
FIM
        else
            echo "PAUTA_ESCRITORIO=$(entre_aspas "$ESCRITORIO")" >>.env
        fi
    )
}

esperar_servidor() {
    for _ in $(seq 1 60); do
        docker compose exec -T pauta true 2>/dev/null &&
            [ "$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q pauta)")" = healthy ] && return
        sleep 2
    done
    docker compose logs --tail 30 pauta >&2
    parar "O Pauta não subiu. As linhas acima dizem por quê."
}

# ---------------------------------------------------------------- começo

[ "$(df -Pk "$PASTA" | awk 'NR==2 {print $4}')" -gt 3000000 ] || parar "Preciso de pelo menos 3 GB livres em disco."
instalar_docker

NOVO=""
if [ -f .env ]; then
    passo "O Pauta já está configurado aqui: vou atualizar"
    if [ -n "$(docker compose ps -q --status running pauta 2>/dev/null)" ]; then
        docker compose exec -T pauta pauta copiar || parar "A cópia de segurança falhou. Não atualizei nada."
    fi
else
    configurar
    NOVO=1
fi
# quem manda é o .env: na atualização ninguém repete a opção
VARIOS=""
if grep -Eq "^PAUTA_ESCRITORIOS=['\"]?[^'\"[:space:]]" .env; then VARIOS=1; fi

passo "Montando e ligando (a primeira vez leva alguns minutos)"
docker compose up -d --build --remove-orphans
esperar_servidor

if [ -n "$VARIOS" ]; then
    if [ -n "$NOVO" ]; then
        passo "A sua página de quem hospeda"
        docker compose exec -T pauta pauta mestre
    fi
elif ! grep -q ' socio ' <<<"$(docker compose exec -T pauta pauta equipe)"; then
    perguntar SOCIO "Nome completo do primeiro sócio:"
    passo "Primeiro sócio"
    docker compose exec -T pauta pauta comecar --nome "$SOCIO"
fi

passo "Conferindo"
docker compose exec -T pauta pauta copiar || true # se falhar, aparece na conferência
FIM="Quase pronto. Resolva o que está marcado com FALTA e confira de novo."
for tentativa in 1 2 3 4 5 6; do
    resultado="$(docker compose exec -T pauta pauta conferir)" && FIM="Pronto." && break
    [ "$tentativa" != 1 ] || echo "Esperando o certificado HTTPS, até um minuto..."
    [ "$tentativa" = 6 ] || sleep 10
done
printf '\n%s\n' "$resultado"

if [ -n "$VARIOS" ]; then
    cat <<FIM

$FIM Guarde estes comandos (rode dentro de $PASTA):
  docker compose exec pauta pauta conferir       o que falta
  docker compose exec pauta pauta mestre         o endereço da sua página
  docker compose exec pauta pauta escritorios    todos: plano, uso e o que falhou
  docker compose logs --tail 50                  o que aconteceu
  bash instalar/atualizar.sh                     atualizar

Antes de divulgar: docs/varios-escritorios.md, "Abrir ao público"
FIM
    exit 0
fi

cat <<FIM

$FIM Guarde estes comandos (rode dentro de $PASTA):
  docker compose exec pauta pauta conferir                    o que falta
  docker compose exec pauta pauta convite --pessoa "Nome"     convite novo
  docker compose logs --tail 50                               o que aconteceu
  docker compose exec pauta pauta ensaiar                     testa a volta da cópia
  bash instalar/atualizar.sh                                  atualizar

Até o primeiro dia de uso: docs/entrada-no-ar.md
FIM
