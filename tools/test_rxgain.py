#!/usr/bin/env python3
"""Run bnw_nphy_rxgain() of the bnw(4) driver on this computer, on made-up
PHY registers and tables: each set gives the values of brcmsmac, set 0 brings
back the first ones, whatever the order.

usage: python3 tools/test_rxgain.py /path/to/netbsd/src
"""
import os, re, subprocess, sys, tempfile
s = open(sys.argv[1] + "/sys/external/gpl2/b43/b43_phy_n.c").read()
code = s[s.index("static const u16 bnw_rxgain_regs[]"):]
C = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define NL80211_BAND_2GHZ 0
#define B43_RFSEQ_RESET2RX 1
#define B43_NTAB8(t,o) (((t)<<10)|(o))
struct nphy { u16 clip_state[2]; };
struct sprom { struct { struct { u8 tr_iso; } ghz2; } fem; }; struct bdev { struct sprom *bus_sprom; };
struct b43_wldev { struct { int rev; struct nphy *n; } phy; void *wl; struct bdev *dev; };
static u16 P[0x400]; static u8 T[4][0x80]; static int deaf; static u32 T16[0x200]; static int nseq, tail;
#define B43_NTAB32(t,o) (((t)<<10)|(o))
static void b43_ntab_write(struct b43_wldev *d,u32 o,u32 v){assert(deaf&&o>>10==16);T16[o&1023]=v;}
#define b43_current_band(w) 0
#define b43_is_40mhz(d) 0
static u16 b43_phy_read(struct b43_wldev *d,u16 r){assert(r!=0x27&&r!=0x3d);return P[r];}
static void b43_phy_write(struct b43_wldev *d,u16 r,u16 v){P[r]=v;}
static void b43_phy_set(struct b43_wldev *d,u16 r,u16 v){P[r]|=v;}
static void b43_phy_maskset(struct b43_wldev *d,u16 r,u16 m,u16 v){P[r]=(P[r]&m)|v;}
static void b43_ntab_read_bulk(struct b43_wldev *d,u32 o,unsigned n,void *p){assert(deaf&&(o&1023)+n<=0x80);memcpy(p,&T[o>>10][o&1023],n);}
static void b43_ntab_write_bulk(struct b43_wldev *d,u32 o,unsigned n,const void *p){assert(deaf&&(o&1023)+n<=0x80);memcpy(&T[o>>10][o&1023],p,n);}
static void b43_nphy_stay_in_carrier_search(struct b43_wldev *d,bool on){
 if(on){assert(!deaf++);d->phy.n->clip_state[0]=P[0x2c];d->phy.n->clip_state[1]=P[0x42];P[0x2c]=P[0x42]=0xffff;}
 else{assert(!--deaf);P[0x2c]=d->phy.n->clip_state[0];P[0x42]=d->phy.n->clip_state[1];}}
static void b43_nphy_force_rf_sequence(struct b43_wldev *d,int s){assert(!deaf);}
static void b43_nphy_set_rf_sequence(struct b43_wldev *d,u8 c,const u8 *e,const u8 *t,u8 n){assert(deaf);
 if(c==1){assert(n==7&&!memcmp(e,"\4\3\5\2\1\x8\x1f",7)&&!memcmp(t+1,"\4\4\4\4\6\1",6));tail=t[0];return;}
 assert(c==5&&n==3&&!memcmp(e,"\7\x8\xe",3)&&!memcmp(t,"\6\xf\1",3));nseq++;}
#define B43_SHM_SHARED 1
#define B43_SHM_SH_HOSTF4 0x78
#define B43_SHM_SH_HOSTF5 0xd4
#define BNW_TXSET_TAIL 1
#define BNW_TXSET_CCK1 2
static u16 M[0x100];
static u16 b43_shm_read16(struct b43_wldev *d,u16 r,u16 o){assert(!deaf&&r==1);return M[o];}
static void b43_shm_write16(struct b43_wldev *d,u16 r,u16 o,u16 v){assert(!deaf&&r==1);M[o]=v;}
''' + code + r'''
int main(void){
 struct nphy n; struct sprom sp={{{4}}}; struct bdev bd={&sp}; struct b43_wldev d={{17,&n},0,&bd}; char b[512];
 static u16 P0[0x400],Px[0x400]; static u8 T0[4][0x80],Tx[4][0x80];
 int i,seq[]={0,1,3,2,1,2,3,3,0};
 for(i=0;i<0x400;i++)P[i]=i*40503u; for(i=0;i<4*0x80;i++)((u8*)T)[i]=i*31+7;
 memcpy(P0,P,sizeof P);memcpy(T0,T,sizeof T);
 for(i=0;i<9;i++){
  assert(bnw_nphy_rxgain(&d,seq[i])==0&&bnw_nphy_rxshow(&d,b,sizeof b)==0&&strlen(b)<500);
  memcpy(Px,P0,sizeof P);memcpy(Tx,T0,sizeof T);
  if(seq[i]==3)Px[0x2c]=Px[0x42]=0xffff;
  else if(seq[i]>0){Px[0x1c]|=0x2000;Px[0x32]|=0x2000;Px[0x289]=(Px[0x289]&0xff00)|0x46;}
  if(seq[i]==1){Px[0x283]=(Px[0x283]&0xff00)|0x40;
   Px[0x300]=(Px[0x300]&~63)|13;Px[0x301]=(Px[0x301]&~63)|13;
   memcpy(&Tx[0][8],"\x09\x0e\x13\x18",4);memcpy(&Tx[1][8],"\x09\x0e\x13\x18",4);}
  if(seq[i]==2){Px[0x283]=(Px[0x283]&0xff00)|0x3c;Px[0x280]=(Px[0x280]&0xff00)|0x3c;
   Px[0x300]=(Px[0x300]&~63)|18;Px[0x301]=(Px[0x301]&~63)|18;
   Px[0x37]=Px[0x2ad]=0x74;Px[0x38]=Px[0x2ae]=0x18;Px[0x2b]=Px[0x41]=0xe8;
   for(int c=0;c<2;c++){memcpy(&Tx[c][8],"\x08\x0d\x11\x16",4);memcpy(&Tx[c][16],"\xfe\x07\x0b\x0f",4);
    memcpy(&Tx[c][32],"\xfc\xff\x02\x05\x05\x05\x05\x05\x05\x05",10);
    memcpy(&Tx[c+2][32],"\0\1\2\3\3\3\3\3\3\3",10);}}
  assert(!memcmp(P,Px,sizeof P)&&!memcmp(T,Tx,sizeof T));
 }
 /* single values: only known places, check writes nothing, set 0 restores */
 assert(bnw_nphy_rxset(&d,-1,0x0a,0,false)==-EINVAL&&bnw_nphy_rxset(&d,0,7,0,false)==-EINVAL);
 assert(bnw_nphy_rxset(&d,2,8,0,false)==-EINVAL&&bnw_nphy_rxset(&d,1,0x2a,0,false)==-EINVAL&&bnw_nphy_rxset(&d,4,0x20,0,false)==-EINVAL&&bnw_nphy_rxset(&d,0,8,0x100,false)==-EINVAL);
 assert(bnw_nphy_rxset(&d,-1,0x2c,0x55,true)==0&&!memcmp(P,P0,sizeof P));
 assert(bnw_nphy_rxset(&d,-1,0x2c,0x55,false)==0&&P[0x2c]==0x55&&bnw_nphy_rxset(&d,-1,0x27,0,true)==-EINVAL&&bnw_nphy_rxset(&d,3,0x29,9,false)==0&&T[3][0x29]==9);
 assert(bnw_nphy_rxgain(&d,0)==0&&!memcmp(P,P0,sizeof P)&&!memcmp(T,T0,sizeof T));
 /* set 5: only what the vendor driver writes; set 0 brings back all that is read */
 {static const u16 wo[]={0x36,0x2ac,0x169,0x30a,0x308,0x9f,0x1df,0x1e1},wv[]={0x44,0x44,0x1f02,1,0x34,1,0x1591,0x1591};
  assert(bnw_nphy_rxgain(&d,5)==0&&nseq==1);memcpy(Px,P0,sizeof P);memcpy(Tx,T0,sizeof T);
  for(i=0;i<8;i++)Px[wo[i]]=wv[i];
#define LOW(r,v) Px[r]=(Px[r]&0xff00)|(v)
  Px[0x1c]|=0x2000;Px[0x32]|=0x2000;LOW(0x289,0x46);LOW(0x280,0x45);LOW(0x283,0x45);LOW(0x1d6,0xde);LOW(0x1da,0xde);LOW(0x323,0x40);
  Px[0x37]=Px[0x2ad]=0x76;Px[0x38]=Px[0x2ae]=0x218;Px[0x2b]=Px[0x41]=0x98;Px[0x300]=(Px[0x300]&~63)|22;Px[0x301]=(Px[0x301]&~63)|22;
  for(int c=0;c<2;c++){memcpy(&Tx[c][8],"\x08\x0f\x14\x19",4);memcpy(&Tx[c][16],"\xfe\x08\x0c\x10",4);
   memcpy(&Tx[c][32],"\xfc\xff\x02\x05\x05\x05\x05\x05\x05\x05",10);memcpy(&Tx[c+2][32],"\0\1\2\3\3\3\3\3\3\3",10);}
  assert(!memcmp(P,Px,sizeof P)&&!memcmp(T,Tx,sizeof T)&&T16[0x108]==20&&T16[0x109]==20&&T16[0x10a]==16&&T16[0x10b]==16);
  assert(bnw_nphy_rxset(&d,-1,0x1d6,0x70,false)==0&&P[0x1d6]==0x70&&bnw_nphy_rxset(&d,-1,0x36,0,true)==-EINVAL);
  assert(bnw_nphy_rxshow(&d,b,sizeof b)==0&&strlen(b)<500);
  assert(bnw_nphy_rxgain(&d,0)==0);memcpy(Px,P0,sizeof P);for(i=0;i<8;i++)Px[wo[i]]=wv[i];
  assert(!memcmp(P,Px,sizeof P)&&!memcmp(T,T0,sizeof T));}
 /* end of our frames: other flags stay, every step can be taken back */
 M[0x78]=0x4001;M[0xd4]=0x0006;
 for(i=0;i<8;i++){int q=i*3&3;assert(bnw_nphy_txset(&d,q)==0&&tail==(q&1?0x46:8)&&M[0xd4]==(q&1?0x1006:6)&&M[0x78]==(q&2?0x4081:0x4001)&&!deaf);}
 d.phy.rev=6;assert(bnw_nphy_rxgain(&d,1)==-EOPNOTSUPP&&bnw_nphy_txset(&d,1)==-EOPNOTSUPP);
 puts(b);puts("all right");return 0;}
'''
with tempfile.TemporaryDirectory() as t:
    open(t + "/t.c", "w").write(C)
    subprocess.check_call(["cc", "-w", "-fsanitize=address,undefined", "-o", t + "/t", t + "/t.c"])
    sys.exit(subprocess.call([t + "/t"]))
