# The serial console (UART)

Everyday use does not need it: settings and updates go through the web
interface. It is needed when an image starts but hangs, because CFE then
starts the same image again every time ([recovery.md](recovery.md)). It is
also the only place where messages from before the network are seen.

![Wiring](../images/uart.svg)

## Settings

| | |
|---|---|
| Speed | 115200 baud, 8 data bits, no parity, 1 stop bit, no flow control |
| Levels | 3.3 V TTL. Not 5 V, not RS-232 |
| In NetBSD | driver `bcmuart`, registers at `0x10000280` |

## Wiring

GND to GND, adapter RX to router TX, adapter TX to router RX. **Leave VCC
unconnected.**

The order of the pins on the board has not been written down, so the drawing
names them only. To find them with a multimeter:

1. Router off: GND is the pin with continuity to the metal of a connector.
2. Router on: VCC stays at about 3.3 V. Mark it and leave it alone.
3. TX is the pin that gives text on the adapter's RX while the router starts.
   RX is the one left.

## Connecting

```sh
ls /dev/cu.*
```

```sh
python3 tools/serial_term.py
```

If no new `/dev/cu.*` appears when the adapter is plugged in, the fault is on
the computer's side (adapter, cable or driver), not in the router.
On macOS do not set the speed with `stty` and then read with `cat`: the port
goes back to its old speed when it is opened again.

## An ESP32-C3 as the adapter

A board with an ESP32-C3 and its own USB port works too: `tools/esp32c3_bridge`
(3.3 V, GND to GND, the pins 20 and 21 to RX and TX in either order; it
listens first and finds the router's TX by itself). Used on 28 December 2026
in both directions. It appears as `/dev/cu.usbmodem*`.
With its 0.42" display the same board shows the state of the router too: `tools/esp32_screen` has the bridge in it.

## What it is for

- **Back to the stock firmware:** `tools/return_to_stock.py` types `stock`
  within the 3 seconds in which the first stage waits. This erases the head
  of slot 1.
- **Kernel debugger** (`db>`) and messages of a start that fails.

In the CFE-ROM menu press only `c`.
