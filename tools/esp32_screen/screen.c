#include <stdio.h>
#include <string.h>
#include "screen.h"

#define GREEK	u8g2_font_cu12_t_greek
#define SMALL	u8g2_font_6x12_tf
#define BIG	u8g2_font_helvB14_tf

static void
center(u8g2_t *u, int x, int w, int y, const char *s)
{
	int l = u8g2_GetUTF8Width(u, s);

	u8g2_DrawUTF8(u, x + (l < w ? (w - l) / 2 : 0), y, s);
}

static void
speed(char *b, size_t n, float k)
{
	if (k < 1000)
		snprintf(b, n, "%.0f kb/s", k);
	else if (k < 99950)
		snprintf(b, n, "%.1f Mb/s", k / 1000);
	else
		snprintf(b, n, "%.0f Mb/s", k / 1000);
}

static void
span(char *b, size_t n, long s)
{
	if (s < 60)
		snprintf(b, n, "%ld s", s);
	else if (s < 3600)
		snprintf(b, n, "%ld m", s / 60);
	else if (s < 86400)
		snprintf(b, n, "%ldh %02ldm", s / 3600, s / 60 % 60);
	else
		snprintf(b, n, "%ldd %ldh", s / 86400, s / 3600 % 24);
}

/* arrow, 7 wide and 8 high */
static void
arrow(u8g2_t *u, int x, int y, int down)
{
	u8g2_DrawBox(u, x + 2, down ? y : y + 4, 3, 4);
	if (down)
		u8g2_DrawTriangle(u, x - 1, y + 4, x + 8, y + 4, x + 3, y + 8);
	else
		u8g2_DrawTriangle(u, x - 1, y + 4, x + 8, y + 4, x + 3, y - 1);
}

/*
 * The cat of the web interface, 30 x 28 with its top left corner at x, y:
 * mood 0 asleep, 1 worried, 2 content.
 */
static void
cat(u8g2_t *u, int x, int y, int mood, unsigned t)
{
	const int blink = mood == 2 && t % 24 == 0;

	u8g2_DrawTriangle(u, x + 2, y + 13, x + 5, y, x + 14, y + 7);
	u8g2_DrawTriangle(u, x + 27, y + 13, x + 24, y, x + 15, y + 7);
	u8g2_DrawFilledEllipse(u, x + 14, y + 16, 13, 11, U8G2_DRAW_ALL);
	u8g2_SetDrawColor(u, 0);
	if (mood == 0 || blink) {
		u8g2_DrawHLine(u, x + 6, y + 15, 6);
		u8g2_DrawHLine(u, x + 18, y + 15, 6);
		u8g2_DrawPixel(u, x + 5, y + 14);
		u8g2_DrawPixel(u, x + 12, y + 14);
		u8g2_DrawPixel(u, x + 17, y + 14);
		u8g2_DrawPixel(u, x + 24, y + 14);
	} else {
		const int look = mood == 1 ? (int)(t / 2 % 3) - 1 : 0;

		u8g2_DrawDisc(u, x + 9, y + 14, 3, U8G2_DRAW_ALL);
		u8g2_DrawDisc(u, x + 20, y + 14, 3, U8G2_DRAW_ALL);
		u8g2_SetDrawColor(u, 1);
		u8g2_DrawBox(u, x + 9 + look, y + 13, 1, 3);
		u8g2_DrawBox(u, x + 20 + look, y + 13, 1, 3);
		u8g2_SetDrawColor(u, 0);
	}
	u8g2_DrawTriangle(u, x + 12, y + 18, x + 18, y + 18, x + 15, y + 21);
	if (mood == 1)
		u8g2_DrawFrame(u, x + 13, y + 22, 3, 3);
	else {
		u8g2_DrawPixel(u, x + 12, y + 22);
		u8g2_DrawPixel(u, x + 13, y + 23);
		u8g2_DrawPixel(u, x + 14, y + 22);
		u8g2_DrawPixel(u, x + 15, y + 23);
		u8g2_DrawPixel(u, x + 16, y + 22);
	}
	u8g2_SetDrawColor(u, 1);
	if (mood == 0) {
		u8g2_SetFont(u, u8g2_font_4x6_tr);
		if (t / 4 % 3 > 0)
			u8g2_DrawStr(u, x + 29, y + 8, "z");
		if (t / 4 % 3 > 1)
			u8g2_DrawStr(u, x + 33, y + 5, "Z");
	}
}

static void
graph(u8g2_t *u, const Model *m, int x, int y, int w, int h)
{
	float top = 1000;
	int i, n = w < HIST ? w : HIST, last = 0, v;
	const int step = w >= 2 * HIST ? 2 : 1;

	for (i = HIST - n; i < HIST; i++)
		if (m->hist[i] > top)
			top = m->hist[i];
	u8g2_DrawHLine(u, x, y + h - 1, w);
	for (i = 0; i < n; i++) {
		const int px = x + w - (n - i) * step;

		v = (int)(m->hist[HIST - n + i] / top * (h - 2));
		if (i > 0)
			u8g2_DrawLine(u, px - step, y + h - 1 - last, px,
			    y + h - 1 - v);
		if (i % 2 == 0)
			u8g2_DrawVLine(u, px, y + h - 1 - v, v + 1);
		last = v;
	}
}

/* what is wrong, or NULL; the second line is for screens that have room */
static const char *
trouble(const Model *m, const char **more, int room)
{
	*more = "";
	switch (m->net) {
	case NET_JOINING:
		*more = "ψάχνω Wi-Fi";
		return "Σύνδεση";
	case NET_NOANSWER:
		*more = "δεν απαντά";
		return "Router";
	case NET_OFF:
		*more = "στο panel";
		return "Άνοιξέ τη";
	}
	if (m->inet == 2)
		return NULL;
	if (m->wifi == 3)
		*more = room ? "εφεδρικό Wi-Fi" : "εφεδρικό";
	else if (m->wifi == 2)
		*more = "ψάχνει Wi-Fi";
	else
		*more = m->inet == 1 ? "δεν απαντά" : "χωρίς σύνδεση";
	return "Διακοπή";
}

static void
bar(u8g2_t *u, int x, int y, int w, int pct)
{
	u8g2_DrawFrame(u, x, y, w, 7);
	if (pct > 0)
		u8g2_DrawBox(u, x + 2, y + 2, (w - 4) * (pct > 100 ? 100 : pct) / 100, 3);
}

void
screen_draw(u8g2_t *u, const Model *m)
{
	const int w = u8g2_GetDisplayWidth(u), h = u8g2_GetDisplayHeight(u);
	const char *bad, *more;
	char a[32], b[32];

	u8g2_ClearBuffer(u);
	u8g2_SetDrawColor(u, 1);
	u8g2_SetFontMode(u, 1);
	u8g2_SetFont(u, GREEK);

	if (m->net == NET_SETUP) {
		if (h >= 64) {
			center(u, 0, w, 12, "Ρύθμιση");
			u8g2_SetFont(u, SMALL);
			center(u, 0, w, 27, m->ap);
			snprintf(a, sizeof(a), "WPA2 %s", m->pass);
			center(u, 0, w, 42, a);
			center(u, 0, w, 60, "http://192.168.4.1");
		} else {
			/* small ones take turns */
			u8g2_SetFont(u, SMALL);
			const int k = m->tick / 12 % 3;

			center(u, 0, w, h / 2 - 2, k == 0 ? "Wi-Fi" :
			    k == 1 ? "password" : "192.168.");
			center(u, 0, w, h / 2 + 12, k == 0 ? m->ap :
			    k == 1 ? m->pass : "4.1");
		}
		return;
	}
	if (m->net == NET_OK && m->upd >= 0) {
		if (h >= 64) {
			center(u, 0, w, 14, "Αναβάθμιση");
			center(u, 0, w, 32, "Μη σβήσεις!");
			snprintf(a, sizeof(a), "%d %%", m->upd);
			u8g2_SetFont(u, SMALL);
			center(u, 0, w, 62, a);
			bar(u, 6, 42, w - 12, m->upd);
		} else {
			center(u, 0, w, h / 2, "Μη σβήσεις");
			bar(u, 2, h - 9, w - 4, m->upd);
		}
		return;
	}

	bad = trouble(m, &more, h >= 64);
	if (bad != NULL) {
		if (h >= 64) {
			cat(u, 2, 8, m->net == NET_OK ? 0 : 1, m->tick);
			u8g2_SetFont(u, GREEK);
			center(u, 42, w - 42, 20, bad);
			if (m->net == NET_OK) {
				span(a, sizeof(a), m->since);
				u8g2_SetFont(u, SMALL);
				center(u, 42, w - 42, 36, a);
			}
			u8g2_SetFont(u, GREEK);
			center(u, 0, w, 58, more);
			/* seen from afar */
			if (m->net == NET_OK && m->tick / 4 % 2)
				u8g2_DrawFrame(u, 0, 0, w, h);
		} else if (w >= 128) {
			cat(u, 1, 2, m->net == NET_OK ? 0 : 1, m->tick);
			u8g2_SetFont(u, GREEK);
			center(u, 40, w - 40, 13, bad);
			center(u, 40, w - 40, 29, more);
		} else {
			center(u, 0, w, 15, bad);
			if (m->net == NET_OK) {
				span(a, sizeof(a), m->since);
				u8g2_SetFont(u, SMALL);
				center(u, 0, w, 33, a);
			} else if (u8g2_GetUTF8Width(u, more) <= w)
				center(u, 0, w, 33, more);
		}
		return;
	}

	speed(a, sizeof(a), m->down);
	speed(b, sizeof(b), m->up);
	switch (m->page % PAGES) {
	case 0:
		if (h >= 64) {
			cat(u, 2, 2, 2, m->tick);
			u8g2_SetFont(u, GREEK);
			center(u, 36, w - 36, 13, "Internet");
			span(a, sizeof(a), m->since);
			u8g2_SetFont(u, SMALL);
			center(u, 36, w - 36, 28, a);
			speed(a, sizeof(a), m->down);
			arrow(u, 3, 38, 1);
			u8g2_DrawStr(u, 14, 47, a);
			arrow(u, 3, 53, 0);
			u8g2_DrawStr(u, 14, 62, b);
			snprintf(a, sizeof(a), "%d", m->clients);
			u8g2_SetFont(u, BIG);
			center(u, 84, w - 84, 53, a);
			u8g2_SetFont(u, u8g2_font_5x7_tr);
			center(u, 84, w - 84, 63, "devices");
			break;
		}
		if (w >= 128)
			cat(u, 1, 2, 2, m->tick);
		{
			const int x = w >= 128 ? 42 : 2;

			u8g2_SetFont(u, SMALL);
			arrow(u, x, h / 2 - 11, 1);
			u8g2_DrawStr(u, x + 11, h / 2 - 2, a);
			arrow(u, x, h / 2 + 4, 0);
			u8g2_DrawStr(u, x + 11, h / 2 + 13, b);
		}
		break;
	case 1:
		u8g2_SetFont(u, SMALL);
		arrow(u, 2, 1, 1);
		u8g2_DrawStr(u, 13, 10, a);
		if (h >= 64) {
			arrow(u, 2, 14, 0);
			u8g2_DrawStr(u, 13, 23, b);
		}
		graph(u, m, 0, h >= 64 ? 27 : 13, w, h - (h >= 64 ? 27 : 13));
		break;
	case 2:
		u8g2_SetFont(u, SMALL);
		if (h >= 64) {
			snprintf(b, sizeof(b), "NetBSD #%d", m->ver);
			u8g2_DrawStr(u, 0, 10, b);
			u8g2_DrawHLine(u, 0, 13, w);
			u8g2_DrawStr(u, 0, 27, "CPU");
			bar(u, 24, 20, 72, m->cpu);
			snprintf(a, sizeof(a), "%d%%", m->cpu);
			u8g2_DrawStr(u, 100, 27, a);
			u8g2_DrawStr(u, 0, 41, "RAM");
			bar(u, 24, 34, 72, m->mem);
			snprintf(a, sizeof(a), "%d%%", m->mem);
			u8g2_DrawStr(u, 100, 41, a);
			span(a, sizeof(a), m->uptime);
			snprintf(b, sizeof(b), "up %s", a);
			u8g2_DrawStr(u, 0, 60, b);
			strcpy(b, m->wifi == 1 ? "WiFi" : "--");
			u8g2_DrawStr(u, w - u8g2_GetStrWidth(u, b), 60, b);
		} else {
			snprintf(b, sizeof(b), "CPU %d%%", m->cpu);
			center(u, 0, w, h / 2 - 3, b);
			span(a, sizeof(a), m->uptime);
			center(u, 0, w, h / 2 + 12, a);
		}
		break;
	case 3:
		/* http://<this> has the log of the tests */
		u8g2_SetFont(u, SMALL);
		snprintf(a, sizeof(a), "lost %.1f%%", m->lost);
		if (h >= 64) {
			snprintf(b, sizeof(b), "%s%s", m->me0, m->me);
			center(u, 0, w, 12, b);
			center(u, 0, w, 34, a);
			snprintf(b, sizeof(b), "outages %d", m->outages);
			center(u, 0, w, 52, b);
		} else if (w >= 128) {
			snprintf(b, sizeof(b), "%s%s", m->me0, m->me);
			center(u, 0, w, 12, b);
			center(u, 0, w, 28, a);
		} else {
			center(u, 0, w, 11, m->me0);
			center(u, 0, w, 23, m->me);
			center(u, 0, w, 38, a);
		}
		break;
	}
}
