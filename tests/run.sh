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
for pkg in examples/dashboard examples/hello examples/rune_switch examples/depth examples/depth2 examples/depth3 examples/wayland_depth examples/shaping examples/shaped_view examples/focus_timer examples/dnd_primary tests/bn tests/banglish tests/view tests/fake_wayland; do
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
check "depth3 check (ttf rasterizer/gpu batch/backend)" 42 examples/depth3/depth3 --check
check "depth4 check (wayland clipboard/text-input/scale headless)" 42 examples/wayland_depth/wayland_depth --check
check "depth5+6 shaping corpus (GSUB/GPOS/bidi vs HarfBuzz oracle)" 42 examples/shaping/shaping --check
check "depth6 shaped el_text declarative view" 42 examples/shaped_view/shaped_view --check
check "depth9 headless focus/timer (repeat/cancel/one-shot/runtime)" 42 env -u DISPLAY -u WAYLAND_DISPLAY examples/focus_timer/focus_timer --check
check "depth10 headless dnd/primary honest zeros" 42 env -u DISPLAY -u WAYLAND_DISPLAY examples/dnd_primary/dnd_primary --check
# gpu_glx needs cc + Mesa libGL/libX11 at link time; gate it
if [ -e /usr/lib/x86_64-linux-gnu/libGL.so.1 ]; then
  if build_pkg examples/gpu_glx; then pass=$((pass+1)); echo "ok build examples/gpu_glx"
  else fail=$((fail+1)); echo "FAIL build examples/gpu_glx"; fi
else
  echo "skip gpu_glx build (no libGL.so.1)"
fi
# fake Wayland compositor: registry probe must see mask 15
mkdir -p "$TMP/wl"
tests/fake_wayland/fake_wayland "$TMP/wl/wayland-test" >"$TMP/wl.log" 2>&1 &
WL_PID=$!
sleep 1
set +e
XDG_RUNTIME_DIR="$TMP/wl" WAYLAND_DISPLAY=wayland-test examples/depth2/depth2 --probe >"$TMP/wl_probe" 2>&1
wl_rc=$?
set -e
if [ "$wl_rc" = 0 ] && grep -q "wayland_mask=31" "$TMP/wl_probe" && grep -q "wl_compositor" "$TMP/wl_probe"; then
  pass=$((pass+1)); echo "ok wayland registry probe (fake compositor mask=31)"
else
  fail=$((fail+1)); echo "FAIL wayland registry probe rc=$wl_rc"; cat "$TMP/wl_probe" "$TMP/wl.log"
fi
wl_srv=0; wait $WL_PID 2>/dev/null || wl_srv=$?
if [ "$wl_srv" = 42 ]; then pass=$((pass+1)); echo "ok fake wayland server exit 42"
else fail=$((fail+1)); echo "FAIL fake wayland server exit=$wl_srv want=42"; fi
# fake Wayland compositor, full protocol: surface/xdg/shm pool
# fd, presented-pixel check in compositor, injected input events
tests/fake_wayland/fake_wayland "$TMP/wl/wayland-full" >"$TMP/wl_full.log" 2>&1 &
WL2_PID=$!
i=0; while [ ! -S "$TMP/wl/wayland-full" ] && [ $i -lt 50 ]; do sleep 0.1; i=$((i+1)); done
check "wayland window full protocol (fake compositor)" 42 env XDG_RUNTIME_DIR="$TMP/wl" WAYLAND_DISPLAY=wayland-full timeout 15 examples/depth3/depth3 --wayland
wl2_srv=0; wait $WL2_PID 2>/dev/null || wl2_srv=$?
if [ "$wl2_srv" = 42 ]; then pass=$((pass+1)); echo "ok fake wayland full server exit 42 (pixels/ack/title)"
else fail=$((fail+1)); echo "FAIL fake wayland full server exit=$wl2_srv want=42"; cat "$TMP/wl_full.log"; fi
# fake Wayland compositor, depth4: data-device clipboard
# set+get (Bangla UTF-8), text-input preedit/commit,
# fractional scale 150% + viewport destination
tests/fake_wayland/fake_wayland "$TMP/wl/wayland-depth4" depth4 >"$TMP/wl_d4.log" 2>&1 &
WL4_PID=$!
i=0; while [ ! -S "$TMP/wl/wayland-depth4" ] && [ $i -lt 50 ]; do sleep 0.1; i=$((i+1)); done
check "wayland depth4 clipboard/ime/scale (fake compositor)" 42 env XDG_RUNTIME_DIR="$TMP/wl" WAYLAND_DISPLAY=wayland-depth4 timeout 15 examples/wayland_depth/wayland_depth --wayland
wl4_srv=0; wait $WL4_PID 2>/dev/null || wl4_srv=$?
if [ "$wl4_srv" = 42 ]; then pass=$((pass+1)); echo "ok fake wayland depth4 server exit 42 (clipboard/ime/scale)"
else fail=$((fail+1)); echo "FAIL fake wayland depth4 server exit=$wl4_srv want=42"; cat "$TMP/wl_d4.log"; fi
# fake Wayland compositor, depth9: activated configure +
# keyboard enter/leave/enter focus sequence in -> out -> in
tests/fake_wayland/fake_wayland "$TMP/wl/wayland-focus" >"$TMP/wl_focus.log" 2>&1 &
WL9_PID=$!
i=0; while [ ! -S "$TMP/wl/wayland-focus" ] && [ $i -lt 50 ]; do sleep 0.1; i=$((i+1)); done
check "wayland depth9 focus in/out/in (fake compositor)" 42 env XDG_RUNTIME_DIR="$TMP/wl" WAYLAND_DISPLAY=wayland-focus timeout 15 examples/focus_timer/focus_timer --wayland
wl9_srv=0; wait $WL9_PID 2>/dev/null || wl9_srv=$?
if [ "$wl9_srv" = 42 ]; then pass=$((pass+1)); echo "ok fake wayland depth9 server exit 42 (focus)"
else fail=$((fail+1)); echo "FAIL fake wayland depth9 server exit=$wl9_srv want=42"; cat "$TMP/wl_focus.log"; fi
# fake Wayland compositor, depth10: primary selection
# get+set (Bangla), scripted drag enter/motion/drop with
# text + uri-list, outgoing start_drag payload readback
tests/fake_wayland/fake_wayland "$TMP/wl/wayland-depth10" depth10 >"$TMP/wl_d10.log" 2>&1 &
WL10_PID=$!
i=0; while [ ! -S "$TMP/wl/wayland-depth10" ] && [ $i -lt 50 ]; do sleep 0.1; i=$((i+1)); done
check "wayland depth10 dnd/primary (fake compositor)" 42 env XDG_RUNTIME_DIR="$TMP/wl" WAYLAND_DISPLAY=wayland-depth10 timeout 15 examples/dnd_primary/dnd_primary --wayland
wl10_srv=0; wait $WL10_PID 2>/dev/null || wl10_srv=$?
if [ "$wl10_srv" = 42 ]; then pass=$((pass+1)); echo "ok fake wayland depth10 server exit 42 (accept/finish/drag/primary)"
else fail=$((fail+1)); echo "FAIL fake wayland depth10 server exit=$wl10_srv want=42"; cat "$TMP/wl_d10.log"; fi
if command -v Xvfb >/dev/null 2>&1; then
  Xvfb :97 -screen 0 1280x800x24 >"$TMP/xvfb.log" 2>&1 &
  XVFB_PID=$!
  sleep 1
  check "hello X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/hello/hello --frames 20
  check "dashboard X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/dashboard/dashboard --frames 20
  check "rune_switch X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/rune_switch/rune_switch --frames 20
  check "depth X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/depth/depth --frames 20
  check "depth2 X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/depth2/depth2 --frames 20
  check "depth3 X11 window (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/depth3/depth3 --frames
  if [ -e /usr/lib/x86_64-linux-gnu/libGL.so.1 ]; then
    check "gpu_glx GLX render + gpu batch (Xvfb)" 42 env DISPLAY=:97 timeout 15 examples/gpu_glx/gpu_glx
  fi
  # G2: $XAUTHORITY honoured under xvfb-run (temp auth file)
  if command -v xvfb-run >/dev/null 2>&1; then
    check "hello X11 window (xvfb-run, G2 XAUTHORITY)" 42 timeout 20 xvfb-run -a examples/hello/hello --frames 20
  fi
  # X11 CLIPBOARD selection across two processes
  env DISPLAY=:97 timeout 15 examples/depth2/depth2 --clipboard-serve "pirbaba-clip-42" >"$TMP/clip_serve.log" 2>&1 &
  CLIP_PID=$!
  i=0; while ! grep -q "clipboard serving" "$TMP/clip_serve.log" 2>/dev/null && [ $i -lt 100 ]; do sleep 0.1; i=$((i+1)); done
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
  # depth9 X11 focus: second raw-protocol connection
  # SetInputFocus to our window then away (tests/x11_focus.prr);
  # client must see FocusIn -> FocusOut plus >=3 timer events
  "$PIRBABA" build tests/x11_focus.prr "$TMP/x11_focus" >/dev/null 2>&1
  env DISPLAY=:97 timeout 15 examples/focus_timer/focus_timer --x11 >"$TMP/ft_x11.log" 2>&1 &
  FT_PID=$!
  i=0; while ! grep -q "x11 ready" "$TMP/ft_x11.log" 2>/dev/null && [ $i -lt 100 ]; do sleep 0.1; i=$((i+1)); done
  check "x11 focus helper SetInputFocus (second connection)" 0 env DISPLAY=:97 timeout 15 "$TMP/x11_focus"
  ft_rc=0; wait $FT_PID 2>/dev/null || ft_rc=$?
  if [ "$ft_rc" = 42 ]; then pass=$((pass+1)); echo "ok X11 depth9 focus in/out + timer (Xvfb)"
  else fail=$((fail+1)); echo "FAIL X11 depth9 focus rc=$ft_rc want=42"; cat "$TMP/ft_x11.log"; fi
  # X11 PRIMARY selection across two processes (depth10)
  env -u WAYLAND_DISPLAY DISPLAY=:97 timeout 15 examples/dnd_primary/dnd_primary --primary-serve >"$TMP/prim_serve.log" 2>&1 &
  PRIM_PID=$!
  i=0; while ! grep -q "primary serving" "$TMP/prim_serve.log" 2>/dev/null && [ $i -lt 100 ]; do sleep 0.1; i=$((i+1)); done
  check "X11 PRIMARY selection inter-process" 42 env -u WAYLAND_DISPLAY DISPLAY=:97 timeout 15 examples/dnd_primary/dnd_primary --primary-get
  prim_srv=0; wait $PRIM_PID 2>/dev/null || prim_srv=$?
  if [ "$prim_srv" = 42 ]; then pass=$((pass+1)); echo "ok X11 PRIMARY server exit 42"
  else fail=$((fail+1)); echo "FAIL X11 PRIMARY server exit=$prim_srv want=42"; cat "$TMP/prim_serve.log"; fi
  kill $XVFB_PID 2>/dev/null || true
else
  echo "skip X11 window tests (no Xvfb)"
fi
# depth11/12 platform backends: proper packages
# (packages/gui_win32, packages/gui_cocoa) imported via
# mod/use path dependencies -- no cat splice anywhere.
# Fetch vendors the package, build PE/Mach-O, host-stub
# execute with recording Win32/Cocoa stubs + injected input
# (tests/platform_verify_pe.prr + platform_verify_macho.prr,
# Pirbaba host-stub verifiers). NOT real Windows/macOS runs.
"$PIRBABA" build tests/platform_verify_pe.prr "$TMP/platform_verify_pe" >/dev/null 2>&1
"$PIRBABA" build tests/platform_verify_macho.prr "$TMP/platform_verify_macho" >/dev/null 2>&1
fetch_pkg() { # dir
  (cd "$1" && rm -rf vendor pirbaba.lock && "$PIRBABA" fetch >/dev/null)
}
for pkg in examples/win32_hello examples/cocoa_hello examples/platform_parity examples/platform_menu_dnd; do
  if fetch_pkg "$pkg"; then pass=$((pass+1)); echo "ok fetch $pkg (platform package)"
  else fail=$((fail+1)); echo "FAIL fetch $pkg"; fi
done
if "$PIRBABA" build --target windows examples/win32_hello/main.prr "$TMP/win32_hello.exe" >"$TMP/out" 2>&1; then
  pass=$((pass+1)); echo "ok build win32_hello (PE, gui_win32 module)"
else fail=$((fail+1)); echo "FAIL build win32_hello"; cat "$TMP/out"; fi
check "win32 backend host-stub (letterbox/ime/timer/focus)" 0 "$TMP/platform_verify_pe" "$TMP/win32_hello.exe" 42
check "win32 dynamic-DPI fallback host-stub (pre-1607)" 0 env PIRBABA_STUB_NO_DPI_PROC=1 "$TMP/platform_verify_pe" "$TMP/win32_hello.exe" 42
if "$PIRBABA" build --target windows examples/platform_parity/win32.prr "$TMP/win32_parity.exe" >"$TMP/out" 2>&1; then
  pass=$((pass+1)); echo "ok build win32 parity (Bangla/Banglish named API)"
else fail=$((fail+1)); echo "FAIL build win32 parity"; cat "$TMP/out"; fi
check "win32 parity + event translation host-stub" 0 "$TMP/platform_verify_pe" "$TMP/win32_parity.exe" 42
if "$PIRBABA" build --target macos examples/cocoa_hello/main.prr "$TMP/cocoa_hello.macho" >"$TMP/out" 2>&1; then
  pass=$((pass+1)); echo "ok build cocoa_hello (Mach-O, gui_cocoa module)"
else fail=$((fail+1)); echo "FAIL build cocoa_hello"; cat "$TMP/out"; fi
check "cocoa backend host-stub (delegate/ime/timer/focus)" 0 "$TMP/platform_verify_macho" "$TMP/cocoa_hello.macho" 42
if "$PIRBABA" build --target macos examples/platform_parity/cocoa.prr "$TMP/cocoa_parity.macho" >"$TMP/out" 2>&1; then
  pass=$((pass+1)); echo "ok build cocoa parity (Bangla/Banglish named API)"
else fail=$((fail+1)); echo "FAIL build cocoa parity"; cat "$TMP/out"; fi
check "cocoa parity + event translation host-stub" 0 "$TMP/platform_verify_macho" "$TMP/cocoa_parity.macho" 42
if "$PIRBABA" build --target windows examples/platform_menu_dnd/win32.prr "$TMP/menu_dnd.exe" >"$TMP/out" 2>&1; then
  pass=$((pass+1)); echo "ok build win32 menu+dnd (PE, OLE drop target)"
else fail=$((fail+1)); echo "FAIL build win32 menu+dnd"; cat "$TMP/out"; fi
check "win32 menu+dnd host-stub (menu labels/WM_COMMAND/OLE enter-drop/DoDragDrop payload)" 0 env PIRBABA_STUB_MENU_DND=1 "$TMP/platform_verify_pe" "$TMP/menu_dnd.exe" 42
if "$PIRBABA" build --target macos examples/platform_menu_dnd/cocoa.prr "$TMP/menu_dnd.macho" >"$TMP/out" 2>&1; then
  pass=$((pass+1)); echo "ok build cocoa menu+dnd (Mach-O, NSMenu/dragging)"
else fail=$((fail+1)); echo "FAIL build cocoa menu+dnd"; cat "$TMP/out"; fi
check "cocoa menu+dnd host-stub (NSMenu titles/action IMP/dragging IMPs/session)" 0 env PIRBABA_STUB_MENU_DND=1 "$TMP/platform_verify_macho" "$TMP/menu_dnd.macho" 42
fn_budget() { for f in packages/gui_win32/src/lib.prr packages/gui_cocoa/src/lib.prr; do n=$(grep -c -E '^(fn|কাজ|kaj) ' "$f"); echo "$f fns=$n"; [ "$n" -le 512 ] || return 1; done; }
check "platform fn budget headroom (of 512)" 0 fn_budget
check "no splice cat in run.sh/docs/examples" 1 grep -rn "cat src/platfor[m]" tests/run.sh docs/BACKENDS.md README.md examples/win32_hello examples/cocoa_hello examples/platform_parity packages
check "event kinds 11-17 trilingual consts" 0 grep -q "GUI_EV_MENU: i64 = 17" src/lib.prr
# Depth13: published packages in ./registry, fresh consumers in $TMP.
# Source packages only (prebuilt blocked, docs/PUBLISHING.md).
REG="$PWD/registry"
mkdir -p "$TMP/consumer_linux" "$TMP/consumer_win" "$TMP/consumer_mac"
cp examples/hello/main.prr "$TMP/consumer_linux/"
cp examples/win32_hello/main.prr "$TMP/consumer_win/"
cp examples/cocoa_hello/main.prr "$TMP/consumer_mac/"
for d in linux win mac; do
  printf '[package]\nname = "consumer_%s"\nversion = "0.1.0"\nentry = "main.prr"\n' "$d" > "$TMP/consumer_$d/pirbaba.toml"
done
if (cd "$TMP/consumer_linux" && PIRBABA_REGISTRY="$REG" "$PIRBABA" add gui@0.14.3 >/dev/null 2>&1 \
    && PIRBABA_REGISTRY="$REG" "$PIRBABA" fetch >/dev/null 2>&1 \
    && grep -q 'version = "0.14.3"' pirbaba.lock \
    && "$PIRBABA" build main.prr hello >/dev/null 2>&1); then
  pass=$((pass+1)); echo "ok registry consumer gui@0.14.3 add/fetch/lock/build"
else fail=$((fail+1)); echo "FAIL registry consumer gui"; fi
check "registry consumer hello run (xvfb)" 42 xvfb-run -a "$TMP/consumer_linux/hello" --frames 20
if (cd "$TMP/consumer_win" && PIRBABA_REGISTRY="$REG" "$PIRBABA" add gui_win32@0.14.3 >/dev/null 2>&1 \
    && PIRBABA_REGISTRY="$REG" "$PIRBABA" fetch >/dev/null 2>&1 \
    && "$PIRBABA" build --target windows main.prr app.exe >/dev/null 2>&1 \
    && head -c 2 app.exe | grep -q MZ); then
  pass=$((pass+1)); echo "ok registry consumer gui_win32@0.14.3 add/fetch/build PE"
else fail=$((fail+1)); echo "FAIL registry consumer gui_win32"; fi
if (cd "$TMP/consumer_mac" && PIRBABA_REGISTRY="$REG" "$PIRBABA" add gui_cocoa@0.14.3 >/dev/null 2>&1 \
    && PIRBABA_REGISTRY="$REG" "$PIRBABA" fetch >/dev/null 2>&1 \
    && "$PIRBABA" build --target macos main.prr app >/dev/null 2>&1); then
  pass=$((pass+1)); echo "ok registry consumer gui_cocoa@0.14.3 add/fetch/build Mach-O"
else fail=$((fail+1)); echo "FAIL registry consumer gui_cocoa"; fi
check "registry search lists gui packages" 0 sh -c "PIRBABA_REGISTRY='$REG' '$PIRBABA' search gui | grep -q gui_win32"
# Depth15: signed packages (Ed25519). Project pubkey is public;
# private seed lives outside the repo (docs/PUBLISHING.md).
GUI_PUBKEY="e331d60d5b798deeb11de1b02d59dabb764071918b9af15bc8330dffea8ab709"
mkdir -p "$TMP/consumer_signed" "$TMP/consumer_wrongkey"
cp examples/hello/main.prr "$TMP/consumer_signed/"
cp examples/hello/main.prr "$TMP/consumer_wrongkey/"
for d in signed wrongkey; do
  printf '[package]\nname = "consumer_%s"\nversion = "0.1.0"\nentry = "main.prr"\n' "$d" > "$TMP/consumer_$d/pirbaba.toml"
done
if (cd "$TMP/consumer_signed" && PIRBABA_REGISTRY="$REG" PIRBABA_ED25519_PUBKEY="$GUI_PUBKEY" "$PIRBABA" add gui@0.14.3 >/dev/null 2>&1 \
    && PIRBABA_REGISTRY="$REG" PIRBABA_ED25519_PUBKEY="$GUI_PUBKEY" "$PIRBABA" fetch >/dev/null 2>&1 \
    && "$PIRBABA" build main.prr hello >/dev/null 2>&1); then
  pass=$((pass+1)); echo "ok signed consumer verify-pubkey correct add/fetch/build"
else fail=$((fail+1)); echo "FAIL signed consumer correct pubkey"; fi
check "signed consumer hello run (xvfb)" 42 xvfb-run -a "$TMP/consumer_signed/hello" --frames 20
if (cd "$TMP/consumer_wrongkey" && PIRBABA_REGISTRY="$REG" PIRBABA_ED25519_PUBKEY="0000000000000000000000000000000000000000000000000000000000000000" "$PIRBABA" add gui@0.14.3 >"$TMP/wrongkey.out" 2>&1); then
  fail=$((fail+1)); echo "FAIL wrong pubkey accepted"
else pass=$((pass+1)); echo "ok wrong pubkey rejected: $(head -n 1 "$TMP/wrongkey.out")"; fi
# Depth14: hosted registry (Pirbaba-lang/pirbaba-registry on GitHub
# Pages). Network-gated so the suite stays offline-deterministic:
# PIRBABA_HOSTED_CHECK=1 sh tests/run.sh  (needs open egress; the
# pirbaba client has no proxy support yet, docs/PUBLISHING.md).
if [ "${PIRBABA_HOSTED_CHECK:-0}" = 1 ]; then
  HOSTED="https://pirbaba-lang.github.io/pirbaba-registry"
  mkdir -p "$TMP/consumer_hosted"
  cp examples/hello/main.prr "$TMP/consumer_hosted/"
  printf '[package]\nname = "consumer_hosted"\nversion = "0.1.0"\nentry = "main.prr"\n' > "$TMP/consumer_hosted/pirbaba.toml"
  if (cd "$TMP/consumer_hosted" && PIRBABA_REGISTRY="$HOSTED" "$PIRBABA" add gui@0.14.3 >/dev/null 2>&1 \
      && PIRBABA_REGISTRY="$HOSTED" "$PIRBABA" fetch >/dev/null 2>&1 \
      && grep -q 'version = "0.14.3"' pirbaba.lock \
      && "$PIRBABA" build main.prr hello >/dev/null 2>&1); then
    pass=$((pass+1)); echo "ok hosted registry consumer gui@0.14.3 add/fetch/lock/build"
  else fail=$((fail+1)); echo "FAIL hosted registry consumer gui"; fi
  check "hosted registry consumer hello run (xvfb)" 42 xvfb-run -a "$TMP/consumer_hosted/hello" --frames 20
  check "hosted registry search lists gui packages" 0 sh -c "PIRBABA_REGISTRY='$HOSTED' '$PIRBABA' search gui | grep -q gui_win32"
fi
echo "pass=$pass fail=$fail"
[ "$fail" = 0 ]
