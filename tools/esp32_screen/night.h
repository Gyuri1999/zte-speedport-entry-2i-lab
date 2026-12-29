/*
 * Counting for the log of the ESP32: what is an outage, five-minute lines,
 * which lines of the router's console are kept.  Plain C, so that
 * tools/test_night.py can run it.
 */
#ifndef NIGHT_H
#define NIGHT_H
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef struct {
	const char *name;
	uint32_t sent, lost, all, alllost;	/* these 5 minutes, all */
	uint32_t ms, max, okn;
	uint32_t run, outages, outms;		/* lost in a row now */
	uint32_t since;				/* ms, first of them */
	bool out;
} Probe;

#define OUT_AFTER 3		/* lost in a row: an outage */

/* 1 an outage began, 2 it is over (b has the text), 0 nothing to say */
static inline int
probe_add(Probe *p, bool ok, uint32_t ms, uint32_t now, char *b, size_t n)
{
	p->sent++;
	p->all++;
	/* an answer after a long silence comes with a time of nonsense */
	if (ms > 10000)
		ms = 0;
	if (ok) {
		p->okn++;
		p->ms += ms;
		if (ms > p->max)
			p->max = ms;
		p->run = 0;
		if (!p->out)
			return 0;
		p->out = false;
		p->outms += now - p->since;
		snprintf(b, n, "%s: ξαναδουλεύει μετά από %lu s", p->name,
		    (unsigned long)((now - p->since + 500) / 1000));
		return 2;
	}
	p->lost++;
	p->alllost++;
	if (p->run++ == 0)
		p->since = now;
	if (p->run != OUT_AFTER || p->out)
		return 0;
	p->out = true;
	p->outages++;
	snprintf(b, n, "%s: ΔΙΑΚΟΠΗ", p->name);
	return 1;
}

/* "router 300/2 4/31ms": sent/lost mean/longest; starts the next 5 minutes */
static inline void
probe_line(Probe *p, char *b, size_t n)
{
	snprintf(b, n, "%s %lu/%lu %lu/%lums", p->name, (unsigned long)p->sent,
	    (unsigned long)p->lost, (unsigned long)(p->okn ? p->ms / p->okn : 0),
	    (unsigned long)p->max);
	p->sent = p->lost = p->ms = p->max = p->okn = 0;
}

/*
 * One character from the console of the router.  True when b holds a line
 * worth keeping: starts, faults, cables.  The boot marks ("[") are left out.
 */
static inline bool
console_char(char c, char *b, size_t n, size_t *len)
{
	static const char *const want[] = { "panic", "trap:", "link down",
	    "link up", "new system", "did not come up", "started in place",
	    "NetBSD 11", "last words", "watchdog", "halted", "stock firmware (",
	    "not correctable", "fault", NULL };

	if (c != '\n' && c != '\r') {
		if (c >= ' ' && c < 0x7f && *len + 1 < n &&
		    !(c == '[' && (*len == 0 || b[*len - 1] == '[')))
			b[(*len)++] = c;
		return false;
	}
	b[*len] = '\0';
	*len = 0;
	for (int i = 0; want[i] != NULL; i++)
		if (strstr(b, want[i]) != NULL)
			return true;
	return false;
}
#endif
