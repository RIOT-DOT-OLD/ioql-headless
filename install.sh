#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
prefix=${PREFIX:-/usr/local}
root=${DESTDIR-}$prefix
case "$prefix" in /*) ;; *) echo 'PREFIX must be absolute.' >&2; exit 1;; esac
case "${1-}" in ''|--clean|--files-only) ;; *) echo 'Usage: ./install.sh [--clean|--files-only (internal)]' >&2; exit 2;; esac
[ "$#" -le 1 ] || exit 2
mode=${1-}

# Support both the source tree and the binary archive.
if [ -x "$here/bin/ioql" ]; then
    launcher="$here/bin/ioql"
    host="$here/libexec/ioql-native-host/ioql-native-host"
    runner="$here/libexec/ioql-native-host/run.sh"
else
    launcher="$here/ioql-headless"
    host="$here/host/ioql-native-host"
    runner="$here/host/run.sh"
fi
for file in "$launcher" "$host" "$runner"; do
    [ -f "$file" ] && [ -x "$file" ] || { echo 'Build IOQL with make first.' >&2; exit 1; }
done

install_files() {
    install -d "$root/bin" "$root/libexec/ioql-native-host"
    rm -f -- "$root/bin/ioql" "$root/bin/ioql-headless" "$root/bin/ioql-session" \
        "$root/libexec/ioql-native-host/ioql-native-host" "$root/libexec/ioql-native-host/run.sh"
    install -m 755 "$launcher" "$root/bin/ioql"
    install -m 755 "$host" "$runner" "$root/libexec/ioql-native-host/"
    printf 'IOQL %s installed.\n' "$(cat "$here/VERSION")"
}

if [ "$mode" = --files-only ] || [ -n "${DESTDIR-}" ]; then
    [ "$mode" != --clean ] || { echo '--clean is not supported with DESTDIR.' >&2; exit 2; }
    install_files
    exit 0
fi

# Clean user-owned files only in the invoking user's session.
if [ "$mode" = --clean ]; then
    [ "$(id -u)" -ne 0 ] || { echo 'Run ./install.sh --clean without sudo or doas.' >&2; exit 1; }
    case "${HOME-}" in /*) [ "$HOME" != / ] || exit 1;; *) echo 'HOME must be absolute.' >&2; exit 1;; esac
    config=${XDG_CONFIG_HOME:-$HOME/.config}
    cache=${XDG_CACHE_HOME:-$HOME/.cache}
    data=${XDG_DATA_HOME:-$HOME/.local/share}
    for path in "$config" "$cache" "$data"; do
        case "$path" in /*) ;; *) echo 'XDG directories must be absolute.' >&2; exit 1;; esac
    done
    if ps -u "$(id -u)" -o comm= | grep -Eq '^[[:space:]]*(ioql|ioql-headless|ioql-native-hos|ioql-session|ioquakelive[^[:space:]]*)[[:space:]]*$'; then
        echo 'Close IOQL and ioQuakeLive before reinstalling.' >&2
        exit 1
    fi
fi

if [ -w "$root/bin" ] && [ -w "$root/libexec/ioql-native-host" ]; then
    install_files
elif [ "$(id -u)" -eq 0 ]; then
    install_files
elif command -v doas >/dev/null 2>&1; then
    doas env PREFIX="$prefix" "$here/install.sh" --files-only
elif command -v sudo >/dev/null 2>&1; then
    sudo env PREFIX="$prefix" "$here/install.sh" --files-only
else
    echo 'Installation requires write permission or sudo/doas.' >&2
    exit 1
fi

if [ "$mode" = --clean ]; then
    rm -rf -- "$config/ioql-headless" "$cache/ioql-headless" \
        "$cache/ioql-native-host" "$HOME/.cache/ioql-native-host" \
        "$data/ioql-headless" "$HOME/.cache/ioql-headless"
    echo 'Previous IOQL settings, cache and runtime removed.'
fi
echo 'Run ioql to start.'
