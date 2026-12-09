#!/usr/bin/env python3
"""Exercise the one-command workflow with a synthetic baseline and mock linker."""
import hashlib
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_menu_boot import image, kernel, m


def get_wrapper():
    spec = importlib.util.spec_from_file_location("prepare_menu_fixture", Path(__file__).with_name("prepare-menu-boot.py"))
    wrapper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wrapper)
    return wrapper


class PrepareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.wrapper = get_wrapper()
        self.uefi = self.root / "uefi"
        (self.uefi / "u-boot").mkdir(parents=True)
        (self.uefi / "u-boot/BASE").write_text("v2026.07\n")
        subprocess.run(["git", "init", "-q", str(self.uefi)], check=True)
        subprocess.run(["git", "-C", str(self.uefi), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.uefi), "-c", "user.name=Fixture",
                        "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture"], check=True)
        self.rev = subprocess.check_output(["git", "-C", str(self.uefi), "rev-parse", "HEAD"], text=True).strip()
        fake = self.root / "tools"
        self.wrapper.HERE = fake
        (fake / "u-boot/files/board/samsung/exynos-mobile").mkdir(parents=True)
        self.env_file = fake / "u-boot/files/board/samsung/exynos-mobile/hakios-x1s.env"
        self.env_file.write_text("bootdelay=0\n")
        (fake / "mock-uboot.bin").write_bytes(kernel(b"new U-Boot\0x1sbootlog", offset=0))
        (fake / "u-boot/build.sh").write_text(
            'set -eu\nmkdir -p "$U_BOOT/build"\ncp "$(dirname "$0")/../mock-uboot.bin" "$U_BOOT/build/u-boot.bin"\n'
        )
        self.baseline = self.root / "prior.img"
        self.old = image(kernel_bytes=kernel(b"old U-Boot\0x1smenu"))
        self.baseline.write_bytes(self.old)
        self.work = self.root / "work"
        self.candidate = self.root / "candidate.img"

    def call(self, expected=None):
        return self.wrapper.main([
            "--baseline", str(self.baseline), "--baseline-sha256", expected or hashlib.sha256(self.old).hexdigest(),
            "--uefi", str(self.uefi), "--uefi-rev", self.rev,
            "--work-dir", str(self.work), "--candidate", str(self.candidate), "--cross-compile", "",
        ])

    @unittest.skipUnless(shutil.which("gcc"), "path preflight needs a host GCC")
    def test_mock_build_actual_pack_and_verify(self):
        self.assertEqual(self.call(), 0)
        self.assertEqual(self.baseline.read_bytes(), self.old)
        boot = m.parse(self.candidate.read_bytes())
        self.assertIn(b"x1sbootlog", boot.parts["kernel"])
        m.compare(m.parse(self.old), boot)
        made = self.candidate.read_bytes()
        self.assertEqual(self.call(), 1)
        self.assertEqual(self.candidate.read_bytes(), made)

    def test_wrong_digest_and_unrelated_baseline(self):
        self.assertEqual(self.call("0" * 64), 1)
        self.assertFalse(self.work.exists())
        self.old = image()
        self.baseline.write_bytes(self.old)
        self.assertEqual(self.call(), 1)
        self.assertFalse(self.work.exists())

    def test_touch_build_and_dirty_uefi_rejected(self):
        self.env_file.write_text("x1s_menu_touch=1\n")
        self.assertEqual(self.call(), 1)
        self.env_file.write_text("bootdelay=0\n")
        (self.uefi / "u-boot/BASE").write_text("other\n")
        self.assertEqual(self.call(), 1)
        self.assertFalse(self.work.exists())


if __name__ == "__main__":
    unittest.main()
