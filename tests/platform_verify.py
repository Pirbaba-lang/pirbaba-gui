#!/usr/bin/env python3
"""Host-stub verification for the Win32/Cocoa platform backends.

Honest scope: this does NOT run anything on Windows or macOS.
It maps the PE32+/Mach-O image into this Linux process, stubs
every import with a recording Python implementation of the
Win32/Cocoa call (message queue, wndproc dispatch through the
real callback thunk, clipboard, DIB present, objc_msgSend
selector interpretation), injects scripted input, and asserts
the recorded call sequence + arguments. The generated x86-64
code bytes execute for real; the Windows loader/user32 and
dyld/AppKit are absent. Real-OS runs remain unverified.

PE import stubs are asm trampolines converting Win64 calls
(rcx,rdx,r8,r9,stack) to a SysV Python callback
(id, a1..a12). DispatchMessageW calls the registered wndproc
back through a SysV->Win64 asm helper, so WM_* handling,
TranslateMessage WM_CHAR generation and the synchronous
WM_CREATE/WM_PAINT/WM_DESTROY paths all execute.

Usage: platform_verify.py pe <file.exe> <expected-exit>
       platform_verify.py macho <file> <expected-exit>
"""
import ctypes
import os
import struct
import sys

libc = ctypes.CDLL("libc.so.6", use_errno=True)
libc.mmap.restype = ctypes.c_void_p
libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int,
                      ctypes.c_int, ctypes.c_int, ctypes.c_long]
PROT_RWX = 0x1 | 0x2 | 0x4
MAP_PRIVATE_ANON = 0x02 | 0x20


def mmap_at(addr, size):
    p = libc.mmap(addr, size, PROT_RWX, MAP_PRIVATE_ANON, -1, 0)
    if p is None or p == (1 << 64) - 1:
        raise SystemExit("mmap failed errno=%d" % ctypes.get_errno())
    return p


def check(cond, msg):
    if not cond:
        raise SystemExit("FAIL: " + msg)


def cstr_at(addr, limit=4096):
    return ctypes.string_at(addr, limit).split(b"\0")[0]


def wide_at(addr, limit=512):
    raw = ctypes.string_at(addr, limit * 2)
    out = []
    for i in range(0, len(raw), 2):
        u = struct.unpack_from("<H", raw, i)[0]
        if u == 0:
            break
        out.append(u)
    return bytes(struct.pack("<%dH" % len(out), *out)).decode(
        "utf-16-le", "replace") if out else ""


# ---------------------------------------------------------------- PE

class Win32Stub:
    """Recording Win32 implementation behind the import trampolines."""

    def __init__(self, call_wndproc, call_com5=None):
        self.calls = []          # (name, args tuple)
        self.queue = []          # (hwnd, msg, wparam, lparam)
        self.wndproc = 0
        self.hwnd = 0x1001
        self.call_wndproc = call_wndproc
        self.call_com5 = call_com5
        self.clipboard_text = ""
        self.global_mems = {}    # handle -> [buffer, system_owned]
        self.next_global = 0x7000
        self.allocs = []         # keep ctypes buffers alive
        self.empty_peeks = 0
        self.present = None
        self.title = None
        self.title2 = None
        self.dib = None
        self.cursor_id = None
        self.def_msgs = []
        self.dpi_proc_addr = 0   # filled by harness (trampoline)
        self.dynamic_procs = {}  # ole32/shell32 name -> trampoline
        self.menu_dnd = bool(os.environ.get("PIRBABA_STUB_MENU_DND"))
        self.menu_appends = []   # (menu, flags, id, label)
        self.menu_root = None
        self.menu_checks = []
        self.menu_enables = []
        self.next_menu = 0x8010
        self.drop_target = 0
        self.ole_done = False
        self.fake_data = 0       # filled by harness
        self.hdrop_files = {}    # locked addr -> [paths]
        self.drag_payload = None
        self.released_mediums = 0
        self.failure = None

    def record(self, name, args):
        self.calls.append((name, args))

    def names(self):
        return [n for n, _ in self.calls]

    def dispatch(self, hwnd, msg, wp, lp):
        check(self.wndproc != 0, "dispatch before RegisterClassExW")
        return self.call_wndproc(self.wndproc, hwnd, msg, wp, lp)

    def handle(self, name, a):
        if os.environ.get("PIRBABA_STUB_DEBUG"):
            print("stub call", name, [hex(x & (1 << 64) - 1)
                                     for x in a[:5]], flush=True)
        self.record(name, a)
        fn = getattr(self, "do_" + name, None)
        if fn is None:
            raise SystemExit("FAIL: no Win32 stub for " + name)
        return fn(*a)

    # kernel32
    def do_GetModuleHandleW(self, name, *r):
        check(name == 0 or wide_at(name) == "user32.dll",
              "GetModuleHandleW name")
        return 0x400000

    def do_VirtualAlloc(self, addr, size, kind, protect, *r):
        check(kind == 0x3000 and protect == 4,
              "VirtualAlloc kind/protect %#x/%#x" % (kind, protect))
        buf = ctypes.create_string_buffer(size)
        self.allocs.append(buf)
        return ctypes.addressof(buf)

    def do_VirtualFree(self, addr, size, kind, *r):
        check(kind == 0x8000, "VirtualFree MEM_RELEASE")
        return 1

    def do_GlobalAlloc(self, flags, size, *r):
        buf = ctypes.create_string_buffer(max(size, 1))
        self.allocs.append(buf)
        handle = self.next_global
        self.next_global += 0x10
        self.global_mems[handle] = [buf, False]
        return handle

    def do_GlobalLock(self, mem, *r):
        return ctypes.addressof(self.global_mems[mem][0])

    def do_GlobalUnlock(self, mem, *r):
        return 1

    def do_GlobalFree(self, mem, *r):
        check(not self.global_mems[mem][1],
              "GlobalFree on system-owned clipboard handle")
        return 0

    def do_MultiByteToWideChar(self, cp, flags, src, srclen, dst,
                               dstcap, *r):
        check(cp == 65001, "MultiByteToWideChar CP_UTF8")
        if srclen == -1 or srclen == (1 << 64) - 1:
            text = cstr_at(src).decode("utf-8")
            units = text.encode("utf-16-le") + b"\0\0"
        else:
            text = ctypes.string_at(src, srclen).decode("utf-8")
            units = text.encode("utf-16-le")
        need = len(units) // 2
        if dst == 0:
            return need
        if need > dstcap:
            return 0
        ctypes.memmove(dst, units, len(units))
        return need

    def do_WideCharToMultiByte(self, cp, flags, src, srclen, dst,
                               dstcap, default, used, *r):
        check(cp == 65001, "WideCharToMultiByte CP_UTF8")
        if srclen == -1 or srclen == (1 << 64) - 1:
            text = wide_at(src)
            data = text.encode("utf-8") + b"\0"
        else:
            raw = ctypes.string_at(src, srclen * 2)
            data = raw.decode("utf-16-le").encode("utf-8")
        if dst == 0:
            return len(data)
        if len(data) > dstcap:
            return 0
        ctypes.memmove(dst, data, len(data))
        return len(data)

    def do_Sleep(self, ms, *r):
        return 0

    def do_GetTickCount64(self, *r):
        return 123456789

    def do_LoadLibraryW(self, name, *r):
        lib = wide_at(name)
        check(lib in ("user32.dll", "ole32.dll", "shell32.dll"),
              "LoadLibraryW %r" % lib)
        return {"user32.dll": 0x5000, "ole32.dll": 0x5100,
                "shell32.dll": 0x5200}[lib]

    def do_GetProcAddress(self, lib, name, *r):
        fname = cstr_at(name).decode()
        if lib == 0x400000:
            check(fname == "GetDpiForWindow",
                  "GetProcAddress name %r" % fname)
            if os.environ.get("PIRBABA_STUB_NO_DPI_PROC"):
                return 0  # pre-1607: GetDeviceCaps fallback
            return self.dpi_proc_addr
        check(lib in (0x5100, 0x5200),
              "GetProcAddress lib %#x" % lib)
        check(fname in self.dynamic_procs,
              "dynamic proc %r" % fname)
        return self.dynamic_procs[fname]

    def do_GetDpiForWindow(self, hwnd, *r):
        check(hwnd == self.hwnd,
              "GetDpiForWindow hwnd %#x (call_ptr arg1)" % hwnd)
        return 144  # 150%

    def do_GetDeviceCaps(self, dc, index, *r):
        check(index == 88, "GetDeviceCaps LOGPIXELSX %d" % index)
        return 144  # system DPI fallback, also 150%

    # user32
    def do_RegisterClassExW(self, wc, *r):
        check(struct.unpack_from("<I", ctypes.string_at(wc, 80), 0)[0]
              == 80, "WNDCLASSEXW cbSize")
        style = struct.unpack_from("<I", ctypes.string_at(wc, 80), 4)[0]
        check(style == 35, "class style CS_HREDRAW|VREDRAW|OWNDC")
        self.wndproc = struct.unpack_from(
            "<Q", ctypes.string_at(wc, 80), 8)[0]
        check(self.wndproc != 0, "lpfnWndProc set")
        cls = struct.unpack_from("<Q", ctypes.string_at(wc, 80), 64)[0]
        check(wide_at(cls) == "PirbabaGuiWindow", "class name")
        return 0xC001

    def do_LoadCursorW(self, inst, name, *r):
        check(name in (32512, 32513, 32514, 32515, 32649),
              "IDC_* %r" % name)
        self.cursor_id = name
        return 0x6000 + (name - 32512)

    def do_LoadIconW(self, inst, name, *r):
        check(name == 32512, "IDI_APPLICATION")
        return 0x6001

    def do_AdjustWindowRectEx(self, rect, style, menu, ex, *r):
        check(style == 13565952, "WS_OVERLAPPEDWINDOW style")
        left, top, right, bottom = struct.unpack_from(
            "<iiii", ctypes.string_at(rect, 16))
        ctypes.memmove(rect, struct.pack(
            "<iiii", left - 8, top - 31, right + 8, bottom + 8), 16)
        return 1

    def do_CreateWindowExW(self, ex, cls, title, style, x, y, w, h,
                           parent, menu, inst, param):
        check(style == 13565952, "CreateWindowExW style")
        check(wide_at(cls) == "PirbabaGuiWindow", "create class")
        self.title = wide_at(title)
        check((w, h) == (496, 359),
              "outer size adjusted for frame: %dx%d" % (w, h))
        # synchronous WM_CREATE like real Windows
        self.dispatch(self.hwnd, 1, 0, 0)
        self.queue.append((self.hwnd, 5, 0, (320 << 16) | 480))
        if self.menu_dnd:
            # WM_COMMAND menu choice id 2; OLE drag script
            # runs on first empty PeekMessage (see below)
            self.queue.append((self.hwnd, 273, 2, 0))
            return self.hwnd
        # scripted input after creation
        self.queue += [
            (self.hwnd, 7, 0, 0),                       # focus in
            (self.hwnd, 512, 0, (50 << 16) | 100),      # mouse move
            (self.hwnd, 513, 1, (50 << 16) | 100),      # L down
            (self.hwnd, 514, 0, (50 << 16) | 100),      # L up
            (self.hwnd, 256, 65, 0),                    # keydown A
            (self.hwnd, 522, ((-120) & 0xFFFF) << 16,
             (150 << 16) | 200),                        # wheel, screen
            (self.hwnd, 275, 1, 0),                     # WM_TIMER id 1
            (self.hwnd, 269, 0, 0),                     # IME start
            (self.hwnd, 271, 0, 8),                     # IME preedit
            (self.hwnd, 271, 0, 2048),                  # IME commit
            (self.hwnd, 270, 0, 0),                     # IME end
            (self.hwnd, 5, 0, (400 << 16) | 640),       # resize
            (self.hwnd, 8, 0, 0),                       # focus out
            (self.hwnd, 16, 0, 0),                      # close
        ]
        return self.hwnd

    def do_ShowWindow(self, hwnd, cmd, *r):
        check(cmd == 5, "SW_SHOW")
        return 1

    def do_UpdateWindow(self, hwnd, *r):
        self.dispatch(hwnd, 15, 0, 0)  # synchronous WM_PAINT
        return 1

    def do_DestroyWindow(self, hwnd, *r):
        self.dispatch(hwnd, 2, 0, 0)   # synchronous WM_DESTROY
        return 1

    def do_DefWindowProcW(self, hwnd, msg, wp, lp, *r):
        self.def_msgs.append(msg)
        check(msg not in (269, 270, 271),
              "IME msg %d leaked to DefWindowProc" % msg)
        return 0

    def do_SetTimer(self, hwnd, tid, ms, proc, *r):
        check(tid == 1 and ms >= 10 and proc == 0, "SetTimer args")
        return tid

    def do_KillTimer(self, hwnd, tid, *r):
        return 1

    def do_SetCursor(self, cursor, *r):
        return 0

    def do_SetWindowTextW(self, hwnd, title, *r):
        self.title2 = wide_at(title)
        return 1

    # imm32
    def do_ImmGetContext(self, hwnd, *r):
        return 0x4001

    def do_ImmReleaseContext(self, hwnd, himc, *r):
        check(himc == 0x4001, "ImmReleaseContext pairing")
        return 1

    def do_ImmGetCompositionStringW(self, himc, flag, buf,
                                     nbytes, *r):
        check(himc == 0x4001, "ImmGetCompositionStringW himc")
        text = {8: "বাং", 2048: "বাংলা"}.get(flag)
        check(text is not None, "IME flag %r" % flag)
        data = text.encode("utf-16-le")
        if buf == 0:
            return len(data)
        check(nbytes >= len(data), "IME buffer size")
        ctypes.memmove(buf, data, len(data))
        return len(data)

    def do_ImmSetCompositionWindow(self, himc, form, *r):
        style, x, y = struct.unpack_from(
            "<Iii", ctypes.string_at(form, 24))
        check(style == 2, "CFS_POINT")
        check((x, y) == (10, 10), "ime caret mapped %r" % ((x, y),))
        return 1

    def do_PostQuitMessage(self, code, *r):
        self.queue.append((0, 18, code, 0))
        return 0

    def do_PeekMessageW(self, msg, hwnd, lo, hi, remove, *r):
        check(remove == 1, "PM_REMOVE")
        if not self.queue:
            if self.menu_dnd and not self.ole_done:
                self.ole_done = True
                self.run_ole_script()
                return 0
            self.empty_peeks += 1
            check(self.empty_peeks < 200,
                  "app never quit (empty PeekMessage guard)")
            return 0
        mhwnd, mmsg, mwp, mlp = self.queue.pop(0)
        ctypes.memmove(msg, struct.pack(
            "<QIIQQIiiI", mhwnd, mmsg, 0, mwp, mlp, 0, 0, 0, 0), 48)
        return 1

    def do_TranslateMessage(self, msg, *r):
        mmsg, mwp = struct.unpack_from(
            "<IxxxxQ", ctypes.string_at(msg, 48), 8)
        if mmsg == 256 and 32 <= mwp < 127:
            self.queue.insert(0, (self.hwnd, 258, mwp + 32, 0))
        return 1

    def do_DispatchMessageW(self, msg, *r):
        mhwnd, mmsg, _pad, mwp, mlp = struct.unpack_from(
            "<QIIQQ", ctypes.string_at(msg, 48), 0)
        if mmsg == 18:
            return 0
        return self.dispatch(mhwnd, mmsg, mwp, mlp)

    def do_GetDC(self, hwnd, *r):
        return 0x2001

    def do_ReleaseDC(self, hwnd, dc, *r):
        check(dc == 0x2001, "ReleaseDC pairing")
        return 1

    def do_BeginPaint(self, hwnd, ps, *r):
        ctypes.memmove(ps, struct.pack("<Q", 0x2001), 8)
        return 0x2001

    def do_EndPaint(self, hwnd, ps, *r):
        return 1

    def do_GetClientRect(self, hwnd, rect, *r):
        ctypes.memmove(rect, struct.pack("<iiii", 0, 0, 480, 320), 16)
        return 1

    def do_ScreenToClient(self, hwnd, point, *r):
        x, y = struct.unpack_from("<ii", ctypes.string_at(point, 8))
        ctypes.memmove(point, struct.pack("<ii", x - 100, y - 100), 8)
        return 1

    def do_OpenClipboard(self, hwnd, *r):
        return 1

    def do_CloseClipboard(self, *r):
        return 1

    def do_EmptyClipboard(self, *r):
        self.clipboard_text = ""
        return 1

    def do_SetClipboardData(self, fmt, mem, *r):
        check(fmt == 13, "CF_UNICODETEXT")
        buf, _owned = self.global_mems[mem]
        self.clipboard_text = wide_at(ctypes.addressof(buf))
        self.global_mems[mem][1] = True
        return mem

    def do_GetClipboardData(self, fmt, *r):
        check(fmt == 13, "CF_UNICODETEXT get")
        data = self.clipboard_text.encode("utf-16-le") + b"\0\0"
        buf = ctypes.create_string_buffer(data, len(data))
        self.allocs.append(buf)
        handle = self.next_global
        self.next_global += 0x10
        self.global_mems[handle] = [buf, True]
        return handle

    # user32 menus (depth12)
    def do_CreateMenu(self, *r):
        return 0x8001

    def do_CreatePopupMenu(self, *r):
        menu = self.next_menu
        self.next_menu += 1
        return menu

    def do_AppendMenuW(self, menu, flags, mid, label, *r):
        text = wide_at(label) if label else None
        self.menu_appends.append((menu, flags, mid, text))
        return 1

    def do_SetMenu(self, hwnd, menu, *r):
        check(hwnd == self.hwnd, "SetMenu hwnd")
        if menu:
            self.menu_root = menu
        return 1

    def do_DrawMenuBar(self, hwnd, *r):
        return 1

    def do_CheckMenuItem(self, menu, mid, flags, *r):
        self.menu_checks.append((menu, mid, flags))
        return -1 if mid == 99 else 0

    def do_EnableMenuItem(self, menu, mid, flags, *r):
        self.menu_enables.append((menu, mid, flags))
        return -1 if mid == 99 else 0

    def do_DestroyMenu(self, menu, *r):
        return 1

    # ole32/shell32 via LoadLibraryW+GetProcAddress (depth12:
    # PE subset caps static externs at 64, package is full)
    def do_OleInitialize(self, reserved, *r):
        return 0

    def do_OleUninitialize(self, *r):
        return 0

    def do_RegisterDragDrop(self, hwnd, target, *r):
        check(hwnd == self.hwnd, "RegisterDragDrop hwnd")
        check(target != 0, "IDropTarget object")
        self.drop_target = target
        return 0

    def do_RevokeDragDrop(self, hwnd, *r):
        check(hwnd == self.hwnd, "RevokeDragDrop hwnd")
        return 0

    def do_ReleaseStgMedium(self, medium, *r):
        tymed, mem = struct.unpack_from(
            "<IxxxxQ", ctypes.string_at(medium, 24), 0)
        check(tymed == 1, "STGMEDIUM TYMED_HGLOBAL")
        if mem in self.global_mems:
            self.global_mems[mem][1] = False
        self.released_mediums += 1
        return 0

    def do_DragAcceptFiles(self, hwnd, accept, *r):
        return 0

    def do_DragQueryFileW(self, hdrop, index, buf, cap, *r):
        files = self.hdrop_files[hdrop]
        if index in (0xFFFFFFFF, -1, (1 << 64) - 1):
            return len(files)
        data = files[index].encode("utf-16-le") + b"\0\0"
        check(cap * 2 >= len(data), "DragQueryFileW cap")
        ctypes.memmove(buf, data, len(data))
        return len(files[index])

    def do_DragQueryPoint(self, hdrop, point, *r):
        ctypes.memmove(point, struct.pack("<ii", 100, 50), 8)
        return 1

    def do_DragFinish(self, hdrop, *r):
        return 0

    def com_call(self, obj, slot, *args):
        vtbl = struct.unpack_from(
            "<Q", ctypes.string_at(obj, 8))[0]
        fn = struct.unpack_from(
            "<Q", ctypes.string_at(vtbl + slot * 8, 8))[0]
        check(fn != 0, "COM vtable slot %d" % slot)
        if os.environ.get("PIRBABA_STUB_DEBUG"):
            print("com_call obj=%#x vtbl=%#x slot=%d fn=%#x args=%r"
                  % (obj, vtbl, slot, fn, args), flush=True)
        if len(args) <= 3:
            return self.call_wndproc(fn, obj, *(list(args)
                                                + [0] * 3)[:3])
        return self.call_com5(fn, obj, *args)

    def do_DoDragDrop(self, data, source, effects, effect_out, *r):
        check(effects == 1, "DoDragDrop DROPEFFECT_COPY only")
        # QueryInterface(IID_IDataObject) round-trip
        iid = ctypes.create_string_buffer(
            bytes([0x0E, 0x01, 0, 0, 0, 0, 0, 0,
                   0xC0, 0, 0, 0, 0, 0, 0, 0x46]), 16)
        ppv = ctypes.create_string_buffer(8)
        hr = self.com_call(data, 0, ctypes.addressof(iid),
                           ctypes.addressof(ppv))
        check(hr == 0, "IDataObject QI hr %#x" % (hr & 0xFFFFFFFF))
        check(struct.unpack("<Q", ppv.raw)[0] == data, "QI ppv")
        # QueryGetData CF_UNICODETEXT ok, CF_HDROP refused
        for cf, want in ((13, 0), (1, 0), (15, -2147221404)):
            fmt = self.make_formatetc(cf)
            hr = self.com_call(data, 5, ctypes.addressof(fmt))
            check(hr == want, "QueryGetData cf %d hr %d" % (cf, hr))
        # GetData CF_UNICODETEXT payload exact
        fmt = self.make_formatetc(13)
        stg = ctypes.create_string_buffer(24)
        hr = self.com_call(data, 3, ctypes.addressof(fmt),
                           ctypes.addressof(stg))
        check(hr == 0, "GetData hr")
        tymed, mem = struct.unpack_from("<IxxxxQ", stg.raw, 0)
        check(tymed == 1, "GetData TYMED_HGLOBAL")
        self.drag_payload = wide_at(
            ctypes.addressof(self.global_mems[mem][0]))
        check(self.drag_payload == "টানা-লেখা-42",
              "drag payload %r" % self.drag_payload)
        # IDropSource behaviour
        check(self.com_call(source, 3, 0, 1) == 0,
              "QueryContinueDrag held")
        check(self.com_call(source, 3, 0, 0) == 262208,
              "QueryContinueDrag drop")
        check(self.com_call(source, 3, 1, 1) == 262209,
              "QueryContinueDrag cancel")
        check(self.com_call(source, 4, 1) == 262210,
              "GiveFeedback default cursors")
        ctypes.memmove(effect_out, struct.pack("<I", 1), 4)
        return 262208  # DRAGDROP_S_DROP

    def make_formatetc(self, cf):
        fmt = ctypes.create_string_buffer(32)
        struct.pack_into("<H", fmt, 0, cf)
        struct.pack_into("<I", fmt, 16, 1)    # DVASPECT_CONTENT
        struct.pack_into("<i", fmt, 20, -1)   # lindex
        struct.pack_into("<I", fmt, 24, 1)    # TYMED_HGLOBAL
        return fmt

    # fake incoming IDataObject (harness-built vtable)
    def do_FakeData_QueryInterface(self, this, iid, ppv, *r):
        ctypes.memmove(ppv, struct.pack("<Q", this), 8)
        return 0

    def do_FakeData_AddRef(self, this, *r):
        return 2

    def do_FakeData_Release(self, this, *r):
        return 1

    def do_FakeData_QueryGetData(self, this, fmt, *r):
        cf = struct.unpack_from(
            "<H", ctypes.string_at(fmt, 32), 0)[0]
        return 0 if cf in (13, 15) else -2147221404

    def do_FakeData_GetData(self, this, fmt, stg, *r):
        cf = struct.unpack_from(
            "<H", ctypes.string_at(fmt, 32), 0)[0]
        check(cf in (13, 15), "fake GetData cf %d" % cf)
        if cf == 13:
            data = "ফেলা-বাংলা-42".encode("utf-16-le") + b"\0\0"
            buf = ctypes.create_string_buffer(data, len(data))
            files = None
        else:
            buf = ctypes.create_string_buffer(64)
            files = ["C:\\pirbaba\\বাংলা.txt", "D:\\note.txt"]
        self.allocs.append(buf)
        handle = self.next_global
        self.next_global += 0x10
        self.global_mems[handle] = [buf, True]
        if files is not None:
            self.hdrop_files[ctypes.addressof(buf)] = files
        ctypes.memmove(stg, struct.pack(
            "<IxxxxQQ", 1, handle, 0), 24)
        return 0

    def do_FakeData_NotImpl(self, *r):
        return -2147467263

    def run_ole_script(self):
        check(self.drop_target != 0, "OLE script before Register")
        check(self.fake_data != 0, "fake IDataObject built")
        target = self.drop_target
        iid = ctypes.create_string_buffer(
            bytes([0x22, 0x01, 0, 0, 0, 0, 0, 0,
                   0xC0, 0, 0, 0, 0, 0, 0, 0x46]), 16)
        ppv = ctypes.create_string_buffer(8)
        hr = self.com_call(target, 0, ctypes.addressof(iid),
                           ctypes.addressof(ppv))
        check(hr == 0, "IDropTarget QI hr")
        check(struct.unpack("<Q", ppv.raw)[0] == target, "QI ppv")
        effect = ctypes.create_string_buffer(4)
        pt = (150 << 32) | 200  # screen; stub client = -100,-100
        hr = self.com_call(target, 3, self.fake_data, 1, pt,
                           ctypes.addressof(effect))
        check(hr == 0, "DragEnter hr")
        check(struct.unpack("<I", effect.raw)[0] == 1,
              "DragEnter effect copy")
        hr = self.com_call(target, 4, 1, pt,
                           ctypes.addressof(effect))
        check(hr == 0, "DragOver hr")
        check(struct.unpack("<I", effect.raw)[0] == 1,
              "DragOver effect copy")
        hr = self.com_call(target, 6, self.fake_data, 1, pt,
                           ctypes.addressof(effect))
        check(hr == 0, "Drop hr")
        check(struct.unpack("<I", effect.raw)[0] == 1,
              "Drop effect copy")


    # gdi32
    def do_SetDIBitsToDevice(self, dc, x, y, w, h, sx, sy, start,
                             lines, bits, bmi, usage):
        check(dc == 0x2001, "present DC")
        check((x, y, sx, sy, start) == (0, 0, 0, 0, 0), "present origin")
        check(usage == 0, "DIB_RGB_COLORS")
        hdr = ctypes.string_at(bmi, 40)
        bisize, biw, bih = struct.unpack_from("<Iii", hdr, 0)
        planes, bpp = struct.unpack_from("<HH", hdr, 12)
        compression = struct.unpack_from("<I", hdr, 16)[0]
        check(bisize == 40 and biw == w and bih == -h,
              "BITMAPINFOHEADER top-down %d %d %d" % (bisize, biw, bih))
        check(planes == 1 and bpp == 32 and compression == 0,
              "32bpp BI_RGB")
        px = lambda px_, py_: struct.unpack_from(
            "<I", ctypes.string_at(bits + (py_ * w + px_) * 4, 4))[0]
        self.present = (w, h, px(10, 10), px(40, 50), px(479, 319))
        return lines

    def do_CreateCompatibleDC(self, dc, *r):
        return 0x2002

    def do_CreateDIBSection(self, dc, bmi, usage, bits,
                            section, offset, *r):
        check(dc == 0x2002 and usage == 0, "CreateDIBSection args")
        hdr = ctypes.string_at(bmi, 40)
        bisize, biw, bih = struct.unpack_from("<Iii", hdr, 0)
        planes, bpp = struct.unpack_from("<HH", hdr, 12)
        check(bisize == 40 and bih == -abs(bih) and bih != 0,
              "DIB top-down header")
        check(planes == 1 and bpp == 32, "DIB 32bpp")
        w, h = biw, -bih
        buf = ctypes.create_string_buffer(w * h * 4)
        self.allocs.append(buf)
        self.dib = (ctypes.addressof(buf), w, h)
        ctypes.memmove(bits, struct.pack(
            "<Q", ctypes.addressof(buf)), 8)
        return 0x3001

    def do_SelectObject(self, dc, obj, *r):
        return 0x3000

    def do_StretchBlt(self, dst, x, y, w, h, src, sx, sy, sw,
                      sh, rop, *r):
        check(dst == 0x2001 and src == 0x2002, "StretchBlt DCs")
        check(rop == 13369376, "SRCCOPY")
        check((sx, sy) == (0, 0), "StretchBlt src origin")
        data, fw, fh = self.dib
        check((sw, sh) == (fw, fh), "StretchBlt src dims")
        px = lambda px_, py_: struct.unpack_from(
            "<I", ctypes.string_at(data + (py_ * fw + px_) * 4, 4))[0]
        self.present = (w, h, x, y, px(10, 10), px(40, 50),
                        px(fw - 1, fh - 1))
        return 1

    def do_SetStretchBltMode(self, dc, mode, *r):
        check(mode == 4, "HALFTONE")
        return 3

    def do_SetBrushOrgEx(self, dc, x, y, point, *r):
        return 1

    def do_PatBlt(self, dc, x, y, w, h, rop, *r):
        check(rop == 66, "BLACKNESS")
        return 1

    def do_GdiFlush(self, *r):
        return 1

    def do_DeleteObject(self, obj, *r):
        check(obj == 0x3001, "DeleteObject hbitmap")
        return 1

    def do_DeleteDC(self, dc, *r):
        check(dc == 0x2002, "DeleteDC memdc")
        return 1


def win64_trampoline(page, off, ident, callback_addr):
    """Asm: Win64 entry -> SysV callback(id, a1..a12) -> ret."""
    code = bytearray()
    code += b"\x57\x56"                    # push rdi; push rsi
    code += b"\x48\x83\xec\x48"            # sub rsp, 72
    code += b"\x49\x89\xca"                # mov r10, rcx (a1)
    code += b"\x4c\x89\xc1"                # mov rcx, r8 (a3)
    code += b"\x4d\x89\xc8"                # mov r8, r9 (a4)
    code += b"\x48\x8b\x84\x24\x80\x00\x00\x00"  # mov rax,[rsp+128] a5
    code += b"\x49\x89\xc1"                # mov r9, rax
    code += b"\x4c\x89\xd6"                # mov rsi, r10 (a1)
    for i in range(7):                     # a6..a12 stack copy
        src = 136 + i * 8
        code += b"\x48\x8b\x84\x24" + struct.pack("<I", src)
        code += b"\x48\x89\x44\x24" + bytes([i * 8])
    code += b"\xbf" + struct.pack("<I", ident)   # mov edi, id
    code += b"\x48\xb8" + struct.pack("<Q", callback_addr)
    code += b"\xff\xd0"                    # call rax
    code += b"\x48\x83\xc4\x48"            # add rsp, 72
    code += b"\x5e\x5f\xc3"                # pop rsi; pop rdi; ret
    ctypes.memmove(page + off, bytes(code), len(code))
    return page + off


def sysv_to_win64_helper(page, off):
    """call_wndproc(proc, hwnd, msg, wp, lp) SysV -> Win64."""
    code = (b"\x4d\x89\xc1"      # mov r9, r8 (lp)
            b"\x49\x89\xc8"      # mov r8, rcx (wp)
            b"\x48\x89\xf1"      # mov rcx, rsi (hwnd)
            b"\x48\x89\xf8"      # mov rax, rdi (proc)
            b"\x48\x83\xec\x28"  # sub rsp, 40
            b"\xff\xd0"          # call rax
            b"\x48\x83\xc4\x28"  # add rsp, 40
            b"\xc3")
    ctypes.memmove(page + off, code, len(code))
    fn = ctypes.CFUNCTYPE(ctypes.c_longlong, ctypes.c_longlong,
                          ctypes.c_longlong, ctypes.c_longlong,
                          ctypes.c_longlong, ctypes.c_longlong)
    return fn(page + off)


def verify_pe(path, expected):
    d = open(path, "rb").read()
    check(d[:2] == b"MZ", "MZ magic")
    peoff = struct.unpack_from("<I", d, 0x3C)[0]
    check(d[peoff:peoff + 4] == b"PE\0\0", "PE signature")
    machine, nsects = struct.unpack_from("<HH", d, peoff + 4)
    check(machine == 0x8664, "machine x86-64")
    opt = peoff + 24
    entry_rva = struct.unpack_from("<I", d, opt + 16)[0]
    image_base = struct.unpack_from("<Q", d, opt + 24)[0]
    size_image = struct.unpack_from("<I", d, opt + 56)[0]
    imp_rva, imp_size = struct.unpack_from("<II", d, opt + 112 + 8)
    check(imp_rva != 0, "import directory present")
    sects = []
    soff = opt + struct.unpack_from("<H", d, peoff + 20)[0]
    for i in range(nsects):
        name = d[soff + i * 40:soff + i * 40 + 8].rstrip(b"\0")
        vsize, vaddr, rawsize, rawptr = struct.unpack_from(
            "<IIII", d, soff + i * 40 + 8)
        sects.append((name, vaddr, vsize, rawptr, rawsize))

    def rva2off(rva):
        for _n, vaddr, vsize, rawptr, rawsize in sects:
            if vaddr <= rva < vaddr + max(vsize, rawsize):
                return rawptr + (rva - vaddr)
        raise SystemExit("FAIL: rva %#x not in any section" % rva)

    def cstr(off):
        end = d.index(b"\0", off)
        return d[off:end].decode()

    imports = []  # (dll, name, iat_rva)
    desc = rva2off(imp_rva)
    while True:
        oft, _ts, _fwd, name_rva, ft = struct.unpack_from(
            "<IIIII", d, desc)
        if oft == 0 and name_rva == 0 and ft == 0:
            break
        dll = cstr(rva2off(name_rva))
        thunk_rva = oft or ft
        i = 0
        while True:
            val = struct.unpack_from(
                "<Q", d, rva2off(thunk_rva) + i * 8)[0]
            if val == 0:
                break
            if not val & (1 << 63):
                fname = cstr(rva2off(val & 0x7FFFFFFF) + 2)
                imports.append((dll, fname, ft + i * 8))
            i += 1
        desc += 20
    dlls = sorted(set(dll for dll, _f, _s in imports))
    check(dlls == ["gdi32.dll", "imm32.dll", "kernel32.dll",
                   "user32.dll"],
          "import DLLs %r" % dlls)
    fnames = [f for _d, f, _s in imports]
    for needed in ("RegisterClassExW", "CreateWindowExW",
                   "PeekMessageW", "DispatchMessageW",
                   "StretchBlt", "CreateDIBSection", "SetTimer",
                   "ImmGetCompositionStringW", "ExitProcess",
                   "GetProcAddress", "GetDeviceCaps",
                   "LoadLibraryW", "CreateMenu", "AppendMenuW",
                   "SetMenu", "CheckMenuItem", "EnableMenuItem"):
        check(needed in fnames, "import %s present" % needed)
    check("GetDpiForWindow" not in fnames,
          "GetDpiForWindow must stay dynamic (no 1607 floor)")

    base = mmap_at(image_base, (size_image + 0xFFF) & ~0xFFF)
    check(base == image_base, "mapped at ImageBase")
    hdr_size = struct.unpack_from("<I", d, opt + 60)[0]
    ctypes.memmove(base, d[:hdr_size], hdr_size)
    for _n, vaddr, _vs, rawptr, rawsize in sects:
        if rawsize:
            ctypes.memmove(base + vaddr, d[rawptr:rawptr + rawsize],
                           rawsize)

    stub_page = mmap_at(None, 0x10000)
    helper = sysv_to_win64_helper(stub_page, 0x8000)
    # call_com5(proc, a, b, c, d, e) SysV -> Win64 (COM
    # DragEnter/Drop: this, data, keys, POINTL, effect*)
    com5_code = (b"\x4d\x89\xca"      # mov r10, r9 (effect)
                 b"\x4d\x89\xc1"      # mov r9, r8 (pt)
                 b"\x49\x89\xc8"      # mov r8, rcx (keys)
                 b"\x48\x89\xf1"      # mov rcx, rsi (this)
                 b"\x48\x89\xf8"      # mov rax, rdi (proc)
                 b"\x48\x83\xec\x28"  # sub rsp, 40
                 b"\x4c\x89\x54\x24\x20"  # mov [rsp+32], r10
                 b"\xff\xd0"
                 b"\x48\x83\xc4\x28"
                 b"\xc3")
    ctypes.memmove(stub_page + 0x8200, com5_code, len(com5_code))
    com5_type = ctypes.CFUNCTYPE(
        ctypes.c_longlong, *([ctypes.c_longlong] * 6))
    stub = Win32Stub(helper, com5_type(stub_page + 0x8200))

    # Python callback: (id, a1..a12) -> i64
    id_names = {}

    def on_call(ident, *args):
        name = id_names[ident]
        try:
            return stub.handle(name, args)
        except BaseException as e:  # never raise across boundary
            stub.failure = "stub %s: %s" % (name, e)
            return 0

    cb_type = ctypes.CFUNCTYPE(ctypes.c_longlong,
                               *([ctypes.c_longlong] * 13))
    callback = cb_type(on_call)
    cb_addr = ctypes.cast(callback, ctypes.c_void_p).value

    off = 0x100
    for ident, (dll, fname, slot_rva) in enumerate(imports):
        if fname == "ExitProcess":
            continue
        id_names[ident] = fname
        addr = win64_trampoline(stub_page, off, ident, cb_addr)
        ctypes.memmove(base + slot_rva, struct.pack("<Q", addr), 8)
        off += 0x100
    # GetDpiForWindow reached via GetProcAddress + call_ptr
    dpi_id = len(imports) + 1
    id_names[dpi_id] = "GetDpiForWindow"
    stub.dpi_proc_addr = win64_trampoline(stub_page, off, dpi_id,
                                          cb_addr)
    off += 0x100
    for dyn_name in ("OleInitialize", "OleUninitialize",
                     "RegisterDragDrop", "RevokeDragDrop",
                     "DoDragDrop", "ReleaseStgMedium",
                     "DragAcceptFiles", "DragQueryFileW",
                     "DragQueryPoint", "DragFinish"):
        dyn_id = len(id_names) + 100
        id_names[dyn_id] = dyn_name
        stub.dynamic_procs[dyn_name] = win64_trampoline(
            stub_page, off, dyn_id, cb_addr)
        off += 0x100
    # fake incoming IDataObject vtable (12 slots)
    fake_vtbl = ctypes.create_string_buffer(12 * 8)
    fake_obj = ctypes.create_string_buffer(16)
    stub.allocs += [fake_vtbl, fake_obj]
    fake_slots = ["FakeData_QueryInterface", "FakeData_AddRef",
                  "FakeData_Release", "FakeData_GetData",
                  "FakeData_NotImpl", "FakeData_QueryGetData",
                  "FakeData_NotImpl", "FakeData_NotImpl",
                  "FakeData_NotImpl", "FakeData_NotImpl",
                  "FakeData_NotImpl", "FakeData_NotImpl"]
    for slot, fname in enumerate(fake_slots):
        fid = len(id_names) + 200
        id_names[fid] = fname
        addr = win64_trampoline(stub_page, off, fid, cb_addr)
        off += 0x100
        struct.pack_into("<Q", fake_vtbl, slot * 8, addr)
    struct.pack_into("<Q", fake_obj, 0,
                     ctypes.addressof(fake_vtbl))
    stub.fake_data = ctypes.addressof(fake_obj)
    # ExitProcess: record ecx, unwind entry frame, ret to Python
    result_off = 0x9000
    exit_stub = (b"\x89\x0d" + struct.pack("<i", result_off - 6)
                 + b"\x48\x83\xc4\x30\xc3")
    exit_addr = stub_page + 0x8100
    ctypes.memmove(exit_addr, exit_stub, len(exit_stub))
    # fix rip-relative displacement for actual placement
    disp = (stub_page + result_off) - (exit_addr + 6)
    ctypes.memmove(exit_addr + 2, struct.pack("<i", disp), 4)
    ctypes.memmove(stub_page + result_off, struct.pack("<i", -1), 4)
    for dll, fname, slot_rva in imports:
        if fname == "ExitProcess":
            ctypes.memmove(base + slot_rva,
                           struct.pack("<Q", exit_addr), 8)

    entry = ctypes.CFUNCTYPE(None)(base + entry_rva)
    entry()
    check(stub.failure is None, stub.failure or "")
    got = struct.unpack_from(
        "<i", ctypes.string_at(stub_page + result_off, 4))[0]
    check(got == expected,
          "ExitProcess(%d) expected %d; calls=%r"
          % (got, expected, stub.names()))

    names = stub.names()
    check(names.index("RegisterClassExW")
          < names.index("CreateWindowExW"), "register before create")
    check(stub.title == "Hello Pirbaba GUI",
          "window title %r" % stub.title)
    check(stub.present is not None, "present called")
    w, h, dx, dy, p_white, p_orange, p_bg = stub.present
    check((w, h) in ((480, 320), (600, 400)),
          "present dest dims %dx%d" % (w, h))
    if (w, h) == (600, 400):
        check((dx, dy) == (20, 0),
              "letterbox offset %r" % ((dx, dy),))
    check(p_white == 0xFFFFFFFF, "pixel(10,10) white %#x" % p_white)
    check(p_orange == 4294934528, "pixel(40,50) orange %#x" % p_orange)
    check(stub.clipboard_text == "pirbaba-win32-42",
          "clipboard round-trip %r" % stub.clipboard_text)
    dpi_call = ("GetDeviceCaps"
                if os.environ.get("PIRBABA_STUB_NO_DPI_PROC")
                else "GetDpiForWindow")
    for needed in ("BeginPaint", "EndPaint", "DestroyWindow",
                   "PostQuitMessage", dpi_call,
                   "SetClipboardData", "GetClipboardData",
                   "ScreenToClient", "CreateDIBSection",
                   "StretchBlt", "DeleteObject", "DeleteDC"):
        check(needed in names, "call %s recorded" % needed)
    check(names.index("DeleteObject") < names.index("DeleteDC")
          < names.index("DestroyWindow"),
          "DIB cleanup order")
    for needed in ("LoadLibraryW", "OleInitialize",
                   "RegisterDragDrop", "RevokeDragDrop",
                   "OleUninitialize"):
        check(needed in names, "call %s recorded" % needed)
    if stub.menu_dnd:
        labels = [(flags, mid, text) for _m, flags, mid, text
                  in stub.menu_appends]
        check(labels == [(16, 0x8010, "ফাইল"),
                         (0, 1, "খোলো"),
                         (2048, 0, None),
                         (0, 2, "বন্ধ"),
                         (16, 0x8011, "সম্পাদনা"),
                         (0, 3, "টিক")],
              "menu appends %r" % (labels,))
        check(stub.menu_root == 0x8001, "SetMenu root")
        check((0x8001, 3, 8) in stub.menu_checks,
              "CheckMenuItem MF_CHECKED %r" % stub.menu_checks)
        check((0x8001, 3, 1) in stub.menu_enables,
              "EnableMenuItem MF_GRAYED %r" % stub.menu_enables)
        check(stub.ole_done, "OLE drag script ran")
        check(stub.drag_payload == "টানা-লেখা-42",
              "DoDragDrop payload %r" % stub.drag_payload)
        check(stub.released_mediums >= 2,
              "ReleaseStgMedium pairing %d" % stub.released_mediums)
    print("ok pe win32 host-stub: %d import calls, title=%r, "
          "present %dx%d pixels exact, clipboard exact, "
          "ExitProcess(%d) (not a Windows run)"
          % (len(names), stub.title, w, h, got))




# ---------------------------------------------------------------- Mach-O

class CocoaStub:
    """Recording Cocoa/AppKit implementation behind objc_msgSend."""

    def __init__(self):
        self.calls = []       # selector / symbol names in order
        self.objects = {}     # id -> dict
        self.next_id = 0x10000
        self.classes = {}     # name -> id
        self.selectors = {}   # name -> id
        self.sel_names = {}   # id -> name
        self.buffers = []     # keep ctypes buffers alive
        self.title = None
        self.rect = None
        self.style = None
        self.contents_scale = None
        self.clipboard_text = ""
        self.present = None
        self.ctx = None
        self.frame_w, self.frame_h = 480, 320
        self.visible = True
        self.empty_stage = 0
        self.imps = {}          # (class name, sel name) -> addr
        self.allocated = {}     # class name -> id
        self.delegate = None
        self.clock_calls = 0
        self.title2 = None
        self.events = [
            dict(type=5, x=100.0, y=270.0),          # mouse moved
            dict(type=1, x=100.0, y=270.0),          # left down
            dict(type=2, x=100.0, y=270.0),          # left up
            dict(type=10, keycode=0, chars="a"),      # key down
            dict(type=11, keycode=0, chars="a"),      # key up
            dict(type=22, x=100.0, y=270.0, delta=-1.0),  # scroll
        ]
        self.menu_dnd = bool(os.environ.get("PIRBABA_STUB_MENU_DND"))
        if self.menu_dnd:
            self.events = []
        self.main_menu = None
        self.menu_items = []     # NSMenuItem object ids
        self.registered_types = None
        self.drag_ended = False
        self.drag_payload = None
        self.drop_pasteboard = self.new_obj(
            "NSPasteboard", drop_text="ফেলা-বাংলা-42",
            drop_files=["/tmp/বাংলা.txt",
                        "/Users/pirbaba/note.txt"])
        self.app = self.new_obj("NSApplication")
        self.window = None
        self.view = self.new_obj("NSView")
        self.layer = self.new_obj("CALayer")
        self.pasteboard = self.new_obj("NSPasteboard")

    def new_obj(self, cls, **props):
        oid = self.next_id
        self.next_id += 0x10
        self.objects[oid] = dict(cls=cls, **props)
        return oid

    def class_id(self, name):
        if name not in self.classes:
            self.classes[name] = self.new_obj("Class", name=name)
        return self.classes[name]

    def sel_id(self, name):
        if name not in self.selectors:
            sid = self.next_id
            self.next_id += 0x10
            self.selectors[name] = sid
            self.sel_names[sid] = name
        return self.selectors[name]

    def nsstring(self, text):
        return self.new_obj("NSString", value=text)

    def string_value(self, oid):
        obj = self.objects.get(oid)
        check(obj is not None and obj["cls"] == "NSString",
              "expected NSString object, got %#x" % oid)
        return obj["value"]

    # -- C symbols --
    def do_NSClassFromString(self, name, *r):
        return self.class_id(cstr_at(name).decode())

    def do_objc_getClass(self, name, *r):
        nm = cstr_at(name).decode()
        if nm.startswith("PirbabaGui"):
            return self.allocated.get(nm, 0)
        return self.class_id(nm)

    def do_objc_allocateClassPair(self, super_id, name, extra, *r):
        nm = cstr_at(name).decode()
        cid = self.class_id(nm)
        self.objects[cid]["name"] = nm
        self.allocated[nm] = cid
        return cid

    def do_objc_registerClassPair(self, cls, *r):
        return 0

    def do_class_addMethod(self, cls, sel, imp, types, *r):
        cname = self.objects[cls].get("name", "?")
        sname = self.sel_names[sel]
        check(imp != 0, "IMP address for " + sname)
        self.imps[(cname, sname)] = imp
        return 1

    def do_objc_getProtocol(self, name, *r):
        check(cstr_at(name) in (b"NSTextInputClient",
                                b"NSDraggingDestination",
                                b"NSDraggingSource"),
              "protocol %r" % cstr_at(name))
        return self.new_obj("Protocol")

    def do_class_addProtocol(self, cls, proto, *r):
        return 1

    def do_clock_gettime(self, clk, ts, *r):
        check(clk == 6, "Darwin CLOCK_MONOTONIC")
        self.clock_calls += 1
        total_ms = 123456789 + (self.clock_calls - 1) * 100
        ctypes.memmove(ts, struct.pack(
            "<qq", total_ms // 1000,
            (total_ms % 1000) * 1000000), 16)
        return 0

    def call_imp(self, cname, sname, self_id, *args):
        imp = self.imps.get((cname, sname))
        check(imp is not None, "IMP registered %s %s" % (cname, sname))
        fn = ctypes.CFUNCTYPE(ctypes.c_longlong,
                              *([ctypes.c_longlong] * 6))(imp)
        return fn(self_id, self.sel_id(sname),
                  *(list(args) + [0] * 4)[:4])

    def do_sel_registerName(self, name, *r):
        return self.sel_id(cstr_at(name).decode())

    def do_NSApplicationMain(self, *r):
        return 0

    def do_objc_autoreleasePoolPush(self, *r):
        return self.new_obj("NSAutoreleasePool")

    def do_objc_autoreleasePoolPop(self, pool, *r):
        return 0

    def do_malloc(self, size, *r):
        buf = ctypes.create_string_buffer(size)
        self.buffers.append(buf)
        return ctypes.addressof(buf)

    def do_free(self, ptr, *r):
        return 0

    def do_usleep(self, us, *r):
        return 0

    def do_CGColorSpaceCreateDeviceRGB(self, *r):
        return self.new_obj("CGColorSpace")

    def do_CGBitmapContextCreate(self, data, w, h, bpc, bpr, cs,
                                 info, *r):
        check((bpc, bpr) == (8, w * 4), "CG bitmap bpc/bpr")
        check(info == 8198,
              "CG bitmap info alphaNoneSkipFirst|byteOrder32Little %#x" % info)
        self.ctx = (data, w, h)
        return self.new_obj("CGContext")

    def do_CGBitmapContextCreateImage(self, ctx, *r):
        data, w, h = self.ctx
        px = lambda x, y: struct.unpack_from(
            "<I", ctypes.string_at(data + (y * w + x) * 4, 4))[0]
        self.present = (w, h, px(10, 10), px(40, 50), px(w - 1, h - 1))
        return self.new_obj("CGImage")

    def do_CGImageRelease(self, img, *r):
        return 0

    def do_CGContextRelease(self, ctx, *r):
        return 0

    def do_CGColorSpaceRelease(self, cs, *r):
        return 0

    # -- objc_msgSend --
    def msg_send(self, self_id, sel_id, args):
        sel = self.sel_names.get(sel_id)
        check(sel is not None, "unknown selector id %#x" % sel_id)
        self.calls.append(sel)
        obj = self.objects.get(self_id, {})
        cls = obj.get("cls", "?")
        a = list(args) + [0] * 6
        if sel == "sharedApplication":
            return self.app
        if sel == "alloc":
            return self.new_obj(obj.get("name", "?"))
        if sel == "init":
            return self_id
        if sel == "stringWithUTF8String:":
            return self.nsstring(cstr_at(a[0]).decode())
        if sel == "UTF8String":
            data = obj["value"].encode() + b"\0"
            buf = ctypes.create_string_buffer(data, len(data))
            self.buffers.append(buf)
            return ctypes.addressof(buf)
        if sel == "distantPast":
            return self.new_obj("NSDate")
        if sel == "generalPasteboard":
            return self.pasteboard
        if sel == "methodSignatureForSelector:":
            return self.new_obj("NSMethodSignature")
        if sel == "invocationWithMethodSignature:":
            return self.new_obj("NSInvocation", args={})
        if sel == "setTarget:":
            obj["target"] = a[0]
            return 0
        if sel == "setSelector:":
            obj["selector"] = self.sel_names[a[0]]
            return 0
        if sel == "setArgument:atIndex:":
            size = 32 if (a[1] == 2 and obj.get(
                "selector", "").startswith(
                    ("initWithContentRect",
                     "setDraggingFrame"))) else 8
            obj["args"][a[1]] = ctypes.string_at(a[0], size)
            return 0
        if sel == "invoke":
            return self.invoke(obj)
        if sel == "getReturnValue:":
            data = obj.get("return_bytes", b"\0" * 8)
            ctypes.memmove(a[0], data, len(data))
            return 0
        if sel == "setActivationPolicy:":
            check(a[0] == 0, "NSApplicationActivationPolicyRegular")
            return 1
        if sel == "setTitle:":
            if self.title is None:
                self.title = self.string_value(a[0])
            else:
                self.title2 = self.string_value(a[0])
            return 0
        if sel == "setDelegate:":
            self.delegate = a[0]
            return 0
        if sel == "setContentView:":
            self.view = a[0]
            return 0
        if sel in ("setAutoresizingMask:", "makeFirstResponder:"):
            return 1
        if sel == "inputContext":
            return self.new_obj("NSTextInputContext")
        if sel == "handleEvent:":
            return 1
        if sel == "isKindOfClass:":
            want = self.objects[a[0]].get("name")
            return 1 if cls == want else 0
        if sel == "string":
            return self.nsstring(obj.get("value", ""))
        if sel == "array":
            return self.new_obj("NSArray")
        if sel in ("arrowCursor", "pointingHandCursor",
                   "IBeamCursor", "crosshairCursor",
                   "openHandCursor", "closedHandCursor"):
            return self.new_obj("NSCursor", kind=sel)
        if sel == "set" and cls == "NSCursor":
            return 0
        if sel in ("setReleasedWhenClosed:",
                   "setAcceptsMouseMovedEvents:", "setWantsLayer:",
                   "finishLaunching", "setLayerContentsRedrawPolicy:",
                   "setOpaque:", "begin", "setDisableActions:",
                   "commit", "flush"):
            return 0
        if sel == "contentView":
            return self.view
        if sel == "layer":
            return self.layer
        if sel == "setContentsGravity:":
            check(self.string_value(a[0]) == "resizeAspect",
                  "contentsGravity resizeAspect")
            return 0
        if sel == "setContents:":
            check(self.objects[a[0]]["cls"] == "CGImage",
                  "layer contents is CGImage")
            return 0
        if sel == "center":
            return 0
        if sel == "makeKeyAndOrderFront:":
            self.visible = True
            return 0
        if sel == "activateIgnoringOtherApps:":
            check(a[0] == 1, "activateIgnoringOtherApps YES")
            return 0
        if sel == "isVisible":
            return 1 if self.visible else 0
        if sel == "close":
            self.visible = False
            return 0
        if sel == "nextEventMatchingMask:untilDate:inMode:dequeue:":
            check(a[0] == -1, "NSEventMaskAny")
            check(a[3] == 1, "dequeue YES")
            check(self.string_value(a[2]) == "kCFRunLoopDefaultMode",
                  "run loop mode")
            if self.events:
                ev = self.events.pop(0)
                return self.new_obj("NSEvent", **ev)
            if self.menu_dnd and self.empty_stage == 0:
                self.empty_stage = 1
                sender = None
                for item_id in self.menu_items:
                    if self.objects[item_id].get("tag") == 2:
                        sender = item_id
                check(sender is not None, "menu item tag 2 exists")
                self.call_imp("PirbabaGuiDelegate",
                              "pirbabaMenuAction:",
                              self.delegate, sender)
                drag_sender = self.new_obj("NSDraggingInfo")
                for imp_sel in ("draggingEntered:",
                                "draggingUpdated:",
                                "performDragOperation:"):
                    ret = self.call_imp("PirbabaGuiView", imp_sel,
                                        self.view, drag_sender)
                    check(ret == 1, "%s returns copy" % imp_sel)
                return 0
            if self.empty_stage == 0:
                self.empty_stage = 1
                self.frame_w, self.frame_h = 640, 400
                self.call_imp("PirbabaGuiDelegate",
                              "windowDidBecomeKey:",
                              self.delegate, self.window)
            elif self.empty_stage == 1:
                self.empty_stage = 2
                self.call_imp("PirbabaGuiView",
                              "setMarkedText:selectedRange:"
                              "replacementRange:",
                              self.view, self.nsstring("বাং"),
                              3, 0, (1 << 63) - 1)
                self.call_imp("PirbabaGuiView",
                              "insertText:replacementRange:",
                              self.view, self.nsstring("বাংলা"),
                              (1 << 63) - 1, 0)
            elif self.empty_stage == 2:
                self.empty_stage = 3
                self.call_imp("PirbabaGuiDelegate",
                              "windowDidResignKey:",
                              self.delegate, self.window)
                self.call_imp("PirbabaGuiDelegate",
                              "windowWillClose:",
                              self.delegate, self.window)
                self.visible = False
            return 0
        if sel == "sendEvent:":
            return 0
        if sel == "type":
            return obj["type"]
        if sel == "keyCode":
            return obj.get("keycode", 0)
        if sel == "buttonNumber":
            return 0
        if sel == "characters":
            return self.nsstring(obj.get("chars", ""))
        if sel == "clearContents":
            self.clipboard_text = ""
            return 1
        if sel == "setString:forType:":
            check(self.string_value(a[1])
                  == "public.utf8-plain-text", "pasteboard type")
            self.clipboard_text = self.string_value(a[0])
            return 1
        if sel == "stringForType:":
            check(self.string_value(a[0])
                  == "public.utf8-plain-text", "pasteboard type get")
            if obj.get("drop_text") is not None:
                return self.nsstring(obj["drop_text"])
            return self.nsstring(self.clipboard_text)

        if sel == "initWithTitle:":
            obj["title"] = self.string_value(a[0])
            obj.setdefault("items", [])
            return self_id
        if sel == "initWithTitle:action:keyEquivalent:":
            obj["title"] = self.string_value(a[0])
            obj["action"] = self.sel_names.get(a[1]) if a[1] else None
            obj["key"] = self.string_value(a[2])
            self.menu_items.append(self_id)
            return self_id
        if sel == "addItem:":
            obj.setdefault("items", []).append(a[0])
            return 0
        if sel == "setSubmenu:":
            obj["submenu"] = a[0]
            return 0
        if sel == "separatorItem":
            return self.new_obj("NSMenuItem", title=None,
                                separator=True)
        if sel == "setTag:":
            obj["tag"] = a[0]
            return 0
        if sel == "tag":
            return obj.get("tag", 0)
        if sel == "setTarget:":
            obj["target"] = a[0]
            return 0
        if sel == "setState:":
            obj["state"] = a[0]
            return 0
        if sel == "setEnabled:":
            obj["enabled"] = a[0]
            return 0
        if sel == "setMainMenu:":
            self.main_menu = a[0]
            return 0
        if sel == "arrayWithObjects:count:":
            items = [struct.unpack_from(
                "<Q", ctypes.string_at(a[0] + i * 8, 8))[0]
                for i in range(a[1])]
            return self.new_obj("NSArray", items=items)
        if sel == "count":
            return len(obj.get("items", []))
        if sel == "objectAtIndex:":
            return obj["items"][a[0]]
        if sel == "registerForDraggedTypes:":
            types = [self.string_value(t)
                     for t in self.objects[a[0]]["items"]]
            check(types == ["public.utf8-plain-text",
                            "public.file-url"],
                  "dragged types %r" % types)
            self.registered_types = types
            return 0
        if sel == "unregisterDraggedTypes":
            return 0
        if sel == "draggingPasteboard":
            return self.drop_pasteboard
        if sel == "readObjectsForClasses:options:":
            check(obj.get("drop_files") is not None,
                  "readObjects on drop pasteboard")
            return self.new_obj("NSArray", items=[
                self.new_obj("NSURL", value=path)
                for path in obj["drop_files"]])
        if sel == "path":
            return self.nsstring(obj["value"])
        if sel == "currentEvent":
            return self.new_obj("NSEvent", type=1, x=100.0, y=270.0)
        if sel == "initWithPasteboardWriter:":
            obj["writer"] = a[0]
            return self_id
        if sel == "beginDraggingSessionWithItems:event:source:":
            items = self.objects[a[0]]["items"]
            check(len(items) == 1, "dragging items count")
            writer = self.objects[items[0]]["writer"]
            self.drag_payload = self.string_value(writer)
            check(self.drag_payload == "টানা-লেখা-42",
                  "drag payload %r" % self.drag_payload)
            check(a[1] != 0, "dragging session event")
            check(a[2] == self.view, "dragging session source")
            session = self.new_obj("NSDraggingSession")
            self.call_imp(
                "PirbabaGuiView",
                "draggingSession:endedAtPoint:operation:",
                self.view, session, 1)
            self.drag_ended = True
            return session
        raise SystemExit("FAIL: no Cocoa stub for selector " + sel)

    def invoke(self, inv):
        sel = inv.get("selector", "")
        target = inv.get("target", 0)
        args = inv.get("args", {})
        if sel == "initWithContentRect:styleMask:backing:defer:":
            rect = struct.unpack("<4d", args[2])
            style = struct.unpack("<q", args[3])[0]
            backing = struct.unpack("<q", args[4])[0]
            defer = struct.unpack("<q", args[5])[0]
            self.rect = rect
            self.style = style
            check(rect == (0.0, 0.0, 480.0, 320.0),
                  "content rect %r" % (rect,))
            check(style == 15, "styleMask titled|closable|min|resize")
            check(backing == 2 and defer == 0, "backing buffered")
            self.window = target
            self.objects[target]["cls"] = "NSWindow"
            inv["return_bytes"] = struct.pack("<q", target)
            return 0
        if sel in ("frame", "bounds"):
            inv["return_bytes"] = struct.pack(
                "<4d", 0.0, 0.0, float(self.frame_w),
                float(self.frame_h))
            return 0
        if sel == "locationInWindow":
            ev = self.objects[target]
            inv["return_bytes"] = struct.pack(
                "<2d", ev.get("x", 0.0), ev.get("y", 0.0))
            return 0
        if sel == "deltaY":
            ev = self.objects[target]
            inv["return_bytes"] = struct.pack("<d", ev.get("delta", 0.0))
            return 0
        if sel == "backingScaleFactor":
            inv["return_bytes"] = struct.pack("<d", 2.0)
            return 0
        if sel == "setContentsScale:":
            self.contents_scale = struct.unpack("<d", args[2])[0]
            return 0
        if sel == "draggingLocation":
            inv["return_bytes"] = struct.pack("<2d", 100.0, 270.0)
            return 0
        if sel == "setDraggingFrame:contents:":
            rect = struct.unpack("<4d", args[2])
            check(abs(rect[2] - 100.0) < 0.1
                  and abs(rect[3] - 20.0) < 0.1
                  and rect[0] == 0.0 and rect[1] == 0.0,
                  "dragging frame %r" % (rect,))
            return 0
        raise SystemExit("FAIL: no Cocoa invoke stub for " + sel)


def verify_macho(path, expected):
    d = open(path, "rb").read()
    magic, cputype, _sub, filetype, ncmds, _sizeofcmds = \
        struct.unpack_from("<IIIIII", d, 0)
    check(magic == 0xFEEDFACF, "MH_MAGIC_64")
    check(cputype == 0x01000007, "CPU_TYPE_X86_64")
    check(filetype == 2, "MH_EXECUTE")
    entryoff = None
    segments = []
    dylibs = []
    bind = None
    off = 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", d, off)
        if cmd == 0x19:
            segname = d[off + 8:off + 24].rstrip(b"\0")
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from(
                "<QQQQ", d, off + 24)
            segments.append((segname, vmaddr, vmsize, fileoff, filesize))
        elif cmd == 0x0C:
            nameoff = struct.unpack_from("<I", d, off + 8)[0]
            end = d.index(b"\0", off + nameoff)
            dylibs.append(d[off + nameoff:end].decode())
        elif cmd == 0x80000022:
            bind = struct.unpack_from("<II", d, off + 16)
        elif cmd == 0x80000028:
            entryoff = struct.unpack_from("<Q", d, off + 8)[0]
        off += size
    check(entryoff is not None, "LC_MAIN present")
    for needed in ("AppKit", "Foundation", "CoreGraphics",
                   "libobjc", "libSystem"):
        check(any(needed in lib for lib in dylibs),
              "dylib %s loaded (%r)" % (needed, dylibs))
    check(bind is not None and bind[1] > 0, "bind stream present")

    bind_off, bind_size = bind
    stream = d[bind_off:bind_off + bind_size]
    binds = []
    ordinal = symbol = segidx = offset = None

    def uleb(i):
        result = 0
        shift = 0
        while True:
            byte = stream[i]
            i += 1
            result |= (byte & 0x7F) << shift
            shift += 7
            if not byte & 0x80:
                return result, i

    i = 0
    while i < len(stream):
        op = stream[i] & 0xF0
        imm = stream[i] & 0x0F
        i += 1
        if op == 0x00:
            break
        elif op == 0x10:
            ordinal = imm
        elif op == 0x20:
            ordinal, i = uleb(i)
        elif op == 0x40:
            end = stream.index(b"\0", i)
            symbol = stream[i:end].decode()
            i = end + 1
        elif op == 0x50:
            check(imm == 1, "bind type pointer")
        elif op == 0x70:
            segidx = imm
            offset, i = uleb(i)
        elif op == 0x90:
            binds.append((ordinal, symbol, segidx, offset))
            offset += 8
        else:
            raise SystemExit("FAIL: unknown bind opcode %#x" % op)
    check(binds, "binds non-empty")

    base_vm = segments[0][1]
    total = max(vm + vs for _n, vm, vs, _fo, _fs in segments) - base_vm
    base = mmap_at(base_vm, (total + 0xFFF) & ~0xFFF)
    check(base == base_vm, "mapped at vmaddr")
    for _name, vmaddr, _vmsize, foff, fsize in segments:
        if fsize:
            ctypes.memmove(vmaddr, d[foff:foff + fsize], fsize)

    stub = CocoaStub()
    stub.failure = None
    keepalive = []

    def make_callback(sym):
        name = sym[1:]  # strip leading underscore

        def on_call(*args):
            try:
                if name == "objc_msgSend":
                    return stub.msg_send(args[0], args[1], args[2:])
                stub.calls.append(name)
                fn = getattr(stub, "do_" + name, None)
                check(fn is not None, "no Cocoa stub for " + name)
                return fn(*args)
            except BaseException as e:
                stub.failure = "stub %s: %s" % (name, e)
                return 0

        cb_type = ctypes.CFUNCTYPE(ctypes.c_longlong,
                                   *([ctypes.c_longlong] * 8))
        cb = cb_type(on_call)
        keepalive.append(cb)
        return ctypes.cast(cb, ctypes.c_void_p).value

    for ordinal, symbol, segidx, offset in binds:
        check(1 <= ordinal <= len(dylibs), "bind ordinal in range")
        slot = segments[segidx][1] + offset
        ctypes.memmove(slot, struct.pack("<Q", make_callback(symbol)), 8)

    entry = base_vm + entryoff
    code = ctypes.string_at(entry, 64)
    check(code[0] == 0xE8, "entry starts with call main")
    exit_seq = b"\x48\xc7\xc0\x01\x00\x00\x02\x0f\x05"
    idx = code.find(exit_seq)
    check(0 < idx < 32, "macOS exit syscall sequence at entry")
    patch = b"\x48\x89\xf8\xc3" + b"\x90" * (len(exit_seq) - 4)
    ctypes.memmove(entry + idx, patch, len(patch))
    fn = ctypes.CFUNCTYPE(ctypes.c_longlong)(entry)
    got = fn()
    check(stub.failure is None, stub.failure or "")
    check(got == expected,
          "main returned %d expected %d; calls=%r"
          % (got, expected, stub.calls[:40]))
    check(stub.title == "Hello Pirbaba GUI",
          "window title %r" % stub.title)
    check(stub.contents_scale == 2.0,
          "contentsScale %r" % stub.contents_scale)
    check(stub.present is not None, "present called")
    w, h, p_white, p_orange, p_bg = stub.present
    check((w, h) == (480, 320), "present dims %dx%d" % (w, h))
    check(p_white == 0xFFFFFFFF, "pixel(10,10) white %#x" % p_white)
    check(p_orange == 4294934528, "pixel(40,50) orange %#x" % p_orange)
    check(stub.clipboard_text in ("pirbaba-cocoa-42",
                                  "pirbaba-win32-42"),
          "clipboard round-trip %r" % stub.clipboard_text)
    for needed in ("sharedApplication",
                   "nextEventMatchingMask:untilDate:inMode:dequeue:",
                   "setContents:", "close", "setDelegate:",
                   "setContentView:"):
        check(needed in stub.calls, "selector %s recorded" % needed)
    for cname, sname in (
            ("PirbabaGuiDelegate", "windowShouldClose:"),
            ("PirbabaGuiDelegate", "windowWillClose:"),
            ("PirbabaGuiDelegate", "windowDidBecomeKey:"),
            ("PirbabaGuiView", "insertText:replacementRange:"),
            ("PirbabaGuiView",
             "setMarkedText:selectedRange:replacementRange:")):
        check((cname, sname) in stub.imps,
              "IMP %s %s registered" % (cname, sname))
    veto = stub.call_imp("PirbabaGuiDelegate",
                         "windowShouldClose:",
                         stub.delegate, stub.window)
    check(veto in (0, 1), "windowShouldClose: returns %r" % veto)
    for cname, sname in (
            ("PirbabaGuiDelegate", "pirbabaMenuAction:"),
            ("PirbabaGuiView", "draggingEntered:"),
            ("PirbabaGuiView", "performDragOperation:"),
            ("PirbabaGuiView",
             "draggingSession:endedAtPoint:operation:")):
        check((cname, sname) in stub.imps,
              "IMP %s %s registered" % (cname, sname))
    check(stub.registered_types == ["public.utf8-plain-text",
                                    "public.file-url"],
          "registerForDraggedTypes %r" % stub.registered_types)
    if stub.menu_dnd:
        check(stub.main_menu is not None, "setMainMenu called")
        main_items = stub.objects[stub.main_menu]["items"]
        titles = [stub.objects[i].get("title") for i in main_items]
        check(titles == ["Pirbaba", "ফাইল", "সম্পাদনা"],
              "main menu titles %r" % titles)
        file_menu = stub.objects[main_items[1]]["submenu"]
        file_titles = [stub.objects[i].get("title")
                       for i in stub.objects[file_menu]["items"]]
        check(file_titles == ["খোলো", None, "বন্ধ"],
              "file menu titles %r" % file_titles)
        item3 = [stub.objects[i] for i in stub.menu_items
                 if stub.objects[i].get("tag") == 3][0]
        check(item3.get("state") == 1, "menu check state")
        check(item3.get("enabled") == 0, "menu enable state")
        check(stub.drag_ended, "dragging session ended IMP")
        check(stub.drag_payload == "টানা-লেখা-42",
              "drag payload %r" % stub.drag_payload)
    print("ok macho cocoa host-stub: %d objc/C calls, title=%r, "
          "rect=%r scale=%s, present %dx%d pixels exact, "
          "clipboard exact, main=%d (not a macOS run)"
          % (len(stub.calls), stub.title, stub.rect,
             stub.contents_scale, w, h, got))


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "pe":
        verify_pe(sys.argv[2], int(sys.argv[3]))
    elif mode == "macho":
        verify_macho(sys.argv[2], int(sys.argv[3]))
    else:
        raise SystemExit("unknown mode " + mode)
