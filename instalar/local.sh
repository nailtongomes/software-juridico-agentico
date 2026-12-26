#!/usr/bin/env bash
# A parte de instalar/windows.cmd que roda no Linux do Windows (WSL). Quem instala abre o windows.cmd.
# Fica tudo em ~/pauta. Rodar de novo atualiza: copia os dados antes e não mexe nas configurações.
#
#   bash instalar/local.sh [--copias PASTA] [--escritorio "Silva Advogados"] [--socio "Ana Silva"]
set -euo pipefail

ORIGEM="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CASA="${PAUTA_CASA:-$HOME/pauta}"
PORTA=8000
COPIAS="" ESCRITORIO="" SOCIO=""

passo() { printf '\n== %s\n' "$*"; }
parar() { printf '\nPAREI: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        --copias) COPIAS="${2:-}"; shift 2 || parar "Faltou a pasta das cópias." ;;
        --escritorio) ESCRITORIO="${2:-}"; shift 2 || parar "Faltou o nome do escritório." ;;
        --socio) SOCIO="${2:-}"; shift 2 || parar "Faltou o nome do sócio." ;;
        -h | --help) sed -n '2,5s/^# \{0,1\}//p' "$0"; exit 0 ;;
        *) parar "Não conheço a opção $1." ;;
    esac
done

[ "$(id -u)" != 0 ] || parar "Rode com o seu usuário, sem sudo."
command -v curl >/dev/null || parar "Falta o curl. Rode: sudo apt install curl"
case "$CASA" in /mnt/*) parar "O banco não pode ficar no disco do Windows. Use uma pasta do Linux." ;; esac
if curl -fsS -m 3 "http://localhost:$PORTA/saude" >/dev/null 2>&1; then
    parar "O Pauta está ligado. Feche a janela dele e rode de novo."
fi

perguntar() { # variável, pergunta
    local resposta=""
    [ -n "${!1}" ] && return
    [ -t 0 ] || parar "Faltou responder: $2"
    read -r -p "$2 " resposta
    [ -n "$resposta" ] || parar "Preciso dessa resposta para continuar."
    printf -v "$1" '%s' "$resposta"
}
entre_aspas() { printf "'%s'" "$(printf '%s' "$1" | tr -d '\r\n' | sed "s/'/’/g")"; }

umask 077
mkdir -p "$CASA"

if ! command -v uv >/dev/null && [ ! -x "$HOME/.local/bin/uv" ]; then
    passo "Instalando o uv, que traz o Python certo"
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"
command -v uv >/dev/null || parar "O uv não instalou. Veja a conexão com a internet."

if [ ! -f "$CASA/.env" ]; then
    passo "Configuração"
    perguntar ESCRITORIO "Nome do escritório:"
    perguntar SOCIO "Nome completo do primeiro sócio:"
    cat >"$CASA/.env.novo" <<FIM
# Criado por instalar/local.sh. Mais opções: programa/.env.example
PAUTA_ESCRITORIO=$(entre_aspas "$ESCRITORIO")
PAUTA_URL_PUBLICA=http://localhost:$PORTA
PAUTA_BANCO=$(entre_aspas "$CASA/dados/pauta.db")
PAUTA_COPIAS=$(entre_aspas "${COPIAS:-$CASA/copias}")
FIM
    mv "$CASA/.env.novo" "$CASA/.env"
elif [ -f "$CASA/dados/pauta.db" ]; then
    passo "O Pauta já existe aqui: cópia de segurança antes de atualizar"
    "$CASA/pauta" copiar || parar "A cópia falhou. Não atualizei nada."
fi

passo "Instalando o programa"
NOVO="$CASA/programa.novo"
rm -rf "$NOVO"
mkdir "$NOVO"
# só o programa: nada de dados, senhas ou ambiente de quem baixou
tar -C "$ORIGEM" -cf - pyproject.toml uv.lock README.md LICENSE .env.example src | tar -C "$NOVO" -xf -
(cd "$NOVO" && UV_PROJECT_ENVIRONMENT="$CASA/ambiente" uv sync --quiet --frozen --no-dev --no-editable)
rm -rf "$CASA/programa"
mv "$NOVO" "$CASA/programa"

cat >"$CASA/pauta" <<'FIM'
#!/usr/bin/env bash
# o comando do Pauta neste computador; exemplo: ~/pauta/pauta conferir
export PAUTA_COMANDO=~/pauta/pauta
cd "$(dirname "$(readlink -f "$0")")" && exec ambiente/bin/pauta "$@"
FIM
chmod 700 "$CASA/pauta"

if ! grep -q ' socio ' <<<"$("$CASA/pauta" equipe)"; then
    perguntar SOCIO "Nome completo do primeiro sócio:"
    passo "Primeiro sócio"
    "$CASA/pauta" comecar --nome "$SOCIO" | tee "$CASA/.convite"
fi

cat <<FIM

Pronto. Para ligar o Pauta (deixe a janela aberta enquanto usar):

  $CASA/pauta servir --tudo

Depois abra http://localhost:$PORTA. O que falta: $CASA/pauta conferir
FIM
