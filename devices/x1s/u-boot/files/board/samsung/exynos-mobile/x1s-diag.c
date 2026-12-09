// SPDX-License-Identifier: GPL-2.0+
/* Physically selected, non-consuming current-console export over existing USB. */
#include <asm/global_data.h>
#include <linux/errno.h>
#include <membuf.h>
#include <linux/string.h>

#include "x1s-diag.h"

DECLARE_GLOBAL_DATA_PTR;

/* Match the x1s console recorder capacity, plus room for status lines. */
#define CAPTURE_BYTES	0x6000
static char snapshot[CAPTURE_BYTES + 256];
static struct membuf captured, export_cursor;
static bool selected;

static void diag_text(const char *s)
{
	membuf_put(&captured, s, strlen(s));
}

void x1s_diag_begin(void)
{
	membuf_init(&captured, snapshot, sizeof(snapshot));
	diag_text("x1s diagnostics: current U-Boot console only.\n");
	diag_text("Previous iOS boot logs are not available in this mode.\n");
#ifdef CONFIG_CONSOLE_RECORD
	if (gd->console_out.start) {
		struct membuf copy = gd->console_out;
		int bytes = membuf_avail(&copy);

		if ((gd->flags & GD_FLG_RECORD_OVF) || bytes > CAPTURE_BYTES)
			diag_text("Capture limit reached; newer output may be missing.\n");
		if (bytes <= 0)
			diag_text("No current U-Boot console output recorded.\n");
		/* Keep ASCII and newlines; no terminal controls reach the host. */
		for (int i = 0; i < bytes && i < CAPTURE_BYTES; i++) {
			int c = membuf_getbyte(&copy);

			if (c < 0)
				break;
			if (c == '\t')
				c = ' ';
			if (c == '\n' || (c >= ' ' && c <= '~'))
				membuf_putbyte(&captured, c);
		}
	} else
#endif
		diag_text("No current U-Boot console output recorded.\n");
	selected = true;
}

void x1s_diag_end(void)
{
	selected = false;
	/* A pending USB completion must not read old output after physical Back. */
	membuf_purge(&captured);
	membuf_purge(&export_cursor);
}

bool fastboot_board_diag_active(void)
{
	return selected;
}

int fastboot_board_diag_open(void)
{
	if (!selected)
		return -ENOENT;
	export_cursor = captured;
	return 0;
}

int fastboot_board_diag_readline(char *str, int maxlen)
{
	if (!selected || membuf_isempty(&export_cursor))
		return -ENOENT;
	return membuf_readline(&export_cursor, str, maxlen, '\0', false);
}
