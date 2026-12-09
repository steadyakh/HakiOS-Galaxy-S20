# HakiOS: iOS 27.2 on the Galaxy S20

An experimental iOS port for the **Samsung Galaxy S20 5G (SM-G981B, Exynos 990, x1s)**. The current local iOS 27.2 test build reaches the Home Screen and opens Settings. Swipe stutter, slow app transitions and uneven scrolling are the main problems. **Steady 60 FPS is the goal, not the current result.**

This public repo contains source patches, test tools and notes. It does **not** contain a complete iOS 27.2 system image or a ready-to-flash release. Not affiliated with Apple or Samsung.

## Start here

Open the [**iOS-27** folder](iOS-27/) in the file list for the development code and test patches. The other folders on `main` are shared or historical port files, not a complete iOS 27.2 build.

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
