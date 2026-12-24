#!/usr/bin/env python3
"""Make the update file for the router's web interface.

    mkupdate.py NETBSD.MD SPBOOT1-FLASH.IMG LZMA1ENC OUT.spfw

NETBSD.MD is only read for its version line.  The image is made by
"loader/stage1/build.sh NETBSD.MD flash".  build/build-all.sh does all of
it (step "update").  The file holds nothing of the stock firmware; its
layout is described in spupdate.c of the NetBSD branch.  With Broadcom's
Wi-Fi firmware in the memory disk it must not be passed on.
"""
import hashlib, lzma, os, re, struct, subprocess, sys, tempfile

BOARD = b"speedport-entry-2i"
LOADADDR = 0x80010000


def pack(payload, version, date, board=BOARD):
    """header + payload"""
    h = bytearray(512)
    h[0:8] = b"SPFWUPD1"
    struct.pack_into(">2I", h, 8, 512, len(payload))
    h[16:48] = hashlib.sha256(payload).digest()
    for off, size, v in ((48, 32, board), (80, 64, version), (144, 32, date)):
        assert len(v) < size
        h[off:off + len(v)] = v
    h[480:512] = hashlib.sha256(bytes(h[:480])).digest()
    return bytes(h) + payload


def container(enc, img):
    """what CFE unpacks: load address, entry, size, LZMA stream"""
    with tempfile.TemporaryDirectory() as t:
        out = os.path.join(t, "lz")
        subprocess.run([enc, img, out], check=True)
        lz = open(out, "rb").read()
    assert lzma.decompress(lz, format=lzma.FORMAT_ALONE) == open(img, "rb").read()
    return struct.pack(">3I", LOADADDR, LOADADDR, len(lz)) + lz


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    netbsd, img, enc, out = sys.argv[1:]
    m = re.search(rb"NetBSD (\S+) \(\S+\) #(\d+): (\w{3} \w{3} +\d+ [\d:]+ \w+ \d{4})",
                  open(netbsd, "rb").read())
    if m is None:
        sys.exit("no version line in " + netbsd)
    d = open(img, "rb").read()
    # the test builds of the first stage erase other blocks
    if d[8:12] != b"SPB1" or b"flash 20" not in d[:65536]:
        sys.exit(img + " is not a flash build of the first stage")
    if os.path.getmtime(img) < os.path.getmtime(netbsd):
        sys.exit(img + " is older than " + netbsd)
    version = b"NetBSD " + m[1] + b" #" + m[2]
    data = pack(container(enc, img), version, m[3])
    open(out, "wb").write(data)
    print(f"{out}: {version.decode()}, {m[3].decode()}, {len(data)} bytes")


if __name__ == "__main__":
    main()
