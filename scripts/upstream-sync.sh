#!/usr/bin/env bash
# Lista commits de los upstreams de CinnaApps posteriores a cada baseline.
#
# Por que: CinnaInstaller y CinnaUpdater son forks importados como snapshot
# (sin historia compartida ni merge-base con Mint) y las rutas difieren, asi
# que el sync es diff manual commit por commit (docs/upstream-sync.md). Este
# script solo muestra novedades; nunca aplica cambios ni mergea.
#
# Nota: este repo es objectformat sha256 y los upstreams son sha1, por lo
# que un fetch directo no funciona; se trabaja contra mirrors bare sha1
# en cache (uno por app).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
CACHE_ROOT="${CINNA_UPSTREAM_CACHE_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/cinnaapps}"

APP="all"
SKIP_FETCH=0
STAT=0
for arg in "$@"; do
    case "$arg" in
        installer|updater|all) APP="$arg" ;;
        --skip-fetch) SKIP_FETCH=1 ;;
        --stat) STAT=1 ;;
        -h|--help)
            echo "Uso: scripts/upstream-sync.sh [installer|updater|all] [--skip-fetch] [--stat]"
            echo "Muestra commits de upstream posteriores a la baseline de cada app."
            exit 0
            ;;
        *)
            echo "Argumento desconocido: $arg (installer|updater|all|--skip-fetch|--stat)" >&2
            exit 2
            ;;
    esac
done

baseline_value() {
    grep -E "^$2=" "$1" | tail -1 | cut -d= -f2- || true
}

sync_app() {
    local label="$1" baseline_file="$2" cache_dir="$3"
    local baseline_commit upstream_branch upstream_url head_commit count

    upstream_url="$(baseline_value "$baseline_file" UPSTREAM_URL)"
    baseline_commit="$(baseline_value "$baseline_file" BASELINE_COMMIT)"
    upstream_branch="$(baseline_value "$baseline_file" UPSTREAM_BRANCH)"
    upstream_branch="${upstream_branch:-master}"

    if [ ! -d "$cache_dir" ]; then
        echo "Clonando mirror de $label en $cache_dir ..."
        mkdir -p "$(dirname "$cache_dir")"
        git clone --bare --quiet "$upstream_url" "$cache_dir"
    elif [ "$SKIP_FETCH" -eq 0 ]; then
        git -C "$cache_dir" fetch --quiet origin
    fi

    if ! git -C "$cache_dir" cat-file -e "${baseline_commit}^{commit}" 2>/dev/null; then
        echo "La baseline de $label ($baseline_commit) no existe en el mirror ($cache_dir)." >&2
        echo "Revisa $baseline_file o borra el cache para reclonar." >&2
        return 1
    fi

    head_commit="$(git -C "$cache_dir" rev-parse "$upstream_branch")"
    count="$(git -C "$cache_dir" rev-list --count "$baseline_commit..$upstream_branch")"

    echo "== $label =="
    echo "Baseline : $baseline_commit"
    echo "Upstream : $head_commit ($upstream_branch)"
    echo "Nuevos   : $count commit(s)"
    echo

    if [ "$count" -eq 0 ]; then
        echo "Sin commits nuevos desde la baseline: sincronizado con upstream."
        echo
        return 0
    fi

    if [ "$STAT" -eq 1 ]; then
        git -C "$cache_dir" log --format="%h %ad %s" --date=short --stat "$baseline_commit..$upstream_branch"
    else
        git -C "$cache_dir" log --format="%h %ad %s" --date=short "$baseline_commit..$upstream_branch"
    fi
    echo
}

case "$APP" in
    installer|all)
        sync_app "CinnaInstaller (mintinstall)" \
            "$REPO_ROOT/docs/upstream-baseline.txt" \
            "$CACHE_ROOT/mintinstall.git"
        ;;
esac
case "$APP" in
    updater|all)
        sync_app "CinnaUpdater (mintupdate)" \
            "$REPO_ROOT/docs/updater-baseline.txt" \
            "$CACHE_ROOT/mintupdate.git"
        ;;
esac

echo "Proximo paso: portar commit por commit (docs/upstream-sync.md)."
