# BCM4375 Wi-Fi image integration, SM-G981B only

This patch implements **local image packaging** for Wi-Fi; it is not a kernel driver or an image to flash. It keeps the bootable Jesvi iOS 27 loader, working init, graphics and thermal behavior unchanged. It does not change cellular, Bluetooth, audio, storage layout or any kernel boot flag.

## What is known

- The [Jesvi LTE source](https://github.com/steadyakh/Jesvi-iOS-G981B/tree/186af626a3e1a64a5461843f5ee1252517eff39b) does BCM4375 Wi-Fi on the SM-G980F with iOS 16.5. Its [G981B port notes](https://github.com/steadyakh/Jesvi-iOS-G981B/blob/186af626a3e1a64a5461843f5ee1252517eff39b/docs/devices/x1s/PORT-G981B.md) separately record a historical home-screen boot, not functioning Wi-Fi on x1s. The connected HakiOS S20 branch is a source handoff; `unixnu-x1s` targets a different nonbooting kernel.
- The donor kernel reads `bcm4375-sta.bin`, `bcm4375-clm.blob`, and the chosen module's calibration from `fw/` in the small Redwood volume. It links station code through `redwood_apple80211.c` and `RedwoodWLAN.cpp`; the OS's own `wifid` then supplies the Settings side. Copying firmware, checking the job, or building the donor code does not bring up the PCIe endpoint or demonstrate the userspace ABI.

## Build staging

Have the precise local firmware from this **SM-G981B** and the independently identified module, not files from another device or a guessed module. Normalize the local filenames to `bcm4375-sta.bin`, `bcm4375-clm.blob` and either `bcm4375-nvram-semco.txt` or `bcm4375-nvram-murata.txt`. The source tree, logs and build artifact do not need a network credentials file.

From a clean working copy of the **bootable local iOS 27 packaging tree**:

```sh
PATCH=/path/to/HakiOS-Galaxy-S20/metal-e1/jesvi/x1s-bcm4375-payload.patch
git apply --check "$PATCH"
git apply "$PATCH"
```

Run the usual **private image packaging** command with these settings, in addition to the established baseline options. Here `semco` is an example, not a claim about the test handset:

```sh
export DEVICE=x1s WIFID=1 X1S_BCM4375_FW_STAGE=1
export X1S_BCM4375_MODULE=semco
export X1S_BCM4375_FW_DIR=/path/to/private/owner-supplied-wifi-input
# Continue with the normal local packaging command. Do not use SHARE mode.
```

The helper runs before the APFS image is sealed. It takes the generated `com.apple.wifid` job and validates that its executable exists as a Mach-O in that same extracted local iOS root; it does not copy/patch Apple's executable. It stages exactly the three required Wi-Fi files under `/redwood/fw`, refuses existing mismatches or a stale `fw/network`, and leaves other package inputs alone. The alternate module and legacy Qualcomm tree are not used in this profile. The log should report `X1S WIFI PACKAGE: SM-G981B …; three BCM4375 files and stock wifid verified`. This is **host staging evidence only**. If the iOS 27 packer no longer uses this `userland/build.sh` shape or locates wifid in a separately staged cryptex, keep the build blocked and adapt the paths from the exact local job/root; do not substitute a 16.5 system file.

## What still blocks a working phone build

Do **not** flash this packaging change as a complete Wi-Fi solution. A buildable integration needs the exact currently bootable Jesvi iOS 27 kernel checkout/commit (or narrow source export), its board path and these local inputs:

1. `xnu/files/bsd/dev/redwood_exynos_pcie.c` (or current x1s equivalent), the `redwood_exynos_pcie_init` caller, and the kernel source manifest (`xnu/redwood.patch` in the donor). Compile exact files and retain the known-good startup path. PR #5 can test the link/endpoint independently.
2. `xnuloader/loader.c`'s x1s reserved-memory handoff and the **supported** DMA allocation/mapping provider exported by the running kernel or platform firmware for PCIe0. Exact ownership, addressability and DMA isolation must be verified before rings can run. A 16.5 donor grant/window is not evidence of availability on this build; don't copy it or weaken isolation.
3. The local versions of `xnu/files/bsd/dev/redwood_bcm4375.c`, `redwood_sta.c`, `redwood_apple80211.c`, `xnu/files/iokit/Kernel/RedwoodWLAN.cpp`, and the generated `com.apple.wifid.plist` / associated public ABI source used by this build. Needed to verify that this iOS 27 job can scan and join through the kernel's interface, rather than only start.

Once those are integrated, acceptance on an owned WPA2 network is: cold boot and existing thermal checks pass; endpoint and firmware load; Settings scan sees the AP; association, DHCP/DNS, traffic and reconnect succeed. Preserve BOOT-only rollback and test with no other experiments.

Verification here: donor shell syntax, exact-source diff reconstruction and packaging CLI fixtures with an in-memory filesystem (matching inputs, idempotence, wrong module, stale credentials, disabled job, refusal to overwrite). No local Apple image rebuilt, kernel linked, or phone flashed.
