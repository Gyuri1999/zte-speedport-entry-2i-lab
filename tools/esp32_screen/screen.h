/* What the display shows: plain U8g2, so that preview.py can draw it too. */
#ifndef SCREEN_H
#define SCREEN_H
#include <clib/u8g2.h>
#ifdef __cplusplus
extern "C" {
#endif

#define HIST 72			/* speeds for the graph, one a poll */

enum { NET_SETUP, NET_JOINING, NET_NOANSWER, NET_OFF, NET_OK };

typedef struct {
	int net;		/* what we have ourselves, see above */
	int inet;		/* 0 no uplink, 1 no answer from outside, 2 works */
	int wifi;		/* 0 off, 1 on, 2 searching, 3 fallback */
	int clients, cpu, mem, ver, upd;
	long uptime, since;	/* s; since the Internet state changed */
	float down, up;		/* kbit/s */
	float hist[HIST];	/* newest last */
	char ap[24], pass[12];	/* NET_SETUP: our own network */
	char me0[10], me[10];	/* our address, "192.168." and "1.101" */
	float lost;		/* % of the echo requests since the start */
	int outages;
	int page;		/* 0 state, 1 graph, 2 router, 3 the tests */
	unsigned tick;		/* counts up, for things that move */
} Model;

#define PAGES 4
void screen_draw(u8g2_t *u, const Model *m);

#ifdef __cplusplus
}
#endif
#endif
