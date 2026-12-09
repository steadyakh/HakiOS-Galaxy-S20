#!/usr/bin/env python3
"""Read-only preflight for an S20 smoothness test package (Python 3 stdlib)."""

import argparse
import hashlib
import json
import plistlib
import re
import struct
import sys
import uuid
from pathlib import Path

JOB = "com.apple.backboardd"
ENV = {
    "RWA_PREWARM_A2",
    "RWA_PERSIST_SHADER_CACHE",
    "RWA_TRACE_A2_CACHE",
    "RWA_EAGER",
    "RWA_ASYNC_MIN",
}
MARKERS = {
    "control": (),
    "pr1-prewarm": (
        b"RWA PREWARM A2Xghfc matched nir=",
        b"RWA PREWARM A2Xghfc first draw using startup FS state",
    ),
    "pr3-persist": (
        b"RWA PERSIST CACHE mode=multifile-requested",
        b"RWA A2Xghfc compiled-cache lookup=%s key=",
    ),
}
PACE = (b"producer at %llu us: entered", b"ms cap %.2f ms")


class AuditError(Exception):
    pass


class UniqueDict(dict):
    def __setitem__(self, key, value):
        if key in self:
            raise AuditError("duplicate plist key: " + str(key))
        super().__setitem__(key, value)


def payload_path(root, relative):
    path = Path(relative)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise AuditError("expected a physical volume-relative path: " + str(relative))
    for part in path.parts:
        root = root / part
        # Target-volume symlinks may resolve to a different host file.
        if root.is_symlink():
            raise AuditError("use the physical payload path, not a symlink: " + str(root))
    return root


def plist_fields(path):
    if path.is_symlink() or not path.is_file():
        raise AuditError("expected a regular plist file: " + str(path))
    job = plistlib.loads(path.read_bytes(), dict_type=UniqueDict)
    if not isinstance(job, dict) or not isinstance(job.get("EnvironmentVariables", {}), dict):
        raise AuditError("malformed launch job: " + str(path))
    return job, job.get("EnvironmentVariables", {})


def job_audit(root, profile, expected_program):
    jobs = payload_path(root, "LaunchDaemons")
    bb_path = jobs / (JOB + ".plist")
    job, env = plist_fields(bb_path)
    args = job.get("ProgramArguments", [])
    program = job.get("Program", args[0] if isinstance(args, list) and args else None)
    if job.get("Label") != JOB or program != expected_program:
        raise AuditError(f"wrong launch label or executable in {bb_path} (expected {expected_program})")
    if job.get("StandardErrorPath") != "/dev/console":
        raise AuditError("backboardd stderr is not routed to /dev/console")
    active = {name for name in ENV if name in env and env[name] not in ("0", "1")}
    if active:
        raise AuditError("flags must be plist strings 0 or 1: " + ", ".join(sorted(active)))
    on = {name for name in ENV if env.get(name) == "1"}
    expected = {
        "control": set(),
        "pr1-prewarm": {"RWA_PREWARM_A2"},
        "pr3-persist": {"RWA_PERSIST_SHADER_CACHE", "RWA_TRACE_A2_CACHE"},
    }[profile]
    optional = {"RWA_TRACE_A2_CACHE"} if profile != "pr3-persist" else set()
    if not expected <= on or not on <= expected | optional:
        raise AuditError(f"{profile}: expected {sorted(expected)}, optional {sorted(optional)}; found {sorted(on)}")
    for path in sorted(jobs.glob("*.plist")):
        if path == bb_path:
            continue
        other, other_env = plist_fields(path)
        if other.get("Label") == JOB or ENV & other_env.keys():
            raise AuditError("duplicate backboardd or misplaced experiment flag: " + str(path))
    return {"flags": sorted(on), "job_sha256": hashlib.sha256(bb_path.read_bytes()).hexdigest()}


def macho_uuid(data):
    # Released test scripts package thin little-endian ARM64. Refuse other
    # layouts rather than searching an unrelated slice for a marker/UUID.
    if len(data) < 32:
        raise AuditError("truncated Mach-O header")
    magic, cpu, _, filetype, count, total, _, _ = struct.unpack_from("<8I", data)
    if magic != 0xFEEDFACF or cpu != 0x0100000C or filetype not in (6, 8):
        raise AuditError("expected a thin ARM64 Mach-O dylib or bundle")
    end = 32 + total
    if end > len(data) or count > total // 8:
        raise AuditError("truncated Mach-O load commands")
    at, ids = 32, []
    for _ in range(count):
        if at + 8 > end:
            raise AuditError("truncated load command header")
        cmd, size = struct.unpack_from("<2I", data, at)
        if size < 8 or size % 8 or at + size > end:
            raise AuditError("invalid load command size")
        if cmd == 0x1B:  # LC_UUID
            if size != 24:
                raise AuditError("invalid LC_UUID size")
            ids.append(uuid.UUID(bytes=data[at+8:at+24]))
        at += size
    if at != end or len(ids) != 1 or not ids[0].int:
        raise AuditError("expected exactly one nonzero LC_UUID")
    return str(ids[0])


def binary_audit(root, relative, expected_sha, markers):
    path = payload_path(root, relative)
    if not path.is_file():
        raise AuditError("payload does not exist: " + str(path))
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if sha != expected_sha:
        raise AuditError(f"payload hash mismatch for {relative}: {sha} (expected {expected_sha})")
    ident = macho_uuid(data)
    for marker in markers:
        if marker not in data:
            raise AuditError(f"{relative} missing compiled marker {marker.decode()!r}")
    return {"path": str(relative), "sha256": sha, "uuid": ident}


def sha256_arg(value):
    if not re.fullmatch("[0-9a-fA-F]{64}", value):
        raise argparse.ArgumentTypeError("expected a 64-character SHA-256")
    return value.lower()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--jobs-root", type=Path, required=True, help="Redwood volume root (staged or read back)")
    p.add_argument("--backboardd-program", default="/usr/libexec/backboardd",
                   help="expected absolute executable, from this build\'s stock job if different")
    p.add_argument("--shader-root", type=Path, help="shader payload volume root, defaults to --jobs-root")
    p.add_argument("--shader-binary", required=True, help="physical path relative to shader volume root")
    p.add_argument("--shader-sha256", required=True, type=sha256_arg, help="digest from intended link output, before packaging")
    p.add_argument("--scope", choices=("staged", "extracted"), required=True, help="what the supplied roots represent; not inferred")
    p.add_argument("--profile", choices=MARKERS, required=True)
    p.add_argument("--pacing-binary", help="PR #4 only; physical path relative to --pacing-root or --jobs-root")
    p.add_argument("--pacing-root", type=Path)
    p.add_argument("--pacing-sha256", type=sha256_arg)
    p.add_argument("--boot-args", type=Path, help="text of actual image boot args or final packing input")
    a = p.parse_args(argv)
    if not a.backboardd_program.startswith("/") or Path(a.backboardd_program).name != "backboardd":
        p.error("--backboardd-program must be the exact absolute backboardd path")
    if any((a.pacing_binary, a.pacing_root, a.pacing_sha256)):
        if a.profile != "control" or not all((a.pacing_binary, a.pacing_sha256, a.boot_args)):
            p.error("PR #4 requires the control shader profile, pacing binary and hash, and --boot-args")
    try:
        report = {"scope": a.scope, "profile": a.profile, "boot_args_checked": a.boot_args is not None}
        report.update(job_audit(a.jobs_root, a.profile, a.backboardd_program))
        markers = MARKERS[a.profile]
        if "RWA_TRACE_A2_CACHE" in report["flags"] and a.profile != "pr3-persist":
            markers += (MARKERS["pr3-persist"][1],)
        report["shader"] = binary_audit(a.shader_root or a.jobs_root, a.shader_binary, a.shader_sha256, markers)
        if a.boot_args:
            values = [token for token in a.boot_args.read_text().split()
                      if token == "rw_pacing" or token.startswith("rw_pacing=")]
            if a.pacing_binary and values != ["rw_pacing=1"]:
                raise AuditError("expected exactly one rw_pacing=1 token in the supplied boot args")
            if not a.pacing_binary and values not in ([], ["rw_pacing=0"]):
                raise AuditError("pacing must be off when PR #4 is not selected")
        if a.pacing_binary:
            report["pacing"] = binary_audit(a.pacing_root or a.jobs_root, a.pacing_binary, a.pacing_sha256, PACE)
    except (AuditError, OSError, ValueError, TypeError, IndexError, struct.error, plistlib.InvalidFileException) as exc:
        print(f"FAIL smoothness package: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
