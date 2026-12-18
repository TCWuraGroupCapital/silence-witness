import contextlib
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from typing import Self
from unittest import mock

import anchor

DIGEST = "ab" * 32
REPLY = bytes.fromhex("f0102233445566778899aabbccddeeff0083dfe30d2ef90c8e0b0a687474703a2f2f78")


class FakeReply:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self, _: int) -> bytes:
        return self.body


class AnchorTest(unittest.TestCase):
    def test_build_ots_layout(self) -> None:
        ots = anchor.build_ots(DIGEST, REPLY)
        self.assertTrue(ots.startswith(anchor.MAGIC + b"\x01\x08" + bytes.fromhex(DIGEST)))
        self.assertTrue(ots.endswith(REPLY))
        self.assertEqual(len(ots), len(anchor.MAGIC) + 2 + 32 + len(REPLY))

    def test_strict_validation(self) -> None:
        for bad in ("", "AB" * 32, "ab" * 31, "zz" * 32, "ab" * 32 + "\n", None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                anchor.build_ots(bad, REPLY)  # type: ignore[arg-type]
            with self.subTest(submit=bad), mock.patch("urllib.request.urlopen") as net, self.assertRaises(ValueError):
                anchor.submit(bad)  # type: ignore[arg-type]
                net.assert_not_called()
        with self.assertRaises(ValueError):
            anchor.build_ots(DIGEST, b"")

    def test_submit_posts_raw_digest_and_falls_back(self) -> None:
        calls: list[object] = []

        def fake(request: object, timeout: float) -> FakeReply:
            calls.append(request)
            if len(calls) == 1:
                raise urllib.error.URLError("down")
            return FakeReply(REPLY)

        with mock.patch("urllib.request.urlopen", fake):
            calendar, body = anchor.submit(DIGEST, ("https://one.invalid", "https://two.invalid"))
        self.assertEqual((calendar, body), ("https://two.invalid", REPLY))
        request = calls[1]
        self.assertEqual(request.full_url, "https://two.invalid/digest")  # type: ignore[attr-defined]
        self.assertEqual(request.data, bytes.fromhex(DIGEST))  # type: ignore[attr-defined]
        self.assertEqual(request.get_header("Accept"), "application/vnd.opentimestamps.v1")  # type: ignore[attr-defined]

    def test_failure_raises_and_cli_writes_nothing(self) -> None:
        with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
            with self.assertRaisesRegex(anchor.AnchorError, "no calendar accepted"):
                anchor.submit(DIGEST)
            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(anchor, "OUT_DIR", Path(tmp) / "out"):
                err = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    self.assertEqual(anchor.main([]), 1)
                self.assertIn("No proof written", err.getvalue())
                self.assertFalse((Path(tmp) / "out").exists())

    def test_dry_run_has_no_network_and_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(anchor, "OUT_DIR", Path(tmp) / "out"):
            with mock.patch("urllib.request.urlopen") as net, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(anchor.main(["--dry-run"]), 0)
            net.assert_not_called()
            self.assertFalse((Path(tmp) / "out").exists())

    def test_checkpoint_hash_matches_exported_data(self) -> None:
        text = (Path(anchor.__file__).parent / "results_data.js").read_text(encoding="utf-8")
        data = json.loads(text.split("=", 1)[1].rsplit(";", 1)[0])
        self.assertEqual(anchor.checkpoint_hash(), data["demo_ledger"]["checkpoint"]["checkpoint_hash"])

    def test_bitcoin_height_detection(self) -> None:
        pending = anchor.build_ots(DIGEST, REPLY)
        self.assertIsNone(anchor.bitcoin_height(pending))
        confirmed = pending + anchor.BITCOIN_TAG + b"\x03" + bytes([0xB4, 0xDD, 0x30])
        self.assertEqual(anchor.bitcoin_height(confirmed), 0x34 | (0x5D << 7) | (0x30 << 14))


if __name__ == "__main__":
    unittest.main()
