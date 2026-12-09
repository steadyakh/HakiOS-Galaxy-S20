# x1s audio: establish the path before enabling hardware

Target: SM-G981B (Exynos 990), with the current bootable Jesvi init-only scaling baseline unchanged. This handoff is **not a speaker driver**. It verifies the board route and separates Apple's PCM routing from the unimplemented Exynos output backend. No firmware, kernel register access, bootloader change, clock change, or amplifier writes are added.

## What the board source confirms

The [x1s overlay](https://github.com/LineageOS/android_kernel_samsung_universal9830/blob/1a781d0331ae4bf4dea6d99be05af1df8c333310/arch/arm64/boot/dts/samsung/exynos990-x1s_common.dtsi) includes the [Hubble sound graph](https://github.com/LineageOS/android_kernel_samsung_universal9830/blob/1a781d0331ae4bf4dea6d99be05af1df8c333310/arch/arm64/boot/dts/samsung/exynos9830-hubble_sound.dtsi). The path is Exynos ABOX UAIF2 using DSP_A/TDM, to two Cirrus CS35L41s on [HSI2C31](https://github.com/LineageOS/android_kernel_samsung_universal9830/blob/1a781d0331ae4bf4dea6d99be05af1df8c333310/arch/arm64/boot/dts/exynos/exynos9830-usi.dtsi). Address 0x40 is the bottom speaker and 0x41 the receiver. The phone's merged Android tree is the authority for its exact revision, not the sibling port or the minimal mainline tree.

Locally export Android's already merged tree if the current Android/recovery shell allows read access; do not change the Android image or permissions to get it. If recovery exposes a minimal tree, use Android's merged tree instead. Keep this export out of the repository; the tool prints only the matched audio route and a controller path.

```sh
adb pull /sys/firmware/devicetree/base ./x1s-stock-dt
python3 tools/x1s-audio-tree.py ./x1s-stock-dt
```

Use the directory containing the binary `model` or `compatible` property if ADB adds a directory level. A successful report starts with `x1s audio: DT topology confirmed`. Nonzero exit means the topology wasn't confirmed: a mismatch, incomplete tree, wrong board, or unavailable read. An individual kernel DTB or unapplied DTBO is not a valid substitute. The reported DAI order is not a measurement of amplifier slots or proof DSP_A is running.

## PCM-only smoke test

The pinned upstream [standard kernel audio code](https://github.com/oosexgang/hakios-xnu-kernel/blob/63fc2b4633bac3af8e57dadab9f5a8d4cb940438/drivers/audio/hakios.audio.c) exposes `/dev/hakios-audio` without the Qualcomm speaker backend. Its HAL plug-in sends stereo 48 kHz PCM to that device. The x1s defconfig deliberately leaves Qualcomm ADSP, speaker, sound, and mic drivers off. Keep those off, as well as any experimental Exynos backend. Do not enable the S20+ or Scion hardware drivers on this build.

Check what the actual Jesvi build stages: on this pinned upstream the test command is `/redwood/bin/sound_test` and the HAL plug-in is `HakiosAudio.driver`; the older sibling port calls its endpoint `/dev/redwood-audio`. If the local tool, plug-in, or matching endpoint is missing, check the local source/build path first instead of changing kernel drivers. Verify that the audio daemon and audio demo launcher are working in the test image.

Use `experiments/x1s-audio/rc.jobs.x1s-pcm` as the optional test jobs file with the upstream `RC_JOBS` packaging input, or run its two commands after boot in a non-performance session. Do not replace your normal jobs permanently or mix this with the graphics A/B. First, a one-second low-level raw PCM test bypasses HAL. Second, after SpringBoard, a low-level AudioQueue tone takes the real HAL route. Keep the known-good loader, init-only scale patch, kernel display settings, and partitions unchanged. No new kernel/audio flags are required. This test is expected to be physically silent.

- Direct write: `sound_test: 48000 frames written straight to the device` plus a corresponding `hakios-audio: ... s written, ... of it sound` proves the kernel input. It does not prove HAL routing or playback.
- HAL: require a speaker output route and an additional nonzero kernel sound report after the AudioQueue tone. A successful `AudioQueueStart` or handed-over frame count alone does not prove the HAL delivered PCM to the kernel.
- If direct works but HAL produces no kernel write, investigate the built plug-in and the selected iOS route before work on ABOX. If both reach the kernel, keep that input working and design the hardware sink separately.

## Hardware work still needed

The [S20+ XNU port](https://github.com/stormtroopxyz/y2sios#readme) configures the same family of interfaces, but its direct path reports that RDMA3 consumes **zero frames**. The [S20 Ultra Linux report](https://github.com/Bentlybro/z3s-mainline-linux/blob/main/docs/AUDIO_DSP.md) advances its front end, yet the DSP-managed back end is silent. Neither is a working x1s speaker path. The [Scion S9 port](https://github.com/Scion-Project/scion-starlte/blob/main/AUDIO.md) helps with architecture and the PCM-to-sink boundary, not register or amp settings: it uses Exynos 9810, a different UAIF route, and MAX98512 amplifiers.

Next driver milestone after the two checks: a muted, reviewed x1s-specific PCM sink that demonstrates real DMA progress and a verified ABOX-to-UAIF2 stream on the exact board. Establish the documented DMA and back-end setup and enforce amp protection and shutdown before audible output. Do not accept a wall-clock estimate as DMA progress or enable physical amplifiers to work around a stalled stream. Keep stock firmware/calibration local. Microphones, Bluetooth and USB audio are out of scope.
