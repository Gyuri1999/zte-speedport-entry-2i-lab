# Status and open problems

State of 24 December 2026, kernel #80. The full
log with every build is in [netbsd-router-roadmap.md](netbsd-router-roadmap.md).

## Two ways to start, two states

| | From the stock Linux (RAM) | From flash, by CFE |
|---|---|---|
| Boot to the shell | works | works (#70, #71, #76) |
| Settings from flash | work | work (#76) |
| Ethernet link | works | comes up by itself (#76) |
| Ethernet traffic | works | **none** up to #79; fix in #80 |
| Wi-Fi | works | **off**: a likely fix is in #77, not tested from flash |
| Reboot | works | works |

## Ethernet after CFE: cause found, fix not yet tested from flash

- Bit `0x1000` of the switch register `0xa8` (`iudma_ctrl`) must be set.
  The vendor driver sets it; ours did not, and worked only because the stock
  Linux had left it set. CFE leaves it clear.
- Shown on 24 December 2026 on a system started from RAM: with the bit
  cleared every ping is lost, with the bit set again all are answered.
- Kernel #80 sets it, with a few other steps of the vendor driver that were
  missing (WAN port map, learning on the CPU port, class to queue map, EEE
  times). It has not been started yet.
- Do not write `0x3c` with 32 bits: the system froze right after that.

## Open: Wi-Fi after CFE

- The PCIe bridge setup works: link up, chip found and given its address.
- `bnw` wrote the chip's second register window to PCI configuration `0x84`.
  The right register is `0xac`. It had worked only because Linux had left
  `0xac` at the right value. Corrected in #77, not yet run on the router.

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
