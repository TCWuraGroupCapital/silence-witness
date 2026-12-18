"""Scores how surprising a device's silence is. Pure logic: no files, clock, or network."""
import math
from collections.abc import Callable

SLOTS_PER_HOUR = 6
HOURS_PER_WEEK = 168


def hour_of_week(slot: int) -> int:
    return (slot // SLOTS_PER_HOUR) % HOURS_PER_WEEK


class QuietModel:
    """Learns, per device, the chance of a heartbeat in each hour of the week.

    Optionally excludes whole-site outage slots (site_up[i] is False) so training matches scoring.
    Assumes history starts at slot `start` (default 0, Monday 00:00).
    """

    def __init__(
        self,
        history: list[bool],
        site_up: list[bool] | None = None,
        start: int = 0,
    ) -> None:
        if isinstance(start, bool) or not isinstance(start, int):
            raise TypeError("start must be an int")
        if not history:
            raise ValueError("history is empty")
        if site_up is not None and len(site_up) != len(history):
            raise ValueError("history and site_up lengths must match")
        seen, total = [1] * HOURS_PER_WEEK, [2] * HOURS_PER_WEEK  # Laplace smoothing
        for offset, beat in enumerate(history):
            if not isinstance(beat, bool):
                raise TypeError("history values must be bool")
            if site_up is not None:
                up = site_up[offset]
                if not isinstance(up, bool):
                    raise TypeError("site_up values must be bool")
                if not up:
                    continue
            hour = hour_of_week(start + offset)
            seen[hour] += int(beat)
            total[hour] += 1
        self.surprise = [-math.log(1.0 - s / t) for s, t in zip(seen, total)]

    def weight(self, slot: int) -> float:
        return self.surprise[hour_of_week(slot)]


def timeout_weight(slot: int) -> float:
    """Baseline 1: every silent slot counts the same."""
    return 1.0


def opening_hours_weight(slot: int) -> float:
    """Baseline 2: only silence on weekdays 08:00-18:00 counts."""
    hour = hour_of_week(slot)
    return 1.0 if hour < 120 and 8 <= hour % 24 < 18 else 0.0


def role_weight(role: str) -> Callable[[int], float]:
    """Baseline 3: fixed timeout for servers, opening hours for desktops and laptops."""
    if role == "server":
        return timeout_weight
    if role in ("reception", "laptop"):
        return opening_hours_weight
    raise ValueError(f"unknown role: {role}")


def silence_scores(
    beats: list[bool],
    site_up: list[bool],
    weight: Callable[[int], float],
    start: int = 0,
) -> list[float]:
    """Running score of the current silence. A whole-site outage pauses it: witnesses are down."""
    score = 0.0
    scores: list[float] = []
    for offset, (beat, up) in enumerate(zip(beats, site_up, strict=True)):
        if beat:
            score = 0.0
        elif up:
            step = weight(start + offset)
            if not math.isfinite(step) or step < 0:
                raise ValueError("weight must be finite and non-negative")
            score += step
        scores.append(score)
    return scores


def peak_episodes(scores: list[float]) -> list[tuple[int, float]]:
    """Return (end_index, max_score) for each contiguous run of strictly positive scores."""
    out: list[tuple[int, float]] = []
    peak = 0.0
    for idx, score in enumerate(scores):
        if score > 0:
            peak = max(peak, score)
        elif peak > 0:
            out.append((idx - 1, peak))
            peak = 0.0
    if peak > 0:
        out.append((len(scores) - 1, peak))
    return out


def peaks(scores: list[float]) -> list[float]:
    """Highest score of each separate silence."""
    return [peak for _, peak in peak_episodes(scores)]


def episodes(scores: list[float], threshold: float) -> int:
    """Number of separate silences that would raise an alert."""
    return sum(peak > threshold for peak in peaks(scores))


def calibrate_peaks(peak_values: list[float], budget: int) -> float:
    """Lowest threshold that keeps false alarms at or below budget.

    Returns 0.0 when no positive silences occurred or budget >= len(peak_values), meaning any
    strictly positive silence triggers an alert. Ties at ranked[budget] may hold strict `>`
    alerts below the nominal budget.
    """
    if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
        raise ValueError("budget must be a non-negative integer")
    if any(not math.isfinite(p) or p < 0 for p in peak_values):
        raise ValueError("peak values must be finite and non-negative")
    ranked = sorted(peak_values, reverse=True)
    return ranked[budget] if budget < len(ranked) else 0.0


def calibrate(score_sets: list[list[float]], budget: int) -> float:
    """Lowest threshold keeping total false alarms across score_sets at or below budget."""
    if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
        raise ValueError("budget must be a non-negative integer")
    if not score_sets:
        raise ValueError("score_sets is empty")
    return calibrate_peaks([p for scores in score_sets for p in peaks(scores)], budget)
