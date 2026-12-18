"""Anchor the demo checkpoint hash with OpenTimestamps public calendars.

Only the 32-byte digest of synthetic data is sent. No wallet, fee or Bitcoin
transaction is made by this project: calendars aggregate digests into Bitcoin
transactions over the following hours, so a fresh proof is pending until upgraded.
"""

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

CALENDARS = (
    "https://a.pool.opentimestamps.org",
    "https://b.pool.opentimestamps.org",
    "https://alice.btc.calendar.opentimestamps.org",
)
MAGIC = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94"
OP_SHA256 = b"\x08"
BITCOIN_TAG = bytes.fromhex("0588960d73d71901")
PENDING = "pending Bitcoin confirmation"
HEX64 = re.compile(r"[0-9a-f]{64}")
HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "anchor"


class AnchorError(Exception):
    pass


def _digest(digest_hex: str) -> bytes:
    if not isinstance(digest_hex, str) or not HEX64.fullmatch(digest_hex):
        raise ValueError("digest must be 64 lowercase hex characters")
    return bytes.fromhex(digest_hex)


def submit(digest_hex: str, calendars: tuple[str, ...] = CALENDARS, timeout: float = 15.0) -> tuple[str, bytes]:
    """POST the raw digest to each calendar in turn; return (calendar, response) of the first that answers."""
    raw = _digest(digest_hex)
    failures: list[str] = []
    for calendar in calendars:
        request = urllib.request.Request(
            f"{calendar.rstrip('/')}/digest",
            data=raw,
            headers={
                "Accept": "application/vnd.opentimestamps.v1",
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "ots-anchor-client/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as reply:
                body: bytes = reply.read(65536)
        except (OSError, urllib.error.URLError) as error:
            failures.append(f"{calendar}: {error}")
            continue
        if body:
            return calendar, body
        failures.append(f"{calendar}: empty response")
    raise AnchorError("no calendar accepted the digest: " + "; ".join(failures))


def build_ots(digest_hex: str, calendar_response: bytes) -> bytes:
    """Wrap one calendar's serialized timestamp into a detached .ots proof for the SHA-256 digest."""
    if not isinstance(calendar_response, bytes) or not calendar_response:
        raise ValueError("calendar response must be non-empty bytes")
    return MAGIC + b"\x01" + OP_SHA256 + _digest(digest_hex) + calendar_response


def bitcoin_height(ots: bytes) -> int | None:
    """Height from the first Bitcoin attestation in a proof, or None while it is still pending."""
    at = ots.find(BITCOIN_TAG)
    if at < 0:
        return None
    pos = at + len(BITCOIN_TAG)

    def varuint() -> int:
        nonlocal pos
        value = shift = 0
        while True:
            byte = ots[pos]
            pos += 1
            value |= (byte & 0x7F) << shift
            if not byte & 0x80:
                return value
            shift += 7

    try:
        varuint()  # payload length
        return varuint()
    except IndexError:
        return None


def checkpoint_hash() -> str:
    from experiment import build_demo_ledger

    return str(build_demo_ledger()["checkpoint"]["checkpoint_hash"])


def export_js(record_path: Path, ots_path: Path, target: Path) -> None:
    """Write anchor_data.js from anchor.json, refreshing status from the .ots file."""
    record = json.loads(record_path.read_text(encoding="utf-8"))
    height = bitcoin_height(ots_path.read_bytes())
    record["bitcoin_height"] = height
    record["status"] = PENDING if height is None else f"confirmed in Bitcoin block {height}"
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    target.write_text(
        f"window.ANCHOR_DATA = {json.dumps(record, indent=2, allow_nan=False)};\n",
        encoding="utf-8",
        newline="\n",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="do everything except the network call")
    parser.add_argument("--refresh", action="store_true", help="re-read anchor/checkpoint.ots (after `ots upgrade`) and rewrite anchor_data.js")
    args = parser.parse_args(argv)
    ots_path, record_path = OUT_DIR / "checkpoint.ots", OUT_DIR / "anchor.json"
    js_path = HERE / "anchor_data.js"
    if args.refresh:
        export_js(record_path, ots_path, js_path)
        print(f"refreshed {js_path.name}: {json.loads(record_path.read_text(encoding='utf-8'))['status']}")
        return 0
    digest = checkpoint_hash()
    print(f"checkpoint_hash {digest}")
    if args.dry_run:
        print(f"dry run: would POST 32 bytes to {CALENDARS[0]}/digest (and fall back to {len(CALENDARS) - 1} others); nothing written")
        return 0
    try:
        calendar, reply = submit(digest)
    except AnchorError as error:
        print(f"error: {error}\nNo proof written. Check your connection and retry.", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(exist_ok=True)
    ots_path.write_bytes(build_ots(digest, reply))
    record: dict[str, Any] = {
        "checkpoint_hash": digest,
        "calendar": calendar,
        "submitted_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": PENDING,
        "bitcoin_height": None,
        "proof_file": "anchor/checkpoint.ots",
        "upgrade_command": "ots upgrade anchor/checkpoint.ots && python anchor.py --refresh",
        "verify_command": "ots verify anchor/checkpoint.ots",
    }
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    export_js(record_path, ots_path, js_path)
    print(f"accepted by {calendar} at {record['submitted_utc']}\nwrote {ots_path}, {record_path}, {js_path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
