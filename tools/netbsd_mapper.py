#!/usr/bin/env python3
"""Summarize NetBSD bring-up mapping and inspect sanitized router captures.

This tool is intentionally read-only. It reads the curated checklist and a
small allowlist of firmware/runtime artifacts. Optional captures are parsed in
memory; raw capture lines and credential/configuration directories are never
printed or copied.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional


ROOT = Path(__file__).resolve().parent.parent
CHECKLIST = ROOT / "docs" / "netbsd-mapping-checklist.md"

ARTIFACTS = [
    ("Exact CFE partition", "references/zte-runtime/zte-cfe-mtd0.bin"),
    ("Active firmware slot", "references/zte-runtime/zte-rootfs1.bin"),
    ("Decoded raw Linux kernel", "references/zte-runtime/zte-vmlinux.bin"),
    ("Exact Ethernet driver", "references/zte-runtime/bcm_enet.ko"),
    ("Linux symbol table", "logs/kallsyms-3.4.11-rt19.txt"),
    ("Linux kernel config", "logs/kernel-config-3.4.11-rt19.gz"),
    ("Runtime interrupt capture", "logs/netbsd-proc-2026-11-30/interrupts.txt"),
    ("Runtime memory map", "logs/netbsd-proc-2026-11-30/iomem.txt"),
    ("Runtime timer summary", "logs/netbsd-proc-2026-11-30/timer-summary.txt"),
    ("UART receive capture", "logs/serial-uart-rx-2026-11-30.txt"),
]

NEXT_STEPS = [
    ("Boot arguments and CFE handoff", "Highest priority: inspect the live CFE prompt/help over UART and establish an exact, non-flashing RAM/TFTP path before attempting a kernel load."),
    ("UART RX and interrupt operation", "Offline task: decode the exact BCM63xx serial routines in the saved kernel and document register offsets, clock/divisor, and RX interrupt behavior."),
    ("Timer / clockevent", "Offline task: resolve the timer clock and register/IRQ setup from the exact kernel; keep sibling-board values marked as references until confirmed."),
    ("NetBSD reusable machine support", "Create a BCM63381 Speedport board configuration from the closest evbmips MIPS big-endian base; first target is serial-only boot."),
    ("Ethernet MAC / PHY / switch", "Use per-PHY MIB/link evidence with the physical jack label recorded each time; verify TX IRQ before implementing Ethernet."),
    ("NAND geometry / partition offsets", "Page and OOB geometry remain unknown. This is not a blocker for a serial-only RAM boot; do not probe by writing flash."),
]
GAP_WORDS = re.compile(r"unknown|unresolved|not verified|not yet|remains? .*|still need|needs? .*|does not|no .* (?:mapped|verified|run|observed)", re.I)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def checklist_rows(path: Path) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    if not path.is_file():
        return rows
    for line in read_text(path).splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 3 or cells[0].lower() == "area" or set(cells[0]) <= {"-", ":"}:
            continue
        status = cells[1].lower()
        if status.startswith("confirmed"):
            state = "confirmed"
        elif status.startswith("partial"):
            state = "partial"
        elif status.startswith("unknown"):
            state = "unknown"
        else:
            state = "unclassified"
        rows.append({"area": cells[0], "status": state, "finding": cells[2]})
    return rows


def artifact_inventory() -> List[Dict[str, Any]]:
    inventory: List[Dict[str, Any]] = []
    for label, relative in ARTIFACTS:
        path = ROOT / relative
        entry: Dict[str, Any] = {"label": label, "path": relative, "present": path.is_file()}
        if path.is_file():
            entry["size_bytes"] = path.stat().st_size
            # Hash only the curated binaries, never configuration or tag partitions.
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            entry["sha256"] = digest.hexdigest()
        inventory.append(entry)
    return inventory


def checklist_gaps(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    gaps: List[Dict[str, str]] = []
    for row in rows:
        for sentence in re.split(r"(?<=[.!?])\s+", row["finding"]):
            sentence = sentence.strip()
            if sentence and GAP_WORDS.search(sentence):
                gaps.append({"area": row["area"], "gap": sentence})
    return gaps


def inspect_capture_text(text: str, name: str) -> Dict[str, Any]:
    """Extract only non-secret mapping facts; never return raw lines."""
    facts: List[str] = []

    # Normalize common Linux/BusyBox and NetBSD boot-report identity formats.
    # These are observations only; a SoC/CPU name does not prove that NetBSD
    # already supports the board.
    socs = re.findall(r"\b(BCM\d{4,5}[A-Z0-9]*|RTL\d{4,5}[A-Z0-9]*)\b", text, re.I)
    cpus = re.findall(r"\b(BMIPS\d+[A-Z0-9.]*|RLX\d+|Lexra)\b", text, re.I)
    if socs or cpus:
        identity = []
        if socs:
            identity.append("SoC/chip identifiers observed: " + ", ".join(dict.fromkeys(s.upper() for s in socs[:8])))
        if cpus:
            identity.append("CPU identifiers observed: " + ", ".join(dict.fromkeys(c for c in cpus[:8])))
        facts.append("Platform identity: " + "; ".join(identity) + ".")
    if re.search(r"\bMIPS(?:-I|32|64)?\b", text, re.I):
        endian = "big-endian" if re.search(r"\bbig[- ]endian\b|\bbyteorder\s*:\s*big", text, re.I) else ("little-endian" if re.search(r"\blittle[- ]endian\b|\bbyteorder\s*:\s*little", text, re.I) else "endianness unconfirmed")
        facts.append("MIPS architecture evidence observed; " + endian + ". Verify ISA level and unsupported CPU instructions before selecting a NetBSD port.")

    board = re.search(r"\b(ZTE\s+ZXHN\s+[A-Z0-9.-]+|ZXHN\s+[A-Z0-9.-]+)\b", text, re.I)
    if board:
        facts.append("Board/model string observed: " + board.group(1).strip() + ". Verify hardware revision from the label.")

    cpuinfo_model = re.search(r"^\s*(?:system\s+type|cpu\s+model|model\s+name|machine)\s*:\s*([^\r\n]{1,140})", text, re.I | re.M)
    if cpuinfo_model:
        value = cpuinfo_model.group(1).strip()
        # Avoid echoing identifiers that commonly contain board credentials.
        if re.search(r"mips|lexra|rtl|bcm|arm|powerpc|risc-v|riscv", value, re.I):
            facts.append("Kernel-reported platform/CPU: " + value + ".")

    byteorder = re.search(r"^\s*byteorder\s*:\s*(big|little)\s+endian", text, re.I | re.M)
    if byteorder:
        facts.append("CPU byte order reported by the kernel: " + byteorder.group(1).lower() + " endian.")

    system_type = re.search(r"^\s*system\s+type\s*:\s*([^\r\n]+)", text, re.I | re.M)
    cpu_model = re.search(r"^\s*(?:cpu\s+model|model\s+name)\s*:\s*([^\r\n]+)", text, re.I | re.M)
    architecture = re.search(r"^\s*machine\s*:\s*([^\r\n]+)", text, re.I | re.M)
    if system_type or cpu_model or architecture:
        identity = []
        if system_type:
            identity.append("system=" + system_type.group(1).strip())
        if cpu_model:
            identity.append("CPU=" + cpu_model.group(1).strip())
        if architecture:
            identity.append("machine=" + architecture.group(1).strip())
        facts.append("Platform identity: " + "; ".join(identity) + ".")

    memtotal = re.search(r"^\s*MemTotal:\s*(\d+\s*kB)\s*$", text, re.I | re.M)
    if memtotal:
        facts.append("Kernel-visible memory: " + memtotal.group(1) + ".")

    netbsd_mem = re.search(r"^\s*total memory\s*=\s*(\d+)\s*KB", text, re.I | re.M)
    if netbsd_mem:
        facts.append("NetBSD-reported installed memory: " + netbsd_mem.group(1) + " KB.")
    netbsd_avail = re.search(r"^\s*avail memory\s*=\s*(\d+)\s*KB", text, re.I | re.M)
    if netbsd_avail:
        facts.append("NetBSD-reported available memory: " + netbsd_avail.group(1) + " KB.")

    partitions = re.findall(r'^\s*(mtd\d+):\s*([0-9a-f]+)\s+([0-9a-f]+)\s+"([^"\r\n]+)"', text, re.I | re.M)
    if partitions:
        details = ["{0} {1} size=0x{2} erase=0x{3}".format(dev, label, size, erase) for dev, size, erase, label in partitions[:16]]
        facts.append("Flash partition table ({0} entries): {1}. Offsets and flash-chip geometry still need review.".format(len(partitions), "; ".join(details)))

    ram_regions = re.findall(r"^\s*([0-9a-f]+)-([0-9a-f]+)\s+:?\s*System RAM\s*$", text, re.I | re.M)
    if ram_regions:
        facts.append("System RAM ranges in capture: " + ", ".join("0x{0}-0x{1}".format(start, end) for start, end in ram_regions) + ".")

    kernel_version = re.search(r"Linux version\s+([^\s]+)", text, re.I)
    if kernel_version:
        facts.append("Running Linux kernel: " + kernel_version.group(1) + ".")
    netbsd_version = re.search(r"\b(NetBSD\s+[0-9][^\r\n]{0,80})", text, re.I)
    if netbsd_version:
        facts.append("NetBSD boot/version string observed: " + netbsd_version.group(1).strip() + ".")

    cpu_revision = re.search(r"\bCPU\d*\s+revision\s+is\s+[^\r\n]*?\(([^)\r\n]{1,100})\)", text, re.I)
    if cpu_revision:
        facts.append("Boot log CPU identification: " + cpu_revision.group(1).strip() + ".")

    cfe_memory = re.search(r"Total Memory:\s*(\d+)\s+bytes\s*\(([^)\r\n]+)\)", text, re.I)
    if cfe_memory:
        facts.append("Bootloader-reported RAM: {0} bytes ({1}); confirm against the OS memory map.".format(cfe_memory.group(1), cfe_memory.group(2).strip()))
    usable_memory = re.search(r"\bmemory:\s*([0-9a-f]+)\s*@\s*([0-9a-f]+)\s*\(usable\)", text, re.I)
    if usable_memory:
        facts.append("Kernel-reported usable RAM range: start 0x{0}, length 0x{1}.".format(usable_memory.group(2), usable_memory.group(1)))
    dsl_reserved = re.search(r"DSL SDRAM reserved:\s*(0x[0-9a-f]+)", text, re.I)
    if dsl_reserved:
        facts.append("Boot log reports {0} bytes reserved for DSL memory.".format(dsl_reserved.group(1)))
    cfe_entry = re.search(r"Starting program at\s+(0x[0-9a-f]+)", text, re.I)
    if cfe_entry:
        facts.append("Bootloader handoff entry observed at {0}; this does not establish a safe alternate boot command.".format(cfe_entry.group(1)))
    console = re.search(r"\bconsole=(tty[\w.-]+)(?:,(\d+))?", text, re.I)
    if console:
        baud_note = (" at {0} baud".format(console.group(2))) if console.group(2) else ""
        facts.append("Kernel console argument selects {0}{1}.".format(console.group(1), baud_note))

    # Common UART registration and NetBSD console formats.
    uart_generic = re.search(r"\b(ttyS\d+|ttyAMA\d+|ttySC\d+|com\d+|UART)\b[^\r\n]{0,120}?(?:(?:at\s+(?:MMIO\s+)?)|(?:port\s*:\s*)|(?:base\s*[=:]\s*))(0x[0-9a-f]+)[^\r\n]{0,80}?\b(?:IRQ|irq)\s*[=:]?\s*(\d+)", text, re.I)
    netbsd_uart = re.search(r"\b(com\d+)\s+at\s+mainbus\d+\s*:\s*([^\r\n]{1,100})", text, re.I)
    if uart_generic:
        facts.append("UART registration observed: {0}{1}{2}.".format(
            uart_generic.group(1),
            (" at " + uart_generic.group(2)) if uart_generic.group(2) else "",
            ", IRQ " + uart_generic.group(3),
        ))
    elif netbsd_uart:
        facts.append("NetBSD serial console device observed: {0} ({1}). Base/IRQ still need mapping.".format(netbsd_uart.group(1), netbsd_uart.group(2).strip()))
    elif re.search(r"\b(16550A|ns16550a)\b", text, re.I):
        facts.append("UART type observed: 16550-compatible; base address, clock and IRQ still need mapping.")

    port_map = re.search(r"\bPort\s+Map\s*=\s*(0x[0-9a-f]+)", text, re.I)
    phy_map = re.search(r"\bPhy\s+Port\s+Map\s*=\s*(0x[0-9a-f]+)", text, re.I)
    device_id = re.search(r"\bDev\s+ID\s*=\s*(0x[0-9a-f]+)", text, re.I)
    if port_map or phy_map or device_id:
        bits = []
        if port_map:
            bits.append("port map " + port_map.group(1))
        if phy_map:
            bits.append("PHY port map " + phy_map.group(1))
        if device_id:
            bits.append("device ID " + device_id.group(1))
        facts.append("Switch info: " + "; ".join(bits) + ".")

    # MIB data is emitted to dmesg in this firmware. Keep the latest section
    # for each switch port and summarize counters without exposing raw text.
    sections = list(re.finditer(r"Internal Switch Stats\s*:\s*Port#\s*(\d+)", text, re.I))
    mib: Dict[int, Dict[str, int]] = {}
    for index, match in enumerate(sections):
        end = sections[index + 1].start() if index + 1 < len(sections) else len(text)
        block = text[match.end():end]
        values: Dict[str, int] = {}
        for key in ("TxUnicastPkts", "RxUnicastPkts", "TxDropPkts", "RxDropPkts"):
            found = re.search(r"\b" + key + r"\s*:\s*(\d+)", block)
            if found:
                values[key] = int(found.group(1))
        mib[int(match.group(1))] = values
    for port in sorted(mib):
        counters = mib[port]
        if not counters:
            continue
        active = (counters.get("TxUnicastPkts", 0) + counters.get("RxUnicastPkts", 0)) > 0
        facts.append(
            "Switch MIB port {0}: TxUnicast={1}, RxUnicast={2}, TxDrop={3}, RxDrop={4} ({5}).".format(
                port,
                counters.get("TxUnicastPkts", 0),
                counters.get("RxUnicastPkts", 0),
                counters.get("TxDropPkts", 0),
                counters.get("RxDropPkts", 0),
                "traffic observed" if active else "no unicast traffic in this snapshot",
            )
        )

    link_events = re.findall(
        r"([^\s:]+).*?switch\s+port\s*:?\s*(\d+).*?Link\s+(UP|DOWN)(?:\s+(\d+)\s+mbps)?",
        text,
        re.I,
    )
    for interface, port, state, speed in link_events:
        speed_note = (" at " + speed + " Mbps") if speed else ""
        facts.append("Link event: logical interface {0}, switch port {1}, {2}{3}.".format(interface, port, state.upper(), speed_note))

    uart = re.search(r"\b(tty[\w.-]+)\s+at\s+(?:MMIO|I/O)\s+(0x[0-9a-f]+).*?\bIRQ\s*[=:]?\s*(\d+)", text, re.I)
    if uart:
        facts.append("UART registration: {0} at {1}, IRQ {2}.".format(uart.group(1), uart.group(2), uart.group(3)))
    elif re.search(r"ttyS0.{0,120}(?:0x)?(10000280|b0000280).{0,80}(?:irq\s*[=:]?\s*8|IRQ\s*8)", text, re.I):
        facts.append("UART: ttyS0 base 0x10000280 / 0xb0000280, IRQ 8 (matching known map).")
    elif "bcm63xx_console_write" in text or "bcm63xx_console_setup" in text:
        facts.append("UART: capture contains BCM63xx console symbols; exact register layout still needs decoding.")

    if re.search(r"Run from flash/host/tftp", text, re.I):
        facts.append("CFE strings: host/TFTP run mode is present; this alone does not establish command syntax or safe image compatibility.")
    if re.search(r"CFE version|CFE\s+1\.0\.", text, re.I):
        facts.append("Capture includes CFE version/banner information.")
    if re.search(r"<RTL\d+X?>|RTL867X|Realtek.*(?:boot|loader)|Booting", text, re.I):
        facts.append("Boot log contains a Realtek bootloader/banner marker; exact command safety and RAM-load support need separate verification.")

    netdevs = re.findall(r"^\s*((?:eth|en|wan|lan|br|wlan|wl|ath|ra|nas|ppp|usb|lo|sit|bcmsw|dsl|atm)[A-Za-z0-9_.-]*):\s*\d+\s+\d+", text, re.I | re.M)
    if netdevs:
        facts.append("Network interfaces listed: " + ", ".join(dict.fromkeys(netdevs[:24])) + ". This does not identify physical jack wiring or NetBSD driver support.")

    unavailable = re.findall(r"^\[mapper\] command or data source unavailable/denied: ([^\r\n]{1,120})", text, re.M)
    if unavailable:
        facts.append("Inventory items unavailable or denied: " + ", ".join(dict.fromkeys(unavailable[:24])) + ". This is not evidence that the hardware is absent.")

    dmesg_irq = re.findall(r"^\s*(\d+)\s*:\s*(?:\d+\s+){1,8}([A-Za-z][A-Za-z0-9_.-]{1,40})\s*$", text, re.M)
    if dmesg_irq:
        facts.append("Interrupt table entries observed: " + ", ".join("IRQ {0} {1}".format(irq, label) for irq, label in dmesg_irq[:16]) + ". Correlate with the exact driver before treating as a hardware mapping.")
    timer_divider = re.search(r"\bTimer:\s*Div\s*=\s*(\d+)\s*,\s*Data\s*=\s*(\d+)", text, re.I)
    timer_irq = re.search(r"\b(?:timer|clockevent)[^\r\n]{0,100}?(?:interrupt mask|IRQ|interrupt)\s*[=:]?\s*(0x[0-9a-f]+|\d+)", text, re.I)
    timer_facts = []
    if timer_divider:
        timer_facts.append("divider {0}, data {1}".format(timer_divider.group(1), timer_divider.group(2)))
    if timer_irq:
        timer_facts.append("interrupt/mask {0}".format(timer_irq.group(1)))
    if timer_facts:
        facts.append("Timer/clock evidence observed: " + "; ".join(timer_facts) + ". Confirm clock rate and interrupt routing against exact SoC/kernel sources.")
    if not facts:
        facts.append("No recognized mapping facts found. Raw capture was not retained by this tool.")

    return {"name": Path(name).name, "facts": facts, "mib_ports_seen": sorted(mib)}


def inspect_capture(path: Path) -> Dict[str, Any]:
    return inspect_capture_text(read_text(path), path.name)


def mapping_summary(capture: Dict[str, Any]) -> Dict[str, Any]:
    """Turn observed facts into a conservative board map and next actions."""
    facts = capture.get("facts", [])
    observed = "\n".join(facts).lower()
    areas = [
        ("Device identity", r"platform identity|board/model string|kernel-reported platform", "Confirm exact hardware revision and firmware build from the label and boot log."),
        ("Memory map", r"memory|ram range", "Collect reserved/MMIO ranges and compare bootloader RAM with OS-usable RAM."),
        ("Serial console", r"uart|serial console|console argument", "Confirm pinout, voltage, baud clock/divisor, register layout and receive behavior."),
        ("Interrupts and timers", r"interrupt|irq |timer|clockevent", "Correlate timer and peripheral IRQs to the exact SoC driver/source."),
        ("Bootloader and safe RAM boot", r"bootloader|cfe|realtek bootloader|boot log", "Inspect help/status only; document a non-flashing RAM load path before any kernel attempt."),
        ("Storage and partitions", r"mtd|flash partition|partition table", "Map offsets and erase/page geometry from read-only evidence; never write during mapping."),
        ("Ethernet and PHY", r"network interfaces|switch info|link event|switch mib", "Map interfaces, MAC/PHY, DMA/IRQ and physical jacks with one controlled link test."),
        ("NetBSD porting fit", r"netbsd|cpu identifiers|architecture|kernel-reported platform", "Compare CPU, endianness and peripherals against NetBSD machine support; start with serial-only boot."),
    ]
    result = []
    for area, pattern, action in areas:
        has_evidence = re.search(pattern, observed, re.I) is not None
        result.append({
            "area": area,
            "status": "partial" if has_evidence else "unknown",
            "finding": "Evidence found; verify details and fill remaining fields." if has_evidence else "No matching evidence in this scan.",
            "next_action": action,
        })
    count = sum(1 for area in result if area["status"] == "partial")
    return {
        "areas": result,
        "observed_areas": count,
        "total_areas": len(result),
        "note": "Observed-area count is not a completion percentage. Evidence is not proof of NetBSD driver support or safe boot compatibility.",
    }


def report_data(capture_path: Optional[Path]) -> Dict[str, Any]:
    rows = checklist_rows(CHECKLIST)
    gaps = checklist_gaps(rows)
    counts = {key: sum(1 for row in rows if row["status"] == key) for key in ("confirmed", "partial", "unknown", "unclassified")}
    unresolved_areas = {gap["area"] for gap in gaps}
    row_states = {row["area"]: row["status"] for row in rows}
    captures = []
    if capture_path is not None:
        captures.append(inspect_capture(capture_path))
    next_steps = [
        {"area": area, "action": action}
        for area, action in NEXT_STEPS
        if row_states.get(area, "unknown") != "confirmed" or area in unresolved_areas
    ]
    return {
        "project": "ZTE Speedport Entry 2i / BCM63381 NetBSD mapping",
        "checklist": str(CHECKLIST.relative_to(ROOT)),
        "status_counts": counts,
        "areas": rows,
        "gaps": gaps,
        "artifacts": artifact_inventory(),
        "next_steps": next_steps,
        "captures": captures,
        "safety": "Read-only analyzer. It does not enter sensitive/, backup/, router filesystems, or modify the checklist.",
    }


def print_markdown(data: Dict[str, Any]) -> None:
    print("# NetBSD hardware mapping report")
    counts = data["status_counts"]
    print("\nChecklist: {0} confirmed, {1} partial, {2} unknown.".format(counts["confirmed"], counts["partial"], counts["unknown"]))
    print("\n## Areas")
    for row in data["areas"]:
        print("- **{0}** — {1}. {2}".format(row["area"], row["status"], row["finding"]))
    print("\n## Evidence files")
    for item in data["artifacts"]:
        if item["present"]:
            print("- Present: `{0}` ({1} bytes)".format(item["path"], item["size_bytes"]))
        else:
            print("- Missing: `{0}`".format(item["path"]))
    if data["gaps"]:
        print("\n## Open gaps")
        for item in data["gaps"]:
            print("- **{0}:** {1}".format(item["area"], item["gap"]))
    if data["captures"]:
        print("\n## New capture: {0}".format(data["captures"][0]["name"]))
        for fact in data["captures"][0]["facts"]:
            print("- " + fact)
        ports = data["captures"][0]["mib_ports_seen"]
        if ports:
            print("- MIB sections present for switch ports: {0}. Physical jack mapping requires the jack label recorded during capture.".format(", ".join(map(str, ports))))
    print("\n## Next actions")
    for item in data["next_steps"]:
        print("- **{0}:** {1}".format(item["area"], item["action"]))
    print("\n" + data["safety"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize Speedport NetBSD mapping evidence without changing files.")
    parser.add_argument("--capture", type=Path, help="optional router output text file to inspect in memory")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of Markdown")
    args = parser.parse_args()
    if args.capture is not None and not args.capture.is_file():
        parser.error("capture file not found: " + str(args.capture))
    if args.capture is not None:
        capture_resolved = args.capture.resolve()
        for protected in (ROOT / "backup", ROOT / "sensitive"):
            try:
                capture_resolved.relative_to(protected.resolve())
            except ValueError:
                continue
            parser.error("refusing to inspect files inside protected directory: " + protected.name)
    data = report_data(args.capture)
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print_markdown(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
