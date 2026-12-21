# gui_win32 — Pirbaba GUI Windows backend

Subset-target Win32 window backend for the Pirbaba GUI library:
window/present/poll, clipboard, IME, timer, cursor/title,
letterbox scaling, dynamic DPI, native menus, OLE drag-and-drop.
46 public functions per language, trilingual
English = Bangla = Banglish 1:1:1, same event kinds as Linux
`gui` (0–17).

## Install (registry in the pirbaba-gui repo)

There is no public Pirbaba registry server yet. The published
packages live in the `registry/` directory of
<https://github.com/Pirbaba-lang/pirbaba-gui>; clone it and point
the compiler at that directory:

```sh
git clone https://github.com/Pirbaba-lang/pirbaba-gui
export PIRBABA_REGISTRY="$PWD/pirbaba-gui/registry"
pirbaba add gui_win32@0.14.2
pirbaba fetch
pirbaba build --target windows main.prr app.exe
```

```pirbaba
use gui_win32;
```

Honest limits: source package (no prebuilt `.prlib` yet — see
`docs/PUBLISHING.md` in the repo for the compiler blockers),
unsigned, host-stub proven only; real Windows run unverified.
MIT licence.
