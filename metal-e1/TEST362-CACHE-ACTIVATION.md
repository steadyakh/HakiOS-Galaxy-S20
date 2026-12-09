# Test 362 follow-up: verify backboardd cache activation first

Start with the bootable Test 358 **init-only 2×** build: original loader/kernel/init, 375×812 points, 750×1624 render pixels, 60 Hz, and the existing display, GPU and thermal settings. Change only the cache diagnostic/payload and backboardd job. Do not combine with pacing, recovery, prewarm, Wi-Fi or audio changes.

Test 362's 22,807 ms first draw and 505 ms later draw are consistent with a cold compile, not proof that a disk cache was active. The PR #3 marker ran only inside one Panfrost open path, and its success message described a request **before** Mesa opened its index. Test 360's missing marker does not prove which stage failed. There is also a packaging mismatch to check: the PR #3 generator patch targets an older `mkjobs.py` shape, while the public Jesvi x1s generator has a scoped `JOB_ENV` interface. Passing just a shell variable named `RWA_PERSIST_SHADER_CACHE` does not make that unpatched generator put it into the job.

## Prepare the next local build

1. From PR #3, start with the exact `air_metal.c` that includes its file-cache helper, and the local Mesa sources used on this phone. Mesa must already have the [Test 354 lookup trace](https://github.com/steadyakh/HakiOS-Galaxy-S20/blob/eeaf88a8484657f7e9e07ea8c46f457145b98c2a/metal-e1/mesa-a2xghfc-cache-trace.patch). Do not stack PR #1 or enable another compiler context. If the local bridge has not got PR #3, incorporate that limited file-cache selection first. Do not reset unrelated local Test 358 changes.
2. Download [the incremental patch](cache-activation-v2.patch). Apply the appropriate subset in each local git root; if the two roots are one checkout, apply both once. Stop on an apply failure and rebase against the exact local files, not an unrelated Mesa revision.

   ```bash
   export PATCH=/absolute/path/cache-activation-v2.patch
   cd "$BRIDGE"  # contains tools/mesa/air/air_metal.c
   git apply --check --include=tools/mesa/air/air_metal.c "$PATCH"
   git apply --include=tools/mesa/air/air_metal.c "$PATCH"
   cd "$MESA"    # contains src/util/disk_cache.c
   git apply --check --include='src/*' "$PATCH"
   git apply --include='src/*' "$PATCH"
   ```

3. Rebuild the same actual ARM64/arm64e payload used by backboardd, with Mesa shader cache support and the existing link/driver profile. Record its SHA-256 and linked Mach-O LC_UUID. The linked image namespaces the cache: the first lookup **will not necessarily reuse Test 354's key**; the newly chosen key must match across this build's boots. Capture this payload's hash **before** staging. If the Panfrost backend is linked separately in the local build, audit the active library chain and attribute the Mesa driver UUID and markers to the dylib that actually contains them.
4. If local `mkjobs.py` supports `JOB_ENV`, merge this segment into the wrapper's existing job environment (don't replace unrelated entries or add a second segment for this job):

   ```text
   com.apple.backboardd:RWA_PERSIST_SHADER_CACHE=1,RWA_TRACE_A2_CACHE=1,RWA_ASYNC_MIN=0,RWA_EAGER=0,RWA_PREWARM_A2=0
   ```

   Pass it via `JOB_ENV` to the **image-pack** invocation, not just the compiler. The public x1s generator sets this selected job's stderr to `/dev/console`. If the local generator lacks `JOB_ENV`, use the existing PR #3 job patch only if its apply check passes; ensure the generated job additionally has the explicit three string zeros above and console stderr. Preserve the existing backboardd VSync and job settings. Do not distribute these environment switches globally. As a second guard, this test bridge refuses its background compiler in backboardd even if the job environment is wrong. Its backboardd path also never attaches the old raw `/dev/rufs_var` callbacks, including on setup failure; other processes keep their old behavior.
5. Run the [PR #7 package audit](https://github.com/steadyakh/HakiOS-Galaxy-S20/blob/6a879ee7941ba9ecbe71e2257536b675453fc6a7/metal-e1/verify-test-package.py) with `--profile pr3-persist` on the **extracted final package** for the standard combined Mach-O build, not just the staging directory. Follow its `--help` for volume root, physical relative dylib path and expected pre-stage SHA-256; pass the exact backboardd program path if local differs. For a split bridge/driver, use the equivalent staged-to-extracted SHA-256 and LC_UUID per image and validate the job separately. As an additional v2 gate, require literal strings `RWA CACHE BOOT v2`, `RWA CACHE BACKEND requested=` and `RWA CACHE PUT A2Xghfc` in their proper payloads (e.g. `grep -aFq` against extracted bytes), verify both toggles are string `1` and all three opt-outs are string `0` in the extracted binary plist. Stop rather than flash if any gate fails. Use the existing local install/readback and rollback workflow; no full reinstall or raw cache writes.

## What to collect on the phone

| Log result | Meaning / next check |
| --- | --- |
| No `RWA CACHE BOOT v2 proc=backboardd` | Check active backboardd job, console capture from startup, loaded bridge and extracted-package SHA/UUID. Not evidence of a filesystem miss. |
| Startup line but `persist=unset` or `trace=unset` | Flag failed to reach the active launch job. Fix the packer/loaded plist before collecting performance data. |
| Startup line but `screen-request=software` or `screen=failed` | The Panfrost path was not selected or did not initialize. No cache conclusion. |
| `RWA PERSIST CACHE mode=unavailable reason=...` | Inspect the precise setup rejection. Includes missing parent, permissions/ownership, no build UUID or environment setup. Don't bypass the path safety check. |
| `RWA CACHE BACKEND requested=multifile active=multifile stage=ready` | Actual Mesa cache instance opened, with active directory, driver UUID and flags. `active=none` with `stage=...` identifies why it did not. `backend=blob-callback` is not a valid v2 test. |
| `RWA CACHE PUT A2Xghfc ... state=submitted-not-verified` | Payload handed to Mesa. Not a committed write. Confirm the exact split-key file is present and nonempty before rebooting; don't force a synchronous wait in the draw. |
| Warm boot same key with `lookup=hit ... bytes=... backend=multifile` on its **first matching draw** | Reuse verified. A later hit alone proves only reuse in the running session. |

**Cold/seed boot:** capture startup console before compositor launch. Don't clear unrelated cache/data. Record the first matching `RWA A2Xghfc compiled-cache lookup=` line, including key, NIR, variant, bytes, backend, and first draw duration. A new key can miss and compile (or be already seeded if reusing an identical binary). Record the `RWA CACHE ENTRY` lookup-time file status. If it misses and submits, observe the exact path printed for the key (Mesa filename splits it after its first two hex digits), check it exists with nonzero file size, record its hash if accessible, and then cleanly reboot. Don't copy old cache files across links. A RAM-backed `/var` has to retain this actual path via the local data-save flow; do not assume it does.

**Warm boot:** same image, same data, no re-link, cache clear or fresh flash. Before a new compile could create the entry, compare the first matching lookup's key/NIR/variant and backend/UUID/flags and the lookup-time file status. Same key plus no file means write or persistence failure (use the pre-reboot stat to separate them). Same key plus existing file and miss means the reader did not accept it. Changed key means binary/driver flags, NIR, or variant mismatch; do not claim persistence. Require nonzero hit bytes and compare first draw latency against 22,807 ms. Cache reuse does not by itself prove smooth scrolling.

**Motion:** on both boots, use matched, timestamped intervals for rapid swipes, app opening/closing, and Settings scrolling **after verifying Settings is foreground and actually moving**. Report presented frames / elapsed time, p95 of consecutive present intervals in milliseconds, and late swaps (count and denominator) for each window. Report the longest present gap separately. Keep test durations, gestures, and thermal state comparable; don't count a failed Settings launch or a quiet period as a scroll test. Retain the raw logs and the job/payload receipt.

No on-phone test was run here. The patch is rebased against the archived Test 352 Mesa source plus the existing lookup trace, and the published PR #3 bridge. The actual Test 358/362 local tree and signed arm64e build remain Codex's build and verification step.

Host validation also exercised the actual x1s job generator with synthetic backboardd/SpringBoard jobs, plus stubbed Mesa setup for ready, disabled, directory failure and index-map failure. No live device or fully linked iOS build was used.
