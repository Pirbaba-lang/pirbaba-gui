# Publishing — where the packages live, how to consume them

Depth13 (2026-12-21), user gate: "Package publish chalao";
Depth14 (2026-12-21), user gate: "Hosted registry chalao";
Depth15 (2026-12-21), user gate: "Both" (signing key +
real-machine verdict round).
Depth16 (2026-12-21), user gate: "eitakei aro improve ar
upgrade koro" — registry web UI (package cards +
`p/<name>.html`, client-side search), trilingual search
aliases (`janala`, `জানালা`, `ui`, ...), `build_static
--check` integrity validation (pure-Pirbaba SHA-256 tree
checksum recompute, signature form/pubkey vs `keys/`, no
`.py`, byte-consistency), registry CI on push, and
one-command `scripts/publish.prr` (dry-run/push) in the
registry repo. All registry tooling is Pirbaba; no Python.
Published with pirbaba **0.12.0-dev** (the shared compiler
binary at publish time; the 0.12.0 release was running in
parallel in the creator chat).

## Registry location — hosted

**`https://pirbaba-lang.github.io/pirbaba-registry`** —
repo [Pirbaba-lang/pirbaba-registry](https://github.com/Pirbaba-lang/pirbaba-registry)
(public, MIT), served by GitHub Pages. The Pirbaba HTTP
registry protocol read path is plain GETs
(`GET /index/<name>`, `/packages/<name>/<version>/meta`,
`/packages/<name>/<version>/files[/<rel>]`,
`/owners/<name>`, `/search/<query>`; pirbaba-lang
`LANGUAGE.md`), so a static file tree is a conforming
read-only registry. The registry repo root doubles as a
local-directory registry (`<name>/<version>/` trees +
`.pirbaba-index/`, source of truth); `index/`, `packages/`,
`owners/`, `search/` are generated from it by
`scripts/build_static.prr` in that repo. The version file
list is stored as `packages/<name>/<version>/files.html`
and served at `GET .../files` via GitHub Pages pretty-URL
serving (verified live: 200, no redirect), because a
static tree cannot hold both a file `files` and a
directory `files/`. `registry/` in this repo remains as
an offline mirror for the test suite.

Publishing is a git commit to the registry repo (the
audit trail), not an HTTP PUT: no anonymous publish API.
Static limits: `search` answers generated keyword tokens
only (package names + description words; an arbitrary
substring query 404s and the client reports "registry has
no search endpoint"); Pages propagation can take a minute
or two after push.

Proof (2026-12-21): live Pages endpoints return 200
(index/meta/files/lib/search/owners) and hosted bytes are
sha256-identical to the local tree (9/9 sampled, incl.
all three `src/lib.prr`). Consumer add/fetch/lock/build/
run (Xvfb exit 42), Win32 PE and Cocoa Mach-O builds, and
search/info were proven against the identical static tree
served locally with Pages pretty-URL semantics. The
pirbaba client's own HTTPS fetch of the hosted URL could
not run from this VM: its egress is proxy-only (direct
UDP DNS and TCP are blocked) and the registry client has
no proxy support (compiler problem 4 below). Real-network
client fetch is still owed — first run on an open network
or the user's PC is the verdict.

## Published

| package | version | form | licence |
|---|---|---|---|
| `gui` | 0.14.3 | source (`src/lib.prr`, README, docs), Ed25519-signed | MIT |
| `gui_win32` | 0.14.3 | source (`src/lib.prr`, README), Ed25519-signed | MIT |
| `gui_cocoa` | 0.14.3 | source (`src/lib.prr`, README), Ed25519-signed | MIT |

0.14.0 was published first, then **yanked for `gui`** the
same day: its `candles_draw` used `vec_get_ref` (move-out
semantics, CL25) on a `&Vec`, which the current compiler
(0.12.0-dev, stricter `&` vs `&mut` checking) rejects — and
which silently zeroed candles on every draw under the old
compiler. Fixed with a non-mutating read in 0.14.1; all
three packages bumped in lockstep. Yanked versions are
excluded from new resolution; existing locks still fetch.
0.14.2 is a docs-only re-publish (install instructions +
corrected integrity note inside the package snapshot);
0.14.1 code is identical and remains fetchable.

0.14.3 is a signing-only lockstep bump (code identical to
0.14.2; versions are immutable, so signing existing 0.14.2
in place was not done). **Ed25519-signed** with the project
key. Public key:

```
e331d60d5b798deeb11de1b02d59dabb764071918b9af15bc8330dffea8ab709
```

Published in the registry repo at `keys/gui-signing.pub`
(served at
https://pirbaba-lang.github.io/pirbaba-registry/keys/gui-signing.pub)
and in this repo's README. The private seed lives outside
every repo (`~/workspace/.pirbaba/gui-signing.key`, chmod
600 on the maintainer VM) and is never printed or
committed — **backup of that file is owed by the owner**;
losing it means a new key and a pubkey rotation notice.
`scripts/publish.sh` signs automatically when the seed file
is present. Signature form in registry metadata:
`ed25519:<pubkey-hex>:<sig-hex>` over
name/version/tree-checksum (`.pirbaba-signature` locally,
`signature=` in HTTP meta, recorded in the lock).

Consumer verification:

```sh
export PIRBABA_ED25519_PUBKEY=e331d60d5b798deeb11de1b02d59dabb764071918b9af15bc8330dffea8ab709
pirbaba add gui@0.14.3   # wrong pubkey / tampered tree rejects
```

Integrity: sha256 tree checksum in the registry stamp and
the consumer's `pirbaba.lock`. Measured 2026-12-21: `add`
against a registry copy with a tampered `src/lib.prr`
**succeeded** unsigned — checksum verification on first add
is not enforced by pirbaba 0.12.0-dev (compiler problem for
pirbaba-lang). Signed + trusted-pubkey is the enforced
path. Depth15 consumer proof (2026-12-21, local registry):
correct pubkey `add gui@0.14.3` prints "signature verified
gui 0.14.3", fetch+build+hello Xvfb exit 42; wrong pubkey
(all-zero) rejects "signature verification failed for gui
(tampered or wrong key)" exit 1; tampered registry copy
(appended `src/lib.prr`) rejects with the same error both
with and without a pinned pubkey (embedded pubkey is
verified). Older versions (<=0.14.2) remain unsigned.
Registry tooling is Pirbaba from depth15:
`scripts/build_static.prr` in the registry repo replaced
`build_static.py` (deleted) with byte-identical static
tree output (diff -r clean on index/packages/owners/
search + identical stdout).

## Consume

```sh
export PIRBABA_REGISTRY=https://pirbaba-lang.github.io/pirbaba-registry
pirbaba search gui
pirbaba info gui
# Linux:
pirbaba add gui@0.14.3
pirbaba fetch
pirbaba build main.prr app        # use gui;
# Windows target:
pirbaba add gui_win32@0.14.3
pirbaba fetch
pirbaba build --target windows main.prr app.exe   # use gui_win32;
# macOS target:
pirbaba add gui_cocoa@0.14.3
pirbaba fetch
pirbaba build --target macos main.prr app         # use gui_cocoa;
```

One backend per program. Offline: clone
Pirbaba-lang/pirbaba-registry (or use `registry/` in this
repo) and point `PIRBABA_REGISTRY` at that directory;
`search`/`info` work against it too.

## Prebuilt `.prlib` — blocked, exact repros (for pirbaba-lang)

The user's main package target is publish-once reusable
prebuilt binaries. gui 0.2.0 proved that path in 2026-12-20
(native `.prlib`, broken-vendor-source consumer still built).
At 0.14.0 it is blocked by three compiler problems, all
reproduced 2026-12-21 with pirbaba 0.12.0-dev:

1. **`publish --prebuilt` segfaults (exit 139) when the
   library source exceeds 256 KiB.** gui `src/lib.prr` is
   583,531 bytes. Minimal repro: a package whose
   `src/lib.prr` is ~300 KB of `//` comment padding plus one
   `pub fn` — `pirbaba publish --prebuilt --registry <dir>`
   segfaults after copying the source tree; ~200 KB
   publishes fine. Bisecting the real gui lib: prefix of
   7,253 lines (262,110 bytes) errors cleanly, 7,254 lines
   (262,156 bytes) segfaults — the 262,144-byte buffer in
   `compiler/prebuilt.prr` (the `cli_read(path, buf,
   262144)` scan) is the boundary. A clean diagnostic (or a
   bigger/dynamic buffer) is needed; a segfault is never
   acceptable. Note gui also has 538 top-level fns, above
   the 512-entry prebuilt fn table (513 trivial fns →
   clean "ineligible surface" error), so the table cap
   needs raising too before gui can publish prebuilt.
2. **Subset-only packages can never publish `--prebuilt`.**
   `gui_win32`/`gui_cocoa` are subset code (externs, static
   buffers); `publish --prebuilt` requires the native
   (x86_64-linux) artifact to succeed first and aborts with
   "source published but prebuilt build failed (ineligible
   surface)" before trying the windows/macos targets —
   even though `pirbaba build --target-lib windows
   packages/gui_win32/src/lib.prr out` and `--target-lib
   macos` for cocoa both build fine standalone. Publish
   should publish the eligible non-native artifacts when
   native is ineligible (or accept a target filter).
3. `--target-lib` output named `.prlib` is a raw PE32+ DLL /
   Mach-O dylib, not a `.prlib` container: `pirbaba inspect`
   on it fails "`.prlib` verify failed, reason 1". Either
   wrap it or document that target-lib artifacts are raw
   toolchain libraries, not registry prebuilts. (Manually
   placing the raw DLL under `registry/.../prebuilt/` would
   be the wrong format, so we did not.)

4. **Registry HTTPS client has no proxy support.**
   `PIRBABA_REGISTRY=https://pirbaba-lang.github.io/pirbaba-registry
   pirbaba search gui` in a proxy-only network (direct UDP
   DNS/TCP blocked, `HTTPS_PROXY` set) fails "registry
   request failed (unreachable?)": the client does raw DNS
   A via resolv.conf + direct TCP and ignores
   `HTTPS_PROXY`/`https_proxy` (HTTP CONNECT). Corporate/
   sandboxed networks are exactly where a hosted registry
   must work. Fix: honor `HTTPS_PROXY` with CONNECT +
   optional Basic auth, TLS end-to-end unchanged.

Until 1+2 are fixed, consumers compile the library source
(fetch + build) — correct, checksum-verified, just not
no-rebuild. Fix path on our side if the caps stay: split
`src/lib.prr` into sibling modules under 256 KiB each and
under 512 concrete fns total is impossible trilingually
(46 fns/language platform-side is fine; Linux gui surface
is the big one), so the compiler caps are the real fix.

## Re-publish (next version)

Bump `version` in `pirbaba.toml` +
`packages/*/pirbaba.toml`, then:

```sh
PIRBABA=/path/to/pirbaba PIRBABA_HOME=/path/to/pirbaba-lang \
  sh scripts/publish.sh
```

The script stages clean trees (repo root would bundle
examples/tests sources into `gui`), source-publishes all
three into a clone of Pirbaba-lang/pirbaba-registry
(`PIRBABA_REGISTRY_REPO`, default `~/workspace/pirbaba-registry`,
cloned if missing) and into the `registry/` mirror here,
regenerates the static HTTP tree there, and prints the
commit/push commands (`PUSH=1` does them). Versions are
immutable — re-publishing an existing version is rejected.
