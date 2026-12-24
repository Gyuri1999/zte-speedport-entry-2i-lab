# 802.11n: plan and state

State on 24 December 2026: **step 1 is written and builds (kernel #84), and its
parts were tested on a computer. Nothing of it has run on the router yet.** The
code is on the NetBSD branch `speedport-11n`, not in the patches of this
repository.

| Step | What | State |
| --- | --- | --- |
| 1 | WMM, HT negotiation, MCS 0-7 (one stream, 20 MHz), A-MSDU reception | written, not run on the router |
| 2 | A-MPDU reception: Block ACK agreement, reordering | not started |
| 3 | A-MPDU transmission; the largest gain for downloads | not started |
| 4 | two streams, MCS 8-15 | not started |
| 5 | 40 MHz, as an option | not started |

Step 1 alone gives little speed. One frame per ACK costs the same time on the
air as before; only the data part goes from 54 to 65 Mb/s at most.

## Step 1

`net80211` (access point only; as a client the port stays at 802.11g):

- HT Capabilities and HT Operation in beacons, probe and association responses.
  A station gets 802.11n only with WMM, and with encryption only with CCMP.
- A station that asks for a Block ACK agreement gets "declined" until step 2.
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
its frames through one FIFO.

## Test on the router

| sysctl | Meaning |
| --- | --- |
| `hw.bnw0.ht` | 1: 802.11n on (default). 0: 802.11g as before, for stations that associate afterwards |
| `hw.bnw0.htmcs` | fixed MCS 0-7, or -1 for the rate control |
| `hw.bnw0.htstats` | `tx` sent/acknowledged at once for MCS 0-7, `rx` received by MCS (the last number is all above 15), `big` frames above 2 KB |

1. A phone associates; the console prints `802.11n, up to MCS 7`.
2. `htstats` counts in `tx`, and most frames are acknowledged at once. If `tx`
   grows without acknowledgements, the transmit header is wrong; traffic then
   still runs at the 6 Mb/s fallback rate.
3. `rx` counts: the phone sends 802.11n frames and gets its ACKs.
4. Throughput against `hw.bnw0.ht=0`, 20 pings, power save with the phone's
   screen off, and WPA2 rekeying.

Not known until then: which ACK rate the microcode uses after an 802.11n frame,
and whether the transmit power table is right for the MCS rates.

The parts that can run without the router:
`python3 tools/test_ht.py /path/to/netbsd/src`.
