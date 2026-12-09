# Test 367: identify the AIR bridge that backboardd actually loads

The supplied USB log showed backboardd PID 68 running the compiler and reporting a 21,062 ms driver compile followed by the **A3Xghfc** 22,316 ms first-draw line. It did not show the cache boot marker, backend or exact A2 lookup. The timing line alone does not identify the loaded library or prove a cache miss.

## One diagnostic build

Use the bootable **Test 358 init-only 2× baseline** and the same audited Test 367 cache experiment inputs. Keep the exact existing patched AIR bridge bytes (expected LC_UUID `9a72766729153b2784830d253e0d651e`), the existing cache/job flags, and all compiler-context, display, loader, init and pacing settings. **Rebuild only the RedwoodMetal plugin**. Do not relink the bridge just to add this trace: that would change the UUID you are trying to verify. Do not re-enable prewarm, eager or async compilation.

Download [the diagnostic patch](redwoodmetal-air-load-trace.patch). It targets the local Jesvi `userland/src/redwoodmetal.m` (published source mirror: `metal-e1/userland/redwoodmetal.m`). In the local checkout:

```sh
git apply --check /absolute/path/redwoodmetal-air-load-trace.patch
git apply /absolute/path/redwoodmetal-air-load-trace.patch
```

If a local-only edit overlaps, rebase just the trace in `mesa_available()`; keep the existing dlopen/dlsym and environment unchanged. Run the usual local RedwoodMetal build and image-pack flow. Before the phone test, extract the built image; verify the actual plugin contains `RWA AIR LOAD v1` and matches its linked-output SHA-256, and that the extracted AIR bridge still matches the audited SHA-256 and UUID. Recheck the extracted backboardd job: `persist=1 trace=1 async=0 eager=0 prewarm=0` (plist strings) and `StandardErrorPath=/dev/console`. Capture USB from before backboardd first starts, not only after the logo.

## Read the USB result

The new records use **stderr**, exactly like the visible `RWA TIME` records; they do not use the separate m2m channel. Filter for `RWA AIR LOAD v1` and pick the line for `proc=backboardd`, not another client. Expect:

```text
RWA AIR LOAD v1 proc=backboardd pid=... status=opening requested=/redwood/lib/libredwoodair.dylib
RWA AIR LOAD v1 proc=backboardd pid=... status=resolved requested=/redwood/lib/libredwoodair.dylib loaded=... uuid=9a72766729153b2784830d253e0d651e persist=1 trace=1 async=0 eager=0 prewarm=0
```

- **Different UUID:** the actual owner of `rwa_device_open` is not the audited bridge. Check the loaded path and staging/symlink/mount selection before debugging Mesa.
- **Correct UUID, wrong flags:** the loaded launch job or its effective environment still differs from the package audit.
- **Correct UUID and flags, missing cache markers:** the runtime bridge and the backboardd environment match. Next isolate the active entry path or missing bridge instrumentation; do not call this a cache miss.
- **Opening only:** the trace reached the loader but did not see a return from the open/resolve sequence. `dlopen-failed`, `symbol-missing`, and `owner-unavailable` are logged explicitly when they return. **Neither record**, even though later backboardd timing is visible, makes the running RedwoodMetal plugin or earliest log capture the next check.

No new cache I/O, writes, shader behavior or secondary compiler context is introduced. An exact redraw key is still provided by the previous bridge/Panfrost diagnostic, not by this plugin-only trace.
