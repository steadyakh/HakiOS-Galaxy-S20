# Test 363: HTML-style Jesvi recovery and pre-boot touch

Use the **bootable Test 363 Jesvi build**, not the U-Boot path, Test 358 binaries, or the public iOS 16.5 donor boot image. This incremental patch is on top of PR #14's first Jesvi patch. It draws the approved HTML preview natively: black page, blue hero/button icons, rounded cards, muted descriptions, chevrons and a separate **Restart & Power** section. The only actions are **Boot iOS**, **Boot Logs (USB)** and **Restart into TWRP**. There is no browser in the loader. Volume moves, Power selects, and there is no countdown.

## What the source says about touch

The [pinned firmware build](https://github.com/steadyakh/Jesvi-iOS-G981B/blob/186af626a3e1a64a5461843f5ee1252517eff39b/.github/workflows/uefi-x1s.yml) uses [Mu-Silicium x1sPkg](https://github.com/Project-Silicium/Mu-Silicium/blob/5cbdfb2aa7ab7ef52d145705b7898ff84fae03f5/Platforms/Samsung/x1sPkg/x1s.dsc). Its input components list the keypad drivers, not a touchscreen driver. The [Jesvi firmware overlay](https://github.com/steadyakh/Jesvi-iOS-G981B/blob/186af626a3e1a64a5461843f5ee1252517eff39b/tools/uefi/apply-x1s.py) does not add one. The [Jesvi kernel touch driver](https://github.com/steadyakh/Jesvi-iOS-G981B/blob/186af626a3e1a64a5461843f5ee1252517eff39b/xnu/files/bsd/dev/redwood_sec_ts.c) powers the SEC touchscreen's rails and polls it **after** loader handoff. Working iOS touch is not proof of working loader touch.

This patch checks the actual device for the [UEFI Absolute Pointer Protocol](https://uefi.org/specs/UEFI/2.10/12_Protocols_Console_Support.html#efi-absolute-pointer-protocol), polls it only before iOS, and supports genuine taps if a working device is present. It does not guess PMIC/GPIO writes or claim to initialize a controller when firmware exposes none. If Test 363 reports `no absolute pointer; buttons only` or exposes a pointer that never produces finger samples, **touch is not ready on that firmware**. Keep the button-operated skin. The next separate hardware task needs the exact G981B touch controller/power/pin mapping and a verified pre-boot driver (not an orientation tweak). Collect the probe log and identifier of the exact local Mu-Silicium build; don't upload a private BOOT image.

## Build in the exact Test 363 checkout

Keep the generated Test 363 `identity.h`, `menu_font.h`, optional `applelogo.h`, existing toolchain and original build flags. Use a separate local worktree or copy with all Test 363 edits. Record the independent SHA-256 of the already bootable Test 363 BOOT, and keep a separate known-good rollback BOOT. This overlay changes only the embedded loader and boot ID. It does not replace UEFI, kernel, init-only scaling, display timings, recovery, misc or iOS data.

```bash
export JESVI=/absolute/path/to/test363-jesvi
export TEST363_BOOT=/absolute/path/to/known-good-test363-boot.img
export TEST363_SHA256='<independently recorded Test 363 SHA-256>'
export PATCH=/absolute/path/to/jesvi-x1s-recovery-touch.patch
export CANDIDATE=/absolute/path/to/test363-html-probe.img
cd "$JESVI"
# Apply only on top of the first Jesvi patch, if it is already in the working tree.
git apply --check --ignore-space-change "$PATCH"
git apply --ignore-space-change "$PATCH"
test -s xnuloader/identity.h && test -s xnuloader/menu_font.h
cc -std=c11 -Wall -Wextra -Werror tools/x1s/test-recovery-touch.c -o /tmp/x1s-recovery-touch
/tmp/x1s-recovery-touch
LOG_IN_BOOT=1 FLASH_BOOT_ONLY=1 X1S_RECOVERY_MENU_TEST=1 \
  X1S_RECOVERY_TOUCH=probe X1S_RECOVERY_ORIENT=0 bash xnuloader/build.sh
file xnuloader/loader.efi
X1S_TEST_EFI="$PWD/xnuloader/loader.efi" python3 tools/x1s/test-loader-only.py
python3 tools/x1s/pack-boot.py --replace-loader-in "$TEST363_BOOT" \
  --baseline-sha256 "$TEST363_SHA256" --loader xnuloader/loader.efi -o "$CANDIDATE"
python3 tools/x1s/pack-boot.py --replace-loader-in "$TEST363_BOOT" \
  --baseline-sha256 "$TEST363_SHA256" --loader xnuloader/loader.efi --verify-candidate "$CANDIDATE"
sha256sum "$TEST363_BOOT" "$CANDIDATE"
```

If the local tree lacks the v1 Jesvi changes, apply the verified [v1 Jesvi patch](jesvi-x1s-recovery-menu.patch) first, after a dry run; do not apply it twice. If any check fails, stop and rebase against local files rather than using the public donor for the phone. Require `PASS: only XNUP loader.efi and Android boot ID may differ`. Use only the established TWRP **BOOT-only** flash/readback flow and preserve the verified rollback image. Do not use fastboot writes or the Jesvi full-install ZIP. Keep Wi-Fi, audio, graphics and other experiments out of this build.

### Use the smooth HTML-style font (recommended)

After applying the v2 touch patch and **before** the loader build, also apply [the smooth-font patch](jesvi-x1s-recovery-smooth.patch). Generate its font header from local Liberation Sans files with Python 3 and Pillow (e.g. WSL packages `python3-pil`, `fontconfig`, `fonts-liberation`). Confirm both font matches really are Liberation Sans; alternatively set the two paths explicitly from your local font installation. Do not distribute the generated header, TTF files, or any iOS font.

```bash
export STYLES=/absolute/path/to/jesvi-x1s-recovery-smooth.patch
git apply --check --ignore-space-change "$STYLES"
git apply --ignore-space-change "$STYLES"
fc-match 'Liberation Sans:style=Regular'
fc-match 'Liberation Sans:style=Bold'
REGULAR=$(fc-match -f '%{file}' 'Liberation Sans:style=Regular')
BOLD=$(fc-match -f '%{file}' 'Liberation Sans:style=Bold')
python3 tools/x1s/mk-recovery-font.py "$REGULAR" "$BOLD" xnuloader/x1s_recovery_font_gen.h
```

The patch changes lettering only; the touch geometry and three verified dispatch paths are unchanged. The full HTML remains a prototype: its extra boot modes and utility screens are not wired into this firmware test. The new renderer was run on a host framebuffer, and the ARM64 EFI compiled and passed all six synthetic overlay tests. Test 363 on-device remains unverified.

## On-phone checks

1. **Physical TWRP baseline and menu:** Verify your usual physical button/cable route first. After the BOOT-only test write and hash readback, power on normally. Expect the HTML-style recovery screen with all three rows and no countdown. Verify volume focus moves to all rows. If black, restore the known-good BOOT using physical TWRP.
2. **Coordinate probe (no tap executes):** Tap each row's center, then near its left/right edges. Tap the gap before **Restart & Power** and the area outside the card. Press in one row, drag to another, then release, and confirm it is rejected. Use volume/power to enter **Boot Logs (USB)** and retrieve the current loader log:
   ```text
   py -3 tools/x1s/fb.py oem menulog
   py -3 tools/x1s/fb.py get_staged test363-recovery-probe.txt
   ```
   Repeat the stage command before every fresh retrieval. Optional saved log: `oem lastlog`, then `get_staged test363-recovery-last.bin`. It can be old or empty. USB should enumerate as `18d1:d00d`; Power returns to the menu. `oem boot` must still fail read-only. For the Back target, tap it in probe mode before the final live log retrieval.
3. **Read the evidence:** Expect `X1S RECOVERY MENU v2: HTML-style Jesvi recovery`, then either `X1S RECOVERY TOUCH v2: ready mode=probe orient=... range=... screen=...` or a buttons-only reason. Successful taps produce `down raw=... pixel=... target=...`, a matching `up` and `would activate <row>`. Blank areas should report `target=none`; a cross-row drag must not produce `would activate`. Compare mapped samples to the logged half-open row rectangles and the visible row. If axes do not line up, rebuild **probe**, not actions, with `X1S_RECOVERY_ORIENT`: bit 2 swaps axes first, bit 0 mirrors display X, bit 1 mirrors display Y. Verify all rows again. No firmware input means no actions build.
4. **Only when coordinates pass:** Rebuild with `X1S_RECOVERY_TOUCH=actions` and the same verified orientation. Pack from the **same Test 363 BOOT**, choose a new candidate filename, verify it and repeat the readback. Touch **Boot Logs (USB)** and verify `activate Boot Logs (USB)` and read-only retrieval. Touch **Back** and repeat with Power fallback. Test taps on blanks, cross-row drags and holding a row: none should select on press or fire twice.
5. **Boot iOS and both TWRP routes:** Touch **Boot iOS** and verify existing iOS data, Home Screen/Settings, **375×812 pt at 2×, 750×1624 render pixels**, and unchanged display timing. The boot log, when persisted, should contain `Boot iOS input=touch` followed by `== XNULOADER run (menu) ==`. On the next normal boot, touch **Restart into TWRP**; expect the existing TWRP UI, not just the loader's restart message. Repeat the menu action with volume/power. Then enter TWRP from power-off with the same physical button/cable route as before the test, bypassing Jesvi. Test the same iOS and TWRP actions by button even if the probe shows no touchscreen. Restore the known-good BOOT if any established route regresses.

## Off-phone validation

Arm64 EFI cross-builds used a public donor with synthetic generated inputs. The host tests covered four framebuffer sizes, all eight orientations, edge hit testing and tap/release rejection. Six packer tests used a synthetic BOOT and the compiled EFI. These are not flashable artifacts and do not verify that Test 363 has firmware touch support or that the physical panel's coordinates align.
