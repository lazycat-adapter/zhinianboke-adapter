#!/usr/bin/env bash
# Build the six-service package's application content from a reviewed Git checkout.
set -euo pipefail
if [[ $# != 2 ]]; then
    echo "usage: $0 UPSTREAM_CHECKOUT OUTPUT_DIR" >&2
    exit 2
fi
repo=$(realpath "$1")
out=$(realpath -m "$2")
scripts=$(cd "$(dirname "$0")" && pwd)
sha=$(git -C "$repo" rev-parse --verify 'HEAD^{commit}')
mkdir -p "$out" "$scripts/../.build"
stage=$(mktemp -d "$scripts/../.build/source-XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir -p "$stage/tree"
git -C "$repo" archive "$sha" common backend-web websocket scheduler launcher/version.py launcher/__init__.py frontend LICENSE | tar -x -C "$stage/tree"
(
    cd "$stage/tree"
    sha256sum --quiet --check "$scripts/../patches/reviewed-files.sha256"
)
if [[ -n "$(find "$stage/tree" -type l -print -quit)" ]]; then
    echo "Upstream source contains a symlink, review the new tree before packaging." >&2
    exit 1
fi
python3 "$scripts/prepare-source-variant.py" "$stage/tree"
(
    cd "$stage/tree/frontend"
    npm ci --no-audit --no-fund --registry=https://registry.npmjs.org
    npm run build
)
mv "$stage/tree/frontend/dist" "$stage/tree/frontend-dist"
# Older checkouts stored installed wheels here. Move the generated tree out
# before packaging, including on rebuilds in a previously used checkout.
if [[ -e "$out/python" || -L "$out/python" ]]; then
    mv -T -- "$out/python" "$stage/previous-python"
fi
python3 "$scripts/../tests/source_variant.py" "$stage/tree"
for item in backend-web websocket scheduler common launcher frontend-dist LICENSE; do
    # Only these generated paths are owned by this script. Keep sibling entrypoints.
    if [[ -e "$out/$item" || -L "$out/$item" ]]; then
        mv -T -- "$out/$item" "$stage/previous-$item"
    fi
    mv -T -- "$stage/tree/$item" "$out/$item"
done
printf 'Prepared %s for linux/amd64 at %s\n' "$sha" "$out"
