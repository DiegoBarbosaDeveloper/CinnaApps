#!/usr/bin/env bash
# Lista los commits de linuxmint/mintinstall posteriores a la baseline.
#
# Por que: CinnaInstaller es un fork importado como snapshot (sin historia
# compartida ni merge-base con Mint) y las rutas difieren, asi que el sync
# es diff manual commit por commit (docs/upstream-sync.md). Este script solo
# muestra novedades; nunca aplica cambios ni mergea.
#
# Nota: este repo es objectformat sha256 y upstream es sha1, por lo que un
# fetch directo no funciona; se trabaja contra un mirror bare sha1 en cache.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BASELINE_FILE="$REPO_ROOT/docs/upstream-baseline.txt"
CACHE_DIR="${CINNA_UPSTREAM_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/cinnaapps/mintinstall.git}"

SKIP_FETCH=0
STAT=0
for arg in "$@"; do
    case "$arg" in
        --skip-fetch) SKIP_FETCH=1 ;;
        --stat) STAT=1 ;;
        -h|--help)
            echo "Uso: scripts/upstream-sync.sh [--skip-fetch] [--stat]"
            echo "Muestra commits de upstream posteriores a docs/upstream-baseline.txt."
            exit 0
            ;;
        *)
            echo "Opcion desconocida: $arg" >&2
            exit 2
            ;;
    esac
done

baseline_value() {
    grep -E "^$1=" "$BASELINE_FILE" | tail -1 | cut -d= -f2- || true
}

if [ ! -f "$BASELINE_FILE" ]; then
    echo "Falta $BASELINE_FILE" >&2
    exit 1
fi

UPSTREAM_URL="$(baseline_value UPSTREAM_URL)"
BASELINE_COMMIT="$(baseline_value BASELINE_COMMIT)"
UPSTREAM_BRANCH="${UPSTREAM_BRANCH_OVERRIDE:-$(baseline_value UPSTREAM_BRANCH)}"
UPSTREAM_BRANCH="${UPSTREAM_BRANCH:-master}"

if [ ! -d "$CACHE_DIR" ]; then
    echo "Clonando mirror upstream en $CACHE_DIR ..."
    mkdir -p "$(dirname "$CACHE_DIR")"
    git clone --bare --quiet "$UPSTREAM_URL" "$CACHE_DIR"
elif [ "$SKIP_FETCH" -eq 0 ]; then
    git -C "$CACHE_DIR" fetch --quiet origin
fi

if ! git -C "$CACHE_DIR" cat-file -e "${BASELINE_COMMIT}^{commit}" 2>/dev/null; then
    echo "La baseline $BASELINE_COMMIT no existe en el mirror ($CACHE_DIR)." >&2
    echo "Revisa docs/upstream-baseline.txt o borra el cache para reclonar." >&2
    exit 1
fi

HEAD_COMMIT="$(git -C "$CACHE_DIR" rev-parse "$UPSTREAM_BRANCH")"
COUNT="$(git -C "$CACHE_DIR" rev-list --count "$BASELINE_COMMIT..$UPSTREAM_BRANCH")"

echo "Baseline : $BASELINE_COMMIT"
echo "Upstream : $HEAD_COMMIT ($UPSTREAM_BRANCH)"
echo "Nuevos   : $COUNT commit(s)"
echo

if [ "$COUNT" -eq 0 ]; then
    echo "Sin commits nuevos desde la baseline: el fork esta sincronizado con upstream."
    exit 0
fi

if [ "$STAT" -eq 1 ]; then
    git -C "$CACHE_DIR" log --format="%h %ad %s" --date=short --stat "$BASELINE_COMMIT..$UPSTREAM_BRANCH"
else
    git -C "$CACHE_DIR" log --format="%h %ad %s" --date=short "$BASELINE_COMMIT..$UPSTREAM_BRANCH"
fi

echo
echo "Proximo paso: portar commit por commit (docs/upstream-sync.md)."
