#!/usr/bin/env python3
"""UDP against ICMP through the network the router is a client of.

From a computer whose Wi-Fi (en0) is in the same network as bnw0:
	python3 tools/uplink_udp_icmp.py 192.168.1.241
Sends both in turn, same size and rate, and prints kind, start, end, frames
sent.  Compare with the packet counter of bnw0 (it counts each frame twice).
"""
import socket,struct,sys,time
E0=socket.if_nametoindex('en0'); D=sys.argv[1]
u=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); u.setsockopt(0,25,E0)
c=socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_ICMP); c.setsockopt(0,25,E0)
def ck(b):
    s=sum(struct.unpack('!%dH'%(len(b)//2),b)); s=(s>>16)+(s&65535); s+=s>>16; return ~s&65535
q=0; out=sys.stdout
for r in range(6):
    for kind in 'UI':
        t0=time.time(); sent=0
        while time.time()-t0<1.5:
            q=(q+1)&65535
            try:
                if kind=='U': u.sendto(b'x'*400,(D,40000))
                else:
                    h=struct.pack('!BBHHH',8,0,0,77,q)+b'x'*400; h=h[:2]+struct.pack('!H',ck(h))+h[4:]; c.sendto(h,(D,0))
                sent+=1
            except OSError: pass
            time.sleep(.01)
        print('%s %.2f %.2f %d'%(kind,t0,time.time(),sent),file=out); time.sleep(1)
