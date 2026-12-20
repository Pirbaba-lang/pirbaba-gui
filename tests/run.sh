#!/bin/sh
# Pirbaba GUI first-slice tests. Local proof only (no CI in this repo).
# Usage: PIRBABA=/path/to/pirbaba PIRBABA_HOME=/path/to/pirbaba-lang sh tests/run.sh
set -eu
cd "$(dirname "$0")/.."
PIRBABA="${PIRBABA:-pirbaba}"
export PIRBABA_HOME="${PIRBABA_HOME:-$HOME/workspace/pirba}"
TMP=$(mktemp -d)
pass=0; fail=0
check() { # name expected_exit cmd...
  name=$1; want=$2; shift 2
  set +e; "$@" >"$TMP/out" 2>&1; rc=$?; set -e
  if [ "$rc" = "$want" ]; then pass=$((pass+1)); echo "ok $name (exit $rc)"
  else fail=$((fail+1)); echo "FAIL $name exit=$rc want=$want"; cat "$TMP/out"; fi
}
build_pkg() { # dir
  (cd "$1" && rm -rf vendor pirbaba.lock && "$PIRBABA" fetch >/dev/null && "$PIRBABA" build >/dev/null)
}
for pkg in examples/dashboard examples/hello tests/bn tests/banglish; do
  if build_pkg "$pkg"; then pass=$((pass+1)); echo "ok build $pkg"
  else fail=$((fail+1)); echo "FAIL build $pkg"; fi
done
check "dashboard headless pixel check" 42 examples/dashboard/dashboard --check
check "dashboard headless ppm" 0 examples/dashboard/dashboard --ppm "$TMP/dashboard.ppm"
# PPM header + exact size: header "P6\n960 600\n255\n" (15 bytes) + 960*600*3
size=$(wc -c < "$TMP/dashboard.ppm")
if [ "$size" = 1728015 ]; then pass=$((pass+1)); echo "ok ppm size $size"
else fail=$((fail+1)); echo "FAIL ppm size $size want 1728015"; fi
check "bangla api parity" 42 tests/bn/gui_test_bn
check "banglish api parity" 42 tests/banglish/gui_test_banglish
if command -v Xvfb >/dev/null 2>&1; then
  Xvfb :97 -screen 0 1280x800x24 >"$TMP/xvfb.log" 2>&1 &
  XVFB_PID=$!
  sleep 1
  check "hello X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/hello/hello --frames 20
  check "dashboard X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/dashboard/dashboard --frames 20
  kill $XVFB_PID 2>/dev/null || true
else
  echo "skip X11 window tests (no Xvfb)"
fi
echo "pass=$pass fail=$fail"
[ "$fail" = 0 ]
