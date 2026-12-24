# Status and open problems

State of 24 December 2026, kernel #81. The full
log with every build is in [netbsd-router-roadmap.md](netbsd-router-roadmap.md).

## Two ways to start, two states

| | From the stock Linux (RAM) | From flash, by CFE |
|---|---|---|
| Boot to the shell | works | works (#70, #71, #76) |
| Settings from flash | work | work (#76) |
| Ethernet link | works | comes up by itself (#76) |
| Ethernet traffic | works | **none** up to #80; possible fix in #81 |
| Wi-Fi | works | chip starts (#80), but a scan finds nothing |
| Reboot | works | works |

## Open: Ethernet after CFE, second cause found, fix not tested

Two registers of switch page 0 that the stock Linux sets and CFE does not:

- `0xa8` (`iudma_ctrl`), bit `0x1000`. On a system started from RAM, clearing
  it loses every ping and setting it brings them back. Kernel #80 sets it,
  but started from flash on 24 December 2026 it still received no frame.
- `0x0e` (IMP port state). `0x8b` after the stock Linux (link forced up,
  1000 full duplex), `0x0a` after CFE (link down). Kernel #81 sets it. Not
  tested yet.
- Do not write `0x3c` with 32 bits: the system froze right after that. Use
  `hw.bcmeth0.poke` (page << 16 | register << 8 | value) for single bytes.

## Open: Wi-Fi after CFE

- The PCIe bridge setup works: link up, chip found and given its address.
- `bnw` wrote the chip's second register window to PCI configuration `0x84`.
  The right register is `0xac`. It had worked only because Linux had left
  `0xac` at the right value. Corrected in #77. Kernel #80, started
  from flash on 24 December 2026, loads the microcode and sets up PHY and
  radio.
- Still open: on that system a scan found no network and `bnw0` reported a
  transmit timeout. The same commands have not been run on a system started
  from RAM for comparison.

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
