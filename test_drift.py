"""Tests for model-bound checkpoints, matched-FA sweep, and extended-hours clinic study."""
from __future__ import annotations

import copy
import hashlib
import random
import unittest

from drift import (
    BUDGETS,
    circadian_profiles,
    extended_hours_summary,
    simulate_extended_site,
    summarize,
)
from experiment import TOTAL, build_demo_ledger
from ledger import GENESIS, append, build_checkpoint, model_digest, verify_checkpoint

KEY = b"local-test-hmac-key"


def _chains() -> dict[str, list[dict[str, object]]]:
    c1: list[dict[str, object]] = []
    c2: list[dict[str, object]] = []
    append(c1, KEY, "srv-1", 10)
    append(c2, KEY, "lap-1", 11)
    return {"srv-1": c1, "lap-1": c2}


class CheckpointTests(unittest.TestCase):
    def test_model_digest_canonical_and_rejects_bad_inputs(self) -> None:
        a = model_digest({"b": 2, "a": 1})
        b = model_digest({"a": 1, "b": 2})
        self.assertEqual(a, b)
        self.assertEqual(a, hashlib.sha256(b'{"a":1,"b":2}').hexdigest())
        self.assertNotEqual(a, model_digest({"a": 1, "b": 3}))
        bad_inputs: list[object] = [
            {}, "not-a-dict", [], {"x": 1.0}, {"x": [2.5]}, {"x": float("nan")}, {"x": float("inf")},
        ]
        for bad in bad_inputs:
            with self.assertRaises(ValueError):
                model_digest(bad)  # type: ignore[arg-type]

    def test_checkpoint_build_verify_and_tamper_detection(self) -> None:
        chains = _chains()
        mh = model_digest({"thresholds_milli": {"srv-1": 4500}})
        cp0 = build_checkpoint(chains, KEY, epoch=0, model_hash=mh)
        self.assertEqual(cp0["tree_size"], 2)
        self.assertEqual(cp0["prev_checkpoint"], GENESIS)
        self.assertTrue(verify_checkpoint(cp0, KEY, expected_prev=GENESIS, expected_model_hash=mh))
        cp1 = build_checkpoint(chains, KEY, epoch=1, model_hash=mh, prev_checkpoint=cp0["checkpoint_hash"])
        self.assertTrue(verify_checkpoint(cp1, KEY, expected_prev=cp0["checkpoint_hash"]))
        self.assertFalse(verify_checkpoint(cp1, KEY, expected_prev=GENESIS))
        self.assertFalse(verify_checkpoint(cp0, KEY, expected_model_hash="0" * 64))
        self.assertFalse(verify_checkpoint(cp0, b"wrong-key"))

        for field, value in (
            ("tree_size", 3),
            ("epoch", 9),
            ("model_hash", "f" * 64),
            ("root", "a" * 64),
            ("mac", "0" * 64),
            ("checkpoint_hash", "b" * 64),
        ):
            bad = copy.deepcopy(cp0)
            bad[field] = value
            self.assertFalse(verify_checkpoint(bad, KEY), f"tampered {field} should fail")

        # Malformed types must return False, never raise.
        for bad_cp in ("x", None, {}, {**cp0, "extra": 1}, {**cp0, "tree_size": 0}, {**cp0, "epoch": True}):
            self.assertFalse(verify_checkpoint(bad_cp, KEY))

        # Invalid arguments to build_checkpoint raise ValueError.
        for kwargs in (
            {"key": b""},
            {"epoch": -1},
            {"epoch": True},
            {"model_hash": "not-hex"},
            {"prev_checkpoint": "ZZ" * 32},
        ):
            params: dict[str, object] = {
                "chains": chains, "key": KEY, "epoch": 0, "model_hash": mh, **kwargs,
            }
            with self.assertRaises(ValueError):
                build_checkpoint(**params)  # type: ignore[arg-type]

    def test_demo_ledger_includes_verified_model_checkpoint(self) -> None:
        demo = build_demo_ledger()
        cp = demo["checkpoint"]
        mp = demo["model_params"]
        self.assertEqual(cp["tree_size"], 5)
        self.assertEqual(cp["root"], demo["root"])
        self.assertEqual(cp["model_hash"], model_digest(mp))
        self.assertTrue(all(len(v) == 64 for v in mp["buckets"].values()))
        self.assertTrue(verify_checkpoint(cp, b"local-sim-hmac-2026", expected_model_hash=cp["model_hash"]))


class DriftTests(unittest.TestCase):
    def test_extended_site_has_saturday_and_late_tuesday_reception_activity(self) -> None:
        devs, router = simulate_extended_site(random.Random(0))
        self.assertEqual(len(router), TOTAL)
        rec = devs[1]
        # Tuesday (day 1) 19:00 = slot (24 + 19) * 6; Saturday (day 5) 10:00 = slot (120 + 10) * 6.
        tue_late = sum(rec[(w * 7 * 24 + 24 + 19) * 6] for w in range(16))
        sat_morn = sum(rec[(w * 7 * 24 + 120 + 10) * 6] for w in range(16))
        sun_noon = sum(rec[(w * 7 * 24 + 144 + 12) * 6] for w in range(16))
        self.assertGreater(tue_late, 10)
        self.assertGreater(sat_morn, 10)
        self.assertEqual(sun_noon, 0)

    def test_circadian_profile_shapes_and_bounds(self) -> None:
        prof = circadian_profiles(seed=0)
        self.assertEqual(len(prof["days"]), 7)
        for schedule in ("standard", "extended"):
            for role in ("server", "reception", "laptop"):
                entry = prof[schedule][role]
                self.assertEqual(len(entry["surprise"]), 7)
                self.assertTrue(all(len(row) == 24 for row in entry["surprise"]))
                self.assertTrue(all(0.0 < p < 1.0 for row in entry["p_beat"] for p in row))
        # Extended clinic reception should have higher Saturday 10:00 surprise than standard clinic.
        self.assertGreater(
            prof["extended"]["reception"]["surprise"][5][10],
            prof["standard"]["reception"]["surprise"][5][10] * 3,
        )

    def test_summarize_and_validation(self) -> None:
        data = summarize(num_runs=2)
        self.assertEqual(data["budgets"], list(BUDGETS))
        self.assertEqual(len(data["budget_sweep"]["router"]["learned"]), len(BUDGETS))
        self.assertEqual(extended_hours_summary(1)["paired_fa_learned_vs_role"]["t_stat"], None)
        for bad in (0, -1, True):
            with self.assertRaises(ValueError):
                summarize(bad)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
