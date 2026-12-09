# Test 358: Jesvi/Mu-Silicium recovery menu, SM-G981B

**Use this path for Test 358. Do not use the U-Boot menu, HKUB packer or U-Boot verifier.** Test 358 uses the Jesvi XNU loader in Mu-Silicium's Android v2 BOOT. The public G981B donor is `steadyakh/Jesvi-iOS-G981B` at `186af626a3e1a64a5461843f5ee1252517eff39b`. It already routes Boot iOS to its normal kernel handoff and Restart into TWRP to Samsung's recovery restart reason. Its Boot-only build does not set a `misc` flag. The patch uses those existing actions and makes the screen wait for buttons, with a read-only USB logs page. No UEFI rebuild, touchscreen, new reboot register sequence or additional partition writes.

## Build locally in Codex

1. Locate the exact local Jesvi checkout and build inputs used for **Test 358**, including `xnuloader/identity.h`, `xnuloader/menu_font.h`, and the original `applelogo.h` if that build used it. Keep the same toolchain/build options. Use the last known-good Test 358 BOOT file, verified against the SHA-256 recorded when that image was built/read back. Also keep a separate byte-for-byte rollback backup of the currently installed BOOT. Do not substitute public-prebuilt or placeholder identity/font inputs.
2. Download [the Jesvi patch](jesvi-x1s-recovery-menu.patch). Use a separate copy/worktree of the exact build, preserving any local Test 358 edits and generated inputs. Set the three absolute paths and the independently recorded hash. In WSL/Linux (Clang and lld-link on PATH, or set `CC` and `LD` as for Test 358):

   ```bash
   export JESVI=/absolute/path/to/test358-jesvi-worktree
   export TEST358_BOOT=/absolute/path/to/known-good-test358-boot.img
   export TEST358_SHA256='<independently recorded Test 358 SHA-256>'
   export PATCH=/absolute/path/to/jesvi-x1s-recovery-menu.patch
   export CANDIDATE=/absolute/path/to/test358-menu-only.img

   cd "$JESVI"
   git apply --check --ignore-space-change "$PATCH"
   git apply --ignore-space-change "$PATCH"
   test -s xnuloader/identity.h && test -s xnuloader/menu_font.h
   python3 tools/x1s/test-loader-only.py

   # Keep all other Test 358 loader flags, generated headers and toolchain unchanged.
   LOG_IN_BOOT=1 FLASH_BOOT_ONLY=1 X1S_RECOVERY_MENU_TEST=1 bash xnuloader/build.sh
   file xnuloader/loader.efi
   X1S_TEST_EFI="$PWD/xnuloader/loader.efi" python3 tools/x1s/test-loader-only.py
   python3 tools/x1s/pack-boot.py --replace-loader-in "$TEST358_BOOT" \
     --baseline-sha256 "$TEST358_SHA256" --loader xnuloader/loader.efi -o "$CANDIDATE"
   python3 tools/x1s/pack-boot.py --replace-loader-in "$TEST358_BOOT" \
     --baseline-sha256 "$TEST358_SHA256" --loader xnuloader/loader.efi --verify-candidate "$CANDIDATE"
   sha256sum "$TEST358_BOOT" "$CANDIDATE"
   ```

   Stop if any check fails. Do not skip header validation, regenerate the partition tail, or switch to a full reinstall to make it pass. If patch context differs, rebase on the local `xnuloader/loader.c`, `xnuloader/build.sh` and packer; do not fall back to building the public donor for the phone. If the loader-only layout or header ID is unknown, report the exact packer command, header/section offsets and error, without uploading a private firmware image.

3. A successful offline check says **`PASS: only XNUP loader.efi and Android boot ID may differ`**. It requires the known Mu-Silicium payload at file offset `0x100870`, a Samsung DT table and a valid existing packer ID. The existing UEFI outside that slot, kernel, root/init (including 2×), boot arguments, DT table, BOOT log slot and trailing bytes are preserved. External iOS data is not included or rewritten. The packer never talks to a phone. Keep Wi-Fi, audio, graphics, clocks and other experiments out of this build.

## Phone checklist

- **Before writing:** Confirm the physical TWRP route works on the current image with the operator's usual key/cable sequence. Have the verified rollback BOOT available in TWRP. Show the candidate SHA and byte-verification result, then wait for approval. Flash only **BOOT** with the local working TWRP readback workflow; the donor's `tools/x1s/twrp-flash-boot.sh "$CANDIDATE"` is for Windows Git Bash with adb. Never use the Jesvi full-install ZIP, flash a RECOVERY image, edit `misc`, or use fastboot writes for this test.
- **Menu entry:** Do a normal cold power-on with no recovery buttons held. The loader must wait on a three-entry menu, with no countdown or auto-boot. Volume Up/Down move; Power selects. No touch input. If black/no menu, stop and restore BOOT via the physical TWRP route.
- **USB logs:** Select **Boot logs (USB)** and connect the computer. Current-loader text must include `X1S RECOVERY MENU v1: button menu ready` and `X1S RECOVERY MENU v1: USB log access (read-only)`. On Windows (existing Jesvi libusb client, expects USB `18d1:d00d`):

   ```text
   py -3 tools/x1s/fb.py oem menulog
   py -3 tools/x1s/fb.py get_staged test358-menu-live.txt
   py -3 tools/x1s/fb.py oem lastlog
   py -3 tools/x1s/fb.py get_staged test358-menu-last.bin
   ```

   Run each retrieval only when its preceding stage command succeeds. Platforms where the loader enumerates as fastboot can use `fastboot oem menulog` / `fastboot oem lastlog` with `fastboot get_staged FILE`. `lastlog` is the existing BOOT-slot readback, so it may contain an earlier run, zeros or no useful data if nothing was saved. It is not a capture of a currently running iOS system. Power returns to the menu. A safe negative check while in this screen is `oem boot`: it should reply `FAIL x1s recovery: read-only log access` and stay in the menu. If USB cannot start, Power returns from the failure screen.
- **Boot iOS:** Select it using the buttons. Expect the same startup and existing data. On a run that returns or produces saved logs, look for `X1S RECOVERY MENU v1: Boot iOS` and `== XNULOADER run (menu) ==`. In iOS, verify **375×812 points at 2×, 750×1624 render pixels** and existing Home Screen/Settings/data. Do not count the menu itself as evidence of a successful iOS boot.
- **Menu to TWRP:** Return to the menu on a normal power-on, select **Restart into TWRP**. Expect the status screen `Restarting into recovery (TWRP)`, then the existing TWRP UI and recovery adb. No log write is added for this reset; landing in TWRP is the pass condition.
- **Physical route:** From powered off, use the exact same hardware-button/cable route used before the test. Expect the existing TWRP to appear without going through the Jesvi menu. Failure in either TWRP route is not a pass.
- **Rollback:** If any required step fails, restore the saved BOOT from TWRP and verify its readback hash. Record the last visible screen, USB enumeration and whether the physical TWRP route still worked. No other partition should be restored or changed for this test.

## Validation done off-phone

The opt-in and original-default loaders cross-linked as ARM64 EFI applications against the public donor source with synthetic identity and font headers. These builds are compile fixtures only, **never flash them**. Six host tests exercised overlay and verification with the compiled EFI and synthetic BOOT, including an opaque tail, a changed candidate tail, a wrong baseline hash, an unmarked or oversized loader, a signed-footer marker check and an invalid boot ID. The actual Test 358 BOOT and phone were not available here.
