# Window backends — what is real, what is reserved

`window_open` dispatch (depth4, gui 0.6.0): Wayland first when
`$WAYLAND_DISPLAY` resolves to a live socket, X11 fallback,
headless otherwise. `window_backend(win)` reports the backend
that actually opened; `gui_backend()` reports the preference;
`backend_name` / `gui_platform` describe the build truthfully.

| Backend | Constant | State |
|---|---|---|
| Headless | `GUI_BACKEND_HEADLESS` (0) | real (canvas/PPM/PNG) |
| X11 | `GUI_BACKEND_X11` (1) | real: raw protocol, unix socket, MIT-MAGIC-COOKIE-1 from `$XAUTHORITY` else `~/.Xauthority` (G2, commit `a96c6fe`), PutImage present, events, CLIPBOARD selection. TCP displays (`host:0`) unsupported. |
| Wayland | `GUI_BACKEND_WAYLAND` (2) | real client: registry bind (`wl_compositor`/`wl_shm`/`xdg_wm_base`/`wl_seat` + depth4 `wl_data_device_manager`/`zwp_text_input_manager_v3`/`wp_fractional_scale_manager_v1`/`wp_viewporter`/`wl_output`, each optional), `wl_surface` + `xdg_surface`/`xdg_toplevel` (title/app_id, ack_configure, ping/pong), `wl_shm` pool via `memfd_create` + `SCM_RIGHTS` fd passing, ARGB8888 present, frame callback, pointer, keyboard (evdev→keysym subset), configure/close. Depth4: clipboard selection via `wl_data_device` (set with input serial, send served over fd, get via offer receive+pipe; no DnD, no primary selection), text-input-v3 IME (enable/cursor-rect, preedit/commit events + getters; delete-surrounding recorded not applied, surrounding text not sent), fractional scaling (`preferred_scale` → `window_scale_milli`, viewport destination = logical size, physical canvas; `wl_output` integer scale + `set_buffer_scale` fallback). Proven against the in-repo fake compositor (`tests/fake_wayland`, depth3 pixels/input + depth4 clipboard Bangla set/get, preedit/commit, 150% scale + destination check); **not yet run on a real compositor** — real-desktop verdict is the user's. No subsurface/decoration negotiation yet. |
| Windows | `GUI_BACKEND_WINDOWS` (3) | **reserved, not implemented.** `window_open` never claims it. |
| macOS | `GUI_BACKEND_MACOS` (4) | **reserved, not implemented.** `window_open` never claims it. |

## Why Windows/macOS are reserved (compiler blockers)

These are compiler-target limits, not GUI-library choices:

- `--target windows` is a subset backend: the PE it emits
  imports only `kernel32.dll`/`ExitProcess`. There is no way
  to import `user32.dll`/`gdi32.dll` (`CreateWindowExW`,
  `GetMessageW`, `BitBlt`, …), no window-procedure callback
  convention, and the GUI library's Linux syscalls
  (socket/mmap/memfd) have no PE equivalent in the subset.
  Unblock: PE DLL import support + Win32 calling convention
  for callbacks in pirbaba-lang, then a `gui_win32` backend
  behind the same `window_*` dispatch, run-verified on a real
  Windows machine only.
- `--target macos` is likewise a subset Mach-O backend with
  no `libSystem`/Cocoa imports (`NSApplication`, `NSWindow`,
  Objective-C runtime messaging). Unblock: Mach-O dylib
  imports + objc_msgSend-shaped FFI in pirbaba-lang, then a
  `gui_cocoa` backend, run-verified on a real Mac only.
- Neither target is run-verified anywhere in this project;
  byte-level PE/Mach-O checks in the compiler repo are not
  window-backend proof, and this document does not claim
  otherwise.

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
honestly. Known FFI limits found by the example:
`glReadPixels` (7 params) exceeds Pirbaba's 6-argument-word
FFI cap, and `glXCreateNewContext` returns NULL from a Pirbaba
binary (old-style `glXCreateContext` works) — both documented
in `examples/gpu_glx/main.prr` for the creator chat.
