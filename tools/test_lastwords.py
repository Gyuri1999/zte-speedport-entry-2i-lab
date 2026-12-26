#!/usr/bin/env python3
"""Run lastwords_save() and lastwords_show() of the BCM63381 machdep.c here:
the text comes back whole, also when the message buffer has wrapped, once
only, and not when a byte has changed.

usage: python3 tools/test_lastwords.py /path/to/netbsd/src
"""
import subprocess, sys, tempfile
s = open(sys.argv[1] + "/sys/arch/evbmips/bcm63381/machdep.c").read()
code = s[s.index("#define	LASTWORDS_SIZE"):s.index("\n}\n", s.index("\nlastwords_show(void)")) + 3]
C = r'''
#include <assert.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define CTASSERT(x) _Static_assert(x,"")
#define PAGE_SIZE 4096
#define __arraycount(a) (sizeof(a)/sizeof((a)[0]))
typedef uint32_t paddr_t;
#define PRIxPADDR "x"
static uint8_t ram[3][0x2000];
#define MIPS_PHYS_TO_KSEG0(p) ram[(p)==0x02800000?0:(p)==0x04000000?1:2]
#define mips_dcache_wbinv_all() 
struct kern_msgbuf{long msg_magic,msg_bufx,msg_bufr,msg_bufs;char msg_bufc[32000];};
static struct kern_msgbuf mb={0,0,0,32000}; static struct kern_msgbuf *msgbufp=&mb;
static int msgbufenabled=1; static const char *panicstr;
static char out[100000]; static size_t on;
static int kprintf(const char*f,...){va_list a;va_start(a,f);on+=vsnprintf(out+on,sizeof out-on,f,a);va_end(a);return 0;}
#define printf kprintf
''' + code + r'''
#undef printf
static void put(const char*t){for(;*t;t++){mb.msg_bufc[mb.msg_bufx]=*t;if(++mb.msg_bufx>=mb.msg_bufs)mb.msg_bufx=0;}}
int main(void){char l[80];
 memset(ram,0xa5,sizeof ram);lastwords_show();assert(!strstr(out,"kept")&&!strstr(out,"before>"));
 for(int k=0;k<2;k++){for(int i=0;i<900+k*777;i++){snprintf(l,80,"line %d of the log\n",i);put(l);}
  put("panic: trap at 1234\nlast line\n");panicstr="x";lastwords_save();
  if(k)ram[0][500]^=1;                      /* the first copy is damaged */
  on=0;lastwords_show();assert(strstr(out,"before> panic: trap at 1234\nbefore> last line\n"));
  assert(strstr(out,k?"0x2800000: none":"0x2800000: kept")&&strstr(out,"0x4000000: kept"));
  assert(strstr(out,"before> line 899 of the log\n")||k);
  on=0;lastwords_show();assert(!strstr(out,"kept"));}
 panicstr=NULL;lastwords_save();on=0;lastwords_show();assert(strstr(out,"kept")&&on<900);
 puts("all right");return 0;}
'''
with tempfile.TemporaryDirectory() as t:
    open(t + "/t.c", "w").write(C)
    subprocess.check_call(["cc", "-w", "-fsanitize=address,undefined", "-o", t + "/t", t + "/t.c"])
    sys.exit(subprocess.call([t + "/t"]))
