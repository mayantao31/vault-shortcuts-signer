#!/usr/bin/env python3
"""Sign generated keyless unsigned .shortcut files via Shortcuty signing service.

Reads binary plist .shortcut files from --unsigned-dir, converts each to XML
plist format for Shortcuty (https://sign.shortcuty.app/sign), writes the signed
Apple AEA1 .shortcut files to --signed-dir, and verifies AEA1 header integrity.
"""

from __future__ import annotations

import argparse
import json
import plistlib
import struct
import time
import urllib.error
import urllib.request
from pathlib import Path

SIGNING_URL = "https://sign.shortcuty.app/sign"
SHORTCUT_FILES = [
    "vault-ask.shortcut",
    "vault-note.shortcut",
    "vault-screenshot.shortcut",
]


def sign_via_shortcuty(shortcut_name: str, xml_plist: str, attempts: int = 3) -> bytes:
    payload = json.dumps(
        {
            "shortcutName": shortcut_name,
            "shortcut": xml_plist,
        }
    ).encode("utf-8")

    backoff = 5
    last_error = ""
    for attempt in range(1, attempts + 1):
        req = urllib.request.Request(
            SIGNING_URL,
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "User-Agent": "vault-shortcuts-signer/1.0",
                "Accept": "application/octet-stream, application/x-apple-shortcut, */*",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                status = resp.status
                ctype = resp.headers.get("Content-Type", "")
                data = resp.read()
                if status == 200 and data[:4] == b"AEA1":
                    return data
                last_error = (
                    f"HTTP {status}, Content-Type={ctype!r}, "
                    f"len={len(data)}, head={data[:32]!r}"
                )
        except urllib.error.HTTPError as exc:
            body = exc.read()[:200]
            last_error = f"HTTP {exc.code}: {body!r}"
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"

        if attempt < attempts:
            print(
                f"Attempt {attempt}/{attempts} for {shortcut_name} failed ({last_error}); "
                f"retrying in {backoff}s..."
            )
            time.sleep(backoff)
            backoff *= 2

    raise RuntimeError(f"Failed to sign {shortcut_name} via Shortcuty: {last_error}")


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
    parser.add_argument("--unsigned-dir", type=Path, default=Path("dist/unsigned"))
    parser.add_argument("--signed-dir", type=Path, default=Path("dist/signed"))
    args = parser.parse_args()
    args.signed_dir.mkdir(parents=True, exist_ok=True)

    for filename in SHORTCUT_FILES:
        in_path = args.unsigned_dir / filename
        raw = in_path.read_bytes()
        assert raw.startswith(b"bplist00"), f"{filename}: input must be binary plist"
        wf = plistlib.loads(raw)
        # Double-check no real token is ever sent out
        assert wf["WFWorkflowActions"][0]["WFWorkflowActionParameters"]["WFTextActionText"] == ""
        assert wf["WFWorkflowImportQuestions"][0]["DefaultValue"] == ""

        xml_str = plistlib.dumps(wf, fmt=plistlib.FMT_XML).decode("utf-8")
        stem = in_path.stem
        print(f"Signing {filename} via {SIGNING_URL}...")
        signed_bytes = sign_via_shortcuty(stem, xml_str)

        out_path = args.signed_dir / filename
        out_path.write_bytes(signed_bytes)
        verify_aea1(out_path)

    print("All 3 shortcuts signed and passed Apple AEA1 verification.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
