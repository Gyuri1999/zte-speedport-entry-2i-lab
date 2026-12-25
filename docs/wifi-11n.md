# 802.11n: plan and state

State on 25 December 2026: **steps 1 and 2 work from flash with kernel #100, on
by default, about 25 Mb/s to a phone near by. Step 3, A-MPDU transmission, works
with #101 (in flash) and gives 46 to 49 Mb/s; it is off after a start.** What
follows is how it came to this, in the order it happened.

State on 24 December 2026: **steps 1 and 2 are written and build (kernel #86),
and their parts were tested on a computer. #86 starts from flash on the router
with 802.11n on, but it is not usable yet** (24 December 2026): a phone joins
with 802.11n and its frames arrive (MCS 0-7, Block Ack agreed), yet it acts as if it
never got the frames sent to it at an MCS, although it acknowledges them (MCS 0:
182 of 184 acknowledged at once, 0 of 20 pings answered). With `htmcs=7`, where
most frames fall back to 6 Mb/s 11g, 7 of 15 pings came back.
Use `hw.bnw0.ht=0` until then; it acts when a station associates.

Cause found with kernel #87 (in flash; starts with 802.11n off) and its
`hw.bnw0.httest`: **the chip's AES-CCM is wrong for frames sent at an MCS.** The
station acknowledges them and then drops them. Same phone, 25 pings each:

| `httest` | rate | encrypted by | answered |
| --- | --- | --- | --- |
| 1 | 24 Mb/s 11g, QoS | chip | 25, and 25 again at the end |
| 3 | 24 Mb/s 11g, QoS | software | 25 |
| 0 | MCS 0 / MCS 4 | chip | 0 / 0 |
| 2 | MCS 0 / MCS 4 / automatic | software | 25 / 25 / 25 |

The reason is in the microcode (ucode30_mimo, disassembled with b43-dasm). For the
encryption of an 802.11n frame it takes the length from the PLCP header of the
**fallback** rate (offset 54 of the TX header) and, unless the fallback is CCK, reads
it in the 802.11n layout, bytes 55 and 56. The driver had 6 Mb/s 11g there, which
read this way gives an eighth of the length. Kernel #88 uses MCS 0 as the
fallback of every 802.11n frame. Tested on 25
December 2026, see the end of this page.

Do not use kernel #84: it never turns WMM on, so it never offers 802.11n.
The
code is on the NetBSD branch `speedport-11n`, not in the patches of this
repository.

| Step | What | State |
| --- | --- | --- |
| 1 | WMM, HT negotiation, MCS 0-7 (one stream, 20 MHz), A-MSDU reception | works, encrypted by the chip (since #88) |
| 2 | A-MPDU reception: Block ACK agreement, reordering | on the router: agreed and frames in order; speed not measured |
| 3 | A-MPDU transmission; the largest gain for downloads | works (#101), 46 to 49 Mb/s with UDP; off after a start |
| 4 | two streams, MCS 8-15 | not started |
| 5 | 40 MHz, as an option | not started |

Step 1 alone gives little speed. One frame per ACK costs the same time on the
air as before; only the data part goes from 54 to 65 Mb/s at most.

## Step 1

`net80211` (access point only; as a client the port stays at 802.11g):

- HT Capabilities and HT Operation in beacons, probe and association responses.
  A station gets 802.11n only with WMM, and with encryption only with CCMP.
- CCMP replay check with one counter per traffic class. With a single counter,
  WMM frames that overtake each other would be dropped as replays.
- A-MSDUs are split, because every 802.11n station may send them. The A-MSDU
  bit is not authenticated, so a frame that starts with an LLC header where the
  first address should be is dropped (CVE-2020-24588).
- Null and QoS Null frames only change the power save state. Their sequence
  numbers no longer enter the check for duplicates.

`bnw`:

- transmit header for MCS 0-7 in mixed mode: PLCP, PHY control words and the
  L-SIG length as in Linux `brcmsmac`; fallback rate 6 Mb/s (802.11g);
- rate control over the MCS, starting at MCS 3;
- received frames up to 3839 bytes.

WMM parameters are announced to the stations, but the router itself sends all
its frames through one FIFO. WMM is now also on when the router is a client of
another network; that mode has to be tested again.

## Step 2

Phones and computers can now send many frames in one transmission, with one
Block ACK for all: faster uploads, from the station to the router.

The microcode should send the Block ACKs by itself, as in `brcmsmac`; this is
not verified for the version in use. The host does the rest, in the new file
`ieee80211_ht.c`:

- accepts agreements for TID 0-7, immediate Block ACK, without A-MSDUs inside;
- the router offers 16 frames and 16 KB, a quarter of its receive ring, and
  asks for 8 us between frames;
- passes frames up in order. A missing frame is waited for until the station
  moves on (a later frame, a Block Ack Request) or for 100 ms;
- the power save bit counts when a frame arrives, not when it is passed up;
- waiting frames are dropped when the station gets a new key, because their
  packet numbers would spoil its replay check.

## Test on the router

| sysctl | Meaning |
| --- | --- |
| `hw.bnw0.ht` | 1: 802.11n on. 0 (default since #87): 802.11g as before, for stations that associate afterwards |
| `hw.bnw0.htmcs` | fixed MCS 0-7, or -1 for the rate control |
| `hw.bnw0.ampdurx` | 1: accept A-MPDUs (default). 0: decline new agreements |
| `hw.bnw0.bastats` | agreements and the work of the reordering buffer |
| `hw.bnw0.htstats` | `tx` sent/acknowledged at once for MCS 0-7, `rx` received by MCS (the last number is all above 15), `big` frames above 2 KB |

1. A phone associates; the console prints `802.11n, up to MCS 7`.
2. `htstats` counts in `tx`, and most frames are acknowledged at once. If `tx`
   grows without acknowledgements, the transmit header is wrong; traffic then
   still runs at the 6 Mb/s fallback rate.
3. `rx` counts: the phone sends 802.11n frames and gets its ACKs.
4. An upload from the phone: `bastats` shows `agreed` and a growing `inorder`.
   Many `gap` with few `held` would mean that the station gets no Block ACKs.
5. Throughput in both directions against `hw.bnw0.ht=0`, 20 pings, power save with the phone's
   screen off, and WPA2 rekeying.

Not known until then: which ACK rate the microcode uses after an 802.11n frame,
and whether the transmit power table is right for the MCS rates.

The parts that can run without the router:
`python3 tools/test_ht.py /path/to/netbsd/src`.

## Test of #88 with the phone (25 December 2026)

The chip now encrypts 802.11n frames correctly. Pings answered out of 25:

| | #87, chip AES | #88, chip AES |
|---|---|---|
| automatic (MCS 3) | not tested | 23, then 22 |
| MCS 0 | 0 | 17 |
| MCS 4 | 0 | 17 |
| MCS 7 | not tested | 23 |

The missing ones are not from the encryption: taken in turns, 120 pings each,
11g rates gave 95, 802.11n with chip AES 94, 802.11n with software AES 96. A
later run gave 100 of 100. The rate stayed at MCS 3 although half of the
frames needed a retry, because the driver had no interrupts; see
[status.md](status.md). 
Then with interrupts (see status.md), the phone next to the router, channel 6:

- 60 pings at each of MCS 0, 2, 3, 4, 5, 6 and 7: none lost. Acknowledged at
  the first try: 74-84 % at MCS 0, 58-65 % at MCS 4, 38-47 % at MCS 7.
- UDP to the phone, 1400 bytes, 4 s each: 0.7 to 5.4 Mb/s, no clear gain from
  a higher MCS, and the same at 11g rates (0.7 to 3.6). The CPU is about 90 %
  idle and the transmit ring is full. In 5 s the chip made 3356 transmissions
  for 1468 frames, and 1635 got no acknowledgement.

So the retries limit the speed, not 802.11n. Channel 11 gave the same: 79, 60
and 49 % at the first try for MCS 0, 4 and 7, and 1.7 to 5.9 Mb/s. The chip
saw about 700 frames a second of others there. With 1400 byte frames 47 % of
the transmissions failed at MCS 0 (1.9 ms each) but 31 % at MCS 7, so frames
that take long are hit most. That fits bursts of interference (neighbours,
Bluetooth) and not a bad transmitter, but it is not proven. Next test: the
same with the phone's Bluetooth off.

AMRR goes down when more than a third of the frames need a retry, so it
settled at MCS 0, the worst choice in such air. Kernel #91 instead tries the
neighbour rates with every 16th frame and takes the one with the best product
of speed and success. `python3 tools/test_htrate.py /path/to/netbsd/src` runs it
against made-up channels. #91 is in flash and
starts; with a phone it moved to MCS 5 and 6
by itself, 74 % acknowledged at the first try.

25 December, #91 with interrupts at 11g rates, the phone touching the router
(-17 to -28 dBm): 2.9, 0.0 and 0.6 Mb/s, 22 % of the pings lost. So signal is
not what is missing. Two suspects, neither tested: the phone was too near, and
a 10 Gb/s USB 3 hub with an SSD and the Ethernet adapter at the computer (USB 3
is a known source of noise at 2.4 GHz; the computer measures -75 dBm noise
there and -90 at 5 GHz). Next: router and phone 2 m from each other and from
the hub.

Same day, phone joined with 802.11n, signal -26 to -34 dBm, UDP: automatic
rate 2.2, 2.5 and 5.4 Mb/s, 11g rates 4.1, MCS 0 1.7. In the 5.4 Mb/s run MCS 6
had 79 % at the first try, so retries are not the main loss any more. Fixed at
MCS 6 with a full queue, by payload size:

| Bytes | Frames a second | Time for a frame |
|---|---|---|
| 60 | 1105, 1148 | 0.9 ms |
| 600 | 768 | 1.3 ms |
| 1400 | 517, 538 | 1.9 ms |

Every frame costs about 0.9 ms before its first byte; 0.2 to 0.4 ms would be
normal. The transmitter waits. To be checked: whether the medium looks busy to
the chip, and the backoff parameters (Linux sets the EDCF bit in `0x688` and in
the host flags explicitly, this driver does not). Kernel #92
can read and change these while it runs: `hw.bnw0.reg`, `regval`,
`ifsstat`.

First look with #92, no traffic: the medium is busy in 2 to 10 % of the
samples; CWmin 15, CWmax 1023, slot 9 us, EDCF off. Nothing wrong there.

With #92 and the phone, 25 December:

- With the retry limits at 1, pings lost: 56 bytes 20 % at MCS 6 and 16 % at
  MCS 0; 1400 bytes 45 % and 46 %. With the normal limits 0 to 1 of 250. The
  contention window was seen at 255: several failures in a row. That is the
  waiting time; CWmin 3 raised the frame rate but not the delivery.
- No transmit FIFO underflow. 700 to 1000 false carrier detections a second
  (`rxcrsglitch`), also without the phone.
- On 6 December, started from the stock Linux, #44 sent 1930 frames a second
  at 54 Mb/s with 4 % retries.
- The chip's PMU, regulator and PLL registers are the same after both ways to
  start, so the boot path does not explain it there.

The same test run by the router alone (1400 bytes, MCS 4, no retries), with
the computer's USB 3 hub in place and unplugged for about 25 seconds:

- Hub in place: median 63 of 150 replies, 640 false detections a second.
- Hub unplugged: the phone did not answer at all (4 samples), 2200 false
  detections a second. After it was back: median 53 and 680.
- So removing the hub did not help. Few samples, and the phone may have been
  moved meanwhile.

With the hub unplugged the first time (12:05) the router stopped answering on
the network and the console, and needed a power cycle. The second time the
UART interrupt was masked (register 0x290) and it went on. That points to
noise on the unpowered serial line, but it was seen once only. To be fixed in
`bcmuart.c`.

Transmit power: `recalc_txpower` of the b43 N-PHY code is never called, so
neither the regulatory limit nor the lower power for each rate is applied.
Target 19 dBm for both chains (`TXPCTL_TPWR` 0x4c4c). Lowered while running,
120 pings of 1400 bytes, MCS 4, no retries, phone at -50 dBm:

| Power | Replies of 120 |
|---|---|
| 19 dBm | 47, 42, 46 |
| 15 dBm | 79, 80 |
| 11 dBm | 75, 24 |

The phone then moved away (-66 to -72 dBm) and nothing got through at any
power, so the last rounds do not count. To be repeated with the phone still.

Repeated with the phone on a table at 2 m, replies of 100 (MCS 4, 1400 bytes):

| Power | Five rounds | Mean |
|---|---|---|
| 19 dBm | 29, 85, 63, 89, 60 | 65 |
| 15 dBm | 86, 78, 59, 79, 85 | 77 |
| 13 dBm | 41, 97, 73, 99, 64 | 75 |
| 11 dBm | 59, 96, 96, 76, 86 | 83 |

A small gain at most; the spread between rounds is larger. Right after, the
phone's signal changed from -25 to -50 and -60 dBm, reportedly without being
moved, and MCS 7 got 13 replies of 640.

Suspect: data frames went out as the same signal from both antennas
(`0x00c0`, SISO), which cancels out at some places. Broadcom's driver uses
cyclic delay diversity with two chains. #93 (in flash since 25 December) sends
with CDD and has `hw.bnw0.txant` (1, 2 = one chain, 3 = as before, 4 = CDD),
`hw.bnw0.txpower`, `rxdbm0` and `rxdbm1`; it applies the power limits, refuses
unknown core registers and drops console characters with line errors.

Result with #93: the suspicion was wrong. Replies of 100 (1400 bytes, no
retries, phone still):

| Chains | MCS 4 | MCS 7 |
|---|---|---|
| 0 only | 23, 16, 23 | 29, 32, 31 |
| 1 only | 39, 38, 33 | 56, 54, 52 |
| both, same signal | 86, 62, 48 | 43, 42, 40 |
| both, CDD | 6, 12, 13 | 1, 5, 4 |

Both chains receive the phone about equally (-24 to -35 dBm), so no antenna
is disconnected. The same signal from both chains is the default again (not in
flash yet; #93 starts with CDD, set `hw.bnw0.txant=3` after each start).

The losses come in bursts of 100 to 300 ms, with 11g too (ping every 20 ms,
`#` answered):

    ant1 mcs0 56 #####.......########..#.###.#####...#####.####..#####.######...#.#..######.....#######..#...........
    ant3 11g24   ################..#............##########..#..##..##.############........###....###....###.#..##...#
    ant4 11g24   .....##............................#...##########........##...........#..................####.......

A few minutes later MCS 7 got nearly nothing at the same place. So something
switches on and off: the phone sharing its radio (Bluetooth, looking for other
networks), another transmitter, or our chip.

Bluetooth off on the phone, one run each (answers; signal -27 to -43 dBm):

| Test | Bluetooth on | Bluetooth off |
|---|---|---|
| chain 0, MCS 0, 56 bytes | 58/100 | 86/100 |
| chain 0, MCS 0, 1400 bytes | 26/100 | 24/100 |
| chain 0, MCS 7, 1400 bytes | 0/100 | 12/100 |
| chain 1, MCS 7, 1400 bytes | 3/100 | 18/100 |
| both, same signal, 11g 24 Mb/s | 57/100 | 62/100 |
| both, CDD, 11g 24 Mb/s | 20/100 | 47/100 |

The bursts are still there, so Bluetooth is not the main cause. The better
numbers prove little: single runs, and the phone had joined again in between.
The signal is strong, so weak reception is not the reason either.

Phone and computer (Mac, -37 dBm, noise -86 dBm) on the Wi-Fi, pinged at the
same time, 100 each, no retries, two rounds:

| Test | Phone | Mac |
|---|---|---|
| 11g 24 Mb/s, 1400 bytes | 42, 38 | 44, 45 |
| 11g 24 Mb/s, 56 bytes | 65, 60 | 56, 60 |
| MCS 0, 1400 bytes | 47, 30 | 82, 92 |
| MCS 4, 1400 bytes | 58, 32 | 67, 35 |
| MCS 7, 1400 bytes | 36, 33 | 14, 4 |

Both lose, so it is not the phone. They lose at different moments (correlation
-0.14 to 0.24), which speaks against one interferer or a transmitter that
stops for both, and for a transmitted signal that is only just good enough.
Not proven. Next: the same kernel started through the stock Linux, as on 6
December when it lost few frames, and the PHY registers of both starts
compared.

A first run gave the Mac 100 of 100 in every test: wrong, it went over the
cable. Its cable and its Wi-Fi had the same address, 192.168.1.100. For the
table the Wi-Fi address was fixed with `arp -s`, and the cable's packet counter
stood still. Reason: `spdhcpd` keeps its leases in `/tmp`, so they are lost at a
restart, and it does not check whether an address is in use before it gives it
to a new client. To be fixed: probe the address first.

At the first start of #93 `spdhcpd` ended with ENOMEM from `getifaddrs()`, and
no client got an address. It tries again now (NetBSD be4aad438, not in flash
yet; until then `sh /etc/rc.router dhcp`).

Do not read core registers that do not exist (0x54e): bus error,
the kernel stops in ddb.

The same happened with PHY registers: reading 0x000 to 0x3ff one by one
through 0x3fc/0x3fe, with the MAC running, stopped #93 with a bus error.
Which register it was is not known; it may also be that the MAC must be
suspended first, as Linux does. #95 has `hw.bnw0.phydump`, which suspends the
MAC and reads only what the driver has read before: to compare a start from
flash with a start through the stock Linux.

### Start through the stock Linux: fewer losses

#95 started from RAM through the stock Linux, Bluetooth off, one full run,
against the last run started from flash (answers of 100):

| Test | From flash | Through Linux |
|---|---|---|
| chain 1, MCS 7, 1400 bytes | 18 | 74 |
| chain 1, MCS 7, 56 bytes | 27 | 78 |
| chain 0, MCS 7, 1400 bytes | 12 | 32 |
| chain 0, MCS 0, 1400 bytes | 24 | 33 |
| chain 0, MCS 0, 56 bytes | 86 | 85 |
| chain 0, 11g 24 Mb/s | 3 | 66 |
| chain 1, 11g 24 Mb/s | 64 | 89 |
| both, same signal, 11g 24 Mb/s | 62 | 70 |

In a second run the phone did not answer at all, also not with the normal
retries: it had gone away, so that run does not count and the table is one run.

Why, as far as known: `b43_phy_initn()` of Linux never runs the transmit I/Q
and LO calibration (`perical` is 2, and that branch is only a comment). In
#95 the coefficients (table 15, 80 to 86) were all 0. The radio's LO registers
(0x171-0x174 and 0x191-0x194), which our driver never writes, were 88 88 88 87
and 87 78 88 96: probably left by the stock driver. That would explain the
difference; not proven until the same registers are read after a start from
flash. #96 has the calibration as `hw.bnw0.txcal` (1 = run, 0 = take out).

`hw.bnw0.phydump` of #95 stopped the kernel: PHY register 0x00a gives a bus
error (so do 0x002, 0x003, 0x088 to 0x08a, 0x08d, 0x08e, 0x098 and 0x099).
#96 left out 0x00a and stopped at another one, only because of `sysctl hw`, which
reads every node. So #97 has no `phydump` any more; do not flash #95 or #96.
The registers were read through ddb instead, which survives bus errors:
halfword at 0xc475c3fe = PHY address, 0xc475c3fc = data, 0xc475c3f4 and
0xc475c3f8 the same for the radio (`logs/regs/phy-stockstart-*.txt`).

25 December 2026: block 425 erased at 15:02 with `return_to_stock.py` for that
comparison; #97 written to slot 1 at 16:27, read back the same, and starts from
flash. Its `spdhcpd` ran at the first start.

The calibration in #97 runs without an error but does not work yet: the I/Q
coefficients stay 0, and the LO registers came out as 4c 4c 88 88 6a 6a 88 88
the first time and all 88 the second time. It is off after a start. `txcal=0`
does not bring back the LO values from before.
After the start from flash the LO registers were all 88 (started through Linux:
88 87 88 87 87 78 88 96). This does not prove much: the calibration had set
them to 88 before the restart, and the power had not been off in between.

## #97 from flash, and why the calibration gave zero (25 December 2026)

One run of the loss test after the start from flash (phone, retries off, of 100):

| | chain 0 | chain 1 |
|---|---|---|
| 11g 24 Mb/s, 1400 B | 99 | 100 |
| MCS 0, 1400 B | 100 | - |
| MCS 7, 1400 B | 34 | 20 |
| MCS 7, 56 B | 93 | 54 |

Much better than the earlier starts from flash, with the LO registers at 88. So
"from flash" and "through Linux" is not a clean comparison: this was a restart
without a power cut, and the signal was strong (-24 to -32 dBm). Only MCS 7
still loses frames. The not working calibration changed nothing (six rounds,
chain 0 MCS 7 51-72, chain 1 35-47, with and without).

UDP from the computer to the phone, retries on, 40 Mb/s offered (3 to 5 s each):
rate control 14.6, 14.3, 20.9, 16.5 Mb/s; MCS 4 19.0, 15.8, 20.5; MCS 5 15.8, 16.9;
MCS 6 18.0, 13.0; MCS 7 8.1; 11g 24 Mb/s 11.7. The runs differ too much to rank
MCS 4, 5 and 6. The rate control is not worse than the best fixed rate, within that.

The calibration in Linux b43 can not work, for four reasons in `phy_n.c`, found
by reading and by comparing with brcmsmac (the last one from the b43 code and
the order the results are used in, brcmsmac's text for it was not read in full):

1. the tone's angle is kept in 16 bits, and 45 degrees in 16.16 fixed point is 0 there;
2. `cordic_calc_iq()` takes degrees, it is given fixed point;
3. `samples[i].i & 0x3FF << 10` shifts the mask, not the value;
4. the result at table 15 offset 96 is overwritten instead of copied to offset 80.

With 1 to 3 the tone is 160 words of zero (checked with a test program on the
computer); corrected it is a clean 2.5 MHz tone. Corrected in #98, built, not
yet run on the router. The calibration is still off after a start there.

### #98 on the router: not zero any more, but random

#98 written to slot 1 (read back the same), starts from flash. The calibration
now gives coefficients, other ones each time (fff6 0002, 0908, fff8 000c,
fcfe, f202, fffa, 0007 fffe, 0408 ...), so they are noise. Two more faults, found by
reading the whole of brcmsmac's `wlc_phy_cal_txiqlo_nphy()`:

5. b43 leaves the wait loop while the busy bits (0xc000 of register 0x0c0) are
   set, it should leave when they are clear: it never waits for a command;
6. b43 never sets `txcal_bbmult`, so the ladder of tone levels is all zero.
   brcmsmac also chooses a gain first (`wlc_phy_precal_txgain_nphy()`).

Item 4 above is confirmed by the same function. All corrected in #99: built, not yet
run on the router.

The loss test with ping is no good for comparing the calibration: with retries off
whole blocks were 0 of 100, with and without calibration, while 10 of 10 pings
with retries came back right after. The reason is not known. `tools/wifi_acks.py` counts
the frames the phone acknowledges instead; no result yet, the phone had left
the network (cause not known) before it ran.

### #99: the calibration works

#99 written to slot 1 (read back the same), starts from flash. Five
calibrations in a row, table 15 offsets 80-83 and 85-86, and the LO registers:

| run | I/Q chain 0 | I/Q chain 1 | 85, 86 | LO |
|---|---|---|---|---|
| 1 | 0027 001d | ff6c 0028 | 0000 0000 | 88 88 88 87 88 78 88 96 |
| 2 | 0025 001d | ff6c 0028 | 0000 0100 | 88 88 88 87 88 78 88 96 |
| 3 | 0028 0018 | ff6c 0028 | 00ff ff00 | 88 88 88 87 87 78 88 96 |
| 4 | 0024 001b | ff6c 0028 | 0000 0000 | 88 88 88 87 88 78 88 96 |
| 5 | 0027 001b | ff69 0028 | 0000 0100 | 88 88 88 87 88 78 88 96 |

The values repeat within a few steps, and the LO registers are those read after a start
through the stock Linux (88 88 88 87, 87 78 88 96): so the stock driver had left
them there, and ours now finds the same. Chain 1 needs a large correction
(ff6c = -148). `txcal=0` puts the LO registers back to 88. The calibration is
still off after a start; the effect on losses is not measured yet.

### The calibration removes most of the losses

Phone at -34 / -33 dBm, #99 from flash. Share of MCS 7 frames of 1400 B that got
through at the first try (`tools/wifi_acks.py 01010101`), calibration off and on in turn:

| | off | on |
|---|---|---|
| chain 0 | 58, 53, 45, 66 % | 70, 62, 75, 55 % |
| chain 1 | 44, 42, 41, 49 % | 88, 90, 88, 88 % |

Chain 1 is clear in all four rounds; chain 0 gains at most a little, the ranges overlap.

UDP to the phone, both chains, 40 Mb/s offered, 4 s each, two rounds:

| | off | on |
|---|---|---|
| MCS 7 | 8.5, 7.0 Mb/s | 25.6, 27.7 Mb/s |
| rate control | 21.3, 22.3 Mb/s | 21.9, 24.7 Mb/s |

The rate control was at MCS 5 and 6 here because the runs are short, see below.

#100 runs the calibration when the network starts on a new channel, and turns
802.11n on by default. It does not calibrate again as the chip warms up.
Written to slot 1 (read back the same) and started from flash: calibrated by
itself 5.6 s after the start (0027 0019 ff6b 0028, LO 88 88 88 87 88 78 88 96),
`ht` 1, `txant` 3, `spdhcpd` running. The phone
associated with 802.11n without any command.

Speed with #100 as it starts, UDP to the phone (-43 / -28 dBm), 4 s each: rate
control 21.8, 23.9, 23.2 Mb/s, MCS 7 fixed 26.0, 26.9, 25.2 Mb/s. The rate control
climbed from MCS 5 through 6 to 7 during these runs. Then 40 s without a
change: MCS 7 all the time, 23.7 to 25.7 Mb/s, 92 to 97 % at the first try. So it
finds the best rate, but takes some seconds of traffic to climb. Left as it is.

One frame at a time, with its own preamble, back-off and acknowledgement, does not
allow much more than this at MCS 7. More needs A-MPDU transmit.

## Step 3: A-MPDU transmission (#101)

What the microcode (ucode30_mimo, disassembled) does with a run of frames, read
from its code; it agrees with what `brcmsmac` expects:

- Bits 9 and 10 of the first header word mark first (1), middle (2) and last (3).
- Byte 51 is the number of empty delimiters after the frame.
- The length for the delimiter and for the encryption comes from the fallback PLCP
  header of each frame. The main PLCP header of the first has the whole length.
- It never sends an A-MPDU again by itself. It writes one status with the cookie
  of the first frame and, if a Block Ack came, a second one with the rest of the
  bitmap.
- If the next frame is not in the FIFO in time, it cuts the A-MPDU short.

`net80211` got the action frames for the sender's side, and management and non-QoS
frames now have a sequence counter of their own; they shared the one of
TID 0, which would leave holes in the window.

The driver (`if_bnw.c`):

- One agreement for each station, for best effort (TID 0). Other classes go out one by one.
- Window of 64 frames. A frame stays in memory until it is acknowledged, is sent
  up to 10 times, and then a Block Ack Request moves the station on.
- At most 32 frames, 4 ms on the air and what the station takes. Up to two A-MPDUs in the ring.
- The rate control counts the frames that the Block Ack confirms.
- After a transmit timeout it turns itself off.

`hw.bnw0.ampdutx` is the most frames in one A-MPDU; **0, the value after a start,
is off**. `hw.bnw0.batxstats` has the counters. The agreement is asked for within
about two seconds of traffic.

`tools/test_ampdutx.py` runs the driver's code against a chip and a station made in
software: 1000 runs with up to 40 % loss, lost Block Acks, underflow, sleeping
stations and new keys. Everything arrives once and in order, or is counted as
lost. Six faults put in on purpose were all found. It cannot show that the real
chip reads the headers as the disassembly suggests; the router did, see below.

### On the router

#101 written to slot 1, read back the same, started from flash (25 December 2026).
The phone (an Apple device, -23 to -29 dBm) agreed at once to a window of 64. UDP to it, 80 Mb/s
offered, 4 s each, rate control on; acknowledged frames only:

| `ampdutx` | Mb/s | frames sent again |
|---|---|---|
| 0 | 25.1, 24.9 | |
| 4 | 42.0 | 7 % |
| 8 | 45.1 | 11 % |
| 16 | 46.8, 46.1 | 14, 8 % |
| 32 | 49.1 | 6 % |

20 s at 32 with 55 Mb/s offered: 43.5, 46.3, 47.4, 47.4 Mb/s, no transmit timeout.
1440 of 1440 pings of 1400 octets, sent 24 at a time, were answered, so the station
can read the frames.

Open: **some frames reach the phone's IP layer twice.** With `ampdutx` 32 it answered
34 and 39 of 400 pings twice under load, without A-MPDUs none. `tcpdump` on
`bnw0` shows one request, with one sequence number, and two replies with different IP
ids. It happens when the Block Ack did not reach us and the driver sent the frames again,
which it must, but only in a part of those cases (`ampdutx` 1: 144 sent again, 13
doubles), at MCS 3 as at MCS 7. The station should drop them by their sequence
number. The phone keeps the order (720 pings, no step back), so it does use the window.
Why they get through is not known. TCP copes with it. An idea: ask with a Block Ack Request what
arrived before sending again. Also not known: why 3 % of the Block Acks are missed
in bulk traffic and 5 to 13 % in the ping test.

Not measured yet: TCP.

#102 starts with `ampdutx` 32. It is built, and the running #101 accepts the file
(`spupdate check`). It is meant to be the first update through the page.
