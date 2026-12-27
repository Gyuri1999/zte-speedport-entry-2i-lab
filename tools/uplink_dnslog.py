# uplink_dnslog.py seconds out.json: 30 DNS questions a second over en8 from one port; writes
# [time, answered] of each one.
import socket,struct,sys,time,json
SECS,OUT=int(sys.argv[1]),sys.argv[2]; idx=socket.if_nametoindex('en8')
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.setsockopt(0,25,idx); s.setblocking(False)
t0=time.time(); n=0; sent={}; got=set()
while time.time()<t0+SECS:
    if time.time()>=t0+n/30:
        try: s.sendto(struct.pack('>HHHHHH',n,0x100,1,0,0,0)+b'\x07example\x03com\x00\x00\x01\x00\x01',('1.1.1.1',53))
        except OSError: pass
        sent[n]=time.time(); n+=1
    try: got.add(struct.unpack('>H',s.recv(2000)[:2])[0])
    except OSError: time.sleep(.002)
json.dump([[sent[i],i in got] for i in sent],open(OUT,'w')); print(len(got),'of',n)
