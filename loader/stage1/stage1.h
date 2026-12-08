#ifndef STAGE1_H
#define STAGE1_H
#ifdef HOSTTEST
#include <stdint.h>
#include <stddef.h>
#else
typedef unsigned char uint8_t;
typedef unsigned short uint16_t;
typedef unsigned int uint32_t;
typedef unsigned long size_t;
#define	NULL	((void *)0)
#endif

#define	LZMA_NPROBS	(1846 + (0x300 << 4))	/* lc + lp <= 4 */

int	lzma_decode(const uint8_t *, size_t, unsigned, uint8_t *, size_t,
	    uint16_t *, size_t);
#endif
