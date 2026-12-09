# SM-G981B HakiOS recovery-style boot menu

This updates the existing **x1s U-Boot menu in BOOT**. It is not an alternate Android recovery and does not replace TWRP. Use this only if the last successful local BOOT already uses the x1s U-Boot `x1smenu` path. This cannot replace a Jesvi/Mu-Silicium or different boot chain by substituting one binary.

## What the menu can do

The home page has Boot iOS from storage, Boot iOS (writable), HakiOS over USB, Advanced Utilities, and Restart & Power. **Restart into TWRP**, Restart, and Power off are under **Restart & Power**, not on the home screen. Hardware Tools, Boot logs, and Save Diagnostics to Computer are under **Advanced Utilities**. Save Diagnostics is shown only when the USB gadget registered. Existing Fastboot indices 0–7 still select the same actions directly. The obsolete keyboard-less Shell item in the existing text utilities is replaced by Boot logs. No erase, partitioning, iCloud/Finder restore, root security, or SSH actions are added. Use only a boot entry that already works in the known-good local package.

**Entry:** turn the phone on normally with the compatible BOOT installed. That U-Boot's existing `bootcmd` opens the menu and waits; it does not auto-start iOS. To return from iOS, use the normal restart if the local build supports it. **TWRP:** use your existing Samsung recovery button sequence, just as before, or use **Restart & Power → Restart into TWRP** from the menu (the existing `restart recovery` command). Verify both separately on the phone. Do not replace the recovery partition.

With buttons, Volume Up/Down move the highlight and Power opens the selected action. Optional menu touch is default-off. In the touch experiment, a clean tap highlights a row and Power confirms it; touch alone does not boot/restart. Some panel, rail, or I2C mismatches fall back to buttons. See [MENU-TOUCH.md](MENU-TOUCH.md) for the separate touch test.

Boot logs opens the current console recording, newest retained page first. Buttons page through it and Power returns. The viewer does not write storage, consume the existing capture, or claim to save the last iOS crash across reboot. To keep a copy, open **Advanced Utilities → Save Diagnostics to Computer**, connect a data cable, and run `fastboot oem console > hakios-boot.log 2>&1` on the computer. Press Power on Back to return. The export is current U-Boot only; unrelated Fastboot commands are refused while this page is open. For prior iOS logs the [BOOT-LOGS.md](BOOT-LOGS.md) notes distinguish the live Jesvi loader's separately supported saved-log path from the U-Boot menu.

## Codex: one command to make the BOOT candidate

Run this from the menu checkout on the same build computer. Use the exact last successful raw BOOT and its previously recorded digest. The work directory and candidate filename must not exist. The default UEFI revision is the published x1s pin; use `--uefi-rev` only if the verified local baseline used a different revision.

```sh
python3 devices/x1s/prepare-menu-boot.py \
  --baseline "$LAST_BOOTABLE" --baseline-sha256 "$LAST_BOOTABLE_SHA" \
  --uefi "$HAKIOS_UEFI" --work-dir "$NEW_UBOOT_WORKDIR" \
  --candidate "$NEW_MENU_BOOT"
```

This builds the first, buttons-only ARM candidate, rejects a baseline that does not contain the existing x1s menu, and verifies the unchanged local payload and DTB before returning. It never flashes. The test image is intentionally **not** bundled with unverified Wi-Fi, audio or graphics patches.

## Manual build and isolated phone test

1. Use the last successful SM-G981B BOOT with the working init-only scale patch. Save a local copy and record its SHA-256. Confirm the installed TWRP still starts independently before changing anything.
2. Use the same known-good x1s U-Boot and HakiOS UEFI upstream revisions as the baseline. Set `HAKIOS_UEFI` to that checkout and set `U_BOOT` to a **fresh nonexistent directory**: `build.sh` only overlays the source and applies `x1s.patch` on first clone. Build `devices/x1s/u-boot/build.sh` with the existing AArch64 toolchain. This first test leaves menu touch off.
3. Use the offline `devices/x1s/menu-boot.py replace` and `verify` commands below. The verifier checks that the HKUB payload/loader/init bundle, stock device tree, other sections and boot args exactly match the known-good baseline. If exact image format or baseline validation fails, stop; do not trim a footer or make a substitute BOOT just to pass. The tool never writes a partition.

   ```sh
   python3 devices/x1s/menu-boot.py replace --baseline "$LAST_BOOTABLE" \
     --baseline-sha256 "$LAST_BOOTABLE_SHA" --u-boot "$MENU_UBOOT_BIN" \
     --candidate "$NEW_MENU_BOOT"
   python3 devices/x1s/menu-boot.py verify --baseline "$LAST_BOOTABLE" \
     --baseline-sha256 "$LAST_BOOTABLE_SHA" --u-boot "$MENU_UBOOT_BIN" \
     --candidate "$NEW_MENU_BOOT"
   ```

4. With a verified rollback and charged test phone, Codex can test only the BOOT candidate through the established TWRP process. Start with buttons. Check normal entry, hardware recovery entry, **Restart into TWRP**, Boot logs and return, and the same known-good iOS boot choice. Verify the expected display and thermal profile inside iOS. If any control fails, stop and restore the known-good BOOT rather than testing touch.
5. In a separate fresh build, add `x1s_menu_touch=1` locally as documented in [MENU-TOUCH.md](MENU-TOUCH.md). Repeat the checks and verify that a tap only highlights, dragging does not select, the physical keys work on failure, and the touch provider is cleaned up before an action. No changes to audio, Wi-Fi or graphics go into either BOOT candidate.

Host validation: renderer guard/selection fixture, touch provider and menu routing harnesses, log console fixture, seven BOOT comparison tests. These do not prove physical touch, TWRP entry, or the actual local device build.

