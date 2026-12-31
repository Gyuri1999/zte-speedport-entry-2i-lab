# Status and open problems

State of 24 December 2026, kernel #139 in flash (31 December), #138 kept behind it.
log with every build is in [netbsd-router-roadmap.md](netbsd-router-roadmap.md).

## Two ways to start, two states

| | From the stock Linux (RAM) | From flash, by CFE |
|---|---|---|
| Boot to the shell | works | works (#82) |
| Settings from flash | work | work (#82) |
| Ethernet link | works | comes up by itself (#82) |
| Ethernet traffic | works | works (#82): ping, web interface |
| Wi-Fi | works | works (#82): access point with a phone |
| Reboot | works | works |

## Wi-Fi without interrupts from flash: found with #88, fix in #89

Every kernel started from flash (#82 to #88) ran the Wi-Fi without
interrupts: `vmstat -iv` showed 0 for irq 36. The driver then polls every
clock tick, and its rate control does not run. `bcmpcie.c` wrote the unmask
value to `0x8314`; the stock kernel writes it to `0x940c` (mask at `0x9404`:
`0x1ff` before, `0x1e1` after). Writing it by hand on the running #88 brought
the first interrupt at once.

Right after that the phone stopped answering pings, but this was its signal:
next to the router it answered 93, 100 and 100 of 100 with the interrupts on.
#91, in flash, has the fix: the first interrupt comes 5.7 s after the start. It also has
`hw.bnw0.rxdbm`, the signal of the last frame from a station.

## Network after CFE: solved in kernel #82

Three settings that the stock Linux makes and CFE does not. Each was shown
on 24 December 2026 on a system started from RAM: put back to the value CFE
leaves, the fault appears; set again, it is gone.

| Register | Stock Linux | After CFE | Without it |
|---|---|---|---|
| switch `0xa8` bit `0x1000` (`iudma_ctrl`) | set | clear | every ping lost |
| switch `0x0e` (IMP port state) | `0x8b`, link forced up | `0x0a`, link down | every ping lost |
| PCIe `0x40ac` bit 0 (UBUS BAR1 access enable) | set | clear | Wi-Fi: transmit timeout, scan finds nothing |

- #80 sets the first, #81 the second, #82 the third. #80 started from flash
  had no Ethernet and no Wi-Fi reception; #82 started from flash has both
  (24 December 2026: 10 of 10 pings, web interface, 6 networks in a scan).
- A start after the power was off works too (24 December 2026): Ethernet, web
  interface, settings from flash.
- WAN from flash (#82, 2026-12-24): port 4 takes an address by DHCP, and a
  wired computer reaches the Internet through NAT and the router's DNS:
  HTTPS page 200, 16.4 MB received in 9 s (1.8 MB/s), 20 MB sent in 8.3 s
  (2.4 MB/s), 39 of 40 pings to 1.1.1.1 answered during a transfer. The home
  line was not measured separately, so these are not the router's limits.
- Access point from flash (#82, 2026-12-24): a phone joins, takes an address
  and reaches the Internet through NAT (119 connections at once); 20 of 20
  pings answered, 10-934 ms (245 ms average) with the phone in use.
- Output errors on `bnw0`: 5192 had been counted before the phone rejoined.
  With it in use they grow by about 1% of the packets (57 against 4975 in 25 s
  or a little more). The driver also counts frames for stations that are not
  associated, which may be the old ones; not proven.
- Still to test from flash: running for hours.
- #82 also sets PCIe `0x4008` (0 after CFE, `0x80c80` after Linux) and the
  BAR1 byte order in `0x0188`. Their effect was not tested separately.
- `bnw`: the chip's second register window is PCI configuration `0xac`, not
  `0x84`. Corrected in #77; the chip starts after CFE.
- Do not write switch `0x3c` with 32 bits: the system froze right after
  that. Use `hw.bcmeth0.poke` (page << 16 | register << 8 | value).

## Update (in flash since #83)

- On a PC, with a file as the flash: an update, a second one on top, one after
  an interrupted one; 11 kinds of wrong file, a damaged stock slot and a bad
  block are refused with nothing changed; with the power cut at each of 261
  steps the boot checks start the stock system or the complete new one.
- On the router (24 December 2026), through the HTTP interface, with the
  writes moved to the test window (blocks 898 to 958): 106 s in all; the
  result, read back and put in place of slot 1 in a copy of the flash, passes
  the boot checks. The web interface answered within 0.04 s meanwhile and 89
  of 90 pings to the Internet came back.
- Slot 1 for real (24 December 2026), with `spupdate` from the serial console:
  #82 wrote #83, and #83 wrote #86. Both times slot 1 read back over the
  network held the file byte for byte and passed the boot checks, and the
  router started the new version by itself; the web interface answered about
  40 s after `reboot`. WAN and access point came up.
- #103 is built with the new dashboard (themes Αιγαίο and Τερματικό, light/dark
  choice, summary, traffic map for phones). Tested with the mock server and
  accepted by `spupdate check`; the user put it in flash through the page, and
  slot 1 read back passes the boot checks.
- Through the page for real (25 December 2026): the user put #102 over #101 with
  a browser. Slot 1 read back held the file and passed the boot checks, and the
  router came up with #102, Wi-Fi and settings included.

## Long run from flash

#82 ran for about 3 h 20 min without a restart or a loss of memory, with little
traffic. In 90 rounds, one a minute, the router answered all 270 pings and the
web interface all 90 requests; 3 of 270 pings to the Internet were lost. The
measurement stopped early because the Mac restarted. A longer run is still to
be done.

## Tested on the router

Started from RAM: routing and NAT, DHCP server, DNS forwarder and block list,
access point with WPA2, rate control, power save, Wi-Fi as Internet source,
two Internet connections at once, port mirroring to the router, per-device
block and speed limit, isolation, port forwarding rules, fixed addresses, the
technician tools, settings in flash across a power cycle.

## Not fully tested

- WireGuard: only with made-up keys, never against a real server.
- MQTT: reached a real broker, which refused the credentials; nothing has
  been published yet.
- Pass-through port group with a real second router.
- Loading a block list from a browser into the real router.

## Before permanent use

1. Ethernet and Wi-Fi when started by CFE.
2. Remove the bring-up aids: `BOOT_MARKS`, the register peek and poke sysctls,
   the register dump in `bnw`.
3. Update from the web interface.
4. Factory reset, clock from NTP, watchdog, bad-block handling.

## Later: Wi-Fi

In this order (decided 24 December 2026).

1. **802.11n** ([plan and state](wifi-11n.md); steps 1 and 2 work,
   about 25 Mb/s with UDP; step 3, A-MPDU transmission, works since #101, 46 to
   49 Mb/s; on from the start in #102). Before, with 802.11g: 12-14 Mbit/s measured with TCP. The chip can do two streams, in theory 144 Mb/s in a 20 MHz channel and
   300 Mb/s in 40 MHz; the Ethernet ports are 100 Mbit/s. The `net80211` in
   use has no HT, so this is a large job:
   - HT information elements and negotiation in `net80211`, WMM;
   - A-MPDU, sending and receiving, with block ACK (probably the largest gain);
   - MCS rates in `bnw` and in the rate control, one stream first, then two;
   - 40 MHz as an option.
2. **Repeater:** client of one network and access point at the same time. One
   radio, so both sit on the channel of the other network and share the air:
   about half the speed. Written in #104, which is in flash and starts; **both
   roles run at once**, and a phone has Internet through it: see
   [wifi-repeater.md](wifi-repeater.md). With a second
   access point on a LAN port, the client mode should already do the same job
   without that loss (not tested).

## In flash since 2026-12-27: #118

- On the router: the clock was 201 s behind and was right within 90 s of the start, "connected
  since" moved with it; the outage log counts; 120 of 120 connection checks.

- `spwatch`: echo requests every 5 s to the gateway, 1.1.1.1 and 9.9.9.9; 24 hours in
  buckets of 5 minutes and a list of outages (router, gateway or Internet), in RAM only.
  It also sets the clock by SNTP (pool.ntp.org). `WATCH_ON=no` in router.conf turns it off.
- Dashboard: graph and outages under "Σταθερότητα σύνδεσης"; the report of the
  automatic check lists the outages.
- Up to eight saved Wi-Fi networks, the last chosen one first (`/api/wifinet` forgets one).
  They are all in `wpa_up.conf`; wpa_supplicant chooses. Joining another
  network by itself has not been tried on the router.
- Way in without a cable (since #125; tested with `tools/test_fallback.py` and, on 30 December, on the router with a missing network):
  as a client or repeater, when the network is not found for 90 s (4 minutes after it was joined), `bnw0`
  becomes an access point with our own name and passphrase, and the page offers the networks seen before.
  It looks again after 5 minutes when nobody is on it, 10 with somebody, 30 with the page open; not while
  the WAN port has Internet. Without a passphrase it does not open.
- Fault seen on #125: repeater on a network with the addresses of the LAN (192.168.1.x), then changed to access
  point: the LAN no longer answers ping, DNS or the page; DHCP still answers and the access point is on the air.
  Cause: dhcpcd had the /24 route and took it away, and the /25 routes were deleted too. #126 (in flash) keeps
  the /25 routes from the start on. Seen on the router: as a repeater on the home network the /24 is on `bnw0`, back
  as an access point there is no /24 at all, and ping, DNS and the page work. A host route to the old gateway
  stays behind (harmless unless a LAN device has that address). The same addresses on the WAN port are handled
  too, not tried yet.
- Stalled downloads from speed.cloudflare.com (TLS up, no answer) are not ours: 7 of 45 through the Speedport,
  5 of 45 at the same time without it. Use other servers as well. Test: `tools/test_lanroute.py`.
- #128 was written on 27 December and stops at the start: the sysctl setup of `bcmled.c` called `callout_setfunc()`,
  which takes a lock that `callout_startup()` makes only afterwards. Found by reading the code, and seen
  on the console the next day: TLB miss at address 0 right after `cpu_startup()`, then a halt. The check of the router looks at the file, not at whether the kernel runs. Fixed in #129, which runs
  from RAM since 28 December; `tools/test_leds.py` looks for such calls now. A way back without the console is in
  #132, in flash since 29 December; it protects from the update after it on. The
  return works on the router: a system that hangs was given up after three tries and #132 came back by itself: see [recovery.md](recovery.md).
- New in #128: LEDs and buttons (`hw.led`, seven LEDs on
  GPIO 31 to 35, 39 and 42, active low, buttons on 37, 38 and 40, from a table in the stock kernel; which LED is
  which is found out with the buttons of the page), the LAN address can be changed in the page, `spwatch -l` shows
  the state on the LEDs and notices a pulled WAN cable (dhcpcd did not: the page went on saying "connected"),
  tool `logs`. Test: `tools/test_leds.py`.
- New in #132: `/api/screen`, state without names or addresses and without the password for a small display on the LAN
  (`tools/esp32_screen`), off unless turned on in the page. Compiled for ESP32, S3 and C3 and drawn on the PC; it runs
  on an ESP32-C3 with a 72x40 display, which is the serial adapter at the same time; the router answers
  (#132, 404 while it is turned off).
- **Dead access point, solved** (first seen with #126, found on 29 December from the log of the ESP32): without any cable
  in a LAN port `bcmeth0` had no link, NetBSD marked the LAN address as detached, and the router no longer answered
  ARP, ping, DNS or the page on the Wi-Fi, while forwarding went on. LAN cable out 23:27:09, router silent from 23:27:15,
  Internet through it still fine; back in the same second as the next LAN link. Not the change of mode, not the
  receiver or transmitter sets, not the station: all that was tested with a cable plugged in. #133 (in
  flash) keeps the link of `bcmeth0` up; with the cable out the display of the
  ESP32 went on showing the speeds it reads from the router (29 December 23:50), and its log of the night
  confirms it: about 14 hours without a LAN cable, 35 of 50119 pings to the router lost (0.07 %), no outage of the
  router, no restart, Wi-Fi never lost.
- Internet behind the OpenWrt, same night: 241 short outages (35 minutes in all, longest 53 s), 4.4 % of the pings
  lost, 10 to 15 % in the afternoon. Measured on 30 December: from the Speedport to the OpenWrt 0 of 200 lost, beyond it
  42 % lost, while the Mac on the home Wi-Fi lost 0 of 180. So it is lost at the OpenWrt or on its way to the home
  router, not in the Speedport.
- The access point that opens when the network of the uplink is missing, tried on 30 December with a name that does not
  exist (client mode, nothing saved): own Wi-Fi on the air after 110 s, the ESP32 joined within a second, dashboard
  reachable by cable and Wi-Fi, Internet back over the WAN port. Not tried: the way back when the network returns.
- Repeater on the home network, 30 December (#133, -68 dBm, no WAN cable in use): 0 of 240 pings lost in two
  measurements of 30 s, pages at once, one download 3.7 and 7.2 Mb/s, comes up by itself after a restart. Earlier the
  same network was slow and lost much; what differs is not known, so this needs days, not minutes.
- Repeater for a day, 30 to 31 December (23.5 h, tested by an ESP32 on its Wi-Fi, signal there -52 dBm): the ESP32 never
  lost the Wi-Fi. From 18:00 on: router 68 of 83129 pings lost (0.08 %), Internet 1.3 %, 7 of 1383 pages failed, no
  Internet outage longer than about 5 s. The first half hour (17:48 to 18:00) was bad also towards the router
  itself, longest outage 26 s; cause not known. DNS lost 3.8 % of single queries: `spdnsd` sends a query once and does
  not repeat it. Done in #136: again after 0.6 and 1.7 s.
- First start and label (#136, 31 December; tried on the router with #138: label made, button held, settings gone, started with the
  Wi-Fi of the label on channel 6, found by a Mac in 4 of 4 searches; first setup done, Internet there, settings kept over a restart; its list of
  networks was empty with #138, right with #139; the button has to be held some seconds longer than 10): without settings
  in flash the router starts as an access point with the name and passwords of its label and the dashboard asks three
  questions. The label is made and printed by the dashboard; the router makes the passwords itself and keeps them in
  block 898, apart from the settings. Factory settings from the dashboard or with the only button (GPIO 38) held 10 s.
- The access point of the repeater was not seen by a Mac for up to 48 minutes after a start (#133), while an ESP32 used
  it. Likely the beacons were due at the same moment as those of the uplink on the same channel, since the router takes
  over its clock; not proven. #136 sends them half an interval later: seen within seconds in 4 of 4 starts, but
  after the start of #137 not for the first 40 s or so. So better at most, not solved.
  Later that day a Mac could not join: a scan found it only at the second real try. As a plain access point on channel 6
  it is found at the first try every time (5 of 5). Counters of the microcode, repeater on channel 11 against access point:
  frames sent 26 and 21 a second, frames with a bad checksum 113 and 16. Open: whether the beacons go out in time.
  Likely cause, found in the code: the time of the first beacon was a small constant while the clock is that of the
  uplink, so it could lie up to 35 minutes ahead. #138 sets it from the present clock. Tried from RAM with the clock at
  0xf3231c66, a case that failed by this explanation: found by the Mac in every one of 8 searches. One start only.
  With #139 another device of the user found it and joined. From flash it was not solved: not found in the first 70 s, then in most searches, not in all. After the first setup and with
  #139 not found by the Mac in any of more than 50 searches. Next: listen with the ESP32 for the beacons. Not tried: another
  channel at the home access point, other receive gains while a station is near.
- The serial console sometimes stops (#133 and #137, 31 December), kernel messages go on. Likely cause: the
  polled output of kernel messages read the interrupt register and took the "sent" event away from the tty. Changed in
  #138, but #138 did not take input either. So there is another cause; a loose wire is not ruled out.
- Port 4 (index 3) works from flash (#133, 30 December): cable plugged in while running and cable in from the start, no
  ping of 300 with 1400 bytes lost, 39 MB out and 26 MB in complete. The time it received nothing was after a start from
  RAM out of the stock system; the cause is not known, probably something the stock system leaves in the switch.
- A pulled WAN cable: dhcpcd on NetBSD takes a lost carrier for roaming and keeps the address (`if_roaming()`),
  reason `NOCARRIER_ROAMING`; `rc.router wanlost` covers it.
- Tests: `tools/test_spwatch.py`, `tools/test_upnets.py`; the page with `tools/dashboard_mock.py`.

## Ideas (2026-12-27)

- Panel: the path phone - Speedport - other router - Internet as an animation that shows
  where it breaks; Wi-Fi channels as a graph with the best one; speed measurement; report
  to print. The Seed (krisarmstrong/seed, BSL 1.1: ideas only, no code) also shows the time
  of each DHCP step, link flaps and limits in green, yellow and red.
- Driver: adapting the receiver to noise, see "Noise" in `wifi-repeater.md`.
