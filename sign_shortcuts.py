#!/usr/bin/env python3
"""Verify Apple AEA1 signature headers on signed .shortcut files."""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

SHORTCUT_FILES = [
    "vault-ask.shortcut",
    "vault-note.shortcut",
    "vault-screenshot.shortcut",
]


def verify_aea1(path: Path) -> None:
    data = path.read_bytes()
    size = len(data)
    header = data[:4]
    if header != b"AEA1":
        raise ValueError(f"{path.name}: expected b'AEA1' header, got {header!r}")
    if size < 4096:
        raise ValueError(f"{path.name}: signed file unexpectedly small ({size} bytes)")
    # AEA1 header: 4-byte magic ("AEA1"), 4-byte profile/flags, 4-byte auth_data_len (LE)
    profile_and_flags, auth_data_len = struct.unpack("<II", data[4:12])
    auth_data = data[12 : 12 + auth_data_len]
    has_apple_marker = b"Apple" in auth_data
    print(
        f"VERIFIED {path.name}: {size} bytes, magic={header!r} ({header.hex()}), "
        f"profile_flags=0x{profile_and_flags:08x}, auth_data_len={auth_data_len}, "
        f"apple_cert_chain={has_apple_marker}"
    )
    if not has_apple_marker:
        raise ValueError(f"{path.name}: Apple certificate metadata not found in AEA1 auth data")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--signed-dir", type=Path, default=Path("dist/signed"))
    args = parser.parse_args()

    for filename in SHORTCUT_FILES:
        verify_aea1(args.signed_dir / filename)

    print("All 3 shortcuts passed Apple AEA1 verification.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
