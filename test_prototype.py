"""Contract and regression tests for the Silence Witness simulation."""
import copy
import hashlib
import hmac
import json
import unittest

from detector import (
    QuietModel,
    calibrate,
    calibrate_peaks,
    episodes,
    opening_hours_weight,
    peak_episodes,
    peaks,
    role_weight,
    silence_scores,
    timeout_weight,
)
from experiment import build_demo_ledger, run, summarize
from ledger import (
    GENESIS,
    append,
    inclusion_proof,
    merkle_root,
    seal,
    verify,
    verify_proof,
)

KEY = b"local-test-hmac-key"


def make_chain(n: int = 5, device: str = "server-1") -> list[dict]:
    chain: list[dict] = []
    for slot in range(n):
        append(chain, KEY, device, slot)
    return chain


def rfc9162_mth(leaves: list[str]) -> bytes:
    """Reference recursive RFC 6962 / RFC 9162 Section 2.1 Merkle Tree Hash for n >= 1."""
    n = len(leaves)
    if n == 1:
        return hashlib.sha256(b"\x00" + bytes.fromhex(leaves[0])).digest()
    k = 1 << ((n - 1).bit_length() - 1)  # largest power of 2 strictly less than n
    return hashlib.sha256(b"\x01" + rfc9162_mth(leaves[:k]) + rfc9162_mth(leaves[k:])).digest()


def _sign_record(device: str, seq: int, slot: int, prev: str, key: bytes = KEY) -> dict:
    body = {"device": device, "seq": seq, "slot": slot, "prev": prev}
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    digest = hashlib.sha256(encoded).hexdigest()
    mac = hmac.new(key, digest.encode("ascii"), hashlib.sha256).hexdigest()
    return {**body, "hash": digest, "mac": mac}


class LedgerTests(unittest.TestCase):
    def test_intact_and_empty_chains_verify(self) -> None:
        self.assertTrue(verify([], KEY))
        self.assertTrue(verify(make_chain(), KEY))
        self.assertTrue(verify(make_chain(device="srv-1"), KEY, expected_device="srv-1"))
        self.assertFalse(verify(make_chain(device="srv-1"), KEY, expected_device="srv-2"))
        self.assertFalse(verify(make_chain(), KEY, expected_device=""))
        self.assertFalse(verify([], b""))
        # Non-ASCII device names use UTF-8 canonical JSON (matching JS JSON.stringify).
        utf8_chain: list[dict] = []
        append(utf8_chain, KEY, "caf\u00e9-1", 0)
        self.assertTrue(verify(utf8_chain, KEY, expected_device="caf\u00e9-1"))
        expected = hashlib.sha256(
            f'{{"device":"caf\u00e9-1","prev":"{GENESIS}","seq":0,"slot":0}}'.encode()
        ).hexdigest()
        self.assertEqual(utf8_chain[0]["hash"], expected)

    def test_tampering_and_wrong_key_fail(self) -> None:
        edited = make_chain()
        edited[2]["slot"] = 99
        deleted = make_chain()
        del deleted[2]
        swapped = make_chain()
        swapped[1], swapped[2] = swapped[2], swapped[1]
        forged_mac = make_chain()
        forged_mac[2]["mac"] = "0" * 64
        missing = make_chain()
        del missing[2]["mac"]
        extra = make_chain()
        extra[1]["extra"] = 1
        spliced = make_chain()
        spliced[2] = make_chain(device="server-2")[2]
        upper_hash = make_chain()
        upper_hash[0]["hash"] = upper_hash[0]["hash"].upper()
        for bad in (edited, deleted, swapped, forged_mac, missing, extra, spliced, upper_hash):
            self.assertFalse(verify(bad, KEY))
        self.assertFalse(verify(make_chain(), b"other-key"))

    def test_verify_returns_false_on_malformed_types_without_raising(self) -> None:
        bad_inputs: list[object] = [
            "not-a-list",
            [123],
            [None],
            [{**make_chain(1)[0], "hash": None}],
            [{**make_chain(1)[0], "hash": 123}],
            [{**make_chain(1)[0], "mac": 123}],
            [{**make_chain(1)[0], "mac": b"0" * 64}],
            [{**make_chain(1)[0], "mac": "\u00e9" * 64}],
            [{**make_chain(1)[0], "slot": object()}],
            [{**make_chain(1)[0], "slot": True}],
            [{**make_chain(1)[0], "seq": False}],
            [{**make_chain(1)[0], "device": 42}],
            [{**make_chain(1)[0], "prev": None}],
            [{**make_chain(1)[0], "slot": 10**5000}],
        ]
        for idx, bad in enumerate(bad_inputs):
            self.assertFalse(verify(bad, KEY), f"expected False for malformed case {idx}")
        self.assertFalse(verify(make_chain(1), "not-bytes"))

    def test_verify_rejects_mixed_devices_and_non_monotonic_slots(self) -> None:
        r0 = _sign_record("srv-1", 0, 10, GENESIS)
        r1_mixed = _sign_record("srv-2", 1, 11, r0["hash"])
        r1_back = _sign_record("srv-1", 1, 10, r0["hash"])
        r1_lower = _sign_record("srv-1", 1, 5, r0["hash"])
        r0_neg = _sign_record("srv-1", 0, -1, GENESIS)
        self.assertFalse(verify([r0, r1_mixed], KEY))
        self.assertFalse(verify([r0, r1_back], KEY))
        self.assertFalse(verify([r0, r1_lower], KEY))
        self.assertFalse(verify([r0_neg], KEY))

    def test_append_rejects_invalid_inputs(self) -> None:
        chain = make_chain(2, device="srv-1")
        for args in [
            ([], b"", "srv-1", 0),
            ([], KEY, "", 0),
            ([], KEY, "srv-1", -1),
            ([], KEY, "srv-1", True),
            ([], KEY, "srv-1", float("nan")),
            (["bad-tail"], KEY, "srv-1", 1),
            (chain, KEY, "srv-2", 5),
            (chain, KEY, "srv-1", 1),
            (chain, KEY, "srv-1", 0),
        ]:
            with self.assertRaises(ValueError):
                append(*args)  # type: ignore[arg-type]

    def test_seal_contracts_and_order_independence(self) -> None:
        ca, cb = make_chain(device="a"), make_chain(device="b")
        published = seal({"a": ca, "b": cb})
        self.assertEqual(published, seal({"b": cb, "a": ca}))
        forged = copy.deepcopy({"a": ca, "b": cb})
        forged["a"] = make_chain(4, device="a")  # truncated and rebuilt with the real key
        self.assertTrue(verify(forged["a"], KEY))
        self.assertNotEqual(seal(forged), published)
        with self.assertRaises(ValueError):
            seal({})
        with self.assertRaises(ValueError):
            seal({"a": []})
        with self.assertRaises(ValueError):
            seal({"wrong-key": ca})

    def test_merkle_matches_rfc9162_and_validates_leaves(self) -> None:
        leaves = [hashlib.sha256(f"leaf-{i}".encode()).hexdigest() for i in range(9)]
        for n in range(1, 10):
            self.assertEqual(merkle_root(leaves[:n]), rfc9162_mth(leaves[:n]).hex())
        # Odd leaf promotion differs from duplicating the trailing leaf.
        self.assertNotEqual(merkle_root(leaves[:3]), merkle_root(leaves[:3] + [leaves[2]]))
        # Domain separation: 1-leaf root uses 0x00, not raw leaf digest or 0x01.
        self.assertNotEqual(merkle_root(leaves[:1]), leaves[0])
        self.assertNotEqual(
            merkle_root(leaves[:1]),
            hashlib.sha256(b"\x01" + bytes.fromhex(leaves[0])).hexdigest(),
        )
        for bad in ([], [""], ["aa"], ["zz" * 32], [leaves[0].upper()]):
            with self.assertRaises(ValueError):
                merkle_root(bad)

    def test_inclusion_proofs_for_all_sizes_and_tamper_cases(self) -> None:
        leaves = [hashlib.sha256(f"dev-{i}".encode()).hexdigest() for i in range(9)]
        for n in range(1, 10):
            subset = leaves[:n]
            root = merkle_root(subset)
            for idx in range(n):
                proof = inclusion_proof(subset, idx)
                self.assertTrue(verify_proof(subset[idx], idx, n, proof, root))
                self.assertFalse(verify_proof("0" * 64, idx, n, proof, root))
                # Doubling tree size changes required path depth for every index.
                self.assertFalse(verify_proof(subset[idx], idx, 2 * n, proof, root))
                if n & (n - 1) == 0:  # crossing a power-of-2 boundary always adds a level
                    self.assertFalse(verify_proof(subset[idx], idx, n + 1, proof, root))
                self.assertFalse(verify_proof(subset[idx], idx, n, proof + ["1" * 64], root))
                if proof:
                    bad_proof = list(proof)
                    bad_proof[0] = "f" * 64 if bad_proof[0] != "f" * 64 else "0" * 64
                    self.assertFalse(verify_proof(subset[idx], idx, n, bad_proof, root))
                if n > 1:
                    self.assertFalse(verify_proof(subset[idx], (idx + 1) % n, n, proof, root))
        self.assertFalse(verify_proof(leaves[0], 0, 1, [], "not-hex"))
        self.assertFalse(verify_proof(leaves[0], -1, 1, [], merkle_root(leaves[:1])))
        with self.assertRaises(ValueError):
            inclusion_proof([], 0)
        with self.assertRaises(ValueError):
            inclusion_proof(leaves[:2], 2)


class DetectorTests(unittest.TestCase):
    def test_quiet_model_weighting_outage_mask_and_start_offset(self) -> None:
        week = [9 <= (s // 6) % 24 < 17 for s in range(168 * 6)]
        model = QuietModel(week * 4)
        self.assertGreater(model.weight(10 * 6), 5 * model.weight(2 * 6))
        # Masking outage slots stops them from lowering surprise for an always-on server.
        history = [True] * 60
        outage_history = [False] * 30 + [True] * 30
        site_up = [False] * 30 + [True] * 30
        unmasked = QuietModel(outage_history)
        masked = QuietModel(outage_history, site_up=site_up)
        self.assertGreater(masked.weight(0), unmasked.weight(0))
        self.assertLess(masked.weight(0), QuietModel(history).weight(0))
        # Start offset maps observations to the shifted hour of week.
        shifted = QuietModel([True] * 12, start=10 * 6)
        self.assertAlmostEqual(shifted.weight(10 * 6), QuietModel([True] * 12, start=0).weight(0))

    def test_quiet_model_rejects_bad_inputs(self) -> None:
        with self.assertRaises(ValueError):
            QuietModel([])
        with self.assertRaises(TypeError):
            QuietModel([2])  # type: ignore[list-item]
        with self.assertRaises(ValueError):
            QuietModel([True], site_up=[])
        with self.assertRaises(TypeError):
            QuietModel([True], site_up=[1])  # type: ignore[list-item]

    def test_scores_boundaries_and_dips(self) -> None:
        self.assertEqual(silence_scores([False] * 3, [False] * 3, timeout_weight), [0, 0, 0])
        self.assertEqual(
            silence_scores([False, True, False], [True] * 3, timeout_weight), [1, 0, 1]
        )
        self.assertEqual(
            silence_scores([False, False], [True, True], opening_hours_weight, start=7 * 6 + 5),
            [0.0, 1.0],
        )
        with self.assertRaises(ValueError):
            silence_scores([True], [], timeout_weight)
        with self.assertRaises(ValueError):
            silence_scores([False], [True], lambda _s: -1.0)
        with self.assertRaises(ValueError):
            silence_scores([False], [True], lambda _s: float("nan"))
        with self.assertRaises(ValueError):
            calibrate_peaks([float("nan")], 0)
        with self.assertRaises(TypeError):
            QuietModel([True], start=True)  # type: ignore[arg-type]
        # peak_episodes tracks true maximum even if passed a dipping sequence directly.
        self.assertEqual(peak_episodes([1.0, 2.0, 0.5, 0.0, 3.0]), [(2, 2.0), (4, 3.0)])
        self.assertEqual(peaks([1.0, 2.0, 0.5, 0.0]), [2.0])

    def test_opening_hours_and_role_weights(self) -> None:
        cases = {
            7 * 6 + 5: 0.0,   # Mon 07:50
            8 * 6: 1.0,       # Mon 08:00
            17 * 6 + 5: 1.0,  # Mon 17:50
            18 * 6: 0.0,      # Mon 18:00
            120 * 6: 0.0,     # Sat 00:00
            168 * 6 + 8 * 6: 1.0,  # Next Mon 08:00
        }
        for slot, expected in cases.items():
            self.assertEqual(opening_hours_weight(slot), expected, f"slot={slot}")
        self.assertIs(role_weight("server"), timeout_weight)
        self.assertIs(role_weight("reception"), opening_hours_weight)
        self.assertIs(role_weight("laptop"), opening_hours_weight)
        with self.assertRaises(ValueError):
            role_weight("printer")

    def test_calibration_budgets_ties_and_empty_silences(self) -> None:
        scores: list[list[float]] = [[0, 5, 0, 3, 0, 9]]
        self.assertEqual(calibrate(scores, 0), 9)
        self.assertEqual(episodes(scores[0], calibrate(scores, 0)), 0)
        self.assertEqual(calibrate(scores, 1), 5)
        self.assertEqual(episodes(scores[0], calibrate(scores, 1)), 1)
        self.assertEqual(calibrate(scores, 5), 0.0)
        # Tied peaks keep strict `>` count at or below nominal budget.
        tied = [9.0, 5.0, 5.0, 2.0]
        self.assertEqual(calibrate_peaks(tied, 1), 5.0)
        self.assertEqual(calibrate_peaks(tied, 2), 5.0)
        self.assertEqual(sum(p > 5.0 for p in tied), 1)
        # Valid score sequence with zero silences returns 0.0 instead of crashing.
        self.assertEqual(calibrate([[0.0, 0.0, 0.0]], 1), 0.0)
        self.assertEqual(calibrate_peaks([], 0), 0.0)
        # Multi-sequence calibration pools peaks.
        self.assertEqual(calibrate([[0, 4, 0], [0, 8, 0, 2, 0]], 1), 4)
        for bad_call in (
            lambda: calibrate([], 1),
            lambda: calibrate(scores, -1),
            lambda: calibrate(scores, True),  # type: ignore[arg-type]
            lambda: calibrate_peaks([1.0], -1),
        ):
            with self.assertRaises(ValueError):
                bad_call()


class ExperimentTests(unittest.TestCase):
    def test_peer_witness_ignores_device_under_test(self) -> None:
        router, peers = (run(0, w)["timeout"]["server %"] for w in ("router", "peers"))
        self.assertGreater(router, peers)

    def test_seed_26_does_not_crash_calibration(self) -> None:
        for witness in ("router", "peers"):
            res = run(26, witness)
            self.assertIn("learned", res)

    def test_invalid_witness_rejected_and_run_deterministic(self) -> None:
        with self.assertRaises(ValueError):
            run(0, "roter")
        self.assertEqual(run(3, "router"), run(3, "router"))

    def test_site_wide_kill_blinds_peer_witness(self) -> None:
        res = run(0, "peers")
        for name in ("timeout", "opening hours", "role rule", "learned"):
            self.assertEqual(res[name]["site_wide %"], 0.0)

    def test_role_rule_matches_component_baselines_per_role(self) -> None:
        res = run(0, "router")
        self.assertEqual(res["role rule"]["server %"], res["timeout"]["server %"])
        self.assertEqual(res["role rule"]["reception %"], res["opening hours"]["reception %"])
        self.assertEqual(res["role rule"]["laptop %"], res["opening hours"]["laptop %"])

    def test_demo_ledger_and_single_run_summary(self) -> None:
        demo = build_demo_ledger()
        self.assertEqual(len(demo["devices"]), 5)
        self.assertEqual(len(demo["root"]), 64)
        sp = demo["sample_proof"]
        self.assertTrue(verify_proof(sp["leaf"], sp["index"], sp["total"], sp["siblings"], demo["root"]))
        summary = summarize(num_runs=1)
        self.assertEqual(summary["meta"]["nominal_fleet_fa_per_week"], 3.75)
        self.assertEqual(summary["witnesses"]["router"]["paired_fa"][0]["t_stat"], None)
        with self.assertRaises(ValueError):
            summarize(num_runs=0)
        with self.assertRaises(ValueError):
            summarize(num_runs=True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            build_demo_ledger(slots=0)


if __name__ == "__main__":
    unittest.main()
