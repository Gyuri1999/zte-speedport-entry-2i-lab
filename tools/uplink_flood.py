# phases of 12 s from T: idle, icmp, dns, icmp, dns; 40 requests a second, bound to the cable
import socket,time,sys,struct,subprocess,re,threading
T=int(sys.argv[1]); IDX=socket.if_nametoindex('en8')
def dns(port_mode):
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.setsockopt(socket.IPPROTO_IP,25,IDX); s.setblocking(False); s.bind(('192.168.1.100',0))
    q=lambda i: struct.pack('>HHHHHH',i,0x100,1,0,0,0)+b'\x07example\x03com\x00\x00\x01\x00\x01'
    got={}; n=0; t0=time.time()
    while time.time()-t0<10:
        if n<360 and time.time()-t0>=n/40: s.sendto(q(n),('1.1.1.1',53)); n+=1
        try: got[struct.unpack('>H',s.recv(2000)[:2])[0]]=time.time()-t0
        except BlockingIOError: time.sleep(.002)
    b=[sum(1 for i in got if k*40<=i<k*40+40) for k in range(9)]
    return 'dns %d/%d per s %s'%(len(got),n,b)
def icmp():
    o=subprocess.run(['ping','-b','en8','-c','360','-i','0.025','-W','1000','-s','40','1.1.1.1'],capture_output=True,text=True)
    o=o.stdout+o.stderr; sq=[int(x) for x in re.findall(r'icmp_seq=(\d+) ttl',o)]
    return 'icmp %d/360 per s %s'%(len(set(sq)),[sum(1 for i in set(sq) if k*40<=i<k*40+40) for k in range(9)]) + ('' if sq else o[-150:])
for i,p in enumerate(['idle','icmp','dns','icmp','dns']):
    time.sleep(max(0,T+i*12+1.5-time.time()))
    print(i,'idle' if p=='idle' else icmp() if p=='icmp' else dns(0),flush=True)
