# Optional SM-G981B Recovery Menu touch test

This is an opt-in U-Boot input experiment layered on the visual Recovery Menu. Buttons remain the default, and **touch never launches a menu action**. A short single-finger tap can highlight one row. Volume keys still move the highlight, and physical Power confirms the row. Existing Samsung Power/Volume recovery entry, the TWRP item, menu bindings, and the Fastboot control path are unchanged.

Test 21 on the SM-G981B already verified `touchtest` at this stage: 102 touch events, Y79A controller ID `53 45 37 91 00`, and its rails returned to their initial state. This uses its existing HSI2C15 and S2DOS05 helpers rather than adding a hardware recipe. It is limited to the x1s device-tree compatible and that controller ID. The controller must be in application mode, the original rail-voltage checks must pass, and the `sec_ts` panel-info query must return a valid sensor grid. No coordinate range or orientation is guessed if probing fails. This test intentionally does not take the old `touchtest usi` route or write its separate USI mode register. It does not change the display rails, clock, framebuffer settings, kernel, loader, init, or storage layout.

## Run two independent builds

1. Build the Recovery Menu normally first, from a fresh U-Boot checkout via `devices/x1s/u-boot/build.sh`. The touch experiment is off unless `x1s_menu_touch=1` is explicitly set, even when this source is present. Verify existing physical controls and TWRP recovery with no touch initialization lines.
2. For the separate touch-enabled build, add `x1s_menu_touch=1` to the local copy of `devices/x1s/u-boot/files/board/samsung/exynos-mobile/hakios-x1s.env` before building. Use a fresh `U_BOOT` checkout/output directory again; the build script only copies the overlay and applies patches on initial checkout. Do not persist the setting on the phone. Use the same known-good remaining payload and keep the prior boot image/recovery path available.
3. Start the HakiOS menu without holding a key when it appears. Expected log: `x1s menu touch: ready (<cols>x<rows> grid; tap highlights, Power confirms)`. Tap the middle of a non-destructive row. Verify that the highlight changes to the correct row, and that **nothing launches until Power is pressed**. Check all vertical positions, including near top/bottom and outside the cards. Holding, dragging, two-finger input and malformed or orphan events do not activate a row. Check the volume keys still work with a finger held on the screen. Do not use touch to choose a boot action if mapping is incorrect.
4. Leave the menu with Power or Fastboot. Expect `x1s menu touch: stopped (sense off 0, restore rails 0)` before the selected command. Recheck physical recovery entry and the Recovery Menu's TWRP action as separate tests. If probe/read/backlog fails, the log says to use buttons, and touch is disabled for that menu session. If restoration gives a nonzero status, stop testing touch and return to the known-good button-only boot; no new touch session is started until reboot.

Host fixture (mocks all hardware accesses; does not replace ARM/phone verification):

```sh
cc -std=gnu11 -Wall -Wextra -Werror tools/test_x1s_menu_touch.c -o /tmp/test_x1s_menu_touch
/tmp/test_x1s_menu_touch
```
