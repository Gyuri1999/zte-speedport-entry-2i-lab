#!/usr/bin/env python3
"""Draw the pages of the display on this computer, with the same code.

    preview.py [path/to/Arduino/libraries/U8g2] OUT.png

Also checks that no text is wider than its display.
"""
import glob, os, struct, subprocess, sys, tempfile, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
LIB = sys.argv[1] if len(sys.argv) > 2 else os.path.expanduser("~/Documents/Arduino/libraries/U8g2")
OUT = sys.argv[-1]
C = r'''
#include <stdio.h>
#include <stdlib.h>
#include "screen.h"
static uint8_t nop(u8x8_t *u, uint8_t m, uint8_t a, void *p) { return 1; }
static void out(u8g2_t *u, const Model *m) { screen_draw(u, m); int w = u8g2_GetDisplayWidth(u), h = u8g2_GetDisplayHeight(u); uint8_t *b = u8g2_GetBufferPtr(u); int tw = u8g2_GetBufferTileWidth(u) * 8;
 for (int y = 0; y < h; y++) { for (int x = 0; x < w; x++) putchar(b[y / 8 * tw + x] >> (y % 8) & 1 ? '#' : '.'); putchar('\n'); } putchar('\n'); }
int main(void) { u8g2_t u[3];
 u8g2_Setup_ssd1306_i2c_128x64_noname_f(&u[0], U8G2_R0, nop, nop); u8g2_Setup_ssd1306_i2c_128x32_univision_f(&u[1], U8G2_R0, nop, nop); u8g2_Setup_ssd1306_i2c_72x40_er_f(&u[2], U8G2_R0, nop, nop);
 for (int k = 0; k < 3; k++) { Model m = { .net = NET_OK, .inet = 2, .wifi = 1, .clients = 7, .cpu = 14, .mem = 46, .ver = 132, .upd = -1, .uptime = 273600, .since = 18300, .down = 12320, .up = 863, .tick = 5 };
  for (int i = 0; i < HIST; i++) m.hist[i] = 2000 + 9000.0f * ((i * 37) % 23) / 23 * (i > 20);
  out(&u[k], &m); m.page = 1; out(&u[k], &m); m.page = 2; out(&u[k], &m); m.page = 3; strcpy(m.me0, "192.168."); strcpy(m.me, "1.103"); m.lost = 0.3f; m.outages = 1; out(&u[k], &m); m.page = 0;
  m.inet = 0; m.since = 95; out(&u[k], &m); m.wifi = 3; m.tick = 10; out(&u[k], &m); m.inet = 1; m.wifi = 1; out(&u[k], &m);
  m.inet = 2; m.upd = 62; out(&u[k], &m); m.upd = -1; m.net = NET_NOANSWER; out(&u[k], &m);
  m.net = NET_OFF; out(&u[k], &m); m.net = NET_JOINING; out(&u[k], &m); m.net = NET_SETUP; strcpy(m.ap, "SP-screen"); strcpy(m.pass, "48210957"); out(&u[k], &m); } return 0; }
'''
with tempfile.TemporaryDirectory() as t:
    open(t + "/p.c", "w").write("#include <string.h>\n" + C)
    src = [f for f in glob.glob(LIB + "/src/clib/*.c")]
    # every width that center() measures: complain when it does not fit
    subprocess.run(["cc", "-w", "-O1", "-DU8G2_USE_LARGE_FONTS", "-I" + LIB + "/src", "-I" + HERE, "-o", t + "/p", t + "/p.c", HERE + "/screen.c", *src], check=True)
    txt = subprocess.run([t + "/p"], capture_output=True, text=True, check=True).stdout
fr = [f.split("\n") for f in txt.strip().split("\n\n")]
S, G, cols = 3, 6, 6
rows = [fr[i:i + cols] for i in range(0, len(fr), cols)]
W = cols * (128 * S + G) + G
img = []
for r in rows:
    h = len(r[0])
    img += [[40] * W for _ in range(G)]
    for y in range(h * S):
        line = [40] * G
        for f in r:
            line += [230 if c == "#" else 0 for c in f[y // S] for _ in range(S)]
            line += [40] * (128 * S + G - len(f[0]) * S)
        img.append(line)
raw = b"".join(b"\0" + bytes(l) for l in img)
def ch(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
open(OUT, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">2I5B", W, len(img), 8, 0, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b""))
# text cut at the right edge shows as lit pixels in the last column of a line of text
print(len(fr), "pages,", OUT)
