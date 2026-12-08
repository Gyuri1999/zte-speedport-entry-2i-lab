#!/usr/bin/env python3
"""Log in to the stock firmware by telnet and start NetBSD from RAM.

The password is never stored in this folder: it is read from the macOS
Keychain (service "speedport-telnet"), or asked for if it is not there.
Store it once with:
    security add-generic-password -a admin -s speedport-telnet -w
"""
import getpass, socket, subprocess, sys, time

HOST, PORT, USER = "192.168.1.1", 23, "admin"
SERVICE = "speedport-telnet"
CMDS = [
    ("cd /var", 10),
    ("tftp -g -r spkboot.ko -l spkboot.ko 192.168.1.2 6969", 120),
    ("tftp -g -r go.sh -l go.sh 192.168.1.2 6969", 30),
    ("ls -l /var/spkboot.ko /var/go.sh", 10),
]

def password():
    r = subprocess.run(["security", "find-generic-password", "-a", USER,
                        "-s", SERVICE, "-w"], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        return r.stdout.strip()
    return getpass.getpass("Router telnet password: ")

def connect():
    print("waiting for the stock firmware at %s ..." % HOST, flush=True)
    for _ in range(120):
        try:
            return socket.create_connection((HOST, PORT), timeout=3)
        except OSError:
            time.sleep(2)
    sys.exit("no answer from %s:%d" % (HOST, PORT))

def strip_iac(b):
    out, i = bytearray(), 0
    while i < len(b):
        if b[i] == 0xff and i + 2 < len(b) + 1:
            i += 3
        else:
            out.append(b[i]); i += 1
    return bytes(out)

def expect(s, what, timeout, show=True):
    buf, end = b"", time.time() + timeout
    s.settimeout(1)
    while time.time() < end:
        try:
            d = s.recv(4096)
        except socket.timeout:
            continue
        if not d:
            break
        d = strip_iac(d)
        buf += d
        if show:
            sys.stdout.write(d.decode("latin-1")); sys.stdout.flush()
        if any(w in buf for w in what):
            return buf
    sys.exit("\ntimeout waiting for %r" % (what,))

def main():
    pw = password()
    s = connect()
    expect(s, [b"ogin:"], 30)
    s.sendall(USER.encode() + b"\n")
    expect(s, [b"assword:"], 15)
    s.sendall(pw.encode() + b"\n")
    buf = expect(s, [b"# ", b"ogin:", b"incorrect"], 20, show=False)
    if b"# " not in buf:
        sys.exit("login refused")
    print("logged in")
    for cmd, t in CMDS:
        s.sendall(cmd.encode() + b"\n")
        buf = expect(s, [b"\n# "], t)
        if b"timeout" in buf or b"No such file" in buf or b"error" in buf:
            sys.exit("\nfailed: " + cmd)
    s.sendall(b"sh /var/go.sh &\n")
    time.sleep(2)
    print("\nNetBSD is starting; watch the serial log.")

if __name__ == "__main__":
    main()
