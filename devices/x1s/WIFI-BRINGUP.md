# SM-G981B Wi-Fi bring-up

Status: **offline preflight plus an opt-in PCIe link-only patch**. It does not enable Wi-Fi networking or make a new BOOT image. Leave the working init-only scale, loader, thermal guards and graphics settings alone.

## Why this is a distinct Exynos driver

The x1s defconfig disables Wi-Fi. The common [pinned Wi-Fi config](https://github.com/oosexgang/hakios-xnu-kernel/blob/63fc2b4633bac3af8e57dadab9f5a8d4cb940438/drivers/wifi/conf) selects Qualcomm WCN6750/ath11k and requires QMI. Enabling that config does not attach the Broadcom BCM4375 on PCIe. A direct transplant from [G986N-iOS](https://github.com/leh0726/G986N-iOS) is also the wrong host controller (Snapdragon), even where the station/Apple80211 integration is useful.

The closest proven handset is the [Jesvi SM-G980F LTE port](https://github.com/steadyakh/Jesvi-iOS-G981B/tree/186af626a3e1a64a5461843f5ee1252517eff39b), which reports both Wi-Fi bands on iOS 16.5. The closest documented implementation is the [Exynos 990 y2s iOS 16.5 port](https://github.com/stormtroopxyz/y2sios#wi-fi). It reports PCIe endpoint `14e4:4475`, BCM4375 B1 firmware boot, scan, WPA2, DHCP and data. It separates the [Samsung host-v0 controller](https://github.com/stormtroopxyz/y2sios/blob/main/kernel/xnu/files/bsd/dev/redwood_exynos_pcie.c) from the [Broadcom firmware/ring interface](https://github.com/stormtroopxyz/y2sios/blob/main/kernel/xnu/files/bsd/dev/redwood_bcm4375.c). The [z3s Exynos 990 Linux port](https://github.com/Bentlybro/z3s-mainline-linux/blob/main/kernel/drivers/wifi-brcmfmac/README.md) independently confirms PCIe rather than SDIO, and why the interrupt path, DMA permissions and firmware host capability negotiation need validation. Neither demonstrates compatibility with Jesvi's iOS 27 userland or guarantees these pins and boot-time ownership on every x1s revision.

The public [x1s-labelled TWRP prebuilt directory](https://github.com/ExtremeXT/android_device_samsung_x1s_TWRP/tree/android-12.1/prebuilt) confirms the host-v0 register layout and the four expected pin groups in its base DTB, but its overlay model strings say X1SLTE (SM-G980F), not SM-G981B. The base DTB has PCIe0 disabled and is not sufficient evidence for a running handset.

## Local preflight

1. From the known-good Android/TWRP side, obtain a read-only copy of the **exact SM-G981B merged DTB**. Where the running kernel exposes it and the local shell already has read access, the host can use `adb exec-out cat /sys/firmware/fdt > x1s-live.dtb`. If it's absent or unreadable, use the exact stock firmware's base DT and matching board-revision overlay, applied on the host, or use an existing local merged copy. Do not substitute a donor phone's DT, a raw Android DTBO table, or a port-generated minimal DT. Leave the raw copy local.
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

## Apply the link-only candidate

This patch is based on the [Jesvi donor's PCIe0 source](https://github.com/steadyakh/Jesvi-iOS-G981B/blob/186af626a3e1a64a5461843f5ee1252517eff39b/xnu/files/bsd/dev/redwood_exynos_pcie.c), not the nonbooting UniXNU experiment. Its kernel derivative retains the donor's Apple Public Source License 2.0. The patch is in `metal-e1/jesvi/x1s-bcm4375-link-only.patch` and sits outside the auto-applied patch stack.

1. Make a fresh local worktree of the **bootable iOS 27 Jesvi build**, not the public LTE image. Before replacing anything, confirm it actually builds `bsd/dev/redwood_exynos_pcie.c` in the kernel, invokes `redwood_exynos_pcie_init` after the kernel can start workers, and provides the same `ml_io_map`, `redwood_gpio_*`, boot-arg parser and loader log ABI. The patch doesn't add a second driver registration or alter the loader. If those hooks are absent or the exact local diff does not apply, share the four local source excerpts (build registration, init call, IO mapping, GPIO helper) rather than copying the LTE kernel or forcing the patch.

   ```sh
   # From the local Jesvi kernel overlay repository root
   git apply --check /path/to/HakiOS-Galaxy-S20/metal-e1/jesvi/x1s-bcm4375-link-only.patch
   git apply /path/to/HakiOS-Galaxy-S20/metal-e1/jesvi/x1s-bcm4375-link-only.patch

   # The header is laptop-local: exclude it from Git and never copy a donor header.
   python3 /path/to/HakiOS-Galaxy-S20/devices/x1s/wifi-preflight.py /path/to/x1s-live.dtb \
     --emit-link-profile xnu/files/bsd/sys/redwood_x1s_wifi_profile.h
   ```

2. Rebuild **the local kernel only** and use the known-good BOOT packaging flow. Preserve the bootable loader, known-good init-only scaling, same storage, display, graphics and thermal safeguards. Do not use release ZIPs or flashing commands from the LTE project. First boot the rebuilt kernel **without** `x1s_wifi_link=1` as a control. It should start as before and print no `X1S WIFI LINK START`. If it doesn't boot, revert to the known-good BOOT and stop.
3. Only after the no-flag control boots, try `x1s_wifi_link=1` on the isolated BOOT test. This is intentional hardware bring-up. No forced register reads, protected memory changes, endpoint BAR sizing, DMA, firmware, interrupts, `wifid`, audio, modem, or partition layout changes. PCB/firmware state can still differ; a powered-down MMIO access can hang inside the bus independent of software timeouts. Keep verified rollback and do not combine with other experiments. The PCIe-specific clock gates may remain set until reboot; this is an experiment, not a daily-driver power policy.

   - No generated profile plus runtime flag ⇒ `x1s link blocked: no built-in SM-G981B Wi-Fi preflight profile`; no worker and no mapping.
   - Both gates ⇒ following an initial 20-second delay, `X1S WIFI LINK START: configuration-only, no DMA or firmware`. Clock/PHY checks stop before touching the PCIe block if required bits don't latch; the worker also refuses to proceed if WLAN_REG_ON is already driven high.
   - Success ⇒ `X1S WIFI LINK PASS: endpoint 14e4:4475; CFG0 closed, LTSSM off, WLAN_REG_ON low; no DMA or firmware`. This proves PCIe link and ID only; Settings Wi-Fi still won't work.
   - Failure ⇒ keep the serial log, stop on the first mapping, gate, link or endpoint mismatch and restore the known-good BOOT. Do not use the old LTE `wifi_pcie` / `wifi_pcie_force` arguments.

The later firmware/rings patch will need the local x1s loader's RAM/reserved-range handoff and the supported kernel DMA mapping contract. Do not assume the donor's below-4-GiB pool is free on x1s. Then validate firmware loading and scan, WPA2 association, address/DNS acquisition and sustained traffic on an owned network, and verify iOS 27's `wifid` job and Apple80211 surface before claiming Settings Wi-Fi works.

Host validation: matched, disabled/unmerged, wrong-board, missing-pin, missing-file and malformed CLI fixtures; donor diff exact hunk round-trip and `git apply --numstat`; patched C syntax checked with profile on and off against stubbed host interfaces. No exact G981B merged DT, iOS kernel build or phone test was available here.
