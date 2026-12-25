"""Share of MCS 7 frames the phone acknowledges at the first try, with the
transmit calibration off (0) and on (1).  Sends UDP from the bench computer
through the router and reads hw.bnw0.htstats over the serial console.
usage: python3 tools/wifi_acks.py 01010
"""
import socket,time,subprocess,re
def sh(c,w): return subprocess.run(['python3','tools/sercmd.py',c,'--wait',str(w)],capture_output=True,text=True).stdout.replace('[','')
def stat():
    o=sh('sysctl -n hw.bnw0.htstats; netstat -I bnw0 | grep Link',1.6)
    p=[tuple(map(int,x.split('/'))) for x in re.search(r'tx ((?:\d+/\d+ ?)+)',o)[1].split()]
    n=re.search(r'<Link>\s+\S+\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)',o); return p,int(n[3]),int(n[4])
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.setsockopt(0,25,socket.if_nametoindex('en8')); s.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,60000)
import sys
def blast(secs=1.5,mb=8):
    t=time.time(); n=0; gap=1400*8/(mb*1e6)
    while time.time()-t<secs:
        try: s.sendto(b'\0'*1400,('192.168.1.101',9)); n+=1
        except OSError: pass
        while n*gap>time.time()-t: time.sleep(0.0005)
    time.sleep(.2)
sh('sysctl -w hw.bnw0.htmcs=7',1)
prev=stat()
for c in [int(x) for x in sys.argv[1]]:
    o=sh(f'sysctl -w hw.bnw0.txcal={c}',1.5); m=re.search(r'table (.*?)\n',o.replace('\r','')); l=f'cal{c} '
    for ant in (1,2):
        sh(f'sysctl -w hw.bnw0.txant={ant}',.8); blast(); b=stat()
        n=b[0][7][0]-prev[0][7][0]; ok=b[0][7][1]-prev[0][7][1]; prev=b
        l+=f'| chain{ant-1} MCS7 {ok}/{n} = {100*ok/max(n,1):3.0f}% '
    print(l,'|',(m[1][:34]+' '+m[1][m[1].find(', l'):] if m else '-'),flush=True)
sh('sysctl -w hw.bnw0.htmcs=-1; sysctl -w hw.bnw0.txant=3; sysctl -w hw.bnw0.txcal=0',1.5)
