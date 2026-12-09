// SPDX-License-Identifier: GPL-2.0+
/* A view, not a consumer, of the current U-Boot console record. */
#include <asm/global_data.h>
#include <button.h>
#include <command.h>
#include <console.h>
#include <cpu_func.h>
#include <dm.h>
#include <init.h>
#include <linux/delay.h>
#include <linux/string.h>
#include <membuf.h>
#include <time.h>
#include <u-boot/schedule.h>
#include <video.h>
#include <video_console.h>

DECLARE_GLOBAL_DATA_PTR;

#define LOG_ROWS	192
#define LOG_COLS	80
/* The x1s console record is 0x6000 bytes in hakios_x1s_defconfig. */
#define LOG_READ_MAX	0x6000
#define FIRST_LOG_ROW	3

static char lines[LOG_ROWS][LOG_COLS + 1];

struct log_tail {
	unsigned capacity, count, next, used;
	char line[LOG_COLS + 1];
};

static void keep_line(struct log_tail *tail)
{
	if (!tail->used)
		return;
	tail->line[tail->used] = 0;
	memcpy(lines[tail->next], tail->line, tail->used + 1);
	tail->next = (tail->next + 1) % tail->capacity;
	if (tail->count < tail->capacity)
		tail->count++;
	tail->used = 0;
}

/* Only printable ASCII reaches the framebuffer. Discard terminal controls. */
static void collect(struct membuf *copy, struct log_tail *tail, unsigned cols,
		    unsigned bytes)
{
	enum { NORMAL, ESCAPE, CSI, OSC, OSC_ESCAPE } esc = NORMAL;

	while (bytes--) {
		int c = membuf_getbyte(copy);

		if (c < 0)
			break;
		if (c == '\n') {
			keep_line(tail);
			esc = NORMAL;
			continue;
		}
		switch (esc) {
		case ESCAPE:
			esc = c == '[' ? CSI : c == ']' ? OSC : NORMAL;
			continue;
		case CSI:
			if (c >= 0x40 && c <= 0x7e)
				esc = NORMAL;
			continue;
		case OSC:
			if (c == 0x07)
				esc = NORMAL;
			else if (c == 0x1b)
				esc = OSC_ESCAPE;
			continue;
		case OSC_ESCAPE:
			esc = c == '\\' ? NORMAL : OSC;
			continue;
		case NORMAL:
			break;
		}
		if (c == 0x1b) {
			esc = ESCAPE;
			continue;
		}
		if (c == '\t')
			c = ' ';
		if (c < ' ' || c > '~')
			continue;
		if (tail->used == cols)
			keep_line(tail);
		tail->line[tail->used++] = c;
	}
	keep_line(tail);
}

static void screen_line(struct udevice *vc, const struct vidconsole_priv *con,
			unsigned row, const char *s, unsigned cols)
{
	vidconsole_set_cursor_pos(vc, con->x_charsize, row * con->y_charsize);
	vidconsole_put_stringn(vc, s, cols);
}

static unsigned keys_down(struct udevice *const keys[])
{
	unsigned int bits = 0, i;

	for (i = 0; i < 3; i++)
		if (keys[i] && button_get_state(keys[i]) == BUTTON_ON)
			bits |= 1U << i;
	return bits;
}

static int show_page(struct udevice *vc, struct udevice *vdev,
		     const struct vidconsole_priv *con, const struct video_priv *vp,
		     const struct log_tail *tail, unsigned cols, unsigned footer,
		     unsigned top, bool limited, bool power)
{
	unsigned first = tail->count == tail->capacity ? tail->next : 0;
	unsigned i, page = footer - FIRST_LOG_ROW;

	if (video_clear(vdev))
		return CMD_RET_FAILURE;
	screen_line(vc, con, 0, "Current U-Boot console", cols);
	screen_line(vc, con, 1, "Previous iOS boot logs are unavailable in this menu.", cols);
	if (limited)
		screen_line(vc, con, 2, "Capture limit reached; newer output may be missing.", cols);
	if (!tail->count)
		screen_line(vc, con, FIRST_LOG_ROW, "No current console output recorded.", cols);
	for (i = 0; i < page && top + i < tail->count; i++)
		screen_line(vc, con, i + FIRST_LOG_ROW,
			    lines[(first + top + i) % tail->capacity], cols);
	screen_line(vc, con, footer, power ? "Vol +/-: page  Power: back" : "Ctrl-C: return to menu", cols);
	video_damage(vdev, 0, 0, vp->xsize, vp->ysize);
	if (video_sync(vdev, true))
		return CMD_RET_FAILURE;
	flush_dcache_range((ulong)vp->fb, (ulong)vp->fb + (ulong)vp->line_length * vp->ysize);
	return CMD_RET_SUCCESS;
}

static int do_x1sbootlog(struct cmd_tbl *cmdtp, int flag, int argc,
			 char *const argv[])
{
	static const char *const labels[] = { "Volume Up", "Volume Down", "Power" };
	struct udevice *keys[3] = { NULL }, *vc, *vdev;
	struct vidconsole_priv *con;
	struct video_priv *vp;
	struct log_tail tail = { 0 };
	unsigned cols, footer, page, last, top, end, i;
	bool limited = false;

	if (uclass_first_device_err(UCLASS_VIDEO_CONSOLE, &vc))
		return CMD_RET_FAILURE;
	vdev = dev_get_parent(vc);
	con = dev_get_uclass_priv(vc);
	vp = dev_get_uclass_priv(vdev);
	if (!vp->fb || con->cols < 24 || con->rows < 8 ||
	    con->x_charsize <= 0 || con->y_charsize <= 0)
		return CMD_RET_FAILURE;
	cols = con->cols - 2;
	if (cols > LOG_COLS)
		cols = LOG_COLS;
	footer = con->rows - 2;
	page = footer - FIRST_LOG_ROW;
	tail.capacity = LOG_ROWS;

#ifdef CONFIG_CONSOLE_RECORD
	if (gd->console_out.start) {
		/* membuf_getbyte() updates only the copied read cursor. */
		struct membuf copy = gd->console_out;
		int bytes = membuf_avail(&copy);

		limited = (gd->flags & GD_FLG_RECORD_OVF) || bytes > LOG_READ_MAX;
		if (bytes > 0)
			collect(&copy, &tail, cols,
				bytes > LOG_READ_MAX ? LOG_READ_MAX : bytes);
	}
#endif

	for (i = 0; i < 3; i++)
		if (button_get_by_label(labels[i], &keys[i]))
			keys[i] = NULL;
	end = tail.count > page ? tail.count - page : 0;
	top = end;
	if (show_page(vc, vdev, con, vp, &tail, cols, footer, top, limited, keys[2]))
		return CMD_RET_FAILURE;
	/* Ignore keys held when opening. Keep running the heat-guard scheduler. */
	last = keys_down(keys);
	for (;;) {
		unsigned now, pressed, next = top;

		schedule();
		if (ctrlc())
			break;
		now = keys_down(keys);
		pressed = now & ~last;
		if (pressed & 4)
			break;
		if (pressed & 1)
			next = top > page ? top - page : 0;
		else if (pressed & 2)
			next = end - top > page ? top + page : end;
		if (next != top && show_page(vc, vdev, con, vp, &tail, cols, footer,
					    next, limited, keys[2]))
			return CMD_RET_FAILURE;
		top = next;
		last = now;
		mdelay(20);
	}
	return CMD_RET_SUCCESS;
}

U_BOOT_CMD(x1sbootlog, 1, 0, do_x1sbootlog,
	   "view this boot's recorded U-Boot console without consuming it", "");
