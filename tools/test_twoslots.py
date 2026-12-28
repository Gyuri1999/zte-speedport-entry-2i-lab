#!/usr/bin/env python3
"""The two systems in slot 1: spupdate writes them, the first stage chooses.
Both are run here on a file as the flash.

    test_twoslots.py path/to/spupdate.c LZMA1ENC [path/to/cross/bin]

With the cross tools and qemu-system-mips the whole first stage is run too.
"""
import concurrent.futures as cf
import lzma, os, random, shutil, struct, subprocess, sys, tempfile, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ST = os.path.join(HERE, "..", "loader", "stage1")
sys.path[:0] = [HERE, ST]
import mkslot, mkupdate

SRC, ENC = sys.argv[1:3]
B, S1 = mkslot.BLOCK, mkslot.SLOT[1]
T = tempfile.mkdtemp(prefix="twoslots-")
XZ = os.environ.get("XZ", "/opt/homebrew/opt/xz")
EXE, CHO = os.path.join(T, "spupdate"), os.path.join(T, "choose")
subprocess.run(["cc", "-DSIM", "-Wall", "-Wextra", "-O1", "-g", "-fsanitize=address,undefined",
                "-I" + XZ + "/include", "-o", EXE, SRC, "-L" + XZ + "/lib", "-llzma", "-lz"], check=True)
open(T + "/c.c", "w").write(r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>
#include "bootlog.h"
static FILE *f; static int fail;
int bl_read(int page, uint8_t *b) { if (fail == 1) return -1; fseek(f, (900L * 64 + page) * 2048, SEEK_SET); return fread(b, 1, 64, f) != 64; }
int bl_program(int page, const uint8_t *b) { uint8_t p[2048]; if (fail == 2) return -1; if (page < 1 || page > 63) abort();
 fseek(f, (900L * 64 + page) * 2048, SEEK_SET); if (fread(p, 1, 2048, f) != 2048) abort(); for (int i = 0; i < 2048; i++) if (p[i] != 0xff) abort();
 fseek(f, (900L * 64 + page) * 2048, SEEK_SET); fwrite(b, 1, 64, f); fflush(f); return 0; }
int bl_head_crc(uint32_t *c) { uint8_t h[64]; fseek(f, 425L * 131072, SEEK_SET); if (fread(h, 1, 64, f) != 64) return -1; *c = (uint32_t)h[60] << 24 | h[61] << 16 | h[62] << 8 | h[63]; return 0; }
uint32_t bl_crc32(const uint8_t *p, size_t n) { return crc32(0, p, n); }
int main(int c, char **v) { struct bl_b b; int t; f = fopen(v[1], "r+b"); if (c > 2) fail = atoi(v[2]);
 int w = bl_choose(&b, &t); printf("%s %d %u %u %u\n", (const char *[]){ "A", "watched", "B", "stock" }[w], t, b.addr, b.len, b.crc); return fclose(f); }
''')
subprocess.run(["cc", "-DHOSTTEST", "-Wall", "-Wextra", "-g", "-fsanitize=address,undefined", "-I" + ST,
                "-o", CHO, T + "/c.c", ST + "/bootlog.c", "-lz"], check=True)
rnd, bad = random.Random(2), 0


def ok(name, cond):
    global bad
    bad += not cond
    print(("ok    " if cond else "FAIL  ") + name)


def vers(n):
    return f"NetBSD 11.1_STABLE (BCM63381_MD) #{n}: Mon Dec 28 0{n}:00:00 EET 2026"


def image(stage, kernel, load=0x80010000, entry=0x80010000):
    """as mkimage.py"""
    s = bytearray(stage) + bytes(-len(stage) % 16)
    f = [{"id": lzma.FILTER_LZMA1, "preset": 6, "lc": 3, "lp": 0, "pb": 2, "dict_size": 1 << 24}]
    c = lzma.compress(kernel, format=lzma.FORMAT_RAW, filters=f)
    img = s + struct.pack(">8I", 0x53504250, load, entry, len(kernel), zlib.crc32(kernel), len(c), zlib.crc32(c), 93) + c
    img += bytes(-len(img) % 4)
    img[8:12] = b"SPB1"
    img[12:16] = struct.pack(">I", len(img))
    return bytes(img)


def cont(img, name):
    p = os.path.join(T, name)
    open(p, "wb").write(img)
    return mkupdate.container(ENC, p)


IMG, CON, FW = {}, {}, {}
for n in range(1, 5):
    k = rnd.randbytes(300000 + 70000 * n) + b"@(#)" + vers(n).encode() + b"\n\0" + bytes(200000)
    IMG[n] = image(rnd.randbytes(9000), k)
    CON[n] = cont(IMG[n], f"i{n}")
    FW[n] = mkupdate.pack(CON[n], f"NetBSD test #{n}".encode(), b"today")
st = bytearray(rnd.randbytes(200000) + bytes(200000)); st[8:16] = b"STCK" + struct.pack(">I", 400000)
stock, cs = bytes(st), cont(bytes(st), "stock")
fl = bytearray(b"\xff" * (960 * B))
for start in mkslot.SLOT:
    fl[start:start + 32] = mkslot.KMAGIC + bytes(16)
    fl[start + 0x20:start + 0x20 + len(cs)] = cs
    fs = zlib.crc32(bytes(fl[start + mkslot.FSOFF:start + mkslot.FSOFF + mkslot.FSLEN]))
    h = bytearray(512); h[0xc4:0xd4] = mkslot.HMAGIC
    o = start + mkslot.HEADOFF
    fl[o:o + 512] = mkslot.head_fix(h, start, len(cs), zlib.crc32(cs), fs, 2)
STOCKED = bytes(fl)


def tool(exe, args, flash, run=0, **env):
    d = tempfile.mkdtemp(dir=T)
    f = os.path.join(d, "f")
    open(f, "wb").write(flash)
    a = [exe] + [f if x == "F" else x for x in args]
    for i, x in enumerate(a):
        if isinstance(x, bytes):
            a[i] = os.path.join(d, "fw"); open(a[i], "wb").write(x)
    e = {**os.environ, "SIM_FLASH": f, "SIM_VERSION": vers(run) if run else "", **{k: str(v) for k, v in env.items()}}
    r = subprocess.run(a, env=e, capture_output=True, text=True, cwd=d)
    out = open(f, "rb").read()
    shutil.rmtree(d)
    if "runtime error" in r.stderr or "Sanitizer" in r.stderr:
        print(r.stderr); ok("sanitizer", False)
    return r.returncode, out, r.stdout


def write(flash, n, run, **env): return tool(EXE, ["write", FW[n], "state"], flash, run, **env)
def choose(flash, *a):
    r, f, o = tool(CHO, ["F", *a], flash)
    assert r == 0, o
    w = o.split()
    return f, w[0], int(w[1]), tuple(map(int, w[2:]))


def b_is(flash, b, n):
    d = flash[b[0]:b[0] + b[1]]
    return b[0] == 352 * B and zlib.crc32(d) == b[2] and d == CON[n]


def cfe(flash):
    r = mkslot.boot_checks(flash, say=lambda *_: None)
    return None if r is None else "stock" if r[1] == stock else next((n for n in IMG if IMG[n] == r[1]), "?")


def info(flash, run): return dict(l.split("=", 1) for l in tool(EXE, ["info"], flash, run)[2].splitlines())
def crash(flash):
    """what is started while the new system never comes up"""
    seq = []
    for _ in range(6):
        flash, w, t, b = choose(flash)
        seq.append(w + (str(t) if w == "watched" else ""))
    return flash, seq, b


# from RAM onto the stock layout: nothing to keep
r, f1, _ = write(STOCKED, 1, 0)
ok("first update: starts, no previous one", r == 0 and cfe(f1) == 1 and info(f1, 1)["prev"] == "")
f, seq, b = crash(f1)
ok("it never comes up: three tries, then stock", seq == ["watched1", "watched2", "watched3", "stock", "stock", "stock"])
g, w, t, b = choose(f1)
r, g, _ = tool(EXE, ["ok"], g, 1)
h, w, t, b = choose(g)
ok("it comes up at the first try: A from then on, nothing written any more", w == "A" and h == g and info(g, 1)["ok"] == "yes")
r, h, _ = tool(EXE, ["ok"], g, 1)
ok("ok twice writes once", h == g)

# the next one keeps it
r, f2, _ = write(g, 2, 1)
i = info(f2, 2)
ok("second update: the running one is kept", r == 0 and cfe(f2) == 2 and i["prev"] == vers(1) and i["new"] == vers(2) and i["running"] == "new")
f, seq, b = crash(f2)
ok("it never comes up: three tries, then the previous one", seq == ["watched1", "watched2", "watched3", "B", "B", "B"] and b_is(f, b, 1))
i = info(f, 1)
ok("seen from the previous one", i["running"] == "prev" and i["fell"] == "yes")
r, h, _ = tool(EXE, ["ok"], f, 1)
ok("the previous one does not confirm the new one", h == f)
r, f3, _ = write(f, 3, 1)
_, w, t, b = choose(f3)
ok("update from the previous one: it is kept, not the bad one", r == 0 and cfe(f3) == 3 and w == "watched" and t == 1 and b_is(f3, b, 1))
two = tool(EXE, ["ok"], choose(choose(f2)[0])[0], 2)[1]
ok("comes up at the second try", choose(two)[1] == "A" and info(two, 2)["tries"] == "2")
r, f3, _ = write(two, 3, 2)
ok("third update: the second is kept", b_is(f3, choose(f3)[3], 2) and info(f3, 3)["prev"] == vers(2))
r, h, _ = tool(EXE, ["back"], tool(EXE, ["ok"], choose(f3)[0], 3)[1], 3)
ok("back by hand", r == 0 and choose(h)[1] == "B" and tool(EXE, ["back"], h, 3)[0] == 1)
ok("back without a previous one is refused", tool(EXE, ["back"], f1, 1)[0] == 1)

# a system written by the older spupdate: no information
old = bytearray(f1); old[900 * B:901 * B] = b"\xff" * B; old = bytes(old)
ok("without information: started as ever, nothing written", choose(old)[:2] == (old, "A"))
r, f2o, _ = write(old, 2, 1)
ok("update from it: found by its version, kept", info(f2o, 2)["prev"] == vers(1) and b_is(f2o, choose(f2o)[3], 1))
r, f2o, _ = write(old, 2, 4)
ok("another one is running: nothing kept", info(f2o, 2)["prev"] == "")
stale = bytearray(f1); stale[900 * B:901 * B] = f2[900 * B:901 * B]
ok("information about another system is not used", choose(bytes(stale))[:2] == (bytes(stale), "A"))
r, f2b, _ = write(g, 2, 1, SIM_BAD=353)
ok("bad block where the kept one goes: update without it", r == 0 and cfe(f2b) == 2 and info(f2b, 2)["prev"] == "")

# faults of the log never keep A from starting for the first time
ok("log cannot be read or written", choose(f2, "1")[1] == "A" and choose(f2, "2")[1] == "A")
dmg = bytearray(f2); dmg[900 * B + 2048:900 * B + 2048 + 64] = rnd.randbytes(64)
f, seq, b = crash(bytes(dmg))
ok("a damaged record is passed over", seq[:4] == ["watched1", "watched2", "watched3", "B"])
full = bytearray(f2)
for p in range(1, 64): full[900 * B + p * 2048:900 * B + p * 2048 + 64] = rnd.randbytes(64)
ok("log full: A", choose(bytes(full))[1] == "A")

# power cut at every 7th step of an update over a confirmed system
def cut(n):
    r, f, _ = write(two, 3, 2, SIM_CUT=n)
    if r == 0: return "end"
    w = cfe(f)
    if w == "stock": return True
    f, c, t, b = choose(f)
    return (w == 2 and n == 1) or (w == 3 and (c == "A" or c == "watched") and (b[1] == 0 or b_is(f, b, 2)))
with cf.ThreadPoolExecutor(8) as ex: res = list(ex.map(cut, [1, 2, 3] + list(range(4, 1500, 13))))
steps = [x for x in res if x != "end"]
ok(f"power cut at {len(steps)} steps: stock, or the new one with a good previous one", all(steps) and "end" in res)

# the whole first stage in an emulator
if len(sys.argv) > 3 and shutil.which("qemu-system-mips"):
    X = os.path.join(sys.argv[3], "mipseb--netbsd-")
    CF = ("-EB -march=mips32 -msoft-float -G 0 -fno-pic -mno-abicalls -ffreestanding -fno-builtin "
          "-fno-tree-loop-distribute-patterns -fno-asynchronous-unwind-tables -O2").split()
    q = os.path.join(T, "q"); os.mkdir(q)
    D = ["-DQEMU_TEST", "-DERASE_BLOCK=425", "-DWAIT_SECS=1", '-DBUILD="qemu"']
    for n in ("main.c", "lzma.c", "bootlog.c", "start.S"):
        subprocess.run([X + "gcc", *CF, *D, "-c", "-o", f"{q}/{n}.o", f"{ST}/{n}"], check=True)
    subprocess.run([X + "ld", "-EB", "-T", ST + "/link.ld", "-o", q + "/s.elf", *[f"{q}/{n}.o" for n in ("start.S", "main.c", "lzma.c", "bootlog.c")]], check=True)
    subprocess.run([X + "objcopy", "-O", "binary", "-j", ".text", q + "/s.elf", q + "/s.bin"], check=True)
    stage = open(q + "/s.bin", "rb").read()
    def kern(n):
        """prints its number, then resets nothing: it hangs"""
        open(q + "/k.S", "w").write(f'''.set noreorder
.globl _start
_start: lui $t0,0xb800
 li $t1,{ord("0") + n}
 li $t2,{ord("K")}
 sb $t2,0x3f8($t0)
 sb $t1,0x3f8($t0)
 sb $t2,0x3f8($t0)
1: b 1b
 nop
''')
        subprocess.run([X + "gcc", *CF, "-c", "-o", q + "/k.o", q + "/k.S"], check=True)
        subprocess.run([X + "ld", "-EB", "-Ttext", "0x80010000", "-e", "0x80010000", "-o", q + "/k.elf", q + "/k.o"], check=True)
        subprocess.run([X + "objcopy", "-O", "binary", "-j", ".text", q + "/k.elf", q + "/k.bin"], check=True)
        return open(q + "/k.bin", "rb").read() + rnd.randbytes(200000) + vers(n).encode() + b"\n\0" + bytes(100000)
    qi = {n: image(stage, kern(n)) for n in (1, 2)}
    qc = {n: cont(qi[n], f"q{n}") for n in (1, 2)}
    qf = [mkupdate.pack(qc[n], b"q", b"d") for n in (1, 2)]
    a = tool(EXE, ["write", qf[0], "s"], STOCKED, 0)[1]
    a = tool(EXE, ["ok"], choose(a)[0], 1)[1]
    b2 = tool(EXE, ["write", qf[1], "s"], a, 1)[1]

    def emu(flash):
        d = tempfile.mkdtemp(dir=T)
        open(d + "/img", "wb").write(qi[2])
        open(d + "/fl", "wb").write(flash[352 * B:426 * B] + flash[900 * B:901 * B])
        # qemu's own loader sets the machine up and jumps to the entry
        open(d + "/w.S", "w").write(f'.section .text\n.globl _start\n_start: .incbin "{d}/img"\n')
        subprocess.run([X + "gcc", *CF, "-c", "-o", d + "/w.o", d + "/w.S"], check=True)
        subprocess.run([X + "ld", "-EB", "-Ttext", "0x80010000", "-e", "0x80010000", "-o", d + "/w.elf", d + "/w.o"], check=True)
        p = subprocess.Popen(["qemu-system-mips", "-M", "malta", "-m", "128", "-display", "none", "-monitor", "none",
                              "-serial", "file:" + d + "/out", "-kernel", d + "/w.elf",
                              "-device", f"loader,file={d}/fl,addr=0x4000000,force-raw=on"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(120):
            time.sleep(0.25)
            o = open(d + "/out", "rb").read() if os.path.exists(d + "/out") else b""
            if b"K1K" in o or b"K2K" in o or b"stopped" in o or p.poll() is not None: break
        p.kill(); e = p.stderr.read()
        return o.decode("latin1") + e.decode()[:300]
    fell = b2
    for _ in range(4): fell = choose(fell)[0]
    nob = bytearray(fell); nob[352 * B + 5000] ^= 1
    with cf.ThreadPoolExecutor(3) as ex: o1, o2, o3 = ex.map(emu, (b2, fell, bytes(nob)))
    ok("emulator: new system, first try", "K2K" in o1 and "try 1 of 3" in o1)
    ok("emulator: given up, the previous one starts", "K1K" in o2 and "started in place" in o2 and "K2K" not in o2)
    ok("emulator: the previous one is damaged: stock", "damaged" in o3 and "(stock)" in o3)
    if bad: print(o1[-700:], "\n=====\n", o2[-900:], "\n=====\n", o3[-700:])
shutil.rmtree(T)
print("ALL TESTS PASSED" if not bad else f"{bad} FAILED")
sys.exit(bad != 0)
