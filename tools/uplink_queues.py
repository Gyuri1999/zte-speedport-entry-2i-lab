# UDP of four priorities (DSCP) from en0, over the home network, to the uplink address of the
# Speedport; count what arrives with the panel tool sniff on bnw0, udp portrange 40200-40203.
import socket,time
idx=socket.if_nametoindex('en0'); S=[]
for p,t in ((40200,0),(40201,0x20),(40202,0xa0),(40203,0xc0)):
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.setsockopt(0,25,idx); s.setsockopt(0,3,t); S.append((s,p))
t0=time.time(); n=0
while time.time()<t0+52:
    if time.time()>=t0+n/5:
        for s,p in S:
            try: s.sendto(b'x'*61,('192.168.1.241',p))
            except OSError: pass
        n+=1
    time.sleep(.01)
print(n)
