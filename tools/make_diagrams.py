#!/usr/bin/env python3
"""Write the diagrams of the documentation, images/*.svg (same look as in
h108n-netbsd).  usage: python3 tools/make_diagrams.py"""
import os
from html import escape as E

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "images")
INK, DIM, LINE, HOT = "#2b2420", "#7a6d63", "#e6dccf", "#e07a3f"
STYLE = {"plain": ("#fffdf9", LINE, INK, DIM), "ours": ("#fbe6d8", HOT, INK, DIM),
         "netbsd": ("#3f9b6b", "#2f7a53", "#ffffff", "#e9f6ee"),
         "off": ("#ece6dd", "#cfc4b6", DIM, DIM)}

class Svg:
    def __init__(s, w, h, title, desc):
        s.w, s.h = w, h
        s.o = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="-apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif" role="img" aria-labelledby="t d">
<title id="t">{E(title)}</title>
<desc id="d">{E(desc)}</desc>
<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{DIM}"/></marker></defs>
<rect width="{w}" height="{h}" rx="18" fill="#f6f1ea"/>''']
    def text(s, x, y, t, size=13, fill=DIM, bold=False, anchor="middle", mono=False):
        s.o.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" fill="{fill}"'
                   + (' font-weight="700"' if bold else "")
                   + (' font-family="ui-monospace, Menlo, monospace"' if mono else "") + f'>{E(t)}</text>')
    def box(s, x, y, w, h, head, lines=(), kind="plain"):
        """a line that starts with ` is set in the fixed font"""
        fill, edge, ink, dim = STYLE[kind]
        s.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{fill}" stroke="{edge}" stroke-width="2"/>')
        yy = y + (h - 20 * len(lines)) / 2 + 5
        s.text(x + w / 2, yy, head, 16, ink, True)
        for l in lines:
            yy += 20
            s.text(x + w / 2, yy, l.lstrip("`"), 12 if l[0] == "`" else 13, dim, mono=l[0] == "`")
    def frame(s, x, y, w, h, label):
        s.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="none" stroke="{HOT}" stroke-width="2" stroke-dasharray="7 6"/>')
        s.text(x + 20, y + 26, label, 13, HOT, True, "start")
    def line(s, d, both=False, dash=False, end=True, color=DIM):
        s.o.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.4"'
                   + (' marker-end="url(#a)"' if end else "") + (' marker-start="url(#a)"' if both else "")
                   + (' stroke-dasharray="6 5"' if dash else "") + '/>')
    def note(s, t):
        s.o.append(f'<rect x="24" y="{s.h-58}" width="{s.w-48}" height="38" rx="12" fill="#fffdf9" stroke="{LINE}" stroke-width="2"/>')
        s.text(s.w / 2, s.h - 34, t, 14, INK)
    def save(s, name):
        open(os.path.join(OUT, name), "w").write("\n".join(s.o) + "\n</svg>\n")

def boot():
    s = Svg(920, 500, "How the Speedport Entry 2i starts",
            "CFE picks one of two slots in flash. Slot 1 holds the first stage spboot1 and NetBSD; it unpacks NetBSD "
            "into RAM and starts it. Slot 0 holds the stock Linux, from which NetBSD can also be started in RAM. "
            "The word stock on the serial console goes back to slot 0.")
    s.frame(24, 20, 872, 404, "Speedport Entry 2i")
    s.box(48, 186, 180, 110, "CFE", ["boot loader", "picks a good slot", "never written"])
    s.box(300, 70, 250, 110, "Slot 1: spboot1", ["first stage", "waits 3 s for \u201cstock\u201d,", "unpacks and checks NetBSD"], "ours")
    s.box(300, 296, 250, 110, "Slot 0: stock Linux 3.4.11", ["factory firmware,", "never written:", "the way back"])
    s.box(622, 70, 250, 110, "NetBSD 11", ["`0x80010000", "kernel and root file system", "in one image, runs from RAM"], "netbsd")
    s.box(622, 296, 250, 110, "spkboot.ko", ["kernel module with NetBSD", "inside, for tests:", "nothing written to flash"], "ours")
    s.line("M138 186 V125 H294")
    s.line("M138 296 V351 H294")
    s.text(150, 114, "normal start", 12, anchor="start")
    s.text(150, 370, "if slot 1 is not valid", 12, anchor="start")
    s.line("M550 125 H616")
    s.line("M550 351 H616")
    s.text(583, 340, "insmod", 12, mono=True)
    s.line("M747 296 V186")
    s.line("M425 180 V290", dash=True)
    s.text(437, 228, "\u201cstock\u201d on the serial console", 12, anchor="start")
    s.text(437, 246, "makes slot 1 invalid, resets", 12, anchor="start")
    s.note("An image that is valid but hangs is started again every time: then only the serial console helps.")
    s.save("boot-chain.svg")

def hardware():
    s = Svg(920, 520, "Inside the Speedport Entry 2i, with the NetBSD drivers",
            "The BCM63381 with its CPU is connected to RAM, NAND flash, the four-port switch, the Wi-Fi chip over PCIe "
            "and the serial port. DSL, telephone and USB are not used by NetBSD.")
    s.frame(24, 20, 872, 414, "Board 963381REF2, drivers of NetBSD in brackets")
    s.box(330, 176, 260, 120, "Broadcom BCM63381", ["BMIPS4350, MIPS32 big-endian", "600 MHz, 1 of 2 threads used"], "netbsd")
    s.box(48, 66, 220, 80, "RAM", ["128 MB"])
    s.box(48, 196, 220, 80, "SPI NAND flash", ["128 MB, W25N01GV [bcmnand]"])
    s.box(48, 326, 220, 80, "Serial port (UART)", ["115200 8N1 [bcmuart]"], "ours")
    s.box(652, 66, 220, 80, "Ethernet switch", ["4 LAN ports [bcmeth]"])
    s.box(652, 196, 220, 80, "Wi-Fi BCM43217", ["2.4 GHz, 2 antennas [bnw]"])
    s.box(330, 340, 260, 66, "Not used by NetBSD", ["DSL, telephone, USB"], "off")
    s.line("M324 200 H299 V106 H274", True)
    s.line("M324 236 H274", True)
    s.line("M324 272 H299 V366 H274", True)
    s.line("M596 200 H621 V106 H646", True)
    s.line("M596 236 H646", True)
    s.text(621, 260, "PCIe", 12)
    s.line("M460 296 V340", dash=True, end=False)
    s.note("The DSL part has no open driver: the internet comes from a LAN port or from another Wi-Fi network.")
    s.save("hardware.svg")

def network():
    s = Svg(920, 430, "The Speedport as a repeater",
            "The one radio is a client of the home router and an access point at the same time, on the same channel. "
            "NAT and firewall stand between the home network and our own network of LAN ports and Wi-Fi.")
    s.box(24, 58, 170, 96, "Home router", ["or any other Wi-Fi", "with internet"])
    s.box(24, 220, 170, 96, "Modem or router", ["by cable"])
    s.frame(264, 20, 372, 330, "Speedport with NetBSD")
    s.box(288, 66, 150, 80, "bnw0", ["Wi-Fi client"], "ours")
    s.box(288, 228, 150, 80, "LAN port", ["used as WAN"])
    s.box(474, 134, 138, 110, "npf", ["NAT, firewall", "DNS filter", "DHCP server"], "netbsd")
    s.box(706, 30, 190, 80, "Phones, laptops", ["our own Wi-Fi (bnw1)"], "ours")
    s.box(706, 148, 190, 80, "Computers", ["LAN ports"])
    s.box(706, 266, 190, 80, "Web interface", ["`http://192.168.1.1"])
    s.line("M200 106 H282", True, True)
    s.line("M200 268 H282", True)
    s.line("M438 106 H456 V170 H468")
    s.line("M438 268 H456 V208 H468")
    s.line("M618 170 H664 V70 H700", True, True)
    s.line("M618 189 H700", True)
    s.line("M618 208 H664 V306 H700", True)
    s.text(241, 96, "Wi-Fi", 12); s.text(241, 258, "cable", 12)
    s.note("One radio does both jobs, so both Wi-Fi networks are on the same channel and share its time.")
    s.save("network.svg")

def uart():
    s = Svg(920, 400, "Connecting the serial console",
            "Three wires between a 3.3 volt USB serial adapter and the UART header: ground to ground, RX to TX, TX to RX. "
            "VCC stays unconnected. The order of the pins on the board is not drawn.")
    s.box(24, 106, 170, 130, "Computer", ["USB", "`115200 8N1", "no flow control"])
    s.box(262, 40, 210, 262, "", (), "plain")
    s.box(640, 40, 256, 262, "", (), "ours")
    s.text(367, 72, "USB\u2013TTL adapter", 16, INK, True); s.text(367, 92, "set to 3.3 V, not 5 V")
    s.text(768, 72, "Speedport UART header", 16, INK, True); s.text(768, 92, "pins by name, not by position")
    s.line("M200 171 H256", True)
    for y, l, r, c in ((130, "GND", "GND", "#4a4039"), (174, "RX", "TX", "#2f7a53"), (218, "TX", "RX", "#b4531c")):
        s.text(440, y + 5, l, 15, INK, True, "end", True); s.text(672, y + 5, r, 15, INK, True, "start", True)
        s.o.append(f'<circle cx="456" cy="{y}" r="6" fill="{c}"/><circle cx="656" cy="{y}" r="6" fill="{c}"/>')
        s.line(f"M456 {y} H656", end=False, color=c)
    s.text(706, 179, "router sends", 12, anchor="start"); s.text(706, 223, "router listens", 12, anchor="start")
    s.text(440, 267, "VCC", 15, DIM, True, "end", True); s.text(672, 267, "VCC", 15, DIM, True, "start", True)
    s.o.append(f'<circle cx="456" cy="262" r="6" fill="none" stroke="{DIM}" stroke-width="2"/><circle cx="656" cy="262" r="6" fill="none" stroke="{DIM}" stroke-width="2"/>')
    s.text(556, 267, "leave unconnected", 13, HOT, True)
    s.note("The router keeps its own power supply. Connect the wires with the router switched off.")
    s.save("uart.svg")

for f in (boot, hardware, network, uart):
    f()
