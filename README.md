# Pirbaba GUI — full GUI library for the Pirbaba language

User chose: full Pirbaba GUI library as the target, 100 agents. Not a web
GUI shortcut, not SDL FFI as the end state (FFI may be a probe, not the
product). The trading bot's Pirbaba variant is the first real consumer;
its dashboard (chart, positions, P&L, risk panel) is the acceptance app.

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
- **Packaging**: `pirbaba.toml` (`gui` 0.1.0, entry
  `src/lib.prr`); path-dependency consumption proven by the
  examples, and source publish to a local registry + consumer
  `add gui@^0.1.0` + build + run proven. **Prebuilt `.prlib`
  not yet**: `publish --prebuilt` fails with "module not found /
  ineligible surface" because the library does `use std;` and the
  prebuilt builder does not resolve it in this environment;
  consumers fall back to source (reason 7). Fixing that is a
  compiler/packaging question, recorded here, not hidden.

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
- `.prlib` prebuilt publish blocked as recorded above.
- Next: real-PC X11 verdict, then shaping research slice or
  Wayland, per user gate. R23-R25 compiler fixes are queued
  separately in pirbaba-lang and were not touched here.
