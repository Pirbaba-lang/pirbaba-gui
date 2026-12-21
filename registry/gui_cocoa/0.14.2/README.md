# gui_cocoa — Pirbaba GUI macOS backend

Subset-target Cocoa window backend for the Pirbaba GUI library:
window/present/poll, clipboard, IME, timer, cursor/title,
letterbox scaling, Retina scale, native NSMenu menus,
NSDragging drag-and-drop. 46 public functions per language,
trilingual English = Bangla = Banglish 1:1:1, same event kinds
as Linux `gui` (0–17).

## Install (registry in the pirbaba-gui repo)

There is no public Pirbaba registry server yet. The published
packages live in the `registry/` directory of
<https://github.com/Pirbaba-lang/pirbaba-gui>; clone it and point
the compiler at that directory:

```sh
git clone https://github.com/Pirbaba-lang/pirbaba-gui
export PIRBABA_REGISTRY="$PWD/pirbaba-gui/registry"
pirbaba add gui_cocoa@0.14.2
pirbaba fetch
pirbaba build --target macos main.prr app
```

```pirbaba
use gui_cocoa;
```

Honest limits: source package (no prebuilt `.prlib` yet — see
`docs/PUBLISHING.md` in the repo for the compiler blockers),
unsigned, host-stub proven only; real macOS run unverified,
IME candidate rect blocked on subset struct/f64 signatures.
MIT licence.
