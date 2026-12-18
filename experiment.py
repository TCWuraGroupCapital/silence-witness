"""Synthetic comparison of four silence detectors at the same nominal false-alarm budget.

All data is simulated. Results show how the method behaves, not how a real clinic would fare.
"""
import argparse
import json
import math
import random
import statistics
from collections.abc import Callable
from pathlib import Path
from typing import Any

from detector import (
    SLOTS_PER_HOUR,
    QuietModel,
    calibrate_peaks,
    opening_hours_weight,
    peak_episodes,
    role_weight,
    silence_scores,
    timeout_weight,
)
from ledger import (
    append,
    build_checkpoint,
    inclusion_proof,
    model_digest,
    seal,
    verify,
    verify_checkpoint,
    verify_proof,
)

DAY = 24 * SLOTS_PER_HOUR
WEEK = 7 * DAY
TRAIN, CALIBRATE, TEST = 8 * WEEK, 4 * WEEK, 4 * WEEK
TOTAL = TRAIN + CALIBRATE + TEST
TEST_START = TRAIN + CALIBRATE
SITES = 3
ROLES = ("server", "reception", "reception", "laptop", "laptop")
UNIQUE_ROLES = ("server", "reception", "laptop")
RESPONSE_WINDOW = 4 * SLOTS_PER_HOUR  # alerts later than 4 hours count as missed
ATTACKS_PER_DEVICE = 40
SITE_WIDE_ATTACKS = 20
FALSE_ALARM_BUDGET = 1  # nominal per device over the 4 calibration weeks
DETECTORS = ("timeout", "opening hours", "role rule", "learned")
WITNESSES = ("router", "peers")
DEFAULT_RUNS = 20
DEMO_HMAC_KEY = b"local-sim-hmac-2026"
PAIRED_CHECKS = (
    ("learned", "opening hours"),
    ("learned", "role rule"),
    ("learned", "timeout"),
    ("timeout", "opening hours"),
)


def _build_weight(
    name: str, role: str, beats: list[bool], site_up: list[bool]
) -> Callable[[int], float]:
    if name == "timeout":
        return timeout_weight
    if name == "opening hours":
        return opening_hours_weight
    if name == "role rule":
        return role_weight(role)
    if name == "learned":
        return QuietModel(beats[:TRAIN], site_up=site_up[:TRAIN], start=0).weight
    raise ValueError(f"unknown detector: {name}")


def _pct(caught: int, tried: int) -> float | None:
    return (100.0 * caught / tried) if tried else None


def _mean_sd(values: list[float]) -> tuple[float, float]:
    if not values:
        return (float("nan"), float("nan"))
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return (statistics.mean(values), sd)


def paired_diff(
    runs: list[dict[str, dict[str, Any]]], left: str, right: str, metric: str
) -> dict[str, Any]:
    """Mean per-run difference between two detectors on the same fleets, with a paired t."""
    diffs = [r[left][metric] - r[right][metric] for r in runs]
    mean, sd = _mean_sd(diffs)
    n = len(diffs)
    return {
        "left": left,
        "right": right,
        "mean_diff": round(mean, 4),
        "sd_diff": round(sd, 4),
        "t_stat": round(mean / (sd / math.sqrt(n)), 4) if n > 1 and sd > 0 else None,
        "positive_runs": sum(d > 0 for d in diffs),
        "total_runs": n,
    }


def simulate_site(
    rng: random.Random,
) -> tuple[list[list[bool]], list[bool], list[list[bool]]]:
    """Benign heartbeats, router uptime, and powered-on hours per device.

    Includes late starts, leave, patch reboots, and whole-site outages.
    """
    outage = [False] * TOTAL
    for _ in range(4):
        begin = rng.randrange(TOTAL)
        for slot in range(begin, min(TOTAL, begin + rng.randint(2, 30))):
            outage[slot] = True
    devices: list[list[bool]] = []
    powered: list[list[bool]] = []
    for role in ROLES:
        on: list[bool] = []
        hours_on: list[bool] = []
        for day in range(TOTAL // DAY):
            weekday = day % 7 < 5  # day 0 is Monday 00:00
            if role == "server":
                hours = (0.0, 24.0)
            elif role == "reception":
                hours = (7.5 + rng.random(), 17.5 + rng.random()) if weekday else (0.0, 0.0)
            else:
                working = rng.random() < (0.8 if weekday else 0.2)
                first = rng.uniform(7, 11)
                hours = (first, first + rng.uniform(4, 12)) if working else (0.0, 0.0)
            drop = 0.02 if role == "laptop" else 0.002
            in_use = [
                hours[0] * SLOTS_PER_HOUR <= s < hours[1] * SLOTS_PER_HOUR for s in range(DAY)
            ]
            hours_on += in_use
            on += [used and rng.random() > drop for used in in_use]
        for week in range(TOTAL // WEEK):  # weekly patch reboot scheduled on Tuesday (day 1)
            begin = week * WEEK + DAY + rng.randrange(DAY)
            for slot in range(begin, min(TOTAL, begin + rng.randint(1, 4))):
                on[slot] = False
        devices.append([beat and not out for beat, out in zip(on, outage)])
        powered.append(hours_on)
    return devices, [not out for out in outage], powered


def score_fleet(
    fleet: list[tuple[int, str, list[bool], list[bool]]],
    weights: list[Callable[[int], float]],
    seed: int,
) -> tuple[list[float], dict[str, Any]]:
    """Calibrate per-device thresholds, then score false alarms and single-device attacks.

    Each fleet entry is (site_id, role, beats, witness). The witness track pauses scoring when
    False. Scoring runs continuously across TRAIN, CALIBRATE, and TEST; each silence episode is
    assigned to the split in which it ends. A given seed attacks identical slots every time.
    """
    thresholds: list[float] = []
    cal_alerts = cal_zero = false_alarms = 0
    role_fa = dict.fromkeys(UNIQUE_ROLES, 0)
    for (_, role, beats, seen), weight in zip(fleet, weights, strict=True):
        eps = peak_episodes(silence_scores(beats, seen, weight))
        cal_peaks = [p for end, p in eps if TRAIN <= end < TEST_START]
        threshold = calibrate_peaks(cal_peaks, FALSE_ALARM_BUDGET)
        thresholds.append(threshold)
        fired_cal = sum(p > threshold for p in cal_peaks)
        cal_alerts += fired_cal
        cal_zero += int(fired_cal == 0)
        fired_test = sum(p > threshold for end, p in eps if end >= TEST_START)
        false_alarms += fired_test
        role_fa[role] += fired_test

    attack_rng = random.Random(10_000 + seed)
    delays_by_role: dict[str, list[float]] = {r: [] for r in UNIQUE_ROLES}
    tried = dict.fromkeys(UNIQUE_ROLES, 0)
    for (_, role, beats, seen), weight, threshold in zip(fleet, weights, thresholds):
        live = [s for s in range(TEST_START, TOTAL - RESPONSE_WINDOW) if beats[s]]
        for kill in attack_rng.sample(live, min(ATTACKS_PER_DEVICE, len(live))):
            begin, end = kill + 1, kill + 1 + RESPONSE_WINDOW
            after = silence_scores([False] * RESPONSE_WINDOW, seen[begin:end], weight, begin)
            tried[role] += 1
            delay = next((i + 1 for i, s in enumerate(after) if s > threshold), None)
            if delay is not None:
                delays_by_role[role].append(delay * 60.0 / SLOTS_PER_HOUR)

    return thresholds, {
        "false alarms/week": false_alarms / (TEST // WEEK),
        "cal alarms/device": cal_alerts / len(fleet),
        "cal zero-alarm devices": cal_zero,
        "role_fa": role_fa,
        "delays_by_role": delays_by_role,
        **{f"{r} %": _pct(len(delays_by_role[r]), tried[r]) for r in UNIQUE_ROLES},
    }


def run(seed: int, witness: str) -> dict[str, dict[str, Any]]:
    """Run one seeded fleet comparison.

    Outages are judged by an always-on same-site router, or by the device's same-site peers
    (never by the device itself).
    """
    if witness not in WITNESSES:
        raise ValueError(f"witness must be one of {WITNESSES}, got {witness!r}")
    rng = random.Random(seed)
    fleet: list[tuple[int, str, list[bool], list[bool]]] = []
    routers: list[list[bool]] = []
    for site_id in range(SITES):
        devices, router, _ = simulate_site(rng)
        routers.append(router)
        for i, (role, beats) in enumerate(zip(ROLES, devices)):
            peers = devices[:i] + devices[i + 1 :]
            if witness == "router":
                site_up = router
            else:
                site_up = [any(col) for col in zip(*peers)] if peers else [False] * TOTAL
            fleet.append((site_id, role, beats, site_up))

    results: dict[str, dict[str, Any]] = {}
    for name in DETECTORS:
        weights = [_build_weight(name, role, beats, up) for _, role, beats, up in fleet]
        thresholds, metrics = score_fleet(fleet, weights, seed)

        # Simultaneous site-wide kill: all endpoints at a site go silent while the router stays up.
        site_rng = random.Random(20_000 + seed)
        sw_caught = 0
        sw_tried = 0
        for site_id, router in enumerate(routers):
            members = [
                (beats, weight, threshold)
                for (sid, _, beats, _), weight, threshold in zip(fleet, weights, thresholds)
                if sid == site_id
            ]
            server_beats = members[0][0]
            live_site = [
                s for s in range(TEST_START, TOTAL - RESPONSE_WINDOW) if router[s] and server_beats[s]
            ]
            for kill in site_rng.sample(live_site, min(SITE_WIDE_ATTACKS, len(live_site))):
                begin, end = kill + 1, kill + 1 + RESPONSE_WINDOW
                after_up = router[begin:end] if witness == "router" else [False] * RESPONSE_WINDOW
                sw_tried += 1
                detected = any(
                    any(
                        s > threshold
                        for s in silence_scores(
                            [False] * RESPONSE_WINDOW, after_up, weight, start=begin
                        )
                    )
                    for _, weight, threshold in members
                )
                sw_caught += int(detected)

        results[name] = {**metrics, "site_wide %": _pct(sw_caught, sw_tried)}
    return results


def build_demo_ledger(seed: int = 0, slots: int = 6) -> dict[str, Any]:
    """Generate and verify a small site ledger from simulated heartbeats."""
    offset = 9 * SLOTS_PER_HOUR  # Monday 09:00 so reception and server are active
    if isinstance(slots, bool) or not isinstance(slots, int) or not 1 <= slots <= TOTAL - offset:
        raise ValueError(f"slots must be between 1 and {TOTAL - offset}")
    rng = random.Random(seed)
    devices, router, _ = simulate_site(rng)
    names = [f"clinic-a-{role}-{i + 1}" for i, role in enumerate(ROLES)]
    chains: dict[str, list[dict[str, Any]]] = {}
    thresholds_milli: dict[str, int] = {}
    bucket_checksums: dict[str, str] = {}
    for name, beats in zip(names, devices):
        chain: list[dict[str, Any]] = []
        for slot in range(slots):
            if beats[offset + slot] or not chain:
                append(chain, DEMO_HMAC_KEY, name, offset + slot)
        if not verify(chain, DEMO_HMAC_KEY, expected_device=name):
            raise RuntimeError(f"demo chain failed verification: {name}")
        chains[name] = chain
        qm = QuietModel(beats[:TRAIN], site_up=router[:TRAIN], start=0)
        eps = peak_episodes(silence_scores(beats, router, qm.weight))
        cal_peaks = [p for end, p in eps if TRAIN <= end < TEST_START]
        thresholds_milli[name] = round(calibrate_peaks(cal_peaks, FALSE_ALARM_BUDGET) * 1000)
        bucket_checksums[name] = model_digest(
            {"surprise_milli": [round(val * 1000) for val in qm.surprise]}
        )
    ordered = sorted(chains)
    leaves = [chains[name][-1]["hash"] for name in ordered]
    root = seal(chains)
    model_params: dict[str, Any] = {
        "buckets": {name: bucket_checksums[name] for name in ordered},
        "thresholds_milli": {name: thresholds_milli[name] for name in ordered},
    }
    m_hash = model_digest(model_params)
    checkpoint = build_checkpoint(chains, DEMO_HMAC_KEY, epoch=1, model_hash=m_hash)
    if not verify_checkpoint(checkpoint, DEMO_HMAC_KEY, expected_model_hash=m_hash):
        raise RuntimeError("demo checkpoint failed verification")
    target = "clinic-a-server-1"
    idx = ordered.index(target)
    proof = inclusion_proof(leaves, idx)
    if not verify_proof(leaves[idx], idx, len(leaves), proof, root):
        raise RuntimeError("demo inclusion proof failed verification")
    return {
        "devices": ordered,
        "chains": chains,
        "root": root,
        "model_params": model_params,
        "checkpoint": checkpoint,
        "sample_proof": {
            "device": target,
            "index": idx,
            "total": len(leaves),
            "leaf": leaves[idx],
            "siblings": proof,
        },
    }


def summarize(num_runs: int = DEFAULT_RUNS) -> dict[str, Any]:
    """Aggregate metrics, per-role median delays, and paired false-alarm differences."""
    if isinstance(num_runs, bool) or not isinstance(num_runs, int) or num_runs < 1:
        raise ValueError("num_runs must be an integer >= 1")
    fleet_size = SITES * len(ROLES)
    nominal_fa_week = fleet_size * FALSE_ALARM_BUDGET / (CALIBRATE // WEEK)
    payload: dict[str, Any] = {
        "meta": {
            "simulated": True,
            "runs": num_runs,
            "sites": SITES,
            "devices_per_site": len(ROLES),
            "fleet_size": fleet_size,
            "roles_per_site": {"server": 1, "reception": 2, "laptop": 2},
            "slot_minutes": 60 // SLOTS_PER_HOUR,
            "train_weeks": TRAIN // WEEK,
            "calibrate_weeks": CALIBRATE // WEEK,
            "test_weeks": TEST // WEEK,
            "response_window_hours": RESPONSE_WINDOW // SLOTS_PER_HOUR,
            "attacks_per_device": ATTACKS_PER_DEVICE,
            "site_wide_attacks_per_site": SITE_WIDE_ATTACKS,
            "nominal_budget_per_device": FALSE_ALARM_BUDGET,
            "nominal_fleet_fa_per_week": nominal_fa_week,
        },
        "witnesses": {},
        "demo_ledger": build_demo_ledger(),
    }
    for witness in WITNESSES:
        runs = [run(seed, witness) for seed in range(num_runs)]
        det_summary: dict[str, Any] = {}
        for name in DETECTORS:
            fa_mean, fa_sd = _mean_sd([r[name]["false alarms/week"] for r in runs])
            cal_mean, _ = _mean_sd([r[name]["cal alarms/device"] for r in runs])
            zero_total = sum(r[name]["cal zero-alarm devices"] for r in runs)
            sw_vals = [r[name]["site_wide %"] for r in runs if r[name]["site_wide %"] is not None]
            sw_mean, sw_sd = _mean_sd(sw_vals)
            roles_out: dict[str, Any] = {}
            for role in UNIQUE_ROLES:
                vals = [r[name][f"{role} %"] for r in runs if r[name][f"{role} %"] is not None]
                r_mean, r_sd = _mean_sd(vals)
                delays = [d for r in runs for d in r[name]["delays_by_role"][role]]
                roles_out[role] = {
                    "caught_mean": round(r_mean, 4),
                    "caught_sd": round(r_sd, 4),
                    "caught_n": len(delays),
                    "median_delay_min": round(statistics.median(delays), 1) if delays else None,
                    "test_fa_total": sum(r[name]["role_fa"][role] for r in runs),
                }
            det_summary[name] = {
                "fa_week_mean": round(fa_mean, 4),
                "fa_week_sd": round(fa_sd, 4),
                "cal_fa_per_device_mean": round(cal_mean, 4),
                "cal_zero_pct": round(100.0 * zero_total / (num_runs * fleet_size), 2),
                "site_wide_mean": round(sw_mean, 4),
                "site_wide_sd": round(sw_sd, 4),
                "roles": roles_out,
            }
        paired_out = [
            paired_diff(runs, left, right, "false alarms/week") for left, right in PAIRED_CHECKS
        ]
        payload["witnesses"][witness] = {"detectors": det_summary, "paired_fa": paired_out}
    return payload


def _fmt_delay(value: float | None) -> str:
    return f"{value:.0f}" if value is not None else "-"


def print_report(summary: dict[str, Any]) -> None:
    meta = summary["meta"]
    print(
        f"SIMULATED DATA: mean (SD) over {meta['runs']} runs, "
        f"{meta['fleet_size']} devices on {meta['sites']} sites "
        f"(nominal fleet budget: {meta['nominal_fleet_fa_per_week']:.2f} FA/wk)"
    )
    for witness in WITNESSES:
        block = summary["witnesses"][witness]
        print(f"\noutage witness: {witness}")
        print(
            f"{'detector':<14}{'FA/wk':>12}{'cal/dev':>9}{'zero%':>7}"
            f"{'server %':>13}{'reception %':>14}{'laptop %':>12}{'site-wide %':>14}"
        )
        for name in DETECTORS:
            d = block["detectors"][name]
            r = d["roles"]
            print(
                f"{name:<14}"
                f"{d['fa_week_mean']:>5.1f} ({d['fa_week_sd']:.1f})"
                f"{d['cal_fa_per_device_mean']:>9.2f}"
                f"{d['cal_zero_pct']:>6.1f}%"
                f"{r['server']['caught_mean']:>6.1f} ({r['server']['caught_sd']:.1f})"
                f"{r['reception']['caught_mean']:>7.1f} ({r['reception']['caught_sd']:.1f})"
                f"{r['laptop']['caught_mean']:>5.1f} ({r['laptop']['caught_sd']:.1f})"
                f"{d['site_wide_mean']:>7.1f} ({d['site_wide_sd']:.1f})"
            )
        print("per-role median delay (min, caught attacks only; '-' = none caught):")
        print(f"{'detector':<14}{'server':>10}{'reception':>12}{'laptop':>10}")
        for name in DETECTORS:
            r = block["detectors"][name]["roles"]
            print(
                f"{name:<14}"
                f"{_fmt_delay(r['server']['median_delay_min']):>10}"
                f"{_fmt_delay(r['reception']['median_delay_min']):>12}"
                f"{_fmt_delay(r['laptop']['median_delay_min']):>10}"
            )
        print(f"paired FA/wk diffs (same {meta['runs']} fleets, df={meta['runs'] - 1}):")
        for p in block["paired_fa"]:
            t_str = f"{p['t_stat']:.2f}" if p["t_stat"] is not None else "n/a"
            print(
                f"  {p['left']} - {p['right']}: "
                f"{p['mean_diff']:+.2f} (SD {p['sd_diff']:.2f}, t={t_str}, "
                f"pos {p['positive_runs']}/{p['total_runs']})"
            )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run Silence Witness simulated comparison.")
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS, help="number of seeded runs")
    parser.add_argument(
        "--export-js",
        type=Path,
        default=None,
        help="write summary JSON as `window.SILENCE_WITNESS_DATA = ...;` for simulator.html",
    )
    args = parser.parse_args(argv)
    summary = summarize(args.runs)
    if args.export_js is not None:
        text = (
            "// Generated by experiment.py from simulated data. Do not edit by hand.\n"
            f"window.SILENCE_WITNESS_DATA = {json.dumps(summary, indent=2, allow_nan=False)};\n"
        )
        args.export_js.write_text(text, encoding="utf-8", newline="\n")
    print_report(summary)


if __name__ == "__main__":
    main()
