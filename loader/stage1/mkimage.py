#!/usr/bin/env python3
"""spboot1.bin + flat kernel -> one image: code, payload header, LZMA data.

    mkimage.py spboot1.bin kernel.bin LOAD ENTRY out.img
"""
import lzma, struct, sys, zlib

stage, kernel, load, entry, out = sys.argv[1:6]
s = bytearray(open(stage, "rb").read())
k = open(kernel, "rb").read()
assert s[8:12] == b"SPB1", "not a spboot1 image"
assert len(s) % 16 == 0
props = {"id": lzma.FILTER_LZMA1, "preset": 9, "lc": 3, "lp": 0, "pb": 2,
         "dict_size": 1 << 24}
comp = lzma.compress(k, format=lzma.FORMAT_RAW, filters=[props])
assert lzma.decompress(comp, format=lzma.FORMAT_RAW, filters=[props]) == k
hdr = struct.pack(">8I", 0x53504250, int(load, 16), int(entry, 16),
                  len(k), zlib.crc32(k), len(comp), zlib.crc32(comp),
                  (2 * 5 + 0) * 9 + 3)
img = s + hdr + comp
img += b"\0" * (-len(img) % 4)
assert len(img) < 0x7f0000, "image too big for the work area"
img[12:16] = struct.pack(">I", len(img))
open(out, "wb").write(img)
print(f"stage {len(s)} + kernel {len(k)} -> {len(comp)} packed; image {len(img)} bytes")
