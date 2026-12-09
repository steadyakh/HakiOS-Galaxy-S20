#!/usr/bin/env python3
"""Offline SM-G981B Wi-Fi preflight; no phone access or configuration changes."""

import argparse
from pathlib import Path
import re
import struct
import sys

MAX_DTB = 4 * 1024 * 1024
PCI0 = {
    "elbi": (0x133B0000, 0x1000), "phy": (0x133E0000, 0x1000),
    "sysreg": (0x13021044, 0x10), "dbi": (0x133F0000, 0x1000),
    "pcs": (0x133D0000, 0x1FC), "config": (0x11FFE000, 0x2000),
}
PINS = {
    "pcie0_clkreq": (0x13040000, "gpf0-0"),
    "pcie0_perst": (0x13040000, "gpf0-1"),
    "cfg_wlanen": (0x10730000, "gpb0-4"),
    "wlan_host_wake": (0x15850000, "gpa0-7"),
}


def cells(data):
    if len(data) % 4:
        raise ValueError("invalid cell length")
    return [item[0] for item in struct.iter_unpack(">I", data)]


def strings(data):
    if not data:
        return []
    if data[-1] != 0:
        raise ValueError("unterminated FDT string property")
    return data[:-1].decode("ascii").split("\0")


def read_fdt(data):
    # Parse the structure and strings blocks of a single v17 DTB.
    if len(data) < 40:
        raise ValueError("truncated FDT header")
    magic, total, off, string_at, _, version, compatible, _, nstrings, nstruct = (
        struct.unpack_from(">10I", data)
    )
    limit = off + nstruct
    string_end = string_at + nstrings
    if (magic != 0xD00DFEED or version < 17 or compatible > 17 or
            total != len(data) or not 40 <= off < limit <= string_at <= string_end <= total or
            off % 4 or nstruct % 4):
        raise ValueError("expected one complete flattened DTB, not a DTBO container or concatenated image")

    def string(offset, end):
        if not offset < end:
            raise ValueError("invalid FDT string offset")
        tail = data.find(b"\0", offset, end)
        if tail < 0:
            raise ValueError("unterminated FDT name")
        return data[offset:tail].decode("ascii"), tail + 1

    stack, nodes = [], {}
    while off + 4 <= limit:
        token = struct.unpack_from(">I", data, off)[0]
        off += 4
        if token == 1:
            name, off = string(off, limit)
            if "/" in name or bool(name) != bool(stack) or (not stack and nodes):
                raise ValueError("invalid node name")
            off = (off + 3) & ~3
            stack.append(name)
            path = "/".join(stack) or "/"
            if path in nodes:
                raise ValueError("duplicate FDT node")
            nodes[path] = {}
        elif token == 2 and stack:
            stack.pop()
        elif token == 3 and stack and off + 8 <= limit:
            size, key = struct.unpack_from(">II", data, off)
            off += 8
            if key >= nstrings or off + size > limit:
                raise ValueError("invalid FDT property bounds")
            prop, _ = string(string_at + key, string_end)
            props = nodes["/".join(stack) or "/"]
            if prop in props:
                raise ValueError("duplicate FDT property")
            props[prop] = data[off:off + size]
            off = (off + size + 3) & ~3
        elif token == 4:
            continue
        elif token == 9 and not stack and "/" in nodes:
            return nodes
        else:
            raise ValueError("unexpected FDT token")
    raise ValueError("missing FDT end token")


def check(dt):
    issues = []

    def need(ok, label):
        print(("OK   " if ok else "BLOCK") + " " + label)
        if not ok:
            issues.append(label)

    def prop(node, name, decode=cells):
        return decode(node.get(name, b""))

    root = dt["/"]
    model = " ".join(prop(root, "model", strings) + prop(root, "compatible", strings))
    need(bool(re.search(r"(?<![a-z0-9])(?:x1s|sm-g981b|galaxy s20 5g)(?![a-z0-9+])", model, re.I))
         and not re.search(r"x1slte|y2s|g986|z3s|g988", model, re.I),
         "live stock DT identifies the SM-G981B/x1s board (not x1slte or a sibling)")

    candidates = [p for p in dt if p.rsplit("/", 1)[-1].lower() == "pcie@133b0000"]
    need(len(candidates) == 1, "one PCIe0 controller at 0x133b0000")
    ctrl = dt[candidates[0]] if len(candidates) == 1 else {}
    need("samsung,exynos-pcie" in prop(ctrl, "compatible", strings) and
         prop(ctrl, "ch-num") == [0] and prop(ctrl, "num-lanes") == [1],
         "Samsung host-v0, channel 0, one lane")
    need(prop(ctrl, "status", strings) in (["okay"], ["ok"]) or
         bool(ctrl and "status" not in ctrl),
         "PCIe0 enabled after applying the matching stock overlay")
    names = prop(ctrl, "reg-names", strings)
    reg = prop(ctrl, "reg")
    resources = ({name: ((reg[i * 3] << 32) | reg[i * 3 + 1], reg[i * 3 + 2])
                  for i, name in enumerate(names)}
                 if len(names) == len(set(names)) and len(reg) == 3 * len(names) else {})
    for name, expected in PCI0.items():
        need(resources.get(name) == expected,
             f"{name} window is {expected[0]:#010x}+{expected[1]:#x}")
    need(prop(ctrl, "ranges") == [0x82000000, 0, 0x11000000, 0, 0x11000000, 0, 0xFF0000],
         "PCIe0 memory aperture matches the reference")
    need(prop(ctrl, "interrupts") == [0, 0x13A, 4], "PCIe0 interrupt tuple matches")
    need(prop(ctrl, "pmu-offset") == [0x718], "PCIe0 PHY isolation offset matches")
    need(prop(ctrl, "ep-device-type") == [1] and prop(ctrl, "max-link-speed") == [1],
         "stock overlay requests Broadcom endpoint (type 1) at Gen1")

    wifi = [n for n in dt.values() if "samsung,brcm-wlan" in prop(n, "compatible", strings)]
    need(len(wifi) == 1 and prop(wifi[0], "status", strings) in ([], ["okay"], ["ok"]),
         "one enabled Samsung Broadcom WLAN node after overlay")
    refs = (set(prop(ctrl, "pinctrl-0")) | set(prop(wifi[0], "pinctrl-0"))
            if len(wifi) == 1 else set(prop(ctrl, "pinctrl-0")))
    for name, (bank, expected) in PINS.items():
        path_suffix = f"/pinctrl@{bank:x}/{name}"
        entries = [n for path, n in dt.items() if path.lower().endswith(path_suffix)]
        need(len(entries) == 1 and prop(entries[0], "samsung,pins", strings) == [expected] and
             any(c in refs and c not in (0, 0xFFFFFFFF)
                 for field in ("phandle", "linux,phandle") for c in prop(entries[0], field)),
             f"overlay references the expected {name} pin ({expected})")
    return issues


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dtb", help="one exact, merged stock SM-G981B DTB; '-' reads stdin")
    parser.add_argument("--fw-dir", type=Path, help="optional local /redwood/fw staging directory")
    parser.add_argument("--nvram", choices=("semco", "murata"),
                        help="module identified on this phone; do not guess from the donor")
    parser.add_argument("--emit-link-profile", type=Path,
                        help="create a new local link-only header only after a clean preflight")
    args = parser.parse_args(argv)
    if bool(args.fw_dir) != bool(args.nvram):
        parser.error("--fw-dir and --nvram must be supplied together")
    try:
        if args.dtb == "-":
            data = sys.stdin.buffer.read(MAX_DTB + 1)
        else:
            with open(args.dtb, "rb") as f:
                data = f.read(MAX_DTB + 1)
        if len(data) > MAX_DTB:
            raise ValueError("DTB exceeds size limit")
        issues = check(read_fdt(data))
        if args.fw_dir:
            for name in ("bcm4375-sta.bin", "bcm4375-clm.blob",
                         f"bcm4375-nvram-{args.nvram}.txt"):
                path = args.fw_dir / name
                ok = path.is_file() and path.stat().st_size > 0
                print(("OK   " if ok else "BLOCK") + " staged " + name)
                if not ok:
                    issues.append(name)
        else:
            print("SKIP local firmware staging (DT-only mode)")
    except (OSError, ValueError) as error:
        print(f"BLOCK unable to check inputs: {error}", file=sys.stderr)
        return 2
    if issues:
        print("Wi-Fi preflight blocked; no port or phone action performed.")
        return 1
    if args.emit_link_profile:
        # This is a local attestation of the checked wiring, not a hardware identity
        # token. Exclusive create: never replace an existing profile silently.
        try:
            with args.emit_link_profile.open("x", encoding="ascii") as profile:
                profile.write("/* Generated by wifi-preflight.py for a checked SM-G981B stock DT. */\n"
                              "#define REDWOOD_X1S_WIFI_PROFILE_V1 1\n")
        except OSError as error:
            print(f"BLOCK unable to create link profile: {error}", file=sys.stderr)
            return 2
        print("Created local link profile; this does not enable the runtime boot flag.")
    print("Inputs match the checked assumptions. No link, DMA, firmware, or iOS network test performed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
