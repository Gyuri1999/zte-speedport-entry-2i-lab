#!/usr/bin/env python3
"""Build and check ZTE "CSP" slot images for the Speedport Entry 2i.

Layout of a slot (see docs/netbsd-router-roadmap.md, "CFE boot study"):
  +0x000000  kernel magic, then at +0x20 the container:
             load address, entry, packed length, lzma-alone stream
  +0x1a0000  file system area, 0xf80000 bytes
  +0x1120000 version head (512 bytes) at the start of its own block

This tool never touches the router.  It only reads a flash backup and
writes files.

  mkslot.py check BACKUP
      rebuild both stock heads from the slots' own contents and compare
      them bit for bit; then run the boot checks on the backup.
  mkslot.py build BACKUP LZMA1ENC FLAT OUTDIR [--seq N]
      slot 1 with FLAT (a program for 0x80010000) as its kernel and the
      stock file system left as it is.  Writes kernel.bin (the blocks to
      put at the slot start), head.bin (the head block) and, as a check,
      the whole flash as it would look, run through the boot checks.
"""
import lzma, os, struct, subprocess, sys, zlib

BLOCK = 0x20000
SLOT = (0x00f00000, 0x02400000)
KOFF, FSOFF, FSLEN, HEADOFF = 0x20, 0x1a0000, 0xf80000, 0x1120000
KMAGIC = bytes.fromhex("33333333cccccccc88888888dddddddd")
HMAGIC = bytes.fromhex("33333333666666669999999 9cccccccc".replace(" ", ""))
LOADADDR = 0x80010000
LIMIT = 0x1700000


def head_fix(head, start, klen, kcrc, fscrc, seq):
    """A copy of head with the fields CFE checks filled in."""
    h = bytearray(head)
    struct.pack_into(">3I", h, 0x34, klen, KOFF, kcrc)
    struct.pack_into(">3I", h, 0x40, FSLEN, FSOFF, fscrc)
    struct.pack_into(">I", h, 0xf0, HEADOFF)
    struct.pack_into(">3I", h, 0x1e8, SLOT[0], SLOT[1], start)
    struct.pack_into(">I", h, 0x1f4, seq)
    struct.pack_into(">I", h, 0x1fc, zlib.crc32(bytes(h[:0x1fc])))
    return bytes(h)


def boot_checks(flash, say=print):
    """What CFE does, as far as it was read from its code.  Returns
    (slot, unpacked kernel) of the version it would start, or None."""
    found = []
    for off in range(0, len(flash), BLOCK):
        h = flash[off:off + 0x200]
        if h[0xc4:0xd4] != HMAGIC:
            continue
        if zlib.crc32(h[:0x1fc]) != struct.unpack_from(">I", h, 0x1fc)[0]:
            say(f"  head at {off:#x}: bad CRC, ignored")
            continue
        if struct.unpack_from(">I", h, 0xb8)[0] != 0:
            say(f"  head at {off:#x}: marked not OK, ignored")
            continue
        start, seq = struct.unpack_from(">2I", h, 0x1f0)
        if flash[start:start + 16] != KMAGIC:
            say(f"  head at {off:#x}: no kernel magic at {start:#x}")
            continue
        found.append((seq, off, start, h))
        say(f"  head at {off:#x}: slot start {start:#x}, number {seq}")
    # larger number first; equal numbers: the first one found
    order = sorted(found, key=lambda v: -v[0])
    for seq, off, start, h in order:
        klen, koff, kcrc, fslen, fsoff, fscrc = struct.unpack_from(">6I", h, 0x34)
        if zlib.crc32(flash[start + fsoff:start + fsoff + fslen]) != fscrc:
            say(f"  slot {start:#x}: fs crc error, try the other version")
            continue
        k = flash[start + koff:start + koff + klen]
        if zlib.crc32(k) != kcrc:
            say(f"  slot {start:#x}: kernel crc error, try the other version")
            continue
        load, entry, clen = struct.unpack_from(">3I", k, 0)
        try:
            raw = lzma.decompress(k[12:12 + clen], format=lzma.FORMAT_ALONE)
        except lzma.LZMAError as e:
            say(f"  slot {start:#x}: cannot unpack ({e})")
            continue
        if len(raw) > LIMIT or load != LOADADDR:
            say(f"  slot {start:#x}: load {load:#x} / size {len(raw)} refused")
            continue
        say(f"  -> starts slot {start:#x}: {len(raw)} bytes at {load:#x}, entry {entry:#x}")
        return start, raw
    say("  -> nothing to start (boot mode)")
    return None


def check(backup):
    flash = open(backup, "rb").read()
    ok = True
    for n, start in enumerate(SLOT):
        head = flash[start + HEADOFF:start + HEADOFF + 0x200]
        clen = struct.unpack_from(">I", flash, start + KOFF + 8)[0]
        klen = 12 + clen
        k = flash[start + KOFF:start + KOFF + klen]
        fs = flash[start + FSOFF:start + FSOFF + FSLEN]
        blank = bytearray(head)
        for o in (0x34, 0x38, 0x3c, 0x40, 0x44, 0x48, 0xf0, 0x1e8, 0x1ec, 0x1f0, 0x1f4, 0x1fc):
            blank[o:o + 4] = b"\0\0\0\0"          # forget what we compute
        seq = struct.unpack_from(">I", head, 0x1f4)[0]
        mine = head_fix(blank, start, klen, zlib.crc32(k), zlib.crc32(fs), seq)
        same = mine == head
        ok &= same
        print(f"slot {n}: stock head rebuilt {'bit for bit' if same else 'DIFFERENT'}")
    print("boot checks on the backup:")
    r = boot_checks(flash)
    ok &= r is not None and r[0] == SLOT[0]
    return ok


def build(backup, enc, flat, outdir, seq):
    flash = bytearray(open(backup, "rb").read())
    prog = open(flat, "rb").read()
    start = SLOT[1]
    os.makedirs(outdir, exist_ok=True)
    packed = os.path.join(outdir, "kernel.lzma")
    subprocess.run([enc, flat, packed], check=True)
    lz = open(packed, "rb").read()
    os.remove(packed)
    assert lzma.decompress(lz, format=lzma.FORMAT_ALONE) == prog
    cont = struct.pack(">3I", LOADADDR, LOADADDR, len(lz)) + lz
    kreg = KMAGIC + b"\0" * (KOFF - 16) + cont
    assert len(kreg) < HEADOFF - BLOCK, "kernel does not fit in the slot"
    if len(kreg) > FSOFF:
        # Longer than the stock kernel area: it runs on into the file
        # system area.  CFE takes both lengths from the head and only
        # checks two CRCs, so the fs CRC is taken over what is there
        # afterwards: the kernel's tail, then the old file system.
        print(f"kernel runs {len(kreg) - FSOFF} bytes into the file system area")
        last = flash[start + len(kreg):start + len(kreg) + (-len(kreg) % BLOCK)]
        kreg += bytes(last)                        # rest of the last block, as it is
    else:
        kreg += b"\xff" * (-len(kreg) % BLOCK)    # only the blocks it needs
    flash[start:start + len(kreg)] = kreg
    fscrc = zlib.crc32(bytes(flash[start + FSOFF:start + FSOFF + FSLEN]))
    hb = bytearray(flash[start + HEADOFF:start + HEADOFF + BLOCK])
    hb[:0x200] = head_fix(hb[:0x200], start, len(cont), zlib.crc32(cont), fscrc, seq)
    open(os.path.join(outdir, "kernel.bin"), "wb").write(kreg)
    open(os.path.join(outdir, "head.bin"), "wb").write(hb)
    print(f"kernel.bin: {len(kreg)} bytes for blocks {start // BLOCK}..{(start + len(kreg)) // BLOCK - 1}"
          f" (container {len(cont)} bytes)")
    print(f"head.bin:   {len(hb)} bytes for block {(start + HEADOFF) // BLOCK}, number {seq}")

    ok = True
    # 1. the flash as it would be
    flash[start:start + len(kreg)] = kreg
    flash[start + HEADOFF:start + HEADOFF + BLOCK] = hb
    print("boot checks with both parts written:")
    r = boot_checks(bytes(flash))
    ok &= r is not None and r[0] == start and r[1] == prog
    # 2. after the first stage erased the head
    f2 = bytearray(flash)
    f2[start + HEADOFF:start + HEADOFF + BLOCK] = b"\xff" * BLOCK
    print("boot checks after the head block is erased:")
    r = boot_checks(bytes(f2))
    ok &= r is not None and r[0] == SLOT[0]
    # 3. a write that stopped half way: kernel written, old head still there
    f3 = bytearray(open(backup, "rb").read())
    f3[start:start + len(kreg)] = kreg
    print("boot checks with the kernel written but the old head:")
    r = boot_checks(bytes(f3))
    ok &= r is not None and r[0] == SLOT[0]
    # 4. damaged kernel under the new head
    f4 = bytearray(flash)
    f4[start + 0x100] ^= 1
    print("boot checks with one bit of the new kernel wrong:")
    r = boot_checks(bytes(f4))
    ok &= r is not None and r[0] == SLOT[0]
    # 5. damage in the last kernel block
    f4 = bytearray(flash)
    f4[start + KOFF + len(cont) - 5] ^= 1
    print("boot checks with one bit of the new kernel wrong:")
    r = boot_checks(bytes(f4))
    ok &= r is not None and r[0] == SLOT[0]
    return ok


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "check":
        good = check(a[1])
    elif len(a) >= 5 and a[0] == "build":
        seq = int(a[a.index("--seq") + 1]) if "--seq" in a else 3
        good = build(a[1], a[2], a[3], a[4], seq)
    else:
        sys.exit(__doc__)
    print("ALL CHECKS PASSED" if good else "CHECK FAILED")
    sys.exit(0 if good else 1)
