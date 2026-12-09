#!/usr/bin/env python3
"""Build and verify a new buttons-only x1s U-Boot menu BOOT; never flash a device."""
import argparse
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys


HERE = Path(__file__).resolve().parent
AUDIT = HERE / "menu-boot.py"
UEFI_REV = "1c6522893266157506c767e2ca427053ed3634a8"


def audit_module():
    spec = importlib.util.spec_from_file_location("menu_boot_audit", AUDIT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def check_baseline(audit, path, wanted):
    data = audit.read_file(path)
    if audit.sha256(data) != wanted:
        raise audit.Error("the baseline digest is not the recorded known-good digest")
    boot = audit.parse(data)
    if not all(marker in boot.parts["kernel"] for marker in (b"U-Boot", b"x1smenu")):
        raise audit.Error("the baseline does not identify itself as the existing x1s U-Boot menu")
    if "payload" not in boot.entries:
        raise audit.Error("the baseline lacks the local embedded XNUP payload")
    return boot


def prepare(audit, args):
    args.baseline = args.baseline.resolve(strict=True)
    args.uefi = args.uefi.resolve(strict=True)
    # Keep the final entry opaque so an existing dangling symlink is also rejected.
    args.candidate = args.candidate.parent.resolve(strict=True) / args.candidate.name
    if os.path.lexists(args.candidate):
        raise audit.Error("the output already exists; choose a new candidate file")
    if os.path.lexists(args.work_dir):
        raise audit.Error("U_BOOT work directory must not exist (fresh overlay required)")
    args.work_dir = args.work_dir.parent.resolve(strict=True) / args.work_dir.name
    if args.work_dir == args.candidate:
        raise audit.Error("the work directory and candidate must be different paths")
    env_file = HERE / "u-boot/files/board/samsung/exynos-mobile/hakios-x1s.env"
    if any(line.startswith("x1s_menu_touch=") and line != "x1s_menu_touch=0"
           for line in env_file.read_text().splitlines()):
        raise audit.Error("this first-test wrapper requires menu touch to be off")
    if not args.uefi.joinpath("u-boot", "BASE").is_file():
        raise audit.Error("UEFI checkout has no u-boot/BASE")
    check_baseline(audit, args.baseline, args.baseline_sha256)
    head = subprocess.check_output(
        ["git", "-C", str(args.uefi), "rev-parse", "HEAD"], text=True
    ).strip()
    if head != args.uefi_rev:
        raise audit.Error(f"UEFI revision is {head}, expected {args.uefi_rev}")
    flags = subprocess.check_output(
        ["git", "-C", str(args.uefi), "status", "--porcelain", "--untracked-files=all", "--", "u-boot"],
        text=True,
    )
    if flags.strip():
        raise audit.Error("local changes in the UEFI u-boot overlay; use the pristine known-good checkout")
    if not shutil.which(args.cross_compile + "gcc"):
        raise audit.Error(f"missing target compiler: {args.cross_compile}gcc")
    env = dict(os.environ, HAKIOS_UEFI=str(args.uefi), U_BOOT=str(args.work_dir),
               CROSS_COMPILE=args.cross_compile)
    subprocess.run(["bash", str(HERE / "u-boot" / "build.sh")], env=env, check=True)
    kernel = args.work_dir / "build" / "u-boot.bin"
    if b"x1sbootlog" not in audit.read_file(kernel):
        raise audit.Error("built U-Boot does not contain the new menu log viewer")
    cmd = [
        "--baseline", str(args.baseline), "--baseline-sha256", args.baseline_sha256,
        "--candidate", str(args.candidate), "--u-boot", str(kernel),
    ]
    subprocess.run([sys.executable, str(AUDIT), "replace", *cmd], check=True)
    subprocess.run([sys.executable, str(AUDIT), "verify", *cmd], check=True)
    print("Host verification passed. Nothing was flashed. Verify the candidate digest before using the existing recovery workflow.")
    return 0


def main(argv=None):
    audit = audit_module()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", required=True, type=Path, help="raw last successful BOOT file")
    p.add_argument("--baseline-sha256", required=True, type=audit.digest_arg)
    p.add_argument("--uefi", required=True, type=Path, help="existing local HakiOS UEFI checkout")
    p.add_argument("--uefi-rev", default=UEFI_REV, help="override only with the exact revision used by the baseline")
    p.add_argument("--work-dir", required=True, type=Path, help="new U-Boot source/output directory")
    p.add_argument("--candidate", required=True, type=Path, help="new output BOOT file")
    p.add_argument("--cross-compile", default=os.environ.get("CROSS_COMPILE", "aarch64-linux-gnu-"))
    try:
        return prepare(audit, p.parse_args(argv))
    except (audit.Error, OSError, subprocess.CalledProcessError) as e:
        print(f"FAIL prepare menu BOOT: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
