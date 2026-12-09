#!/usr/bin/env python3
"""Compare labelled active S20 gesture windows using one boot's raw logs."""
import argparse
from bisect import bisect_left
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import re
import sys


PRESENT = re.compile(r"\btl: v (\d+) ready (\d+) shown (\d+) done (\d+)\b")
SWAP = re.compile(r"\btl: s (\d+) at (\d+)\b")
TOUCH = re.compile(r"\btl: p (\d+) (\d+) (\d+) (\d+) at (\d+)\b")
KSTAMP = re.compile(r"\[\s*(\d+\.\d+)\s*\]:?")
AGG = re.compile(r"\b(MiniIOMobileFramebuffer|fb): (\d+) frames in (\d+) ms\b")
LATE = re.compile(r"\b(\d+) swaps came a refresh late themselves")
PID = re.compile(r"\bbackboardd\[(\d+)\]")
PRODUCER = re.compile(r"\bPACE producer at (\d+) us: entered (\d+) exited (\d+) active (\d+)\b")
STAGES = re.compile(r"\bpace (\d+)\.\.(\d+) us replay ([\d.]+) ms cap ([\d.]+) ms (submit|finish) ([\d.]+) ms;")
LAZY = re.compile(r"\bRWA LAZY (\S+) compiled at its first draw in (\d+) ms\b")
CACHE = re.compile(r"\bRWA (A2Xghfc compiled-cache lookup=[a-z]+(?: key=[a-f0-9]+ nir=[a-f0-9]+ variant=[a-f0-9]+ bytes=\d+)?)")


def us(value):
    try:
        result = Decimal(value) * 1_000_000
        if not result.is_finite() or result < 0 or result != int(result):
            raise ValueError
        return int(result)
    except (InvalidOperation, ValueError):
        raise argparse.ArgumentTypeError("expected non-negative seconds, to microsecond precision") from None


def window(value):
    try:
        label, start, end = value.split(",")
        start, end = us(start), us(end)
        if label.strip() and start < end:
            return label.strip(), start, end
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected LABEL,START_SEC,END_SEC, with start < end")


def aggregate(rows, stamp, count, duration, source, late):
    """One same-stats report (duplicated IOLog/fb output often differs only by microseconds)."""
    key = count, duration
    group = rows[key]
    for i, (t, old_source, old_late) in enumerate(reversed(group), 1):
        if abs(stamp - t) <= 2_000:
            if source == "MiniIOMobileFramebuffer" and old_source != source:
                group[-i] = stamp, source, late
            return
    group.append((stamp, source, late))


def read_logs(paths):
    presents, swaps, touches, stages, producer, lazy, cache = [set() for _ in range(7)]
    aggregates = defaultdict(list)
    for path in paths:
        with open(path, encoding="utf-8", errors="replace") as src:
            for line in src:
                if m := PRESENT.search(line):
                    presents.add(tuple(map(int, m.groups())))
                if m := SWAP.search(line):
                    swaps.add(tuple(map(int, m.groups())))
                if m := TOUCH.search(line):
                    touches.add(tuple(map(int, m.groups())))
                stamp_m = KSTAMP.search(line)
                stamp = us(stamp_m[1]) if stamp_m else None
                if stamp is not None and (m := AGG.search(line)):
                    l = LATE.search(line)
                    aggregate(aggregates, stamp, int(m[2]), int(m[3]), m[1], int(l[1]) if l else None)
                pid = PID.search(line)
                if not pid:
                    continue
                if m := PRODUCER.search(line):
                    producer.add((int(pid[1]), *map(int, m.groups())))
                if m := STAGES.search(line):
                    stages.add((int(m[1]), int(m[2]), m[3], m[4], m[5], m[6]))
                if stamp is not None and (m := LAZY.search(line)):
                    lazy.add((stamp, m[1], int(m[2])))
                if stamp is not None and (m := CACHE.search(line)):
                    cache.add((stamp, m[1]))
    report = sorted((t, n, ms, late) for (n, ms), rows in aggregates.items()
                    for t, _, late in rows if ms)
    return (sorted(p[3] for p in presents), sorted(t for _, t in swaps),
            sorted((t, kind, slot, x, y) for kind, slot, x, y, t in touches), sorted(stages), sorted(producer),
            sorted(lazy), sorted(cache), report)


def span_score(presents, swaps, start, end, refresh):
    lo, hi = bisect_left(presents, start), bisect_left(presents, end)
    frames = presents[lo:hi]
    gaps = [b - a for a, b in zip(frames, frames[1:])]
    # Keep the outer silence in the pause tally, but not in frame-to-frame percentiles.
    bounds = [start, *frames, end]
    pauses = [b - a for a, b in zip(bounds, bounds[1:]) if b - a >= 90_000]
    first, last = bisect_left(swaps, start), bisect_left(swaps, end)
    measurable = [swaps[i] - swaps[i-1] for i in range(max(first, 1), last)]
    late = sum(gap * 4 * refresh > 5_000_000 and gap < 90_000 for gap in measurable)
    p95 = sorted(gaps)[(95 * len(gaps) + 99) // 100 - 1] / 1000 if len(gaps) >= 20 else None
    return len(frames), p95, len(gaps), pauses, last - first, late, len(measurable)


def print_attribution(start, end, stages, producer, lazy, cache):
    for a, b, replay, cap, mode, sub in stages:
        if a < end and b >= start:
            print(f"  slow commit {a/1e6:.6f}..{b/1e6:.6f}s "
                  f"replay {replay}ms cap {cap}ms {mode} {sub}ms")
    for (pid, a, e, x, live), (pid2, b, e2, x2, live2) in zip(producer, producer[1:]):
        if (pid, e, x, live) == (pid2, e2, x2, live2) and a < end and b >= start:
            summary = "outstanding commit(s)" if live else "no commit entered at these samples"
            print(f"  producer {a/1e6:.6f}..{b/1e6:.6f}s: {summary} (active={live})")
    for stamp, shader, ms in lazy:
        if stamp - ms * 1_000 < end and stamp >= start:
            print(f"  first draw {shader} {ms}ms (ended near log {stamp/1e6:.6f}s; overlap estimated)")
    for stamp, detail in cache:
        if start <= stamp < end:
            print(f"  cache log {stamp/1e6:.6f}s {detail}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", help="same boot only (main log and live ring exports)")
    parser.add_argument("--window", type=window, action="append", default=[],
                        help="LABEL,START_SEC,END_SEC (end exclusive, mach uptime)")
    parser.add_argument("--trace-complete", action="store_true",
                        help="assert presenter/swap trace enabled and continuously captured across every window")
    parser.add_argument("--shared-uptime", action="store_true",
                        help="assert log envelopes and PR #4 timestamps verified against presenter uptime")
    parser.add_argument("--list-input", action="store_true", help="list touch-down/button anchors (uptime seconds)")
    parser.add_argument("--refresh", type=int, default=60, help="Hz for late swap threshold (default 60)")
    args = parser.parse_args(argv)
    if args.refresh <= 0:
        parser.error("--refresh must be positive")
    if args.shared_uptime and not args.window:
        parser.error("--shared-uptime requires one or more --window")
    try:
        presents, swaps, touch, stages, producer, lazy, cache, agg = read_logs(args.logs)
    except OSError as exc:
        parser.error(str(exc))
    if args.trace_complete and not (presents or swaps):
        parser.error("no tl: v or tl: s records; remove --trace-complete and inspect capture")
    print(f"One boot: {len(presents)} presenter-completion records, {len(swaps)} SwapEnd arrivals, "
          f"{len(touch)} input samples, {len(agg)} aggregate reports after dedupe.")
    touch_times = [sample[0] for sample in touch]
    if args.list_input:
        print("Touch/button anchors (mach uptime):")
        for t, kind, slot, x, y in touch:
            if kind in (1, 4):
                print(f"  {t/1e6:.6f}s type={kind} finger/button={slot} x={x} y={y}")
    for label, start, end in args.window:
        print(f"{label} [{start/1e6:.6f},{end/1e6:.6f})")
        if args.trace_complete:
            n, p95, samples, pauses, ns, late, den = span_score(presents, swaps, start, end, args.refresh)
            p = f"{p95:.2f}ms" if p95 is not None else "n/a (<20 intervals)"
            late_label = f"{late}/{den}" if den else "n/a (no measured swap intervals)"
            print(f"  presenter-derived: {n} frames / {(end-start)/1e6:.3f}s = "
                  f"{n*1e6/(end-start):.3f} FPS; p95 {p} ({samples} intervals); "
                  f"pauses >=90ms {len(pauses)} (longest {max(pauses, default=0)/1000:.2f}ms); "
                  f"SwapEnd {ns}, late {late_label}")
            nt = bisect_left(touch_times, end) - bisect_left(touch_times, start)
            print(f"  traced touch samples: {nt}")
            if nt and not ns:
                print("  Input observed without SwapEnd in this window; check the upstream handoff.")
            if ns and not n:
                print("  SwapEnd observed without a presenter completion in this window; inspect waits and boundaries.")
        else:
            print("  window FPS/p95/pauses/late unavailable without a complete per-frame trace")
        if args.shared_uptime:
            print_attribution(start, end, stages, producer, lazy, cache)
    if args.window and not args.shared_uptime and (stages or producer or lazy or cache):
        print("Attribution not joined across clocks; verify uptime alignment before --shared-uptime.")
    if agg:
        print("Driver aggregate reports (whole driver windows only; not gesture scores):")
        for stamp, n, duration, late in agg:
            l = str(late) if late is not None else "n/a"
            print(f"  log {stamp/1e6:.6f}s: {n}/{duration}ms = {n*1000/duration:.3f} FPS; "
                  f"late swaps {l}; p95/pauses not inferred")
    return 0


if __name__ == "__main__":
    sys.exit(main())
