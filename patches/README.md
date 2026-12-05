# The S20's changes to HakiOS, by area

Each folder is one area of the port, as a patch against HakiOS at the commit in [UPSTREAM_BASE](UPSTREAM_BASE)
(HakiOS 2.3.4). Apply them in order (01 to 11); together they are every S20 change outside `devices/x1s/`.

```sh
for p in ../HakiOS-Galaxy-S20/patches/*/*.patch; do git apply "$p"; done
```

A file belongs to one area only. Where a file holds changes for several areas, it is in its main area and the other
parts are named below.

| Folder | What it does | Files |
|---|---|---|
| [01-kernel-core](01-kernel-core) | XNU on the Exynos 990: GICv2 under H-Arx, PSCI by HVC, cores by their real MPIDR and through a page below 4 GB (`psci_smp.c`, `gic_v3_irq.c`); the loader mailbox for remote touches (`loader_return.c`, `kern.hakios.remote` in `hakios.platform.c`); boot-arg and symbol lists | 11 |
| [02-loader](02-loader) | xnuloader on the S20: platform entry, PSCI by HVC, the kernel's core started through a pad below 4 GB, heartbeat read past the cache, `rd_part=` (iOS image read from a partition), the userdata write window, `oem touch` | 2 |
| [03-gpu-mali-mesa](03-gpu-mali-mesa) | the Mali-G77: kernel driver through a private TTBR0 window (H-Arx drops stores made through the kernel's mappings), job queue, the GPU clock governor and touch boost (`hakios.mali.c`); Panfrost for Darwin and the G77 (`tools/mesa`); sync files for Panfrost's fences (`hakios-drm`); the GL window-server glue (`eagl.c`) | 10 |
| [04-display](04-display) | the framebuffer driver: GPU-scaled frames, the copy onto the panel, the timer vsync (`MiniIOMobileFramebuffer.cpp`), IOSurface | 3 |
| [05-input-touch-remote](05-input-touch-remote) | the touch screen (sec_ts Y79A on HSI2C15, `hakios.sec_ts.c`), the shared touch path with the GPU/CPU boost hooks (`hakios.input.c`), remote touches (`rwremote.c`) | 6 |
| [06-cpu-power-heat](06-cpu-power-heat) | the heat guard over the APM, CPU clock requests and the touch-boost CPU governor (`hakios.exynos_thermal.c`) | 2 |
| [07-storage-ufs](07-storage-ufs) | the kernel's storage service on userdata's 110 GB window (`hakios.ufs.c`), the data volume maker for TWRP, APFS tools | 4 |
| [08-userland-image-sileo](08-userland-image-sileo) | building the iOS images on Windows, `init` (data volume, Sileo kept), Sileo for Windows (`mk-jb-win.py`), launchd job lists | 10 |
| [09-build-ci-tools](09-build-ci-tools) | GitHub Actions for the kernel, Mesa and U-Boot, `xl` (the phone tool) for the S20 | 7 |

The S20's U-Boot (menu, UFS driver, device tree) is not a patch to HakiOS: it is in `devices/x1s/u-boot/`.

## Mesa retention trial (10)

Adds the MIT-licensed z3sios buffer-cache patch to tools/mesa. Read in the source: 30-second retention with a 64 MiB budget. Not built or measured on this phone yet; keep only after a three-run comparison. See ../CREDITS.md.

## OpenGL shader warm-up trial (11)

With glwarm_lookup=1, link the app transition colour lookup shader while the graphics context starts.
The default still links on first use. The timing log lets a RAM test check whether the change reduces
first-open stutter. Source-only trial.

## Metal plug-in switch (12)

`metal=1` keeps the Adreno plug-in; `metal=2` names the RedwoodMetal plug-in for the E1 trial on the
Mali-G77. The plug-in and its AIR library are built by `.github/workflows/x1s-mesa.yml`; this patch
only lets the kernel select them. Opt-in, unmeasured on the phone.

## Window server keeps OpenGL ES (13)

With `metal=2` a device exists and CoreAnimation takes the Metal road, where it asserts on
QuartzCore.framework/default.metallib (absent from this image) and the window server crash-loops.
`hide_metal=1` removes the device from backboardd alone, so the home screen keeps OpenGL ES and
Metal stays available to other processes. Adapted from E1 (MIT, credited in CREDITS.md). Opt-in.

## MPS no-abort (14)

With , Metal Performance Shaders asserts in SpringBoard when its kernels cannot run on
this GPU.  makes those kernels return nil instead of aborting. Adapted from E1
(MIT, credited in CREDITS.md); opt-in.

## Valhall 8-bit swizzles (15)

Mesa 25.0.7's Valhall packer (`va_pack_widen`) aborted on 8-bit swizzles the Mali-G77 has in hardware
(b0011, b2233, b1032, b3210, b2301), which CoreAnimation's iOS 27 shaders reach ("Invalid 8-bit widen";
the window server died after about three minutes of compiling). Adds them as Mesa main packs them.

## Valhall point size from the Metal front end (16)

A vertex shader whose outputs arrive already lowered to intrinsics (the AIR front end) has no mediump mark on
its point size store, so Mesa 25.0.7 kept it 32-bit and then dereferenced NULL looking for the 16-bit psiz write
of the no-psiz variant (`bi_compile_variant`, the window server's SIGSEGV at 0x38). The store is marked mediump
before `nir_lower_mediump_io`, and a missing write no longer crashes.

## Faster register allocation for big shaders (17)

CoreAnimation's iOS 27 ubershader (~24k instructions, ~5000 blocks) took about three minutes per pipeline in
Mesa 25.0.7's RA: every spill round redoes liveness and interference for one spilled node. After four rounds,
several nodes are spilled per round (up to 32); the interference loop skips dead nodes eight at a time; liveness
compares with memcmp. Prints `x1s bi_ra: N spill rounds, M nodes spilled` to stderr when it spills.

## Valhall demote (18)

Metal's `discard_fragment()` reaches the Bifrost back end as `demote`/`demote_if` from the AIR front end. Mesa
25.0.7 printed "Unhandled intrinsic demote" and emitted nothing (the pixel was drawn anyway). Packed as Mesa main
does: a DISCARD.

## Smaller tiler heap (19)

Panfrost makes a 128 MB growable tiler heap per process. The kernel's GPU service has no growable buffers, so it
is 128 MB of wired kernel memory in every process that opens the GPU, and the kernel refused it ("no memory for a
buffer of 134217728 bytes"). 16 MB by default; `PAN_TILER_HEAP_MB` (4 to 128) overrides it.
