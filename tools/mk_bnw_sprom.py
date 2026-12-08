#!/usr/bin/env python3
"""Build the SPROM image for the NetBSD bnw(4) Wi-Fi driver.

The Speedport's BCM43217 has no SPROM of its own.  The stock firmware
gives the wl driver a base map (/etc/wlan/bcm43217_map.bin in the JFFS2
root file system, SROM rev 8, 224 big-endian words) and the kernel then
patches board-specific words into it (BpUpdateWirelessSromMap; the list
for board 963381REF1 is at 0x804a3518 in zte-vmlinux.bin).

This reads both from the dumps under references/zte-runtime and writes
the patched map as big-endian 16-bit words.

usage: python3 tools/mk_bnw_sprom.py [out-file]
       (default /Volumes/nbsd63381/wifi-ref/fw/out/b43/sprom.bin)
"""
import re, struct, sys, zlib

ROOTFS = "references/zte-runtime/zte-rootfs1.bin"
VMLINUX = "references/zte-runtime/zte-vmlinux.bin"
VMLINUX_BASE = 0x80010000
PATCH_ADDR = 0x804a3518          # {be16 word index, be16 value}..., 0 ends
NAME = b"bcm43217_map.bin"
OUT = sys.argv[1] if len(sys.argv) > 1 else \
    "/Volumes/nbsd63381/wifi-ref/fw/out/b43/sprom.bin"


def jffs2_file(img, name):
    """Return the contents of the (single-node, zlib or plain) file."""
    ino = None
    for m in re.finditer(b"\x19\x85\xe0\x01", img):
        o = m.start()
        i, = struct.unpack(">I", img[o + 20:o + 24])
        nsize = img[o + 28]
        if img[o + 40:o + 40 + nsize] == name:
            ino = i
    if ino is None:
        sys.exit("%s not found in the JFFS2 image" % name.decode())
    nodes = {}
    for m in re.finditer(b"\x19\x85\xe0\x02", img):
        o = m.start()
        i, ver = struct.unpack(">II", img[o + 12:o + 20])
        if i != ino:
            continue
        offset, csize, dsize = struct.unpack(">III", img[o + 44:o + 56])
        compr = img[o + 56]
        data = img[o + 68:o + 68 + csize]
        if compr == 6:
            data = zlib.decompress(data)
        elif compr != 0:
            sys.exit("JFFS2 compression %d not handled" % compr)
        nodes[ver] = (offset, data[:dsize])
    buf = bytearray()
    for ver in sorted(nodes):
        offset, data = nodes[ver]
        buf[offset:offset + len(data)] = data
    return bytes(buf)


base = jffs2_file(open(ROOTFS, "rb").read(), NAME)
words = list(struct.unpack(">%dH" % (len(base) // 2), base))
if words[64] != 0x5372 or words[219] & 0xff != 8:
    sys.exit("not an SROM rev 8 map")

vm = open(VMLINUX, "rb").read()
p = PATCH_ADDR - VMLINUX_BASE
while True:
    idx, val = struct.unpack(">HH", vm[p:p + 4])
    if idx == 0:
        break
    print("patch word %3d: %04x -> %04x" % (idx, words[idx], val))
    words[idx] = val
    p += 4

open(OUT, "wb").write(struct.pack(">%dH" % len(words), *words))
print("%s: %d words, SROM rev %d, boardflags 0x%04x%04x" %
      (OUT, len(words), words[219] & 0xff, words[67], words[66]))
