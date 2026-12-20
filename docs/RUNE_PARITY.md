# Rune architecture parity

Reference: https://github.com/anomalyco/rune (MIT, © Anomaly),
cloned 2026-12-20 at `ac407d47` for architecture study. User
order: "for gui copy this". This is an architecture copy in
Pirbaba, not a port of Rune's Rust code and not feature parity
with the whole framework. Rune is a huge multi-platform GPU
framework; this slice copies its core programming model.

## The model copied

Rune README, in one line: a native UI framework "with its own
renderer, text, layout and springs. Every app can run headless,
so an agent can render to PNG, dump the element tree and drive
it with scripted input." The app is a pure view function:

```rust
fn view(s: &State, _: &mut Cx<State>) -> El { ... }
```

rebuilt on every commit; retained identity by key; layout,
springs, paint and hit-testing live in the runtime; views never
run just to animate.

Pirbaba version (`src/lib.prr`, example `examples/rune_switch`):

```pirbaba
fn view(on: i64) -> El {
  let label: El = el_text("Lights on");
  let sw: El = el_switch();
  let a: i64 = el_key(&sw, "switch");
  let b: i64 = el_checked(&sw, on);
  let c: i64 = el_on_press(&sw, 1);
  let root: El = view_col();
  let d: i64 = el_full(&root);
  let e: i64 = el_center(&root);
  let f: i64 = el_gap(&root, 16);
  let g: i64 = el_child(&root, &label);
  let h: i64 = el_child(&root, &sw);
  return root;
}
```

Builder calls are statements, not chained methods, because
Pirbaba has no method chaining on returned temporaries in this
slice. `on_press` carries an integer action id instead of a
closure; the app matches the id and mutates its own state,
then rebuilds the view. State ownership is the same as Rune's.

## Parity matrix

| Rune | Pirbaba GUI | State |
|---|---|---|
| `view(state) -> El`, rebuild per commit | `view(...) -> El`, `runtime_frame` commit | done |
| `el()/text()/col()/row()` builders | `el_box/el_text/el_button/el_switch/view_row/view_col/view_stack` | done (subset) |
| `.key()` retained identity | `el_key`, runtime spring table by key hash (512 entries) | done |
| `.size/.w_full/.h_full/.gap/.center/.absolute` | `el_size/el_full/el_gap/el_padding/el_center/el_absolute/el_grow` | done |
| Flexbox + Grid + Block layout (`rune-layout`) | row/col/stack flex-like: fixed, grow weights, gap, padding, center, absolute; `view_grid(cols)`, `el_wrap` row/col, `el_min_size/el_max_size`, `el_width_percent/el_height_percent` | partial: equal-column grid only, no track sizing/fr, no block layout |
| `.fill/.radius/.color/.font` | `el_fill/el_radius/el_color/el_border/el_font_scale` | done (bitmap font, integer scale) |
| `.role/.label/.checked/.focusable` (a11y) | `el_role` + `el_label` separate, `a11y_tree` ARIA-shaped dump, `el_live`, `runtime_announce`, focus next/prev, disabled skips hit/focus | partial: no OS accessibility bus (AT-SPI/UIA) |
| `.on_press(closure)` | `el_on_press(action_id)`, `runtime_click/key/script` return id | done, different shape (no stored closures) |
| `.motion(SNAPPY)` springs, animate without view | `el_motion(MOTION_SNAPPY/GENTLE/BOUNCY)`, retained rect + switch-knob springs, `spring_new/step/value/velocity/settled` | done (fixed-point analytic spring) |
| Headless PNG snap (`--snap`) | `canvas_save_png[_string]`, `rune_switch/depth --snap path` | done (stored-DEFLATE PNG, uncompressed) |
| Element tree dump (`--tree`) | `view_tree[_save]`, `a11y_tree`, `rune_switch/depth --tree/--a11y` | done |
| Scripted input (`--script`) | `runtime_script[_string]`: `click/move/key/wait/wheel/type/focus/drag/copy/paste`, `;` or newline separated | done (subset) |
| GPU renderer, shaders, effects | software canvas + X11 PutImage / Wayland shm present; `gpu_batch_*` interleaved float vertex batch in lib + `examples/gpu_glx` GLX consumer (batch quad pixel-verified, Mesa llvmpipe here) | partial: no shaders/effects/Vulkan, hardware GPU verdict user's |
| Text shaping (Parley), font discovery | cluster segmentation, preposed ি/ে/ৈ reorder, ো/ৌ split, cluster advance, word wrap (`el_text_wrap`) on embedded 16x16 bitmap; bidi subset (`text_direction/bidi_runs/bidi_visual`, RTL visual-order paint); font discovery + sfnt probe (`font_discover/find/probe_file/units_per_em/has_codepoint`) | partial: no conjunct ligature glyphs (overlay), no Arabic joining/glyphs, TTF glyf rasterizer (`ttf_load/draw_text/glyph_coverage`, AA, composite glyphs) for direct text; no GSUB/HarfBuzz, no fontconfig |
| macOS/Windows/Linux/iOS/Android/web hosts | Linux X11 + Wayland (xdg-shell/shm) windows, headless; Windows/macOS reserved constants + `docs/BACKENDS.md` blockers | partial: Wayland fake-compositor proven only, no Win/mac backend |
| Component kit (`rune-kit`), headless ARIA primitives | checkbox/slider/progress/input/card/badge/divider/spacer/tabs + label/button/switch/chart + menu/menu-item/dialog/table/cell, roles/labels/expanded/modal in a11y tree | partial: no tree component, equal-column table only |
| Scroll, virtual lists, text editing/IME, clipboard, drag | `view_scroll` (wheel/keys/clip/scrollbar/retained), virtual list helpers, declarative input + IME composition (Bangla phonetic subset), clipboard store + X11 CLIPBOARD selection (inter-process proven), drag/drop with ghost + script `drag/copy/paste` | partial: Ctrl+C/V not modifier-wired, no OS IME protocol |
| Hot reload, CLI, bundling | none | not copied |
| Trilingual API | every public name EN = Bangla = Banglish 1:1:1 | Pirbaba-only, done |

## Verification

`sh tests/run.sh` (local, no CI in this repo): builds dashboard,
hello, rune_switch, depth, depth2, bn, banglish, view,
fake_wayland packages; dashboard pixel check; declarative view
test (spring settle + bouncy overshoot, row grow layout,
absolute knob, tree dump, scripted click, keyboard tab+space,
PNG, depth asserts: shaping clusters/reorder, grid, row wrap,
percent/min/max, scroll clamp/wheel/clip/virtual, components,
a11y tree, announce, slider/input keyboard, disabled, IME
ami/bangla/kemon, arena rebuild loop; depth2 asserts:
menu/dialog/table, drag+ghost, clipboard copy/paste, bidi
direction/runs/visual, font discovery/sfnt/cmap, GPU/Wayland/
backend probes); bn/banglish parity incl. depth2 slice;
rune_switch + depth + depth2 `--check/--tree/--a11y/--snap/
--script/--probe`; Wayland registry probe against the fake
compositor (mask 15); X11 windows + inter-process CLIPBOARD
selection under Xvfb when available. 40/40 on 2026-12-20.

## Honest limits

- Springs animate rect and switch knob only, not colour/opacity.
- Layout is one pass; grid columns are equal width only.
- PNG is valid but uncompressed (stored DEFLATE blocks).
- Hit testing is deepest-first by paint order; no pointer
  capture, hover state is not retained per element.
- Element trees are freed on the next commit (`runtime_frame`
  owns the committed tree); sharing a child between trees or
  reusing an `El` after a different root commits is not allowed.
- Bangla shaping is a subset: clusters + reordering + wrap,
  conjunct parts overlay (no ligature glyphs). Bidi is a
  strong-run UAX #9 subset: no embeddings/overrides, no
  Arabic joining/shaping, no Arabic/Hebrew glyphs in the
  bitmap font.
- TTF rasterizer has no hinting/GSUB/kerning; bitmap font
  remains the default text path.
- GPU batch + GLX example run on Mesa llvmpipe here
  (software GL); Wayland is fake-compositor proven, real
  desktop verdict pending. Windows/macOS reserved only.
- Clipboard Ctrl+C/Ctrl+V are not modifier-wired yet.
- IME is a phonetic subset with no candidate window or OS IME
  protocol; a11y is a headless tree, no OS accessibility bus.
