#!/usr/bin/env python3
"""Log in to the stock firmware by telnet and start NetBSD from RAM.

The password is never stored in this folder: it is read from the macOS
Keychain (service "speedport-telnet"), or asked for if it is not there.
Store it once with:
    security add-generic-password -a admin -s speedport-telnet -w
"""
import atexit, getpass, os, socket, subprocess, sys, time

HOST, PORT, USER = "192.168.1.1", 23, "admin"
SERVICE = "speedport-telnet"
TFTPPORT = 6969
LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ["spkboot.ko", "go.sh"]
OUT = os.environ.get("TFTP_OUT", LAB + "/loader/tftp/out")

TFTP, server = "", None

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

def run(s, cmd, t):
    s.sendall(cmd.encode() + b"\n")
    return expect(s, [b"\n# "], t).decode("latin-1")

def sent(name):
    """sizes of this file that the TFTP server says it has delivered"""
    try:
        with open(os.path.join(OUT, "..", "sent.log")) as f:
            return [int(l.split()[1]) for l in f if l.split()[0] == name]
    except FileNotFoundError:
        return []

def fetch(s, name):
    """
    Get a file into /var and make sure all of it arrived.  Ask the TFTP
    server, not the router: its "ls -l" shows a wrong size (always 10).
    """
    want = os.path.getsize(os.path.join(OUT, name))
    for _ in range(3):
        before = len(sent(name))
        run(s, "rm -f /var/" + name, 10)
        run(s, "tftp -g -r %s -l %s %s" % (name, name, TFTP), 120)
        time.sleep(0.5)
        if sent(name)[before:] == [want]:
            print("\n%s: %d bytes delivered" % (name, want), flush=True)
            return
        print("\n%s was not delivered, trying again" % name, flush=True)
        time.sleep(2)
    sys.exit("\n%s did not arrive; NetBSD was not started, nothing changed." % name)

def serve(mine):
    """the TFTP server for the files, on this computer's address there"""
    global TFTP, server
    if server is not None:
        return
    TFTP = "%s %d" % (mine, TFTPPORT)
    server = subprocess.Popen([sys.executable, LAB + "/tools/bench_tftpd.py",
                               mine, str(TFTPPORT), os.path.dirname(OUT)],
                              stdout=subprocess.DEVNULL)
    atexit.register(server.terminate)
    time.sleep(0.7)
    if server.poll() is not None:
        sys.exit("the TFTP server did not start on %s; is another one running?" % TFTP)

def main():
    pw = password()
    for attempt in range(3):
        s = connect()
        serve(s.getsockname()[0])
        expect(s, [b"ogin:"], 30)
        s.sendall(USER.encode() + b"\n")
        expect(s, [b"assword:"], 15)
        s.sendall(pw.encode() + b"\n")
        buf = expect(s, [b"# ", b"ogin:", b"incorrect"], 20, show=False)
        if b"# " in buf:
            break
        s.close()
        print("\nthe router refused this password", flush=True)
        if attempt == 2:
            sys.exit("giving up; nothing changed")
        # asked here, so that it never ends up on the shell's command line
        pw = getpass.getpass("Router telnet password, again: ")
    print("logged in")
    run(s, "cd /var", 10)
    for name in FILES:
        fetch(s, name)
    s.sendall(b"sh /var/go.sh &\n")
    time.sleep(2)
    print("\nNetBSD is starting; watch the serial log.")

if __name__ == "__main__":
    main()
