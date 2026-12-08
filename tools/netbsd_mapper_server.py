#!/usr/bin/env python3
"""Loopback-only browser UI for the NetBSD mapping analyzer."""

from __future__ import annotations

import html
import ipaddress
import json
import re
import secrets
import socket
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import netbsd_mapper  # noqa: E402


HOST = "127.0.0.1"
PORT = 8765
MAX_CAPTURE_BYTES = 5 * 1024 * 1024
CASE_DIR = ROOT / "router-cases"
ZTE_PROFILE = {
    "id": "zte-speedport-entry-2i",
    "vendor": "ZTE",
    "model": "Speedport Entry 2i / H268N",
    "soc": "Broadcom BCM63381B0",
    "cpu": "BMIPS4350 V8.1",
    "architecture": "MIPS32 big-endian",
    "bootloader": "Broadcom CFE 1.0.38-116.118",
    "serial": "115200 8-N-1; ttyS0 at 0x10000280; IRQ 8",
    "serial_baud": 115200,
    "serial_data_bits": 8,
    "serial_parity": "N",
    "serial_stop_bits": 1,
}
GENERIC_AREAS = [
    ("Device identity", "Collect model, board ID, SoC, CPU, endianness and clock details from labels, boot log and read-only system metadata."),
    ("Memory map", "Record installed RAM, kernel-visible RAM, reserved ranges and MMIO windows from boot log and /proc/iomem."),
    ("Serial console", "Map UART base, register offsets, clock/divisor, IRQ and boot-time console behavior. Do not probe by writing registers."),
    ("Interrupts and timers", "Identify interrupt controller, IRQ routing, timer source and clock rate from read-only logs and kernel evidence."),
    ("Bootloader and safe RAM boot", "Inspect bootloader help/status and document an exact non-flashing RAM load path before attempting a kernel."),
    ("Storage and partitions", "Map flash type, partition offsets and erase/page geometry from read-only metadata. Never write during mapping."),
    ("Ethernet and PHY", "Identify MAC/switch/PHY topology, link events, DMA/IRQ behavior and physical jack mapping."),
    ("NetBSD board support", "Compare the CPU and peripherals with existing NetBSD ports; define a board configuration and start with serial-only boot."),
]
GENERIC_NEXT = [{"area": area, "action": action} for area, action in GENERIC_AREAS]
TELNET_SESSIONS = {}
SERIAL_SESSIONS = {}
MAX_SERIAL_CAPTURE_BYTES = 4 * 1024 * 1024
SAFE_INVENTORY_COMMANDS = [
    "uname -a",
    "cat /proc/version",
    "cat /proc/cpuinfo",
    "cat /proc/meminfo",
    "cat /proc/mtd",
    "cat /proc/iomem",
    "cat /proc/interrupts",
    "cat /proc/tty/drivers",
    "cat /proc/tty/driver/serial",
    "cat /proc/net/dev",
    "cat /proc/partitions",
    "cat /proc/bus/pci/devices",
    "dmesg",
]
ZTE_SWITCH_COMMANDS = ["ethswctl -c switchinfo -v 0"]


def serial_port_inventory() -> list[dict]:
    try:
        from serial.tools import list_ports
    except ImportError as error:
        raise ValueError("Serial support needs pyserial. Install it with: python3 -m pip install pyserial") from error
    ports = []
    for item in list_ports.comports():
        ports.append({"device": item.device, "label": "{0} — {1}".format(item.device, item.description or "Serial device")})
    return ports


class SerialCaptureSession:
    """Receive-only serial capture held in memory; no bytes are written to the port."""

    def __init__(self, port: str, baud: int, data_bits: int, parity: str, stop_bits: float) -> None:
        try:
            import serial
        except ImportError as error:
            raise ValueError("Serial support needs pyserial. Install it with: python3 -m pip install pyserial") from error
        known_ports = {item["device"] for item in serial_port_inventory()}
        if port not in known_ports:
            raise ValueError("Choose a serial device reported by this computer")
        self.port = port
        self.baud = baud
        self.data_bits = data_bits
        self.parity = parity
        self.stop_bits = stop_bits
        self.settings = "{0} {1}-{2}-{3:g}".format(baud, data_bits, parity, stop_bits)
        self.data = bytearray()
        self.error = ""
        self.lock = threading.Lock()
        self.stopped = threading.Event()
        self.serial = serial.Serial()
        self.serial.port = port
        self.serial.baudrate = baud
        self.serial.bytesize = {5: serial.FIVEBITS, 6: serial.SIXBITS, 7: serial.SEVENBITS, 8: serial.EIGHTBITS}[data_bits]
        self.serial.parity = {"N": serial.PARITY_NONE, "E": serial.PARITY_EVEN, "O": serial.PARITY_ODD}[parity]
        self.serial.stopbits = {1.0: serial.STOPBITS_ONE, 1.5: serial.STOPBITS_ONE_POINT_FIVE, 2.0: serial.STOPBITS_TWO}[stop_bits]
        self.serial.timeout = 0.25
        self.serial.rtscts = False
        self.serial.dsrdtr = False
        self.serial.xonxoff = False
        self.serial.dtr = False
        self.serial.rts = False
        try:
            self.serial.open()
        except Exception as error:
            try:
                self.serial.close()
            except Exception:
                pass
            raise ValueError("Could not open the serial device. Check its permissions and whether another program is using it.") from error
        self.reader = threading.Thread(target=self._read_loop, daemon=True)
        self.reader.start()

    def _read_loop(self) -> None:
        try:
            while not self.stopped.is_set():
                chunk = self.serial.read(4096)
                if not chunk:
                    continue
                with self.lock:
                    room = MAX_SERIAL_CAPTURE_BYTES - len(self.data)
                    if room > 0:
                        self.data.extend(chunk[:room])
                    if len(chunk) > room:
                        self.error = "Capture reached the 4 MiB in-memory limit; stop and analyze it now."
                        self.stopped.set()
                        break
        except Exception as error:
            if not self.stopped.is_set():
                self.error = "Serial read stopped: " + str(error)
        finally:
            self.stopped.set()
            try:
                self.serial.close()
            except Exception:
                pass

    def stop(self) -> bytes:
        self.stopped.set()
        try:
            self.serial.close()
        except Exception:
            pass
        self.reader.join(timeout=1.0)
        with self.lock:
            return bytes(self.data)


class TelnetSession:
    """Small in-memory Telnet client; supports basic RFC 854 option negotiation."""

    IAC = 255
    DONT = 254
    DO = 253
    WONT = 252
    WILL = 251
    SB = 250
    SE = 240

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.pending = bytearray()

    def close(self) -> None:
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()

    def _filter_telnet(self, raw: bytes) -> bytes:
        data = self.pending + bytearray(raw)
        out = bytearray()
        i = 0
        while i < len(data):
            if data[i] != self.IAC:
                out.append(data[i])
                i += 1
                continue
            if i + 1 >= len(data):
                break
            command = data[i + 1]
            if command == self.IAC:
                out.append(self.IAC)
                i += 2
            elif command in (self.WILL, self.WONT, self.DO, self.DONT):
                if i + 2 >= len(data):
                    break
                option = data[i + 2]
                if command == self.WILL:
                    reply = self.DO if option in (1, 3) else self.DONT
                    self.sock.sendall(bytes((self.IAC, reply, option)))
                elif command == self.DO:
                    reply = self.WILL if option == 3 else self.WONT
                    self.sock.sendall(bytes((self.IAC, reply, option)))
                i += 3
            elif command == self.SB:
                end = data.find(bytes((self.IAC, self.SE)), i + 2)
                if end < 0:
                    break
                i = end + 2
            else:
                i += 2
        self.pending = data[i:]
        return bytes(out)

    def read_until_prompt(self, timeout: float = 8.0, max_bytes: int = 262144) -> bytes:
        output = bytearray()
        prompt = re.compile(rb"(?im)(?:login|username|password)\s*:\s*$|(?:^|[\r\n])[A-Za-z0-9_.@:/()~-]{0,128}[#>$]\s*$")
        deadline = time.monotonic() + timeout
        while len(output) < max_bytes:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            self.sock.settimeout(remaining)
            try:
                raw = self.sock.recv(4096)
            except socket.timeout:
                break
            if not raw:
                break
            output.extend(self._filter_telnet(raw))
            if prompt.search(bytes(output)):
                break
        return bytes(output)

    def send_line(self, line: str) -> None:
        self.sock.sendall(line.encode("utf-8") + b"\r\n")

    def run_inventory(self, include_broadcom_switch: bool = False) -> str:
        output = []
        commands = SAFE_INVENTORY_COMMANDS + (ZTE_SWITCH_COMMANDS if include_broadcom_switch else [])
        for command in commands:
            self.send_line(command)
            response = self.read_until_prompt(timeout=6.0, max_bytes=524288)
            output.append("\n=== " + command + " ===\n")
            if re.search(rb"not found|can't open|cannot open|no such file|permission denied|not permitted", response, re.I):
                output.append("[mapper] command or data source unavailable/denied: " + command + "\n")
                continue
            output.append(response.decode("utf-8", "replace"))
            if not re.search(rb"(?:^|[\r\n])[A-Za-z0-9_.@:/()~-]{0,128}[#>$]\s*$", response):
                output.append("\n[command response timed out; stopping inventory]\n")
                break
        return "".join(output)


def open_telnet_session(host: str, port: int, username: str, password: str) -> TelnetSession:
    if not host or len(host) > 253 or any(char in host for char in "\r\n\x00"):
        raise ValueError("Enter a router hostname or IP address")
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not addresses:
        raise ValueError("Router address did not resolve")
    allowed = []
    for item in addresses:
        address = ipaddress.ip_address(item[4][0])
        if not (address.is_private or address.is_loopback or address.is_link_local):
            raise ValueError("Telnet is restricted to private or link-local network addresses")
        allowed.append(item)
    family, socktype, proto, _canonname, sockaddr = allowed[0]
    sock = socket.socket(family, socktype, proto)
    sock.settimeout(8.0)
    sock.connect(sockaddr)
    session = TelnetSession(sock)
    try:
        transcript = session.read_until_prompt()
        lower = transcript.lower()
        if re.search(rb"(?:login|username)\s*:\s*$", lower):
            if not username:
                raise ValueError("The router asks for a username; enter it and connect again")
            session.send_line(username)
            transcript += session.read_until_prompt()
            lower = transcript.lower()
        if re.search(rb"password\s*:\s*$", lower):
            if not password:
                raise ValueError("The router asks for a password; enter it and connect again")
            session.send_line(password)
            transcript += session.read_until_prompt()
            lower = transcript.lower()
        if re.search(rb"(?:login|username|password)\s*:\s*$", lower):
            raise ValueError("Login prompt remains; check the entered credentials")
        if not re.search(rb"(?:^|[\r\n])[A-Za-z0-9_.@:/()~-]{0,128}[#>$]\s*$", transcript):
            raise ValueError("Could not identify a shell prompt. No commands were sent")
        return session
    except Exception:
        session.close()
        raise

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Router NetBSD Mapper</title>
<style>
:root{color-scheme:light;--ink:#17231d;--muted:#66756c;--line:#dbe4dd;--paper:#f4f7f4;--green:#176b45}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:1120px;margin:34px auto;padding:0 22px}.card{background:white;border:1px solid var(--line);border-radius:16px;box-shadow:0 8px 28px #1635220c;padding:24px}
h1{font-size:25px;margin:0 0 4px}.sub{color:var(--muted);margin:0 0 20px}.toolbar,.telnet-form{display:flex;gap:9px;flex-wrap:wrap;align-items:center}
button{font:600 14px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;border:1px solid var(--line);background:#fff;color:var(--ink);padding:10px 14px;border-radius:9px;cursor:pointer}
button.primary{background:var(--green);border-color:var(--green);color:#fff}button:hover{filter:brightness(.97)}button:disabled{opacity:.5;cursor:wait}
select,input{font:inherit;padding:9px 10px;border:1px solid var(--line);border-radius:8px;max-width:100%}.telnet-panel,.serial-panel{margin-top:18px;padding-top:16px;border-top:1px solid var(--line)}
.telnet-form label{display:grid;gap:3px;color:var(--muted)}.telnet-form input{min-width:115px}.warning{color:#8a4a13;background:#fff7e8;border-radius:8px;padding:8px 10px;margin:10px 0;font-size:13px}
dialog{max-width:520px;width:calc(100% - 28px);border:1px solid var(--line);border-radius:14px;padding:22px;color:var(--ink)}dialog::backdrop{background:#101a1466}dialog form{display:grid;gap:10px}dialog h2,dialog p{margin:0}dialog label{display:grid;gap:4px;color:var(--muted)}
.file{color:var(--muted);min-width:180px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.check{color:var(--muted);display:flex;align-items:center;gap:6px}
.status{margin:16px 0 10px;color:var(--green);font-weight:600}.output{min-height:380px;max-height:65vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;background:#101a14;color:#e1f0e6;padding:20px;border-radius:11px;font:13px/1.55 ui-monospace,SFMono-Regular,Menlo,monospace}.foot{margin-top:12px;font-size:12px;color:var(--muted)}
</style>
</head>
<body><main><section class="card">
<h1>Router NetBSD Mapper</h1>
<p class="sub">Map hardware and identify missing evidence for a NetBSD port.</p>
<div class="toolbar"><label for="profile">Router:</label><select id="profile" aria-label="Select router profile"></select>
<button class="primary" id="scan">Scan profile</button><button id="newcase">New router profile…</button>
<button id="pick">Choose capture…</button><button id="analyze" disabled>Analyze capture</button>
<button id="checklist">Open checklist</button><button id="clear">Clear</button>
<span class="file" id="filename">No capture selected</span><label class="check"><input id="json" type="checkbox"> JSON</label>
<input id="file" type="file" accept=".txt,.log,.out,text/plain" hidden></div>
<section class="telnet-panel" aria-label="Read-only Telnet inventory">
<strong>Live router inventory over Telnet</strong>
<p class="warning">Telnet sends credentials and commands in clear text. Use only on a trusted local network. Credentials are never saved; inventory commands are read-only.</p>
<div class="telnet-form"><label>Router host<input id="host" value="192.168.1.1" autocomplete="off"></label><label>Port<input id="port" value="23" inputmode="numeric"></label>
<label>Username<input id="username" autocomplete="off"></label><label>Password<input id="password" type="password" autocomplete="new-password"></label>
<button id="connect">Connect via Telnet</button><button id="collect" disabled>Collect safe inventory</button><button id="disconnect" disabled>Disconnect</button></div></section>
<section class="serial-panel" aria-label="Read-only serial console capture">
<strong>Serial console capture</strong>
<p class="warning">Receive-only capture; the mapper sends no console commands. Opening a USB-serial port can still toggle adapter control lines on some hardware. Keep DTR/RTS disconnected from router reset pins. Captures stay in memory and are discarded when stopped.</p>
<div class="telnet-form"><label>Serial device<select id="serialPort" aria-label="Serial device"><option value="">Refresh devices…</option></select></label><label>Baud rate<input id="serialBaud" type="number" min="300" max="2000000" step="1" value="115200"></label>
<label>Data bits<select id="serialDataBits"><option>8</option><option>7</option><option>6</option><option>5</option></select></label><label>Parity<select id="serialParity"><option value="N">None (N)</option><option value="E">Even (E)</option><option value="O">Odd (O)</option></select></label><label>Stop bits<select id="serialStopBits"><option>1</option><option>2</option><option>1.5</option></select></label>
<button id="serialRefresh">Refresh devices</button><button class="primary" id="serialStart">Start capture</button><button id="serialStop" disabled>Stop and analyze</button><span class="file" id="serialBytes">No serial capture active.</span></div></section>
<div class="status" id="status" aria-live="polite">Ready. Analysis is read-only.</div>
<pre class="output" id="output">Select a router profile and scan it, or connect over Telnet to collect a read-only inventory.</pre>
<section class="serial-panel" aria-label="Saved sanitized findings"><strong>Save analyzed findings</strong>
<div class="telnet-form"><label>Confidence<select id="findingConfidence"><option value="unverified">Needs review</option><option value="partial">Partial evidence</option><option value="confirmed">Confirmed</option></select></label>
<button id="saveFindings" disabled>Save sanitized findings to profile</button></div>
<div id="savedFindings" class="foot">No saved findings for this profile.</div></section>
<div class="foot">Raw captures are discarded. Profiles store device metadata and only the sanitized findings you explicitly save.</div>
</section></main>
<dialog id="new-dialog"><form method="dialog" id="new-form"><h2>New router profile</h2><p>Enter what you know. Leave unknown fields blank.</p>
<label>Vendor<input name="vendor" maxlength="80" required></label><label>Model<input name="model" maxlength="120" required></label>
<label>SoC / chipset<input name="soc" maxlength="120"></label><label>CPU<input name="cpu" maxlength="120"></label>
<label>Architecture / endianness<input name="architecture" maxlength="120"></label><label>Bootloader<input name="bootloader" maxlength="120"></label>
<label>Serial console notes (voltage, pins, UART base/IRQ)<input name="serial" maxlength="120"></label>
<label>Serial baud rate<input name="serial_baud" type="number" min="50" max="1000000" value="115200"></label>
<label>Serial data bits<select name="serial_data_bits"><option>8</option><option>7</option><option>6</option><option>5</option></select></label>
<label>Serial parity<select name="serial_parity"><option value="N">None (N)</option><option value="E">Even (E)</option><option value="O">Odd (O)</option></select></label>
<label>Serial stop bits<select name="serial_stop_bits"><option>1</option><option>2</option><option>1.5</option></select></label>
<div><button value="cancel" formnovalidate>Cancel</button><button class="primary" value="default">Create profile</button></div></form></dialog>
<script>
const $=id=>document.getElementById(id);let selectedFile=null,sessionId=null,serialSessionId=null,serialTimer=null,busy=false,profileCache=[],lastAnalysis=null;
function setBusy(value){busy=value;for(const id of ['scan','newcase','pick','analyze','checklist','clear','connect','collect','disconnect','serialRefresh','serialStart','serialStop','saveFindings'])$(id).disabled=value||(id==='analyze'&&!selectedFile)||(id==='connect'&&!!sessionId)||(id==='collect'&&!sessionId)||(id==='disconnect'&&!sessionId)||(id==='serialStart'&&!!serialSessionId)||(id==='serialStop'&&!serialSessionId)||(id==='saveFindings'&&!lastAnalysis);for(const id of ['profile','serialPort','serialBaud','serialDataBits','serialParity','serialStopBits'])$(id).disabled=value||!!serialSessionId}
function render(data){if($('json').checked){$('output').textContent=JSON.stringify(data,null,2);return}let lines=[];
if(data.profile){lines.push(`${data.profile.vendor||'Router'} ${data.profile.model||''}`);for(const k of ['hardware_revision','firmware','soc','cpu','architecture','bootloader','serial','evidence_source'])if(data.profile[k])lines.push(`${k}: ${data.profile[k]}`);if(data.profile.serial_baud)lines.push(`serial framing: ${data.profile.serial_baud} ${data.profile.serial_data_bits||8}-${data.profile.serial_parity||'N'}-${data.profile.serial_stop_bits||1}`);lines.push('')}
if(data.status_counts){const c=data.status_counts;lines.push(`Checklist: ${c.confirmed} confirmed · ${c.partial} partial · ${c.unknown} unknown`,'','AREAS');for(const a of data.areas)lines.push(`• ${a.area} — ${a.status}: ${a.finding}`);
lines.push('','EVIDENCE FILES');for(const a of data.artifacts)lines.push(`${a.present?'✓':'—'} ${a.path}${a.present?` (${a.size_bytes} bytes)`:''}`);
if(data.gaps&&data.gaps.length){lines.push('','OPEN GAPS');for(const g of data.gaps)lines.push(`• ${g.area}: ${g.gap}`)}
if(data.next_steps&&data.next_steps.length){lines.push('','NEXT STEPS');for(const n of data.next_steps)lines.push(`• ${n.area}: ${n.action}`)}
if(data.captures&&data.captures.length){lines.push('','CAPTURE: '+data.captures[0].name);for(const f of data.captures[0].facts)lines.push('• '+f)}
}else if(data.capture){if(data.profile)lines.push(`ROUTER: ${data.profile.vendor||''} ${data.profile.model||''}`);lines.push('CAPTURE: '+data.capture.name,'','OBSERVED FACTS');for(const f of data.capture.facts)lines.push('• '+f);if(data.capture.mib_ports_seen.length)lines.push('MIB ports: '+data.capture.mib_ports_seen.join(', '));if(data.mapping){lines.push('','MAPPING STATUS: '+data.mapping.observed_areas+'/'+data.mapping.total_areas+' areas have evidence (not a completion percentage)');for(const a of data.mapping.areas)lines.push(`• ${a.area} — ${a.status}: ${a.finding}`);lines.push('',data.mapping.note)}lines.push('','NEXT STEPS');for(const n of data.next_steps)lines.push(`• ${n.area}: ${n.action}`)}
$('output').textContent=lines.join('\n')||JSON.stringify(data,null,2)}
async function request(url,options){const r=await fetch(url,options);const body=await r.json();if(!r.ok)throw new Error(body.error||`HTTP ${r.status}`);return body}
async function run(label,fn){if(busy)return;setBusy(true);$('status').textContent=label+'…';try{const data=await fn();if(data)render(data);lastAnalysis=data&&data.capture&&!['Telnet session','Serial console capture'].includes(data.capture.name)?data:null;$('status').textContent='Done.'}catch(e){lastAnalysis=null;$('output').textContent=e.message;$('status').textContent='Action failed.'}finally{setBusy(false)}}
function applySerialProfile(){const p=profileCache.find(item=>item.id===$('profile').value)||{};$('serialBaud').value=String(p.serial_baud||115200);$('serialDataBits').value=String(p.serial_data_bits||8);$('serialParity').value=p.serial_parity||'N';$('serialStopBits').value=String(p.serial_stop_bits||1)}
async function loadProfiles(selectId){const profiles=await request('/api/profiles');profileCache=profiles;$('profile').replaceChildren(...profiles.map(p=>{const o=document.createElement('option');o.value=p.id;o.textContent=p.label;return o}));if(selectId&&profiles.some(p=>p.id===selectId))$('profile').value=selectId;lastAnalysis=null;$('saveFindings').disabled=true;applySerialProfile()}
async function loadSavedFindings(){const data=await request('/api/findings?profile_id='+encodeURIComponent($('profile').value));const box=$('savedFindings');box.replaceChildren();if(!data.findings.length){box.textContent='No saved findings for this profile.';return}for(const item of [...data.findings].reverse()){const card=document.createElement('div');card.style='border-top:1px solid #dbe4dd;padding:10px 0';const heading=document.createElement('strong');heading.textContent=item.confidence.toUpperCase()+' · '+item.source+' · '+item.observed_at;card.append(heading);const ul=document.createElement('ul');for(const fact of item.facts){const li=document.createElement('li');li.textContent=fact;ul.append(li)}card.append(ul);box.append(card)}}
$('scan').onclick=()=>run('Scanning router profile',()=>request('/api/report?profile='+encodeURIComponent($('profile').value)));$('profile').onchange=()=>{lastAnalysis=null;$('saveFindings').disabled=true;applySerialProfile();loadSavedFindings().catch(e=>{$('savedFindings').textContent=e.message});$('scan').click()};
$('newcase').onclick=()=>$('new-dialog').showModal();$('new-form').onsubmit=async e=>{if(e.submitter&&e.submitter.value==='cancel')return;e.preventDefault();const profile=Object.fromEntries(new FormData(e.currentTarget).entries());try{const added=await request('/api/profile',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(profile)});$('new-dialog').close();await loadProfiles(added.id);await loadSavedFindings();$('status').textContent='Router profile created.';$('scan').click()}catch(err){$('status').textContent=err.message}};
$('pick').onclick=()=>$('file').click();$('file').onchange=()=>{selectedFile=$('file').files[0]||null;$('filename').textContent=selectedFile?selectedFile.name:'No capture selected';$('analyze').disabled=!selectedFile||busy;if(selectedFile)$('status').textContent='Capture selected. Click Analyze capture.'};
$('analyze').onclick=()=>{if(!selectedFile)return;run('Analyzing capture',async()=>{if(selectedFile.size>5*1024*1024)throw new Error('Capture exceeds 5 MiB. Choose a smaller text file.');const text=await selectedFile.text();return request('/api/capture',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:selectedFile.name,text,profile_id:$('profile').value})})})};
$('checklist').onclick=()=>window.open('/checklist?profile='+encodeURIComponent($('profile').value),'_blank','noopener');$('clear').onclick=()=>{$('output').textContent='';$('status').textContent='Output cleared.'};
$('connect').onclick=()=>run('Connecting via Telnet',async()=>{const data=await request('/api/telnet/connect',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({host:$('host').value,port:$('port').value,username:$('username').value,password:$('password').value})});sessionId=data.session_id;$('password').value='';$('collect').disabled=false;$('disconnect').disabled=false;$('connect').disabled=true;return {capture:{name:'Telnet session',facts:[data.message],mib_ports_seen:[]},next_steps:[]}});
$('collect').onclick=()=>run('Collecting read-only inventory',()=>request('/api/telnet/scan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({session_id:sessionId,profile_id:$('profile').value})}));
$('disconnect').onclick=async()=>{try{await request('/api/telnet/disconnect',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({session_id:sessionId})})}finally{sessionId=null;$('connect').disabled=false;$('collect').disabled=true;$('disconnect').disabled=true;$('status').textContent='Telnet disconnected.'}};
async function refreshSerialPorts(){const data=await request('/api/serial/ports');$('serialPort').replaceChildren(...data.ports.map(p=>{const o=document.createElement('option');o.value=p.device;o.textContent=p.label;return o}));if(!data.ports.length){const o=document.createElement('option');o.value='';o.textContent='No serial devices found';$('serialPort').append(o)}$('status').textContent=data.ports.length?'Serial devices refreshed.':'No serial devices found.'}
$('serialRefresh').onclick=()=>run('Looking for serial devices',refreshSerialPorts);
$('serialStart').onclick=()=>run('Starting receive-only serial capture',async()=>{const data=await request('/api/serial/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({port:$('serialPort').value,baud:$('serialBaud').value,data_bits:$('serialDataBits').value,parity:$('serialParity').value,stop_bits:$('serialStopBits').value})});serialSessionId=data.session_id;$('serialBytes').textContent='Listening on '+data.port+' · '+data.settings+' · 0 bytes';serialTimer=setInterval(async()=>{if(!serialSessionId)return;try{const s=await request('/api/serial/status?session_id='+encodeURIComponent(serialSessionId));$('serialBytes').textContent='Listening on '+s.port+' · '+s.settings+' · '+s.bytes+' bytes'+(s.error?' · '+s.error:'')}catch(e){$('serialBytes').textContent=e.message}},1000);return {capture:{name:'Serial console capture',facts:[data.message],mib_ports_seen:[]},next_steps:[]}});
$('serialStop').onclick=()=>run('Stopping and analyzing serial capture',async()=>{clearInterval(serialTimer);const data=await request('/api/serial/stop',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({session_id:serialSessionId,profile_id:$('profile').value})});serialSessionId=null;$('serialBytes').textContent='Captured '+data.bytes+' bytes; raw serial data discarded after analysis.';return data});
$('saveFindings').onclick=async()=>{if(!lastAnalysis)return;const facts=lastAnalysis.capture.facts||[];try{$('saveFindings').disabled=true;const data=await request('/api/findings/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile_id:$('profile').value,source:lastAnalysis.capture.name,confidence:$('findingConfidence').value,facts})});lastAnalysis=null;await loadSavedFindings();$('status').textContent='Saved '+data.fact_count+' sanitized findings. Raw capture was not saved.'}catch(e){$('status').textContent=e.message;$('saveFindings').disabled=false}};
window.addEventListener('pagehide',()=>{if(sessionId)navigator.sendBeacon('/api/telnet/disconnect',JSON.stringify({session_id:sessionId}));if(serialSessionId)navigator.sendBeacon('/api/serial/stop',JSON.stringify({session_id:serialSessionId,profile_id:$('profile').value}))});
Promise.all([loadProfiles('zte-speedport-entry-2i').then(async()=>{await loadSavedFindings();$('scan').click()}),refreshSerialPorts()]).catch(e=>{$('status').textContent=e.message});
</script></body></html>"""


def list_profiles() -> list[dict]:
    profiles = [dict(ZTE_PROFILE, label="ZTE Speedport Entry 2i")]
    if CASE_DIR.is_dir():
        for profile_path in sorted(CASE_DIR.glob("*/profile.json")):
            try:
                profile = json.loads(profile_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            profile["id"] = profile_path.parent.name
            profile["label"] = "{0} {1}".format(profile.get("vendor", "Router"), profile.get("model", "" )).strip()
            profiles.append(profile)
    return profiles


def get_profile(profile_id: str) -> dict | None:
    if profile_id == ZTE_PROFILE["id"]:
        return dict(ZTE_PROFILE)
    if not re.fullmatch(r"[a-z0-9-]{1,80}", profile_id):
        return None
    path = CASE_DIR / profile_id / "profile.json"
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    profile["id"] = profile_id
    return profile


def saved_findings_path(profile_id: str) -> Path | None:
    if get_profile(profile_id) is None:
        return None
    return CASE_DIR / profile_id / "findings.json"


def read_saved_findings(profile_id: str) -> list[dict] | None:
    path = saved_findings_path(profile_id)
    if path is None:
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(payload, list):
        return []
    return [item for item in payload if isinstance(item, dict)][-100:]


def generic_report(profile: dict) -> dict:
    saved = read_saved_findings(profile.get("id", "")) or []
    facts = [fact for item in saved for fact in item.get("facts", []) if isinstance(fact, str)]
    capture = {"name": "saved sanitized findings", "facts": facts, "mib_ports_seen": []}
    reviewed_facts = [fact for item in saved if item.get("confidence") in ("partial", "confirmed") for fact in item.get("facts", []) if isinstance(fact, str)]
    mapping = netbsd_mapper.mapping_summary({"facts": reviewed_facts})
    areas = [{"area": row["area"], "status": row["status"], "finding": row["finding"] + (" " + row["next_action"] if row["status"] == "unknown" else " " + row["next_action"])} for row in mapping["areas"]]
    counts = {key: sum(1 for row in areas if row["status"] == key) for key in ("confirmed", "partial", "unknown", "unclassified")}
    gaps = [{"area": row["area"], "gap": row["next_action"]} for row in mapping["areas"] if row["status"] != "confirmed"]
    return {
        "project": "{0} {1} router mapping".format(profile.get("vendor", "Router"), profile.get("model", "" )).strip(),
        "profile": profile,
        "status_counts": counts,
        "areas": areas,
        "gaps": gaps,
        "artifacts": [],
        "next_steps": [{"area": row["area"], "action": row["next_action"]} for row in mapping["areas"] if row["status"] != "confirmed"],
        "captures": [capture] if facts else [],
        "mapping": mapping,
        "safety": "Read-only mapping profile. Add evidence only after checking its source; never write to flash during mapping.",
    }


class Handler(BaseHTTPRequestHandler):
    def _json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path
        if route == "/":
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif route == "/api/profiles":
            self._json(list_profiles())
        elif route == "/api/findings":
            profile_id = parse_qs(parsed.query).get("profile_id", [ZTE_PROFILE["id"]])[0]
            findings = read_saved_findings(profile_id)
            if findings is None:
                self._json({"error": "Router profile not found"}, 404)
            else:
                self._json({"findings": findings})
        elif route == "/api/serial/ports":
            try:
                self._json({"ports": serial_port_inventory()})
            except ValueError as error:
                self._json({"error": str(error)}, 503)
        elif route == "/api/serial/status":
            session_id = parse_qs(parsed.query).get("session_id", [""])[0]
            item = SERIAL_SESSIONS.get(session_id)
            if item is None:
                self._json({"error": "Serial capture not found. Refresh devices and start again."}, 404)
            else:
                session = item["session"]
                with session.lock:
                    byte_count = len(session.data)
                self._json({"port": session.port, "baud": session.baud, "settings": session.settings, "bytes": byte_count, "active": not session.stopped.is_set(), "error": session.error})
        elif route == "/api/report":
            profile_id = parse_qs(parsed.query).get("profile", [ZTE_PROFILE["id"]])[0]
            profile = get_profile(profile_id)
            if profile is None:
                self._json({"error": "Router profile not found"}, 404)
            elif profile_id == ZTE_PROFILE["id"]:
                report = netbsd_mapper.report_data(None)
                report["profile"] = profile
                self._json(report)
            else:
                self._json(generic_report(profile))
        elif route == "/checklist":
            profile_id = parse_qs(parsed.query).get("profile", [ZTE_PROFILE["id"]])[0]
            profile = get_profile(profile_id)
            if profile is None:
                self._json({"error": "Router profile not found"}, 404)
                return
            if profile_id == ZTE_PROFILE["id"]:
                text = netbsd_mapper.read_text(netbsd_mapper.CHECKLIST)
            else:
                report = generic_report(profile)
                text = "\n".join(["# Router mapping checklist", ""] + ["- [ ] {0}: {1}".format(item["area"], item["action"]) for item in report["areas"]])
            body = ("<!doctype html><meta charset='utf-8'><title>Checklist</title><pre>" + html.escape(text) + "</pre>").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        else:
            self._json({"error": "Not found"}, 404)

    def do_POST(self) -> None:
        route = urlparse(self.path).path
        if route not in ("/api/capture", "/api/profile", "/api/findings/save", "/api/telnet/connect", "/api/telnet/scan", "/api/telnet/disconnect", "/api/serial/start", "/api/serial/stop"):
            self._json({"error": "Not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json({"error": "Invalid content length"}, 400)
            return
        limit = MAX_CAPTURE_BYTES if route == "/api/capture" else (64 * 1024 if route == "/api/findings/save" else 16 * 1024)
        if length <= 0 or length > limit:
            self._json({"error": "Request body is empty or too large"}, 413)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            now = time.monotonic()
            for key, item in list(TELNET_SESSIONS.items()):
                if now - item["last_used"] > 300:
                    item["session"].close()
                    TELNET_SESSIONS.pop(key, None)
            for key, item in list(SERIAL_SESSIONS.items()):
                if now - item["started"] > 1800:
                    item["session"].stop()
                    SERIAL_SESSIONS.pop(key, None)
            if route == "/api/findings/save":
                profile_id = str(payload.get("profile_id", ZTE_PROFILE["id"]))
                path = saved_findings_path(profile_id)
                if path is None:
                    self._json({"error": "Router profile not found"}, 404)
                    return
                confidence = str(payload.get("confidence", "unverified"))
                if confidence not in ("unverified", "partial", "confirmed"):
                    raise ValueError("Choose a valid confidence level")
                supplied_facts = payload.get("facts")
                if not isinstance(supplied_facts, list):
                    raise ValueError("Expected a list of sanitized findings")
                facts = []
                for fact in supplied_facts[:80]:
                    if isinstance(fact, str):
                        clean = " ".join(fact.split())[:500]
                        if clean:
                            facts.append(clean)
                if not facts:
                    raise ValueError("There are no sanitized findings to save")
                source = str(payload.get("source", "capture"))[:240].replace("\\", "/").rsplit("/", 1)[-1]
                source = "".join(char for char in source if char >= " " and char != "\x7f")[:120] or "capture"
                old_findings = read_saved_findings(profile_id) or []
                record = {
                    "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
                    "source": source,
                    "confidence": confidence,
                    "facts": facts,
                }
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps((old_findings + [record])[-100:], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                self._json({"saved": True, "fact_count": len(facts), "observed_at": record["observed_at"]}, 201)
                return
            if route == "/api/serial/start":
                port = str(payload.get("port", ""))
                baud = int(payload.get("baud", 115200))
                data_bits = int(payload.get("data_bits", 8))
                parity = str(payload.get("parity", "N")).upper()
                stop_bits = float(payload.get("stop_bits", 1))
                if not 300 <= baud <= 2000000:
                    raise ValueError("Baud rate must be between 300 and 2000000")
                if data_bits not in (5, 6, 7, 8) or parity not in ("N", "E", "O") or stop_bits not in (1.0, 1.5, 2.0):
                    raise ValueError("Choose valid serial framing: 5–8 data bits, N/E/O parity, and 1/1.5/2 stop bits")
                capture_session = SerialCaptureSession(port, baud, data_bits, parity, stop_bits)
                session_id = secrets.token_urlsafe(24)
                SERIAL_SESSIONS[session_id] = {"session": capture_session, "started": time.monotonic()}
                self._json({"session_id": session_id, "port": port, "baud": baud, "settings": capture_session.settings, "message": "Listening for serial output only using {0}. No bytes were sent.".format(capture_session.settings)}, 201)
                return
            if route == "/api/serial/stop":
                session_id = str(payload.get("session_id", ""))
                item = SERIAL_SESSIONS.pop(session_id, None)
                if item is None:
                    self._json({"error": "Serial capture not found or already stopped."}, 404)
                    return
                raw_capture = item["session"].stop()
                profile_id = str(payload.get("profile_id", ZTE_PROFILE["id"]))
                profile = get_profile(profile_id)
                if profile is None:
                    self._json({"error": "Router profile not found"}, 404)
                    return
                text = raw_capture.decode("utf-8", "replace")
                capture = netbsd_mapper.inspect_capture_text(text, "serial-console-capture.txt")
                capture["facts"].insert(0, "Received {0} bytes from {1} using {2}; no serial data was written.".format(len(raw_capture), item["session"].port, item["session"].settings))
                mapping = netbsd_mapper.mapping_summary(capture)
                report = netbsd_mapper.report_data(None) if profile_id == ZTE_PROFILE["id"] else generic_report(profile)
                next_steps = report["next_steps"] if profile_id == ZTE_PROFILE["id"] else [{"area": row["area"], "action": row["next_action"]} for row in mapping["areas"]]
                self._json({"profile": profile, "capture": capture, "mapping": mapping, "bytes": len(raw_capture), "next_steps": next_steps, "gaps": report["gaps"]})
                return
            if route == "/api/telnet/connect":
                host = str(payload.get("host", "")).strip()
                port = int(payload.get("port", 23))
                username = str(payload.get("username", ""))
                password = str(payload.get("password", ""))
                if not 1 <= port <= 65535:
                    raise ValueError("Port must be between 1 and 65535")
                if any(char in username + password for char in "\r\n\x00"):
                    raise ValueError("Username and password must be single-line values")
                session = open_telnet_session(host, port, username, password)
                session_id = secrets.token_urlsafe(24)
                TELNET_SESSIONS[session_id] = {"session": session, "host": host, "port": port, "last_used": time.monotonic()}
                self._json({"session_id": session_id, "message": "Connected to {0}:{1}. Credentials were not saved.".format(host, port)}, 201)
                return

            if route == "/api/telnet/disconnect":
                session_id = str(payload.get("session_id", ""))
                item = TELNET_SESSIONS.pop(session_id, None)
                if item:
                    item["session"].close()
                self._json({"message": "Disconnected"})
                return

            if route == "/api/telnet/scan":
                session_id = str(payload.get("session_id", ""))
                item = TELNET_SESSIONS.get(session_id)
                if item is None:
                    self._json({"error": "Telnet session not found. Connect again."}, 404)
                    return
                item["last_used"] = time.monotonic()
                profile_id = str(payload.get("profile_id", ZTE_PROFILE["id"]))
                profile = get_profile(profile_id)
                if profile is None:
                    self._json({"error": "Router profile not found"}, 404)
                    return
                raw_capture = item["session"].run_inventory(include_broadcom_switch=(profile_id == ZTE_PROFILE["id"]))
                capture = netbsd_mapper.inspect_capture_text(raw_capture, "telnet-read-only-inventory.txt")
                mapping = netbsd_mapper.mapping_summary(capture)
                report = netbsd_mapper.report_data(None) if profile_id == ZTE_PROFILE["id"] else generic_report(profile)
                next_steps = report["next_steps"] if profile_id == ZTE_PROFILE["id"] else [{"area": row["area"], "action": row["next_action"]} for row in mapping["areas"]]
                self._json({"profile": profile, "capture": capture, "mapping": mapping, "next_steps": next_steps, "gaps": report["gaps"]})
                return

            if route == "/api/profile":
                vendor = str(payload.get("vendor", "")).strip()[:80]
                model = str(payload.get("model", "")).strip()[:120]
                if not vendor or not model:
                    raise ValueError("Vendor and model are required")
                slug_source = (vendor + "-" + model).lower()
                slug = re.sub(r"[^a-z0-9]+", "-", slug_source).strip("-")[:72].strip("-")
                if not slug:
                    slug = "router-" + secrets.token_hex(4)
                if slug == ZTE_PROFILE["id"]:
                    raise ValueError("That ID is reserved for the saved Speedport case")
                CASE_DIR.mkdir(parents=True, exist_ok=True)
                case_path = CASE_DIR / slug
                if case_path.exists():
                    raise ValueError("A profile with this vendor/model already exists")
                case_path.mkdir()
                profile = {"id": slug, "vendor": vendor, "model": model}
                for key in ("soc", "cpu", "architecture", "bootloader", "serial"):
                    value = str(payload.get(key, "")).strip()[:120]
                    if value:
                        profile[key] = value
                serial_baud = int(payload.get("serial_baud", 115200))
                serial_data_bits = int(payload.get("serial_data_bits", 8))
                serial_parity = str(payload.get("serial_parity", "N")).upper()
                serial_stop_bits = float(payload.get("serial_stop_bits", 1))
                if not 300 <= serial_baud <= 2000000 or serial_data_bits not in (5, 6, 7, 8) or serial_parity not in ("N", "E", "O") or serial_stop_bits not in (1.0, 1.5, 2.0):
                    raise ValueError("Invalid serial defaults for this router profile")
                profile.update({"serial_baud": serial_baud, "serial_data_bits": serial_data_bits, "serial_parity": serial_parity, "serial_stop_bits": serial_stop_bits})
                (case_path / "profile.json").write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                self._json(profile, 201)
                return

            text = payload.get("text")
            name = payload.get("name", "capture.txt")
            if not isinstance(text, str) or not isinstance(name, str):
                raise ValueError("Expected text and filename")
            capture = netbsd_mapper.inspect_capture_text(text, name)
            profile_id = str(payload.get("profile_id", ZTE_PROFILE["id"]))
            profile = get_profile(profile_id)
            if profile is None:
                self._json({"error": "Router profile not found"}, 404)
                return
            mapping = netbsd_mapper.mapping_summary(capture)
            report = netbsd_mapper.report_data(None) if profile_id == ZTE_PROFILE["id"] else generic_report(profile)
            next_steps = report["next_steps"] if profile_id == ZTE_PROFILE["id"] else [{"area": row["area"], "action": row["next_action"]} for row in mapping["areas"]]
            self._json({"profile": profile, "capture": capture, "mapping": mapping, "next_steps": next_steps, "gaps": report["gaps"]})
        except OSError as error:
                self._json({"error": "Local device, serial, network, or file error: " + str(error)}, 502)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
            self._json({"error": str(error)}, 400)

    def log_message(self, format: str, *args: object) -> None:
        # Keep captures and local request data out of terminal logs.
        return


def main() -> int:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print("Mapper UI running at http://{0}:{1}/ (loopback only; Ctrl-C to stop)".format(HOST, PORT), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        for item in TELNET_SESSIONS.values():
            item["session"].close()
        TELNET_SESSIONS.clear()
        for item in SERIAL_SESSIONS.values():
            item["session"].stop()
        SERIAL_SESSIONS.clear()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
