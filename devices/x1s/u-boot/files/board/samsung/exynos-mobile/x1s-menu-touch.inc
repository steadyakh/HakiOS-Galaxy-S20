/* SPDX-License-Identifier: GPL-2.0+ */
/* Included by exynos-mobile.c after the tested x1s touchtest helpers. */
#define X1S_TOUCH_LDOS	0x06
#define X1S_TOUCH_MAX_TAP_MS	500
#define X1S_TOUCH_MAX_PENDING	7

static struct {
	bool enabled, pins_saved, sense_attempted, wait_idle;
	u8 rails_owned;
	u32 con, pud, irq_pud, usi_con;
	unsigned cols, rows, finger;
	int down_x, down_y;
	ulong pressed;
} menu_ts;
static bool menu_touch_faulted;

/* This session changes only the touch-rail bits that were off when it began. */
static int menu_touch_rails_off(void)
{
	u8 now, verify;
	int ret = -EIO;

	if (!menu_ts.rails_owned)
		return 0;
	bb_begin();
	for (int i = 0; i < 2; i++) {
		if (!dos_read(0x03, &now) &&
		    (!(now & menu_ts.rails_owned) ||
		     !dos_write(0x03, now & ~menu_ts.rails_owned)) &&
		    !dos_read(0x03, &verify) && !(verify & menu_ts.rails_owned)) {
			ret = 0;
			break;
		}
	}
	bb_end();
	return ret;
}

int x1s_menu_touch_begin(void);
void x1s_menu_touch_end(void);
int x1s_menu_touch_poll(int width, int height, int *down_x, int *down_y,
			int *up_x, int *up_y);

void x1s_menu_touch_end(void)
{
	int sense_error = 0, rails_error;

	if (!menu_ts.enabled && !menu_ts.pins_saved && !menu_ts.rails_owned)
		return;
	menu_ts.enabled = false;
	if (menu_ts.sense_attempted)
		sense_error = ts_command(0x11);	/* sense off, before removing power */
	if (menu_ts.pins_saved) {
		writel(menu_ts.usi_con, HSI2C_REG(0xc4));
		clrsetbits_le32(0x10730000UL, 0xffu << 24, menu_ts.con);
		clrsetbits_le32(0x10730008UL, 0xffu << 24, menu_ts.pud);
		clrsetbits_le32(0x15850028UL, 0xf, menu_ts.irq_pud);
	}
	rails_error = menu_touch_rails_off();
	if (sense_error || rails_error)
		menu_touch_faulted = true;
	printf("x1s menu touch: stopped (sense off %d, restore rails %d)\n",
	       sense_error, rails_error);
	memset(&menu_ts, 0, sizeof(menu_ts));
}

int x1s_menu_touch_begin(void)
{
	static const u8 expected_id[] = { 0x53, 0x45, 0x37, 0x91, 0x00 };
	u8 id[sizeof(expected_id)], info[11], state, en, en2, l2, l3;
	int ret = -EIO;

	if (menu_ts.enabled)
		return 0;
	if (menu_touch_faulted) {
		printf("x1s menu touch: disabled after restore failure; use buttons\n");
		return -EIO;
	}
	if (!of_machine_is_compatible("samsung,x1s"))
		return -ENODEV;
	bb_begin();
	if (dos_read(0x03, &en) || dos_read(0x05, &l2) || dos_read(0x06, &l3) ||
	    dos_read(0x03, &en2) || en != en2 ||
	    (l2 & 0x7f) != 0x0c || (l3 & 0x7f) != 0x0c)
		goto rail_done;
	menu_ts.rails_owned = X1S_TOUCH_LDOS & ~en;
	if (menu_ts.rails_owned &&
	    (dos_write(0x03, en | X1S_TOUCH_LDOS) ||
	     dos_read(0x03, &en2) || en2 != (en | X1S_TOUCH_LDOS)))
		goto rail_done;
	ret = 0;
rail_done:
	bb_end();
	if (ret)
		goto unavailable;

	if (menu_ts.rails_owned) {
		/* The same 500 ms as touchtest, with the watchdog/scheduler serviced. */
		for (int i = 0; i < 50; i++) {
			schedule();
			mdelay(10);
		}
	}
	menu_ts.con = readl(0x10730000UL) & (0xffu << 24);
	menu_ts.pud = readl(0x10730008UL) & (0xffu << 24);
	menu_ts.irq_pud = readl(0x15850028UL) & 0xf;
	menu_ts.usi_con = readl(HSI2C_REG(0xc4));
	menu_ts.pins_saved = true;
	clrsetbits_le32(0x10730000UL, 0xffu << 24, 0x33u << 24);
	clrbits_le32(0x10730008UL, 0xffu << 24);
	clrbits_le32(0x15850028UL, 0xf);
	/* Use plain touchtest setup; do not alter the separate USI mode register. */
	writel(0, HSI2C_REG(0xc4));
	hsi2c_reset(HSI2C15);
	hsi2c_timing(HSI2C15, 200000000, 100000);
	if (ts_read(0x55, &state, 1) || state != 0x20 ||
	    ts_read(0x22, id, sizeof(id)) || memcmp(id, expected_id, sizeof(id)) ||
	    ts_read(0x23, info, sizeof(info)))	/* READ_PANEL_INFO, as in sec_ts */
		goto unavailable;
	menu_ts.cols = ((unsigned)info[0] << 8) | info[1];
	menu_ts.rows = ((unsigned)info[2] << 8) | info[3];
	/* The event format has 12 bits per axis, even on square sensor grids. */
	if (menu_ts.cols <= 1 || menu_ts.rows <= 1 ||
	    menu_ts.cols > 4096 || menu_ts.rows > 4096)
		goto unavailable;
	if (ts_command(0x62))			/* clear old events */
		goto unavailable;
	menu_ts.sense_attempted = true;
	if (ts_command(0x10))			/* sense on */
		goto unavailable;
	menu_ts.enabled = true;
	menu_ts.wait_idle = true;		/* never consume a touch already queued at start */
	printf("x1s menu touch: ready (%ux%u grid; tap highlights, Power confirms)\n",
	       menu_ts.cols, menu_ts.rows);
	return 0;

unavailable:
	x1s_menu_touch_end();
	printf("x1s menu touch: unavailable; use buttons\n");
	return -EIO;
}

/* One event per key poll. Errors disable touch, not the ordinary key handler. */
int x1s_menu_touch_poll(int width, int height, int *down_x, int *down_y,
			int *up_x, int *up_y)
{
	u8 ev[16];
	unsigned raw_x, raw_y, finger, action;
	int x, y, dx, dy;
	bool idle;

	if (!menu_ts.enabled)
		return -ENODEV;
	idle = (readl(0x15850024UL) & 1) != 0;
	if (idle) {
		menu_ts.wait_idle = false;
		return 0;
	}
	if (ts_read(0x60, ev, sizeof(ev)) || (ev[7] & 0x1f) > X1S_TOUCH_MAX_PENDING) {
		x1s_menu_touch_end();
		printf("x1s menu touch: read/backlog failure; use buttons\n");
		return -EIO;
	}
	if (menu_ts.wait_idle || (ev[0] & 3))	/* stale stream or status event */
		return 0;
	finger = (ev[0] >> 2) & 0xf;
	action = (ev[0] >> 6) & 3;
	raw_x = (ev[1] << 4) | (ev[3] >> 4);
	raw_y = (ev[2] << 4) | (ev[3] & 0xf);
	if (!action || !finger || finger > 10 || width <= 0 || height <= 0 ||
	    raw_x >= menu_ts.cols || raw_y >= menu_ts.rows)
		goto reject;
	x = (u64)raw_x * (width - 1) / (menu_ts.cols - 1);
	y = (u64)raw_y * (height - 1) / (menu_ts.rows - 1);
	if (action == 1) {
		if (menu_ts.finger)
			goto reject;		/* no second finger or duplicate press */
		menu_ts.finger = finger;
		menu_ts.down_x = x;
		menu_ts.down_y = y;
		menu_ts.pressed = get_timer(0);
		return 0;
	}
	if (menu_ts.finger != finger || get_timer(menu_ts.pressed) > X1S_TOUCH_MAX_TAP_MS)
		goto reject;
	dx = x - menu_ts.down_x;
	dy = y - menu_ts.down_y;
	if (dx > width / 36 || dx < -width / 36 || dy > height / 80 || dy < -height / 80)
		goto reject;			/* drag, not a tap */
	if (action != 3)
		return 0;
	if (ev[7] & 0x1f)
		goto reject;			/* another contact may still be pending */
	menu_ts.finger = 0;
	*down_x = menu_ts.down_x;
	*down_y = menu_ts.down_y;
	*up_x = x;
	*up_y = y;
	return 1;

reject:
	menu_ts.finger = 0;
	menu_ts.wait_idle = true;
	return 0;
}
