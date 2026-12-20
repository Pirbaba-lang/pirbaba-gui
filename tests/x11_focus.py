#!/usr/bin/env python3
"""Depth9 X11 focus test helper (stdlib only, raw protocol).

Second X11 connection: find the window titled
"Pirbaba GUI focus timer" via QueryTree + WM_NAME, then
SetInputFocus to it, sync, wait, SetInputFocus away (None).
The client under test must receive FocusIn then FocusOut
(GUI_EV_FOCUS button 1 then 0). No xdotool/xprop needed.
"""
import os
import socket
import struct
import sys
import time

TITLE = b"Pirbaba GUI focus timer"


def parse_display():
    disp = os.environ.get("DISPLAY", ":0")
    host, _, rest = disp.partition(":")
    num = int(rest.split(".")[0] or "0")
    return host, num


def read_exact(sock, n):
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("X11 connection closed")
        data += chunk
    return data


def auth_cookie(display_num):
    path = os.environ.get("XAUTHORITY") or os.path.expanduser("~/.Xauthority")
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return b"", b""
    pos = 0

    def field():
        nonlocal pos
        (length,) = struct.unpack_from(">H", data, pos)
        pos += 2
        value = data[pos:pos + length]
        pos += length
        return value

    best = (b"", b"")
    while pos + 2 <= len(data):
        (family,) = struct.unpack_from(">H", data, pos)
        pos += 2
        _addr = field()
        number = field()
        name = field()
        cookie = field()
        if name == b"MIT-MAGIC-COOKIE-1":
            if number == str(display_num).encode():
                return name, cookie
            best = (name, cookie)
    return best


def pad4(n):
    return (4 - (n % 4)) % 4


class X11:
    def __init__(self):
        host, num = parse_display()
        if host in ("", "unix"):
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.connect(f"/tmp/.X11-unix/X{num}")
        else:
            self.sock = socket.create_connection((host, 6000 + num))
        name, cookie = auth_cookie(num)
        setup = struct.pack("<BBHHHHH", ord("l"), 0, 11, 0,
                            len(name), len(cookie), 0)
        setup += name + b"\0" * pad4(len(name))
        setup += cookie + b"\0" * pad4(len(cookie))
        self.sock.sendall(setup)
        head = read_exact(self.sock, 8)
        if head[0] != 1:
            reason = head[1]
            extra = read_exact(self.sock, struct.unpack_from("<H", head, 6)[0] * 4)
            raise ConnectionError(
                f"X11 setup refused: {extra[:reason]!r}")
        body = read_exact(self.sock, struct.unpack_from("<H", head, 6)[0] * 4)
        # setup body: release, rid-base, rid-mask, motion-buffer,
        # vendor-len, max-request-len, roots, formats, ...
        vendor_len = struct.unpack_from("<H", body, 16)[0]
        num_formats = body[21]
        screens_off = 32 + ((vendor_len + 3) // 4) * 4 + num_formats * 8
        self.root = struct.unpack_from("<I", body, screens_off)[0]
        self.seq = 0

    def request(self, payload):
        self.seq += 1
        self.sock.sendall(payload)
        return self.seq

    def reply(self):
        """Read packets until a reply; return its 32+extra bytes."""
        while True:
            packet = read_exact(self.sock, 32)
            if packet[0] == 1:
                extra_len = struct.unpack_from("<I", packet, 4)[0] * 4
                if extra_len:
                    packet += read_exact(self.sock, extra_len)
                return packet
            if packet[0] == 0:
                raise ConnectionError(
                    f"X11 error code={packet[1]} major={packet[10]}")
            # event packet: ignore

    def query_tree(self, window):
        self.request(struct.pack("<BBHI", 15, 0, 2, window))
        rep = self.reply()
        count = struct.unpack_from("<H", rep, 16)[0]
        return [struct.unpack_from("<I", rep, 32 + i * 4)[0]
                for i in range(count)]

    def wm_name(self, window):
        # GetProperty(window, WM_NAME=39, AnyPropertyType=0,
        #             offset=0, length=64 words), delete=0
        self.request(struct.pack("<BBHIIIII", 20, 0, 6, window,
                                 39, 0, 0, 64))
        rep = self.reply()
        fmt = rep[1]
        value_len = struct.unpack_from("<I", rep, 16)[0]
        nbytes = value_len * (fmt // 8 if fmt else 0)
        return rep[32:32 + nbytes]

    def set_input_focus(self, window):
        # SetInputFocus(revertTo=PointerRoot=1, focus, time=0)
        self.request(struct.pack("<BBHII", 42, 1, 3, window, 0))

    def get_input_focus(self):
        self.request(struct.pack("<BBH", 43, 0, 1))
        rep = self.reply()
        # GetInputFocus reply: focus window at offset 8
        return struct.unpack_from("<I", rep, 8)[0]


def main():
    x = X11()
    target = None
    for _ in range(100):
        for child in x.query_tree(x.root):
            try:
                if x.wm_name(child) == TITLE:
                    target = child
                    break
            except ConnectionError:
                continue
        if target is not None:
            break
        time.sleep(0.1)
    if target is None:
        print("x11_focus: target window not found", file=sys.stderr)
        return 1
    print(f"x11_focus: target=0x{target:x} root=0x{x.root:x}")
    x.set_input_focus(target)
    focus = x.get_input_focus()
    print(f"x11_focus: focus after set=0x{focus:x}")
    if focus != target:
        print("x11_focus: focus did not move to target", file=sys.stderr)
        return 1
    time.sleep(0.4)
    x.set_input_focus(0)  # None
    focus = x.get_input_focus()
    print(f"x11_focus: focus after clear=0x{focus:x}")
    if focus == target:
        print("x11_focus: focus still on target", file=sys.stderr)
        return 1
    print("x11_focus ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
