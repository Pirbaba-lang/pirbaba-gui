# Window backends — what is real, what is host-stub proven

Linux dispatch (`src/lib.prr`, gui 0.14.0): Wayland first when
`$WAYLAND_DISPLAY` resolves to a live socket, X11 fallback,
headless otherwise. `window_backend(win)` reports the backend
that actually opened; `gui_backend()` reports the preference;
`backend_name` / `gui_platform` describe the build truthfully.

Windows/macOS are **separate subset packages**, not part of
the Linux library: `src/lib.prr` is Linux-syscall code and
cannot compile for the PE/Mach-O subset. Depth11 removed the
splice-in shape: each backend is a proper package
(`packages/gui_win32`, `packages/gui_cocoa`, entry
`src/lib.prr`) imported with `mod`/`use` through a path (or
registry) dependency, exactly like the Linux `gui` package:

```toml
[dependencies]
gui_win32 = { path = "packages/gui_win32" }
# or gui_cocoa = { path = "packages/gui_cocoa" }
```

```pirbaba
use gui_win32;   // or: use gui_cocoa;
```

```sh
pirbaba fetch    # vendors the package into vendor/
pirbaba build --target windows main.prr app.exe
pirbaba build --target macos main.prr app
```

Module-resolution note (compiler `3af1a211`): `mod`/`use`
paths resolve downward from the importing file
(`<dir>/<path>.prr`), then std/vendor search roots
(`vendor/<name>/src/lib.prr` relative to the importing dir,
cwd, or `<dir>/../../`); there is no parent-directory
(`super`/`..`) traversal, which is why the backends are
packages consumed via `fetch` rather than relative imports
from `examples/`. `use x as y;` alias renames are not
applied in subset targets. Names are global after splice
(the compiler's module mechanism), so one backend per
program.

Both expose the same singleton API (one window; i64 state in
static buffers), 46 public fns per language, trilingual
EN = Bangla = Banglish 1:1:1:
`window_open(title_utf8, w, h)`, `window_is_open/backend/
width/height/pixels/fill/rect/set_pixel/pixel/present`,
`window_poll(timeout_ms)` → event kind (same numbers as Linux
`GUI_EV_*`: 0 none, 1 expose, 2 close, 3 key, 4/5 mouse
down/up, 6 move, 7 resize, 8 wheel, 9 text preedit,
10 text commit, 11 focus, 12 timer, 13-16 drag
enter/motion/leave/drop, 17 menu), named event getters
`window_event_x/y/key/button/w/h` (older
`window_event(field)` 0..5 kept), `window_close`,
`window_scale_milli`, `window_clipboard_set/get`, and the
depth11 named control API: `window_timer_set(ms,repeat)`,
`window_now_ms()`, `window_cursor_set(kind)`,
`window_title_set(utf8)`, `window_close_allow(0/1)`,
`window_text_get(out,cap)`, `window_ime_caret_set(x,y)`,
`window_text_enable(0/1)`. The depth8 multiplexed
`window_ctl(op,a,b)` (ops 1..8 in that order) remains as a
deprecated compatibility wrapper; new code should use the
named fns. Depth12 adds menus + drag-and-drop, same API
both platforms: `window_menu_begin/item(id,label_utf8)/
separator/submenu_begin(label)/submenu_end/end/
check(id,on)/enable(id,on)` (choice = kind 17
`GUI_EV_MENU`, `key` = item id; macOS gets an automatic
app submenu first, builder top level should be submenus),
drag kinds 13-16 with fb coords and copy action only,
payload captured before kind 16, both text and files kept
when offered (Linux keeps the accepted mime only):
`window_drop_text/mime/files_count/file_at(i,out,cap)`,
`window_drag_start(text_utf8)`, `window_drag_state()`
(0 none, 1 active, 2 dropped, 3 cancelled). Win32 menu is
native `CreateMenu`/`AppendMenuW`/`SetMenu` + `WM_COMMAND`;
drop target is OLE `IDropTarget` (vtable in a static
buffer, `IDataObject` `CF_UNICODETEXT` + `CF_HDROP`,
`DragQueryFileW`) with `WM_DROPFILES` as fallback when OLE
registration fails; drag source is `IDataObject` +
`IDropSource` + blocking `DoDragDrop` (offers
`CF_UNICODETEXT`/`CF_TEXT`; `EnumFormatEtc` is
`E_NOTIMPL`). ole32/shell32 are resolved dynamically
(`LoadLibraryW` + `GetProcAddress` + `call_ptr`) because
the PE subset caps static extern declarations at 64 and
the package sits exactly at 64 (compiler problem 5).
Cocoa menu is `NSMenu`/`NSMenuItem` with target/action IMP
+ tag; drop target is `registerForDraggedTypes:` +
`NSDraggingDestination` IMPs (location via `NSInvocation`,
pasteboard string + file URLs); drag source is
`NSDraggingItem` + `beginDraggingSessionWithItems:event:
source:` (needs a current mouse event, ends async via
`draggingSession:endedAtPoint:operation:`).
Bangla/Banglish mirrors follow the Linux
spellings where they exist (`জানালা_সময়_বসাও` /
`janala_somoy_bosao`, `জানালা_এখন_মিলিসেকেন্ড` /
`janala_ekhon_milisekend`, …).
The framebuffer is a fixed logical ARGB8888 canvas sized at
open; present letterbox-scales it to the client (Win32
`StretchBlt` HALFTONE from a DIB section, Cocoa layer
gravity `resizeAspect`) and mouse coords are inverse-mapped
to fb coords. KEY button: 1 down, 0 up, 2 char; FOCUS
button 1 gained / 0 lost; TIMER key = 1.

| Backend | Constant | State |
|---|---|---|
| Headless | `GUI_BACKEND_HEADLESS` (0) | real (canvas/PPM/PNG); depth9 timer works on the headless handle through `window_poll` sleep until `window_close` |
| X11 | `GUI_BACKEND_X11` (1) | real: raw protocol, unix socket, MIT-MAGIC-COOKIE-1 from `$XAUTHORITY` else `~/.Xauthority` (G2, commit `a96c6fe`), PutImage present, events, CLIPBOARD + PRIMARY selection (depth10, separate stores), depth9 focus (`FocusChangeMask`, FocusIn/FocusOut Ancestor/Nonlinear only, `GetInputFocus` initial state) + poll-integrated timer. TCP displays (`host:0`) unsupported. |
| Wayland | `GUI_BACKEND_WAYLAND` (2) | real client: registry bind (`wl_compositor`/`wl_shm`/`xdg_wm_base`/`wl_seat` + depth4 `wl_data_device_manager`/`zwp_text_input_manager_v3`/`wp_fractional_scale_manager_v1`/`wp_viewporter`/`wl_output`, each optional), `wl_surface` + `xdg_surface`/`xdg_toplevel` (title/app_id, ack_configure, ping/pong), `wl_shm` pool via `memfd_create` + `SCM_RIGHTS` fd passing, ARGB8888 present, frame callback, pointer, keyboard (evdev→keysym subset), configure/close, depth9 focus (`wl_keyboard` enter/leave authoritative, `xdg_toplevel` activated corroborating) + poll-integrated timer. Depth4: clipboard selection via `wl_data_device` (set with input serial, send served over fd, get via offer receive+pipe). Depth10: drag-and-drop (enter/motion/leave/drop events 13-16, accept utf-8 > uri-list > plain, copy action only, drop text+uri-list received before event delivery, finish+destroy; `window_drag_start` source with pointer-press serial, no drag icon) and primary selection (`zwp_primary_selection_v1` when advertised, manager create_source 0 / get_device 1; unavailable → honest 0, no in-process fake). XDND out of scope. text-input-v3 IME (enable/cursor-rect, preedit/commit events + getters; delete-surrounding recorded not applied, surrounding text not sent), fractional scaling (`preferred_scale` → `window_scale_milli`, viewport destination = logical size, physical canvas; `wl_output` integer scale + `set_buffer_scale` fallback). Proven against the in-repo fake compositor (`tests/fake_wayland`, depth3 pixels/input + depth4 clipboard Bangla set/get, preedit/commit, 150% scale + destination check, depth10 primary Bangla set/get + scripted drag/drop + outgoing drag payload); **not yet run on a real compositor** — real-desktop verdict is the user's. No subsurface/decoration negotiation yet. |
| Windows | `GUI_BACKEND_WINDOWS` (3) | **implemented subset package** `packages/gui_win32` (depth11 module): wndproc close/destroy/size/paint/erase, mouse L/R/M + wheel (inverse letterbox mapping), VK key + `WM_CHAR` (`VK_PROCESSKEY` filtered), focus in/out, `WM_TIMER`, cursor via `WM_SETCURSOR`, IME via imm32 (`WM_IME_START/COMPOSITION/END` consumed, never `DefWindowProc`, so no duplicate commit; preedit/commit UTF-8 exact, candidate caret via `ImmSetCompositionWindow`), `CreateWindowExW` wide title, present `StretchBlt` (11 params, HALFTONE + `PatBlt` bars) from a cached `CreateDIBSection` framebuffer, pump stops dispatching once an event is queued (IME buffers stay valid until read), clipboard `CF_UNICODETEXT`, DPI dynamic `GetDpiForWindow` via `GetProcAddress`+`call_ptr` with `GetDeviceCaps(LOGPIXELSX)` system-DPI fallback (**exe floor Vista+**, `GetTickCount64`; fallback is not per-window/per-monitor and is virtualized if the process is not DPI-aware), close vetoed by default (`window_close_allow(1)` opts into OS destroy), depth12 native menus (`WM_COMMAND` kind 17) + OLE drag-and-drop (IDropTarget/IDataObject/IDropSource, WM_DROPFILES fallback, ole32/shell32 dynamic). Host-stub proven; **not yet run on real Windows**. |
| macOS | `GUI_BACKEND_MACOS` (4) | **implemented subset package** `packages/gui_cocoa` (depth11 module): `NSApplication`, `NSWindow` via `NSInvocation` (struct/double bridge), runtime delegate subclass (`objc_allocateClassPair` + one multiplexed IMP: `windowShouldClose:` veto, `windowWillClose:`, `windowDidResize:`, become/resign key focus) and `NSView` subclass conforming to `NSTextInputClient` (`insertText:`/`setMarkedText:`/`unmarkText` preedit/commit, `keyDown:` → `inputContext handleEvent:` when text enabled; struct-return methods blocked, below), present `CALayer` contents `CGImage` gravity `resizeAspect`, `contentsScale` follows backing changes, poll-deadline timer (`clock_gettime` Darwin monotonic), cursor re-applied per poll, title, `NSPasteboard` clipboard, depth11 selector cache (160-entry content-keyed `cocoa_sel`, all 115 call sites; host-stub objc/C calls 563→354 hello, 593→375 parity). depth12 NSMenu (app submenu + builder submenus, action IMP kind 17) + NSDraggingDestination/Source. Host-stub proven (stub calls the real IMPs); **not yet run on real macOS**. No signing/notarization. |

## Focus + timer semantics (depth9 Linux parity)

`GUI_EV_FOCUS` (11) carries `button` 1 = gained, 0 = lost on
every backend; `GUI_EV_TIMER` (12) carries `key` = 1. Linux
named API (trilingual): `window_timer_set(win, ms, repeat)`
(`ms <= 0` cancels), `window_now_ms()` (monotonic
`clock_gettime`), `window_focused(win)`. One timer per
window; `window_poll` wakes at `min(caller timeout, timer
deadline)`, repeat re-arms drift-aware (deadline advances by
whole intervals, missed intervals skipped, no burst),
one-shot disarms. The timer is poll-driven (no thread, no
signal): it fires when the app polls. Declarative runtime:
`runtime_event` / `runtime_window_event` consume focus/timer
(focus loss clears hover/pressed/drag and suspends Wayland
text-input; focus gain re-enables it with the remembered
caret), `runtime_focused` / `runtime_timer_count` getters.

| Backend | Focus source | Timer source | Proof |
|---|---|---|---|
| Headless | none (never focused) | poll sleep to deadline | `focus_timer --check`: 50 ms repeat ≥3 fires, cancel stops, one-shot once, `now_ms` monotonic |
| X11 | `FocusChangeMask` FocusIn/FocusOut, detail Ancestor/Nonlinear only (Virtual/Inferior/Pointer/PointerRoot/None ignored as internal/non-window), deduped; initial state from `GetInputFocus`, pre-reply packets queued not lost | poll timeout = min(caller, deadline) | Xvfb + second raw-protocol connection `SetInputFocus` to window then away (`tests/x11_focus.prr`): in → out, ≥3 timers |
| Wayland | `wl_keyboard` enter/leave on our surface (authoritative, serial tracked); `xdg_toplevel` activated state corroborates and can drive focus if no keyboard enter arrives; pointer enter/leave is **not** focus | poll timeout = min(caller, deadline) | fake compositor activated configure + keyboard leave/enter: in → out → in, one event per transition |
| Windows | `WM_SETFOCUS`/`WM_KILLFOCUS` | `SetTimer`/`WM_TIMER` via `window_timer_set` | host-stub scripted sequence |
| macOS | become/resign key via delegate IMP | poll-deadline timer via `window_timer_set` | host-stub, stub calls real IMPs |

Honest limits: no real Wayland compositor or real desktop
window-manager verdict yet (fake compositor + Xvfb only);
X11 detail filtering suppresses internal descendant focus
moves by design; one timer per window; timer granularity is
the app's poll cadence.

## Depth8 proof: host-stub execution

`tests/platform_verify_pe.prr + tests/platform_verify_macho.prr` maps the PE32+/Mach-O image into
the Linux test process, stubs every import with a recording
implementation, injects scripted input, and asserts the call
sequence and arguments. The generated x86-64 code executes
for real; the Windows loader/user32 and dyld/AppKit do not.

- PE: import DLLs exactly `kernel32/user32/gdi32/imm32`;
  Win64→SysV asm trampolines feed a Python Win32 stub
  (message queue, synchronous dispatch through the real
  wndproc thunk, DIB-section present pixels exact, DPI 144
  → scale 1500, IME stub serves বাং preedit / বাংলা commit
  UTF-16, `DefWindowProc` leak of IME messages asserted
  absent, DIB cleanup order asserted). Scripted focus/move/
  down/up/key/char/wheel/timer/IME/resize-640×400 (present
  letterbox 600×400 at dx=20)/focus/close — parity program
  asserts every field and the Bangla UTF-8 bytes.
- Mach-O: dylibs AppKit/Foundation/CoreGraphics/libobjc/
  libSystem; `objc_msgSend` selector interpreter (content
  rect `(0, 0, 480, 320)`, `contentsScale` 2.0, present
  pixels/clipboard exact) plus runtime-class capture: the
  stub records every `class_addMethod` IMP and **calls the
  real IMPs** (become-key, `setMarkedText:` বাং,
  `insertText:` বাংলা, resign-key, will-close, and
  `windowShouldClose:` veto after the run). Parity asserts
  timer/move/down/up/key/keyup/wheel/focus/resize/preedit/
  commit/focus/close in order with fields.

This is strong wiring proof, **not** a real-OS run: real
Windows/macOS behaviour (loader, user32, AppKit, Retina,
signing) remains unverified until run on those machines.

## Compiler problems found by depth7/8 (for pirbaba-lang)

Fixed in compiler `3af1a211` (verified depth9, adopted
depth11): problem 1 (`call_ptr` arg shift — dynamic DPI now
uses it), problem 2 (fn cap 64 → 512 — packages now 104/105 fns
incl. trilingual named API), and subset `mod`/`use`
(backends are packages `gui_win32`/`gui_cocoa`, splice
removed). Problem 3 remains open. New depth11 note: module
paths have no parent-directory traversal and subset
`use x as y;` renames are not applied (see module-resolution
note above) — worked around with package dependencies, no
compiler patch.

1. **`call_ptr` arg1 shift on x86 subset targets (bug, FIXED).**
   `call_ptr(p, a, b)` delivers the fn pointer itself as
   argument 1 and shifts the rest: in
   `compiler/targets.prr` `be_extern_call`, register loads use
   displacement `(n-1-r+extra)*8` with `extra=1` for
   `call_ptr`, but the pushed layout (ptr deepest, then args)
   needs `(n-1-r)*8`. Minimal repro, both targets:
   `fn sub2(a,b){return a-b;} fn main(){ let p=sub2;
   if call_ptr(p,44,2)==42 {return 42;} return 7; }` exits 7
   (host-stub verified), not 42. Workarounds used here:
   `objc_msgSend` declared as a direct 6-arg extern
   (zero-padded) instead of `call_ptr`, and static
   `GetDpiForWindow` import instead of
   `GetProcAddress`+`call_ptr`. Fixing this also unblocks
   dynamic DPI loading (pre-1607 Windows) and any
   `objc_msgSend` arity.
2. **64-function cap per subset program (FIXED, now 512)** (`be_prescan` dies
   above 64 fns total, app `main` included). A trilingual
   backend (17 public × 3 + internals) nearly fills it; the
   API uses one `window_event(field)` getter instead of six
   named getters for this reason. Raising the fn table (or
   `mod` support in the subset, which would also remove the
   splice step) is the unblock.
3. **Struct/double returns from subset fns (IMP blocker).**
   A Pirbaba fn used as an ObjC IMP cannot return
   `NSRange` (rax+rdx) or `NSRect` (xmm0–3): the subset
   emits no xmm code and sets rax only (probe: poisoned
   rdx `0xDEADBEEF` came back as the range length). So
   `selectedRange`/`markedRange` return `NSNotFound` in
   rax with garbage length, `firstRectForCharacterRange:`
   returns garbage doubles (candidate window misplaced on
   a real Mac), `characterIndexForPoint:` ignores its
   xmm point argument, and `setMarkedText:` loses its 7th
   param (`replacementRange.length`, internal arity ≤ 6).
   Fix: f64/struct-by-value in subset fn signatures (or a
   return-pair/xmm intrinsic). IME is otherwise wired.
4. Subset limits respected, not bugs: extern arity ≤ 12
   (hence `StretchBlt`, not `StretchDIBits`), internal fn
   arity ≤ 6, per-fn local count is capped (depth8
   `window_open` overflowed it silently — same generic
   error), static buffer ≤ 1 MiB each, no
   `const`/`struct`/`static mut`, `load32` zero-extends.
   Platform packages sit at 179 (win32) / 161 (cocoa) fns
   of the 512 cap after depth12 (46 public × 3 languages +
   internals); headroom is no longer binding.
5. **64 static extern declarations cap (PE subset, depth12).**
   The 65th `extern` fn declaration fails the whole build
   with the generic `target backend subset: unsupported
   syntax or name` (measured: gui_win32 at 55 externs +
   9 dummy = 64 builds, +10 = 65 fails; standalone repro is
   any program with 65 extern decls). Workaround shipped:
   ole32/shell32 (10 fns) resolved via `LoadLibraryW` +
   `GetProcAddress` + `call_ptr`, package exactly at 64.
   Fix: raise the extern table (like the fn cap 64 → 512)
   and/or name the limit in the diagnostic.
6. **Per-fn locals cap ~60 same-scope (subset, depth12).**
   One fn with 61 same-scope `let`s fails with the same
   generic subset error (60 builds; both windows/macos
   targets; standalone repro `fn main(){ let v0..v60; }`).
   Depth12 `window_open` (Cocoa) crossed it at 104 lets;
   worked around by extracting
   `cocoa_make_delegate_view` + `cocoa_reset_depth12_state`.
   Fix: raise the locals table and/or name the limit.

## GPU path

The library stays static/no-FFI. It builds a GPU vertex batch
(`gpu_batch_*`: interleaved float32 `x,y,r,g,b,a`, 24-byte
stride, mmap-backed so a libc/GL consumer can use it safely).
`examples/gpu_glx` is the runnable GL consumer (extern GLX/GL,
manifest link line): GLX pbuffer + FBO render, immediate-mode
shapes plus a batch-drawn quad, exact-pixel readback via
`glGetTexImage`. On this VM the renderer is Mesa **llvmpipe
(software GL)** — that proves the GL path and the batch format,
not hardware GPU performance. The user's Vega 7 PC is the real
GPU verdict. No Vulkan renderer yet (no ICD on this VM);
`gpu_probe`/`gpu_available`/`gpu_renderer` report capability
honestly. FFI limits found earlier (`glReadPixels` 7 params,
`glXCreateNewContext` renderType) were fixed in the compiler
unblock (`6d0038dc`/`dcc952cd`): FFI imports now take 8
argument words and `glReadPixels` compiles.
