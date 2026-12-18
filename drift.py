"""Matched false-alarm curve, extended-hours roster experiment, and 168-hour QuietModel profiles.

All data is simulated. Extends experiment.py without changing its existing results or fleets.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from pathlib import Path
from typing import Any

from detector import (
    HOURS_PER_WEEK,
    SLOTS_PER_HOUR,
    QuietModel,
    calibrate_peaks,
    opening_hours_weight,
    peak_episodes,
    role_weight,
    silence_scores,
    timeout_weight,
)
from experiment import (
    ATTACKS_PER_DEVICE,
    DAY,
    DEFAULT_RUNS,
    DETECTORS,
    RESPONSE_WINDOW,
    ROLES,
    SITES,
    TEST,
    TEST_START,
    TOTAL,
    TRAIN,
    UNIQUE_ROLES,
    WEEK,
    paired_diff,
    score_fleet,
    simulate_site,
)
from presence import HEADLINE, simulate_presence

BUDGETS = (0, 1, 2, 3, 4, 6)
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _weight(name: str, role: str, beats: list[bool], witness: list[bool]) -> Any:
    if name == "timeout":
        return timeout_weight
    if name == "opening hours":
        return opening_hours_weight
    if name == "role rule":
        return role_weight(role)
    if name == "learned":
        return QuietModel(beats[:TRAIN], site_up=witness[:TRAIN], start=0).weight
    raise ValueError(f"unknown detector: {name}")


def simulate_extended_site(
    rng: random.Random,
) -> tuple[list[list[bool]], list[bool]]:
    """Extended-hours clinic: Mon/Wed/Fri 08:00-18:00 (+/-30 min), Tue/Thu 08:00-20:30 (+/-30 min),
    Sat 08:00-13:00 (+/-15 min); laptop weekend work probability 0.45 Sat / 0.15 Sun.
    """
    outage = [False] * TOTAL
    for _ in range(4):
        begin = rng.randrange(TOTAL)
        for slot in range(begin, min(TOTAL, begin + rng.randint(2, 30))):
            outage[slot] = True
    devices: list[list[bool]] = []
    for role in ROLES:
        on: list[bool] = []
        for day in range(TOTAL // DAY):
            dow = day % 7  # 0 = Mon
            if role == "server":
                hours = (0.0, 24.0)
            elif role == "reception":
                if dow in (1, 3):  # Tue, Thu late clinic
                    hours = (7.5 + rng.random(), 20.0 + rng.random())
                elif dow == 5:  # Sat morning clinic
                    hours = (7.75 + rng.random() * 0.5, 12.75 + rng.random() * 0.5)
                elif dow < 5:  # Mon, Wed, Fri
                    hours = (7.5 + rng.random(), 17.5 + rng.random())
                else:
                    hours = (0.0, 0.0)
            else:
                prob = 0.8 if dow < 5 else (0.45 if dow == 5 else 0.15)
                working = rng.random() < prob
                first = rng.uniform(7, 11)
                hours = (first, first + rng.uniform(4, 12)) if working else (0.0, 0.0)
            drop = 0.02 if role == "laptop" else 0.002
            in_use = [
                hours[0] * SLOTS_PER_HOUR <= s < hours[1] * SLOTS_PER_HOUR for s in range(DAY)
            ]
            on += [used and rng.random() > drop for used in in_use]
        for week in range(TOTAL // WEEK):
            begin = week * WEEK + DAY + rng.randrange(DAY)
            for slot in range(begin, min(TOTAL, begin + rng.randint(1, 4))):
                on[slot] = False
        devices.append([beat and not out for beat, out in zip(on, outage)])
    return devices, [not out for out in outage]


def _budget_sweep_mode(num_runs: int, mode: str) -> dict[str, list[dict[str, float | None]]]:
    """Sweep calibration budgets reusing precomputed episodes and post-attack silence scores."""
    if mode not in ("router", "device"):
        raise ValueError(f"mode must be 'router' or 'device', got {mode!r}")
    det_names = ("timeout", "role rule", "learned")
    accum: dict[str, dict[int, list[tuple[float, float | None, float | None, float | None]]]] = {
        name: {b: [] for b in BUDGETS} for name in det_names
    }
    test_weeks = TEST // WEEK
    standby, offsite = HEADLINE["standby"], HEADLINE["offsite"]

    for seed in range(num_runs):
        rng = random.Random(seed)
        p_rng = random.Random(30_000 + seed)
        fleet: list[tuple[str, list[bool], list[bool]]] = []
        for _ in range(SITES):
            devices, router, powered = simulate_site(rng)
            for role, beats, on in zip(ROLES, devices, powered):
                track = (
                    router
                    if mode == "router"
                    else simulate_presence(p_rng, role, on, router, standby, offsite)
                )
                fleet.append((role, beats, track))

        # Identical attack slots per device across detectors and budgets for this seed.
        attack_rng = random.Random(10_000 + seed)
        kills_per_dev: list[list[int]] = []
        for _, beats, _ in fleet:
            live = [s for s in range(TEST_START, TOTAL - RESPONSE_WINDOW) if beats[s]]
            kills_per_dev.append(attack_rng.sample(live, min(ATTACKS_PER_DEVICE, len(live))))

        for name in det_names:
            dev_data: list[tuple[str, list[float], list[float], list[float]]] = []
            for (role, beats, seen), kills in zip(fleet, kills_per_dev):
                w = _weight(name, role, beats, seen)
                eps = peak_episodes(silence_scores(beats, seen, w))
                cal_peaks = [p for end, p in eps if TRAIN <= end < TEST_START]
                test_peaks = [p for end, p in eps if end >= TEST_START]
                attack_max = [
                    max(
                        silence_scores(
                            [False] * RESPONSE_WINDOW,
                            seen[k + 1 : k + 1 + RESPONSE_WINDOW],
                            w,
                            k + 1,
                        ),
                        default=0.0,
                    )
                    for k in kills
                ]
                dev_data.append((role, cal_peaks, test_peaks, attack_max))

            for b in BUDGETS:
                fa = 0
                caught = dict.fromkeys(UNIQUE_ROLES, 0)
                tried = dict.fromkeys(UNIQUE_ROLES, 0)
                for role, cal_peaks, test_peaks, attack_max in dev_data:
                    th = calibrate_peaks(cal_peaks, b)
                    fa += sum(p > th for p in test_peaks)
                    tried[role] += len(attack_max)
                    caught[role] += sum(m > th for m in attack_max)
                accum[name][b].append(
                    (
                        fa / test_weeks,
                        (100.0 * caught["server"] / tried["server"]) if tried["server"] else None,
                        (
                            100.0 * caught["reception"] / tried["reception"]
                            if tried["reception"]
                            else None
                        ),
                        (100.0 * caught["laptop"] / tried["laptop"]) if tried["laptop"] else None,
                    )
                )

    def _avg_opt(rows: list[Any], idx: int) -> float | None:
        vals = [r[idx] for r in rows if r[idx] is not None]
        return round(statistics.mean(vals), 4) if vals else None

    out: dict[str, list[dict[str, float | None]]] = {}
    for name in det_names:
        pts: list[dict[str, float | None]] = []
        for b in BUDGETS:
            rows = accum[name][b]
            pts.append(
                {
                    "budget": float(b),
                    "fa_week": round(statistics.mean(r[0] for r in rows), 4),
                    "server_pct": _avg_opt(rows, 1),
                    "reception_pct": _avg_opt(rows, 2),
                    "laptop_pct": _avg_opt(rows, 3),
                }
            )
        out[name] = pts
    return out


def extended_hours_summary(num_runs: int) -> dict[str, Any]:
    """Compare all four detectors under extended-hours clinics (Tue/Thu late + Sat morning)."""
    runs: list[dict[str, dict[str, Any]]] = []
    for seed in range(num_runs):
        rng = random.Random(40_000 + seed)
        fleet: list[tuple[int, str, list[bool], list[bool]]] = []
        for site_id in range(SITES):
            devices, router = simulate_extended_site(rng)
            for role, beats in zip(ROLES, devices):
                fleet.append((site_id, role, beats, router))
        res: dict[str, dict[str, Any]] = {}
        for name in DETECTORS:
            weights = [_weight(name, role, beats, up) for _, role, beats, up in fleet]
            _, metrics = score_fleet(fleet, weights, 40_000 + seed)
            res[name] = metrics
        runs.append(res)

    det_out: dict[str, Any] = {}
    for name in DETECTORS:
        fa_vals = [r[name]["false alarms/week"] for r in runs]
        row: dict[str, Any] = {
            "fa_week_mean": round(statistics.mean(fa_vals), 4),
            "fa_week_sd": round(statistics.stdev(fa_vals), 4) if len(fa_vals) > 1 else 0.0,
        }
        for role in UNIQUE_ROLES:
            vals = [r[name][f"{role} %"] for r in runs if r[name][f"{role} %"] is not None]
            delays = [d for r in runs for d in r[name]["delays_by_role"][role]]
            row[role] = {
                "caught_mean": round(statistics.mean(vals), 4) if vals else 0.0,
                "caught_sd": round(statistics.stdev(vals), 4) if len(vals) > 1 else 0.0,
                "median_delay_min": round(statistics.median(delays), 1) if delays else None,
            }
        det_out[name] = row

    return {
        "runs": num_runs,
        "schedule": (
            "Mon/Wed/Fri 08:00-18:00 (+/-30 min), Tue/Thu 08:00-20:30 (+/-30 min), "
            "Sat 08:00-13:00 (+/-15 min); laptop weekend prob 0.45 Sat / 0.15 Sun"
        ),
        "detectors": det_out,
        "paired_reception_learned_vs_role": paired_diff(runs, "learned", "role rule", "reception %"),
        "paired_fa_learned_vs_role": paired_diff(
            runs, "learned", "role rule", "false alarms/week"
        ),
    }


def circadian_profiles(seed: int = 0) -> dict[str, Any]:
    """Export 7x24 learned QuietModel surprise weights for seed-0 Clinic A devices."""
    std_devs, std_router, _ = simulate_site(random.Random(seed))
    ext_devs, ext_router = simulate_extended_site(random.Random(40_000 + seed))

    def build_set(devs: list[list[bool]], router: list[bool]) -> dict[str, Any]:
        picks = {"server": 0, "reception": 1, "laptop": 3}
        res: dict[str, Any] = {}
        for label, idx in picks.items():
            qm = QuietModel(devs[idx][:TRAIN], site_up=router[:TRAIN], start=0)
            assert len(qm.surprise) == HOURS_PER_WEEK
            grid_s = [
                [round(qm.surprise[d * 24 + h], 3) for h in range(24)] for d in range(7)
            ]
            grid_p = [
                [round(1.0 - math.exp(-qm.surprise[d * 24 + h]), 3) for h in range(24)]
                for d in range(7)
            ]
            res[label] = {
                "surprise": grid_s,
                "p_beat": grid_p,
                "max_surprise": round(max(qm.surprise), 3),
            }
        return res

    return {
        "days": list(DAYS),
        "standard": build_set(std_devs, std_router),
        "extended": build_set(ext_devs, ext_router),
    }


def summarize(num_runs: int = DEFAULT_RUNS) -> dict[str, Any]:
    if isinstance(num_runs, bool) or not isinstance(num_runs, int) or num_runs < 1:
        raise ValueError("num_runs must be an integer >= 1")
    return {
        "simulated": True,
        "runs": num_runs,
        "budgets": list(BUDGETS),
        "budget_sweep": {
            "router": _budget_sweep_mode(num_runs, "router"),
            "device": _budget_sweep_mode(num_runs, "device"),
        },
        "extended_hours": extended_hours_summary(num_runs),
        "circadian": circadian_profiles(seed=0),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run matched-FA and extended-hours study.")
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS)
    parser.add_argument("--export-js", type=Path, default=None)
    args = parser.parse_args(argv)
    data = summarize(args.runs)
    if args.export_js is not None:
        text = (
            "// Generated by drift.py from simulated data. Do not edit by hand.\n"
            f"window.DRIFT_DATA = {json.dumps(data, indent=2, allow_nan=False)};\n"
        )
        args.export_js.write_text(text, encoding="utf-8", newline="\n")
    ext = data["extended_hours"]
    print(f"Extended-hours clinic ({ext['runs']} runs): {ext['schedule']}")
    for name in DETECTORS:
        d = ext["detectors"][name]
        print(
            f"  {name:<14} FA/wk={d['fa_week_mean']:4.1f}  "
            f"srv={d['server']['caught_mean']:5.1f}%  "
            f"rec={d['reception']['caught_mean']:5.1f}%  "
            f"lap={d['laptop']['caught_mean']:4.1f}%"
        )
    pr = ext["paired_reception_learned_vs_role"]
    print(f"  reception (learned - role rule): {pr['mean_diff']:+.2f} pts (t={pr['t_stat']})")


if __name__ == "__main__":
    main()
