// SPDX-License-Identifier: GPL-2.0+
/*
 * The Galaxy S20's menu and boot screen, drawn straight into the framebuffer (devices/x1s/PLAN.md, 14 Nov):
 *
 *   - a logo in the middle of the upper screen. It is not in this source and never on GitHub: the owner's computer
 *     packs it into the boot image's ramdisk as the HKUB entry "logo" (devices/x1s/mkbootimg.py --logo), a header
 *     "HKLG", u32 width, u32 height, then one byte of coverage (0 black .. 255 white) per pixel. Without it the
 *     screen has no logo and everything else works the same;
 *   - "x1smenu": slots x1smenu_0 .. x1smenu_9 ("Title=command") in a dark card.
 *     Restart and power actions live on their own page. Volume Up/Down move, Power picks;
 *     nothing happens by itself: the computer can pick an item over USB meanwhile (x1spick, below);
 *   - "x1sbar N": the boot screen: the logo and a progress bar N percent full, nothing else (the console is sent to
 *     the serial line only by the menu items that boot, so no text is drawn over it).
 *
 * Nothing here writes anything but the framebuffer.
 */
#include <button.h>
#include <command.h>
#include <console.h>
#include <dm.h>
#include <env.h>
#include <fdtdec.h>
#include <linux/delay.h>
#include <linux/libfdt.h>
#include <time.h>
#include <video.h>
#include <video_font.h>
#include <cpu_func.h>
#include <fastboot.h>
#include <g_dnl.h>
#include <linux/usb/gadget.h>
#include <lmb.h>
#include <asm/unaligned.h>
#include <init.h>
#include <vsprintf.h>
#include "x1s-diag.h"

#define LOGO_MAGIC	0x474c4b48	/* "HKLG" */
#define HKUB_MAGIC	0x42554b48	/* "HKUB" */
#define MAX_ITEMS	10

struct hkub_head { u32 magic, version, count, header_size; };
struct hkub_ent { char name[16]; u32 offset, size, crc32, reserved; };

static struct udevice *vdev;
static struct video_priv *vp;
static const struct video_fontdata *font;

static int screen_init(void)
{
	int i;

	if (!vdev && uclass_first_device_err(UCLASS_VIDEO, &vdev))
		return -ENODEV;
	vp = dev_get_uclass_priv(vdev);
	if (vp->bpix != VIDEO_BPP32)
		return -EINVAL;
	for (i = 0; fonts[i].name; i++)
		if (fonts[i].width == 16 && fonts[i].height == 32)
			font = &fonts[i];
	if (!font)
		font = &fonts[0];
	return 0;
}

/*
 * Out to the panel. Everything here is drawn straight into U-Boot's framebuffer, past the console, so the video
 * layer (CONFIG_VIDEO_DAMAGE) does not know it changed: the whole screen is marked changed and the data cache
 * written out over it. Without this (test 32) only the parts the console had touched reached the panel, and the
 * rest arrived later, a cache line at a time: a striped logo, scrambled text, "glitching".
 */
static void show(void)
{
	video_damage(vdev, 0, 0, vp->xsize, vp->ysize);
	video_sync(vdev, true);
	flush_dcache_range((ulong)vp->fb, (ulong)vp->fb + (ulong)vp->line_length * vp->ysize);
}

static void fill(int x0, int y0, int x1, int y1, u32 c)
{
	int x, y;

	if (x0 < 0) x0 = 0;
	if (y0 < 0) y0 = 0;
	if (x1 > vp->xsize) x1 = vp->xsize;
	if (y1 > vp->ysize) y1 = vp->ysize;
	for (y = y0; y < y1; y++) {
		u32 *row = (u32 *)((u8 *)vp->fb + (ulong)y * vp->line_length);

		for (x = x0; x < x1; x++)
			row[x] = c;
	}
}

/* a rectangle with round ends (a pill), filled or as an outline of width w */
static void pill(int x0, int y0, int x1, int y1, u32 c, int w)
{
	int r = (y1 - y0) / 2, cy = y0 + r, y, x;

	for (y = y0; y < y1; y++) {
		int dy = y - cy, dx = 0, inner = -1;

		while ((dx + 1) * (dx + 1) + dy * dy <= r * r)
			dx++;
		if (w) {
			int ri = r - w, di = 0;

			if (dy * dy < ri * ri) {
				while ((di + 1) * (di + 1) + dy * dy <= ri * ri)
					di++;
				inner = di;
			}
		}
		for (x = x0 + r - dx; x < x1 - r + dx; x++) {
			if (w && inner >= 0 && x > x0 + r - inner && x < x1 - r + inner && y >= y0 + w && y < y1 - w)
				continue;
			((u32 *)((u8 *)vp->fb + (ulong)y * vp->line_length))[x] = c;
		}
	}
}

static void text(int x, int y, const char *s, int scale, u32 c)
{
	for (; *s; s++, x += font->width * scale) {
		const u8 *g = font->video_fontdata + (u8)*s * font->char_pixel_bytes;
		int row, col;

		for (row = 0; row < font->height; row++)
			for (col = 0; col < font->width; col++)
				if (g[row * font->byte_width + col / 8] & (0x80 >> (col % 8)))
					fill(x + col * scale, y + row * scale, x + (col + 1) * scale,
					     y + (row + 1) * scale, c);
	}
}

static void text_centred(int y, const char *s, int scale, u32 c)
{
	text((vp->xsize - (int)strlen(s) * font->width * scale) / 2, y, s, scale, c);
}

/* the logo from the boot image's ramdisk (an HKUB entry "logo"), or NULL */
static const u32 *find_logo(void)
{
	const void *fdt = (const void *)get_prev_bl_fdt_addr();
	const struct hkub_head *h;
	const struct hkub_ent *e;
	int node, i;
	u64 lo, hi;

	if (!fdt || fdt_check_header(fdt) || (node = fdt_path_offset(fdt, "/chosen")) < 0)
		return NULL;
	lo = fdtdec_get_uint64(fdt, node, "linux,initrd-start", 0);
	if (!lo)
		lo = fdtdec_get_uint(fdt, node, "linux,initrd-start", 0);
	hi = fdtdec_get_uint64(fdt, node, "linux,initrd-end", 0);
	if (!hi)
		hi = fdtdec_get_uint(fdt, node, "linux,initrd-end", 0);
	if (!lo || hi <= lo + sizeof(*h))
		return NULL;
	h = (const void *)(ulong)lo;
	if (h->magic != HKUB_MAGIC || h->count > 16)
		return NULL;
	e = (const void *)(h + 1);
	for (i = 0; i < h->count; i++, e++) {
		const u32 *l = (const void *)(ulong)(lo + e->offset);

		if (strncmp(e->name, "logo", sizeof(e->name)) || lo + e->offset + e->size > hi || e->size < 12)
			continue;
		if (l[0] != LOGO_MAGIC || (u64)l[1] * l[2] + 12 > e->size || l[1] > 1440 || l[2] > 1440)
			return NULL;
		return l;
	}
	return NULL;
}

/* the logo, its top at y; returns the y under it */
static int draw_logo(int y)
{
	const u32 *l = find_logo();
	const u8 *a;
	int w, hgt, x0, x, r;

	if (!l)
		return y + 360;
	w = l[1];
	hgt = l[2];
	a = (const u8 *)(l + 3);
	x0 = (vp->xsize - w) / 2;
	for (r = 0; r < hgt; r++) {
		u32 *row = (u32 *)((u8 *)vp->fb + (ulong)(y + r) * vp->line_length);

		for (x = 0; x < w; x++) {
			u32 v = a[r * w + x];

			row[x0 + x] = 0xff000000 | v << 16 | v << 8 | v;
		}
	}
	return y + hgt;
}

#define BAR_W	560
#define BAR_H	40
#define LOGO_Y	600
#define BAR_Y	1060

static void draw_bar(int percent)
{
	int x0 = (vp->xsize - BAR_W) / 2;

	fill(x0 - 4, BAR_Y - 4, x0 + BAR_W + 4, BAR_Y + BAR_H + 4, 0xff000000);
	pill(x0, BAR_Y, x0 + BAR_W, BAR_Y + BAR_H, 0xffffffff, 5);
	if (percent > 0)
		pill(x0, BAR_Y, x0 + BAR_H + (BAR_W - BAR_H) * (percent > 100 ? 100 : percent) / 100,
		     BAR_Y + BAR_H, 0xffffffff, 0);
}

static int do_x1sbar(struct cmd_tbl *cmdtp, int flag, int argc, char *const argv[])
{
	static bool drawn;

	if (screen_init())
		return CMD_RET_FAILURE;
	if (!drawn || (argc > 2 && !strcmp(argv[2], "new"))) {
		fill(0, 0, vp->xsize, vp->ysize, 0xff000000);
		draw_logo(LOGO_Y);
		drawn = true;
	}
	/* a percent below 0: the logo alone (the USB wait), no bar */
	if (argc < 2 || simple_strtol(argv[1], NULL, 10) >= 0)
		draw_bar(argc > 1 ? (int)simple_strtol(argv[1], NULL, 10) : 0);
	if (argc > 3)
		text_centred(BAR_Y + 160, argv[3], 1, 0xffc8c8c8);
	show();
	return CMD_RET_SUCCESS;
}

U_BOOT_CMD(x1sbar, 4, 0, do_x1sbar,
	   "the boot screen: the logo and a progress bar (percent < 0: no bar)", "[percent [new [line]]]");

/* the menu */
static char titles[MAX_ITEMS][40];
static bool configured[MAX_ITEMS];
static int rows[MAX_ITEMS + 2], nitems;
enum menu_page { MENU_HOME, MENU_POWER, MENU_ADVANCED, MENU_EXPORT };
enum menu_action { MENU_OPEN_POWER = MAX_ITEMS, MENU_OPEN_ADVANCED, MENU_OPEN_EXPORT, MENU_BACK };

static void menu_rows(enum menu_page page, bool export_ready)
{
	int i;

	nitems = 0;
	if (page == MENU_POWER) {
		static const int power_actions[] = { 4, 3, 5 };

		rows[nitems++] = MENU_BACK;
		for (i = 0; i < (int)ARRAY_SIZE(power_actions); i++)
			if (configured[power_actions[i]])
				rows[nitems++] = power_actions[i];
		return;
	}
	if (page == MENU_ADVANCED || page == MENU_EXPORT) {
		rows[nitems++] = MENU_BACK;
		if (page == MENU_ADVANCED) {
			if (configured[6])
				rows[nitems++] = 6;
			if (configured[7])
				rows[nitems++] = 7;
			if (export_ready)
				rows[nitems++] = MENU_OPEN_EXPORT;
		}
		return;
	}
	for (i = 0; i < MAX_ITEMS; i++) {
		if (i == 3) {
			if (configured[3] || configured[4] || configured[5])
				rows[nitems++] = MENU_OPEN_POWER;
		} else if (i == 6) {
			if (configured[6] || configured[7])
				rows[nitems++] = MENU_OPEN_ADVANCED;
		} else if (i != 4 && i != 5 && i != 7 && configured[i]) {
			rows[nitems++] = i;
		}
	}
}

static int menu_find_row(int action)
{
	int i;

	for (i = 0; i < nitems; i++)
		if (rows[i] == action)
			return i;
	return 0;
}

/*
 * Recovery is the shell for the existing actions, not a partition tool. The
 * numeric slots and command strings remain owned by hakios-x1s.env.
 */
#define MENU_BLACK    0xff000000
#define MENU_CARD     0xff1c1c1e
#define MENU_DIVIDER  0xff333338
#define MENU_SELECTED 0xff0d2944
#define MENU_WHITE    0xfff5f5f7
#define MENU_SECOND   0xffa9a9b2
#define MENU_BLUE     0xff0a84ff

enum menu_glyph {
	GLYPH_BOOT, GLYPH_STORAGE, GLYPH_USB, GLYPH_TWRP,
	GLYPH_RESTART, GLYPH_POWER, GLYPH_TOOLS, GLYPH_LOGS,
};

struct menu_style {
	const char *description;
	enum menu_glyph glyph;
};

static const struct menu_style menu_styles[] = {
	{ "Start iOS from the phone", GLYPH_BOOT },
	{ "Use the existing data volume", GLYPH_STORAGE },
	{ "Boot from a connected computer", GLYPH_USB },
	{ "Open your separate recovery", GLYPH_TWRP },
	{ "Return to this menu", GLYPH_RESTART },
	{ "Turn off the phone", GLYPH_POWER },
	{ "Open the existing tools menu", GLYPH_TOOLS },
	{ "Read the captured boot record", GLYPH_LOGS },
};

struct menu_geometry {
	int left, right, top, step, end;
};

static struct menu_geometry menu_geometry(void)
{
	struct menu_geometry m;

	m.left = vp->xsize * 9 / 100;
	m.right = vp->xsize - m.left;
	m.top = vp->ysize * 35 / 100;
	m.step = vp->ysize * 47 / (100 * nitems);
	if (m.step > vp->ysize / 13)
		m.step = vp->ysize / 13;
	m.end = m.top + m.step * nitems;
	return m;
}

/* A clipped rounded card. Corners are decorative; the row has one stable
 * rectangular interaction area across redraws.
 */
static void menu_card(int x0, int y0, int x1, int y1, int radius, u32 colour)
{
	int y, off, dy, inset;

	if (radius > (x1 - x0) / 2)
		radius = (x1 - x0) / 2;
	if (radius > (y1 - y0) / 2)
		radius = (y1 - y0) / 2;
	for (y = y0; y < y1; y++) {
		off = y - y0 < y1 - 1 - y ? y - y0 : y1 - 1 - y;
		inset = 0;
		if (off < radius) {
			dy = radius - off - 1;
			for (inset = radius; inset > 0; inset--) {
				int dx = radius - inset + 1;

				if (dx * dx + dy * dy > radius * radius)
					break;
			}
		}
		fill(x0 + inset, y, x1 - inset, y + 1, colour);
	}
}

static void menu_box(int x, int y, int w, int h, int stroke)
{
	fill(x, y, x + w, y + stroke, MENU_BLUE);
	fill(x, y + h - stroke, x + w, y + h, MENU_BLUE);
	fill(x, y + stroke, x + stroke, y + h - stroke, MENU_BLUE);
	fill(x + w - stroke, y + stroke, x + w, y + h - stroke, MENU_BLUE);
}

static void menu_line(int x, int y, int x1, int y1, int width, u32 colour)
{
	int dx = x1 > x ? x1 - x : x - x1;
	int dy = y1 > y ? y1 - y : y - y1;
	int sx = x < x1 ? 1 : -1, sy = y < y1 ? 1 : -1, error = dx - dy;

	for (;;) {
		int e2 = 2 * error;

		fill(x, y, x + width, y + width, colour);
		if (x == x1 && y == y1)
			break;
		if (e2 > -dy) {
			error -= dy;
			x += sx;
		}
		if (e2 < dx) {
			error += dx;
			y += sy;
		}
	}
}

/* Original vector marks, drawn with the same pixel primitives as the rest of
 * the boot menu. No Apple assets or pretend status indicators.
 */
static void menu_glyph(enum menu_glyph glyph, int x, int y, int u)
{
	int k;

	switch (glyph) {
	case GLYPH_BOOT:
		menu_box(x + 3 * u, y + u, 11 * u, 15 * u, u);
		menu_line(x + 6 * u, y + 5 * u, x + 10 * u, y + 8 * u, u, MENU_BLUE);
		menu_line(x + 10 * u, y + 8 * u, x + 6 * u, y + 11 * u, u, MENU_BLUE);
		return;
	case GLYPH_STORAGE:
		menu_box(x + u, y + 3 * u, 15 * u, 11 * u, u);
		fill(x + 3 * u, y + 10 * u, x + 12 * u, y + 11 * u, MENU_BLUE);
		fill(x + 12 * u, y + 6 * u, x + 14 * u, y + 8 * u, MENU_BLUE);
		return;
	case GLYPH_USB:
		menu_box(x + 2 * u, y + 3 * u, 13 * u, 10 * u, u);
		fill(x, y + 14 * u, x + 17 * u, y + 15 * u, MENU_BLUE);
		return;
	case GLYPH_TWRP:
		menu_box(x + 2 * u, y + 2 * u, 13 * u, 13 * u, u);
		fill(x + 8 * u, y + 5 * u, x + 9 * u, y + 12 * u, MENU_BLUE);
		fill(x + 5 * u, y + 8 * u, x + 12 * u, y + 9 * u, MENU_BLUE);
		return;
	case GLYPH_RESTART:
		menu_line(x + 4 * u, y + 5 * u, x + 11 * u, y + 5 * u, u, MENU_BLUE);
		menu_line(x + 11 * u, y + 5 * u, x + 14 * u, y + 8 * u, u, MENU_BLUE);
		menu_line(x + 14 * u, y + 8 * u, x + 11 * u, y + 12 * u, u, MENU_BLUE);
		menu_line(x + 11 * u, y + 12 * u, x + 4 * u, y + 12 * u, u, MENU_BLUE);
		menu_line(x + 4 * u, y + 5 * u, x + 7 * u, y + 2 * u, u, MENU_BLUE);
		menu_line(x + 4 * u, y + 5 * u, x + 7 * u, y + 8 * u, u, MENU_BLUE);
		return;
	case GLYPH_POWER:
		menu_line(x + 8 * u, y + u, x + 8 * u, y + 8 * u, u, MENU_BLUE);
		menu_line(x + 5 * u, y + 4 * u, x + 2 * u, y + 7 * u, u, MENU_BLUE);
		menu_line(x + 2 * u, y + 7 * u, x + 2 * u, y + 11 * u, u, MENU_BLUE);
		menu_line(x + 2 * u, y + 11 * u, x + 5 * u, y + 14 * u, u, MENU_BLUE);
		menu_line(x + 5 * u, y + 14 * u, x + 11 * u, y + 14 * u, u, MENU_BLUE);
		menu_line(x + 11 * u, y + 14 * u, x + 14 * u, y + 11 * u, u, MENU_BLUE);
		menu_line(x + 14 * u, y + 11 * u, x + 14 * u, y + 7 * u, u, MENU_BLUE);
		menu_line(x + 14 * u, y + 7 * u, x + 11 * u, y + 4 * u, u, MENU_BLUE);
		return;
	case GLYPH_LOGS:
		menu_box(x + 3 * u, y + u, 11 * u, 15 * u, u);
		for (k = 5; k <= 11; k += 3)
			fill(x + 6 * u, y + k * u, x + 11 * u, y + (k + 1) * u, MENU_BLUE);
		return;
	case GLYPH_TOOLS:
		for (k = 3; k <= 11; k += 4)
			menu_card(x + k * u, y + 7 * u, x + (k + 3) * u, y + 10 * u, u, MENU_BLUE);
		return;
	}
}

static void menu_text_fit(int x, int y, int width, const char *value, int scale, u32 colour)
{
	char label[40];
	int chars = width / (font->width * scale);

	if (chars <= 0)
		return;
	if (chars > (int)sizeof(label) - 1)
		chars = sizeof(label) - 1;
	/* Prefer a single smaller line over truncation on a narrower panel. */
	if ((int)strlen(value) > chars && scale > 1) {
		chars = width / font->width;
		scale = 1;
		if (chars > (int)sizeof(label) - 1)
			chars = sizeof(label) - 1;
	}
	snprintf(label, sizeof(label), "%.*s", chars, value);
	text(x, y, label, scale, colour);
}

/* The whole screen once, then redraw just the card on selection changes. */
static void draw_menu(enum menu_page page, int sel, bool full)
{
	struct menu_geometry m = menu_geometry();
	int pad = vp->xsize / 40, unit = vp->xsize / 340;
	int radius = vp->xsize / 34, scale = vp->xsize >= 1000 ? 2 : 1;
	int title_h = font->height * scale;
	int xc = vp->xsize / 2, i, name_x;

	if (unit < 1)
		unit = 1;
	if (17 * unit > m.step) {
		unit = m.step / 17;
		if (unit < 1)
			unit = 1;
	}
	name_x = m.left + 2 * pad + 17 * unit;
	if (full) {
		int hero = 2 * unit, hy = vp->ysize * 10 / 100;
		int footer = vp->ysize * 87 / 100;

		fill(0, 0, vp->xsize, vp->ysize, MENU_BLACK);
		menu_glyph(GLYPH_TWRP, xc - 8 * hero, hy, hero);
		text_centred(vp->ysize * 18 / 100, "HakiOS", scale, MENU_BLUE);
		text_centred(vp->ysize * 22 / 100,
			     page == MENU_POWER ? "Restart & Power" :
			     page == MENU_EXPORT ? "Save Diagnostics" :
			     page == MENU_ADVANCED ? "Advanced Utilities" : "Recovery Menu",
			     scale + 1, MENU_WHITE);
		text_centred(vp->ysize * 28 / 100,
			     page == MENU_POWER ? "Choose how to leave recovery" :
			     page == MENU_EXPORT ? "Export the current U-Boot console over USB" :
			     page == MENU_ADVANCED ? "Check hardware and read boot logs" :
						   "Boot options and diagnostics",
			     1, MENU_SECOND);
		if (page == MENU_EXPORT) {
			text_centred(vp->ysize * 52 / 100, "Connect the phone to a computer by USB.", 1, MENU_SECOND);
			text_centred(vp->ysize * 58 / 100, "Run on the computer:", 1, MENU_SECOND);
			text_centred(vp->ysize * 62 / 100, "fastboot oem console > x1s-boot.log 2>&1", 1, MENU_BLUE);
			text_centred(vp->ysize * 70 / 100, "Read-only export keeps this console record.", 1, MENU_SECOND);
			text_centred(vp->ysize * 74 / 100, "Does not include previous iOS boots.", 1, MENU_SECOND);
		}
		text_centred(footer, "Volume Up / Down to move", 1, MENU_SECOND);
		text_centred(footer + font->height + pad / 3, "Power to select", 1, MENU_SECOND);
	}
	menu_card(m.left, m.top, m.right, m.end, radius, MENU_CARD);
	for (i = 0; i < nitems; i++) {
		int index = rows[i];
		const struct menu_style *style = index >= 0 && index < (int)ARRAY_SIZE(menu_styles) ?
						 &menu_styles[index] : NULL;
		int y = m.top + i * m.step, mid = y + m.step / 2;
		int name_y = mid - title_h / 2;
		int arrow = m.right - pad - unit * 3;
		const char *title = index == MENU_BACK ? "Back" :
				    index == MENU_OPEN_POWER ? "Restart & Power" :
				    index == MENU_OPEN_ADVANCED ? "Advanced Utilities" :
				    index == MENU_OPEN_EXPORT ? "Save Diagnostics to Computer" :
				    index == 6 && !strcmp(titles[i], "More...") ?
				    "Hardware Tools" : titles[i];
		const char *desc = style ? style->description :
				   index == MENU_OPEN_POWER ? "Restart or turn off the phone" :
				   index == MENU_OPEN_ADVANCED ? "Hardware tools and diagnostics" :
				   index == MENU_OPEN_EXPORT ? "Export this boot's console over USB" : NULL;
		enum menu_glyph glyph = style ? style->glyph :
					index == MENU_OPEN_EXPORT ? GLYPH_USB :
					index == MENU_OPEN_ADVANCED ? GLYPH_TOOLS : GLYPH_RESTART;
		bool subtitle = desc && m.step > title_h + font->height + 8;

		if (i == sel) {
			int inset = pad / 4;

			menu_card(m.left + inset, y + inset, m.right - inset,
				  y + m.step - inset, radius, MENU_SELECTED);
			fill(m.left + 2 * inset, mid - 4 * unit, m.left + 3 * inset,
			     mid + 4 * unit, MENU_BLUE);
		} else if (i > 0 && i - 1 != sel) {
			fill(name_x, y, m.right - pad, y + 2, MENU_DIVIDER);
		}
		menu_glyph(glyph, m.left + pad,
			   mid - 8 * unit, unit);
		if (subtitle)
			name_y = mid - (title_h + font->height + 8) / 2;
		menu_text_fit(name_x, name_y, arrow - pad - name_x, title, scale, MENU_WHITE);
		if (subtitle)
			menu_text_fit(name_x, name_y + title_h + 8, arrow - pad - name_x,
				      desc, 1, MENU_SECOND);
		menu_line(arrow, mid - 2 * unit, arrow + 2 * unit, mid, unit,
			  i == sel ? MENU_BLUE : MENU_SECOND);
		menu_line(arrow + 2 * unit, mid, arrow, mid + 2 * unit, unit,
			  i == sel ? MENU_BLUE : MENU_SECOND);
	}
	show();
}

/* The opt-in provider is in exynos-mobile.c, next to the old touchtest. */
int x1s_menu_touch_begin(void);
int x1s_menu_touch_poll(int width, int height, int *down_x, int *down_y,
			int *up_x, int *up_y);
void x1s_menu_touch_end(void);

static int menu_hit_test(int x, int y)
{
	struct menu_geometry m = menu_geometry();

	if (m.step <= 0 || x < m.left || x >= m.right || y < m.top || y >= m.end)
		return -1;
	return (y - m.top) / m.step;
}

static struct udevice *key_dev[3];          /* up, down, power */

static int keys_down(void)
{
	static const char *const labels[] = { "Volume Up", "Volume Down", "Power" };
	int i, m = 0;

	for (i = 0; i < 3; i++) {
		if (!key_dev[i])
			button_get_by_label(labels[i], &key_dev[i]);
		if (key_dev[i] && button_get_state(key_dev[i]) == BUTTON_ON)
			m |= 1 << i;
	}
	return m;
}

/*
 * The computer's say (owner, 14 Nov: the phone must not go into USB mode by itself, but stay on the menu, and when
 * Claude is working on it hands-off, the computer picks the mode). While the menu is up, U-Boot's fastboot listens on
 * USB in the background, as "fastboot" alone would:
 *   fastboot oem run:x1spick N     runs environment slot N (0 = the first), regardless of the visible page
 *   fastboot stage x.hkub; fastboot oem run:hakios load fastboot; fastboot continue
 *                                  the loader from the computer, as "HakiOS over USB" did (xl enter)
 * Nothing on the phone happens by itself: with no key and no computer the menu stays until the heat guard's time.
 */
static int picked = -1;

static int do_x1spick(struct cmd_tbl *cmdtp, int flag, int argc, char *const argv[])
{
	if (argc != 2 || argv[1][0] < '0' || argv[1][0] > '9' || argv[1][1])
		return CMD_RET_USAGE;
	picked = argv[1][0] - '0';
	return CMD_RET_SUCCESS;
}

U_BOOT_CMD(x1spick, 2, 0, do_x1spick,
	   "pick a menu item from the computer (fastboot oem run:x1spick N)", "N");

static int do_x1smenu(struct cmd_tbl *cmdtp, int flag, int argc, char *const argv[])
{
	struct udevice *udc = NULL;
	enum menu_page page = MENU_HOME;
	int sel, last, now, i, action = -1;
	char name[16];
	bool usb_continue = false, touch_active = false;
	ulong keys_at;
	const char *s;
	char *eq;

	if (screen_init())
		return CMD_RET_FAILURE;
	/*
	 * U-Boot's own text never on the menu or the screens its items draw: the console goes to the serial line only
	 * (fastboot's "oem console" still has all of it: the record is kept whatever the devices). "More..." puts the
	 * screen back for the text menu and its tools.
	 */
	env_set("stdout", "serial");
	env_set("stderr", "serial");
	for (i = 0; i < MAX_ITEMS; i++) {
		snprintf(name, sizeof(name), "x1smenu_%d", i);
		s = env_get(name);
		configured[i] = false;
		if (!s || !(eq = strchr(s, '=')) || !eq[1])
			continue;
		configured[i] = true;
		snprintf(titles[i], sizeof(titles[0]), "%.*s", (int)(eq - s), s);
	}
	menu_rows(page, false);
	if (!nitems)
		return CMD_RET_FAILURE;
	sel = env_get_ulong("x1smenu_default", 10, 0);
	if (sel >= 3 && sel <= 5)
		sel = MENU_OPEN_POWER;
	else if (sel == 6 || sel == 7)
		sel = MENU_OPEN_ADVANCED;
	
	/* fastboot in the background, at the address "HakiOS over USB" uses */
	fastboot_init((void *)env_get_hex("fastboot_addr_r", 0), 0);
	if (!udc_device_get_by_index(0, &udc)) {
		g_dnl_clear_detach();
		if (g_dnl_register("usb_dnl_fastboot")) {
			udc_device_put(udc);
			udc = NULL;
		}
	} else {
		udc = NULL;
	}

	menu_rows(page, udc != NULL);
	sel = menu_find_row(sel);
	draw_menu(page, sel, true);
	picked = -1;
	last = keys_down();                         /* a key held from before (the restart) is no press */
	s = env_get("x1s_menu_touch");
	if (!last && s && !strcmp(s, "1"))
		touch_active = x1s_menu_touch_begin() == 0;
	keys_at = get_timer(0);
	for (;;) {
		if (udc) {
			dm_usb_gadget_handle_interrupts(udc);
			if (g_dnl_detach()) {               /* fastboot continue */
				usb_continue = true;
				break;
			}
		}
		schedule();
		if (picked >= 0 && picked < MAX_ITEMS && configured[picked]) {
			ulong t = get_timer(0);

			action = picked;
			/* the answer to the computer's "oem run" goes out before USB is let go */
			while (udc && get_timer(t) < 200)
				dm_usb_gadget_handle_interrupts(udc);
			break;
		}
		if (get_timer(keys_at) < 20)
			continue;
		keys_at = get_timer(0);
		now = keys_down();
		if (now & ~last) {
			if (now & ~last & 1)
				sel = (sel + nitems - 1) % nitems;
			else if (now & ~last & 2)
				sel = (sel + 1) % nitems;
			else {
				int chosen = rows[sel];

				if (chosen >= MAX_ITEMS) {
					int focus = MENU_BACK;

					switch (chosen) {
					case MENU_OPEN_POWER:
						page = MENU_POWER;
						break;
					case MENU_OPEN_ADVANCED:
						page = MENU_ADVANCED;
						break;
					case MENU_OPEN_EXPORT:
						/* This item is only listed after successful USB setup. */
						x1s_diag_begin();
						page = MENU_EXPORT;
						break;
					case MENU_BACK:
						if (page == MENU_EXPORT) {
							x1s_diag_end();
							page = MENU_ADVANCED;
							focus = MENU_OPEN_EXPORT;
						} else {
							focus = page == MENU_POWER ?
								MENU_OPEN_POWER : MENU_OPEN_ADVANCED;
							page = MENU_HOME;
						}
						break;
					}
					menu_rows(page, udc != NULL);
					sel = menu_find_row(focus);
					draw_menu(page, sel, true);
					/* A Power held across the page change must not select. */
					last = now;
					continue;
				}
				action = chosen;
				break;
			}
			draw_menu(page, sel, false);
		}
		if (ctrlc()) {
			action = -1;
			break;
		}
		/* A clean tap can move the highlight only. A physical key, or the
		 * existing deliberate host command, still selects the action. */
		if (touch_active && !now && !last) {
			int x0, y0, x1, y1;
			int tapped = x1s_menu_touch_poll(vp->xsize, vp->ysize,
							&x0, &y0, &x1, &y1);

			if (tapped < 0) {
				touch_active = false;	/* provider already cleaned up */
			} else if (tapped > 0) {
				int row = menu_hit_test(x0, y0);

				if (row >= 0 && row < nitems &&
				    row == menu_hit_test(x1, y1) && row != sel) {
					sel = row;
					draw_menu(page, sel, false);
				}
			}
		}
		last = now;
	}
	if (page == MENU_EXPORT)
		x1s_diag_end();
	if (touch_active)
		x1s_menu_touch_end();
	if (udc) {
		udc_device_put(udc);
		g_dnl_unregister();
		g_dnl_clear_detach();
	}
	if (usb_continue) {
		run_command("x1sbar -1 new", 0);
		return run_command("hakios load fastboot && x1sguard off && hakios boot; pause", 0);
	}
	/* Run the existing environment command by stable slot, not by visible row. */
	if (action < 0 || action >= MAX_ITEMS)
		return CMD_RET_SUCCESS;
	snprintf(name, sizeof(name), "x1smenu_%d", action);
	s = env_get(name);
	eq = s ? strchr(s, '=') : NULL;
	if (!eq || !eq[1])
		return CMD_RET_FAILURE;
	return run_command(eq + 1, 0);
}

U_BOOT_CMD(x1smenu, 1, 0, do_x1smenu,
	   "the S20's recovery menu: actions from x1smenu_0..9 (Title=command)", "");

/*
 * "x1sargs ARGS": the payload "hakios load" took (an XNUP at CONFIG_HAKIOS_PAYLOAD_BASE) again, its command line with
 * ARGS added at the end, through "hakios load ADDR SIZE": one boot image, two ways to start (the menu's "Boot iOS
 * (writable)" adds the storage service and the data volume to the same kernel and image). The copy is made in RAM
 * U-Boot's LMB gives out; nothing else changes.
 */
static int do_x1sargs(struct cmd_tbl *cmdtp, int flag, int argc, char *const argv[])
{
	const u8 *src = (const u8 *)CONFIG_HAKIOS_PAYLOAD_BASE;
	u32 size, at = 8, out = 8;
	phys_addr_t buf = 0;
	u8 *dst;
	char cmd[64];
	int found = 0;

	if (argc < 2)
		return CMD_RET_USAGE;
	if (get_unaligned_le32(src) != 0x50554e58) {
		printf("x1sargs: no payload at %#x (hakios load first)\n", CONFIG_HAKIOS_PAYLOAD_BASE);
		return CMD_RET_FAILURE;
	}
	size = get_unaligned_le32(src + 4);
	if (size > (60u << 20) || lmb_alloc_mem(LMB_MEM_ALLOC_ANY, 0x1000, &buf, size + 8 + 4096, LMB_NONE)) {
		printf("x1sargs: no room for a copy of %u bytes\n", size);
		return CMD_RET_FAILURE;
	}
	dst = (u8 *)buf;
	while (at + 24 <= size + 8) {
		const u8 *e = src + at;
		u32 len = get_unaligned_le32(e + 16), padded = (len + 15) & ~15u;

		if (e[0] == 0)
			break;
		if (at + 24 + padded > size + 8) {
			printf("x1sargs: the payload is damaged\n");
			return CMD_RET_FAILURE;
		}
		memcpy(dst + out, e, 24);
		if (!strncmp((const char *)e, "cmdline", 16)) {
			u32 old = strnlen((const char *)e + 24, len), add = strlen(argv[1]), n = old + 1 + add + 1;

			if (n > 4096) {
				printf("x1sargs: the command line would be too long\n");
				return CMD_RET_FAILURE;
			}
			memcpy(dst + out + 24, e + 24, old);
			dst[out + 24 + old] = ' ';
			memcpy(dst + out + 24 + old + 1, argv[1], add + 1);
			put_unaligned_le32(n, dst + out + 16);
			memset(dst + out + 24 + n, 0, ((n + 15) & ~15u) - n);
			out += 24 + ((n + 15) & ~15u);
			printf("x1sargs: command line: %s\n", (const char *)dst + out - ((n + 15) & ~15u));
			found = 1;
		} else {
			memcpy(dst + out + 24, e + 24, padded);
			out += 24 + padded;
		}
		at += 24 + padded;
	}
	if (!found) {
		printf("x1sargs: the payload has no command line\n");
		return CMD_RET_FAILURE;
	}
	memset(dst + out, 0, 24);
	out += 24;
	put_unaligned_le32(0x50554e58, dst);
	put_unaligned_le32(out - 8, dst + 4);
	snprintf(cmd, sizeof(cmd), "hakios load %lx %x", (ulong)buf, out);
	return run_command(cmd, 0);
}

U_BOOT_CMD(x1sargs, 2, 0, do_x1sargs,
	   "the loaded payload again, ARGS added to its command line", "\"ARGS\"");

/*
 * "x1sguard off": U-Boot's own periodic work (the heat guard of board/samsung/exynos-mobile, every second: the
 * temperatures from the APM, and the power off after hakios_max_minutes) stopped at the hand-over to iOS. With the
 * loader serving the storage (ufs=2) U-Boot's code runs on under the kernel, and with it the guard: it then spoke to
 * the APM alongside the kernel's own heat guard (exynos_thermal), and would power the phone off 30 minutes after
 * U-Boot started (14 Nov: a writable run stopped answering after about 150 s). From the hand-over the kernel's
 * guard watches the heat (exynos_thermal_stop).
 */
#include <cyclic.h>

static int do_x1sguard(struct cmd_tbl *cmdtp, int flag, int argc, char *const argv[])
{
	if (argc < 2 || strcmp(argv[1], "off"))
		return CMD_RET_USAGE;
	cyclic_unregister_all();
	return CMD_RET_SUCCESS;
}

U_BOOT_CMD(x1sguard, 2, 0, do_x1sguard,
	   "U-Boot's heat guard and other periodic work off, at the hand-over to iOS", "off");
