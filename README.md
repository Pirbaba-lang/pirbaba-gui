# Pirbaba GUI — full GUI library for the Pirbaba language

User chose: full Pirbaba GUI library as the target, 100 agents. Not a web
GUI shortcut, not SDL FFI as the end state (FFI may be a probe, not the
product). The trading bot's Pirbaba variant is the first real consumer;
its dashboard (chart, positions, P&L, risk panel) is the acceptance app.

## Install (published packages, 0.14.3)

Hosted registry: **https://pirbaba-lang.github.io/pirbaba-registry**
(repo: [Pirbaba-lang/pirbaba-registry](https://github.com/Pirbaba-lang/pirbaba-registry)).
Full detail + honest limits: `docs/PUBLISHING.md`.

```sh
export PIRBABA_REGISTRY=https://pirbaba-lang.github.io/pirbaba-registry
pirbaba search gui
pirbaba add gui@0.14.3        # Linux: use gui;
pirbaba add gui_win32@0.14.3  # Windows target: use gui_win32;
pirbaba add gui_cocoa@0.14.3  # macOS target: use gui_cocoa;
pirbaba fetch
```

Offline: clone pirbaba-registry (or use `registry/` in this
repo) and point `PIRBABA_REGISTRY` at that directory.

Compiler pin: **Pirbaba 0.13.1** (re-verified 2026-12-22: full
local suite 95/96, the one failure being the pre-existing X11
clipboard inter-process flake, reproduced identically with a
0.12.0-built binary; mini view_tree repro and hello `--frames 20`
under Xvfb both exit 42, no hang).

Source packages, MIT, **Ed25519-signed from 0.14.3** (depth15).
Project public key (verify with
`PIRBABA_ED25519_PUBKEY=<hex> pirbaba add gui@0.14.3`):

```
e331d60d5b798deeb11de1b02d59dabb764071918b9af15bc8330dffea8ab709
```

Also published at
https://pirbaba-lang.github.io/pirbaba-registry/keys/gui-signing.pub
Prebuilt `.prlib` blocked by compiler caps (exact repros in
`docs/PUBLISHING.md`). Real-machine verdict checklist:
`docs/VERDICT.md`.

## Layers (core before breadth, each layer gated)

1. Platform window: X11 first (socket protocol, no external lib), then
   Wayland; Windows/macOS after, run-verified on real machines only.
2. Rendering: software framebuffer, shapes, lines, candlestick chart
   primitive, image blit; GPU path later, measured.
3. Text: font loading + glyph rendering, Bangla shaping is a named hard
   problem (conjuncts/reordering) — do not fake it with Latin-only text.
4. Events: mouse, keyboard, resize, close; event loop + timers.
5. Widgets: button, label, text input, table, panel, tabs, slider,
   checkbox; layout (row/column/flex-like), theming, dark/light.
6. Chart widget: candles, indicators overlay, crosshair — bot-driven.
7. Trilingual API 1:1:1 (English = Bangla = Banglish), like std.
8. Packaging: prebuilt .prlib binary library, publish once, reuse
   without rebuild (user's main package target), per-target pins.

## 100-agent squad shape

10 squads x 10: platform/X11, Wayland+other OS, renderer, text/font,
events/input, widgets, layout/theme, chart, trilingual API+docs,
tests/examples/packaging. Integrate layer by layer; a layer closes only
when the bot dashboard slice using it runs and is measured. Agent count
is not progress; the running dashboard is.

## Sequence

Target recorded now; Pirbaba 0.10 sequence is not derailed. Start gate
is the user's call in the Pirbaba creator chat (after 0.10, or named
earlier by him). Trading bot Rust GUI proceeds meanwhile; Pirbaba
variant GUI lands when the library layer it needs exists.

## First slice (2026-12-20): X11 window + software renderer + dashboard

Landed: `src/lib.prr` (package `gui`, v0.1.0), examples
`examples/dashboard` (trading dashboard mock, candles from std
sqlite `:memory:`) and `examples/hello`, tests in `tests/`
(`sh tests/run.sh`, local proof only — this repo has no CI).

### What works, verified

- **X11 platform, raw protocol, no libX11/FFI** (per spec above):
  unix socket `/tmp/.X11-unix/X<n>` from `$DISPLAY`,
  MIT-MAGIC-COOKIE-1 from `~/.Xauthority`, CreateWindow/MapWindow,
  WM_NAME, WM_DELETE_WINDOW, GetKeyboardMapping (keycode→keysym),
  PutImage ZPixmap present (chunked), event poll: expose, resize
  (ConfigureNotify), key, mouse down/up/move, close.
  Verified under Xvfb: window maps at 960x600 depth 24, server-side
  pixels read back via XGetImage match the headless render exactly
  (up-candle 7923 px, down-candle 5612 px), synthetic XSendEvent
  click on the Buy button registers, key event delivered.
  Real-desktop X11 (user PC) not yet run-verified.
- **Software renderer**: canvas framebuffer, fill, rect, rect
  outline, Bresenham line, filled/outlined circle, text,
  PPM (P6) save. Headless dashboard render + programmatic pixel
  checks (`dashboard --check`, exit 42): bg 195325, up 7923,
  down 5612, fg 4521, panel 354302 px at 960x600.
- **Text**: embedded 16x16 bitmap glyphs, ASCII 32..126
  (DejaVu Sans Mono derived) + Bangla U+0980..U+09FF
  (Noto Sans Bengali derived), integer scale. **No shaping**:
  conjuncts and vowel-sign reordering (ি etc.) are not formed;
  each codepoint draws its own cell in logical order. Readable
  glyphs, not correct Bangla typesetting — shaping remains the
  named hard problem for a later slice, not faked here.
- **Widgets/layout/theme**: label, button (hover/press/click),
  text input (focus, ASCII typing, backspace, caret), row/column
  layout cursor, dark/light themes.
- **Candlestick chart**: OHLC (i64 minor units), auto scale,
  gridlines, wicks+bodies, up/down colors.
- **Trilingual API 1:1:1**: every public function/type/event
  constant exists in English, Bangla and Banglish
  (`canvas_text` / `ক্যানভাস_লেখা` / `kyanbhas_lekha`, …).
  Bangla and Banglish parity programs in `tests/bn`,
  `tests/banglish` exit 42.
- **Packaging**: `pirbaba.toml` (`gui` 0.5.0, entry
  `src/lib.prr`); path-dependency consumption proven by the
  examples. Prebuilt `.prlib` proven 2026-12-20: the library
  now imports only `std::env` + `std::fs` (not all of `use
  std;`), `publish --prebuilt` produces the native artifact,
  and a consumer with deliberately broken vendor source still
  builds and runs from the prebuilt (no-rebuild proof). This
  needed compiler fixes in pirbaba-lang `compiler/prebuilt.prr`
  (512-fn table, comment/string-aware item scan, Bangla symbol
  thunks, globals buffer overflow). Non-native targets are
  subset-ineligible and skipped with a note.

### API summary (English names; Bangla/Banglish mirror 1:1:1)

`color_rgb`, `canvas_new/free/width/height/fill/set_pixel/pixel/
rect/rect_outline/line/circle/circle_outline/text/text_width/
set_text_scale/save_ppm/save_ppm_string`, `theme_dark/light`,
`layout_row/column/next`, `label_draw`, `button_new/draw/handle`,
`text_input_new/draw/handle/text`, `candles_draw`,
`gui_has_display`, `window_open/is_open/present/poll/close`,
event kinds `GUI_EV_NONE/EXPOSE/CLOSE/KEY/MOUSE_DOWN/MOUSE_UP/
MOUSE_MOVE/RESIZE`.

### Build / run

Needs the Pirbaba compiler (stage1) and std:
`PIRBABA_HOME=/path/to/pirbaba-lang`.

```sh
cd examples/dashboard
pirbaba fetch && pirbaba build
./dashboard --check          # headless pixel proof, exit 42
./dashboard --ppm out.ppm    # headless render
./dashboard                  # X11 window (needs DISPLAY)
cd ../hello && pirbaba fetch && pirbaba build && ./hello
sh tests/run.sh              # from repo root; PIRBABA=... to override
```

### Honest limits / next slice

- Wayland, Windows, macOS: not started. TCP X11 displays
  (`host:0`): not supported, unix socket only. Depth assumed
  24/32 with 8-bit channels (visual masks are parsed).
- No shaping (above), no font loading, no image blit, no GPU,
  no timers, no clipboard/IME, widgets beyond label/button/
  text-input (no table/tabs/slider/checkbox yet), chart has no
  indicators/crosshair yet.
- Text input is ASCII keysyms only; Bangla typing needs IME work.
- Next: real-PC X11 verdict, then shaping research slice or
  Wayland, per user gate. R23-R25 compiler fixes are queued
  separately in pirbaba-lang and were not touched here.

## Declarative view (2026-12-20): Rune architecture copy

User order: copy https://github.com/anomalyco/rune (MIT) for
the GUI. Architecture copied, not Rune's Rust code and not
whole-framework parity — see `docs/RUNE_PARITY.md` for the
matrix and honest limits.

- `view(state) -> El` rebuilt per commit; `runtime_frame`
  commits, lays out (row/col/stack, gap, padding, grow,
  center, absolute), springs retained rects + switch knob by
  element key between commits, `runtime_paint` paints.
- Builders: `el_box/el_text/el_button/el_switch/view_row/
  view_col/view_stack` + setters (`el_key/el_size/el_fill/
  el_radius/el_gap/el_grow/el_center/el_full/el_absolute/
  el_on_press(action_id)/el_checked/el_focusable/el_motion/
  el_child/...`). No stored closures: `on_press` is an integer
  action id the app matches, state stays app-owned.
- Springs: `MOTION_SNAPPY/GENTLE/BOUNCY`, fixed-point analytic
  spring, `spring_new/step/value/velocity/settled`.
- Headless agent modes like Rune: `canvas_save_png` (valid
  PNG, stored-DEFLATE), `view_tree` element dump,
  `runtime_script` (`click/move/key/wait`).
- Example `examples/rune_switch`: `--check` (exit 42),
  `--tree`, `--snap out.png`, `--script "click 160 124;wait
  500"`, X11 window with click/space toggle.
- Trilingual 1:1:1 for every new public name
  (`উপাদান_সুইচ` / `upadan_suich`, `চালক_ফ্রেম` /
  `chalok_frame`, ...), parity programs extended.
- Tests: `sh tests/run.sh` — 20/20 local (builds, dashboard
  pixels, bn/banglish parity, declarative view, rune_switch
  headless, X11 under Xvfb).

## Depth slice (2026-12-20): scroll/grid/wrap/shaping/IME/a11y/components

User gate: "GUI aro depth" (more depth), Rune parity matrix in
`docs/RUNE_PARITY.md` updated row by row.

- **Scroll**: `view_scroll` container, `el_scroll_to/by/x/y`,
  `el_content_w/h`, `el_on_scroll(action)`, retained-scroll opt-in
  (`el_scroll_retained`), wheel via `runtime_wheel`, script
  `wheel X Y DELTA`, X11 wheel buttons 4/5 (`GUI_EV_WHEEL`),
  keyboard arrows/PageUp/PageDown/Home/End on a focused scroll,
  paint clipping (`canvas_clip/canvas_clip_clear`, nested clip
  intersection) + scrollbar thumb, hit-testing clipped to the
  viewport. Virtual lists: `el_virtual(item_h, total)`,
  `el_first_visible`, `virtual_first/virtual_count` — the app
  builds only visible rows, content height is `total * item_h`.
- **Grid + wrap + sizing**: `view_grid(cols)`/`el_columns`
  (equal columns, per-row height), `el_wrap` on row (lines) and
  column (columns), `el_min_size/el_max_size`,
  `el_width_percent/el_height_percent`.
- **Text shaping + wrap**: grapheme-like clusters (base + vowel
  signs + virama/ZWJ conjuncts), preposed ি/ে/ৈ reordering,
  ো/ৌ split around the cluster, cluster advance (marks add no
  width), `text_cluster_count`, `text_shaped` (visual order),
  word wrap `el_text_wrap(max_w)`, `text_wrap_lines`,
  `canvas_text_wrapped`. Honest limit: no conjunct ligature
  glyphs in the bitmap font (parts overlay in one cell), not
  HarfBuzz/Parley, no bidi/font discovery.
- **IME**: `Ime` composition state (`ime_new/feed/backspace/
  preedit/commit/clear/set_preedit/free`) with a built-in
  Avro-like Bangla phonetic subset (`ami` -> আমি, `bangla` ->
  বাংলা, `ki` -> কি, `kemon` -> কেমন), `text_input_ime`, legacy
  text input now accepts Unicode keysyms (incl. X11
  `0x01000000 + codepoint`) and backspaces whole codepoints.
  Honest limit: subset readings (th=থ, dh=ধ, sh=শ), no
  candidate window, no OS IME protocol (XIM/IBus/Wayland).
- **Accessibility**: role and label are separate slots now
  (`el_role` + `el_label`), `a11y_tree` ARIA-shaped dump
  (role/label/checked/selected/value/min/max/focusable/
  disabled/live/rect), `el_live`, `runtime_announce/
  announcement`, `runtime_focus_next/prev/focused_action`
  (Tab/Shift-Tab), disabled elements skip hit + focus.
  Honest limit: no OS accessibility bus (AT-SPI/UIA).
- **Components**: `el_checkbox`, `el_slider` (click + arrow/
  Home/End keys, `runtime_last_value`), `el_progress`,
  `el_input` (placeholder, caret, typing/backspace via
  `runtime_key`, script `type TEXT`, `runtime_text` IME-commit
  path, `runtime_input_text`), `el_card`, `el_badge`,
  `el_divider`, `el_spacer`, `view_tabs`/`el_tab`,
  `el_disabled`, `el_selected`, `el_value/el_get_value/
  el_range/el_step`.
- **Arena leak fixed**: `runtime_frame` frees the previous
  committed tree when a fresh view replaces it; `el_free`,
  `el_live_count`, `runtime_free`, `spring_free`, `ime_free`;
  child-array growth and text-slot replacement free the old
  allocation. Rebuild-loop test: 500 commits, live element
  count stays bounded. Sharing one child between two trees is
  not allowed; do not reuse an `El` after committing a
  different root.
- **Trilingual 1:1:1**: 70 new public names in Bangla and
  Banglish (`দৃশ্য_স্ক্রল`/`drishyo_scroll`,
  `লেখা_পদ্ধতি_চাবি_দাও`/`lekha_poddhati_chabi_dao`, ...),
  parity programs extended. Example `examples/depth`
  (`--check/--tree/--a11y/--snap/--script`, X11 window with
  wheel/keys). Tests: `sh tests/run.sh` — 27/27 local
  (builds, dashboard pixels, bn/banglish parity, declarative
  view + depth asserts, rune_switch + depth headless, X11
  under Xvfb).

## Depth2 slice (2026-12-20): menu/dialog/table/clipboard/drag/bidi/font/GPU/Wayland probe

User gate: "GUI aro depth" again. Package version 0.4.0 (depth3: 0.5.0, see below).
48 new public names, trilingual 1:1:1
(`উপাদান_মেনু`/`upadan_menu`, `ক্লিপবোর্ড_বসাও`/
`clipboard_bosao`, `হরফ_খোঁজো`/`horof_khojo`, ...).
Example `examples/depth2`
(`--check/--tree/--a11y/--snap/--script/--probe`,
`--clipboard-serve TEXT`, `--clipboard-get`, X11 window).

- **Menu/dialog/table**: `el_menu` + `el_menu_item` (header
  toggles, items lay out only when open, item click selects +
  closes + returns its action, Up/Down focus, Escape closes),
  `el_dialog` (modal scrim, title area, outside click returns
  the dialog action as close request and hits nothing else,
  Escape closes, closed dialog is not painted/hit/focused),
  `view_table(cols)` + `el_table_header`/`el_table_cell`
  (equal columns, 28px cells, header/selected fill, click
  selects and stores the cell index in the table value).
  `el_open/el_is_open`. Tree/a11y dumps carry
  `open=`/`expanded=`/`modal`.
- **Drag and drop**: `el_draggable(action)`,
  `el_drop_target(action)`, `runtime_drag_start/move/end`,
  `runtime_dragging/drag_x/drag_y/last_drop`, drag ghost
  painted at pointer +12,+12, script `drag X1 Y1 X2 Y2`.
  Deepest target wins; disabled and closed-dialog subtrees
  are skipped.
- **Clipboard**: in-process store
  (`clipboard_set/get/clear/has/len`), `runtime_copy` /
  `runtime_paste` through the focused input, script
  `copy`/`paste`, and real X11 CLIPBOARD selection ownership:
  `window_clipboard_set` owns the selection,
  `window_clipboard_pump` serves SelectionRequest
  (TARGETS/UTF8_STRING/STRING), `window_clipboard_get`
  converts and reads the property. Proven inter-process
  under Xvfb in `tests/run.sh`. Honest limits: Ctrl+C/Ctrl+V
  are not modifier-wired yet (X11 events carry no modifiers
  in this slice; internal key codes 1000003/1000016 drive
  copy/paste), and other X events arriving during
  `window_clipboard_get` may be discarded.
- **Bidi**: UAX #9 subset over strong LTR/RTL runs
  (Hebrew/Arabic ranges; Arabic-Indic digits weak),
  `text_direction/text_is_rtl/text_bidi_runs/
  text_bidi_visual`, `el_direction(TEXT_DIR_AUTO/LTR/RTL)`;
  RTL text paints in visual order, right-aligned. Honest
  limits: no explicit embeddings/overrides, no Arabic
  joining/shaping or mirrored glyphs, and the embedded
  bitmap font has no Arabic/Hebrew glyphs (fallback cells).
- **Font discovery + sfnt probe**: `font_discover` scans
  `/usr/share/fonts`, `/usr/local/share/fonts`,
  `$HOME/.local/share/fonts`, `$HOME/.fonts` (depth <= 4,
  .ttf/.otf/.ttc, cap 4096; 1849 found on this VM),
  `font_count/font_path_at/font_family_at/font_find`
  (family is the filename stem, not the sfnt `name` table),
  `font_probe_file` (sfnt table count, TTC first font),
  `font_units_per_em` (`head` table), `font_has_codepoint`
  (cmap format 12, then 4). Honest limit: discovery/probe
  only in depth2 — depth3 adds the TTF rasterizer (below);
  still no fontconfig.
- **GPU probe**: `gpu_probe` mask (DRI card/render nodes,
  libvulkan/libEGL/libGL presence, Vulkan ICD dir),
  `gpu_available`, `gpu_renderer` honestly reports CPU
  software rendering with the mask. Depth3 adds the GPU
  batch + GLX consumer (below).
- **Wayland probe**: `wayland_socket_path/
  wayland_available`, `wayland_probe` connects to the
  compositor socket, sends `wl_display.get_registry` +
  `sync`, parses globals (`wl_compositor/wl_shm/
  xdg_wm_base/wl_seat/wl_output/wl_subcompositor` mask),
  `wayland_globals` lists interface names, `gui_backend`
  reports headless/X11/Wayland preference. Proven against
  `tests/fake_wayland`, a fake compositor fixture
  (mask 15). Depth3 adds the real Wayland window backend (below).
  Real-desktop verdict is still the user's.
- Tests: `sh tests/run.sh` — 40/40 local at depth2 (builds incl.
  depth2 + fake_wayland, dashboard pixels, bn/banglish
  parity incl. depth2 slice, declarative view + depth +
  depth2 asserts, depth/depth2 headless modes, Wayland
  registry probe, X11 windows + inter-process clipboard
  under Xvfb).

## Depth3 slice (2026-12-20): Wayland window, TTF rasterizer, GPU batch

User gate: "GUI aro depth" again (chosen over Pirbaba 0.12).
Package version 0.5.0. Backend matrix + Windows/macOS
blockers: `docs/BACKENDS.md`.

- **G2 `$XAUTHORITY`** (calculator dogfood): auth cookie is
  read from `$XAUTHORITY` before `~/.Xauthority`
  (commit `a96c6fe`, parallel G2 worker); `xvfb-run -a
  examples/hello/hello --frames 20` exits 42, now a
  `tests/run.sh` check. TCP X11 displays still unsupported.
- **Wayland real window backend**: registry bind
  (compositor/shm/xdg_wm_base/seat), surface +
  xdg_surface/toplevel (title/app_id, ack_configure,
  ping/pong), wl_shm pool (`memfd_create` + SCM_RIGHTS fd
  passing), ARGB8888 present, frame callback, pointer
  enter/motion/button/axis, keyboard evdev→keysym subset,
  configure/close. `window_open` prefers Wayland, falls back
  to X11; `window_backend/backend_name/gui_platform` report
  truthfully (20 new public names, trilingual 1:1:1 with the
  TTF/batch names below). Proven against the extended
  `tests/fake_wayland` fake compositor: it receives the shm
  fd, checks presented pixels exactly (bg/rect/last), injects
  motion/button/wheel/key/close; client and compositor both
  exit 42. Honest limit: no real compositor in this VM —
  real-desktop Wayland verdict is the user's; no data-device
  clipboard, text-input protocol, or fractional scaling yet.
- **TTF rasterizer**: `ttf_load/free/units_per_em/
  glyph_index/glyph_advance/text_width/draw_text/
  glyph_coverage` — cmap 12/4, loca/glyf simple + composite
  outlines (scale/xy/2x2 transforms; point-matching offsets
  treated as zero), quadratic flattening, 4x4 supersampled
  nonzero-winding AA coverage blended into the canvas,
  hmtx advances. Measured (`examples/depth3 --check`):
  DejaVu Sans 48px coverage A=373, e=401, é=438 (composite),
  space=0, "Agé" drawn width 91, ink 1594 px; Noto Sans
  Bengali অ coverage 714. Honest limits: no hinting, no GSUB
  shaping (conjuncts still overlay via the bitmap path), no
  kerning; bitmap font remains the default text renderer.
- **GPU batch + GLX consumer**: `gpu_batch_new/free/clear/
  quad/quad_count/vertex_count/byte_len/data/vertex_value`
  builds interleaved float32 vertices (x,y,r,g,b,a, 24-byte
  stride, mmap-backed for libc/GL consumers) in the static
  lib; `examples/gpu_glx` (extern GLX/GL, manifest link
  `-l:libGL.so.1 -lX11`) renders immediate-mode shapes plus a
  batch quad into a GLX pbuffer/FBO and verifies exact
  pixels incl. batch orange (255,128,0). Renderer here is
  Mesa llvmpipe — software GL proof of path+format, not
  hardware GPU proof; Vega 7 verdict is the user's. FFI
  limits found: `glReadPixels` exceeds the 6-argument-word
  cap (worked around with `glGetTexImage`);
  `glXCreateNewContext` returns NULL from Pirbaba binaries
  (old-style context works) — creator-chat items, documented
  in the example.
- **Windows/macOS**: reserved backend constants only
  (`GUI_BACKEND_WINDOWS/MACOS`), never claimed by
  `window_open`; exact compiler blockers (PE imports only
  ExitProcess, no user32; Mach-O subset, no Cocoa) in
  `docs/BACKENDS.md`. Not faked, not run-verified.
- Tests: `sh tests/run.sh` — **48/48 local** (builds incl.
  depth3 + gpu_glx, depth3 check, Wayland full-protocol fake
  compositor, xvfb-run G2 check, X11 windows + clipboard,
  GLX render under Xvfb).

## Depth4 slice (2026-12-20): Wayland clipboard, text-input, fractional scaling

User gate: "Wayland depth". Package version 0.6.0.
6 new public functions + 2 event constants, trilingual
1:1:1 (`জানালা_মাপ_হাজারাংশ`/`janala_map_hajarangsho`, …),
parity asserts in view/bn/banglish tests.

- **Clipboard via `wl_data_device`**: `window_clipboard_set`
  creates a `wl_data_source`, offers
  `text/plain;charset=utf-8` + `text/plain`, and calls
  `set_selection` with the latest input serial (tracked from
  keyboard/pointer enter+button); `data_source.send` is
  served from the stored text over the passed fd, `cancelled`
  clears ownership. `window_clipboard_get` tracks the
  selection offer + mimes, `receive`s into a pipe, and reads
  to EOF while dispatching Wayland events (so getting our
  own selection cannot deadlock). Received fds queue in
  arrival order (keymap fd closed, send fd written). X11
  clipboard unchanged. Honest limits: selection only — no
  drag-and-drop consumption, no primary selection
  (`zwp_primary_selection_v1` is a separate protocol).
- **Text-input IME (`zwp_text_input_v3`)**:
  `window_text_input_enable(win,x,y,w,h)` (enable +
  content-type + cursor rectangle + commit),
  `window_text_input_disable`, preedit/commit getters,
  `window_text_input_state` mask (offered/entered/enabled/
  preedit/commit). Events `GUI_EV_TEXT_PREEDIT` (9) /
  `GUI_EV_TEXT_COMMIT` (10); commit replaces preedit, with a
  last-preedit snapshot so queued-event consumers can read
  what was composed; feed commit text to `runtime_text`.
  `delete_surrounding_text` is recorded, not applied to the
  runtime input yet; surrounding text is not sent. If the
  compositor offers no text-input manager, enable returns 0
  and the in-process Avro `Ime` remains the fallback.
- **Fractional scaling**: `wp_fractional_scale_v1`
  `preferred_scale` + `wp_viewport.set_destination`;
  `window_scale_milli` reports 1500 at 150%. The app sizes
  its canvas in physical pixels (logical × milli/1000);
  `window_present` sends the logical destination and
  `damage_buffer`. Without fractional scale, `wl_output`
  integer scale + `set_buffer_scale` is the fallback;
  default 1000.
- **Proof** (`examples/wayland_depth --wayland` against
  `tests/fake_wayland … depth4`, both exit 42, client mask
  127): scale_milli=1500, clipboard get 46 bytes
  (compositor Bangla text) + set 40 bytes read back exact by
  the compositor through `data_source.send`, text-input
  preedit বাং (9 bytes) + commit বাংলা (15 bytes), present
  480x300 physical for logical 320x200 with viewport
  destination verified compositor-side, presented pixels
  exact. Honest limit: still no real compositor in this VM —
  real-desktop Wayland verdict (clipboard/IME/scale on a
  real session) is the user's.
- Tests: `sh tests/run.sh` — **52/52 local** (builds incl.
  wayland_depth, depth4 headless check, fake-compositor
  depth4 protocol run client+server, plus everything from
  depth3).

## Depth5 slice (2026-12-20): GSUB/GPOS Bangla shaping on TTF path

User gate: "GSUB Bangla shaping". Package version 0.7.0.
11 new public functions + `TtfShapedRun` struct, trilingual
1:1:1 (`টিটিএফ_গঠন_করো`/`ttf_gothon_koro`, …), parity
asserts in bn/banglish tests. Example `examples/shaping`.

- **GSUB engine** (pure Pirbaba, no FFI): script/feature/
  lookup traversal (`bng2` preferred, `beng` fallback;
  `latn`/`DFLT` for Latin), coverage + classDef (fmt 1/2),
  lookup types 1 single, 2 multiple, 3 alternate (first),
  4 ligature, 5 contextual + 6 chaining contextual
  (fmt 1/2/3), 7 extension; lookup flags (ignore
  base/ligature/mark, mark-attachment type, mark filtering
  sets) via GDEF glyph/mark-attach classes; nested lookups
  with recursion guard. Reverse-chaining (type 8) not
  implemented (absent from both test fonts).
- **Bengali pipeline**: split-matra decomposition
  (ো = ে + া, ৌ = ে + ৗ), GSUB features in Indic order
  (nukt, akhn, rphf, blwf, half, pstf, vatu, cjct, init,
  pres, abvs, blws, psts) on logical order with
  syllable-scoped matching and half-form syllable-base
  masking (দ্য keeps দ as base, pstf forms য-ফলা), then
  pre-base matra (ি/ে/ৈ) and reph reordering per syllable,
  ZWJ/ZWNJ dropped after shaping. Latin: ccmp, locl, liga,
  clig (dlig/hlig/aalt/salt stay off, like HarfBuzz
  defaults).
- **GPOS subset**: types 1 single adjust, 2 pair (fmt 1/2),
  4 mark-to-base, 5 mark-to-ligature (last component),
  6 mark-to-mark, 7/8 contextual/chaining, 9 extension;
  features kern, dist, abvm, blwm, mark, mkmk. Anchor
  attachment sets x/y offsets in font units.
- **API**: `ttf_shape(face, text) -> TtfShapedRun`,
  `ttf_shaped_count/glyph_at/cluster_at/advance_at/
  x_offset_at/y_offset_at/width_units/free`,
  `ttf_text_width_shaped`, `ttf_draw_text_shaped` (pen
  accumulated in font units). Unshaped API unchanged.
- **Proof**: corpus in `examples/shaping --check` matches a
  HarfBuzz 8.3 oracle (development-time only, expectations
  hardcoded) on glyph IDs, advances and offsets:
  ক্ষ→[129], স্ত্রী→[444,56], বাংলা→[42,54,6,47,54],
  কি→[55,20], কো→[450,20,54], র্ক→[20,131] reph x_off
  −220, দ্য→[37,202], ত্র→[219], ঙ্ক→[304], ক্ত→[287],
  plus র্য/কৃ/কে/কৌ/ক্ষা/স্কুল/শিক্ষা/দ্ধ/জ্ঞ/প্র and
  DejaVu fi→[5042], ffi→[5044], office→[82,5044,70,72].
  Shaped ink 8100 px vs unshaped 10077 px on the test
  canvas (both > 0, different as required).
- **Honest limits**: measured corpus parity, not full
  HarfBuzz/Indic spec parity — no syllable-mask feature
  scoping beyond half-base + syllable-scoped matching, no
  bidi interaction, other Indic scripts untested, no
  hinting, mark-to-ligature attaches to the last component,
  ZWJ half-form requests work only where the font's half
  lookup matches before the ZWJ. Bitmap font remains the
  default text path.
- Tests: `sh tests/run.sh` — **54/54 local** (shaping build
  + corpus check added, plus everything from depth4).

## Depth6 slice (2026-12-20): shaping depth — wider corpus, bidi, shaped el_text

User gate: "Shaping depth chalao". Package version 0.8.0.
6 new public functions, trilingual 1:1:1, parity asserts in
bn/banglish tests. Examples `examples/shaping` (extended)
and `examples/shaped_view` (new).

- **Wider corpus vs HarfBuzz 8.3 oracle** (development-time
  ctypes oracle, expectations hardcoded; glyph IDs,
  advances and x/y offsets all match): ZWJ half-form
  ক্‌য→[134,3,45], র্‌য→[46,65,3,45] (no reph), ক্‌ষ→[134,3,49],
  ত্‌য→[66,45] khanda ta (font ligature consumes the ZWJ);
  ZWNJ broken conjunct ক্‌‍ষ→[20,65,3,49] with visible
  virama x_off −220; nukta য়/ড়/ঢ় precomposed ≡ decomposed
  [70]/[68]/[69]; কাঁ→[20,5,54] candrabindu x_off −220,
  কং/কঃ/অং spacing anusvara/visarga; words বিশ্ববিদ্যালয়,
  বাংলাদেশ, প্রোগ্রামিং, কম্পিউটার, স্বাধীনতা, কৃষ্ণ, দুঃখ;
  digits বাংলা ১২৩, ক 123; single-face Latin+Bangla
  (Latin = .notdef in Noto Bengali, no font fallback).
  Pipeline fixes this forced: basic features → reordering →
  init/pres/abvs/blws/psts phase order (ি-matra width
  variants, e.g. কম্পিউটার ি→494; word-initial-only e/ai
  initial forms, বাংলাদেশ দে→61 vs দেশ→450), ZWJ after
  virama unmasks the half form, ZWJ/ZWNJ block reph, and
  ZWJ/ZWNJ surface as zero-advance invisible glyphs like
  HarfBuzz instead of being dropped.
- **Arabic joining + Hebrew**: joining-type form selection
  (isol/fina/medi/init feature masks) + rlig/calt/liga;
  السلام→[482,1565,448,249,449,3] incl. lam-alef split,
  مرحبا, كتاب all match the Noto Naskh Arabic oracle;
  שלום→[23,124,55,96] with vav kern x_off −10 matches
  Noto Sans Hebrew. RTL runs return visual glyph order.
- **Bidi + shaping**: `ttf_text_width_bidi` /
  `ttf_draw_text_bidi` split strong-direction runs
  (neutrals resolved to neighbours/base, ASCII and
  Arabic-Indic digits form LTR runs), shape each run, and
  place runs in visual order. Asserted: Bangla+Latin
  digits width/draw, Arabic RTL base with digits placed
  as an LTR run (width = run sum), Hebrew run shaping.
- **Shaped `el_text`**: `el_text_ttf(el, path, size)` +
  `el_text_ttf_size` opt a declarative text element into
  shaped TTF rendering — layout width from shaped width,
  greedy wrap on shaped word widths, paint via bidi shaped
  drawing, RTL right-aligned, single-entry face cache.
  Empty path or unloadable font falls back to the bitmap
  path. Tree dump shape unchanged. `examples/shaped_view
  --check` asserts rect widths, wrapped height and ink.
- **Honest limits**: still measured corpus parity, not
  full HarfBuzz/UAX#9 parity — no embeddings/overrides or
  mirrored glyphs, one face per run (no font fallback/
  itemization, missing glyphs stay .notdef), Arabic
  joining covers the core block (presentation forms and
  extended blocks untested, vocalized mark positioning
  only via the GPOS subset), other Indic scripts untested,
  no hinting, mark-to-ligature last component. Bitmap
  font remains the default text path.
- Tests: `sh tests/run.sh` — **56/56 local** (shaped_view
  build + check and extended shaping corpus added, plus
  everything from depth5).

## Depth7 slice (2026-12-20): Windows + macOS backends

User gate: "GUI Windows macOS backend". Package version
0.9.0. Separate subset modules for Win32 and Cocoa (the
Linux `src/lib.prr` cannot compile for PE/Mach-O, and the
subset then had no `mod`, so each module was spliced in
front of the app and built `--target windows`/`macos`;
depth11 turned them into packages, below). Same singleton
API both platforms, 17 public functions trilingual 1:1:1,
parity programs (now `examples/platform_parity/`).

- **Win32**: `RegisterClassExW` + wndproc (close/destroy/
  size/paint, mouse L/R/M, wheel, VK key + `WM_CHAR`),
  `CreateWindowExW` (UTF-8 title converted wide),
  `AdjustWindowRectEx` client sizing, present
  `SetDIBitsToDevice` top-down 32bpp (12 params;
  `StretchDIBits` is 13, over the subset extern cap),
  `PeekMessageW` pump → event ring, `CF_UNICODETEXT`
  clipboard, `GetDpiForWindow` scale (static import: exe
  floor Windows 10 1607+), framebuffer `VirtualAlloc`.
- **Cocoa**: `NSApplication`, `NSWindow` created through
  `NSInvocation` `initWithContentRect:…` — the subset has
  no f64/struct-by-value, so `NSInvocation`
  `setArgument:`/`getReturnValue:` bridges every
  struct/double crossing (content rect, `frame`,
  `locationInWindow`, `backingScaleFactor`, `deltaY`,
  `setContentsScale:`) with IEEE754 conversion in i64 math.
  Present is `CALayer` contents `CGImage` over the
  framebuffer; `nextEventMatchingMask:` poll, mouse/key/
  char/wheel translation, resize via content-view `frame`
  polling, close via `isVisible` (no delegate subclass;
  cannot veto), `NSPasteboard` clipboard.
- **Proof**: host-stub execution in
  `tests/platform_verify_pe.prr + tests/platform_verify_macho.prr` — PE imports exactly
  kernel32/user32/gdi32, recording Win32 stub dispatches
  synchronous `WM_CREATE`/`WM_PAINT`/`WM_DESTROY` through
  the real wndproc thunk, injected move/down/up/key/char/
  wheel/close asserted field-by-field, present pixels and
  clipboard exact, DPI 144 → scale 1500. Mach-O binds
  AppKit/Foundation/CoreGraphics/libobjc/libSystem,
  `objc_msgSend` selector interpreter reads back the
  `NSInvocation` content rect `(0,0,480,320)` and
  `contentsScale` 2.0, scripted NSEvents + resize 640×400
  + close asserted in order. **Not real Windows/macOS
  runs** — loader/user32/AppKit/Retina/signing verdicts
  remain owed on real machines.
- **Compiler problems found** (detail `docs/BACKENDS.md`):
  subset `call_ptr` on x86 targets delivers the fn pointer
  as argument 1 (off-by-one in `be_extern_call`; minimal
  repro exits 7 not 42 on both targets) — worked around
  with direct 6-arg `objc_msgSend` extern and static DPI
  import; and a 64-function cap per subset program, which
  is why the API has one `window_event(field)` getter.
- Tests: `sh tests/run.sh` — **64/64 local** (win32/cocoa
  build + host-stub + parity added, plus everything from
  depth6).

## Depth8 slice (2026-12-20): backend depth

User gate: "Backend depth chalao". Package version 0.10.0.
Both platform modules at 62/64 subset fns; new surface is
one multiplexed `window_ctl(op,a,b)` trilingual (timer,
now_ms, cursor, title, close_allow, text_get, ime_caret,
text_enable) plus event kinds 11 focus / 12 timer (consts
added to `src/lib.prr` trilingual; Linux X11/Wayland focus
emission is follow-up debt).

- **Present scaling**: fb is a fixed logical canvas;
  Win32 DIB-section + `StretchBlt` HALFTONE letterbox
  (bars `PatBlt`), Cocoa `resizeAspect` gravity +
  `contentsScale` tracking; mouse inverse-mapped both.
- **Win32**: focus, `SetTimer`, cursor (`WM_SETCURSOR`),
  title, close veto default, imm32 IME (preedit বাং /
  commit বাংলা exact in stub, no `DefWindowProc` leak),
  pump stops once an event queues so IME text stays valid.
- **Cocoa**: runtime delegate subclass (shouldClose veto,
  willClose, didResize, focus) + `NSView` subclass
  `NSTextInputClient` (insertText/setMarkedText/unmark),
  one multiplexed IMP; poll-deadline timer via
  `clock_gettime`; cursor/title. Blocked honestly:
  struct/double IMP returns (`selectedRange`,
  `firstRect…`) and `setMarkedText:` 7th param — compiler
  problem recorded in `docs/BACKENDS.md`.
- **Proof**: host-stub only, extended scripted sequences
  both platforms; stub calls the real Cocoa IMPs. Real
  Windows/macOS runs still owed. Tests **66/66 local**.

## Depth9 slice (2026-12-20): Linux focus + timer parity

User gate: "Linux focus parity X11 Wayland focus timer
events, tests push report creator". Package version 0.11.0.
Event kinds 11 focus / 12 timer now emit on Linux too, same
field convention as Win32/Cocoa (focus `button` 1 in / 0
out, timer `key` = 1).

- **X11 focus**: `FocusChangeMask` selected; FocusIn/FocusOut
  parsed with detail filtering (Ancestor/Nonlinear only —
  Virtual/Inferior are internal subtree moves,
  Pointer/PointerRoot/None are not this window), deduped by
  state; initial state from `GetInputFocus` after map, with
  pre-reply packets queued for `window_poll` instead of
  discarded. Clipboard pump/get queue focus packets they
  consume instead of swallowing them.
- **Wayland focus**: `wl_keyboard` enter/leave on our
  surface is authoritative (serial tracked as before);
  `xdg_toplevel` configure activated state corroborates and
  can drive focus when no keyboard enter arrives, deduped
  so activated + enter emits one event. Pointer enter/leave
  is not focus.
- **Timer**: trilingual `window_timer_set(win, ms, repeat)`
  + `window_now_ms()` (monotonic `clock_gettime`) +
  `window_focused(win)`, matching platform `window_ctl`
  semantics. `window_poll` timeout is
  `min(caller timeout, timer deadline)` on X11, Wayland and
  headless handles; repeat re-arms drift-aware (deadline
  advances by whole intervals, missed ones skipped),
  one-shot disarms, `timer_set(0)` cancels. Poll-driven,
  no thread/signal; one timer per window.
- **Runtime**: `runtime_event` / `runtime_window_event`
  consume focus/timer in the declarative loop (focus loss
  clears hover/pressed/drag and suspends Wayland text-input,
  focus gain re-enables with the remembered caret);
  `runtime_focused` / `runtime_timer_count` getters.
  Bangla/Banglish wrappers 1:1:1, parity asserts exit 42.
- **Proof**: `examples/focus_timer` — headless 50 ms repeat
  ≥3 fires + cancel + one-shot + monotonic `now_ms`; fake
  Wayland compositor activated + keyboard leave/enter gives
  focus in → out → in; Xvfb second raw-protocol connection
  (`tests/x11_focus.prr`, no xdotool) `SetInputFocus` to the
  window then away gives FocusIn → FocusOut plus ≥3 timer
  events. Platform host-stub tests re-verified green with
  compiler `3af1a211` (`call_ptr` fix, 512-fn cap, subset
  `mod`/`use`); splice removal / named platform API
  landed in depth11 (below). Tests **72/72 local**.
- **Honest limits**: fake compositor + Xvfb only — no real
  Wayland compositor / desktop WM verdict yet; timer fires
  at the app's poll cadence; X11 internal descendant focus
  moves are suppressed by design.

## Depth10 slice (2026-12-20): Wayland DnD + primary selection

User gate: "Wayland DnD primary selection, tests push report
creator". Package version 0.12.0 (gui; Pirbaba compiler
release numbering is separate).

- **Drop target**: `wl_data_device` data_offer/enter/motion/
  leave/drop consumed; accept with best mime (utf-8 text >
  text/uri-list > text/plain), `set_actions` copy only.
  Event kinds 13-16 `GUI_EV_DRAG_ENTER/MOTION/LEAVE/DROP`
  (x/y surface coords, `key` = mime mask, `button` =
  accepted mime bit). Drop payload is received (text and
  uri-list both, when offered) before the drop event is
  delivered, then `finish` + destroy. Getters trilingual:
  `window_drop_text`, `window_drop_mime`,
  `window_drop_files_count`, `window_drop_file_at`
  (uri-list `file://` lines → paths, percent-decode subset,
  comments skipped).
- **Drag source**: `window_drag_start(win, text)` offers
  utf-8/plain/uri-list, copy action, `start_drag` with the
  latest pointer-press serial, no drag icon surface;
  `send` served over fd, `window_drag_state` 0 none /
  1 active / 2 finished / 3 cancelled.
- **Primary selection**: `zwp_primary_selection_v1` bound
  when advertised (manager `create_source` 0 / `get_device`
  1 — source first, like `wl_data_device_manager`),
  `window_primary_available/set/get` trilingual; X11
  PRIMARY atom parity (separate store from CLIPBOARD,
  inter-process proven under Xvfb). No manager global →
  available 0 and set/get return 0, no fake in-process
  store. XDND explicitly out of scope.
- **Runtime**: `runtime_event` tracks OS drag state/coords/
  drop count (`runtime_os_drag_state/x/y`,
  `runtime_os_drop_count`); element drop handling is the
  getter pattern on `GUI_EV_DRAG_DROP`.
- **Bug fixed en route**: received-fd queue counted fds from
  `msg_controllen` (CMSG_SPACE, aligned) instead of
  `cmsg_len`, queueing a bogus fd 0 behind every real fd —
  harmless for a single clipboard send, fatal for the
  second fd transfer. Now counted from `cmsg_len`.
- **Proof**: `examples/dnd_primary` against the fake
  compositor depth10 mode — primary get/set Bangla exact
  both ways, scripted drag enter (60,40) / motion (80,55) /
  drop, drop text Bangla exact, 2 files incl.
  percent-encoded Bangla filename, accept + set_actions +
  finish observed server-side, outgoing drag payload read
  back exact with grab serial 21, `dnd_finished` state;
  client mask 32767, server exit 42. X11 PRIMARY
  inter-process under Xvfb. Bangla/Banglish parity exit 42.
  Tests **78/78 local**.
- **Honest limits**: fake compositor only — no real
  compositor verdict yet; copy action only (no move/ask),
  no drag icon, one drag offer at a time, no XDND.

## Depth11 slice (2026-12-20): splice removal + named platform API

User gate: "Splice removal chalao". Package version 0.13.0.
The Win32/Cocoa backends are now proper packages
`packages/gui_win32` and `packages/gui_cocoa` (entry
`src/lib.prr`), imported with `use gui_win32;` /
`use gui_cocoa;` through path dependencies + `pirbaba
fetch` — no `cat` splice anywhere in build, tests, docs or
examples (asserted in `tests/run.sh`). Examples
`examples/win32_hello`, `examples/cocoa_hello` and parity
programs `examples/platform_parity/{win32,cocoa}.prr` are
packages with their own `pirbaba.toml`. Module-resolution
limit found: compiler `mod`/`use` paths resolve downward
from the importing file plus std/vendor roots — no
parent-directory traversal, and subset `use x as y;`
renames are not applied — so package dependencies are the
honest shape (documented in `docs/BACKENDS.md`, no compiler
patch).

- **Named API** replaces the depth8 multiplexed
  `window_ctl(op,a,b)` as the public surface, both
  platforms, trilingual 1:1:1 (32 public fns per language):
  `window_timer_set`, `window_now_ms`, `window_cursor_set`,
  `window_title_set`, `window_close_allow`,
  `window_text_get`, `window_ime_caret_set`,
  `window_text_enable`, plus named event getters
  `window_event_x/y/key/button/w/h`. `window_ctl` remains
  as a deprecated compatibility wrapper. Parity programs
  now assert through the named Bangla/Banglish API.
- **Dynamic DPI** (Win32): `GetDpiForWindow` resolved via
  `GetModuleHandleW` + `GetProcAddress` + `call_ptr`
  (fixed in compiler `3af1a211`), `GetDeviceCaps`
  LOGPIXELSX system-DPI fallback pre-1607. No static
  1607+ import (stub asserts it stays out of the import
  table and that `call_ptr` delivers the real hwnd);
  exe floor is now Vista+ (`GetTickCount64`). Fallback is
  system DPI, not per-monitor, virtualized if the process
  is not DPI-aware. Stub fallback run
  (`PIRBABA_STUB_NO_DPI_PROC=1`) proves the pre-1607 path.
- **Selector cache** (Cocoa): 160-entry content-keyed
  `cocoa_sel` cache over all 115 selector call sites
  (host-stub objc/C calls 563→354 hello, 593→375 parity).
- **Fn budget**: packages 104/105 of 512 fns (was 62/64 in
  the cap era); headroom asserted in `tests/run.sh`.
- **Proof**: host-stub only, same asserts as depth8
  (pixels/events/clipboard/IME/focus/timer exact) plus
  fetch checks and the DPI fallback run. Tests
  **83/83 local** (was 78; +3 fetch, +DPI fallback,
  +no-splice assert). Real
  Windows/macOS runs still owed; Cocoa struct/double IMP
  blocker unchanged.

## Depth12 slice (2026-12-21): Win32/Cocoa menus + drag-and-drop

User gate: "Backend menus DnD Win32 Cocoa" (go-ahead given
twice after execution-risk flags; proof compiler built from
the pirbaba seed into `/tmp` because the shared
`~/workspace/pirba/pirbaba` binary was 4096-byte truncated
by parallel compiler work — compiler tree untouched).
Package version 0.14.0. Same builder/getter API both
platforms, trilingual 1:1:1 (46 public fns per language),
event kind 17 `GUI_EV_MENU` added trilingual to the Linux
library consts too.

- **Menus**: `window_menu_begin/item(id,label_utf8)/
  separator/submenu_begin(label)/submenu_end/end/
  check(id,on)/enable(id,on)`; choice arrives as kind 17,
  `key` = item id. Win32 native `CreateMenu`/
  `AppendMenuW`/`SetMenu`/`DrawMenuBar`, `WM_COMMAND`,
  `CheckMenuItem`/`EnableMenuItem` (unknown id → 0).
  Cocoa `NSMenu`/`NSMenuItem`, automatic app submenu
  ("Pirbaba" + Quit), target/action IMP with tag = id,
  registry for check/enable. Bangla labels exact in stub.
- **Drop target**: kinds 13 enter / 14 motion / 15 leave /
  16 drop, fb coords, copy only, payload captured before
  kind 16, both text and files kept when offered.
  `window_drop_text/mime/files_count/file_at` getters
  (mime `text/plain;charset=utf-8` or `text/uri-list`).
  Win32 OLE `IDropTarget` vtable in a static buffer,
  `IDataObject` `CF_UNICODETEXT` + `CF_HDROP` via
  `DragQueryFileW`, `WM_DROPFILES` fallback when OLE
  registration fails. Cocoa `registerForDraggedTypes:`
  (utf8 text + file-url) + `NSDraggingDestination` IMPs,
  location through the `NSInvocation` bridge, pasteboard
  string + file URLs.
- **Drag source**: `window_drag_start(text_utf8)` +
  `window_drag_state()` 0/1/2/3. Win32 `IDataObject` +
  `IDropSource` + blocking `DoDragDrop` (offers
  `CF_UNICODETEXT`/`CF_TEXT`, `EnumFormatEtc` =
  `E_NOTIMPL`); Cocoa `NSDraggingItem` +
  `beginDraggingSessionWithItems:event:source:` (needs a
  current mouse event; session ends async, state via
  `draggingSession:endedAtPoint:operation:`).
- **Compiler problems found** (docs/BACKENDS.md 5+6):
  PE subset caps static extern declarations at 64
  (65th = generic subset error) — ole32/shell32 resolved
  dynamically, package exactly at 64; subset per-fn
  locals cap ~60 same-scope — Cocoa `window_open` split
  into helpers. Both with minimal repros for pirbaba-lang.
- **Proof**: `examples/platform_menu_dnd/{win32,cocoa}.prr`
  host-stub scripted (menu labels/WM_COMMAND or NSMenu
  titles/action IMP, OLE DragEnter/Over/Drop or dragging
  IMPs with Bangla text + 2 files exact, outgoing payload
  read back exact, exit 42). Host-stub only — real
  Windows/macOS runs still owed, Cocoa struct/double IMP
  blocker unchanged.
  Tests **88/88 local** (was 83; +fetch, +2 builds,
  +2 host-stub runs).

## Depth13 slice (2026-12-21): package publish

User gate: "Package publish chalao". Published with pirbaba
0.12.0-dev (0.12.0 release running in parallel; compiler
tree/binary untouched). No public registry server exists, so
the honest publish path is the local-directory registry
committed at `registry/` in this repo — consumer clones,
sets `PIRBABA_REGISTRY`, `pirbaba add gui@0.14.2` (or
`gui_win32`/`gui_cocoa`), `fetch`, build. Detail:
`docs/PUBLISHING.md`; re-publish via `scripts/publish.sh`.

- **Published**: `gui`, `gui_win32`, `gui_cocoa` 0.14.2 (0.14.1 code-identical, docs-only bump)
  source packages, MIT, unsigned (no signing key yet).
  0.14.0 published first, then `gui` 0.14.0 **yanked**:
  `candles_draw` used move-out `vec_get_ref` on a `&Vec`,
  rejected by the current compiler's stricter `&`/`&mut`
  checking and silently zeroing candles before. Fixed with
  a non-mutating read; lockstep bump to 0.14.1.
- **Consumer proof** (outside the repo): fresh consumers
  added/fetched all three from `registry/`; Linux hello
  built and ran under Xvfb exit 42, Win32 consumer built
  PE32+ exe, Cocoa consumer built Mach-O. Lock checksums
  recorded. Measured limit: `add` against a tampered
  registry copy succeeded — first-add checksum enforcement
  is a compiler problem (see PUBLISHING.md).
- **Prebuilt `.prlib` blocked** (compiler problems, exact
  repros in PUBLISHING.md): `publish --prebuilt` segfaults
  on library source > 256 KiB (gui is 583,531 bytes; also
  538 fns > 512-entry table), and subset-only packages
  abort because the native artifact is required first even
  though `--target-lib windows|macos` builds standalone.
  No fake artifacts shipped.

## Depth14 slice (2026-12-21): hosted registry

User gate: "Hosted registry chalao". The Pirbaba HTTP
registry read path is plain GETs (`/index/<name>`,
`/packages/<name>/<version>/meta|files|files/<rel>`,
`/owners/<name>`, `/search/<query>`), so the registry is a
static tree on GitHub Pages:
**https://pirbaba-lang.github.io/pirbaba-registry**
(repo `Pirbaba-lang/pirbaba-registry`, MIT). gui/gui_win32/
gui_cocoa 0.14.0-0.14.2 migrated byte-identical (checksums
unchanged, `gui` 0.14.0 still yanked); publish = git commit
to the registry repo + `scripts/build_static.prr` there, no
anonymous publish API. Detail: `docs/PUBLISHING.md`.

- **Proof**: live Pages endpoints 200 (index/meta/files/
  lib/search), hosted bytes sha256-identical to the local
  tree (9/9 sampled); consumer add/fetch/build/run exit 42
  + PE/Mach-O + search/info proven against the identical
  static tree served locally. Pirbaba-client HTTPS fetch
  from this VM is blocked by its proxy-only egress (the
  client has no proxy support — compiler problem in
  PUBLISHING.md); real-network client fetch still owed.
- **Static limits**: search answers generated keyword
  tokens only (arbitrary substring = 404), packages
  unsigned source-only, Pages propagation delay after push.
