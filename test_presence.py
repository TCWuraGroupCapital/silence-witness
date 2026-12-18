"""Tests for the device-presence witness experiment."""
import random
import unittest
from unittest import mock

import presence
from experiment import DAY, TOTAL
from experiment import run as run_site
from presence import METHODS, run, simulate_presence, summarize

ON_DAY = [8 * 6 <= slot < 17 * 6 for slot in range(DAY)]


def sightings(role="laptop", powered=ON_DAY, router=None, standby=0.0, offsite=0.0, seed=1):
    router = [True] * len(powered) if router is None else router
    return simulate_presence(random.Random(seed), role, powered, router, standby, offsite)


class PresenceTrackTests(unittest.TestCase):
    def test_device_that_never_sleeps_connected_is_seen_only_while_on(self) -> None:
        seen = sightings()
        self.assertFalse(any(s and not on for s, on in zip(seen, ON_DAY)))
        self.assertGreater(sum(seen), 0.9 * sum(ON_DAY))

    def test_connected_sleep_follows_power_off(self) -> None:
        for seed in range(50):
            seen = sightings(standby=1.0, seed=seed)
            self.assertFalse(any(seen[: 8 * 6]))  # never powered on yet, so nothing to sleep
            self.assertTrue(any(seen[17 * 6 :]))

    def test_connected_sleep_ends_within_eight_hours(self) -> None:
        powered = ON_DAY + [False] * (2 * DAY)
        tails = []
        for seed in range(200):
            seen = sightings(powered=powered, standby=1.0, seed=seed)
            tails.append(max(i for i, s in enumerate(seen) if s) - 17 * 6 + 1)
        self.assertLessEqual(max(tails), 48)
        self.assertGreater(max(tails), 40)

    def test_offsite_is_decided_separately_each_day(self) -> None:
        seen = sightings(powered=[True] * (40 * DAY), offsite=0.5)
        days = [any(seen[d * DAY : (d + 1) * DAY]) for d in range(40)]
        self.assertTrue(any(days[d] != days[d + 1] for d in range(0, 40, 2)))
        self.assertTrue(any(days[d] != days[d + 1] for d in range(1, 39, 2)))

    def test_outage_and_offsite_days_hide_the_device(self) -> None:
        self.assertFalse(any(sightings(router=[False] * DAY, standby=1.0)))
        self.assertFalse(any(sightings(offsite=1.0, standby=1.0)))
        self.assertTrue(any(sightings(role="reception", offsite=1.0)))  # only laptops travel

    def test_invalid_rates_and_lengths_rejected(self) -> None:
        for bad in ({"standby": -0.1}, {"standby": 1.1}, {"offsite": 2}, {"router": [True]}):
            with self.assertRaises(ValueError):
                sightings(**bad)
        for bad_runs in (0, True, 1.5):
            with self.assertRaises(ValueError):
                summarize(bad_runs)  # type: ignore[arg-type]  # Exercise invalid input.


class PresenceExperimentTests(unittest.TestCase):
    def test_site_methods_reproduce_main_benchmark(self) -> None:
        main, here = run_site(3, "router"), run(3, 0.5, 0.3)
        for mine, theirs in (("site + learned", "learned"), ("site + role rule", "role rule")):
            for metric in ("false alarms/week", "server %", "reception %", "laptop %"):
                self.assertEqual(here[mine][metric], main[theirs][metric])

    def test_laptops_always_away_are_not_detected(self) -> None:
        res = run(0, 0.0, 1.0)
        for method in METHODS:
            if method.startswith("device"):
                self.assertEqual(res[method]["laptop %"], 0.0)

    def test_device_witness_beats_site_witness_on_laptops(self) -> None:
        res = run(0, 0.5, 0.3)
        self.assertGreater(res["device + learned"]["laptop %"], res["site + learned"]["laptop %"])

    def test_witness_is_the_only_difference_between_fleets(self) -> None:
        def site_view(_rng, _role, _powered, router, _standby, _offsite):
            return router

        with mock.patch.object(presence, "simulate_presence", site_view):
            res = run(1, 0.5, 0.3)
        self.assertEqual(res["device + learned"], res["site + learned"])
        self.assertEqual(res["device + role rule"], res["site + role rule"])

    def test_summary_reports_the_underlying_runs(self) -> None:
        with mock.patch.object(presence, "SWEEP", [(0.5, 0.3)]):
            setting = summarize(2)["settings"][0]
        runs = [run(seed, 0.5, 0.3) for seed in range(2)]
        for name, row in setting["methods"].items():
            fa = [r[name]["false alarms/week"] for r in runs]
            caught = [r[name]["laptop %"] for r in runs]
            self.assertAlmostEqual(row["fa_week"], sum(fa) / 2, places=3)
            self.assertAlmostEqual(row["laptop"]["caught_mean"], sum(caught) / 2, places=3)
            self.assertAlmostEqual(
                row["laptop"]["caught_sd"], abs(caught[0] - caught[1]) / 2**0.5, places=3
            )

    def test_runs_are_repeatable_and_cover_the_horizon(self) -> None:
        self.assertEqual(run(2, 0.25, 0.3), run(2, 0.25, 0.3))
        self.assertEqual(TOTAL % DAY, 0)


if __name__ == "__main__":
    unittest.main()
