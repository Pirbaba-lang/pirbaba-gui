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
