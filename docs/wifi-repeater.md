# Wi-Fi repeater

![Repeater](../images/network.svg)

State on 26 December 2026: written. #105 is in flash, starts, and has `bnw1`.
Step 1 of the test below is done: the normal access point works as before (phone
connected, UDP to it 46.3, 49.2 and 50.1 Mb/s in three runs of 4 s, no transmit
timeout). The repeater
connects and transmits, see Results; a phone has
Internet through it.

## Can the chip do both roles?

Read from the microcode in use (ucode30 784.2), not measured:

- A data frame to our own address is acknowledged without a look at the access
  point bit.
- Group frames are passed up when their BSSID is the one in the address filter,
  in either mode. So the filter holds the BSSID of the other network; frames of
  our own stations are addressed to us and do not need it.
- In access point mode the clock is not taken from beacons. The other network's
  beacons still come up. We do not sleep as a station, so nothing needs that
  clock.
- Both roles have one address, because the filter has only one for "ours".

## How it is done

- `bnw0` is the station, `bnw1` the access point, in one bridge with the LAN.
  Two `ieee80211com` structures share the ring, the keys and the radio.
- `bnw1` is on the air only while `bnw0` is associated, and on its channel. It
  goes off while `bnw0` scans.
- Received frames go to one of the two by direction, type and sender
  (`bnw_rx_ic()`).
- Group keys of `bnw1` use a key slot above 3. Slots 0-3 are where the chip
  looks for the group keys of the other network.
- `WIFI_MODE=repeater` in `router.conf`, or Wi-Fi → Λειτουργία in the page.

## Known limits

- One radio: about half the speed.
- If the other network is lost, so is our Wi-Fi: the page is then reached by
  cable only.
- The other network must be WPA2 on channels 1 to 11, with other addresses than
  192.168.1.x.

## Test on the router

1. With the cable and the serial console: #104 starts, `bnw1` exists, and the
   normal access point works as before.
2. Repeater on: `bnw0` associates, "on the air" in the log, `bnw1` visible.
3. A phone joins `bnw1`, gets an address and has Internet.
4. Speed; then half an hour without a transmit timeout.
5. The other network off and on: `bnw1` comes back.

## Results

- 25 December 2026, #104, repeater switched on in the page: `bnw0` found only
  networks on channel 6. The channel set while it was the access point stayed
  set. `ifconfig bnw0 -chan` by hand: 14 or more networks on channels 1 to 11.
  Fixed in `rc.router` for the next version. In #104 it happens only when
  changing over from the access point without a restart.
- Same day, second try with the right name: `bnw0` was left down after saving
  the settings again, so every scan of wpa_supplicant failed. `ifconfig bnw0 up`
  by hand; fixed in `rc.router` for the next version. The cause in the order of
  the steps is not pinned down.
- Then both roles worked at once: `bnw0` associated with WPA2 on channel 11,
  "bnw1: on the air, channel 11", a computer next to it sees the network of
  `bnw1` with WPA2, and the router reaches the Internet through `bnw0` (4 of 4
  pings). The other network has 192.168.1.x too, with its gateway at .254; the
  two /25 routes of `dhcpcd-hook` cover that.
- A phone on `bnw1`: WPA2, 802.11n, an address, Internet. UDP from the cable to
  the phone, so only the hop through `bnw1`: 14.9, 13.4 and 20.5 Mb/s in runs of
  4 s, against 46 to 50 as a plain access point on channel 6. Channel 11 has
  five or more other networks here; whether that alone explains it is not known.
  No transmit timeout.
- Frames sent by `bnw1` were counted on `bnw0`. Fixed for #105.
- #105 (26 December) has the three fixes and is in flash. After the restart the
  repeater came up by itself: `bnw0` got its address and `bnw1` was on the air
  on channel 11, with nothing done by hand.
- #105: a phone has Internet through the repeater after the restart too.
- The phone answered 6 of 6 pings from the cable, but some minutes later
  none of 60 and none of 10. Not known yet whether it was asleep, had left, or
  whether frames for a sleeping station get lost next to the station role.
  Later the same day `bnw1` had received nothing for some 12 minutes; when the
  phone was used again it was back on `bnw1` (14 of 15 pings), without a restart
  of the router. So reception was not stuck. The phone had left for another
  network by itself and was put back by hand. Why it left is not known: it knows
  the home network too and may simply have preferred it. Back on `bnw1`, 58 of
  60 pings in a minute, 278 ms on average.
- Sleeping phone, screen off, automatic joining of the home network off: one
  ping every 5 s for 8 minutes, 96 of 96 answered, 331 ms on average, 943 at
  most. Frames for a sleeping station get through next to the station role.
- The page adds received and transmitted errors of an interface, so its "err"
  says nothing about loss on the air by itself. `bnw1` is reported without a
  link although it is on the air; only the number in the status is wrong.
- Loss and return of the home network, #105: **failed**. The dhcpcd of the WAN
  port was never stopped (`dhcpcd -x` without a name does not find a dhcpcd that
  was started for one interface). With a cable in the WAN port, that one got its
  address again (192.168.2.x), after which the clients had no Internet through
  the router while NAT was still on `bnw0`. Client mode has the same fault.
  `rc.router` now stops them by name: #106, built and tested on the computer, not
  in flash. Until then: no cable in the WAN port while the repeater is on.
- In that test the status showed `bnw0` with a link in every sample, so it is not
  shown that the Wi-Fi of the other router really went away.
- #105, WAN cable pulled out while the router was starting: for about five
  minutes the clients could ping 1.1.1.1 through the repeater, but TCP and most
  DNS failed, also from the router itself; then it went away. Routes and the NAT
  table looked right. **Cause not known.** A capture was not running while it
  failed.
- #105 started with nothing in the WAN port: Internet through the repeater 20 s
  after the page answered; then one TCP connection and one ping every 2.2 s for
  five minutes, side by side with the home network itself: 124 and 127 of 137
  through the repeater (most of the misses in the first 30 s), 136 and 132
  directly.
- **Open fault, #105: "connected, no Internet"**, narrowed down on 26 December.
  TCP and UDP answers stop for seconds to minutes while pings pass.
  - Our requests arrive: with a TTL of 3 TCP and UDP probes were answered from
    behind the home router 30 and 29 times out of 30, while ordinary
    connections failed.
  - Not NAT, not the provider: a computer in the home Wi-Fi sent UDP and ICMP
    straight to `bnw0`, same size, 80 per second, six times in turn
    (`tools/uplink_udp_icmp.py`). About all of the ICMP arrived, 0 to 15 % of
    the UDP.
  - Not the repeater: the same with `WIFI_MODE=client`. There all UDP of the
    first 1.5 s after joining arrived, later nearly none.
  - The receive error counter of `bnw0` does not move. It does not count
    duplicates and replays, so those are not excluded.
  - Cause, measured with #107 (`hw.bnw0.starx`, 734 UDP and 739 ICMP frames
    sent): the fast frames do not get through the air. Received at 6 Mb/s
    376, 9: 74, 12: 55, 18: 9, 24: 5, 36: 3, 48 and 54: **none**. Dropped by
    us: 18 duplicates, 0 replays, 0 without key. ICMP is what the access
    point sends slowly.
  - `WIFI_UPRATE=24` ("Έως 24 Mb/s") helps, but is **not a cure**: more UDP
    arrives, then connections still failed 11 of 19 times in 34 s.
  - Even at 6 Mb/s 62 % of the frames were repeats, at -50 to -69 dBm, which
    should do for 54 Mb/s. The receiver itself manages high rates: up to
    MCS 7 was received from the phone in access point mode, on channel 6.
    Next: is it channel 11 (noise -76 dBm there, seen by the computer)?
    A neighbour's network on 11 is received at -48 dBm, the home network at
    -60 dBm. Channel 1 looks best: only weaker networks, the next strong one
    is on 8. Try the home network there.
  - The channel of the home network cannot be changed here. #108 (in flash)
    adds the limits 12 and 11 Mb/s; 11 is 802.11b only.
  - `WIFI_UPRATE=12`, one minute at a light load: TCP 7 of 13, DNS 3 of 13,
    ping 11 of 13, web page 5 of 13. Not a cure. All 26 data frames received at 6 and
    12 Mb/s but six were repeats.
  - `WIFI_UPRATE=11`, one minute at a light load: TCP 5 of 11, DNS 1 of 11,
    ping 11 of 11, web page 3 of 11. Not a cure either. Frames at 12, 18 and
    24 Mb/s still arrive, so the limit does not keep everything at 802.11b rates.
  - **Hang, #108, twice:** the router stopped answering, also on the LAN, right
    after a change of the Wi-Fi settings in the panel while it was associated
    (limit 12 to 11; then another uplink network). Both times the settings had been
    saved, and after a power cycle it started with them. So the restart of the
    Wi-Fi is at fault, not the value 11. Cause not found; there is no console output.
  - **Phone hotspot as the uplink, #108, no limit:** channel 1, about -15 dBm,
    same one-minute test: TCP, DNS, ping and web page 30 of 30 each. Nearly all
    frames come at 54 Mb/s. One download of 5 MB over the cable: 12 Mb/s. So NAT,
    DNS and the repeater mode work; the stall belongs to the reception from the home
    network. That differs in channel (11), signal (about -60 dBm) and access point;
    which of them matters is not known yet.
  - The same with the phone farther away, about -40 dBm: again 30 of 30 each,
    5 MB at 11 Mb/s, nearly all at 54 Mb/s. Still 20 dB more than from the home
    network, so weak signal is not ruled out.
  - The same with the phone in the farthest room, about -58 dBm: TCP 29, DNS 28, ping
    26, web page 28 of 29, but the 5 MB download fell to 0.3 Mb/s (515 kB in 15 s). In that
    minute nearly all frames came at 1 and 2 Mb/s, and two thirds of them were
    repeats. At -40 dBm the same phone came at 54 Mb/s. So the receiver is
    poor at a level that is normal for a home, also on channel 1 and with
    another access point: the main suspect is now the setup of the receiver in
    our driver (gain control), not channel 11.
  - Found in the code: `b43_nphy_gain_ctl_workarounds_rev7()` of Linux, which
    our driver uses, is empty ("TODO"), so the receive gain control of our PHY
    (revision 17) is never set up. brcmsmac does it. Not yet proven to be the
    cause; brcmsmac's values are for other radio revisions than our 14.
  - #109: `hw.bnw0.rxgain` 0 = as
    before, 1 and 2 = the two sets of brcmsmac, `hw.bnw0.rxgainregs` shows what is
    in the chip; dashboard tools `rxgain` (target 0 to 2) and `klog` (dmesg). It
    starts with 0. A panic, a kernel trap or 20 s of stuck soft interrupts now
    restarts the router, and the message should still be in dmesg after it (depends
    on CFE leaving the end of the RAM alone, not tested).
  - #109 in flash, started. Values the chip has without any set (rxgain 0):
    1c 0c60, 32 0c60, 2b/41 00b4, 37/2ad 0072, 38/2ae 0018, 280/283 3636, 289 0000,
    300/301 0145, lna1 9,15,20,24, lna2 -2,7,11,15, tia all 5. Networks in a scan
    (two rounds): set 0 7 and 7, set 1 4 and 6. So set 1 hears fewer weak beacons, not
    more; what it does to fast frames is not measured. Set 2 of #109 does not count: it wrote
    0xe8 to 0x2c/0x42 instead of 0x2b/0x41 (my error, also in its test).
  - #110: set 2 corrected;
    `hw.bnw0.rxset` and tool `rxset` change single values while it runs, for
    example `283=3640,t0.8=9`; only the places that rxgain 0 restores.
  - **#110 in flash: do not run the tools `radio`, `rxgain` or `rxset` on it.** The
    router restarts, also with set 0. Left alone it runs. New in #110 was
    reading PHY registers 0x27 and 0x3d; #109 did the same without them and ran, so
    they are most likely a bus error like the others in `wifi-11n.md`. (The
    restart by itself after a panic works.) The message was lost: the message buffer does not
    survive a restart, not even an ordinary one.
  - #111 (in flash since 2026-12-26): without those two
    registers; the end of the message buffer is kept at three places in RAM
    and shown in dmesg as "before>" (`klog`). Whether CFE leaves them alone shows
    after the first restart from #111.
  - #111 on the router: `radio` and `rxgain` 0, 1, 2 (six changes) ran without a
    restart, so 0x27/0x3d were the difference. The values read back as intended.
    Networks per scan: set 0 7 and 6, set 1 6 and 6, set 2 6 and 6; signals within
    a few dB. The networks heard also vary between scans with one set, so
    beacons do not tell the sets apart. Fast data frames at about -58 dBm are still to be measured.
  - The kept messages do NOT survive: after a reboot from #111 all three places
    showed "none". Where they are lost (reset, CFE or our loader) is not known.
  - **First thing that helps: PHY 0x2c/0x42 (clip 1 threshold) at ffff instead of
    404e.** Phone hotspot, channel 6, -48 to -55 dBm, #111, changed live with
    `rxset`, download through the repeater, Mb/s per run of 8 to 12 s:

    | setting | Mb/s |
    |---|---|
    | as it was (404e) | 1.49 0.77 0.64 1.69 0.47 0.95 1.43 |
    | set 1 | 1.77 1.54 |
    | set 2 | 0.49 0.12 |
    | 2c/42 = 2027 | 0.29 1.13 |
    | 2c/42 = 7f7f | 2.46 0.27 1.74 |
    | **2c/42 = ffff** | 2.74 3.80 2.05 |
    | ffff and 300/301 = 17f | 3.92 1.65 |
    | ffff and 2b/41 = ffff | 3.29 |
    | 300/301 = 152 | 2.10 |
    | 2b/41 = e8 | 1.95 |

    With ffff more frames arrive at 36 Mb/s and fewer are repeats (941 of 3106
    against 689 of 733 in neighbouring runs); rxdbm shows -60 instead of
    -50 to -55, so the receiver stays in another gain state. Likely reading: the
    gain it goes to after a clip is wrong. Not proven, and ffff is probably not the
    final value: with a strong signal (phone near) it is NOT tested.
    Small connections for 60 s: ffff 30/30 each; 404e tcp 30, dns 28, ping
    29, page 30 of 30.
    For about 36 s, three runs in a row (two with ffff, one with 404e), nothing came
    through; the association stayed and it came back by itself. Cause unknown.
  - The same with the phone 2 to 3 m away (rxdbm -49 with 404e, -59 with ffff; so rxdbm
    depends on the setting): ffff 7.87, 4.85, 2.65 Mb/s, mostly 36 and 48 Mb/s frames
    with 20 to 40% repeats; 404e 0.41, 0.10, 0 Mb/s, nearly all repeats. The runs
    get slower with time in both; cause unknown. The setting survives a scan.
    With the phone right beside the router it is not tested.
  - #112 (in flash since 2026-12-26): ffff is set 3 and on from the
    start; `rxgain` 0 goes back to 404e.
  - #112 on the router: joined the hotspot by itself within 27 s of the start, set 3
    on (2c/42 = ffff). Phone 2 to 3 m away, downloads of 8 s, sets in turn 3 0 3 0 3:
    9.37, 0.21, 4.46, 0.39, 3.85 Mb/s. One download before them 7.9 Mb/s; the
    Mac's own Wi-Fi (another line) got 8.6 from the same server. Small
    connections for 60 s: 30/30 each. Set 3 is slower right after set 0 than before it;
    perhaps the phone's rate control, not examined.
    speed.cloudflare.com answers 429 after many downloads: use another server.
  - Not tested yet with #112: home network (channel 11), phone right beside the
    router, change of the uplink while connected (hung #108).
  - **"Connected, no Internet", second cause:** the phone's hotspot went away and
    #112 stayed "associated" for almost 3 hours: no frame from it any more (the
    receive counters stood still), the DHCP lease expired, and it never looked
    for a network again. The driver never called `ieee80211_beacon_miss()`. In that
    state the scan list shows only the lost network, so another one
    cannot be picked. Saving the Wi-Fi settings again got it searching.
  - #112 ran 3.8 hours without a restart. Saving the Wi-Fi settings while it believed
    itself associated did not hang it (once; nothing was being received).
  - #113 (in flash since 2026-12-26, starts; this part not tested on the router yet): after 5 s without a frame from the
    access point it sends probe requests, after 9 s it leaves and scans again.
    The computer tests do not cover this part; to test: switch the hotspot off and on.
  - **Home network with #113 (channel 11, rxdbm -63, set 3): the fault is still there.**
    One minute: TCP 11, DNS 1, ping 5, web page 6 of 14; three downloads 16 kB, 0, 0 in
    8 s. The router's own pings pass (home router 5 of 5 in 3 ms, 1.1.1.1 23 of 25), and
    36 of 40 from the computer. So the receive gain was a real fault, but not
    the one of the home network, or not the only one.
  - All sets in turn during a download: nothing or a few frames at 5.5 and 11 Mb/s with 0, 1, 2, 3,
    1 or 2 with ffff, and 3 with 300/301=17f and 2b/41=ffff. Not one OFDM frame arrived,
    and in the bad moments not even repeats at low rates, unlike with the
    phone. No 802.11n frames either (htstats rx 0).
  - #114 (built, never written, replaced by #115): `hw.bnw0.ucstat`, the counters of the
    microcode (bad FCS, bad PLCP, frames begun, RTS for us, ...), in the tool `radio`,
    to see whether the missing frames are heard at all; tool `wmm` 0 or 1 to
    associate without WMM.
  - **Our own network went off the air** after the home network was set (#113: "bnw1:
    on the air", then at once "off the air"), with the uplink up. When the station is
    associated before the access point starts, `bnw_ap_newstate()` for SCAN ran
    the one for RUN inside itself and then switched it off. #115
    (in flash since 2026-12-26) corrects it, with
    `tools/test_apstate.py`, which fails with the old code; it includes #114.
  - #115 on the router: joined the home network 7 s after the start, and `bnw1` stays on the
    air also when the station is there first (settings saved three times while
    connected; no hang).
  - What the microcode counts at home (`ucstat`), 9 s each:

    | | glitch | frames for us | RTS for us | ACKs for us | no answer |
    |---|---|---|---|---|---|
    | idle | 3814 | 0 | 0 | 8 | 60 |
    | 40 pings a second | 19725 | 65 | 0 | 285 | 120 |
    | 40 DNS questions a second | 21944 | 1 | 0 | 357 | 139 |
    | pings again | 20734 | 0 | 0 | 228 | 490 |
    | DNS again | 21009 | 0 | 0 | 360 | 134 |

    **Our requests reach the home router** (it acknowledges nearly all), but
    after 2 to 4 s no answer from the Internet arrives any more, pings included
    (28 of 40 in the first second, then 0; `tools/uplink_flood.py`). Bad FCS and bad PLCP
    do not rise; false detections ("glitch") are five times the idle value.
    In the same silence the home router answered our ARP request in 4 ms.
  - Excluded: ARP and the equal addresses on both sides (192.168.1.x), WMM (the same with
    `wmm` 0), OFDM alone (the same with the limit 11), the receive gain sets.
    What data comes from the home router comes at 1 to 11 Mb/s, never OFDM.
  - Glitches per second, idle: set 3 1111 and 662, set 0 3350 and 2035, set 1 1803, set 2
    3901; so set 3 stays.
  - Two readings left: the home router sends the answers in a way our receiver only
    sees as noise, or it does not send them. Next: the Speedport 1 to 2 m from
    the home router, which tells a weak link from a fault that does not depend on it.
  - 2026-12-27, Speedport moved: once the LAN lost IPv4 completely (ping and panel, from two
    addresses of the Mac; IPv6 link-local still answered). After a power cycle it
    was reachable, with no uplink joined. Cause open; suspected: the /24 route of an
    uplink with the addresses of the LAN, with the two /25 routes of `dhcpcd-hook`
    missing. The state of the uplink at that time was not seen.
  - The network chosen as uplink there is on 5 GHz only (channel 36, seen by the Mac),
    which the BCM43217 cannot receive: it never joins. The panel only says that it is searching; it
    should say that the network is not in range on 2.4 GHz. The test close to the
    access point is still to be done.
  - 2026-12-27, access point (OpenWrt, MT7603, 2.4 GHz channel 11, WPA2) right beside the
    Speedport, #115: joined by itself, address 192.168.2.158, no clash. One minute with
    receive gain set 3: TCP 30/30, DNS 30/30, ping 29/30, page 30/30. But slow:

    | set | Mb/s (one 8 s download each) | bad FCS in 8.5 s | rate of most frames |
    |---|---|---|---|
    | 0 | 5.41, 6.41, 7.47, 7.16 | 67, 21, 27, 40 | 54 |
    | 3 (default) | 0.00, 0.29, 0.69, 0.77 | 342, 1422, 1798, 3033 | 5.5 and 6 |
    | 1 | 3.13 | 1268 | 54 |

    **Set 3 is wrong for a strong signal** (`rxdbm` -20 with set 0): its thresholds are at the
    maximum, so probably the gain is not reduced and the receiver saturates. For
    the hotspot set 3 was better. So no fixed set is right for all: choose
    by signal strength or by the share of bad frames (for #116).
  - No HT frames arrived from this access point either.
  - This access point is itself a client of the home network, on the same channel, from the same
    place: 52 to 144 Mbit/s at about -70 dBm. So the home access point sends well,
    and the fault with it is on our side, probably in the receiver.
  - Same place, gain set 0: a phone on the Wi-Fi of the Speedport has Internet through both
    hops (user's check). **The repeater works.**
  - #116 (in flash since 2026-12-27): `bnw_rxgain_auto()` takes set 0 for a
    near access point and set 3 below -38 dBm; with set 3 it looks at the signal
    again every 60 s, back to set 0 from -33 dBm. The limits are an estimate between two
    measured places (-20 to -25 and about -50 dBm). `rxgain` 4 = automatic (default).
  - #116 beside the OpenWrt: joined by itself after the restart, set 0 (-21 dBm), 4.73, 5.80,
    6.47 Mb/s, all of 120 checks good, no 802.11n frames received. The far case of the
    automatic choice has only been run on the computer.
  - The change from one uplink network to another did not hang the router when it
    was not associated (once).
- **Fault, #105: the network search on the page ends the uplink**, and it did not
  come back within 10 minutes; after a restart it did. `ifconfig list scan`
  starts a scan, which leaves the network. #107 answers with the known
  networks instead (tried: the uplink stays up and the list is complete). Why it did not join again is open.
- An air capture with the computer does not work on macOS 27: tcpdump in
  monitor mode gets no frames, `airportd sniff` writes no file.
- Not tried yet: speed through both hops, saving the Wi-Fi settings again,
  loss and return of the other network with #106.

## Noise: does a less sensitive receiver help? (2026-12-27, #119)

- brcmsmac has only the constants of Broadcom's adaptation (`NPHY_NOISE_*`); the code that
  used them is not in the open source. We would have to write it.
- The thresholds are 0x280, 0x283 (20 MHz: brcmsmac sets 0x40 for radio 2057 rev 6, we have
  0x36) and 0x289 for 802.11b (brcmsmac 0x46, we have 0). 0x27d is not in `rxset`.
- Measured beside the OpenWrt (-21 dBm), live with `rxset`, nothing written to flash:
  - 0x289 = 0 against 0x46, 12 pairs in changing order: other networks' frames 48.9 and
    44.8 a second, false detections 279 and 272, 0x46 ahead in 7 of 12. **No
    difference.** The first runs seemed to show three times more frames; that was chance,
    the traffic around changes that much between two samples.
  - 0x280/0x283 from 0x10 to 0xa0: nothing beyond the same scatter. Only 0x283 = 0xff
    seems to lower everything, frames too (one or two samples).
- 180 to 570 false detections a second here, against about 2300 with the home network under
  load. So this place cannot tell whether adaptation helps.
- Next: the same values while joined to the home network with `tools/uplink_flood.py`,
  still with `rxset`, before any code. If no value brings the answers back, noise
  adaptation is not the cure.
- 2026-12-27, stopped here: the home network was not saved in the panel (two tries, no fault of the
  router: the first saved the old name again, the second never reached it). To continue:
  save it under Wi-Fi, then sweep 0x280, 0x283 and 0x289.
- Panel, to do: "Αποθηκεύτηκε" stays on the page after later changes to the form and misleads.

## Home network: not noise, but UDP and TCP against ping (2026-12-27, #119)

- Joined to the home network (channel 11, -63 dBm). Six receiver settings in turn, about three rounds:
  none of them mattered. Noise adaptation is not the cure.
- At the same time, over the same link: ping 314 of 320 answered, DNS 2 of 160
  (`tools/uplink_probe.py`). NTP is lost like DNS, ping to the same servers passes,
  1000-byte pings too. Two downloads: 0 kB. The computer on the OpenWrt, a client of
  the same home network, gets 80 of 80 of each kind.
- `sniff` on `bnw0`: 80 questions out, 3 answers in. So they do not get lost in our NAT. The home router
  acknowledges what we send, and bad FCS does not rise with the loss.
- The deciding test: UDP and ping of nearly the same size (UDP length 61 and 62), sent in turn from the computer on
  the OpenWrt to the address of the Speedport, through the home access point, no NAT of ours: for
  3 s all pings arrived and 2 UDP packets; later nearly all of both.
- The lost ones leave no repeats either: of the data frames that came at 18 Mb/s hardly one was a repeat.
- A limit of 12 or 24 Mb/s in the association did not help (DNS 250 of 720 and 37 of 720).
- Reading, **not proven**: the home router sends UDP and TCP to us another way than ping (perhaps its
  accelerated path). A difference between us and the OpenWrt: `bnw0` joined as an
  802.11g station, because net80211 put no HT element into the association request.
- #120 (built, not written): `bnw0` joins as an 802.11n station (20 MHz, one stream, CCMP
  only) and receives A-MPDUs; what we send stays 802.11g. A limit
  under "Ταχύτητα λήψης" switches it off again, for comparing. Computer tests pass,
  with a new case in `tools/test_ht.py`; nothing tried on the air yet.
- The panel now clears "Αποθηκεύτηκε" as soon as the Wi-Fi form is changed (#120).

### #120 on the router: 802.11n works, the fault stays (2026-12-27)

- #120 in flash, starts, joins the home network as an 802.11n station; frames at MCS 0 to 4
  arrive, 45 of 45 in many seconds. DNS in blocks of 240: 125, 0, 109, 163, 10, 104;
  ping 226 to 240. Two downloads: 0 kB. So 802.11g was not the cause.
- Second by second: ping comes at MCS 0 without RTS nearly always. DNS comes at changing
  rates: MCS 3 and 4 with an RTS before each frame, 2, 5.5 and 11 Mb/s. Then nothing at all
  for 3 to 10 s, while the home router acknowledges every question.
- In the silence with 802.11n: 2000 to 2700 false detections a second instead of 400 to 1000, but no
  more frames begun, bad PLCP or bad FCS. In the silence with the limit 11: 730 to 950
  against 350 to 650. Reading, not proven: the answers are sent, in a form
  whose header our receiver does not take.
- The home router does not keep to what we announce: with the limit 11 it sent 6 to 36 Mb/s,
  and before #120 a few frames at MCS 7 and 9 to 11 were counted without any 802.11n of ours.
- It announces LDPC, short guard interval and STBC (0x51ed), 20 MHz. brcmsmac announces for its
  N-PHY two streams and short guard interval, and has STBC reception in its code; LDPC is not there.
- #121 (in flash since 2026-12-27): tool `stacap`, 0x and the HT capabilities we announce,
  from the next association on: 0x000c as in #120, 0x20 short guard interval, 0x100 STBC,
  0x10000 two streams, 0x20000 no short 802.11b preamble. The end of `htstats` counts received frames
  with short guard interval, STBC, LDPC, 40 MHz, short preamble.
  To try in turn: 0x1012c, 0x1002c, 0x2000c, 0x0 (one stream by SM power save).

### #121: the home router holds back the normal queue (2026-12-27)

- Announcing 0x1012c (two streams, short guard interval, STBC): the home router uses it at once. 817 STBC frames
  and some 840 at MCS 8 to 13 received so far. So the chip and driver receive STBC and two
  streams. No LDPC and no 40 MHz frame was ever counted. The silences stay.
- 0x3012c (no short preamble): 183 and 194 of 240 DNS and the first 200 kB of a download, but
  that was chance. Alternating with 0x1012c, 12 s each: 36 % against 35 % answered (one phase
  left out, because the two logs changed over in it).
- **The queue decides** (`tools/uplink_queues.py`: the same UDP, sent together with four priorities
  from the computer on the OpenWrt, seen with `sniff` on `bnw0`). DSCP bytes 0xa0 and 0xc0 (video, voice) arrive nearly all,
  about 10 in every 2 s. 0x00 and 0x20 (normal, background) stop together, once for 12 s. Afterwards 26
  background packets came in 2 s, more than were sent in that time: they had been waiting.
- At the same time the OpenWrt, on the same access point, loses nothing with normal priority. So the home router holds or
  drops the normal and background queues for us alone. This corrects the reading above that
  the answers are sent in a form we cannot receive; the false detections are not explained.
- Not the double role: with `bnw1` off, 714 of 1200 answered, with 0 to 5 in some 2 s; with it on 439 of 1200.
  One run each, too few to say whether it makes it worse.
- Our side, by reading the code: no U-APSD in the WMM element, no power save bit in what the station sends while associated.
- Open: why. Candidates: it takes us for asleep, its airtime sharing between stations, or it gives up after failed
  frames. To tell them apart: a monitor interface on the OpenWrt beside the Speedport (needs the
  user's yes), or a build that reads our bit in the TIM of its beacons.
- `stacap` is 0x000c again after each restart. If kept, 0x1012c should become the default.

### Heard from outside: weak OFDM frames do not get through to us (2026-12-27, #121)

With the user's yes, a monitor interface on the OpenWrt beside the Speedport (tcpdump-mini and `mon0`,
both removed afterwards; packages, settings and interfaces compared: identical).

- The beacons of the home router never announce waiting frames (TIM empty, 307 beacons), and the
  Speedport never sends the power save bit. So it does not take us for asleep.
- In the silences the home router sends up to 1770 RTS a second to us and gets no CTS. After giving up it sends
  Block Ack Requests, some 13 to 25 a second. Ping (MCS 0) and the voice queue come without RTS. The false
  detections of our receiver are about as many as these RTS.
- Which RTS we answer (`tools/air_rts.py`), signal as heard by the OpenWrt, not by us:
  - 802.11b rates: about 65 to 80 % in the good phases.
  - OFDM 6, 12, 24 Mb/s: in one run 74 % at -66/-65 dBm, 3 % at -70, 0 of 11000 from -80 to -71 but for 3; in another
    17 % at -66, 8 % at -68, 4 of 19800 at -70, 0 of 45000 from -78 to -71.
  - In a good second the RTS at 24 Mb/s came at -65 dBm and we answered within 20 us.
- So the home router's signal changes by some 8 to 10 dB (another antenna or less power; not
  known which), and below a sharp limit **our receiver takes no OFDM frame, but still 802.11b**.
  `rxdbm` (-63) shows only the frames that did arrive, so it looks better than it is. Expected of
  such a chip at 6 Mb/s: about -90 dBm.
- Gain sets 0 to 3 and 0x280/0x283 from 0x1a to 0x40 do not move the limit.
- Not explained: phases with 102 of 102 DNS answers while thousands of RTS stay unanswered; probably
  the home router then sends without RTS.
- Next: the receive path of the driver for OFDM (gain tables, both chains, radio 2057 rev 14 values)
  against what the stock driver sets. Until then use a near uplink: with the OpenWrt it works.

### The cause in the driver: Linux never set up this receiver (2026-12-27, #122 built)

`b43_nphy_gain_ctl_workarounds_rev7()` of Linux is an empty TODO, so our receiver ran with what
the chip has after reset. The vendor driver has a routine for exactly this chip (PHY 17, radio
2057 rev 14). `tools/phy_emu.py` runs the vendor code, and ours, on a model of the registers,
and the two final states were compared:

- Check of the method: where Linux does have values for this radio (filter table, power amplifier
  registers, tables) both give the same. The radio's initial values are the same (17 of 17).
- Missing in ours: the OFDM carrier sense thresholds 0x1d6 and 0x1da (0xde), low and medium clip
  gains 0x37, 0x2ad, 0x38, 0x2ae, 0x36, 0x2ac, the switch loss 0x169 (by the SROM's isolation, 4
  here), 0x2b, 0x41, 0x280, 0x283, 0x289, 0x300, 0x301, 0x323, 0x308, 0x30a, 0x9f, 0x1df, 0x1e1,
  the LNA and TIA gain tables, the gain update sequence, four entries of table 16.
- The thresholds are for OFDM only, which fits: weak OFDM frames lost, 802.11b received. That
  they are the cause is **not shown yet**; it needs #122 on the router.
- #122: `rxgain 5` does all of this and is the default. Sets 0 to 4 are still there. The registers that
  the vendor only writes are not read back (reading some stops the kernel), so 0 to 4 are only
  pure after a restart with nothing set to 5: compare with #121.
- After the change all receive registers are equal. Left out: auxiliary ADC (table 8, 0xa6, 0xa7), CCK
  transmit filter, noise variance of single tones by channel, a longer TX to RX delay (0x46) that
  belongs to a microcode flag.

### #122 on the router: the fault is still there (2026-12-27)

Written through the panel with the user's yes, starts, joins the home network, `rxgain` 5 in the chip (1d6, 1da: low
byte de). Same place, home router -59 and -65 dBm on the two chains.

- Ping 239, 240, 240 of 240; DNS 127, 134, 5 of 240; downloads of 8 s: 0, 0, 0, 65 kB. No better than #121.
- Nothing in `rxset` decides it (clip thresholds at the maximum, carrier sense b0 and f0, 280/283 at 36, old
  clip gains): the same setting gives 75 and 24, or 28 and 96, of 102. It comes in waves of seconds.
- Joined as 802.11b only (limit 11): DNS 26, 9, 44 of 240, and the home router sends OFDM at 6 Mb/s
  all the same.
- What did change: `rts-me` was 0 in the silences before. Now some samples of about 1.2 s have 82 to 346 RTS,
  nearly all answered with CTS, and still 0 to 9 data frames. In others there are hardly any RTS. False
  detections 2400 to 3400 per sample in the silences, 450 to 1000 in the good times.
- So the missing receiver setup was a real gap, but **not the cause, or not the only one**. The
  static receive registers are now those of the vendor driver. What it has beyond that: noise and
  interference adaptation while running, and noise variance of single tones.
- Not separated yet: a weak or disturbed link from a fault with this router. The OpenWrt beside the
  Speedport sends on the same channel 11. Next: the Speedport 1 to 2 m from the home router and
  away from the OpenWrt, same measurements.

Second place, farther than 1 to 2 m from the home router, distance not measured (2026-12-27, #122, set 5; the router was not switched off):

- Two runs of `ab2`: DNS 218, 232, 187 and 179, 201, 174 of 240; ping 236, 240, 212 and 222, 227, 217. Three downloads:
  327, 212, 212 kB in 8 s, 0.2 to 0.3 Mb/s. Better than 127, 134, 5 before, far from good.
- The signal did not rise: rxdbm still -53 to -71, the best chain changing from frame to frame. This fits the
  distance, so it says nothing about a fault of the receiver. The test at 1 to 2 m is still to be done.

### #123: how our own frames end (2026-12-27)

- The user cannot move the router, so the test at 1 to 2 m is dropped. Measured at the second place:
  - Sets 5, 3, 0 in turn, four rounds of 3.8 s: 329 of 452, **443 of 443**, 398 of 441. The repeat with 6.6 s:
    set 5 94, 68, 108, 192 of 192, set 3 0, 63, 167, 156. **So the first result was chance**; no set is better.
  - Announcing 0x1012c: DNS 146, 104, 141 of 240, four downloads 0 kB. With 0x000c after it: 66, 54, 237, four
    downloads 524, 16, 0, 0 kB. No gain; 0x000c stays.
- The hint is in the samples with #122: 346 RTS for us, 345 CTS sent, 9 data frames. Either the home router
  does not take our CTS, or we miss what follows it.
- The vendor driver for PHY 17 (seen in the emulator, `wlc_phy_workarounds_nphy`) does two things on the transmit side
  that Linux does not:
  - TX to RX sequence, first delay 0x46 instead of 8. It lies between "external amplifier off" and "internal amplifier off",
    so the internal one, which this board uses, stays on longer. Host flag 5 bit 0x1000 goes with
    it; our microcode does not test that bit.
  - Host flag 4 bit 0x80, 802.11b from one antenna only, when boardflags2 has 0x1000. Ours is 0x9800, so it applies.
  - A third, host flag 5 bit 0x100, saves power in the converters and is left out.
- Idea, **not proven**: the end of our frames is cut, so CTS and ACK in OFDM are not understood. Against it: the OpenWrt
  heard some of our CTS well, and near it the link works.
- #123: both on by default; `hw.bnw0.txset` and the tool `txset` 0 to 3 (1 = longer, 2 = one antenna) switch
  them while running. To do after writing: 0 and 3 in turn, at least 8 phases each, counting data frames after
  each CTS, not only DNS.

Written with the user's yes on 2026-12-27; starts, joins, `txset` 3. **It does not cure the fault.** Second place, 3 and 0 in turn,
20 phases of 4.6 s in two runs, order reversed in the second:

| | DNS answered | data frames for us | CTS we sent |
|---|---|---|---|
| `txset` 3 (as the vendor) | 586 of 1388 | 638 | 3900 |
| `txset` 0 (as Linux) | 488 of 1388 | 517 | 2288 |

- Single phases go from 14 to 115 of 139 with either, so the difference means nothing. 3 stays, being the vendor's.
- Downloads of 6 s in turn: with 3: 0, 0, 3915 kB; with 0: 557, 0, 0, 0 kB. So in a good moment the link carries
  5 Mb/s.
- Far more CTS than data frames in both cases. Not known: whether the home router sends data after our CTS and we miss
  it, or does not hear the CTS. An air capture on the OpenWrt answers this (needs the user's yes): share
  of our CTS followed by data, and at which rate.
- Correction: the "200 kB" noted for some downloads was the HTTP status 200 in the output of the script, not a size. The
  numbers above are corrected.
