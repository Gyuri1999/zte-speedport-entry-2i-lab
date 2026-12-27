"""Run a function of a MIPS object file on a model of the Wi-Fi chip's PHY and
print the PHY register, radio register and table writes that it does.

  OBJ=wl_apsta.o python3 tools/phy_emu.py FUNCTION RADIOVER BOARDFLAGS [offset=value ..]

FUNCTION takes the brcm phy_info pointer (made up here: N-PHY rev 17, radio 2057
rev 14, channel 11, 20 MHz; offset=value sets a byte of it: 19004=1 internal PA,
303=4 antenna switch isolation, 225=1 all tables).  Boardflags is at shared+80,
boardflags2 at shared+84.  The object file is Broadcom's and not in this repository.
Big-endian objects work too: linked with ld -r, the b43 files of our own kernel
can be run the same way, with hook() replaced by one for bnw_reg_*(), to compare
both final states.
"""
import struct,sys,collections
import os
OBJ=os.environ.get('OBJ','wl.o'); BE=open(OBJ,'rb').read(6)[5]==2; X='>' if BE else '<'; BO='big' if BE else 'little'
D=open(OBJ,'rb').read()
sho,=struct.unpack_from(X+'I',D,32); shn,=struct.unpack_from(X+'H',D,48); shs,=struct.unpack_from(X+'H',D,50)
S=[struct.unpack_from(X+'10I',D,sho+40*i) for i in range(shn)]
st=S[shs][4]; cs=lambda o:D[o:D.index(b'\0',o)].decode()
nm=[cs(st+s[0]) for s in S]
mem=bytearray(0x1200000); base={}; p=0x1000
for i,s in enumerate(S):
    if s[2]&2 and s[5]:
        p=(p+255)&~255; base[i]=p
        if s[1]!=8: mem[p:p+s[5]]=D[s[4]:s[4]+s[5]]
        p+=s[5]
sym=next(s for s in S if s[1]==2); ss=S[sym[6]][4]; Y=[]
ext={}; addr={}; name={}; fake=0x1100000
for k in range(sym[5]//16):
    n,v,z,inf,o,sx=struct.unpack_from(X+'IIIBBH',D,sym[4]+16*k); n=cs(ss+n)
    if sx in base: a=base[sx]+v
    elif sx==0xfff1: a=v
    else: 
        fake+=16; a=fake; ext[a]=n
    Y.append(a)
    if inf&15==2: name[a]=n
    if n and n not in addr: addr[n]=a
u32=lambda a:struct.unpack_from(X+'I',mem,a)[0]
def w32(a,v): struct.pack_into(X+'I',mem,a,v&0xffffffff)
for s in S:
    if s[1]!=9 or s[7] not in base: continue
    b=base[s[7]]; hi=[]
    for k in range(s[5]//8):
        o,i=struct.unpack_from(X+'II',D,s[4]+8*k); t=i&255; v=Y[i>>8]; a=b+o; x=u32(a)
        if t==2: w32(a,x+v)
        elif t==4: w32(a,x&0xfc000000|((((x&0x3ffffff)<<2)+v)>>2)&0x3ffffff)
        elif t==5: hi.append((a,x,i>>8))
        elif t==6:
            lo=(x&0xffff)-(0x10000 if x&0x8000 else 0)
            for(ha,hx,hs) in hi:
                if hs==i>>8:
                    f=((hx&0xffff)<<16)+lo+v; w32(ha,hx&0xffff0000|((f+0x8000)>>16)&0xffff)
            hi=[q for q in hi if q[2]!=i>>8]
            f=lo+v; w32(a,x&0xffff0000|f&0xffff)
        elif t not in(0,37): pass
def sx(v,b=16): return v-(1<<b) if v>>(b-1)&1 else v
PI=0x1001000; SH=0x1010000; STK=0x10f0000; HEAP=0x1020000
phy=collections.defaultdict(int); rad=collections.defaultdict(int); tab={}
log=[]; reads=collections.Counter(); quiet=False; writesmem=[]
def L(*a): log.append(' '.join(a))
def pw(g,v):
    phy[g]=v
    if g==0x73:
        A=phy[0x72]; tab[(A>>10,A&0x3ff)]=phy[0x74]<<16|v; phy[0x72]=A+1; phy[0x74]=0
def pr(g):
    if g==0x73:
        A=phy[0x72]; x=tab.get((A>>10,A&0x3ff),0); phy[0x74]=x>>16; phy[0x72]=A+1; return x&0xffff
    return phy[g]
def hook(n,r):
    a=r[4:8]; st=lambda k:u32(r[29]+4*k); h=lambda x:'%x'%(x&0xffff)
    if n=='phy_reg_read': return pr(a[1]&0xffff)
    if n=='read_radio_reg': 
        L('  radio?',h(a[1]),'->',h(rad[a[1]&0xffff])); return rad[a[1]&0xffff]
    if n in('phy_reg_write','write_radio_reg','phy_reg_and','phy_reg_or','and_radio_reg','or_radio_reg','phy_reg_mod','mod_radio_reg'):
        d=phy if n.startswith('phy') else rad; k='phy' if d is phy else 'radio'; g=a[1]&0xffff; v=a[2]&0xffff; o=d[g]
        if 'mod' in n: d[g]=o&~v|(a[3]&v); L(k,h(g),'mask',h(v),'=',h(a[3]))
        elif 'and' in n: d[g]=o&v; L(k,h(g),'&=',h(v))
        elif '_or' in n or n.startswith('or'): d[g]=o|v; L(k,h(g),'|=',h(v))
        else:
            if d is phy: pw(g,v)
            else: d[g]=v
            if g not in(0x72,0x73,0x74) or d is rad: L(k,h(g),'=',h(v))
        return 0
    if n in('wlc_phy_table_write_nphy','wlc_phy_table_read_nphy'):
        w=st(4); q=st(5); s=[]
        for i in range(a[2]):
            key=(a[1],a[3]+i)
            if 'write' in n: v=int.from_bytes(mem[q+i*w//8:q+(i+1)*w//8],BO); tab[key]=v
            else: v=tab.get(key,0); mem[q+i*w//8:q+(i+1)*w//8]=v.to_bytes(w//8,BO)
            s.append('%x'%v)
        L('table' if 'write' in n else '  table?','%d'%a[1],hex(a[3]),'w%d'%w,':',*s); return 0
    if n in('wlc_phy_set_rfseq_nphy',):
        c=st(4); L('rfseq',str(a[1]),'ev',mem[a[2]:a[2]+c].hex(' '),'dly',mem[a[3]:a[3]+c].hex(' ')); return 0
    if n in STUB: L('call',n,*map(h,a[1:4])); return STUB[n]
    return None
STUB={k:0 for k in('wlc_phy_stay_in_carriersearch_nphy','wlc_phy_classifier_nphy','wlapi_bmac_mhf','wlapi_bmac_write_shm','wlapi_bmac_read_shm','wlc_phy_force_rfseq_nphy','wlc_phy_resetcca_nphy','wlc_phy_init_hw_antsel')}
def mread(a,n):
    if PI<=a<PI+0xf000 : reads['pi+%d'%(a-PI)]+=1
    elif SH<=a<SH+0x1000: reads['sh+%d'%(a-SH)]+=1
    return int.from_bytes(mem[a:a+n],BO)
def run(f,args,maxn=3000000):
    r=[0]*32; r[29]=STK; r[31]=0xdead0; r[4:4+len(args)]=args; pc=addr[f]; hi=lo=0; nx=pc+4; M=0xffffffff
    for _ in range(maxn):
        if pc==0xdead0: return r[2]
        if pc in name or pc in ext:
            n=name.get(pc) or ext[pc]; v=hook(n,r)
            if v is None and pc in ext: L('EXT',n,*['%x'%x for x in r[4:8]]); v=0
            if v is not None: r[2]=v&M; pc=r[31]; nx=pc+4; continue
        if pc>len(mem)-8: raise SystemExit('pc %x from %x\n%s'%(pc,prev,'\n'.join(log[-8:])))
        prev=pc; i=u32(pc); op=i>>26; s=i>>21&31; t=i>>16&31; d=i>>11&31; sa=i>>6&31; im=i&0xffff; si=sx(im); fn=i&63
        n2=nx+4; S_=r[s]; T_=r[t]; ss_=sx(S_,32); ts=sx(T_,32); cur=pc
        if op==0:
            if fn==0:r[d]=T_<<sa&M
            elif fn==2:r[d]=(T_>>sa|T_<<(32-sa))&M if s&1 else T_>>sa
            elif fn==3:r[d]=ts>>sa&M
            elif fn==4:r[d]=T_<<(S_&31)&M
            elif fn==6:r[d]=T_>>(S_&31)
            elif fn==7:r[d]=ts>>(S_&31)&M
            elif fn==8:n2=S_
            elif fn==9:r[d or 31]=pc+8; n2=S_
            elif fn==10:
                if T_==0:r[d]=S_
            elif fn==11:
                if T_:r[d]=S_
            elif fn==16:r[d]=hi
            elif fn==17:hi=S_
            elif fn==19:lo=S_
            elif fn==18:r[d]=lo
            elif fn in(24,25):
                m=ss_*ts if fn==24 else S_*T_; lo=m&M; hi=m>>32&M
            elif fn in(26,27):
                if T_:
                    if fn==26:
                        q=abs(ss_)//abs(ts); q=-q if (ss_<0)!=(ts<0) else q; lo=q&M; hi=(ss_-q*ts)&M
                    else: lo=S_//T_; hi=S_%T_
            elif fn in(32,33):r[d]=S_+T_&M
            elif fn in(34,35):r[d]=S_-T_&M
            elif fn==36:r[d]=S_&T_
            elif fn==37:r[d]=S_|T_
            elif fn==38:r[d]=S_^T_
            elif fn==39:r[d]=~(S_|T_)&M
            elif fn==42:r[d]=int(ss_<ts)
            elif fn==43:r[d]=int(S_<T_)
            elif fn==15:pass
            elif fn==52:
                if S_==T_: L('teq at','%x'%pc)
            elif fn==13:raise SystemExit('break %x'%pc)
            else:raise SystemExit('fn %d at %x'%(fn,pc))
        elif op==1:
            c=ss_<0 if t&1==0 else ss_>=0
            if t&16:r[31]=pc+8
            if c:n2=pc+4+si*4
            elif t&2: nx=pc+8; n2=pc+12
        elif op in(2,3):
            if op==3:r[31]=pc+8
            n2=(pc+4)&0xf0000000|(i&0x3ffffff)<<2
        elif op==4:n2=pc+4+si*4 if S_==T_ else n2
        elif op==5:n2=pc+4+si*4 if S_!=T_ else n2
        elif op==6:n2=pc+4+si*4 if ss_<=0 else n2
        elif op==7:n2=pc+4+si*4 if ss_>0 else n2
        elif op in(20,21,22,23):
            c={20:S_==T_,21:S_!=T_,22:ss_<=0,23:ss_>0}[op]
            if c:n2=pc+4+si*4
            else: nx=pc+8; n2=pc+12
        elif op in(8,9):r[t]=S_+si&M
        elif op==10:r[t]=int(ss_<si)
        elif op==11:r[t]=int(S_<(si&M))
        elif op==12:r[t]=S_&im
        elif op==13:r[t]=S_|im
        elif op==14:r[t]=S_^im
        elif op==15:r[t]=im<<16
        elif op==28:
            if fn==2:r[d]=ss_*ts&M
            elif fn in(0,1,4,5):
                m=ss_*ts if fn in(0,4) else S_*T_; w=(hi<<32|lo)+(m if fn<4 else -m); lo=w&M; hi=w>>32&M
            elif fn==32:r[d]=32-S_.bit_length()
            else:raise SystemExit('sp2 %d'%fn)
        elif op==31:
            if fn==0:r[t]=S_>>sa&((1<<d+1)-1)
            elif fn==4:m=((1<<d-sa+1)-1)<<sa; r[t]=T_&~m|S_<<sa&m
            elif fn==32:
                r[d]={16:sx(T_&255,8)&M,24:sx(T_&65535)&M,2:(T_&0xff00ff)<<8|T_>>8&0xff00ff}[sa]
            else:raise SystemExit('sp3 %d'%fn)
        else:
            a=S_+si&M
            if op==32:r[t]=sx(mread(a,1),8)&M
            elif op==33:r[t]=sx(mread(a,2))&M
            elif op==35:r[t]=mread(a,4)
            elif op==36:r[t]=mread(a,1)
            elif op==37:r[t]=mread(a,2)
            elif op==40:mem[a]=T_&255
            elif op==41:struct.pack_into(X+'H',mem,a,T_&65535)
            elif op==43:w32(a,T_)
            elif BE and op in(34,38,42,46):
                k=a&3; x=u32(a&~3)
                if op==34: r[t]=(x<<8*k|T_&((1<<8*k)-1))&M
                elif op==38: r[t]=x>>(24-8*k)|T_&~(M>>(24-8*k))&M
                elif op==42: w32(a&~3,x&~(M>>8*k)&M|T_>>8*k)
                else: w32(a&~3,x&((1<<(24-8*k))-1)|T_<<(24-8*k)&M)
            elif op==34: # lwl LE
                k=a&3; x=u32(a&~3); r[t]=(x<<(24-8*k)|T_&((1<<(24-8*k))-1))&M
            elif op==38: k=a&3; x=u32(a&~3); r[t]=x>>8*k|(T_&~(M>>8*k)&M)
            elif op==42: k=a&3; x=u32(a&~3); w32(a&~3,x&~(M>>(24-8*k))|T_>>(24-8*k))
            elif op==46: k=a&3; x=u32(a&~3); w32(a&~3,x&((1<<8*k)-1)|T_<<8*k&M)
            else:raise SystemExit('op %d at %x'%(op,pc))
        r[0]=0; pc,nx=nx,n2
    print('stopped after',maxn)
def setup(rev,rrev,rver,chanspec,chip,bf,bf2,ipa=1):
    w32(PI+28,SH); w32(PI+192,rev); mem[PI+200]=rrev; mem[PI+201]=rver; struct.pack_into(X+'H',mem,PI+218,chanspec)
    w32(SH+40,chip); w32(SH+76,bf); w32(SH+80,bf2)
if __name__=='__main__':
    f=sys.argv[1]; setup(17,14,int(sys.argv[2]),0x100b,43217,0,int(sys.argv[3],0))
    for e in sys.argv[4:]:
        o,v=e.split('='); o=int(o); mem[PI+o]=int(v,0)
    print('ret',run(f,[PI,1,0,0]))
    print('\n'.join(log)); print('reads',dict(reads))
