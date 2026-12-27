#!/usr/bin/env python3
"""Run bnw_rxgain_auto() of the bnw(4) driver here, second by second, with
made-up signal strengths: near access point set 0, far one set 3 with short
looks, hysteresis, deaf receiver, manual choice.

usage: python3 tools/test_rxauto.py /path/to/netbsd/src
"""
import re, subprocess, sys, tempfile
s = open(sys.argv[1] + "/sys/arch/evbmips/bcm63381/if_bnw.c").read()
defs = "".join(re.findall(r"^#define\tBNW_RXGAIN_.*\n", s, re.M))
f = "".join("static " + t + "\n" + re.search(r"^" + n + r"\(.*?^}\n", s, re.S | re.M).group(0)
            for t, n in (("void", "bnw_rxgain_use"), ("void", "bnw_rxgain_auto")))
C = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#define IEEE80211_M_STA 1
#define IEEE80211_S_RUN 4
struct ieee80211com { int ic_opmode, ic_state; };
struct bnw_softc { struct ieee80211com sc_ic; void *sc_phy, *sc_dev; int sc_rxgain;
 bool sc_rxmanual, sc_rxfar; int sc_rxwait, sc_rxlook, sc_rxsum, sc_rxn; };
#define device_xname(d) "bnw0"
static int nset;
static int bnw_phy_rxgain(void *p, int m) { nset++; return 0; }
''' + defs + f + r'''
/* seconds with frames per second at dbm; counts those with set 3 */
static int run(struct bnw_softc *sc, int secs, int n, int dbm)
{ int far = 0; while (secs-- > 0) { if (sc->sc_rxgain == 0) { sc->sc_rxsum += n * dbm; sc->sc_rxn += n; }
   bnw_rxgain_auto(sc); far += sc->sc_rxgain == 3; } return far; }
int main(void) {
 struct bnw_softc sc = { { 1, 4 } }; int f;
 assert(run(&sc, 300, 10, -20) == 0 && nset == 0);
 f = run(&sc, 610, 10, -50); assert(f > 590 && f < 610 && sc.sc_rxfar);
 run(&sc, 130, 10, -36); assert(sc.sc_rxfar);		/* between: stays */
 run(&sc, 70, 10, -30); assert(!sc.sc_rxfar && sc.sc_rxgain == 0);
 assert(run(&sc, 100, 10, -36) == 0);			/* between: stays */
 run(&sc, 5, 0, 0); assert(sc.sc_rxgain == 3);		/* deaf */
 sc.sc_ic.ic_state = 1; run(&sc, 1, 0, 0); assert(sc.sc_rxgain == 0 && !sc.sc_rxfar);
 nset = 0; run(&sc, 50, 0, 0); assert(nset == 0);
 sc.sc_ic.ic_state = 4; sc.sc_rxmanual = true; sc.sc_rxgain = 3;
 assert(run(&sc, 200, 10, -20) == 200 && nset == 0);
 sc.sc_rxmanual = false; sc.sc_ic.ic_opmode = 6; run(&sc, 1, 0, 0); assert(sc.sc_rxgain == 0);
 puts("all right"); return 0; }
'''
with tempfile.TemporaryDirectory() as t:
    open(t + "/t.c", "w").write(C)
    subprocess.check_call(["cc", "-w", "-o", t + "/t", t + "/t.c"])
    sys.exit(subprocess.call([t + "/t"]))
