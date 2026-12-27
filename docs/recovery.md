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

## Never

- write CFE (blocks 0–16) or slot 0 (120–257);
- run the stock tools `fw_flashing`, `boot_flashing`, `flashctl`,
  `boot_retread` or `nvram`;
- press Reset while the stock firmware runs, unless you want its settings
  erased;
- upload anything to CFE's boot-mode page.
