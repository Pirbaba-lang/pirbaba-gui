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
| Flexbox + Grid + Block layout (`rune-layout`) | row/col/stack flex-like: fixed, grow weights, gap, padding, center, absolute | partial: no grid, no wrap, no min/max, no % |
| `.fill/.radius/.color/.font` | `el_fill/el_radius/el_color/el_border/el_font_scale` | done (bitmap font, integer scale) |
| `.role/.label/.checked/.focusable` (a11y) | `el_role/el_label/el_checked/el_focusable`, tree dump shows them | partial: no OS accessibility tree |
| `.on_press(closure)` | `el_on_press(action_id)`, `runtime_click/key/script` return id | done, different shape (no stored closures) |
| `.motion(SNAPPY)` springs, animate without view | `el_motion(MOTION_SNAPPY/GENTLE/BOUNCY)`, retained rect + switch-knob springs, `spring_new/step/value/velocity/settled` | done (fixed-point analytic spring) |
| Headless PNG snap (`--snap`) | `canvas_save_png[_string]`, `rune_switch --snap path` | done (stored-DEFLATE PNG, uncompressed) |
| Element tree dump (`--tree`) | `view_tree[_save]`, `rune_switch --tree` | done |
| Scripted input (`--script`) | `runtime_script[_string]`: `click/move/key/wait`, `;` or newline separated | done (subset) |
| GPU renderer, shaders, effects | software canvas + raw X11 PutImage | not copied; CPU only |
| Text shaping (Parley), font discovery | embedded 16x16 bitmap, ASCII + Bangla codepoints, no shaping | not copied; known hard problem |
| macOS/Windows/Linux/iOS/Android/web hosts | Linux X11 only (+ headless) | partial |
| Component kit (`rune-kit`), headless ARIA primitives | label/button/text-input/switch/chart widgets | partial |
| Scroll, virtual lists, text editing/IME, clipboard, drag | text input basic; rest absent | not copied |
| Hot reload, CLI, bundling | none | not copied |
| Trilingual API | every public name EN = Bangla = Banglish 1:1:1 | Pirbaba-only, done |

## Verification

`sh tests/run.sh` (local, no CI in this repo): builds dashboard,
hello, rune_switch, bn, banglish, view packages; dashboard pixel
check; declarative view test (spring settle + bouncy overshoot,
row grow layout, absolute knob, tree dump, scripted click,
keyboard tab+space, PNG); rune_switch `--check/--tree/--snap/
--script`; X11 windows under Xvfb when available.

## Honest limits

- Springs animate rect and switch knob only, not colour/opacity.
- Layout is one pass, no intrinsic text wrapping, no grid.
- PNG is valid but uncompressed (stored DEFLATE blocks).
- Hit testing is deepest-first by paint order; no pointer
  capture, hover state is not retained per element.
- Element records leak per rebuild (arena style); a long-running
  app rebuilding at 60fps will grow memory. Freeing a tree is
  future work.
- Bangla shaping still absent (see README).
