# Multi-router support roadmap

## Goal

Make the mapper useful for documenting hardware and assessing NetBSD porting work across different router brands and models. A router profile records the device identity and mapping evidence; it does not imply that the mapper can automatically log in to or fully understand every router.

## What works today

- The browser UI can create generic router profiles and keep device metadata/checklist state for the local mapper.
- Text captures can be analyzed locally and in memory for recognized facts.
- After analysis, the user can explicitly save sanitized facts with source, timestamp and a confidence label to the selected profile. Raw captures are not saved.
- A local serial console can be captured from the browser UI when `pyserial` is installed. It receives data only and analyzes recognized boot-log facts in memory. Baud rate, data bits, parity and stop bits are saved as per-model profile defaults; flow control stays disabled.
- The Telnet panel is designed for a private or link-local address and uses a fixed read-only Linux/BusyBox inventory command list. Credentials are not saved.
- The inventory records common platform, CPU, memory, flash, interrupt, serial, PCI and network-interface data when the matching `/proc` files or tools exist. Missing commands are allowed and reported as unavailable by the router shell.
- The Broadcom switch query (`ethswctl`) is sent only for the built-in Speedport profile, not to other routers.
- The ZTE Speedport Entry 2i / H268N profile contains evidence specific to this device.
- A separate ZXHN H108N V2.5 profile contains repository-reported reference facts at unverified confidence; it must be compared with the connected unit before treating them as its measurements.

## Can it work with Huawei and other brands?

Yes, as a mapping workspace. Automatic live collection depends on the model's management interface and operating system. Some Huawei routers expose a Linux shell; others expose a vendor CLI, restrict shell access, or offer SSH only. A command that works on this ZTE must not be assumed to exist on a Huawei, TP-Link, or other model.

For each additional model, record the exact model and hardware revision, firmware version, access method, and command output used as evidence. The generic collector can gather common Linux/BusyBox inventory without a vendor-specific command set. Unsupported commands should be reported as unavailable, not treated as missing hardware. Vendor-specific collectors are still needed for switch, DSL, Wi-Fi, bootloader, or unusual vendor CLI details.

## Work needed for broader support

1. **SSH transport:** Add SSH as an alternative to Telnet, with host-key verification, no saved passwords, and an explicit trusted-network warning. Keep each connection in memory and close it on disconnect or timeout.
2. **Model-specific collectors:** Add separate, reviewed command sets for vendor CLIs and hardware-specific tools. Never pass arbitrary browser-supplied shell commands to a router.
3. **Capability detection:** Start with a minimal, read-only identification step. Detect available commands and interfaces before selecting a collector; clearly show unsupported or denied commands.
4. **Vendor/model profiles:** Include manufacturer, exact model, hardware revision, firmware, SoC/CPU, architecture, bootloader, access method, and evidence sources. Keep generic fields for unknown or unusual hardware.
5. **Evidence and confidence:** Saved summaries currently attach source, collection date and confidence to a capture's recognized facts. A future enhancement can let users review, edit and label confidence on each fact separately. Keep physical observations such as LAN-jack tests separate from interface counters.
6. **Offline workflows:** Support pasted or uploaded sanitized logs for routers that cannot be accessed remotely. Provide a downloadable report without including passwords, config backups, or raw captures by default.
7. **Safe behavior:** Default to read-only collection. Do not reboot, change settings, write flash, or run bootloader commands from the mapper. Make any future active operation a separately reviewed workflow.

## Suggested implementation order

1. Keep the existing ZTE collector stable and label its Broadcom-specific data clearly.
2. Refactor collection into transport and vendor/model collector layers, preserving the current fixed-command safety boundary.
3. Add SSH with verified host keys and a clear connection status.
4. Add one additional router profile based on evidence from a device physically available for mapping (for example, a specific Huawei model and firmware version).
5. Compare the resulting report against manual observations and mark each collector's tested model/firmware scope.

Serial capture is transport-neutral, but the baud rate, framing, voltage level, pinout, and boot log content are device-specific. A serial console does not imply shell access; some routers expose only boot messages or a vendor CLI. Confirm the electrical interface before connecting an adapter, and do not connect its VCC pin.

## Current limitation

The generic Telnet collector supports Linux/BusyBox shells only. It does not log in to vendor-specific CLIs, infer the physical LAN jack mapping, or establish NetBSD driver compatibility. Huawei models with Linux shell access may yield common `/proc` evidence; Huawei CLI-only access and hardware-specific collectors remain unimplemented until verified on a named model and firmware.
