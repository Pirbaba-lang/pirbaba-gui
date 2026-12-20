# Window backends — what is real, what is host-stub proven

Linux dispatch (`src/lib.prr`, gui 0.9.0): Wayland first when
`$WAYLAND_DISPLAY` resolves to a live socket, X11 fallback,
headless otherwise. `window_backend(win)` reports the backend
that actually opened; `gui_backend()` reports the preference;
`backend_name` / `gui_platform` describe the build truthfully.

Windows/macOS (depth7) are **separate subset modules**, not
part of the Linux library: `src/lib.prr` is Linux-syscall code
and cannot compile for the PE/Mach-O subset, and the subset
has no `mod`/`use`/`const`/`struct`/`static mut`. Each module
is spliced in front of the app and built for its target:

```sh
cat src/platform/win32.prr examples/win32_hello/main.prr > app.prr
pirbaba build --target windows app.prr app.exe
cat src/platform/cocoa.prr examples/cocoa_hello/main.prr > app.prr
pirbaba build --target macos app.prr app
```

Both expose the same singleton API (one window; i64 state in
static buffers), trilingual EN = Bangla = Banglish 1:1:1:
`window_open(title_utf8, w, h)`, `window_is_open/backend/
width/height/pixels/fill/rect/set_pixel/pixel/present`,
`window_poll(timeout_ms)` → event kind (same numbers as Linux
`GUI_EV_*`: 0 none, 1 expose, 2 close, 3 key, 4/5 mouse
down/up, 6 move, 7 resize, 8 wheel), `window_event(field)`
(0 x, 1 y, 2 key, 3 button, 4 w, 5 h), `window_close`,
`window_scale_milli`, `window_clipboard_set/get`. The
framebuffer is ARGB8888 sized at open; present crops to the
client (no scaling). KEY button: 1 down, 0 up, 2 char.

| Backend | Constant | State |
|---|---|---|
| Headless | `GUI_BACKEND_HEADLESS` (0) | real (canvas/PPM/PNG) |
| X11 | `GUI_BACKEND_X11` (1) | real: raw protocol, unix socket, MIT-MAGIC-COOKIE-1 from `$XAUTHORITY` else `~/.Xauthority` (G2, commit `a96c6fe`), PutImage present, events, CLIPBOARD selection. TCP displays (`host:0`) unsupported. |
| Wayland | `GUI_BACKEND_WAYLAND` (2) | real client: registry bind (`wl_compositor`/`wl_shm`/`xdg_wm_base`/`wl_seat` + depth4 `wl_data_device_manager`/`zwp_text_input_manager_v3`/`wp_fractional_scale_manager_v1`/`wp_viewporter`/`wl_output`, each optional), `wl_surface` + `xdg_surface`/`xdg_toplevel` (title/app_id, ack_configure, ping/pong), `wl_shm` pool via `memfd_create` + `SCM_RIGHTS` fd passing, ARGB8888 present, frame callback, pointer, keyboard (evdev→keysym subset), configure/close. Depth4: clipboard selection via `wl_data_device` (set with input serial, send served over fd, get via offer receive+pipe; no DnD, no primary selection), text-input-v3 IME (enable/cursor-rect, preedit/commit events + getters; delete-surrounding recorded not applied, surrounding text not sent), fractional scaling (`preferred_scale` → `window_scale_milli`, viewport destination = logical size, physical canvas; `wl_output` integer scale + `set_buffer_scale` fallback). Proven against the in-repo fake compositor (`tests/fake_wayland`, depth3 pixels/input + depth4 clipboard Bangla set/get, preedit/commit, 150% scale + destination check); **not yet run on a real compositor** — real-desktop verdict is the user's. No subsurface/decoration negotiation yet. |
| Windows | `GUI_BACKEND_WINDOWS` (3) | **implemented subset module** `src/platform/win32.prr` (depth7): `RegisterClassExW` + wndproc (close/destroy/size/paint/erase, mouse move/down/up L/R/M, wheel with `ScreenToClient`, key down/up VK, `WM_CHAR`), `CreateWindowExW` wide title converted from UTF-8 (`MultiByteToWideChar`), `AdjustWindowRectEx` client sizing, present via `SetDIBitsToDevice` (12 params, top-down 32bpp `BITMAPINFO`; `StretchDIBits` needs 13 and exceeds the subset extern cap), `PeekMessageW`/`TranslateMessage`/`DispatchMessageW` pump into an event ring, clipboard `CF_UNICODETEXT` via `GlobalAlloc` (alloc+fill before open, system owns handle on success), DPI via static `GetDpiForWindow` import (**exe floor Windows 10 1607+**). Framebuffer via `VirtualAlloc`. Host-stub proven (below); **not yet run on real Windows**. |
| macOS | `GUI_BACKEND_MACOS` (4) | **implemented subset module** `src/platform/cocoa.prr` (depth7): `NSApplication` + activation policy, `NSWindow` via `NSInvocation` `initWithContentRect:styleMask:backing:defer:` (the subset has no f64/struct-by-value; `NSInvocation` `setArgument:atIndex:`/`getReturnValue:` bridges every struct/double crossing — content rect, `frame`, `locationInWindow`, `backingScaleFactor`, `deltaY`, `setContentsScale:` — with IEEE754 bit conversion in i64 math), title/`makeKeyAndOrderFront:`/`activateIgnoringOtherApps:` direct `objc_msgSend`, present as `CALayer` contents `CGImage` (`CGBitmapContextCreate` over the framebuffer, alphaNoneSkipFirst+byteOrder32Little), `nextEventMatchingMask:untilDate:inMode:dequeue:` poll + `sendEvent:`, mouse/key/char/wheel translation (y flipped to top-left), resize by polling content-view `frame`, close detected via `isVisible` (no delegate subclass in subset; close cannot be vetoed), `NSPasteboard` clipboard. Host-stub proven (below); **not yet run on real macOS**. No signing/notarization. |

## Depth7 proof: host-stub execution

`tests/platform_verify.py` maps the PE32+/Mach-O image into
the Linux test process, stubs every import with a recording
implementation, injects scripted input, and asserts the call
sequence and arguments. The generated x86-64 code executes
for real; the Windows loader/user32 and dyld/AppKit do not.

- PE: import DLLs exactly `kernel32/user32/gdi32`; Win64→SysV
  asm trampolines feed a Python Win32 stub (message queue,
  synchronous `WM_CREATE`/`WM_PAINT`/`WM_DESTROY` dispatch
  through the real wndproc thunk, clipboard, DIB present with
  exact pixel checks, DPI 144 → scale 1500). Scripted
  move/down/up/key/char/wheel/close translate to the event
  ring in order (parity program asserts every field).
- Mach-O: dylib load commands AppKit/Foundation/CoreGraphics/
  libobjc/libSystem; bind opcodes decoded, GOT slots stubbed
  with an `objc_msgSend` selector interpreter (NSInvocation
  argument buffers read back: content rect exactly
  `(0, 0, 480, 320)`, styleMask 15; `contentsScale` 2.0;
  present pixels exact; clipboard exact). Scripted NSEvents
  move/down/up/key/char/keyup/wheel, then resize 640×400,
  then close — parity program asserts the full sequence.

This is strong wiring proof, **not** a real-OS run: real
Windows/macOS behaviour (loader, user32, AppKit, Retina,
signing) remains unverified until run on those machines.

## Compiler problems found by depth7 (for pirbaba-lang)

1. **`call_ptr` arg1 shift on x86 subset targets (bug).**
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
2. **64-function cap per subset program** (`be_prescan` dies
   above 64 fns total, app `main` included). A trilingual
   backend (17 public × 3 + internals) nearly fills it; the
   API uses one `window_event(field)` getter instead of six
   named getters for this reason. Raising the fn table (or
   `mod` support in the subset, which would also remove the
   splice step) is the unblock.
3. Subset limits respected, not bugs: extern arity ≤ 12
   (hence `SetDIBitsToDevice`, not `StretchDIBits`), internal
   fn arity ≤ 6, static buffer ≤ 1 MiB each (framebuffer is
   heap-allocated instead), no `const`/`struct`/`static mut`
   (state slots in static buffers), `load32` zero-extends
   (signed fields need explicit sign extension).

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
