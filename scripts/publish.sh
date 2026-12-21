#!/bin/sh
# Publish gui + gui_win32 + gui_cocoa into ./registry (the
# local-directory registry committed in this repo; there is no
# public Pirbaba registry server yet — see docs/PUBLISHING.md).
# Versions are immutable: bump pirbaba.toml versions first, then
# run this once. Usage:
#   PIRBABA=/path/to/pirbaba PIRBABA_HOME=/path/to/pirbaba-lang \
#     sh scripts/publish.sh
set -eu
cd "$(dirname "$0")/.."
PIRBABA="${PIRBABA:-pirbaba}"
export PIRBABA_HOME="${PIRBABA_HOME:-$HOME/workspace/pirba}"
REG="$PWD/registry"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

# Stage clean package trees: publishing the repo root would bundle
# examples/tests/packages sources into the gui package.
mkdir -p "$TMP/gui/src" "$TMP/gui/docs"
cp pirbaba.toml README.md LICENSE "$TMP/gui/"
cp src/lib.prr "$TMP/gui/src/"
cp docs/BACKENDS.md docs/PUBLISHING.md "$TMP/gui/docs/"
cp -r packages/gui_win32 "$TMP/gui_win32"
cp -r packages/gui_cocoa "$TMP/gui_cocoa"
cp LICENSE "$TMP/gui_win32/"
cp LICENSE "$TMP/gui_cocoa/"

for pkg in gui gui_win32 gui_cocoa; do
  (cd "$TMP/$pkg" && "$PIRBABA" publish --registry "$REG")
done

# Prebuilt .prlib is NOT published yet: `publish --prebuilt`
# segfaults on gui (source > 256 KiB) and aborts on the
# subset-only backends (native target required first).
# Exact repros: docs/PUBLISHING.md. Re-run with --prebuilt
# once pirbaba-lang fixes those, on a fresh version.
echo "published source packages into $REG (unsigned, no prebuilt yet)"
