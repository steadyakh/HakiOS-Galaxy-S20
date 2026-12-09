#!/usr/bin/env python3
"""Offline synthetic vectors for menu-boot.py (no phone or donor files)."""

import contextlib
import hashlib
import importlib.util
import io
import struct
import sys
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

module_path = Path(__file__).with_name("menu-boot.py")
spec = importlib.util.spec_from_file_location("menu_boot", module_path)
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)


def padded(data, size):
    return data + bytes(-len(data) % size)


def kernel(tag=b"a", length=128, offset=0x80000):
    data = bytearray(length)
    struct.pack_into("<Q", data, 8, offset)
    data[0x38:0x3c] = b"ARMd"
    data[-len(tag):] = tag
    return bytes(data)


def hkub(payload=b"XNUPprivate", trailer=b"HKLGsynthetic"):
    records = [(b"loader", b"MZspecimen"), (b"payload", payload), (b"logo", trailer)]
    table, body = bytearray(), bytearray()
    for name, blob in records:
        table.extend(struct.pack("<16s4I", name, 4096+len(body), len(blob), zlib.crc32(blob), 0))
        body.extend(padded(blob, 4096))
    return padded(struct.pack("<4s3I", b"HKUB", 1, len(records), 16+len(table))+table, 4096)+body


def image(kernel_bytes=None, ramdisk=None, second=b"second", recovery=b"DTBO data",
          dtb=b"\xd0\x0d\xfe\xedsynthetic", cmdline=b"fbscale=2", extra=b"more args"):
    k = kernel_bytes if kernel_bytes is not None else kernel()
    r = ramdisk if ramdisk is not None else hkub()
    parts = (k, r, second, recovery, dtb)
    sha = hashlib.sha1()
    for data in parts:
        sha.update(data+struct.pack("<I", len(data)))
    hd = struct.pack("<8s10I", b"ANDROID!", len(k), 0x10008000, len(r), 0x11000000,
                     len(second), 0x10f00000, 0x10000100, 2048, 2, 0)
    hd += b"menu-test".ljust(16, b"\0")+cmdline.ljust(512, b"\0")
    hd += sha.digest().ljust(32, b"\0")+extra.ljust(1024, b"\0")
    offset = 2048+sum(len(padded(b,2048)) for b in parts[:3]) if recovery else 0
    hd += struct.pack("<IQIIQ", len(recovery), offset, 1660, len(dtb), 0x14000000)
    return padded(hd,2048)+b"".join(padded(b,2048) for b in parts)


class MenuBootTest(unittest.TestCase):
    def setUp(self):
        self.baseline = image()
        self.base = m.parse(self.baseline)
        self.new = kernel(b"b", 5000, offset=0)
        self.candidate = m.replace(self.base, self.new)

    def test_kernel_only_reference(self):
        expected = image(kernel_bytes=kernel(b"b", 5000))
        self.assertEqual(self.candidate, expected)
        m.compare(self.base, m.parse(self.candidate))
        self.assertEqual(m.parse(self.candidate).entries, ["loader", "logo", "payload"])

    def test_no_optional_sections(self):
        baseline = m.parse(image(second=b"", recovery=b""))
        got = m.replace(baseline, self.new)
        self.assertEqual(got, image(kernel_bytes=kernel(b"b", 5000), second=b"", recovery=b""))
        m.compare(baseline, m.parse(got))

    def test_full_partition(self):
        # Use a smaller synthetic BOOT limit; still test exact tail behavior.
        size = 65536
        with patch.object(m, "BOOT_PARTITION", size):
            full = m.parse(self.baseline.ljust(size, b"\0"))
            cand = m.replace(full, self.new)
            self.assertEqual(len(cand), size)
            m.compare(full, m.parse(cand))
            with self.assertRaisesRegex(m.Error, "dropped"):
                m.compare(full, m.parse(self.candidate))
            with self.assertRaisesRegex(m.Error, "unnecessary"):
                m.compare(self.base, m.parse(cand))
            with self.assertRaisesRegex(m.Error, "tail"):
                m.parse(cand[:-1]+b"X")

    def test_protected_sections(self):
        for field, value in dict(ramdisk=hkub(b"XNUPchanged"), second=b"replaced",
                                 recovery=b"DTBOchanged", dtb=b"\xd0\x0d\xfe\xednew",
                                 cmdline=b"fbscale=3", extra=b"new args").items():
            with self.subTest(field=field), self.assertRaises(m.Error):
                m.compare(self.base, m.parse(image(kernel_bytes=kernel(b"b", 5000), **{field:value})))
        with self.assertRaisesRegex(m.Error, "does not change"):
            m.compare(self.base, m.parse(self.baseline))

    def test_bad_layout(self):
        bad_id = bytearray(self.candidate)
        bad_id[576] ^= 1
        bad_offset = bytearray(self.candidate)
        bad_offset[1636] ^= 1
        bad_padding = bytearray(self.candidate)
        bad_padding[1660] = 1
        for blob, error in ((bad_id, "SHA-1"), (bad_offset, "recovery DTBO offset"),
                            (bad_padding, "header padding"), (self.candidate[:-2048], "truncated"),
                            (self.candidate+bytes(2048), "trailing")):
            with self.subTest(error=error), self.assertRaisesRegex(m.Error, error):
                m.parse(bytes(blob))
        with self.assertRaisesRegex(m.Error, "size"):
            with patch.object(m, "BOOT_PARTITION", len(self.baseline)):
                m.replace(self.base, self.new)

    def test_bad_HKUB(self):
        bad = bytearray(hkub())
        bad[4097] ^= 1
        with self.assertRaisesRegex(m.Error, "CRC"):
            m.parse(image(ramdisk=bytes(bad)))
        with self.assertRaisesRegex(m.Error, "raw HKUB"):
            m.parse(image(ramdisk=b"not the raw HKUB"))

    def test_cli(self):
        files = {"base.img":self.baseline, "u-boot.bin":self.new}
        image_hash = hashlib.sha256(self.baseline).hexdigest()
        args = ["--baseline","base.img","--baseline-sha256",image_hash,
                "--candidate","menu.img","--u-boot","u-boot.bin"]
        class Output(io.BytesIO):
            def close(self):
                if not self.closed:
                    files["menu.img"] = self.getvalue()
                super().close()
        def output(path, mode):
            self.assertEqual((path.name, mode), ("menu.img", "xb"))
            if path.name in files:
                raise FileExistsError(path.name)
            return Output()
        out, err = io.StringIO(), io.StringIO()
        with patch.object(m, "read_file", lambda p: files[p.name]), patch.object(Path, "open", output), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(m.main(["replace"]+args), 0)
            self.assertEqual(files["menu.img"], self.candidate)
            self.assertEqual(m.main(["verify"]+args), 0)
            self.assertEqual(len(out.getvalue().splitlines()), 2)
            self.assertEqual(m.main(["replace"]+args), 1)
            self.assertIn("FAIL menu BOOT", err.getvalue())
            files["base.img"] = self.candidate
            self.assertEqual(m.main(["verify"]+args), 1)
            self.assertIn("baseline digest", err.getvalue())


if __name__ == "__main__":
    unittest.main()
