"""Does asking the clinic network "is this device still connected?" expose a killed agent?

Simulated. Reuses the main benchmark's fleets, attacks, splits, and alarm budget. Only the
witness changes: from "is the site up?" to "can the network still see this device?".
"""
import argparse
import json
import random
import statistics
from collections.abc import Callable
from pathlib import Path
from typing import Any

from detector import QuietModel, role_weight, timeout_weight
from experiment import (
    DAY,
    DEFAULT_RUNS,
    ROLES,
    SITES,
    TRAIN,
    UNIQUE_ROLES,
    paired_diff,
    score_fleet,
    simulate_site,
)

MISSED_SIGHTING = 0.01  # chance per slot that the network fails to see a connected device
MAX_SLEEP_SLOTS = 48  # a sleeping device stays connected for up to 8 hours
HEADLINE = {"standby": 0.5, "offsite": 0.3}
SWEEP = [(standby, offsite) for offsite in (0.0, 0.3) for standby in (0.0, 0.25, 0.5, 0.75)]
METHODS = ("site + role rule", "site + learned", "device + timeout", "device + role rule",
           "device + learned")
PAIRS = (
    ("device + learned", "site + learned"),
    ("device + learned", "device + timeout"),
    ("device + learned", "device + role rule"),
)


def simulate_presence(
    rng: random.Random,
    role: str,
    powered: list[bool],
    router: list[bool],
    standby: float,
    offsite: float,
) -> list[bool]:
    """Slots in which the clinic network sees the device.

    After each power-off the device may sleep while still connected (probability `standby`).
    Laptops spend a share of days (`offsite`) away, where the clinic network cannot see them.
    """
    if not 0 <= standby <= 1 or not 0 <= offsite <= 1:
        raise ValueError("standby and offsite must be between 0 and 1")
    away = False
    asleep_left = 0
    seen: list[bool] = []
    for slot, (on, up) in enumerate(zip(powered, router, strict=True)):
        if slot % DAY == 0:
            away = role == "laptop" and rng.random() < offsite
        if on:
            asleep_left = 0
        elif slot and powered[slot - 1]:
            asleep_left = rng.randint(1, MAX_SLEEP_SLOTS) if rng.random() < standby else 0
        connected = on or asleep_left > 0
        asleep_left = max(0, asleep_left - 1)
        seen.append(connected and up and not away and rng.random() > MISSED_SIGHTING)
    return seen


def run(seed: int, standby: float, offsite: float) -> dict[str, dict[str, Any]]:
    """Compare the site-level and device-level witnesses on one seeded fleet."""
    rng = random.Random(seed)
    presence_rng = random.Random(30_000 + seed)  # separate, so fleets match the main benchmark
    site_fleet, device_fleet = [], []
    for site_id in range(SITES):
        devices, router, powered = simulate_site(rng)
        for role, beats, on in zip(ROLES, devices, powered):
            seen = simulate_presence(presence_rng, role, on, router, standby, offsite)
            site_fleet.append((site_id, role, beats, router))
            device_fleet.append((site_id, role, beats, seen))

    def learned(_role: str, beats: list[bool], witness: list[bool]) -> Callable[[int], float]:
        return QuietModel(beats[:TRAIN], site_up=witness[:TRAIN]).weight

    rules: dict[str, Callable[[str, list[bool], list[bool]], Callable[[int], float]]] = {
        "timeout": lambda *_: timeout_weight,
        "role rule": lambda role, *_: role_weight(role),
        "learned": learned,
    }
    fleets = {"site": site_fleet, "device": device_fleet}
    results = {}
    for method in METHODS:
        witness, rule = method.split(" + ")
        fleet = fleets[witness]
        weights = [rules[rule](role, beats, track) for _, role, beats, track in fleet]
        results[method] = score_fleet(fleet, weights, seed)[1]
    return results


def summarize(num_runs: int = DEFAULT_RUNS) -> dict[str, Any]:
    """Run the sweep fixed in PLAN.md and average each setting over seeded fleets."""
    if isinstance(num_runs, bool) or not isinstance(num_runs, int) or num_runs < 1:
        raise ValueError("num_runs must be an integer >= 1")
    settings = []
    for standby, offsite in SWEEP:
        runs = [run(seed, standby, offsite) for seed in range(num_runs)]
        methods = {}
        for name in METHODS:
            row: dict[str, Any] = {
                "fa_week": round(statistics.mean(r[name]["false alarms/week"] for r in runs), 4)
            }
            for role in UNIQUE_ROLES:
                caught = [r[name][f"{role} %"] for r in runs if r[name][f"{role} %"] is not None]
                delays = [d for r in runs for d in r[name]["delays_by_role"][role]]
                row[role] = {
                    "caught_mean": round(statistics.mean(caught), 4),
                    "caught_sd": round(statistics.stdev(caught), 4) if len(caught) > 1 else 0.0,
                    "median_delay_min": statistics.median(delays) if delays else None,
                }
            methods[name] = row
        settings.append(
            {
                "standby": standby,
                "offsite": offsite,
                "methods": methods,
                "paired_laptop": [paired_diff(runs, a, b, "laptop %") for a, b in PAIRS],
                "paired_fa": [paired_diff(runs, a, b, "false alarms/week") for a, b in PAIRS],
            }
        )
    return {"simulated": True, "runs": num_runs, "headline": HEADLINE, "settings": settings}


def print_report(summary: dict[str, Any]) -> None:
    print(f"SIMULATED DATA: means over {summary['runs']} runs, 4-hour detection window")
    for s in summary["settings"]:
        print(f"\nconnected sleep {s['standby']:.0%}, laptop days off site {s['offsite']:.0%}")
        print(f"{'method':<20}{'FA/wk':>7}{'server %':>10}{'reception %':>13}{'laptop % (SD)':>16}")
        for name, row in s["methods"].items():
            lap = row["laptop"]
            print(
                f"{name:<20}{row['fa_week']:>7.2f}{row['server']['caught_mean']:>10.1f}"
                f"{row['reception']['caught_mean']:>13.1f}"
                f"{lap['caught_mean']:>9.1f} ({lap['caught_sd']:.1f})"
            )
        for label, key in (("laptop pts", "paired_laptop"), ("FA/wk", "paired_fa")):
            for p in s[key]:
                t = "n/a" if p["t_stat"] is None else f"{p['t_stat']:.2f}"
                print(f"  {label}: {p['left']} - {p['right']}: {p['mean_diff']:+.2f} (t={t})")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the device-presence witness experiment.")
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS, help="number of seeded runs")
    parser.add_argument("--export-js", type=Path, default=None, help="write data for simulator.html")
    args = parser.parse_args(argv)
    summary = summarize(args.runs)
    if args.export_js is not None:
        args.export_js.write_text(
            "// Generated by presence.py from simulated data. Do not edit by hand.\n"
            f"window.PRESENCE_DATA = {json.dumps(summary, indent=2, allow_nan=False)};\n",
            encoding="utf-8",
            newline="\n",
        )
    print_report(summary)


if __name__ == "__main__":
    main()
