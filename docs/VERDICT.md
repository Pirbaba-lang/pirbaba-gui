# Real-machine verdict checklist (depth15)

VM-te ja proof hoyeche: fake Wayland compositor, Xvfb, host-stub
Win32/Cocoa, Mesa llvmpipe. **Real machine verdict ekhono baki** —
ei checklist tomar PC-te (Ryzen 5650G / Vega 7 / Ubuntu) chaliye
report pathao. Pack: `pirbaba-gui-verdict-pack.zip` (README Banglish
step-by-step + script + Windows/Mac binary shoho).

Prottek item: command, expected result, fail dekhte kemon, ki
pathabe (screenshot/terminal output). Jeta pass, seta "PASS" likhe
report template-e boshao; fail hole exact output/screenshot.

## Setup

```sh
unzip pirbaba-gui-verdict-pack.zip && cd pirbaba-gui-verdict-pack
# pirbaba compiler PATH-e thakte hobe (0.11.0+; 0.12 hole bhalo)
pirbaba version
echo "session=$XDG_SESSION_TYPE display=$DISPLAY wayland=$WAYLAND_DISPLAY"
```

## 1. Hosted registry real network

```sh
export PIRBABA_REGISTRY=https://pirbaba-lang.github.io/pirbaba-registry
export PIRBABA_ED25519_PUBKEY=e331d60d5b798deeb11de1b02d59dabb764071918b9af15bc8330dffea8ab709
pirbaba search gui
pirbaba info gui
mkdir -p /tmp/gui-consumer && cd /tmp/gui-consumer
cp ~/pirbaba-gui-verdict-pack/examples/hello/main.prr .  # path miliye nao
printf '[package]\nname = "consumer"\nversion = "0.1.0"\nentry = "main.prr"\n' > pirbaba.toml
pirbaba add gui@0.14.3 && pirbaba fetch && pirbaba build main.prr hello
./hello --frames 60; echo exit=$?
```

Expected: search-e gui/gui_win32/gui_cocoa, info-te 0.14.3 signed,
hello window khulbe, exit=42. Fail: "registry request failed" hole
network/proxy output shoho pathao. Wrong-key test (optional):
pubkey shob 0 diye add — reject hobar kotha.

## 2. Hello X11 + Wayland

Pack-er `linux/` folder-e prebuilt binary + source dutai ache.

```sh
cd pirbaba-gui-verdict-pack/linux
./hello            # window khulbe, click/key, close button-e bondho
WAYLAND_DISPLAY= ./hello   # X11/XWayland path jor kore
./hello --frames 120; echo exit=$?   # exit=42 expected
```

Expected: window, rect/text render, resize-e letterbox, close kaj
kore. Wayland session-e default run Wayland backend nebe; X11
session-e X11. Fail: kalo window, crash, close na howa — screenshot
+ terminal output pathao.

## 3. Shaped Bangla (shaped_view)

```sh
./shaped_view --check; echo exit=$?   # exit=42, ink=... print
./shaped_view   # window-e বাংলা যুক্তাক্ষর: ক্ষ স্ত্রী র্ক কি কো
```

Font lagbe: `/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf`
(na thakle `sudo apt install fonts-noto-core`; pack-e font copy-o
ache `fonts/`-e). Expected: conjunct thikmoto bosha, matra ulta na,
reph thik jaygay. Fail: bhanga jukto, box (tofu), ulta matra —
screenshot pathao, eitai ashol verdict.

## 4. Wayland depth (clipboard / IME / scale)

```sh
./wayland_depth   # scale_milli, clipboard, text_input print hobe
```

Expected: scale_milli tomar display scale onujayi (100%=1000,
150%=1500), clipboard set/get byte count mile, Bangla IME (Avro/
ibus) diye type korle preedit/commit event print. Fail: scale 0,
clipboard 0 byte, IME event nai — output pathao.

## 5. DnD + primary selection

```sh
./dnd_primary   # window khula rekhe file manager theke file drop koro,
                # browser theke text drag koro
```

Expected: drag enter/motion/drop event print, drop text/file path
exact (Bangla filename holeo). Primary: onno app-e text select kore
ei window-te middle-click — primary get byte print. Fail: drop
event ashe na, path bhanga — ki drag korechile shoho bolo.

## 6. Focus + timer

```sh
./focus_timer   # window-te click / onno window-te click, timer event dekho
```

Expected: focus in/out event, timer repeat event print. Fail: focus
event ulta/nai — output pathao.

## 7. GPU GLX (Vega 7 verdict)

```sh
./gpu_glx   # renderer string print hobe
```

Expected: renderer-e **Vega / RADV / AMD** — `llvmpipe` lekha thakle
seta software, FAIL hishebe report koro (VM-te llvmpipe-i chilo).
Pixel check pass + exit code shoho output pathao.

## 8. Dashboard

```sh
./dashboard   # candlestick chart, button click, scroll
```

Expected: chart render, hover/click response, Bangla label thik.
Screenshot pathao — design verdict tomar chokh-i final.

## 9. Windows (jodi Windows machine thake)

`windows/win32_hello.exe` + `windows/platform_menu_dnd.exe`
unsigned — SmartScreen ashle "More info → Run anyway".
Expected: window, menu bar (ফাইল/খোলো), menu click event, Explorer
theke file drop, text drag. Fail: crash/kalo window — screenshot.

## 10. macOS (jodi Mac thake)

`macos/cocoa_hello` + `macos/platform_menu_dnd` unsigned —
Gatekeeper block korle right-click → Open, ba
`xattr -d com.apple.quarantine <file>`.
Expected: window, NSMenu, drag-drop. Candidate IME window jayga
bhul hote pare (known blocker) — hole note koro.

## Report template (copy kore pathao)

```
Machine: Ubuntu version / session (Wayland/X11) / scale %
1 registry: PASS/FAIL + output
2 hello: PASS/FAIL
3 shaped Bangla: PASS/FAIL + screenshot
4 wayland depth: PASS/FAIL + scale_milli=
5 dnd+primary: PASS/FAIL
6 focus+timer: PASS/FAIL
7 gpu_glx: renderer=... PASS/FAIL
8 dashboard: PASS/FAIL + screenshot
9 windows: PASS/FAIL/not tested
10 macos: PASS/FAIL/not tested
```
