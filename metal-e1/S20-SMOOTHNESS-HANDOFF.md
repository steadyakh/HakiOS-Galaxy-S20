# Galaxy S20 iOS 27 smoothness handoff

Target: Galaxy S20 5G SM-G981B (x1s, Exynos 990, Mali-G77). Goal: responsive Settings and app transitions plus near-60 FPS during repeatable Home Screen swipes, measured at scanout.

Tests 351–352 used a four-entry finalized fragment NIR cache with a 4 MiB input limit. One A2Xghfc stage took 22,265 ms on its first draw in Test 352. A later stage with that name hit the finalized NIR cache and took 622 ms. Same shader name does not prove the same compiled variant. Inspect Panfrost create_fs_state, variant selection and backend cache keys. The existing second-context worker defaults off after a previous hang. Keep the shader cache diagnostic distinct from a demonstrated fix.

A warm persistent-data baseline in Test 347 reached 38.4 FPS in a swipe window (26/206 late, p95 under 32 ms excluding pauses). Settings reached 33.0 FPS during one scroll window and 18.3 FPS in the next overlapping window. Test 349's Settings fallback remained laggy. Prioritize eliminating synchronous heavy shader preparation and measure again.

Local build uses WSL Ubuntu and Mesa 25.0.7. This branch is a source handoff. It has no phone image and does not specify a deployable image. The owner runs tests on the local S20. Keep six cores, 70 C CPU and 60 C GPU cutoffs, metal_profile=1, fb_irq=0 and fb_swapwait=1. Test only after the battery check, with automated swipes and Settings scrolling. Report presented FPS, p95, pauses and late swaps.
