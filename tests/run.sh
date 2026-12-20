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
for pkg in examples/dashboard examples/hello examples/rune_switch examples/depth examples/depth2 tests/bn tests/banglish tests/view tests/fake_wayland; do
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
check "declarative view (layout/spring/tree/script/png)" 42 tests/view/gui_test_view
check "rune_switch headless check" 42 examples/rune_switch/rune_switch --check
check "rune_switch tree" 0 examples/rune_switch/rune_switch --tree
check "rune_switch snap" 0 examples/rune_switch/rune_switch --snap "$TMP/switch.png"
png_size=$(wc -c < "$TMP/switch.png")
if [ "$png_size" -gt 1000 ]; then pass=$((pass+1)); echo "ok png size $png_size"
else fail=$((fail+1)); echo "FAIL png size $png_size"; fi
check "rune_switch script" 0 examples/rune_switch/rune_switch --script "click 160 124;wait 500"
check "depth headless check (scroll/grid/components/arena)" 42 examples/depth/depth --check
check "depth tree" 0 examples/depth/depth --tree
check "depth a11y tree" 0 examples/depth/depth --a11y
check "depth snap" 0 examples/depth/depth --snap "$TMP/depth.png"
check "depth script wheel" 0 examples/depth/depth --script "wheel 100 200 120"
check "depth2 check (menu/dialog/table/drag/clipboard/bidi/font)" 42 examples/depth2/depth2 --check
check "depth2 tree" 0 examples/depth2/depth2 --tree
check "depth2 a11y tree" 0 examples/depth2/depth2 --a11y
check "depth2 snap" 0 examples/depth2/depth2 --snap "$TMP/depth2.png"
check "depth2 script drag" 0 examples/depth2/depth2 --script "drag 60 230 260 230"
check "depth2 probe (gpu/wayland/font)" 0 examples/depth2/depth2 --probe
# fake Wayland compositor: registry probe must see mask 15
mkdir -p "$TMP/wl"
tests/fake_wayland/fake_wayland "$TMP/wl/wayland-test" >"$TMP/wl.log" 2>&1 &
WL_PID=$!
sleep 1
set +e
XDG_RUNTIME_DIR="$TMP/wl" WAYLAND_DISPLAY=wayland-test examples/depth2/depth2 --probe >"$TMP/wl_probe" 2>&1
wl_rc=$?
set -e
if [ "$wl_rc" = 0 ] && grep -q "wayland_mask=15" "$TMP/wl_probe" && grep -q "wl_compositor" "$TMP/wl_probe"; then
  pass=$((pass+1)); echo "ok wayland registry probe (fake compositor mask=15)"
else
  fail=$((fail+1)); echo "FAIL wayland registry probe rc=$wl_rc"; cat "$TMP/wl_probe" "$TMP/wl.log"
fi
wl_srv=0; wait $WL_PID 2>/dev/null || wl_srv=$?
if [ "$wl_srv" = 42 ]; then pass=$((pass+1)); echo "ok fake wayland server exit 42"
else fail=$((fail+1)); echo "FAIL fake wayland server exit=$wl_srv want=42"; fi
if command -v Xvfb >/dev/null 2>&1; then
  Xvfb :97 -screen 0 1280x800x24 >"$TMP/xvfb.log" 2>&1 &
  XVFB_PID=$!
  sleep 1
  check "hello X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/hello/hello --frames 20
  check "dashboard X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/dashboard/dashboard --frames 20
  check "rune_switch X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/rune_switch/rune_switch --frames 20
  check "depth X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/depth/depth --frames 20
  check "depth2 X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/depth2/depth2 --frames 20
  # X11 CLIPBOARD selection across two processes
  env DISPLAY=:97 timeout 15 examples/depth2/depth2 --clipboard-serve "pirbaba-clip-42" >"$TMP/clip_serve.log" 2>&1 &
  CLIP_PID=$!
  sleep 1
  set +e
  env DISPLAY=:97 timeout 15 examples/depth2/depth2 --clipboard-get >"$TMP/clip_get" 2>&1
  clip_rc=$?
  set -e
  if [ "$clip_rc" = 42 ] && grep -q "pirbaba-clip-42" "$TMP/clip_get"; then
    pass=$((pass+1)); echo "ok X11 clipboard selection inter-process"
  else
    fail=$((fail+1)); echo "FAIL X11 clipboard rc=$clip_rc"; cat "$TMP/clip_get" "$TMP/clip_serve.log"
  fi
  clip_srv=0; wait $CLIP_PID 2>/dev/null || clip_srv=$?
  if [ "$clip_srv" = 42 ]; then pass=$((pass+1)); echo "ok X11 clipboard server exit 42"
  else fail=$((fail+1)); echo "FAIL X11 clipboard server exit=$clip_srv want=42"; cat "$TMP/clip_serve.log"; fi
  kill $XVFB_PID 2>/dev/null || true
else
  echo "skip X11 window tests (no Xvfb)"
fi
echo "pass=$pass fail=$fail"
[ "$fail" = 0 ]
