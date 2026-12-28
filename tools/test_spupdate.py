#!/usr/bin/env python3
"""Test spupdate (the router's flash writer) on this computer, with a file
as the flash.

    test_spupdate.py path/to/spupdate.c LZMA1ENC [BACKUP UPDATE.spfw]

A made-up flash is used: the slot layout is real, the contents are not.
The power is cut at every page and erase of an update; each time the boot
checks of mkslot.py (what CFE does) must start either the stock slot or
the complete new system.  With a flash backup and an update file one
complete update is also made on a copy of the backup.
"""
import concurrent.futures as cf
import os, random, shutil, struct, subprocess, sys, tempfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "loader", "stage1")]
import mkslot, mkupdate

SRC, ENC = sys.argv[1:3]
B = mkslot.BLOCK
T = tempfile.mkdtemp(prefix="spupdate-")
EXE = os.path.join(T, "spupdate")
XZ = os.environ.get("XZ", "/opt/homebrew/opt/xz")
subprocess.run(["cc", "-DSIM", "-Wall", "-Wextra", "-O1", "-g",
                "-fsanitize=address,undefined", "-I" + XZ + "/include", "-o", EXE,
                SRC, "-L" + XZ + "/lib", "-llzma", "-lz"], check=True)
rnd = random.Random(1)
bad = 0


def ok(name, cond):
    global bad
    bad += not cond
    print(("ok    " if cond else "FAIL  ") + name)


def program(size, tag):
    """something the size check and the SPB1 check accept"""
    d = bytearray(rnd.randbytes(size // 2) + bytes(size - size // 2))
    d[8:12] = tag
    struct.pack_into(">I", d, 12, size)
    return bytes(d)


def cont(prog, name):
    p = os.path.join(T, name)
    open(p, "wb").write(prog)
    return mkupdate.container(ENC, p)


stock, new = program(400000, b"STCK"), program(600000, b"SPB1")
cs, cn = cont(stock, "stock"), cont(new, "new")
flash = bytearray(b"\xff" * (960 * B))
flash[:B] = rnd.randbytes(B)                      # "boot loader"
for start in mkslot.SLOT:
    flash[start:start + 16] = mkslot.KMAGIC
    flash[start + 0x20:start + 0x20 + len(cs)] = cs
    flash[start + mkslot.FSOFF:start + mkslot.FSOFF + 300000] = rnd.randbytes(300000)
    fs = zlib.crc32(bytes(flash[start + mkslot.FSOFF:start + mkslot.FSOFF + mkslot.FSLEN]))
    h = bytearray(512)
    h[0xc4:0xd4] = mkslot.HMAGIC
    o = start + mkslot.HEADOFF
    flash[o:o + 512] = mkslot.head_fix(h, start, len(cs), zlib.crc32(cs), fs, 2)
    flash[o + 512:o + 4000] = rnd.randbytes(3488)
flash = bytes(flash)
good = mkupdate.pack(cn, b"NetBSD test #1", b"today")


def run(fw, base=flash, **env):
    """(exit code, flash afterwards, state)"""
    d = tempfile.mkdtemp(dir=T)
    f, u, s = (os.path.join(d, n) for n in ("flash", "fw", "state"))
    open(f, "wb").write(base)
    open(u, "wb").write(fw)
    e = {**os.environ, "SIM_FLASH": f, **{k: str(v) for k, v in env.items()}}
    r = subprocess.run([EXE, "write", u, s], env=e, capture_output=True, text=True)
    out = open(f, "rb").read(), open(s).read() if os.path.exists(s) else ""
    nxt = subprocess.run([EXE, "next"], env=e, capture_output=True, text=True).stdout.strip()
    shutil.rmtree(d)
    if "Sanitizer" in r.stderr or "runtime error" in r.stderr:
        print(r.stderr)
        ok("sanitizer", False)
    return r.returncode, *out, nxt


def starts(f):
    r = mkslot.boot_checks(f, say=lambda *_: None)
    return None if r is None else (r[0], r[1])


STOCK, NEW = (mkslot.SLOT[0], stock), (mkslot.SLOT[1], new)
S1, H1 = mkslot.SLOT[1], mkslot.SLOT[1] + mkslot.HEADOFF + B


def outside_same(f, base=flash):
    L = 900 * B         # the log of the first stage, see test_twoslots.py
    return f[:S1] == base[:S1] and f[H1:L] == base[H1:L] and f[L + B:] == base[L + B:]


ok("before: stock starts", starts(flash) == STOCK)
r, f1, s, n = run(good)
ok("update: exit 0, state done", r == 0 and "step=done" in s)
ok("update: the new system starts", starts(f1) == NEW and n == "netbsd")
ok("update: nothing outside slot 1 changed", outside_same(f1))
r, f2, s, n = run(good, base=f1)
ok("update over an update", r == 0 and starts(f2) == NEW and outside_same(f2))
gone = f1[:H1 - B] + b"\xff" * B + f1[H1:]
r, f2, s, n = run(good, base=gone)
ok("update after an interrupted one", r == 0 and starts(f2) == NEW)

# refused files change nothing
flip = lambda d, i: d[:i] + bytes([d[i] ^ 1]) + d[i + 1:]
other = cont(program(600000, b"XXXX"), "other")
for name, fw, why in (
        ("one bit of the payload", flip(good, 5000), "sum"),
        ("one bit of the header", flip(good, 85), "sum"),
        ("cut short", good[:-100], "short"),
        ("longer", good + b"x", "short"),
        ("empty", b"", "format"),
        ("some other file", rnd.randbytes(100000), "format"),
        ("too big", good + bytes(7 << 20), "size"),
        ("another board", mkupdate.pack(cn, b"v", b"d", b"zxhn-h108n"), "board"),
        ("not our first stage", mkupdate.pack(other, b"v", b"d"), "content"),
        ("damaged stream", mkupdate.pack(flip(cn, 90000), b"v", b"d"), "content"),
        ("trailing bytes", mkupdate.pack(struct.pack(">3I", 0x80010000, 0x80010000, len(cn) - 8) + cn[12:] + b"zzzz", b"v", b"d"), "content")):
    r, f, s, n = run(fw)
    ok(f"refused: {name} ({why})", r == 1 and f == flash and f"error={why}\n" in s and "old=kept" in s)
# no way back: do not start
for name, at in (("kernel", mkslot.SLOT[0] + 5000), ("file system", mkslot.SLOT[0] + mkslot.FSOFF + 77),
                 ("head", mkslot.SLOT[0] + mkslot.HEADOFF + 0x100)):
    b = flip(flash, at)
    r, f, s, n = run(good, base=b)
    ok(f"refused: stock {name} damaged", r == 1 and f == b and "error=fallback" in s)
r, f, s, n = run(good, SIM_BAD=289)
ok("refused: bad block in the kernel area", r == 1 and f == flash and "error=badblock" in s)

# power cut at every step
total = 1 + ((0x20 + len(cn) + B - 1) // B) * 65 + 1 + 65
def cut(i, base):
    r, f, s, n = run(good, base=base, SIM_CUT=i)
    st = starts(f)
    return r == 99 and outside_same(f, base) and (st == STOCK or (st == NEW and i > total - 64) or
            (i == 1 and st == starts(base)))
with cf.ThreadPoolExecutor(6) as ex:
    res = list(ex.map(lambda i: cut(i, f1), range(1, total + 1, 1 if "--all" in sys.argv else 5)))
    res += list(ex.map(lambda i: cut(i, f1), [1, 2, 3, total - 65, total - 64, total - 63, total - 1, total]))
ok(f"power cut at {len(res)} of {total} steps: stock or complete new system", all(res))

args = [a for a in sys.argv[3:] if a != "--all"]
if len(args) == 2:
    base = open(args[0], "rb").read()
    r, f, s, n = run(open(args[1], "rb").read(), base=base)
    st = starts(f)
    ok("real backup and update: slot 1 starts", r == 0 and st is not None and st[0] == S1 and st[1][8:12] == b"SPB1")
    ok("real backup: nothing outside slot 1 changed", outside_same(f, base))
shutil.rmtree(T)
print("ALL TESTS PASSED" if not bad else f"{bad} FAILED")
sys.exit(bad != 0)
