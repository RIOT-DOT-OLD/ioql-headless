#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
version=$(cat VERSION)
case "$version" in ''|*[!0-9.]*) echo 'Invalid version.' >&2; exit 1;; esac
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
tar --sort=name --owner=0 --group=0 --numeric-owner -czf "$out/$name-source.tar.gz" -C "$work" "$name"
tar --sort=name --owner=0 --group=0 --numeric-owner -czf "$out/$name-linux-x86_64.tar.gz" -C "$work" "$name-linux-x86_64"
(cd "$out" && sha256sum "$name-source.tar.gz" "$name-linux-x86_64.tar.gz" > "$name-SHA256SUMS")
