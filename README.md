# HakiOS: iOS 27.2 on the Galaxy S20

An experimental iOS port for the **Samsung Galaxy S20 5G (SM-G981B, Exynos 990, x1s)**. The current local iOS 27.2 test build reaches the Home Screen and opens Settings. Swipe stutter, slow app transitions and uneven scrolling are the main problems. **Steady 60 FPS is the goal, not the current result.**

This public repo contains source patches, test tools and notes. It does **not** contain a complete iOS 27.2 system image or a ready-to-flash release. Not affiliated with Apple or Samsung.

## Start here

- [iOS 27 source and patches](https://github.com/steadyakh/HakiOS-Galaxy-S20/tree/codex/dot-ios27-smoothness/metal-e1)
- [Test findings and build context](https://github.com/steadyakh/HakiOS-Galaxy-S20/blob/codex/dot-ios27-smoothness/metal-e1/S20-SMOOTHNESS-HANDOFF.md)
- [On-device test runbook](https://github.com/steadyakh/HakiOS-Galaxy-S20/blob/codex/dot-s20-test-runbook/metal-e1/SMOOTHNESS-CODEX-RUNBOOK.md)
- [All open pull requests](https://github.com/steadyakh/HakiOS-Galaxy-S20/pulls?q=is%3Apr+is%3Aopen)

## Where help is wanted

| Area | Status and code to review |
| --- | --- |
| **First-draw shader stall** | Test 354 measured **20.28 s** on a compiled shader cache miss and **283 ms** on a same-boot hit for the same key. Help verify [persistent caching across reboot](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/3/files) and review the earlier prewarm experiment [#1](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/1/files). |
| **Uneven frames and Settings scrolling** | Test 359 presented only four frames in a 12.6 s scripted window. Help identify whether frames stop being produced, submitted or presented using [frame tracing](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/4/files), [build checks](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/7/files), and the [frame-log scorer](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/8/files). |
| **Display layout** | The init-only fix restored normal layout on the test phone: **375×812 points at 2×**, with **750×1624 render pixels**. Use the [init-only patch](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/2/files), not the combined loader/init experiment. |
| **Wi-Fi** | [BCM4375 link probe](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/5/files) and [local firmware staging](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/12/files) are available for review. Wi-Fi connectivity is not verified on this build. |
| **Audio** | [Topology checks](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/6/files), [silent transport probe](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/9/files) and [guarded speaker playback](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/13/files) are available. Speaker and mic support are not confirmed on this build. |
| **Recovery-style menu** | [Menu source](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/14/files) and [BOOT packaging checks](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/11/files). The U-Boot stage builds, but the menu still needs a phone test with a compatible BOOT image. TWRP is not replaced. |
| **Warm-boot clock** | [Init-only clock restoration](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/10/files) is a separate experiment; its effect on stutter is not measured on the phone. |

**Best first contribution:** review one draft PR, reproduce one problem, or send a focused patch. In a PR comment, include the device model, commit/build ID, cold or warm boot, exact gesture or app action, and a short redacted trace. For performance changes, compare presented FPS, p95 frame time, pauses and late swaps against the same baseline. Keep patches separate so each can be tested on its own.

Keep thermal protections and the known-good rollback image. Do not post firmware, IPSW contents, device backups or unredacted logs.

<details>
<summary>Older iOS 16.5 port: original documentation and build instructions</summary>

# HakiOS on the Samsung Galaxy S20 (SM-G981B, Exynos 990)

iOS 16.5's userland running on a **Samsung Galaxy S20 5G (SM-G981B, "x1s", Exynos 990, Mali-G77)**, on top of
[HakiOS](https://github.com/oosexgang/hakios-xnu-kernel) (an open-source XNU port to ARM64 phones). This repository is
**only the S20 port**: the device folder, the S20's changes to HakiOS as one patch, and the notes of every test.

It boots to the home screen with touch, the GPU drawing, and Sileo. **What it needs most now is help with smoothness**
(see *Where help is wanted*).

> Not affiliated with Apple or Samsung. No Apple or Samsung files are in this repository: you build the images
> yourself from an IPSW and from your own phone's backup.

## Status

| Part | State |
|---|---|
| Boot | S-BOOT starts HakiOS's U-Boot as the boot image's kernel; a graphical menu (volume keys, power) |
| Kernel | XNU boots (GICv2 mode under Samsung's H-Arx hypervisor, 26 MHz timer, PSCI by HVC) |
| CPU cores | 8 start (A55 x4, A76 x2, Mongoose M5 x2); cores sent through a page below 4 GB (the firmware keeps only 32 bits of CPU_ON's address) |
| Heat | kernel heat guard over the APM (power off at a set temperature) |
| Display | the framebuffer S-BOOT leaves (1440x3200, 60 Hz); frames scaled on the GPU, then copied |
| GPU | Mali-G77 via Mesa **Panfrost** (G77 added); register access through a private TTBR0 window (H-Arx drops stores made through the kernel's own mappings) |
| GPU clock | governor 260 -> 800 MHz on load and on touch (APM DVFS domain 10) |
| CPU clock | A76/A55 boosted on touch through the APM; **Mongoose clock not done** (Samsung's HIU) |
| Touch | sec_ts (Y79A) on HSI2C15, panel power through the display PMIC |
| Storage | U-Boot reads the UFS (S-BOOT leaves it running but asleep: START STOP UNIT, then the FMP/SMU secure calls) |
| Boot from storage | iOS's system image in SUPER, read into RAM in ~4 s; no PC needed |
| Writable /var | 110 GB HFS+ volume in userdata, kept between boots (works from the PC; from the menu: being fixed) |
| Sileo | in the image, installs kept on the writable volume |
| Remote control | `fastboot oem touch <steps>` while iOS runs (tap/swipe/home), for testing without hands on the phone |
| Wi-Fi, cellular, sound, camera | not done |

## Where help is wanted

1. **Smoothness while swiping** (the main problem). Measured per frame: during a swipe frames arrive 7-48 ms apart
   (about 50 fps, uneven) instead of a steady 16.7 ms. The GPU part of a frame is ~1.5 ms; the rest is the CPU side
   (Mesa, IOKit calls, CoreAnimation). Ideas not yet done:
   - a real vblank from Samsung's DECON (dpu30) driving CoreAnimation instead of a timer (reading DECON from the
     kernel froze the phone once; the GPU's TTBR0-window method may be the way);
   - the panel's 120 Hz mode (DSI commands + DECON timing);
   - the Mongoose cores' clock through Samsung's HIU (they sit at ~1 GHz; with them on, frames get slower);
   - zero-copy scan-out of the window server's surface (Scion's `fb_zc` on the Exynos 9810 is a model).
2. **The writable boot from the menu** (works when started from a PC; from the menu iOS stops drawing after a while).
3. Wi-Fi (BCM4375), sound, cellular.

Details, numbers and every test run are in [docs/PLAN.md](docs/PLAN.md).

## Layout

| Path | What |
|---|---|
| `devices/x1s/` | the S20: boot image packer, image build script, U-Boot (patch, device tree, menu, UFS driver), configs |
| `patches/` | every S20 change to HakiOS outside `devices/x1s`, split by area: kernel core, loader, GPU, display, touch, CPU/heat, storage, userland, build ([index](patches/README.md)) |
| `patches/UPSTREAM_BASE` | the HakiOS commit the patch applies to |
| `docs/PLAN.md` | the full log: phone facts, safety rules, every test and its result |

## Building

```sh
git clone https://github.com/oosexgang/hakios-xnu-kernel hakios && cd hakios
git checkout $(cat ../HakiOS-Galaxy-S20/patches/UPSTREAM_BASE)
for p in ../HakiOS-Galaxy-S20/patches/*/*.patch; do git apply "$p"; done
cp -r ../HakiOS-Galaxy-S20/devices/x1s devices/
```

Then follow `docs/PLAN.md` (kernel and Mesa build on Linux/CI, images on Windows or Linux from your own IPSW,
`devices/x1s/mkbootimg.py` with your own phone's stock `boot.img`).

## Safety rules (please keep them)

- Only the **boot** partition is written for tests (from TWRP). Never bootloader, param, up_param, efs, sec_efs or vbmeta.
- Keep backups of your phone's partitions (efs/sec_efs hold the IMEI) **out of git**.
- The heat guard stays on; short runs.
- No firmware, IPSW contents, device trees from your phone or other vendor files in commits.

## Credits

[HakiOS](https://github.com/oosexgang/hakios-xnu-kernel) (the XNU port this builds on), the
[Scion Project](https://github.com/Scion-Project) (HakiOS on the Galaxy S9, Exynos reference), U-Boot, Mesa/Panfrost,
Linux's and Samsung's open-source Exynos 990 kernel sources (read for register facts),
[ios-sweet](https://github.com/dipa-studio/ios-sweet), [UniXNU](https://github.com/UniXNU/UniXNU),
[iOSPlus10](https://github.com/akshaynexus/iOSPlus10) for how such a port can be shared.

## License

Files here keep the licenses of the HakiOS files they come from or change (see HakiOS's `LICENSE`, `LICENSE.APSL`,
`THIRD_PARTY_LICENSES.md`); U-Boot parts are GPL-2.0+. See [LEGAL.md](LEGAL.md).

## Public Mesa build

The **x1s mesa** workflow checks out the exact HakiOS commit in `patches/UPSTREAM_BASE`,
applies `patches/*/*.patch` in lexical order, and builds Mesa 25.0.7 with `softpipe,panfrost`
and our GL userland. A matching push to main starts one build; manual dispatch is also available.
The iPhoneOS SDK is downloaded only on the disposable runner, never committed or uploaded.

The `x1s-userland-gl` artifact contains only explicitly listed ARM64 programs/libraries built
from source, licence notices, source provenance and checksums. No SDK, Apple/Samsung system files,
firmware, device trees, boot images or APFS images are uploaded. Image assembly stays on the owner's PC.
The retention patch is an experiment: **read in the source; not built or measured on the phone yet**.

</details>
