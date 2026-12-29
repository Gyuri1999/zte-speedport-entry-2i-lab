#!/usr/bin/env python3
"""A kernel that hangs at its first instruction, under another number: to try
the return to the system before (docs/recovery.md).

    mkbroken.py NETBSD.MD NUMBER OUT.md

Then loader/stage1/build.sh OUT.md flash and tools/mkupdate.py as usual.  Do
not write it without the serial console at hand.
"""
import re, struct, sys

d = bytearray(open(sys.argv[1], "rb").read())
assert d[:6] == b"\x7fELF\x01\x02"
entry, ph = struct.unpack_from(">2I", d, 24)
for i in range(struct.unpack_from(">H", d, 44)[0]):
    t, off, va, _, size = struct.unpack_from(">5I", d, ph + 32 * i)
    if t == 1 and va <= entry < va + size:
        struct.pack_into(">2I", d, off + entry - va, 0x1000ffff, 0)     # b . ; nop
        break
else:
    sys.exit("entry point not found")
old = re.search(rb"NetBSD \S+ \(\S+\) (#\d+): ", d)[1]
new = b"#" + sys.argv[2].encode()
assert len(old) == len(new), "the number must have as many digits as " + old.decode()
open(sys.argv[3], "wb").write(d.replace(b" " + old + b": ", b" " + new + b": "))
