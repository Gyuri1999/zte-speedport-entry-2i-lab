#!/usr/bin/env python3
"""Run bnw_ap_newstate() of the bnw(4) driver here, with net80211 going from
SCAN to RUN inside the call: the access point must stay on the air, whether the
station is associated before it or after it.

usage: python3 tools/test_apstate.py /path/to/netbsd/src
"""
import re, subprocess, sys, tempfile
s = open(sys.argv[1] + "/sys/arch/evbmips/bcm63381/if_bnw.c").read()
f = re.search(r"^bnw_ap_newstate\(.*?^}\n", s, re.S | re.M).group(0)
C = r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#define IEEE80211_S_INIT 0
#define IEEE80211_S_SCAN 1
#define IEEE80211_S_RUN 4
enum ieee80211_state { X0, X1, X2, X3, X4 };
struct ifnet { void *if_softc; };
struct ieee80211com { struct ifnet *ic_ifp; enum ieee80211_state ic_state; void *ic_bss; };
struct bnw_softc { int (*sc_newstate)(struct ieee80211com *, enum ieee80211_state, int);
 void *sc_beacon; struct ieee80211com *sc_bcnic; bool sc_apon, sta; };
static void m_freem(void *m) {}
static void bnw_newassoc(void *n, int i) {}
static void bnw_ap_off(struct bnw_softc *sc) { sc->sc_apon = false; }
static struct ieee80211com ic;
static void bnw_ap_on(struct bnw_softc *sc) { if (sc->sta && ic.ic_state == IEEE80211_S_RUN) { sc->sc_apon = true; sc->sc_beacon = sc; sc->sc_bcnic = &ic; } }
static int
''' + f + r'''
static int newstate(struct ieee80211com *i, enum ieee80211_state n, int a)
{ i->ic_state = n; return n == IEEE80211_S_SCAN ? bnw_ap_newstate(i, IEEE80211_S_RUN, a) : 0; }
int main(void) {
 struct bnw_softc sc = { newstate }; struct ifnet ifp = { &sc }; ic.ic_ifp = &ifp;
 sc.sta = true;  bnw_ap_newstate(&ic, IEEE80211_S_SCAN, -1); assert(sc.sc_apon && sc.sc_beacon);
 bnw_ap_newstate(&ic, IEEE80211_S_INIT, -1); assert(!sc.sc_apon && !sc.sc_beacon);
 sc.sta = false; bnw_ap_newstate(&ic, IEEE80211_S_SCAN, -1); assert(!sc.sc_apon && ic.ic_state == IEEE80211_S_RUN);
 sc.sta = true;  bnw_ap_on(&sc); assert(sc.sc_apon);
 puts("all right"); return 0; }
'''
with tempfile.TemporaryDirectory() as t:
    open(t + "/t.c", "w").write(C)
    subprocess.check_call(["cc", "-w", "-o", t + "/t", t + "/t.c"])
    sys.exit(subprocess.call([t + "/t"]))
