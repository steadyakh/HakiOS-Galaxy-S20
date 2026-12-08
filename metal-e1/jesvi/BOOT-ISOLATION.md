# Test 356 follow-up: isolate the loader and init

Test 356 changed both the loader and process-1 init. Its BOOT write verified, but there was no iOS startup log or USB serial enumeration. That does not identify which stage failed. The two patches here are exact file-level splits of `fbscale2-layout.patch`, not new fixes.

## Restore the control

Use the last image that actually booted, not Test 356. Boot it once with the same cable/port and capture path and confirm normal startup. Save a copy and record its SHA-256 and, if available, the hashes of the loader, U-Boot, kernel, root.apfs, and the effective command line from that image. If you no longer have the staged baseline components, recover them with the existing Jesvi image tools before making the test images; do not substitute newly compiled baseline artifacts without a control boot.

Keep the baseline donor `identity.h`, toolchains and flags, U-Boot, kernel, root/system storage routing, boot arguments, display timing, and battery/heat safeguards. In particular, retain the already-bootable `fbscale=2` command line if that was the baseline; do not add another token or change unrelated args during isolation. No shader changes. Only BOOT is to be written; do not rebuild or overwrite SUPER or format userdata.

## Loader-only image (L)

1. In a fresh copy of the **known-good Jesvi source**, run:
   ```sh
   p=/absolute/path/to/HakiOS-Galaxy-S20/metal-e1/jesvi/fbscale2-loader-only.patch
   git apply --check --ignore-space-change "$p"
   git apply --ignore-space-change "$p"
   ```
2. Build only `xnuloader/loader.efi` using the last bootable loader recipe and original local identity. Repack the baseline BOOT with **only** the loader entry replaced. Use the original payload (including the original root.apfs/init, kernel, and command line) byte-for-byte. If that loader is staged inside HKUB, replace that entry, not the rest of its payload.
3. Confirm the unchanged payload/components match the control and boot. Expected proof of the loader patch, where the loader console is available: `x1s display-scale: DT display-scale=2 artwork-scale-factor=2`. Require the normal startup path to iOS, not just that line. An old MobileGestalt cache may still make this isolated image report 3×.

## Init-only image (I)

1. Use another clean copy of the **same known-good source**, not the loader-only working tree:
   ```sh
   p=/absolute/path/to/HakiOS-Galaxy-S20/metal-e1/jesvi/fbscale2-init-only.patch
   git apply --check --ignore-space-change "$p"
   git apply --ignore-space-change "$p"
   ```
2. Rebuild only `userland/obj/init` under the baseline Jesvi userland recipe with its original libmini/startup objects and flags. Replace `/sbin/init` in the baseline **Redwood** staging volume and repack only its small `root.apfs`. Preserve stage0, daemons, files, permissions and the volume layout; avoid regenerating unrelated content. If the packer takes a prebuilt-artifact directory, ensure it consumes the new init, not the saved baseline executable.
3. Repack a **separate** baseline BOOT using the **original loader.efi**, original kernel and command line, and only the updated root.apfs in the payload. Once process 1 runs, expect `MobileGestalt: cache adjusted to 2x before launchd`, `cache already 2x before launchd`, or `requested 2x, cache absent before launchd` according to the data state. The init-only patch cannot force cold regeneration to honor 2× while the old loader is still providing the old identity.

For the cleanest comparison, start each run from the same cache condition and note it in the log; use a disposable copy if available, not a userdata reset. Restore and verify the known-good BOOT between runs. Note the last loader/kernel/init line and USB enumeration. If a run goes black/no USB, stop and restore the control. If only one replacement fails, next try an **unpatched rebuild of that same component** using the identical toolchain and packing steps to distinguish code from build/packaging. If both single replacements boot, don't assume the combined result until you retest it from the same verified baseline.

## Layout acceptance (after startup is isolated)

A working boot is not a scaling pass. Require the live `mg_test: main-screen-scale = 2`, SpringBoard `SBHomeScreenWindow (375x812)` if the probe is enabled, and the same **750×1624 render framebuffer**. Check the Home Screen and open Settings explicitly. A fresh-cache run must show the cache absent before launchd yet produce those same live metrics. On repeat with the regenerated cache, `cache already 2x before launchd` is evidence of stable regeneration; `cache adjusted to 2x` only proves the warm repair.

Host validation: each split passed apply/check/reverse against the exact previously supplied Jesvi files. Each left the other input byte-identical, and each edited file matched the original combined patch's output. No BOOT image was built or flashed here.
