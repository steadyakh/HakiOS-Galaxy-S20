#!/usr/bin/env python3
"""Standard-library CLI fixtures; no phone or SDK needed."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("s20_lag.py")


class LagCLI(unittest.TestCase):
    def run_logs(self, *logs, flags=()):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i, log in enumerate(logs):
                path = Path(tmp) / f"log{i}.txt"
                path.write_text(log, encoding="utf-8")
                paths.append(str(path))
            return subprocess.run([sys.executable, str(SCRIPT), *paths, *flags],
                                  capture_output=True, text=True, check=False)

    def test_near_60_hz_uses_done_not_shown_and_dedupes(self):
        lines = []
        # 30 arrivals in 500 ms, duplicate exported kernel ring, and one at exclusive end.
        for i in range(31):
            t = 1_000_000 + i * 50_000 // 3
            lines += [f"tl: v {i} ready {t-4500} shown {t if i == 30 else t-3000} done {t}",
                      f"tl: s {i} at {t-5000}"]
        lines.append("tl: p 1 0 55000 8000 at 1000123")
        log = "\n".join(lines)
        res = self.run_logs(log, log, flags=("--trace-complete", "--list-input",
                                            "--window", "home,1,1.5"))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("31 presenter-completion records, 31 SwapEnd arrivals", res.stdout)
        self.assertIn("30 frames / 0.500s = 60.000 FPS; p95 16.67ms", res.stdout)
        self.assertIn("late 0/30", res.stdout)
        self.assertIn("1.000123s type=1", res.stdout)

    def test_sparse_real_pauses_and_late_arrivals(self):
        stamps = [2_000_000, 2_016_000, 2_049_000, 9_000_000]
        log = "\n".join(f"tl: v {i} ready {t} shown {t} done {t}\ntl: s {i} at {t}"
                        for i, t in enumerate(stamps))
        res = self.run_logs(log, flags=("--trace-complete", "--window", "settings,2,14.6",
                                        "--window", "silence,15,16"))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("4 frames / 12.600s = 0.317 FPS; p95 n/a (<20 intervals)", res.stdout)
        self.assertIn("pauses >=90ms 2 (longest 6951.00ms); SwapEnd 4, late 1/3", res.stdout)
        self.assertIn("0 frames / 1.000s = 0.000 FPS", res.stdout)

    def test_aggregate_not_gesture_score_or_false_fps(self):
        log = """[   82.039038]: MiniIOMobileFramebuffer: 4 frames in 22918 ms (0 a second), 11371 us each; 0 swaps came a refresh late themselves
[   82.039165]: fb: 4 frames in 22918 ms (0 a second), 11371 us each in the driver
[   82.039192]: fb: 4 frames in 22918 ms (0 a second), 11371 us each in the driver
"""
        res = self.run_logs(log, flags=("--window", "settings,60,82"))
        self.assertIn("1 aggregate reports after dedupe", res.stdout)
        self.assertIn("window FPS/p95/pauses/late unavailable", res.stdout)
        self.assertIn("4/22918ms = 0.175 FPS; late swaps 0; p95/pauses not inferred", res.stdout)
        failure = self.run_logs(log, flags=("--trace-complete", "--window", "settings,60,82"))
        self.assertEqual(failure.returncode, 2)
        self.assertIn("no tl: v or tl: s records", failure.stderr)

    def test_attribution_only_with_shared_uptime(self):
        log = """[ 10.000001]: backboardd[68] I PACE producer at 10000000 us: entered 21 exited 20 active 1
[ 15.000001]: backboardd[68] I PACE producer at 15000000 us: entered 21 exited 20 active 1
[ 16.000002]: backboardd[68] RWA A2Xghfc compiled-cache lookup=miss key=abcd nir=efab variant=00 bytes=0
[ 18.001002]: backboardd[68] RWA LAZY A2Xghfc compiled at its first draw in 2001 ms
[ 18.001003]: backboardd[68] W PERF slow: 2012.0 ms commit, pace 15990000..18002000 us replay 2001.00 ms cap 9.00 ms submit 2.00 ms;
"""
        flags = ("--window", "app-open,12,17")
        no = self.run_logs(log, flags=flags)
        self.assertIn("not joined across clocks", no.stdout)
        self.assertNotIn("lookup=miss", no.stdout)
        yes = self.run_logs(log, flags=(*flags, "--shared-uptime"))
        self.assertIn("outstanding commit(s)", yes.stdout)
        self.assertIn("lookup=miss key=abcd", yes.stdout)
        self.assertIn("first draw A2Xghfc 2001ms", yes.stdout)
        self.assertIn("replay 2001.00ms cap 9.00ms submit 2.00ms", yes.stdout)

    def test_invalid_window(self):
        res = self.run_logs("", flags=("--window", "bad,2,1"))
        self.assertEqual(res.returncode, 2)
        self.assertIn("start < end", res.stderr)


if __name__ == "__main__":
    unittest.main()
