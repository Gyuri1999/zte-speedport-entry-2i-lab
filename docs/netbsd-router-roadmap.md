# NetBSD router firmware for the Speedport Entry 2i: roadmap

Goal: a NetBSD system for this board that works as an everyday router
(WAN on an Ethernet port, LAN on the switch, NAT/firewall, DHCP, DNS),
with a web dashboard to configure it and an MQTT client, built entirely
from our own sources and tools.

## Where we are (2026-12-05)

Booted from the stock Linux with `insmod spkboot.ko` (nothing in flash):

- NetBSD 11.1 kernel, serial console with RX/TX interrupts, CP0 timer at
  100 Hz, WAIT idle (CPU ~99 % idle), soft interrupts on Cause SW1.
- Root on a 4 MB memory disk: sh, vi, less, top, ps, ping, route, netstat,
  ifconfig, mount_tmpfs, etc.
- Ethernet works (`bcmeth0`, 192.168.1.1): ping both ways to the PC on
  switch port 0, ~1 ms. TX needs `APPEND_BRCM_TAG` + port map in the
  descriptor (vendor driver does the same).
- Open: `netstat -i` counters in the ramdisk stay at their first values
  (display issue, traffic flows). Load test passed: 300 pings at 50 ms and
  50 × 1400-byte pings, 0 % loss (RX ring wraps fine).
- Router userland (2026-12-05), started by `/etc/rc.router`: IP forwarding,
  npf (pass-all until there is a WAN), `spdhcpd` (own DHCP server, pool
  .100-.199, leases in `/tmp/dhcpd.leases`) and `spdnsd` (own DNS
  forwarder: `speedport.lan` and DHCP hostnames locally, rest to
  resolv.conf). Tested from the Mac: `tools/dhcp_probe.py` gets OFFER/ACK
  for .100, `dig @192.168.1.1 probe.lan` answers .100.
- WAN + NAT (2026-12-05): the switch is split by port VLANs into LAN
  (`bcmeth0`, ports 0-2) and WAN (`wan0`, port 3 = jack "LAN4 STB";
  `sysctl hw.bcmeth0.wan_port`). RX source port is in descriptor status
  bits 9:8. `dhcpcd` on wan0 got 192.168.2.143 from the home router; npf NAT
  lets the Mac on the LAN reach 1.1.1.1 through the Speedport, and
  `spdnsd` forwards to the WAN DNS (example.com resolves).
- Dashboard (2026-12-05): `spwebd` serves a Greek page at
  `http://192.168.1.1/` with a JSON API. It shows WAN, system, ports,
  traffic and DHCP clients. Settings: DHCP, WAN port, DNS blocklist
  (`spdnsd -b`, name and subdomains → 0.0.0.0), password, reboot. It is
  password-protected, and the first visit sets the password. Settings are
  in `/etc/router.conf` and applied by `rc.router dhcp|dns|web`; RAM only
  for now. Tested on the board. Jacks: LAN1 = switch port 0, LAN4 (STB) =
  port 3.
- Console helper: `tools/serial_term.py` reads `logs/serial.in`;
  `tools/sercmd.py 'cmd'` types a command and prints the answer.

BMIPS4350 lesson: thread 0 cannot raise Cause SW0 on itself (the bit reads
back 0; SW0/SW1 are the two threads' IPIs). All soft interrupts run on SW1
(`MIPS_SOFTINT_ONE_BIT`, chosen at boot in `machdep.c`).

## What the hardware allows

| Part | NetBSD | Notes |
|---|---|---|
| 4 LAN ports (integrated switch) | yes | needs our driver: ENET DMA + switch init |
| WAN over Ethernet | yes | one switch port as WAN (port VLAN), behind another modem/ONT |
| NAT, firewall | yes | `npf` |
| DHCP server, DNS cache | yes | `dhcpd`, `unbound` (in base) |
| Web dashboard | yes | our own small HTTP server/CGI |
| MQTT | yes | small client in C (publish status, accept commands) |
| USB host (EHCI/OHCI at `0x1000c300`/`0x1000c400`) | likely | NetBSD `ehci`/`ohci`; needs USB PHY power-up |
| Internal Wi-Fi (BCM43227, PCIe `14e4:a8db`) | no | soft-MAC chip, no NetBSD driver; a USB Wi-Fi stick (`run`, `urtwn`) is the way |
| VDSL line | no | Broadcom DSL PHY needs closed firmware/driver |
| Flash (SPI NAND) | later | own driver; image in slot 1, stock stays in slot 0 |

## Milestones

1. **Ethernet** — `bcmenet` driver: DMA rings, switch with all ports bridged
   to the CPU, link status. Test: `ifconfig`, `ping` the PC.
2. **Networking userland** — add `dhcpcd`/`dhcpd`, `npf`, `unbound`,
   `sshd` (or keep it serial+web only) to the image; a small `/etc/rc`.
3. **Port VLANs** — split one port as WAN (`vlan(4)` on the switch's CPU
   port or a switch port-VLAN setup), the rest as LAN bridge.
4. **Router config** — NAT + firewall (`npf.conf`), DHCP server, DNS cache,
   config stored in one file.
5. **Dashboard** — web UI on the LAN: status (ports, clients, traffic,
   uptime, memory), settings (WAN mode, LAN address/DHCP range, port
   roles, DNS filter), password-protected, Greek text. Reuses the ideas of
   the H108N panel (`h108n-netbsd/panel`).
6. **MQTT** — client that publishes status and accepts commands
   (e.g. port on/off, reboot), configurable from the dashboard.
7. **Persistent config + flash** — SPI NAND driver, config partition,
   NetBSD image in CSP format in slot 1; stock firmware kept in slot 0 as
   fallback. Programmer dump of the flash first.
8. **Optional** — USB (storage, USB Wi-Fi), SMP on TP1, LEDs/buttons
   (GPIO), DSL left to the stock firmware.

## USB devices on hand (2026-12-05)

- Wi-Fi stick `0bda:8178`, Realtek RTL8192CU: NetBSD `urtwn(4)`
  (listed at `if_urtwn.c:203`, `IEEE80211_C_HOSTAP`), AP with `hostapd`.
- USB Gigabit Ethernet `0bda:8153`, Realtek RTL8153: NetBSD `ure(4)`;
  possible WAN port, or a test network before the switch driver works.
- Open question: does the Speedport have a USB connector (or pads)?

## Wi-Fi research (2026-12-05)

- Internal chip: PCI `14e4:a8db` (= chip id 43227) on PCIe bus 2, behind
  bridge `14e4:6338`. Linux b43 lists BCM43227 (`14e4:4358`) as N-PHY r16,
  supported since 3.17, without 802.11n rates. Firmware must be cut from
  Broadcom's wl driver with b43-fwcutter (not redistributable).
- No BSD driver handles it. FreeBSD `bwn(4)` has b43's N-PHY code behind
  `BWN_GPL_PHY` (BCM4321/4322 reported working). github
  `Luca00casati/b43patch` has an untested bwn patch for BCM43227/43228.
  OpenWrt issue #5789 (BCM43227 on a BCM6328 board) never got it working.
- Path for the internal chip: (1) BCM63381 PCIe root-complex driver,
  (2) port bwn + GPL N-PHY to NetBSD or write a b43-style driver,
  (3) AP mode. This is a large job, and nothing proves it ends in a working AP.
- Easier: EHCI/OHCI exist in the SoC (stock kernel loads them,
  `pmc_usb_power_up`), so a USB stick with `urtwn(4)` + hostapd needs only
  USB PHY power-up and mainbus glue, if the board has a USB connector or
  pads.

### Findings on the board (2026-12-05)

- `bcmpcie` (NetBSD) attaches: root port `14e4:6338`, link up; device
  `14e4:a8db` on bus 2, BAR0 `0xa0000000` (64-bit), BAR0 window (config
  0x80) left at `0x18001000` by wl.
- ChipCommon reads `0x1391a8d1`: chip **BCM43217** (0xa8d1) rev 1, pkg 9,
  3 cores, AI backplane. b43 lists BCM43217 as N-PHY r17.
- The PCIe window needs no byte swap (32-bit reads give the value).
- The D11 and other cores answer with bus errors while in reset, and the
  bus error is imprecise (arrives on a later instruction), so `badaddr()`
  cannot guard them. Bring a core out of reset through its AI wrapper
  before touching it.

- EROM (2026-12-05): ChipCommon rev 39 at `0x18000000` (wrapper
  `0x18100000`), 802.11 core rev 30 at `0x18001000` (wrapper `0x18101000`),
  PCIe core rev 20 at `0x18002000`.
- `bnw` (NetBSD, `if_bnw.c`) attaches at pci1. 16-bit registers are at
  address ^ 2 (32-bit reads need no swap). PMU: ALP clock available
  (`clkctlst 0x00010000`), `min_res 0x0d`, `max_res 0x3f`. The 802.11 core
  was in reset (`resetctl 1`); after the bcma-style enable + PHY reset it
  answers: `macctl 0x80000000`, `clkctlst 0x07030000`.
- PHY version `0x9901`: analog 9, type 9 (LCNXN) rev 1, which b43 treats
  as **N-PHY rev 17**. Radio **2057 rev 14**. Both are in b43's tables
  (`r2057_rev14`), firmware set `ucode30_mimo` + `n16initvals30` +
  `n16bsinitvals30`.

- Firmware (2026-12-05): `broadcom-wl-6.30.163.46` (Internet Archive
  copy of lwfinger.com, MD5 `6fe97e93…496d`) cut with b43-fwcutter 019;
  files in `/Volumes/nbsd63381/wifi-ref/fw/out/b43`, copied into the
  ramdisk under `/libdata/firmware/bnw` (not in git). `bnw` uploads
  `ucode30_mimo.fw` after mountroot: **microcode 784.2 (2012-08-15) runs**.
- SPROM: the chip has none. Stock gives wl the base map
  `/etc/wlan/bcm43217_map.bin` (SROM rev 8, 224 BE words) and the kernel
  patches PA words 97-99 and 113-115 (`BpUpdateWirelessSromMap`, list at
  `0x804a3518`). `tools/mk_bnw_sprom.py` rebuilds the patched map from our
  dumps into `wifi-ref/fw/out/b43/sprom.bin`.
- Reference sources: `/Volumes/nbsd63381/wifi-ref/{linux,freebsd}`. Port
  plan: Linux `phy_n.c`, `tables_nphy.c`, `radio_2057.c` (~12k lines)
  nearly verbatim behind a small compat header; MAC, DMA and net80211 glue
  written new.

- b43 PHY code in NetBSD (2026-12-05): `sys/external/gpl2/b43` holds
  Linux `phy_n.c`, `tables_nphy.c`, `radio_2057.c`, `phy_common.c`,
  `ppr.c`, `cordic.c` unchanged (`b43-import.sh` copies them and cuts the
  MAC helpers, PMU PLL code and SROM r8 parser out of Linux), a compat
  layer and `b43_glue.c`; `if_bnw.c` talks to it through `bnw_phy.h`.
  Build #24 on the board: SROM parsed (board type `0x05e9`, rev `0x1255`),
  initial values written, **PHY and radio init and channel switches run
  without errors**. The base map has no MAC address (all zero) and the
  SROM revision must be set by hand from word 219 (8).
- Next: receive test from the microcode statistics (build #25), then
  DMA rings + interrupt + RX path, TX, net80211 attach, hostapd.

### Plan for the internal chip (user's choice: no USB)

1. **PCIe host**: the stock Linux brings up the PCIe link and assigns BAR0
   = `0xa0000000` (32 KiB) before `spkboot.ko` runs, so a first NetBSD PCIe
   host driver only needs config-space access and the memory window
   (`0xa0000000-0xbfffffff`). Config access is in the stock kernel's
   `bcm63xx_pciebios_read/write` (`0x8021ba70`/`0x8021b940` in kallsyms).
   Test: `pcictl pci0 list` shows `14e4:a8db`.
2. **Chip access**: map BAR0, read the backplane cores (ChipCommon,
   802.11 core rev, PHY type/rev, radio id) and the SPROM.
3. **Driver**: NetBSD 11 still has the old net80211 (no vaps), and only
   `bwi(4)` (B/G-PHY, old firmware API). Base a new driver on FreeBSD
   `bwn(4)` + GPL N-PHY (from b43), adapted to NetBSD's net80211.
   Expect 802.11g rates only (b43 has no HT on N-PHY).
4. **Firmware**: b43 ucode/initvals cut from a Broadcom wl release
   (b43-fwcutter); not in the image by default.
5. **AP**: HOSTAP mode + `hostapd` (WPA2) in the ramdisk.

## Notes

- Until there is flash support, everything boots from RAM via `spkboot.ko`;
  a power cycle returns to the stock firmware.
- Before milestone 7: take a full SPI-NAND dump with a programmer.

### Wi-Fi: receiver works (builds #26-#29, 2026-12-05)

- Microcode statistics block (brcmsmac `M_UCODE_MACSTAT`) is at SHM 0xe0, debug state at 0x40
  (2 = active, 3 = suspended); `psmdebug` (register 0x154) low 13 bits are the microcode PC.
- MACCTL bit 21 (b43 name `KEEP_BADPLCP`) is the PHY lock on core rev 30: the microcode spins at
  0xce waiting for it to clear. Never set it. Found with `tools/b43_ucode_dasm.py`.
- Core reset must set ioctl bit 0x40 (20 MHz, 80 MHz PHY clock) as Linux `b43_bcma_phy_reset()`.
- Build #29, channel 1, 1.5 s: 117 frame starts, 12 beacons of other networks with good FCS;
  MAC suspend works. NetBSD commit 822c38b90.
- Build #30 (works on the board): polled 64-bit receive DMA ring on FIFO 0; 90/37/172 frames on
  channels 1/6/11, beacons from 6/1/5 networks. PCI DMA address = physical address, high word
  0x80000000, descriptors little-endian, rx header format 598 (frame at offset 38). Commit after 822c38b90.
- Next: interrupt, TX ring + TX header, MAC address, net80211 attach (STA scan first, then HOSTAP).
- `tools/boot_netbsd.py` logs in and starts NetBSD in one command (password from the macOS
  Keychain item `speedport-telnet` or asked; never stored here).

### Wi-Fi: bnw0 network interface (builds #31-#32, 2026-12-05)

- Build #31 on the board: `bnw0` attaches to net80211 (STA + monitor), `ifconfig bnw0 up` then
  `ifconfig bnw0 list scan` lists 13 networks on channels 1-11; 26 probe requests sent, no
  transmit timeout. NetBSD commit ac2756ea8.
- Open: PCI interrupt (irq 36) never fired in #31, driver polls every tick. #32 sets PCI config
  0x94 bit 9 (bcma irq routing) - untested. Channels 12/13: no entry in the imported 2057 rev 14
  table (-ESRCH), disabled.
- Next: association test needs wpa_supplicant (not in the ramdisk) or an open network; then
  HOSTAP mode (beacon template, TIM), hostapd, rate control (AMRR), mbuf DMA instead of copies.

### Build #33: access point beacon on air (2026-12-06)

- `ifconfig bnw0 ssid NetBSD-Speedport mediaopt hostap chan 6 up` brings the
  interface to RUN in hostap mode (11b by default); first interrupt reason
  0x24000004 (TBTT).
- The Mac's Wi-Fi scan sees the network: channel 6, open, signal -35 dBm.
  This is the first proof that transmitted frames are heard on air.
- NetBSD commit a54d48e20.
- NetBSD's ifconfig has no `list sta`; the ramdisk has no wlanctl. Build #34
  prints a line from bnw_newassoc when a station associates.
- The USB serial adapter disappears when the Mac sleeps and serial_term.py
  dies ("Device not configured"); restart it in a terminal tab before
  trusting the log.
- Next: association test with a phone, address for Wi-Fi clients (own subnet
  or bridge), 11g mode, hostapd + WPA2, AMRR, wlanctl in the ramdisk.

### Builds #34-#39: first associated client (2026-12-06)

Result: a phone associates to the open 11g network on channel 6, gets
192.168.3.100 from spdhcpd on bnw0 and answers ping from the router
(9 of 10, 2-870 ms). NetBSD commit 416c79c9d ("make the access
point answer with ACK and CTS").

What was wrong, in the order found:

- Stations associated but got no address. net80211 debug
  (`sysctl -w net.link.ieee80211.vap0.debug=164364416`) showed "discard
  duplicate frame" for every data frame: the station retried because it
  got no ACK.
- Microcode statistics (SHM 0xe0, brcmsmac struct macstat) showed
  thousands of data frames matched as "for me" and a few dozen ACK/CTS
  sent, all in the first seconds after association, then none.
- Cause: the microcode's power-management queue (PMQ). Each PM change of
  a station adds an entry; the host must drain it (Linux
  handle_irq_pmq(), register 0x140) or set MACCTL bit 30
  (MCTL_DISCARD_PMQ). When it passes 62 entries the receive path skips
  the response. Fix: set bit 30 and drain on IRQ bit 0x40.
- Also fixed on the way (needed, but not the cause): basic rate maps at
  SHM 0x1e0/0x220 (b43_update_basic_rates), slot time (reg 0x684),
  pre-TBTT 250 us for AP in SHM 0x96 and reg 0x612 (was 2, the ad-hoc
  value), b43_security_init (RCMTA count, key table).

Microcode notes (784.2):

- Conditions 0x50-0x5f are bits of psm_brc (reg 0x490, spr048), set and
  cleared by the microcode itself: bit 3 beacon pending, bit 6 RA match,
  bit 8 BSSID match. 0x0d is RX FIFO overflow.
- Response setup is at L70A; it is skipped while a beacon is pending.
- `ifconfig bnw0 debug` prints the counters every 5 seconds.

Test setup notes:

- spdhcpd binds port 67 on all addresses, so only one instance runs; for
  the Wi-Fi test the LAN instance is killed and one is started on bnw0
  with 192.168.3.0/24. Do not use 192.168.2.0/24: it is the WAN subnet.
- The Mac's internet goes over its Wi-Fi; when it joins the test network
  the assistant session is offline. Use the phone as the client.

Next: bridge bnw0 with the LAN (one DHCP server, NAT), hostapd + WPA2,
rate control (unacked transmits are still frequent), multicast buffering
for power-save stations, wlanctl in the ramdisk, channels 12-13.

### Build #40: Wi-Fi bridged with the LAN, Internet over Wi-Fi (2026-12-06)

- Kernel: `pseudo-device bridge`. Ramdisk: brconfig. rc.router:
  `sh /etc/rc.router wifi on|off` (bnw0 hostap 11g + bridge0 with
  bcmeth0). `WIFI_ON=no` by default in router.conf: the network is open.
- Test: phone gets 192.168.1.100 from the LAN spdhcpd and browses the
  Internet. In about a minute: 34564 data frames received, 34567 ACK
  sent; 13976 frames sent by the host, 13161 acknowledged.
- Weak points measured: ping from the Mac (wired) to the phone 300-1370
  ms, 2 of 20 lost; the microcode made 59613 transmissions for 13976
  frames and counted 4892 response timeouts. Fixed start rate of 24 Mb/s
  with no rate control, and no buffering for stations in power save.
- Next: hostapd + WPA2 (then WIFI_ON can default to yes), AMRR rate
  control, power-save buffering (TIM is set, frames are not held),
  wlanctl, channels 12-13, Wi-Fi settings in the dashboard.

### Build #41: WPA2 with hostapd (2026-12-06)

NetBSD commit f88f98a9c.

- A minimal hostapd (WPA2-PSK, CCMP, internal crypto, driver bsd) is
  crunched into the ramdisk; the image is still 6 MB. net80211 does CCMP in
  software, the microcode key tables stay empty.
- `sh /etc/rc.router wifi on` starts hostapd when a passphrase is set:
  `WIFI_PSK` in router.conf, or the file `/tmp/wifi.psk`. With no passphrase
  the network is open. hostapd leaves the interface down after it starts, so
  rc.router brings it up again.
- First try: the handshake completed, then the phone dropped, and later it
  could not join at all. Cause: a bug in the bnw receive ring, not the
  encryption. The index register was set to the driver's read position, so
  a completely full ring looked empty; reception stopped for good and the
  PCIe interrupt stormed (38000 per second, counted as stray). The fix keeps
  the index one slot behind and doubles the rings to 64 slots. The 4-way
  handshake plus debug output was enough to fill 32 slots.
- Measured with a phone on WPA2: 10421 of 10532 sent frames acknowledged,
  ping 35-80 ms, receive overflow counter 0. The slow pings of build #40
  (300-1370 ms) were probably the same ring bug.
- Test passphrase: `sensitive/wifi-test-psk.txt` (not in Git).

Next: rate control (fixed 24 Mb/s now), power-save buffering, Wi-Fi settings
in the dashboard, channels 12-13, `WIFI_ON=yes` by default now that the
network can be protected.

### Build #42: rate control (2026-12-06)

NetBSD commit faa227ed1.

- AMRR from net80211, one state per station (`ic_node_alloc`). The transmit
  status word has the number of transmissions in bits 12-15; a frame that
  needed more than one, or got no ACK, counts as a retry. Once a second the
  rate moves up or down. `ifconfig bnw0 debug` prints each change.
- With a phone on WPA2 next to the router: 24 -> 36 -> 48 -> 36 -> 24 -> 36
  -> 48 -> 54 Mb/s in ten seconds, then steady at 54.
- Speed test on the phone: 6.57 Mb/s down, 4.52 Mb/s up. Ping 17-120 ms.
  The radio rate is not the limit any more. Not yet known what is: the
  microcode counted 530 receive FIFO overflows during the test (the driver
  empties the ring from a soft interrupt and copies every frame), CCMP is
  done in software, and the speed of the WAN line itself was not measured
  over the cable for comparison.

Next: measure the same speed test over the LAN cable to see the line limit,
then look at receive overflows and CPU time during a transfer.

Local speed test, phone <-> Mac on the LAN cable, through the bridge, WPA2
(a small HTTP server on the Mac at 192.168.1.2:8080, no Internet involved):
5.04 Mb/s down, 2.85 Mb/s up, with the radio at 48-54 Mb/s. During that
window the router spent about 73% of its time in interrupt context
(kern.cp_time: intr +5432 ticks, idle +1973). So the limit is the CPU, not
the radio and not the WAN line (the home line itself measured about 2.4 Mb/s
down from the Mac at that hour, so Internet speed tests say nothing here).

Most likely cause, not yet proven: CCMP in software. net80211 uses
sys/crypto/aes (aes_ccm), and the only AES implementation on MIPS is the
constant-time bitsliced BearSSL one (aes_ct), called one block at a time,
twice per 16 bytes. A rough estimate for a ~300 MHz MIPS gives 5-6 Mb/s,
which is what was measured. To prove it: repeat the local test on the open
network. Fix: let the chip do CCMP (b43 key upload: key table in SHM, RCMTA
address match, key index and algorithm in the TX header, "decrypted" flag in
the RX header), or a table-based AES for this kernel.

### Build #43: AES-CCM in the chip (2026-12-06)

NetBSD commit 2bd61fd5f.

- The software-CCMP guess above was right. With the keys in the chip the
  same local test gives 12.71 Mb/s down and 14.50 Mb/s up (software: 5.04
  and 2.85), and interrupt time falls to about 6% of the CPU.
- Key table as in Linux b43 with the new key index API: slots 0-3 default
  (group) keys by key ID, slots 4-53 pairwise keys, found by the chip from
  the transmitter address (RCMTA). Algorithm 3 is AES-CCM.
- Transmit: key slot in bits 20-27 and algorithm in bits 16-18 of the TX
  header MAC control word, CCMP header copied to offset 22, PLCP length
  plus 8 for the MIC. The chip does append the MIC itself (confirmed: the
  phone gets DHCP and data flows).
- Receive: MAC status bit 3 "decryption attempted", bit 4 "error". Frames
  come decrypted with CCMP header and MIC still in place; net80211 checks
  the packet number and strips them. `ifconfig bnw0 debug` shows the key
  slots as they are written and an "undecrypted" counter (0 in the test).
- The local speed test server is `tools/wifispeed.py` (run it on the Mac,
  open http://192.168.1.2:8080 on the Wi-Fi client; results print on the
  Mac).

Where it stands: WPA2 access point, bridged, rate control, hardware CCMP.
12-14 Mb/s is still below what 54 Mb/s should give (20-25). Next ideas:
see where the remaining time goes (per-frame copies, 24-54 rate swings,
retries), power-save buffering, Wi-Fi settings in the dashboard, a stored
passphrase (needs persistent config), `WIFI_ON=yes` by default.

### Build #44: where the rest of the speed goes (2026-12-06)

Debug line now also shows the transmit ring high-water mark, how often it
was full, and the interface queue length and drops.

UDP flood from the Mac to the phone (1400-byte datagrams, 37 Mb/s offered,
WPA2, hardware CCMP): the router sends 1930 frames a second at 54 Mb/s with
4% retries, about 21.6 Mb/s of payload, using about half the CPU. That is
close to what 802.11g can carry (roughly 2400 full frames a second with no
other traffic). So the driver and the chip are not holding anything back.

TCP gets 12.7 Mb/s down because the phone's TCP ACKs share the air, and the
phone sends RTS before its frames (overlapping networks on channel 6 put
ERP protection on). That is normal for 11g. More speed would need 802.11n
(aggregation, 65-144 Mb/s rates); the chip can do it, but NetBSD's net80211
has no 11n support, so that is a very large job.

### Build #45: power save delivery (2026-12-06)

NetBSD commit 2502056ba.

- Idle pings were 5-7 s or lost. With net80211 power debug
  (`sysctl -w net.link.ieee80211.vap0.debug=262144`) the save queue and the
  TIM update were seen working; the frames were flushed to the interface
  send queue when the phone woke, but nothing started output, so they
  waited for the next unrelated transmit. bnw_softintr() now calls
  bnw_start() after receive when the send queue is not empty.
- "Keep control frames" (MACCTL bit 22) is now set in AP mode so PS-Poll
  can reach net80211; ACK/RTS/CTS are dropped early in bnw_rxeof(). The test
  phone never sent a PS-Poll (it wakes with a PM=0 frame instead), so the
  PS-Poll path itself is untested.
- Result with the phone idle: 19 of 20 pings answered, 3-160 ms. Up to one
  beacon interval (100 ms) of delay is inherent to power save.
- A static ARP entry made no difference, so broadcast was not the cause.
  Broadcast and multicast are still sent at once, not after the DTIM
  beacon; a sleeping station can miss them (ARP requests, mDNS). Doing it
  properly needs the chip's multicast FIFO (TX FIFO 4) and the
  MCASTCOOKIE word, as in Linux b43.

### Build #46: broadcast and multicast after DTIM (2026-12-06)

NetBSD commit f74a132b1.

- Second transmit ring on TX FIFO 4 (registers at 0x300, cookie 0x5000 |
  slot). bnw_tx() uses it for group-addressed frames while
  `ic_ps_sta > 0` in AP mode, and writes the cookie of the last posted
  frame to SHM MCASTCOOKIE (0xa8). The microcode does the rest: it sets
  the multicast bit in the TIM (it knows the TIM position from TIMBPOS)
  and empties the FIFO after the DTIM beacon. Transmit status comes back
  on the normal status registers.
- DTIM period is 1 (net80211 default), so the wait is at most one beacon.
  The beacon template is only uploaded when it changes; that is enough
  with DTIM period 1, but a longer period would need the DTIM count
  refreshed for every beacon as Linux b43 does.
- Test with the phone idle: `arp -d` then one ping, eight times: all
  answered, 5-196 ms. Debug line: "after-DTIM 11 (waiting 0, dropped 0)".

Wi-Fi now: WPA2 AP, bridged, AMRR, hardware CCMP, power save for unicast
and group frames. Next: Wi-Fi settings in the dashboard, stored passphrase
(needs persistent config), `WIFI_ON=yes` by default, channels 12-13.

### Wi-Fi in the dashboard (2026-12-06, kernel build #46, new ramdisk)

NetBSD commit 57a5cfe37.

- Page: a Wi-Fi panel (on/off, network name, channel 1-11, WPA2
  passphrase). API: `POST /api/wifi` with on, ssid, chan, psk; an empty
  psk keeps the stored one.
- The passphrase lives in `/etc/wifi.psk` (mode 600), not in router.conf,
  and never goes back to the browser (`wifi_psk: true|false` in the
  status). The panel refuses to switch Wi-Fi on with no passphrase; an open
  network is only possible from the console.
- Network name: 1-32 of letters, digits, space, `- _ .` (router.conf is
  read by sh).
- Verified on the router: the first save from the page wrote the passphrase
  file and router.conf (with the box unticked, so WIFI_ON=no). With
  WIFI_ON=yes set from the console, `rc.router wifi on` started hostapd
  with the stored passphrase. In the browser the form sends
  `on=yes&ssid=...&chan=6&psk=` when the box is ticked.
- NOT verified: switching Wi-Fi off and on from the panel. The user
  reported that it worked, but the router shows no save after the console
  edit (router.conf time unchanged, same hostapd process), as with the
  earlier second save. Open question: why a save with the box ticked leaves
  no trace. spwebd logs no requests; a request log line would settle it.
- A phone joined with the passphrase set from the page (reported by the
  user).
- Everything is in RAM: panel password, Wi-Fi passphrase and settings are
  gone after a boot.

Note for testing: wait for a *new* NetBSD banner in the log before sending
anything with tools/sercmd.py. Twice a command went to the stock firmware's
login prompt instead, and one telnet login was then refused.

### Build #47: request log, capture tools (2026-12-06, commit 12f190e9a)

- spwebd logs one line per request to `/tmp/spwebd.log` (time, method,
  path, status; successful status polls are left out; never bodies or keys)
  and for `/api/wifi` the line `wifi: on=yes|no psk=given|none`.
- The log settled the open question from "Wi-Fi in the dashboard": two saves
  from the user's browser arrived as `on=no`. The server did what it was
  asked. Likely cause: the 5 s status poll refills the form while the page
  does not know it was edited (only `input` events counted). The page now
  also counts `change` and `click`. This fix is built and in TFTP but NOT
  yet booted or tested; switching Wi-Fi on from the panel is still unverified.
- Ramdisk grew from 6 to 8 MB (`MEMORY_DISK_ROOT_SIZE=16384`); 2.9 MB free.
  New tools: `tcpdump` (no libcrypto under SMALLPROG), `traceroute`, `nc`.
  Verified on the board: `tcpdump --version` runs.
- Asked for next by the user: MQTT publisher for Home Assistant (broker
  settings entered in the panel by the user), panel animations, more
  block lists.

### MQTT, themes, client-mode scan (2026-12-06, commit after 12f190e9a)

- `spmqtt` (new, in the ramdisk): MQTT 3.1.1, plain TCP, QoS 0, publish
  only; Home Assistant discovery (10 sensors, 2 binary sensors, one device
  named after the LAN MAC), last will on `speedport/<id>/availability`,
  state JSON every 30 s on `speedport/<id>/state`. Settings `MQTT_ON`,
  `MQTT_HOST`, `MQTT_PORT`, `MQTT_USER` in router.conf, password in
  `/etc/mqtt.pass` (RAM). Panel "Home Assistant (MQTT)", `POST /api/mqtt`,
  `rc.router mqtt`. Tested on the Mac only (fake broker: connect, wrong
  password, closed port). NOT yet tested against a real broker or HA.
- Dashboard: themes (cat / plain / professional, kept in localStorage),
  animations, and a click on a form counts as an edit (the "Ενεργό" fix).
  Checked with the mock (`.claude/launch.json` dashboard-mock); the fix is
  NOT yet confirmed by the user on the router.
- User wants the box to take Wi-Fi and give Wi-Fi. One radio and NetBSD's
  net80211 (no multiple VAPs) rule out client + AP at once. First test of
  client mode: `ifconfig bnw0 media autoselect mode 11g; ifconfig bnw0 up;
  ifconfig bnw0 list scan` found 11 networks, so scanning in STA mode works.
  Not done: association, wpa_supplicant in the ramdisk, WAN on bnw0.

### Wi-Fi client mode (2026-12-06, commit 315ccf707)

- `WIFI_MODE=client`: wpa_supplicant (small build in the ramdisk, WPA2-PSK
  only) joins the network from `/etc/wpa_up.conf` (written by the dashboard,
  name as hex), `rc.router` `uplink bnw0` moves dhcpcd and npf from wan0 to
  bnw0 (`/tmp/npf.conf`, `/tmp/dhcpcd.conf`, `/tmp/uplink`).
- Verified on the board: association, 4-way handshake (PTK=CCMP GTK=CCMP,
  keys in the chip), DHCP lease, ping 8.8.8.8 at ~19 ms. No driver change
  was needed for STA mode. Harmless noise in the log: `SIOCS80211 op=20`
  EINVAL and one failed scan before the first association.
- The joined network used 192.168.1.0/24, the same as the LAN: its
  connected route replaced the LAN's and the panel was unreachable.
  Changing the mask by hand does not hold (dhcpcd restores it). What works:
  two /25 routes on the LAN side (`route add -net 192.168.1.0/25 -iface
  192.168.1.1`, same for .128/25); only the upstream gateway is reachable on
  the Wi-Fi side. dhcpcd-hook now does this (and reports `clash=fatal` when
  the gateway has the router's own address). The hook version is built but
  NOT yet run on the board; NAT for a LAN client in client mode is NOT
  tested either.
- Client + access point at once is not possible (one radio, no VAPs).
- Three saves from the user's browser arrived with on=no even after the
  click fix, so the tick is most likely simply not set; the page now asks
  whether to switch Wi-Fi on when a passphrase is saved with it unticked.

### First MQTT test against a real broker (2026-12-06)

- LAN client in Wi-Fi client mode: lease from spdhcpd, 68 npf states out of
  bnw0, so NAT over the Wi-Fi uplink works (routes still added by hand).
- spmqtt on the board reached the user's broker (public address, port 1883,
  no TLS port) and got CONNACK 5: the broker did not accept the user or
  password. Protocol path works up to the refusal; nothing published yet.
  MQTT switched off again so it does not resend the password every 15 s.
- The MQTT form was also saved with "Ενεργό" unticked; the page now asks.
- Found while stopping spmqtt: the root ran out of inodes (makefs `-f 15`),
  "create/symlink failed, no inodes free"; `sed -i` and spwebd saves
  (write + rename) fail then. Image now built with `-f 400` (not yet booted).

### Build #48: port groups for a second router (2026-12-06)

- `hw.bcmeth0.pass_ports` (bit mask): those LAN ports get a PVLAN of their
  own without the IMP port, so a second router on one serves the others in
  hardware. Panel form "Θύρες για άλλο router", `POST /api/passports`,
  `PASS_PORTS` in router.conf. Verified on the board: sysctl exists and
  refuses 1 port, the WAN port, out-of-range masks. NOT verified: an actual
  group with a second router and a client.
- Still untested on the board: Wi-Fi client mode with the dhcpcd-hook
  routes (incl. gateway host route, commit 5a247310d), MQTT publish (broker
  refused the credentials), the "Να ανοίξει τώρα;" prompts.
- Per-port choice between two uplinks through the Speedport itself (e.g.
  Wi-Fi vs WAN cable) would need one interface per port and source-based
  routing, which NetBSD and npf lack; not started.
- pass_ports test from the console (2026-12-06, build #48): with masks 3, 5,
  6 in turn the Mac (port 2) answered ping only with mask 5 (its port not in
  the group) and again after mask 0. So a grouped port is cut off from the
  CPU and the change is reversible. NOT verified: that two grouped ports
  pass traffic between themselves (needs a second router and a client).

## Two Internet connections per LAN port (build #49, NetBSD commit 2945a5a1b, 2026-12-06)

- `hw.bcmeth0.lan1_ports` (mask) moves LAN ports to a second interface `lan1` (192.168.3.1/24, own spdhcpd instance, `LAN1_PORTS`/`LAN1_IP`/`LAN1_RANGE` in router.conf). The WAN port and pass-through ports are refused.
- NetBSD has one routing table and npf has no route-to, so the kernel hook `ifgw` (`hw.ifgw.in/out/gateway/packets/drops`) sends everything arriving on lan1 out of the Wi-Fi client interface, after NAT. dhcpcd-hook sets it when the second uplink gets a lease.
- `rc.router`: with `WIFI_MODE=client` and `LAN1_PORTS != 0` the Wi-Fi is the second uplink (`uplink bnw0 second`, generated `/tmp/npf.conf`, second dhcpcd with `nogateway`); otherwise it is the only uplink as before.
- Tested: device on port 1 got 192.168.3.100 and reached the Internet through the Wi-Fi uplink (all its NAT states on bnw0, none on wan0), while the router and the other ports used wan0. The uplink network had the same subnet as the LAN (clash=yes): the two /25 routes worked; the gateway host route had to be `route add -host $r -iface $new_ip_address` (the `-link -iface $interface` form landed on bcmeth0).
- Dashboard: the "Ενεργό" checkbox arrived unticked five times, so Wi-Fi and MQTT now have "Αποθήκευση και άνοιγμα" and "Κλείσιμο" buttons. Not yet seen by the user: the lan1 form's "Αλλαγή" never reached the router in the first test (no POST /api/lan1 in the log).
- The ramdisk grep has no `\|`; use `grep -E`. No awk or cut on the board.
- Next: technician tools panel (ping, traceroute, port check, DNS query, pcap capture download, Wi-Fi scan, device table, rogue DHCP detection, adblock lists, speed test).

## Technician tools panel (NetBSD commit after 2945a5a1b, 2026-12-06)

- spwebd: `POST /api/tool` (tool = ping, trace, port, dns, scan, arp, routes, ifs, conns, sniff, capture, stop), `GET /api/tool` (running, tool, secs, pcap size, output tail), `GET /api/capture.pcap`. One job at a time, supervisor child with a time limit, always execv.
- tcpdump needs `/var/chroot/tcpdump` (rc.router creates it); the capture never includes the dashboard's own port 80 traffic; pcap is `/tmp/capture.pcap` (tmpfs), 5000 packets at most.
- Verified from the console on the board: each command line, a valid pcap file. Verified in the mock page: buttons, polling, download button. Not yet: the API from a real browser on the router.
- A static test binary can replace spwebd without a reboot: build with `mipseb--netbsd-gcc --sysroot=/Volumes/nbsd63381/obj/destdir.evbmips -static`, send with nc, run from /tmp.
- Ideas still open: rogue DHCP server detection, speed test, ready-made adblock lists, LLDP/CDP neighbour view, VLAN tag sniffing, cable/link report per port, wake-on-LAN, saved capture profiles.

## Live traffic panel (2026-12-06)

- Dashboard "Ζωντανή κίνηση": SVG map (uplinks, router, LAN, LAN 2, Wi-Fi) with animated flow per direction, 3 minute graph of the main uplink, CPU/memory/devices gauges; status poll every 2 s. Page only, no server change. Tested in the mock; on the router only that the page is served.
- The technician tools API was exercised on the router through a temporary second spwebd instance with its own key (all tools, pcap download, bad input refused).

## Builds #50 and #51: per-device traffic, network list, more tools (2026-12-06, committed after the #51 test)

- Kernel: per-device byte counters in ifgw.c (`hw.ifgw.acct`, 64 entries, bcmeth0 and lan1), shown in the dashboard as "Κίνηση ανά συσκευή".
- rc.router `scan` (brings the radio up for 6 s when the Wi-Fi is off; prints AP-MODE when hostapd runs); the Wi-Fi client form has "Αναζήτηση δικτύων" with a pick list.
- spwebd tools: sweep (UDP to every address, then ARP table), dhcpd (DHCPDISCOVER from a made-up client, lists every server that offers), wol, lldp (tcpdump -v, LLDP or CDP, up to 65 s), vlan. Page: "Αυτόματος έλεγχος" runs gateway ping, DNS, Internet ping, port 443, DHCP servers, device sweep and LLDP, and offers a text report.
- To check on the board: dhcpd's bind to port 68 next to dhcpcd, whether spdhcpd answers a broadcast-flag discover, tcpdump's LLDP/CDP printers in the SMALLPROG build, scan with the radio off.
- User's wish list still open (asked 2026-12-06 "put them all in"): tap mode (switch mirror), adblock lists, per-device limit/block, port forwarding, static DHCP leases, guest network, HA alerts, WAN/Wi-Fi failover, history graphs, LEDs, WireGuard, speed test, mDNS discovery, persistent config in flash (confirm before any flash write).

- Result on the board (#51): sweep finds the LAN devices and two on the WAN side; DHCP detection finds the home router on wan0; on bcmeth0 our own spdhcpd does not hear the router's own discover, so the tool checks the pid file and reports "only this router"; the scan with the radio off lists the networks; hw.ifgw.acct shows only real devices (new entries only on PFIL_IN, otherwise the sweep fills the table). LLDP/VLAN: nothing to see on this network, only that tcpdump starts.
- Test trick: a second `spwebd -f -a 127.0.0.1 -k /tmp/tk` with a throwaway key, driven with printf | nc from a script sent over nc; no panel password needed.

## Port mirroring / tap (builds #52 and #53, 2026-12-06)

- Robo mirror registers work on this switch: page 0x02, 0x10 capture control (0x8000 enable | port, 8 = CPU), 0x12 ingress mask, 0x1c egress mask. `hw.bcmeth0.mirror_ports`, `hw.bcmeth0.mirror_to` (-1 off, 0-3, 8).
- Pass-through ports are mirrored on ingress only (both ports of the pair = every frame once); other ports in both directions. At the CPU the copies of pass-through ports go to `mon0` (bpf only); copies of LAN ports arrive on bcmeth0.
- Lesson: ether_input() checks the destination MAC only when the interface is promiscuous. With mirror copies arriving the router forwarded them again (and sent redirects). bcmeth now marks every frame for a foreign unicast MAC with M_PROMISC.
- tcpdump to a file needs `-l` or `-U`, or a kill loses the buffered lines (this made the first mirror test look like a failure).
- Dashboard: card "Tap · αντίγραφο κίνησης", `POST /api/mirror` (mask, to), MIRROR_PORTS/MIRROR_TO in router.conf, capture network "Tap" = mon0.
- Not tested: a real line through a pass-through pair (port 3 has no device).

## Adblock lists and per-device Internet block (2026-12-06, commit 14e462089, kernel still #53)

- spdnsd `-B /tmp/adblock.list` (one buffer, sorted, bsearch on the name and each parent; reloaded when the file changes) and `-s /tmp/spdnsd.stats` (queries, blocked, list, own). 60,001 names: 2.9 MB RSS, answers in 1-2 ms.
- The browser fetches the list (raw.githubusercontent.com is allowed in connect-src; StevenBlack hosts, HaGeZi light, StevenBlack gambling-porn), parses it and sends it as `POST /api/adlist` part=start / more (names joined with "!", at most 52,000 characters) / end (name) / clear. spwebd forks per request, so nothing can be kept in a static between the parts: the count is taken from the file at the end.
- `POST /api/devblock` ip, on=yes|no: npf table `blocked` (file /etc/npf.blocked, RAM). Tested with ICMP frames injected from the Mac through /dev/bpf (the Mac has no route out of en8): 5/5 answers before, 0/5 blocked, 5/5 after; ping, DNS and the panel on 192.168.1.1 keep working for a blocked device.
- Page tested against the mock with a real GitHub download (80,608 names, 35 requests). Not yet tested: the list download from the user's browser against the real router.
- User asked for a VPN next (2026-12-06): WireGuard (wg(4)), with NordVPN (NordLynx) as one possible provider; keys and tokens are typed by the user in the panel, never by me.
- Dashboard split into tabs (Επισκόπηση, Συσκευές, Wi-Fi, Internet και θύρες, Φίλτρο, Εργαλεία, Ρυθμίσεις), assigned in the page script by panel title; checked against the mock only. User also asked (2026-12-06) for more of the usual router settings.

## Router settings: port forwarding, fixed addresses, DNS servers, host name (2026-12-06, commit after f34cb58b1, tested on the board)

- rc.router `mknpf` now always writes /tmp/npf.conf from /etc/npf.conf (uplink name, port forwards from /etc/fwd.conf at the @maps@ and @pass@ markers, NAT of the second connection) and reloads; `rc.router npf`, `rc.router name`.
- spdhcpd `-s /etc/dhcp.static` ("mac address" lines); spdnsd gets `-u` for each server in DNS_UP.
- spwebd: /api/forward, /api/static, /api/dnsup, /api/hostname; status `forwards`, `statics`. Page cards checked against the mock.
- Tested on the board through the 127.0.0.1 spwebd: bad input refused; a forward WAN:2222 -> 192.168.1.2:2224 seen leaving bcmeth0 (the Mac is on both sides, so no full connection); DHCP offers through /dev/bpf from made-up MACs: fixed 192.168.1.60, fixed outside the pool 192.168.1.250, unknown MAC from the pool; DNS_UP gives `-u` to spdnsd; host name answers as name.lan; mknpf validates for WAN, Wi-Fi uplink and second connection.
- Not tested: these cards from the user's browser; a forward used by a real outside client.
- Still open from the settings list: guest network, per-device speed limit, time zone/NTP; then VPN (WireGuard).

## Loader limit found with build #54 (2026-12-07)

- #54 (wg + libsodium in the kernel, flat image 12,563,472 bytes) froze in spkboot twice with `copying kernel: CX` (copy to 0x80010000 did not verify), also after a clean power cycle. Every image up to 12,373,820 bytes had booted. Not proven, but it looks like something of the stock firmware (DMA?) still writes into memory just above the old end of the image after Linux is stopped.
- Fix for now: memory disk 7.5 MB instead of 8 (MEMORY_DISK_ROOT_SIZE=15360, IMAGESIZE=7680k), flat image 12,039,184 bytes (#55); build_kboot.sh refuses images over 12,400,000 bytes.
- A frozen loader needs the power plug pulled; nothing is written to flash.

## WireGuard VPN (build #55, 2026-12-07, committed)

- Kernel `pseudo-device wg`; `wgconfig` in the ramdisk (no wg-keygen: it needs libssh; the keys come from the provider's .conf). `rc.router vpn` / `vpnroute`; VPN_* in router.conf, private key in /etc/vpn.key (0600, RAM). spwebd resolves the server name, wgconfig only takes addresses.
- Routes: `route add -net 0.0.0.0/1 -link wg0 -iface` and 128.0.0.0/1 work on wg; host route to the server through the uplink gateway (redone from dhcpcd-hook).
- npf `normalize: "max-mss"` cannot be used: the crunched npfctl wants the extension as a shared library (dlopen: Service unavailable). No MSS clamp.
- Tested on the board with made-up keys and the Mac's Wi-Fi address as server: wg0 up, 148-byte handshake initiations arrive at the server address, LAN traffic injected through /dev/bpf gets no answer while the tunnel has no handshake (nothing leaks out of the WAN), `on=no` removes interface, routes, NAT and the DNS override and the LAN is back (5/5).
- Not tested: a real WireGuard server (needs the user's own .conf), throughput, large TCP transfers without the MSS clamp, IPv6 (not routed into the tunnel at all).

## Speed limit per device, isolation from the uplink network (build #56, 2026-12-07, committed)

- `hw.ifgw.limit` = "address down up" in kbit/s (0 0 removes, "clear"), 32 entries, token bucket per direction in the ifgw pfil hooks, burst a quarter second (at least 6000 bytes); traffic with the router's own addresses is exempt. `hw.ifgw.limit_drops`. /etc/limits.conf + `rc.router limits`, `POST /api/limit` (64 kbit/s minimum).
- Measured with 100 x 1000-byte ICMP echoes in 2 s injected through /dev/bpf to the home gateway: 100/100 without limit, 25/100 with 64 kbit/s up, 25/100 with 64 kbit/s down, 100/100 at 1 Mbit/s.
- ISOLATE=yes (`POST /api/isolate`): `block in final to <uplink net>` in the lan group; tested 0/5 to the home gateway and 5/5 to the Internet, back to 5/5 when off. Does not cover lan1.
- The user wants the box as a portable router behind whatever main router a house has (said 2026-12-07); no DSL needed. Wi-Fi is 2.4 GHz only. Before flashing: persistent settings, update from the panel, NTP, watchdog, flash backup and a tested way back; ask before any flash write. Also asked for: device list with IoT/normal classification, more themes; guest network (cable ports or the whole Wi-Fi, one radio) awaits the user's answer.

## Devices card: vendor, IoT or normal (2026-12-07, committed; running on #56 with the new spwebd swapped in live)

- Status: `arp` (arp -an, cached 8 s in /tmp/arp.cache, WAN side left out), `devtags` (/etc/devices.conf "mac kind name"), `idle` in acct. `POST /api/devtag` mac, kind iot|normal|auto, name (up to 40 bytes, UTF-8 allowed).
- Page: "Συσκευές στο δίκτυο" with counts and a tile per device. Vendor from a small OUI table in the page (about 20 vendors, written from memory: a wrong prefix is possible), locally administered MAC = phone or computer, host name patterns; the user's choice wins.
- Tested: API on the board (bad input, UTF-8 name, removal), page against the mock. Not tested: the card in the user's browser with real devices.

## Settings backup and flash reading (2026-12-07)

- **Settings as one file** (NetBSD commit `1910318f1`): `spwebd -S` packs the settings files of `/etc`
  into one text file with a CRC (`SPCFG 1`, `F name mode`, lines after one space, `E crc32`); `spwebd -L`
  puts them back. Dashboard: Ρυθμίσεις → Αντίγραφο ρυθμίσεων (`GET /api/backup`, `POST /api/restore`
  with the file as raw body); the restore keeps the panel password and runs `rc.router apply`. Tested on
  the board (save, change, restore, damaged file refused). This is the form the settings will have in
  flash. The adblock list is not in it.
- **bcmnand, read only** (commit `5c4f86de2`): the W25N01GV is on HS-SPI (`0x10001000`) chip select 0.
  The stock kernel drives every SPI device through **profile 1** (command `ss<<12 | 0x101`, header
  `0x6000|len` for a read with prepend bytes, mode `prepend<<24 | 0xff`); with profile 0 as CFE left it
  the chip answers `ff`. Chip select 1 is another device the stock firmware polls (1-byte reads, 6.25 MHz;
  probably the SLIC): leave it alone. The stock HS-SPI driver is at `0x8022f940`–`0x80230e80` in
  `zte-vmlinux.bin` (load base `0x80010000`).
- Chip registers as found: protection `0x00` (no block protected), configuration `0x18` (ECC on, buffer
  mode), status `0x00`. Page 2048 + 64 spare; the spare is 4 × (8 bytes free + 8 bytes ECC).
- `/dev/nand0` (data) and `/dev/nand0o` (with spare), about 400 kB/s. Verified against the stock copies:
  boot partition and slot 0 kernel region identical byte for byte.
- The driver has no write, erase or register-write command. Next: full backup of the flash (ask where
  to keep it: it holds the stock configuration partitions), then, only after the user says yes, the
  write side (settings partition; NetBSD image in slot 1).
- **Full flash backup taken 2026-12-07** through `/dev/nand0o` and again through `/dev/nand0`: the two
  reads agree page for page, no page was uncorrectable. Files (local only, mode 600):
  `sensitive/flash-full-20261207.bin` (134217728 bytes, data),
  `sensitive/flash-full-oob-20261207.bin` (138412032 bytes, 2112 per page), checksums in
  `sensitive/flash-full-20261207.sha256`. They hold the stock configuration partitions: never copy them
  elsewhere or print their contents.
- Flash layout as found: no block carries a bad-block marker. Completely erased: the 35 blocks between
  `env` and `rootfs1` (`0xaa0000`–`0xf00000`) and all 568 blocks after `rootfs2` (`0x3900000`–`0x8000000`,
  71 MiB) that no stock partition covers. Candidate home for the NetBSD settings without touching any
  stock partition: blocks in `0x3900000`–`0x8000000`. Not yet checked: whether CFE or the stock
  firmware ever uses that area (bad-block table, image upgrade).

## Settings in flash (2026-12-07, NetBSD commit after `5c4f86de2`: "settings kept in flash")

- The user said yes to flash writes inside the unused tail only. bcmnand programs and erases **only blocks
  896–959** (`0x7000000`–`0x7800000`); everything else returns EPERM. The stock partitions and CFE must
  stay out of reach: widening the window, or writing a NetBSD image to a slot, needs a new explicit yes.
- Program: write enable (06h) before the loads, 02h/84h loads of 256 bytes, 10h, status P-FAIL; erase D8h,
  E-FAIL; only onto pages that read erased; read back and compared. The chip writes the same ECC bytes
  the stock firmware got for the same data. `hw.bcmnand.erase=N`, writes of whole pages to `/dev/nand0`.
- Settings: blocks 896 and 897, each `SPFLASH n\n` + the packed settings file (at most 64 KiB). `spwebd -W`
  saves (newer copy over the older block, nothing written when nothing changed), `spwebd -R` loads the
  newer good copy; spwebd saves by itself after each POST that can change settings; `rc.router` loads at
  boot. `/tmp/flash.state` and the status field `flash` say `saved` or `error`.
- Tested: refusals outside the window, block 959 erase/program/read/erase, saves 1→2→3 alternating, load.
  A full read afterwards differs from the backup only in blocks 896/897 and in two appended pages of block
  66 (stock `log` partition, which the stock firmware writes when it boots).
- Not done yet: way to forget the saved settings from the panel (factory reset); bad-block handling for the
  two settings blocks; boot of NetBSD itself from flash (CFE, CSP image in slot 1): separate question.
- Power test 2026-12-07: the user set a panel password in the dashboard (saved by itself as copy 4),
  pulled the power plug, booted the stock firmware and then NetBSD again: `rc.router: settings from
  flash`, the panel asks for the password (401 without key) instead of the setup page.

## CFE boot study (2026-12-07, read only)

Static analysis of `references/zte-runtime/zte-cfe-mtd0.bin` (CFE-RAM: address = file offset + `0x805e0ff0`) and of the flash backup. Nothing was written.

**Version head** (512 bytes at a block start; slot 0 `0x2020000`, slot 1 `0x3520000`):

| Offset | Meaning |
|---|---|
| `0x10` | version string |
| `0x34` / `0x38` / `0x3c` | kernel length, kernel offset in slot (`0x20`), CRC-32 of that range |
| `0x40` / `0x44` / `0x48` | fs length (`0xf80000`), fs offset (`0x1a0000`), CRC-32 of that range |
| `0xb8` | "NOK" flag, non-zero = head rejected |
| `0xc4` | magic `33333333 66666666 99999999 cccccccc` |
| `0xf0` | version length, slot start to head (`0x1120000`) |
| `0x1e8` / `0x1ec` / `0x1f0` | slot 0 start, slot 1 start, this slot's start |
| `0x1f4` | sequence number (both slots hold 2 today) |
| `0x1fc` | CRC-32 (zlib) of head bytes `0..0x1fb` |

All three CRCs were recomputed from the backup for both slots and match.

**Choice of slot** (`0x80620900`): CFE reads the first 512 bytes of every block, keeps heads with good magic, CRC and NOK = 0, and needs the kernel magic `33333333 cccccccc 88888888 dddddddd` at the slot's first block. Of two good versions the larger sequence number wins; equal numbers give slot 0.

**Boot** (`0x80620168`): reads the whole version into RAM, checks the fs CRC, then the kernel CRC. Kernel container at slot + `0x20`: load address, entry, compressed length, then a plain lzma-alone stream. The load address must be `0x80010000`. CFE stores NAND_RFS_OFS at load − 4 and a boot parameter block at load − 3072. If the current version fails a check, CFE prints "Info:try the other version!" and boots the other one; if both fail it goes to boot mode. No signature is checked at boot (the upgrade keys are for web uploads only). The "set ver head NOK" strings have no reference in the code, so CFE does not appear to write to the flash while booting.

**Hand-over to the kernel** (`0x8060120c`): interrupts off, `a0` = CFE handle, `a1` = 0, `a2` = CFE entry point, `a3` = `0x43464531` ("CFE1"), jump to the entry word. `mach_init` ignores its arguments, so this is fine.

**Limits and unknowns**

- CFE runs at about `0x80601000`, so whatever it decompresses to `0x80010000` must stay under about 5.9 MB. The NetBSD image is 12 MB flat (3.04 MB with lzma): it needs a small first stage that CFE starts and that unpacks NetBSD itself.
- NetBSD has only ever started from the running stock Linux. Under CFE the switch, PCIe/Wi-Fi power, clocks and the second thread may be in another state. This cannot be tested without a flash write.
- A fallback by CFE happens only on a CRC or format error. An image that passes the checks and then hangs is booted again every time.
- CFE boot mode (upload page) needs GPIO 37/38/40 low at power-on; which buttons those are is not known, so it is not a way back yet.
- Not studied: what the stock firmware does at boot when slot 1 holds something foreign (it may copy itself over it; harmless for us), and whether CFE honours other kernel/fs offsets than the stock ones.

**Installation plan (nothing done yet; each write outside blocks 896–959 needs the user's yes)**

1. First stage `spboot1`: under 100 kB, linked at `0x80010000`, prints on the UART, waits a few seconds for a key, unpacks the payload and jumps. It also carries the tested HS-SPI erase code: on request it erases the slot 1 head block (block 425) and stops, so the next power-on boots stock from slot 0.
2. Image layout identical to stock: kernel magic and container (first stage) at the slot start, payload (NetBSD lzma) in the fs area at + `0x1a0000` with length `0xf80000` padded with `0xff`, head at + `0x1120000` with sequence number 3.
3. Test image A (self-reverting): the first stage only prints, erases its own head and stops. It proves that CFE accepts our format and that HS-SPI works in the state CFE leaves; the router is back on stock at the next power-on.
4. Test image B: first stage plus NetBSD, with a key on the serial console that erases the head (return to stock).
5. Only then: update from the panel, which rewrites slot 1 from NetBSD itself.

Slot 0 (stock) and CFE are never touched. Last resort if a first stage hangs before its key check: an external SPI NAND programmer with `sensitive/flash-full-20261207.bin`.

## First stage `spboot1` (2026-12-07)

Source in `loader/stage1/` (`start.S`, `main.c`, `lzma.c`, `link.ld`, `mkimage.py`, `build.sh`). Build: `TOOLS=/Volumes/nbsd63381/tools/bin sh loader/stage1/build.sh $B/netbsd.md [test|flash]`.

- Starts at any address (CFE and spkboot use `0x80010000`), copies itself and the packed kernel to `0x81000000`, flushes the caches, checks the CRC-32 of the packed kernel, unpacks it (own LZMA decoder, 12 MB in about a second) to its load address, checks the CRC-32 of the result and jumps.
- Typing `stock` on the serial console during the wait erases one flash block: 959 in the test build (and the kernel starts anyway), 425 (slot 1 head) in the flash build, followed by a SoC reset. It first checks the chip ID, sets up HS-SPI profile 1 itself (clk `0x8020`, signal `0xe004`, the values the stock Linux leaves) and clears the chip's write protection if set.
- Tested on the Mac: decoder output identical for the NetBSD image and the stock kernel, errors on cut or altered input. Tested in QEMU (malta, big endian, `-DQEMU_TEST`): relocation, word detection, unpack, CRC, jump.
- Tested on the router from RAM (through spkboot, `loader/obj/spkboot-stage1.ko`): ID `efaa21`, protection set to `7c` on purpose and cleared again, block 959 (filled with zeros beforehand) erased and read back blank by the first stage and again from NetBSD, then NetBSD #62 booted normally with its settings.
- Not tested, and not testable without a flash write: the start from CFE itself (state of the HS-SPI controller, caches and devices as CFE leaves them), and the reset after the erase in the flash build.
- Still to do before test image A: a tool that builds the slot image (kernel magic, container with load/entry/length around an lzma-alone stream of the first stage, fs area, version head with the three CRCs and sequence number 3), checked by rebuilding the stock head bit for bit from the backup; and how to write blocks 288–425 (bcmnand allows 896–959 only).

## Slot image tool and test image A (2026-12-07, files only)

- Stock slot layout confirmed from the backup: kernel magic at + 0, container at + `0x20` (load, entry, packed length, lzma-alone with properties `6d`, 4 MiB dictionary, real size, no end mark), zeros up to + `0x1a0000`, JFFS2 file system filling all `0xf80000` bytes, head block at + `0x1120000`. The head is mostly fixed text; the rest of its block is the same in both slots. The first page of every stock block carries a JFFS2 clean marker in its spare bytes (CFE does not need it as far as read).
- `loader/stage1/lzma1enc.c` (host tool, liblzma): packs exactly like the stock kernel; its header bytes are identical to the stock ones.
- `loader/stage1/mkslot.py check BACKUP`: rebuilds both stock heads from the slots' contents, bit for bit, and runs a model of CFE's boot checks. `mkslot.py build BACKUP lzma1enc FLAT OUTDIR`: slot 1 with FLAT as kernel, stock file system untouched, stock head as template with new kernel length/CRC and number 3.
- Because the file system stays, an image whose kernel fits in the first `0x1a0000` bytes needs only the kernel blocks and the head block. Test image A (`sensitive/slot1-image-a/`, built from `spboot1-revert.img`, 6400 bytes) is two blocks: 288 (kernel) and 425 (head). Going back to pure stock is writing those two blocks back from the backup.
- Model results: with both blocks written slot 1 starts our program; with the head erased, with only the kernel written, or with one wrong bit in the kernel, slot 0 (stock) starts. Write order must be kernel first, head last.
- `spboot1` now tries HS-SPI profile 1 (set up as stock Linux) and then profile 0 as left by CFE, with the chip ID as the test; the erase is tried three times. Build modes `revert` (block 425, image A) and `reverttest` (block 959, started from RAM, `loader/obj/spkboot-reverttest.ko`) erase and reset at once, without a kernel.
- The NetBSD image (first stage + 3.04 MB) does not fit in `0x1a0000`; image B needs the packed kernel in the fs area (new fs CRC, all 137 blocks written) or proof that CFE accepts another fs offset. Open.
- Nothing has been written to slot 1. bcmnand still allows blocks 896–959 only.
- `reverttest` run from RAM on the router (2026-12-07): chip ID through profile 1, protection set to `7c` and cleared, block 959 erased and read back blank, SoC reset through `SOFTRST`, then boot ROM, CFE and the stock firmware started by themselves. HS-SPI as the stock Linux leaves it: global `000f0000`, profile 0 clk `00008100` signal `0001d004` mode `040022ff`, profile 1 clk `00008020` signal `0000e004`. What CFE leaves is still unknown.

## Test image A booted by CFE from flash (2026-12-07)

First write outside the tail window, with the user's yes for blocks 288 and 425 only. bcmnand got `hw.bcmnand.slot1` (0 at boot; 1 allows exactly those two blocks).

- Written from NetBSD #63: block 288 (two pages, kernel magic + container with `spboot1-revert`), then block 425 (head, number 3). Both read back identical to the files; the model of the boot checks on the read-back data chose slot 1.
- `reboot`: CFE found both heads, printed `start_block:288`, `pL->dwFsStartPhyAddr:25a0000`, `Decompression OK!`, `Entry at 0x80010000`, and our program ran. So: the head format, the three CRCs, the number at `0x1f4`, the container and the lzma stream are all right, and CFE needs no signature and no OOB clean marker.
- **HS-SPI as CFE leaves it:** global `000d0000`, profile 0 and profile 1 both clk `00008100` signal `0001d004`. With profile 1 set to the stock Linux values but CFE's global the chip ID read `ffffff`; with global `000f0000` as well it read `efaa21`. A first stage (and NetBSD's bcmnand when started by CFE) must write global, clk and signal itself. Protection register was `00` after CFE.
- The program erased block 425, read it back blank and reset; CFE then found one head and started the stock firmware from slot 0 (`version_sum: 1`, `dwBackVersionIndex: -1`).
- State of the flash now: block 288 holds our small kernel, block 425 is erased, everything else as in the backup (plus settings blocks 896/897 and the stock log). To return slot 1 to stock: write blocks 288 and 425 from `sensitive/flash-full-20261207.bin` (the OOB clean marker of their first pages will be missing).
- Also learnt: `tools/bench_tftpd.py` can hang (two boots failed with tftp timeouts); kill and restart it, then test with `tftp 192.168.1.2 6969`.

## Image B prepared (2026-12-07, files only)

- Layout chosen: the whole first stage with the packed NetBSD kernel behind it (`spboot1-flash.img`, 3.05 MB) is the CSP "kernel". It is longer than the stock kernel area and runs 1.38 MB into the file system area; the head carries its real length and the fs CRC is taken over what is then in the fs area (kernel tail + untouched stock file system). CFE unpacks 3.05 MB to `0x80010000`, well under its own address. Whether CFE accepts a kernel this long is not proven; if it does not, the checks fail and stock starts.
- `mkslot.py build` handles this; files in `sensitive/slot1-image-b/`: `kernel.bin` for blocks 288–311 (24 blocks), `head.bin` for block 425. Model checks pass (including a wrong bit in the kernel tail, which shows as an fs CRC error).
- bcmnand (NetBSD #64): `hw.bcmnand.slot1=1` now allows blocks 288–425; when the chip ID is wrong at attach it writes global `000f0000`, profile 1 clk `8020`, signal `e004` and tries again (needed after CFE).
- Way back from image B: type `stock` on the serial console in the first 3 seconds (erases block 425 and resets), or the monitor if the erase fails.
- Not written yet; needs the user's yes for blocks 288–311 and 425.

## Image B written and started by CFE (2026-12-07)

- With the user's yes: blocks 288–311 (kernel) and then 425 (head) written from NetBSD #64, read back identical; the whole slot as read from flash passed the model checks.
- CFE accepted the 3.05 MB kernel that runs into the fs area: `start_block:288`, `Decompression OK!`, `Entry at 0x80010000`. The first stage found the flash (second try, stock global value), waited, unpacked and verified NetBSD and jumped.
- **NetBSD hangs early when started this way:** `mach_init` prints up to `BCM63381: 600 MHz CPU, CP0 count 300000000 Hz, 129848 KB RAM` and nothing follows (no copyright banner). The same first stage + kernel started from the stock Linux (spkboot) boots normally, so the cause is state that CFE leaves and Linux changes. Not found yet. Ideas: CP0 Status (BEV, so an exception goes to the ROM vector), other CP0/BMIPS settings (relocation vector, cache/RAC), a pending interrupt, TP1. Next: have the first stage print CP0 Status/Cause/Config and the BMIPS registers in both cases and compare; try to reproduce from RAM by putting those values in before the jump.
- Way back used: power cycle, `stock` typed by the watcher script during the 3 s wait, head erased, reset, stock started (`version_sum: 1`).
- **The stock firmware repairs slot 1 by itself:** after image A erased block 425, the block held a stock head again at the next NetBSD session. So after a return to stock, expect slot 1 to be rewritten by the stock firmware (not checked how much of the slot it rewrites; the fs CRC over the real contents still matched the backup's file system).
- Flash now: blocks 288–311 ours (until the stock firmware rewrites them), 425 erased at the time of the reset.

## Looking for the hang after CFE (2026-12-07, continued)

- Ruled out by reading: BEV (NetBSD's `mips_vector_init` clears it). CFE-ROM init at `0x805e2b90` only sets cache enable bits in `$22` sel 0, moves the core base register to `0xff400000` and touches core registers `+0x1c`/`+0x20`; nothing found there that explains it.
- Diagnostics added (not yet run on the router):
  - `spboot1` prints CP0 Status/Cause/EPC/PRId/Config/Config1/Compare/Count, the Broadcom `$22` registers (sel 0–3, 6), core registers at the base, and the interrupt controller status/mask; then installs small stubs at the three normal vectors and checks that a `break` and a TLB miss reach them (tested in QEMU). This runs after the `stock` wait, so the way back stays.
  - NetBSD (`-DBOOT_MARKS` in `conf/BCM63381`): `bootmark()` writes one letter to the UART before each step of `main()` up to `cpu_startup`: a consinit, b kernel_lock_init, c once_init, d todr_init, e mi_cpu_init, f kernconfig_lock_init, g kthread_sysinit, h devsw_init, i evcnt_init, j uvm_init, k ubchist_init, l kcpuset_sysinit, m prop_kern_init, n ksyms_init, o kprintf_init, p percpu_init, q radix_tree_init, r pserialize_init, s extent_init, t cpu_startup, Z after it. Remove when the cause is found.
- Plan: start the test build from RAM (baseline under the stock Linux, then NetBSD #65 comes up), write image B again with this first stage and kernel, reboot, compare the two outputs.
- `tools/serial_term.py` had died (Mac slept); restarted in a terminal tab.
- Baseline under the stock Linux (test build from RAM, 2026-12-07): `status=10008d00 cause=00008408 config=80008083 config1=3f1b8c86`, `cfg0=e31e1406 cmt_intr=10008001 cmt_ctrl=00030020 cmt_local=10000000 cbr=ff40000c`, core regs `00:02a07017 04:03ff0000 08:80000002 1c:04000001 20:fff80001 30:e000000e`, irq status `00002e70 00008100` mask `20020000 10078100`. Break reached vector 0x180 and the TLB miss vector 0; NetBSD #65 printed `abcdefghijklmnopqrst`, the banner, `Z`. Reading core register `+0x0c` freezes the CPU (do not read it).
- The stock firmware had rebuilt slot 1 completely after the return to stock: block 288 equals the backup again and block 425 holds a stock head.
- **After CFE (image B with diagnostics, 2026-12-07):** `status=00000000 cause=00008000 compare=ffffffff`, `cfg0=e31e1406 cmt_intr=10008001 cmt_ctrl=00030000 cmt_local=10000000 cbr=ff40000c`, core regs `00:02a07015 04:03ff0000 08:80000000 1c:04000001 20:fff80001 30:e000000e`, irq status `00002c30 00000000` mask `0 0`. Differences from the Linux state: Status, Compare, `cmt_ctrl` bit 5, core `+0` bit 1, core `+8` bit 1, interrupt masks. Break and TLB miss reach the normal vectors in both. NetBSD printed `abcdefghij` and stopped: **the hang is inside `uvm_init()`**.
- Next tools (built, not yet run): marks `A`–`P` before each call in `uvm_init` (A uvm_page_init, B uvm_pglistalloc_init, C uvm_map_init, D uao_init, E uvm_km_bootstrap, F uvm_map_init_caches, G uvm_amap_init, H pmap_init, I uvm_km_init, J pmap_pv_init, K uvm_pager_init, L uvm_loan_init, M uvmpdpol_reinit, N uvm_anon_init, O uvm_uarea_init, P uvm_ra_init); during `uvm_init` the CP0 timer interrupt is enabled alone and `cpu_intr` prints `PC=... status cause` once a second if the step hangs; test build with `EMULATE=1` puts CFE's values (interrupt masks, clean TLB, `cmt_ctrl`, Compare, HS-SPI, core `+0`/`+8`, Status 0) in place before the jump, to try to reproduce the hang from RAM.

### The hang after CFE: found (2026-12-07)

- **Cause:** `mach_init` probed Cause SW0. On the BMIPS4350 SW0 is the interrupt to the other thread (TP1); it does not read back on TP0. After CFE, TP1 still sleeps in CFE's wait loop; the interrupt wakes it into memory NetBSD has overwritten, it runs wild and the system freezes a moment later (at a fixed time, so at a different mark each build: inside `uvm_init`, at `E`, at `j`). Started from the stock Linux, spkboot has parked TP1 with interrupts off, so the probe was harmless there and the RAM emulation never showed the hang.
- **Fix (kernel #69):** probe SW1 only, never raise SW0. Confirmed on hardware: started by CFE from flash, NetBSD now runs through `uvm_init` and autoconfiguration.
- The PC sampler of the diagnostics needed `ci_cpl = IPL_SCHED` while armed (at IPL_HIGH `splhigh()` in the interrupt entry leaves the timer unmasked with EXL clear and the interrupt nests).
- **Next stop: bus error at the first switch register access** (`bcmeth_attach`). CFE leaves the switch, PCIe and USB power domains off; the vendor Linux turns them on through the PMC.
- **PMC, read and used from ddb in the state after CFE:** the PMC firmware runs (it polls the PMB masters at `0x102800c0`/`e0` all the time, so direct PMB access is not possible). Commands go through DQM queue 0 at `0x10201c00` (4 words: `msgid<<16 | cmd`, `dev<<10`, param0, param1), the answer is in queue 1 at `0x10201c10` when `0x10201820` bit 1 is set (error in bits 15:8 of word 0, value in word 2). `cmd 11` reads a BPCM register (param0 = word offset; zone 0 control is word 16, bit 26 = power on), `cmd 22` with param0 `0x01000001` powers a device on. Devices: switch `0x109`, PCIe `0x002`, USB `0x000`, periph `0x10b`. Zone 0 control after CFE: switch, PCIe, USB `ca481000`/`ca481004` (off), periph `2c001000` (on). After `cmd 22` the switch read `2c001900` and `0x10080000` was readable.
- Kernel #70 (built 14:28, not yet run): `bcm63381_power_on()` in `mach_init` for the switch and PCIe. Diagnostics (BOOT_MARKS) still in.
