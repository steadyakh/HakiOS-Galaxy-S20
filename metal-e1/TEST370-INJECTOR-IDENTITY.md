# Test 370: identify the running injector, then trace A3Xghfc

The kernel's injection announcement is a request, not proof that the intended injector's constructor ran. The USB log does prove `m2m_log` output from backboardd PID 68: at 39.253 s it shows `m2m-nodev: I PERF`. In this boot the visible route is the existing logger's **stdout fallback**, not an assumption that `/dev/m2m` opened. Neither the old stderr-only observer nor a compile timing alone identifies the active injector.

## First: change only the injector

Keep the original Test 358 RedwoodMetal plugin and Test 367 AIR dylib byte-for-byte unchanged (AIR UUID `9a72766729153b2784830d253e0d651e`). Keep Test 358's loader, init-only 2×, and all other settings. Do not reapply the rebuilt RedwoodMetal diagnostic from Tests 368/369 and do not enable a second context. [This replacement injector patch](inject-air-identity-v2.patch) applies to the exact CRLF `userland/src/inject.c` supplied for Test 369, **before** the older `inject-air-observer.patch`. Do not stack them. Use a worktree restored to that exact file and do a normal `git apply --check` first, then apply. If the checkout normalizes to LF, strip CR at line endings from a copy of the patch, then check again.

Only rebuild `libredwood.dylib`. Audit the final extracted Boot package: the injector's SHA-256 and LC_UUID must match the intended linked output, with literal markers `RWA INJECT ID v2` and `RWA AIR OBSERVE v2`. Verify the two preserved binaries by SHA-256, and preserve the backboardd job/console route. Keep startup USB capture running through at least the existing input-worker startup and first draws. Match all records to the **same PID**, especially after a process restart.

- `RWA INJECT ID v2 ... phase=ctor-enter path=... uuid=...`: proves the constructor ran in that mapped image. Compare with the **injector** UUID from the final package, not the AIR UUID. `ctor-no-shared-cache` identifies the existing early-return guard, if reached.
- `RWA AIR OBSERVE v2 ... event=startup persist=1 trace=1 async=0 eager=0 prewarm=0`: proves the existing backboardd branch reached the point after its boot-arg environment overrides. This is the effective launch environment, not a copy of the plist.
- `RWA AIR OBSERVE v2 ... event=loaded uuid=... path=...`: reports AIR's observed dyld path and separate UUID. This is a passive callback, including images already loaded at registration; it does not open a dylib. It is not proof that AIR reached a compiler/cache function.
- `phase=input-after-wait` is emitted after the existing input thread's sleep. If touch couldn't open, look for `phase=input-open-failed` instead. Either marker with the expected injector UUID but no `ctor-enter` for that PID proves the patched injector and its startup path ran, but the earlier record was not observed. No new thread/timer is added.
- If **all** identity markers are missing but same-PID PERF continues, do not assume the intended image ran (or that a different one definitely did). Recheck the extracted injector and mapping actually selected at runtime via the available process image list or crash image list, if captured. A different mapped UUID proves a different binary; a matching mapped UUID without a marker proves mapping only, not constructor execution.

## Then trace the A3 exact key

[A3 follow-up patch](mesa-a3xghfc-exact-key.patch) applies on top of the updated `cache-activation-v2.patch` Panfrost source, **not** the raw Test 354 source. Dry-run it in the local Mesa checkout. It extends the existing backboardd-only `RWA_TRACE_A2_CACHE=1` job switch to exact names `A2Xghfc` and `A3Xghfc` without changing key computation, variant bytes, or cache behavior. Keep all prewarm/eager/async toggles zero. Rebuild AIR for this follow-up only, audit its new SHA-256 and UUID, and use that same image on both boots. A relink can change the exact key; don't compare the new lookup against a previous build's cache.

Collect the first `RWA A3Xghfc compiled-cache lookup=...` with key, NIR, variant, bytes and backend. On a cold miss, observe the queued put and verify the exact file before rebooting. A warm first-draw hit on the same key and variant with nonzero bytes proves reuse. A log ending before any matching draw is inconclusive.

Test 370's 20,855 ms A3 first draw is a measured stall. SpringBoard's 375×812 Home Screen window and swap 6 at 80.862 s prove userland and the framebuffer swap path progressed, **not** that the panel displayed the Home Screen. Keep the logo/swap cutoff separate from the shader measurement. If it repeats, record the last swap and whether that buffer was actually latched/presented before changing display settings; don't count those swaps as presented frames.

Host verification: strict apply checks used the attached injector bytes and the attached Test 354 Panfrost source with the rebased cache-activation patch applied. No iOS build or phone check was performed here.
