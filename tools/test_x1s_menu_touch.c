/* SPDX-License-Identifier: GPL-2.0+ */
/* Host fixture for the exact x1s menu touch provider; no real MMIO. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
typedef unsigned long ulong;
#define HSI2C15 0x108D0000UL
#define HSI2C_REG(o) (HSI2C15 + (o))
static ulong now;
static bool correct_board = true, have_event, bus_fault, fail_sense, fail_restore;
static u8 rail_en, rail2, rail3, ev[16], id_tail;
static unsigned io_count, rail_writes, sense_stops, bb_busy, schedule_calls;
static u32 gpp_con, gpp_pud, irq_pud, hsi_usi;

static bool of_machine_is_compatible(const char *s)
{
	return correct_board && !strcmp(s, "samsung,x1s");
}
static void bb_begin(void) { assert(!bb_busy); bb_busy++; }
static void bb_end(void) { assert(bb_busy == 1); bb_busy--; }
static int dos_read(u8 reg, u8 *v)
{
	assert(bb_busy);
	io_count++;
	*v = reg == 3 ? rail_en : reg == 5 ? rail2 : rail3;
	return 0;
}
static int dos_write(u8 reg, u8 v)
{
	assert(bb_busy && reg == 3);
	rail_writes++;
	if (fail_restore && !(v & 0x06))
		return -EIO;
	rail_en = v;
	return 0;
}
static void hsi2c_reset(ulong b) { assert(b == HSI2C15); }
static void hsi2c_timing(ulong b, u32 ipclk, u32 op_clk)
{
	assert(b == HSI2C15 && ipclk == 200000000 && op_clk == 100000);
}
static void schedule(void) { schedule_calls++; }
static void mdelay(ulong ms) { now += ms; }
static ulong get_timer(ulong base) { return now - base; }
static u32 *gpio(ulong reg)
{
	switch (reg) {
	case 0x10730000UL: return &gpp_con;
	case 0x10730008UL: return &gpp_pud;
	case 0x15850028UL: return &irq_pud;
	case HSI2C_REG(0xc4): return &hsi_usi;
	default: assert(false); return NULL;
	}
}
static u32 readl(ulong reg)
{
	return reg == 0x15850024UL ? !have_event : *gpio(reg);
}
static void writel(u32 value, ulong reg) { *gpio(reg) = value; }
static void clrsetbits_le32(ulong reg, u32 clear, u32 set)
{
	u32 *v = gpio(reg);

	*v = (*v & ~clear) | set;
}
static void clrbits_le32(ulong reg, u32 clear) { clrsetbits_le32(reg, clear, 0); }
static int ts_read(u8 cmd, u8 *buf, int len)
{
	static const u8 id[] = {0x53, 0x45, 0x37, 0x91, 0};

	if (cmd == 0x55) {
		assert(len == 1);
		buf[0] = 0x20;
	} else if (cmd == 0x22) {
		assert(len == (int)sizeof(id));
		memcpy(buf, id, sizeof(id));
		buf[4] = id_tail;
	} else if (cmd == 0x23) {
		assert(len == 11);
		memset(buf, 0, (size_t)len);
		buf[0] = buf[2] = 0x10;	/* the square 4096x4096 sensor grid */
	} else {
		assert(cmd == 0x60 && len == 16 && have_event);
		if (bus_fault)
			return -EIO;
		have_event = false;
		memcpy(buf, ev, sizeof(ev));
	}
	return 0;
}
static int ts_command(u8 cmd)
{
	if (cmd == 0x62)
		have_event = false;
	else if (cmd == 0x10 && fail_sense)
		return -EIO;
	else if (cmd == 0x11)
		sense_stops++;
	return 0;
}

#include "../devices/x1s/u-boot/files/board/samsung/exynos-mobile/x1s-menu-touch.inc"

static int x0, y0, x1, y1;
static int poll(void) { return x1s_menu_touch_poll(1440, 3200, &x0, &y0, &x1, &y1); }
static int event(unsigned action, unsigned finger, unsigned x, unsigned y, u8 pending)
{
	memset(ev, 0, sizeof(ev));
	ev[0] = (action << 6) | (finger << 2);
	ev[1] = x >> 4;
	ev[2] = y >> 4;
	ev[3] = ((x & 15) << 4) | (y & 15);
	ev[7] = pending;
	have_event = true;
	return poll();
}

static void restored(void)
{
	assert(rail_en == 0x19 && !bb_busy);
	assert(gpp_con == 0xA1234567 && gpp_pud == 0xA89ABCDE && irq_pud == 0x1F && hsi_usi == 1);
}

int main(void)
{
	rail_en = 0x19;
	rail2 = rail3 = 0x8C;
	gpp_con = 0xA1234567;
	gpp_pud = 0xA89ABCDE;
	irq_pud = 0x1F;
	hsi_usi = 1;

	/* The caller's offline/unsupported path never touches rails or the controller. */
	correct_board = false;
	assert(x1s_menu_touch_begin() < 0 && io_count == 0);
	correct_board = true;
	rail2 = 0x8B;
	assert(x1s_menu_touch_begin() < 0 && rail_writes == 0);
	restored();
	rail2 = 0x8C;
	id_tail = 1;
	assert(x1s_menu_touch_begin() < 0 && sense_stops == 0);
	restored();
	id_tail = 0;
	fail_sense = true;
	assert(x1s_menu_touch_begin() < 0 && sense_stops == 1);
	restored();
	fail_sense = false;

	assert(x1s_menu_touch_begin() == 0 && rail_en == 0x1F && schedule_calls >= 50);
	assert(event(1, 1, 2048, 2048, 0) == 0);	/* not armed before idle */
	assert(event(3, 1, 2048, 2048, 0) == 0);
	assert(poll() == 0);
	assert(event(3, 1, 2048, 2048, 0) == 0);	/* orphan release */
	assert(poll() == 0);
	assert(event(1, 1, 2048, 2048, 0) == 0);
	assert(event(3, 1, 2048, 2048, 0) == 1);
	assert(x0 == 719 && x1 == 719 && y0 == 1599 && y1 == 1599);
	assert(event(1, 1, 100, 100, 0) == 0);
	assert(event(2, 1, 1200, 100, 0) == 0);	/* drag */
	assert(event(3, 1, 100, 100, 0) == 0);
	assert(poll() == 0);
	assert(event(1, 1, 100, 100, 0) == 0);
	assert(event(1, 2, 101, 101, 0) == 0);	/* double contact */
	assert(event(3, 1, 100, 100, 0) == 0);
	assert(poll() == 0);
	assert(event(1, 1, 100, 100, 0) == 0);
	now += 501;
	assert(event(3, 1, 100, 100, 0) == 0);	/* held contact */
	x1s_menu_touch_end();
	restored();
	x1s_menu_touch_end();			/* no second restore */

	assert(x1s_menu_touch_begin() == 0);
	assert(event(1, 1, 100, 100, 8) < 0);	/* bounded backlog fallback */
	restored();
	have_event = false;
	assert(x1s_menu_touch_begin() == 0);
	bus_fault = true;
	assert(event(1, 1, 100, 100, 0) < 0);	/* I2C fallback */
	restored();
	bus_fault = false;
	have_event = false;
	assert(x1s_menu_touch_begin() == 0);
	rail_en |= 0x80;				/* unrelated regulator bit is not overwritten */
	x1s_menu_touch_end();
	assert(rail_en == 0x99);
	rail_en = 0x1B;				/* LDO2 was on; restore only LDO3 */
	assert(x1s_menu_touch_begin() == 0);
	x1s_menu_touch_end();
	assert(rail_en == 0x1B);
	assert(!bb_busy);
	rail_en = 0x19;
	assert(x1s_menu_touch_begin() == 0);
	fail_restore = true;
	x1s_menu_touch_end();
	assert(rail_en == 0x1F && !bb_busy);
	assert(x1s_menu_touch_begin() < 0 && poll() < 0); /* no retrial on unknown rail state */
	puts("x1s menu touch fixture passed");
	return 0;
}
