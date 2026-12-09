#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the stock x1s speaker topology using an exported Linux device-tree directory."""

import argparse
import re
import struct
import sys
from pathlib import Path


class WrongTree(Exception):
    """Expected x1s topology was not confirmed."""


def require(ok, detail):
    if not ok:
        raise WrongTree(detail)


def read_prop(node, name, *, optional=False):
    try:
        return (node / name).read_bytes()
    except FileNotFoundError:
        if optional:
            return None
        raise


def strings(node, name, *, optional=False):
    b = read_prop(node, name, optional=optional)
    if b is None:
        return ()
    require(b.endswith(b"\0"), f"{node.name}/{name}: not a Device Tree string")
    return tuple(part.decode("ascii") for part in b[:-1].split(b"\0"))


def cells(node, name, *, optional=False):
    b = read_prop(node, name, optional=optional)
    if b is None:
        return ()
    require(b and len(b) % 4 == 0, f"{node.name}/{name}: not a Device Tree cell array")
    return struct.unpack(f">{len(b) // 4}I", b)


def handle(node):
    values = [cells(node, p, optional=True) for p in ("phandle", "linux,phandle")]
    values = [v for v in values if v]
    name = node.name
    require(values and all(v == values[0] for v in values), f"{name}: missing/conflicting phandle")
    value = values[0]
    require(len(value) == 1 and 0 < value[0] < 0xffffffff, f"{name}: invalid phandle")
    return value[0]


def verify(root):
    require(root.is_dir(), "expected a device-tree directory")
    # Do not print full model strings, firmware data, serial numbers or the tree.
    identity = strings(root, "model", optional=True) + strings(root, "compatible", optional=True)
    require(any(re.search(r"(?<![\w-])(?:x1s|sm-g981b)(?![\w-])", s, re.I)
                for s in identity), "not an identified SM-G981B/x1s; use the merged Android tree")
    candidates = {}
    for prop in root.rglob("compatible"):
        name = prop.parent.name
        if name in ("abox-uaif@18c50520", "cs35l41@40", "cs35l41@41", "sound"):
            candidates.setdefault(name, []).append(prop.parent)

    def get(name, compat):
        found = [node for node in candidates.get(name, ())
                 if compat in strings(node, "compatible")]
        require(len(found) == 1, f"expected one {name} ({compat}), found {len(found)}")
        node = found[0]
        # Device-tree ancestors only, never the host directory above the export.
        rel = node.relative_to(root)
        for ancestor in (rel, *rel.parents):
            obj = root / ancestor
            status = strings(obj, "status", optional=True)
            require(not status or status in (("ok",), ("okay",)), f"{obj.name}: not enabled")
        return node

    uaif = get("abox-uaif@18c50520", "samsung,abox-uaif")
    require(cells(uaif, "samsung,id") == (2,), "ABOX interface is not UAIF2")
    require("samsung,abox" in strings(uaif.parent, "compatible"), "UAIF2 parent is not ABOX")

    bottom = get("cs35l41@40", "cirrus,cs35l41")
    receiver = get("cs35l41@41", "cirrus,cs35l41")
    require(bottom.parent == receiver.parent, "amplifiers are not on the same controller")
    bus = bottom.parent
    require(bus.name == "hsi2c@10680000" and
            "samsung,exynos5-hsi2c" in strings(bus, "compatible") and
            cells(bus, "reg") == (0, 0x10680000, 0x1000),
            "speaker bus is not Exynos990 HSI2C31")
    require(cells(bottom, "reg") == (0x40,) and cells(receiver, "reg") == (0x41,),
            "speaker I2C addresses do not match the x1s overlay")
    require(strings(bottom, "cirrus,dsp-part-name") == ("cs35l40-bot",) and
            strings(receiver, "cirrus,dsp-part-name") == ("cs35l40-rcv",),
            "bottom/receiver metadata does not match the x1s overlay")
    require(cells(bottom.parent, "clock-frequency") == (400_000,),
            "speaker bus clock is not the expected 400 kHz")
    require(cells(uaif, "#sound-dai-cells") == (0,) and
            cells(bottom, "#sound-dai-cells") == cells(receiver, "#sound-dai-cells") == (1,),
            "unexpected DAI phandle widths")
    cpu, left, right = map(handle, (uaif, receiver, bottom))
    require(len({cpu, left, right}) == 3, "sound graph phandles are not distinct")

    link = get("sound", "samsung,picasso-prince") / "uaif2"
    for node in (link, link / "cpu", link / "codec"):
        status = strings(node, "status", optional=True)
        require(not status or status in (("ok",), ("okay",)), f"{node.name}: not enabled")
    require(strings(link, "format") == ("dsp_a",), "speaker link is not DSP_A")
    require(cells(link / "cpu", "sound-dai") == (cpu,), "speaker link does not target ABOX UAIF2")
    require(cells(link / "codec", "sound-dai") == (left, 0, right, 0),
            "speaker link does not target both CS35L41s in the reference order")
    return bottom.parent.relative_to(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="local copy of Android /sys/firmware/devicetree/base")
    args = parser.parse_args()
    try:
        bus = verify(args.tree.resolve(strict=True))
    except (OSError, ValueError, WrongTree) as error:
        # Show useful property/errno without publishing a private host file path.
        if isinstance(error, OSError):
            prop = Path(error.filename).name if error.filename else ""
            error = f"cannot read {prop or 'tree'} ({error.strerror})"
        elif isinstance(error, UnicodeError):
            error = "non-ASCII Device Tree property"
        print(f"x1s audio: topology NOT confirmed: {error}", file=sys.stderr)
        return 1
    print("x1s audio: DT topology confirmed: ABOX UAIF2 / DSP_A -> CS35L41 0x40 bottom + 0x41 receiver")
    print(f"x1s audio: amp controller /{bus}; DT evidence only, not a playback test")
    return 0


if __name__ == "__main__":
    sys.exit(main())
