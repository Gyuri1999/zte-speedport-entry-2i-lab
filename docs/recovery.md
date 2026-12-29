# Recovery

All ways back but the first and the slot 1 one need the [serial console](serial-console.md).

| Situation | Way back |
|---|---|
| NetBSD started from RAM | switch the router off and on |
| Started from flash, prompt answers | run `tools/return_to_stock.py`, then `reboot` |
| Started from flash, hangs | run `tools/return_to_stock.py`, then switch off and on |
| In the kernel debugger (`db>`) | the same, with `reboot` at the `db>` prompt |
| Slot 1 damaged or half written | nothing to do: CFE starts slot 0 |
| First stage hangs before its prompt | external SPI NAND programmer and your flash backup |

`return_to_stock.py` waits for the first stage on the serial console and
types `stock` for you. By hand: type it within 3 seconds of the prompt. The
first stage erases the head of slot 1 and resets, and the stock firmware
starts from slot 0. All but the hang before the prompt and the programmer
have been used on the real router.

If the loader stops with `copying kernel: CX`, the image was too large. Pull
the plug; nothing was written.

## Two systems in slot 1

From #131 on. Tried on the router on 29 December 2026 with a kernel that hangs at its first instruction
(`tools/mkbroken.py`), written through the page over #132: three tries, each ended by the watchdog after about 100 s, then
#132 again, 5 and a half minutes after the first try, with nobody touching it.

- An update keeps the system that runs: it goes to block 352, behind the new one at 288.
- The first stage starts a new system three times at most, with the hardware watchdog (80 s) running. NetBSD stops
  the watchdog and writes "ok" once the web page answers (`rc.router confirm`). Then nothing is written any more.
- After three tries without "ok" the one before is started, until the next update. Without one, the head of slot 1 is
  erased and the stock firmware starts.
- "Γύρνα στην προηγούμενη" in the page does the same by hand (`spupdate back`); `spupdate info` shows the state.
- The records are in block 900. If they cannot be read or written the newest system is started, as before.
- Not covered: a first stage that hangs, and the first update to #131 itself, which the older `spupdate` writes.

Source: `loader/stage1/bootlog.c`, `spupdate.c`. Test: `tools/test_twoslots.py`.

## Never

- write CFE (blocks 0–16) or slot 0 (120–257);
- run the stock tools `fw_flashing`, `boot_flashing`, `flashctl`,
  `boot_retread` or `nvram`;
- press Reset while the stock firmware runs, unless you want its settings
  erased;
- upload anything to CFE's boot-mode page.
