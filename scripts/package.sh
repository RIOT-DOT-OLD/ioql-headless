#!/bin/sh
set -eu
umask 022
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
version=$(cat VERSION)
case "$version" in ''|*[!0-9.]*) echo 'Invalid version.' >&2; exit 1;; esac
[ "$(./ioql-headless --version)" = "IOQL $version" ] || { echo 'Launcher/version mismatch; rebuild.' >&2; exit 1; }
if [ -f .asan-build ] || readelf -d ioql-headless host/ioql-native-host | grep -Eq 'NEEDED.*lib(asan|ubsan)' ||
   readelf -Ws ioql-headless host/ioql-native-host | grep -Eq '__asan_init|__ubsan_handle_'; then
    echo 'Build normal release binaries (make clean && make) before packaging.' >&2; exit 1
fi
epoch=${SOURCE_DATE_EPOCH-}
if [ -z "$epoch" ]; then epoch=$(git log -1 --format=%ct 2>/dev/null || printf '0'); fi
case "$epoch" in ''|*[!0-9]*) echo 'Invalid SOURCE_DATE_EPOCH.' >&2; exit 1;; esac
out=${1:-"$root/dist"}
mkdir -p "$out"
out=$(CDPATH= cd -- "$out" && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
name=ioql-headless-$version
source="$work/$name"
binary="$work/$name-linux-x86_64"
mkdir -p "$source/host" "$binary/bin" "$binary/libexec/ioql-native-host"
cp -a VERSION Makefile README.md LICENSE CHANGELOG.md install.sh .gitignore .github docs scripts src tests "$source/"
cp -a host/Makefile host/LICENSE host/run.sh host/src host/tests "$source/host/"
cp -a VERSION README.md LICENSE CHANGELOG.md install.sh docs "$binary/"
install -D -m 755 scripts/memcheck.sh "$binary/scripts/memcheck.sh"
install -m 755 ioql-headless "$binary/bin/ioql"
install -m 755 host/ioql-native-host host/run.sh "$binary/libexec/ioql-native-host/"
strip --strip-unneeded "$binary/bin/ioql" "$binary/libexec/ioql-native-host/ioql-native-host"
{
    echo 'Architecture: Linux x86-64'
    for abi in GLIBC GLIBCXX CXXABI; do
        requirement=$(readelf --version-info "$binary/bin/ioql" "$binary/libexec/ioql-native-host/ioql-native-host" | grep -oE "${abi}_[0-9.]+" | sort -Vu | tail -1)
        printf '%s\n' "$requirement"
    done
} > "$binary/BINARY-REQUIREMENTS.txt"
archive() {
    tree=$1; filename=$2
    # Do not pipe tar into gzip: POSIX sh cannot reliably propagate tar failure.
    tar --format=gnu --sort=name --owner=0 --group=0 --numeric-owner \
        --exclude='__pycache__' --exclude='*.pyc' --mtime="@$epoch" --mode='u+rwX,go+rX,go-w' -cf "$work/archive.tar" -C "$work" "$tree"
    gzip -n -c "$work/archive.tar" > "$work/archive.tar.gz"
    mv -- "$work/archive.tar.gz" "$out/$filename.tar.gz"
}
archive "$name" "$name-source"
archive "$name-linux-x86_64" "$name-linux-x86_64"
(cd "$out" && sha256sum "$name-source.tar.gz" "$name-linux-x86_64.tar.gz" > "$name-SHA256SUMS")
