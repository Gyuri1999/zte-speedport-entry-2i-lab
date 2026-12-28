#ifndef BOOTLOG_H
#define BOOTLOG_H
/*
 * Two systems in slot 1.  A is the kernel CFE unpacks together with this
 * first stage; B is the one before it, kept further back in the slot by
 * spupdate.  Block 900 (in the window that bcmnand lets be written, never
 * used by the stock firmware) holds what the first stage has to know:
 *
 *	page 0	info, written by spupdate: "SPBI", CRC of the container of A
 *		(as in the version head), then flash address, length and CRC
 *		of the container of B, or 0
 *	page 1.. records in the order they were made: "SPBL", kind, CRC of A
 *
 * Both are 64 bytes with a CRC-32 of the first 60 at the end; numbers are
 * big-endian.  spupdate.c in the NetBSD tree has the other half.
 *
 * A is tried three times.  When it runs, NetBSD writes OK, and nothing is
 * written here any more.  When it never does, B is started, or without B
 * the stock firmware.
 */
#include "stage1.h"

#define	BL_BLOCK	900
#define	BL_PAGES	64
#define	BL_SIZE		64
#define	BL_INFO		0x53504249u	/* "SPBI" */
#define	BL_REC		0x5350424cu	/* "SPBL" */
#define	BL_TRY		1
#define	BL_OK		2
#define	BL_FELL		3		/* A is given up */
#define	BL_TRIES	3

/* where B may lie: behind A, before the version head */
#define	BL_B_FIRST	(352u * 131072u)
#define	BL_B_END	(425u * 131072u)

enum bl_what { BL_START_A, BL_START_A_WATCHED, BL_START_B, BL_START_STOCK };

struct bl_b {
	uint32_t addr, len, crc;
};

/* provided by the user: 0 when done */
int	bl_read(int page, uint8_t *buf);		/* its first 64 bytes */
int	bl_program(int page, const uint8_t *buf);	/* block 900 only */
int	bl_head_crc(uint32_t *);			/* of A, from the head */
uint32_t bl_crc32(const uint8_t *, size_t);

enum bl_what bl_choose(struct bl_b *, int *tries);
#endif
