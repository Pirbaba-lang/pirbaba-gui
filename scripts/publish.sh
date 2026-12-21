#!/bin/sh
# Publish gui + gui_win32 + gui_cocoa to the hosted registry
# (Pirbaba-lang/pirbaba-registry, served at
# https://pirbaba-lang.github.io/pirbaba-registry) and to the
# ./registry offline mirror in this repo. Versions are
# immutable: bump pirbaba.toml versions first, then run once.
# Usage:
#   PIRBABA=/path/to/pirbaba PIRBABA_HOME=/path/to/pirbaba-lang \
#     sh scripts/publish.sh          # publish + regenerate, print push cmds
#   PUSH=1 sh scripts/publish.sh     # also commit + push registry repo
# Registry clone: $PIRBABA_REGISTRY_REPO (default
# ~/workspace/pirbaba-registry; cloned from GitHub if missing).
set -eu
cd "$(dirname "$0")/.."
GUI_ROOT="$PWD"
PIRBABA="${PIRBABA:-pirbaba}"
export PIRBABA_HOME="${PIRBABA_HOME:-$HOME/workspace/pirba}"
REG_REPO="${PIRBABA_REGISTRY_REPO:-$HOME/workspace/pirbaba-registry}"
# Signing (depth15): Ed25519 seed file outside any repo, never
# printed. Default ~/workspace/.pirbaba/gui-signing.key (chmod 600).
# Public key: e331d60d5b798deeb11de1b02d59dabb764071918b9af15bc8330dffea8ab709
SIGN_SEED_FILE="${PIRBABA_SIGNING_SEED_FILE:-$HOME/workspace/.pirbaba/gui-signing.key}"
if [ -f "$SIGN_SEED_FILE" ]; then
  PIRBABA_ED25519_SEED=$(cat "$SIGN_SEED_FILE")
  export PIRBABA_ED25519_SEED
  echo "signing with seed file $SIGN_SEED_FILE (seed not printed)"
else
  echo "WARNING: no signing seed file at $SIGN_SEED_FILE — publishing UNSIGNED"
fi
if [ ! -d "$REG_REPO/.git" ]; then
  git clone https://github.com/Pirbaba-lang/pirbaba-registry "$REG_REPO"
fi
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
  (cd "$TMP/$pkg" && "$PIRBABA" publish --registry "$REG_REPO")
  (cd "$TMP/$pkg" && "$PIRBABA" publish --registry "$GUI_ROOT/registry")
done

# Regenerate the static HTTP tree (index/packages/owners/search)
# in the registry repo; GitHub Pages serves it verbatim.
# Registry tooling is Pirbaba (scripts/build_static.prr there;
# byte-identical output to the deleted Python version, depth15).
"$PIRBABA" build "$REG_REPO/scripts/build_static.prr" "$TMP/build_static"
"$TMP/build_static" "$REG_REPO"

# Prebuilt .prlib is NOT published yet: `publish --prebuilt`
# segfaults on gui (source > 256 KiB) and aborts on the
# subset-only backends (native target required first).
# Exact repros: docs/PUBLISHING.md. Re-run with --prebuilt
# once pirbaba-lang fixes those, on a fresh version.
echo "published source packages into $REG_REPO + ./registry mirror (signed if seed file present, no prebuilt yet)"
if [ "${PUSH:-0}" = 1 ]; then
  (cd "$REG_REPO" && git add -A && git commit -m "publish gui/gui_win32/gui_cocoa" && git push)
  echo "pushed; GitHub Pages redeploys https://pirbaba-lang.github.io/pirbaba-registry"
else
  echo "next: cd $REG_REPO && git add -A && git commit && git push   # or re-run with PUSH=1"
fi
