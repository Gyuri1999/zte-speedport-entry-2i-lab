"""air_rts.py capture.txt offset phases.json dns.json

RTS frames of the access point to the Speedport and how many it answered with
CTS, by signal, from a capture on a Linux radio beside the Speedport:

  iw phy phy0 interface add mon0 type monitor flags control
  tcpdump -i mon0 -s 130 -w air.pcap '(wlan addr1 M) or (wlan addr2 M) or
      (type mgt subtype beacon and wlan addr2 B) or (type ctl and wlan addr1 B)'
  tshark -r air.pcap -T fields -E separator='|' -e frame.time_epoch
      -e wlan.fc.type_subtype -e wlan.ta -e wlan.ra -e wlan_radio.data_rate
      -e wlan_radio.signal_dbm > capture.txt

M is the Wi-Fi address of the Speedport, in the file m.txt; B the one of the access
point, in b.txt; keep both out of Git.  offset: clock of the radio minus ours.
phases: [[name, start, end], ...]; dns.json is from uplink_dnslog.py.  A CTS does
not say who sent it, so only strong ones (-55 dBm and up) count as ours.
"""
import sys,json,collections
M=open('m.txt').read().strip(); B=open('b.txt').read().strip(); off=float(sys.argv[2])
R=[l.rstrip('\n').split('|') for l in open(sys.argv[1])]; sg=lambda r:int((r[5] or '-99').split(',')[0])
E=[]
for i,r in enumerate(R):
    if r[1]!='0x001b' or r[2]!=B or r[3]!=M: continue
    q=R[i+1] if i+1<len(R) else r
    ok=q[1]=='0x001c' and q[3]==B and sg(q)>-56 and float(q[0])-float(r[0])<4e-4
    E.append((float(r[0])-off,ok,r[4] in('1','2','5.5','11'),sg(r)))
d=json.load(open(sys.argv[4]))
for n,a,b in json.loads(sys.argv[3]):
    x=[e for e in E if a+.2<=e[0]<b]; g=[z for t,z in d if a+.2<=t<b]; s=''
    for nm,w in (('CCK',True),('OFDM',False)):
        y=[e for e in x if e[2]==w]; s+=' %s %d/%d'%(nm,sum(e[1] for e in y),len(y))
        if not w:
            h=collections.defaultdict(lambda:[0,0])
            for e in y: h[e[3]//3*3][0]+=e[1]; h[e[3]//3*3][1]+=1
            s+=' {'+' '.join('%d:%d/%d'%(k,*h[k]) for k in sorted(h) if h[k][1]>4)+'}'
    print('%-7s dns %3d/%d'%(n,sum(g),len(g)),s)
h=collections.defaultdict(lambda:[0,0])
for e in E:
    if not e[2]: h[e[3]//2*2][0]+=e[1]; h[e[3]//2*2][1]+=1
print('all OFDM by signal',{k:(v[0],v[1],'%.1f%%'%(100*v[0]/v[1])) for k,v in sorted(h.items())})
