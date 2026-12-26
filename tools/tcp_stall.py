#!/usr/bin/env python3
"""Catch the phases in which TCP and UDP stall through the repeater.

From a computer whose cable to the router is en8: one TCP connection and one
ping every 2 s; after four failed connections in a row the same to several
addresses, one at a time.  See docs/wifi-repeater.md.
"""
import subprocess,time,socket
from concurrent.futures import ThreadPoolExecutor as P
def tcp(h,p,t=2):
    s=socket.socket(); s.setsockopt(0,25,socket.if_nametoindex('en8')); s.settimeout(t)
    try: s.connect((h,p)); return 1
    except OSError: return 0
    finally: s.close()
def udp(h):
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.setsockopt(0,25,socket.if_nametoindex('en8')); s.settimeout(2)
    try: s.sendto(b'\x12\x34\x01\0\0\1\0\0\0\0\0\0\4iana\3org\0\0\1\0\1',(h,53)); s.recv(900); return 1
    except OSError: return 0
    finally: s.close()
def ping(h,n=56): return int(subprocess.run(['ping','-b','en8','-c','1','-t','2','-s',str(n),h],capture_output=True).returncode==0)
t0=time.time(); f=0; seq=''
with P(12) as x:
    while time.time()-t0<100 and f<4:
        t=time.time(); a=x.submit(tcp,'1.1.1.1',80); b=x.submit(ping,'1.1.1.1'); r=a.result(); seq+='Tt'[1-r]+'Pp'[1-b.result()]+' '; f=0 if r else f+1
        time.sleep(max(0,2.1-(time.time()-t)))
    print('low rate (T/P ok, t/p lost):',seq); print('trapped' if f>=4 else 'no failure phase')
    if f>=4:
        C=[('tcp 1.1.1.1',tcp,('1.1.1.1',80)),('tcp 9.9.9.9',tcp,('9.9.9.9',443)),('tcp 8.8.8.8',tcp,('8.8.8.8',443)),('udp 1.1.1.1',udp,('1.1.1.1',)),('udp 8.8.8.8',udp,('8.8.8.8',)),('ping 1.1.1.1',ping,('1.1.1.1',)),('ping 8.8.8.8',ping,('8.8.8.8',)),('ping len12',ping,('1.1.1.1',12))]
        R={c[0]:'' for c in C}
        for i in range(12):          # one at a time, 0.25 s apart: keep the rate low
            fs=[]
            for c in C: fs.append((c[0],x.submit(c[1],*c[2]))); time.sleep(.25)
            for n,q in fs: R[n]+='#' if q.result() else '.'
        for n,r in R.items(): print('%-13s %s'%(n,r))
