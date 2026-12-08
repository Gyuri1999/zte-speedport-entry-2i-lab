/*
 * lzma1enc: file -> "lzma alone" stream as the stock kernel has it:
 * properties 0x6d (lc 1, lp 2, pb 2), 4 MiB dictionary, the real size in
 * the header and no end mark.  Runs on the build host, needs liblzma 5.4+.
 *
 *   cc -o lzma1enc lzma1enc.c -llzma;  lzma1enc in out
 */
#include <lzma.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

int
main(int argc, char **argv)
{
	lzma_options_lzma opt;
	lzma_filter f[2] = { { LZMA_FILTER_LZMA1EXT, &opt },
	    { LZMA_VLI_UNKNOWN, NULL } };
	uint8_t *in, *out, hdr[13];
	size_t n, outpos = 0, cap;
	FILE *fp;
	long len;
	int i;

	if (argc != 3 || (fp = fopen(argv[1], "rb")) == NULL)
		return 2;
	fseek(fp, 0, SEEK_END);
	len = ftell(fp);
	rewind(fp);
	n = (size_t)len;
	cap = n + n / 2 + 65536;
	if ((in = malloc(n)) == NULL || (out = malloc(cap)) == NULL ||
	    fread(in, 1, n, fp) != n)
		return 2;
	fclose(fp);

	if (lzma_lzma_preset(&opt, 9 | LZMA_PRESET_EXTREME))
		return 3;
	opt.lc = 1;
	opt.lp = 2;
	opt.pb = 2;
	opt.dict_size = 4u << 20;
	opt.ext_flags = 0;			/* no end mark */
	opt.ext_size_low = (uint32_t)n;
	opt.ext_size_high = 0;
	if (lzma_raw_buffer_encode(f, NULL, in, n, out, &outpos, cap) !=
	    LZMA_OK)
		return 3;

	hdr[0] = (uint8_t)((opt.pb * 5 + opt.lp) * 9 + opt.lc);
	for (i = 0; i < 4; i++)
		hdr[1 + i] = (uint8_t)(opt.dict_size >> (8 * i));
	for (i = 0; i < 8; i++)
		hdr[5 + i] = i < 4 ? (uint8_t)(n >> (8 * i)) : 0;
	if ((fp = fopen(argv[2], "wb")) == NULL ||
	    fwrite(hdr, 1, 13, fp) != 13 ||
	    fwrite(out, 1, outpos, fp) != outpos || fclose(fp) != 0)
		return 4;
	return 0;
}
