#!/usr/bin/env python3
"""Make or compare a U-Boot-only x1s menu BOOT image; never accesses a device."""

import argparse
import hashlib
import json
import os
import re
import stat
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

from mkbootimg import BOOT_PARTITION, HDR_V2_SIZE, PAGE

ID = 64 + 512
EXT = ID + 32 + 1024
ORDER = ("kernel", "ramdisk", "second", "recovery_dtbo", "dtb")


class Error(Exception):
    pass


def aligned(n, alignment=PAGE):
    return (n + alignment - 1) // alignment * alignment


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_file(path):
    # Opening a FIFO must not block, and disks/devices are never read.
    if not stat.S_ISREG(path.stat().st_mode):
        raise Error(f"{path}: input must be a regular file")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= BOOT_PARTITION:
            raise Error(f"{path}: expected a regular file of 1..{BOOT_PARTITION} bytes")
        data = f.read(st.st_size + 1)
    if len(data) != st.st_size:
        raise Error(f"{path}: file size changed during read")
    return data


def require_zero(data, what):
    if data.count(0) != len(data):
        raise Error(f"nonzero {what}")


def boot_id(parts):
    sha = hashlib.sha1()
    for name in ORDER:
        data = parts[name]
        sha.update(data)
        sha.update(struct.pack("<I", len(data)))
    return sha.digest() + bytes(12)


def kernel_header(data, packed=True):
    if len(data) < 64 or data[0x38:0x3c] != b"ARMd":
        raise Error("kernel lacks the arm64 Linux Image header for x1s U-Boot")
    if packed and struct.unpack_from("<Q", data, 8)[0] != 0x80000:
        raise Error("packed kernel text_offset is not the x1s 0x80000")


def pack_kernel(data):
    kernel_header(data, packed=False)
    # Same normalization as devices/x1s/mkbootimg.py.
    return data[:8] + struct.pack("<Q", 0x80000) + data[16:]


def hkub_entries(data):
    if len(data) < 16 or data[:4] != b"HKUB":
        raise Error("ramdisk is not raw HKUB")
    version, count, header_size = struct.unpack_from("<3I", data, 4)
    if version != 1 or not count or header_size != 16 + 32 * count or header_size > len(data):
        raise Error("invalid HKUB v1 table")
    at = aligned(header_size, 4096)
    if at > len(data):
        raise Error("truncated HKUB table padding")
    require_zero(data[header_size:at], "HKUB table padding")
    names = set()
    for i in range(count):
        raw_name, off, size, expected_crc, reserved = struct.unpack_from("<16s4I", data, 16 + 32 * i)
        name = raw_name.split(b"\0", 1)[0]
        if not re.fullmatch(rb"[A-Za-z0-9_-]{1,15}", name) or raw_name != name.ljust(16, b"\0") or name in names:
            raise Error("invalid or duplicate HKUB entry name")
        end = aligned(off + size, 4096)
        if reserved or off != at or end > len(data) or not size:
            raise Error(f"out-of-bounds, noncanonical, or empty HKUB entry {name!r}")
        blob = data[off:off+size]
        if zlib.crc32(blob) != expected_crc:
            raise Error(f"CRC mismatch for HKUB entry {name!r}")
        if name == b"loader" and not blob.startswith(b"MZ"):
            raise Error("HKUB loader entry lacks MZ magic")
        if name == b"payload" and not blob.startswith(b"XNUP"):
            raise Error("HKUB payload entry lacks XNUP magic")
        require_zero(data[off+size:end], "HKUB entry padding")
        names.add(name)
        at = end
    if at != len(data) or b"loader" not in names:
        raise Error("HKUB has trailing data or lacks its loader")
    return sorted(n.decode("ascii") for n in names)


@dataclass
class Boot:
    header: bytes
    parts: dict
    entries: list
    size: int
    used: int


def parse(data):
    if len(data) < PAGE or len(data) > BOOT_PARTITION or len(data) % PAGE or data[:8] != b"ANDROID!":
        raise Error("expected a page-aligned x1s Android boot image within the BOOT size")
    ks, _, rs, _, ss, _, _, page, version, _ = struct.unpack_from("<10I", data, 8)
    ds, dtbo_offset, header_size, dtb_size, _ = struct.unpack_from("<IQIIQ", data, EXT)
    if (page, version, header_size) != (PAGE, 2, HDR_V2_SIZE):
        raise Error("expected version 2, 2048-byte pages and 1660-byte header")
    if not all((ks, rs, dtb_size)):
        raise Error("missing kernel, raw HKUB ramdisk or DTB")
    header = data[:PAGE]
    require_zero(header[HDR_V2_SIZE:], "boot header padding")
    at = PAGE
    parts = {}
    for name, size in zip(ORDER, (ks, rs, ss, ds, dtb_size)):
        if name == "recovery_dtbo" and dtbo_offset != (at if size else 0):
            raise Error("invalid v2 recovery DTBO offset")
        end = aligned(at + size)
        if end > len(data):
            raise Error(f"truncated {name} or page padding")
        parts[name] = data[at:at+size]
        require_zero(data[at+size:end], f"{name} page padding")
        at = end
    if len(data) not in (at, BOOT_PARTITION):
        raise Error("unexpected trailing region (only exact image or full zero-padded BOOT is supported)")
    require_zero(data[at:], "BOOT tail (unknown footer, signature or partition data)")
    if header[ID:ID+32] != boot_id(parts):
        raise Error("v2 header ID does not match the component SHA-1/size sequence")
    kernel_header(parts["kernel"])
    if not parts["dtb"].startswith((b"\xd7\xb7\xab\x1e", b"\xd0\x0d\xfe\xed")):
        raise Error("DTB magic does not match the x1s packer")
    return Boot(header, parts, hkub_entries(parts["ramdisk"]), len(data), at)


def frozen_header(header):
    # Mask only kernel size, mkbootimg image ID, and the recovery-DTBO
    # position. parse() already requires that position to equal its layout.
    return header[:8] + header[12:ID] + header[ID+32:EXT+4] + header[EXT+12:]


def compare(base, candidate):
    if frozen_header(base.header) != frozen_header(candidate.header):
        raise Error("fixed boot header metadata or boot args changed")
    if base.parts["kernel"] == candidate.parts["kernel"]:
        raise Error("candidate does not change the U-Boot kernel")
    for name in ORDER[1:]:
        if base.parts[name] != candidate.parts[name]:
            raise Error(f"{name} differs from the known-good image")
    if base.size > base.used and candidate.size != BOOT_PARTITION:
        raise Error("candidate dropped the known-good full BOOT padding convention")
    if base.size == base.used and candidate.size != candidate.used:
        raise Error("candidate added unnecessary full BOOT padding")


def replace(base, kernel):
    header = bytearray(base.header)
    parts = {**base.parts, "kernel": pack_kernel(kernel)}
    struct.pack_into("<I", header, 8, len(kernel))
    if parts["recovery_dtbo"]:
        struct.pack_into("<Q", header, EXT+4, PAGE + sum(aligned(len(parts[n])) for n in ORDER[:3]))
    header[ID:ID+32] = boot_id(parts)
    size = PAGE + sum(aligned(len(data)) for data in parts.values())
    if size > BOOT_PARTITION:
        raise Error("candidate exceeds the x1s BOOT size")
    data = bytes(header) + b"".join(b + bytes(aligned(len(b)) - len(b)) for b in parts.values())
    return data.ljust(BOOT_PARTITION, b"\0") if base.size > base.used else data


def digest_arg(value):
    if not re.fullmatch("[0-9a-fA-F]{64}", value):
        raise argparse.ArgumentTypeError("expected SHA-256 with 64 hex digits")
    return value.lower()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="mode", required=True)
    for mode in ("verify", "replace"):
        cmd = commands.add_parser(mode, help=f"{mode} a kernel-only candidate")
        cmd.add_argument("--baseline", required=True, type=Path)
        cmd.add_argument("--baseline-sha256", required=True, type=digest_arg)
        cmd.add_argument("--candidate", required=True, type=Path,
                         help="existing candidate for verify; new regular output file for replace")
        cmd.add_argument("--u-boot", required=mode == "replace", type=Path,
                         help="built U-Boot; also bind verify to its normalized bytes when provided")
    a = p.parse_args(argv)
    try:
        base_data = read_file(a.baseline)
        if sha256(base_data) != a.baseline_sha256:
            raise Error("baseline digest did not match the known-good recorded digest")
        base = parse(base_data)
        kernel = read_file(a.u_boot) if a.u_boot else None
        candidate_data = replace(base, kernel) if a.mode == "replace" else read_file(a.candidate)
        candidate = parse(candidate_data)
        compare(base, candidate)
        if kernel is not None and pack_kernel(kernel) != candidate.parts["kernel"]:
            raise Error("candidate does not contain the supplied U-Boot build")
        if a.mode == "replace":
            # Never overwrite the recovery copy, an existing candidate, or a device.
            with a.candidate.open("xb") as f:
                f.write(candidate_data)
        print(json.dumps({
            "baseline_sha256": a.baseline_sha256,
            "candidate_sha256": sha256(candidate_data),
            "candidate_bytes": candidate.size,
            "kernel_bytes": len(candidate.parts["kernel"]),
            "kernel_sha256": sha256(candidate.parts["kernel"]),
            "same_sections_sha256": {name: sha256(candidate.parts[name]) for name in ORDER[1:]},
            "hkub_entries": candidate.entries,
            "matched_supplied_uboot": kernel is not None,
        }, sort_keys=True))
    except (Error, OSError) as exc:
        print(f"FAIL menu BOOT: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
