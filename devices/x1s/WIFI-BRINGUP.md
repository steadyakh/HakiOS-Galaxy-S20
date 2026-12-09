# SM-G981B Wi-Fi bring-up

Status: **offline preflight only**. This branch does not enable Wi-Fi or make a new BOOT image. Leave the working init-only scale, loader, thermal guards and graphics settings alone.

## Why this is a distinct Exynos driver

The x1s defconfig disables Wi-Fi. The common [pinned Wi-Fi config](https://github.com/oosexgang/hakios-xnu-kernel/blob/63fc2b4633bac3af8e57dadab9f5a8d4cb940438/drivers/wifi/conf) selects Qualcomm WCN6750/ath11k and requires QMI. Enabling that config does not attach the Broadcom BCM4375 on PCIe. A direct transplant from [G986N-iOS](https://github.com/leh0726/G986N-iOS) is also the wrong host controller (Snapdragon), even where the station/Apple80211 integration is useful.

The closest proven reference is the [Exynos 990 y2s iOS 16.5 port](https://github.com/stormtroopxyz/y2sios#wi-fi). It reports PCIe endpoint `14e4:4475`, BCM4375 B1 firmware boot, scan, WPA2, DHCP and data. It separates the [Samsung host-v0 controller](https://github.com/stormtroopxyz/y2sios/blob/main/kernel/xnu/files/bsd/dev/redwood_exynos_pcie.c) from the [Broadcom firmware/ring interface](https://github.com/stormtroopxyz/y2sios/blob/main/kernel/xnu/files/bsd/dev/redwood_bcm4375.c). The [z3s Exynos 990 Linux port](https://github.com/Bentlybro/z3s-mainline-linux/blob/main/kernel/drivers/wifi-brcmfmac/README.md) independently confirms PCIe rather than SDIO, and why the interrupt path, DMA permissions and firmware host capability negotiation need validation. Neither demonstrates compatibility with Jesvi's iOS 27 userland or guarantees these pins and boot-time ownership on every x1s revision.

The public [x1s-labelled TWRP prebuilt directory](https://github.com/ExtremeXT/android_device_samsung_x1s_TWRP/tree/android-12.1/prebuilt) confirms the host-v0 register layout and the four expected pin groups in its base DTB, but its overlay model strings say X1SLTE (SM-G980F), not SM-G981B. The base DTB has PCIe0 disabled and is not sufficient evidence for a running handset.

## Local preflight

1. From the known-good Android/TWRP side, obtain a read-only copy of the **exact SM-G981B merged DTB**. Where the running kernel exposes it and the local shell already has read access, the host can use `adb exec-out cat /sys/firmware/fdt > x1s-live.dtb`. If it's absent or unreadable, use the exact stock firmware's base DT and matching board-revision overlay, applied on the host, or use an existing local merged copy. Do not substitute a donor Phone's DT, a raw Android DTBO table, or a port-generated minimal DT. Leave the raw copy local.
2. In this repository run:

   ```sh
   python3 devices/x1s/wifi-preflight.py /path/to/x1s-live.dtb
   ```

   This prints only named comparisons (board family, controller windows, pins/overlay references, aperture and interrupt); it does not dump input contents. Exit 0 means those static assumptions matched, 1 means at least one mismatch, and 2 means an invalid or unreadable input. A mismatch means review the **exact** local pin/host mapping before any probe, not edit the input to make the check pass.
3. If the local board's module is identified independently, optionally check the planned staging directory. For example **only if SEMCO is confirmed**:

   ```sh
   python3 devices/x1s/wifi-preflight.py /path/to/x1s-live.dtb \
     --fw-dir /path/to/local/redwood/fw --nvram semco
   ```

   This checks that the STA firmware, CLM and the selected module's NVRAM exist and are nonempty under the names consumed by the y2s-style loader. It does not validate firmware versions, regulatory compatibility, module identity or content. Keep firmware, board calibration, MAC data and raw DTs local. No credentials are needed.

## Driver milestone after preflight

The first source port should be an **opt-in, default-off PCIe link/endpoint-ID check only**, adapted to the exact Jesvi x1s kernel IO mapping and initialization, with guarded clock/power access and bounded link timing. No DMA setup or firmware upload at that stage. Use the known-good BOOT for rollback, preserve thermal guards, and stop at link/ID reporting; PHY or controller reads in an unpowered state can hang the bus even if nominally read-only. Endpoint ID `14e4:4475` is the y2s reference expectation, not proof for this phone. Do not use the y2s boot arguments or flash layout unchanged.

For that port, the useful local inputs are the **preflight output** and the Jesvi kernel revision or snippets showing the x1s device-driver build selection, platform early-init hook, guarded MMIO mapping conventions and GIC interrupt registration. The next independent milestone then needs the local loader's RAM/reserved-range handoff and kernel DMA mapping contract; don't assume y2s's below-4-GiB pool is free on x1s. After link and DMA validation, adapt firmware/rings, then confirm scanning, WPA2 association, address/DNS acquisition and sustained traffic on an owned network. Confirm iOS 27's actual `wifid` job and Apple80211 surface before claiming Settings Wi-Fi works.

Host verification: CLI tests with a synthetic matched merged tree based on the public register/pin layout, disabled/unmerged controller, wrong board, missing pin reference, missing staged firmware and truncated DT. No exact SM-G981B live merged DT, kernel build or phone run was used.
