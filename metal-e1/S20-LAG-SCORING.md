# Compare active S20 lag windows

Keep the bootable init-only 2× image: 375×812 logical points, 750×1624 render, current 60 Hz display path. Keep `fb_irq=0 fb_swapwait=1 metal_profile=1`, six cores and the existing heat guards. Run one change at a time; log cold and warm runs separately with the same brightness, starting UI, and gesture script. This tool does not change the phone.

1. Enable `touch_lat=1` in the test boot arguments. Keep the same detailed capture settings in A and B. Run the existing Codex trace harness for rapid Home swipes, app open and close, and actual Settings scroll. Keep the raw USB live log and saved kernel/live-ring dump from **the same boot**. The older XL harness uses `XL_FOLLOW=N XL_FOLLOW_KEEP=1` to keep live log files; use its existing follow count. If the terminal capture doesn't have `tl: s` and `tl: v`, collect the detailed trace dump rather than trusting the rounded periodic summary.
2. Run `python3 tools/s20_lag.py run.log live.log --list-input`. Use the resulting touch down/button anchors and your capture's timestamps to label the scripted active intervals, including intended activity during stalls. Do not choose window endpoints based on when frames actually appeared. Record separate app-open and app-close windows. Use the on-device monotonic clock, seconds since boot, not wall-clock time from the host.
3. Example, replacing the bounds with the ones for this boot:

   ```sh
   python3 tools/s20_lag.py run.log live.log --trace-complete \
     --window home-swipes,57.0,62.0 \
     --window app-open,65.0,67.0 \
     --window app-close,70.0,72.0 \
     --window settings-scroll,83.2,95.8
   ```

   Only use `--trace-complete` after verifying trace coverage before, throughout and after the test; log loss can masquerade as lag. Use one file if the capture already includes both outputs. If trace is unavailable, omit the flag: the tool shows periodic aggregate windows separately, never allocates them to gestures or infers p95 from the summary. Test 352 only has these aggregates: its slow aggregate was 4/22.918 s = 0.175 FPS, not zero as its integer log rounded it. It is separate from Test 359's 4/12.6 s Settings window.
4. Optional attribution: run [PR #4](https://github.com/steadyakh/HakiOS-Galaxy-S20/pull/4) with `rw_pacing=1` for the phase/producer marks. The shader cache trace and first-draw lines are recognized when present. Add `--shared-uptime` only after checking the bracketed log timestamps and PR #4's uptime against representative paired on-device records. The tool shows the matching spans and cache events; it does not assume a particular entry caused a stall. A logged finish time minus first-draw duration is only an estimated compile interval.

## How to read the result

- **Presenter-derived FPS** counts actual presenter-completion records (`tl: v … done`) over the *full* labelled interval. This is not a count of Metal submits. It is also not a hardware scanout timestamp for every framebuffer mode: Jesvi records `shown` before drawing/scaler work and `done` after its drawing or display-programming path. This is a consistent estimate for comparing the same mode. Physical refresh timing needs a separate hardware or optical measurement.
- **p95** is the nearest-rank percentile of completed frame-to-frame gaps, including interior pauses. Fewer than 20 intervals is marked unavailable; 20 is only a minimum, not a stable result. **Pauses** are gaps ≥90 ms, including leading and trailing silence in a labelled active window. Score only intervals in which the script was actively trying to move/open/close something; otherwise idle UI is correctly but unhelpfully counted as a pause.
- **Late SwapEnd** uses the driver's threshold: arrived more than 1.25 refresh periods but less than 90 ms after the previous arrival (default 60 Hz). The denominator is the number with a preceding observed arrival. This is not the same as a panel miss, a timeout, or a busy-surface reject.
- **Attribution**: a long replay time overlapping a first-draw cache miss supports a shader/producer hypothesis; cap/submit/finish times tell you where to inspect next. Consecutive unchanged PR #4 counters with an outstanding commit distinguish a blocked producer from no commit at the samples. Touch inputs without swaps, or swaps without presenter completions, flag different boundaries; a window edge or incomplete capture can also cause either.
- Compare the same windows and require improvement to persist in warm runs without new large pauses, rising late swaps or touch-to-animation regression. Commit counts alone don't pass the target.

Run the synthetic CLI fixtures with `python3 tools/test_s20_lag.py`. Python 3.8+; no dependencies.
