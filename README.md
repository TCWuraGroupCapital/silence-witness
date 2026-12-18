# Silence Witness (simulation)

Tests one question: **can a small local model tell a device that is normally quiet from one whose security agent was stopped?**

> **Study-only notice:** This prototype runs on synthetic data. It is not real clinic evidence. Do not bundle `.git/`, `.ruff_cache/`, `.mypy_cache/`, or `__pycache__/` if archiving.

Python 3.10+ standard library only (verified on Python 3.12.10). No GPU, cloud service, external package downloads, real secrets, or network access.

## Interactive walkthrough

Open [Silence Witness](simulator.html) directly. Select **Agent stopped** and move from 10:50 to 11:00. Compare **Sleep on Wi-Fi** after the illustrative shift ends at 17:00. The weekday role rule in the separate benchmark runs until 18:00. The timeline uses four authored examples. Changing its time does not retrain the model.

Try the device check with 50% connected sleep and 30% off-site days. Compare detection with weekly false alarms before choosing a detector. In the tamper lab, change a slot, restore the ledger and then flip a proof value. The comparison root is local and has no independent timestamp.

See [release instructions](RELEASE.md) for QA dependencies, build, optional hosting and rollback. The editorial illustrations (`clinic.webp`, `art-pipeline.webp`, `art-merkle.webp`, `art-ransomware.webp`) are encoded as WebP at native 1344x756.

## Quick start (run inside `prototype/`)

```powershell
cd prototype
python -m unittest -v
python experiment.py --export-js results_data.js
python presence.py --export-js presence_data.js   # about 3 minutes
python drift.py --export-js drift_data.js         # about 40 seconds
```

Open `simulator.html` directly in a browser (offline, pure-JS SHA-256) to inspect the exported numbers, toggle witness modes, mutate a heartbeat record, and verify RFC 9162 Merkle inclusion proofs.

## Feature map

| File | Purpose |
|---|---|
| `ledger.py` | Hash chain per device (strictly typed, monotonic slots), RFC 9162 Merkle root, inclusion proof builder/verifier, canonical `model_digest`, and signed model-bound `build_checkpoint` / `verify_checkpoint` |
| `detector.py` | `QuietModel` (168 hour-of-week Laplace-smoothed buckets, optional outage masking), baselines (`timeout`, `opening hours`, `role rule`), continuous peak extraction, and threshold calibration |
| `experiment.py` | Seeded comparison of all four detectors across `router` and `peers` witnesses, site-wide kill check, paired false-alarm stats, demo ledger + model-bound checkpoint builder, and `--export-js` |
| `presence.py` | Follow-up experiment: site check against per-device network check, with a sweep of sleep and off-site rates |
| `drift.py` | Matched false-alarm budget sweep (`0, 1, 2, 3, 4, 6`), extended-hours clinic study (Tue/Thu late + Sat morning), and 7x24 `QuietModel` circadian surprise profile export |
| `test_drift.py` | 6 tests for `model_digest`, `build_checkpoint` / `verify_checkpoint` tamper cases, extended-hours schedules, and circadian profile bounds |
| `test_presence.py` | 12 tests for the follow-up, including failure paths and agreement with the main benchmark |
| `test_prototype.py` | 19 unit, contract, RFC 9162 reference, and regression tests (including seed 26) |
| `test_build.py` | 2 tests enforcing allowlisted packaging, fresh output folder, and empty/missing asset rejection |
| `results_data.js`, `presence_data.js`, `drift_data.js` | Generated single-source-of-truth snapshots exported by Python (do not edit by hand) |
| `simulator.html` | Offline interactive study lab (8 numbered bands, KPI strip, theme toggle, print-to-PDF) |
| `lab.css`, `lab.js` | Perceptual OKLCH design tokens (light/dark, matching `../docs/design.md`), timeline scenarios |
| `charts.js` | Zero-CDN inline SVG charts: grouped bars with SD whiskers, FA-vs-detection curve, standby sweep, 168-hour heatmap, extended-hours bars, live 5-leaf RFC 9162 Merkle tree, external evidence charts |
| `simulator.js`, `presence-view.js`, `drift-view.js` | Offline FIPS 180-4 SHA-256, canonical JSON checkpoint verifier, device-check view, local-model & evidence explorer, deployment estimator |
| `clinic.webp`, `art-pipeline.webp`, `art-merkle.webp`, `art-ransomware.webp` | Zero-text editorial illustrations (1344x756 WebP) |

## Result (simulated data, 20 seeded runs, 15 devices on 3 sites)

Fleet setup: 3 sites x 5 devices (1 server, 2 reception PCs, 2 laptops), 10-minute slots, 8-week train / 4-week calibration / 4-week test, 4-hour response window, 40 single-host attacks per device, 20 simultaneous site-wide kills per site. Nominal fleet false-alarm budget is **3.75 FA/wk** (1 alarm per device per 4-week calibration; `FA/wk` below is fleet-wide across all 15 devices). `Zero%` is the share of device-runs that produced 0 calibration alerts (from score ties tightening strict `>` cutoffs, or empty calibration-peak windows when running `>= 27` seeds such as seed 26). Mean (SD).

| Outage check | Detector | FA/wk | Cal/dev | Zero% | Server % | Reception % | Laptop % | Site-wide % |
|---|---|---|---|---|---|---|---|---|
| Always-on router | Fixed timeout | 5.7 (1.3) | 0.84 | 16.3% | 100.0 (0.0) | 0.0 (0.0) | 0.0 (0.0) | 100.0 (0.0) |
| | Opening-hours rule | 4.8 (1.5) | 0.72 | 27.7% | 39.2 (5.5) | 91.1 (2.1) | 0.4 (2.0) | 41.7 (6.0) |
| | Role rule (timeout srv + hours else) | 4.8 (1.5) | 0.71 | 29.0% | 100.0 (0.0) | 91.1 (2.1) | 0.4 (2.0) | 100.0 (0.0) |
| | Learned model | 6.6 (2.0) | 0.96 | 3.7% | 100.0 (0.0) | 89.7 (1.9) | 0.7 (1.4) | 100.0 (0.0) |
| Same-site peers | Fixed timeout | 5.7 (1.1) | 0.87 | 13.3% | 47.6 (5.2) | 0.0 (0.0) | 0.0 (0.0) | 0.0 (0.0) |
| | Opening-hours rule | 4.8 (1.5) | 0.72 | 27.7% | 39.2 (5.6) | 91.1 (2.1) | 0.4 (2.0) | 0.0 (0.0) |
| | Role rule (timeout srv + hours else) | 4.8 (1.4) | 0.74 | 26.3% | 47.6 (5.2) | 91.1 (2.1) | 0.4 (2.0) | 0.0 (0.0) |
| | Learned model | 6.6 (1.7) | 0.97 | 3.0% | 47.5 (5.2) | 89.7 (1.9) | 0.7 (1.4) | 0.0 (0.0) |

### Per-role median detection delay (minutes, caught attacks only)

Reported per role because pooling right-censored delays makes a timeout look faster simply by missing 100% of slower reception PCs (`-` = none caught).

| Outage check | Detector | Server | Reception | Laptop |
|---|---|---|---|---|
| Always-on router | Fixed timeout | 40 | - | - |
| | Opening-hours rule | 20 | 50 | 240 |
| | Role rule | 40 | 50 | 240 |
| | Learned model | 30 | 40 | 190 |
| Same-site peers | Fixed timeout | 30 | - | - |
| | Opening-hours rule | 20 | 50 | 240 |
| | Role rule | 30 | 50 | 240 |
| | Learned model | 20 | 40 | 190 |

### Paired false-alarm differences (same 20 fleets, df = 19)

| Outage check | Comparison | Mean diff (FA/wk) | SD | t | Positive runs |
|---|---|---|---|---|---|
| Always-on router | learned - opening hours | +1.76 | 1.62 | 4.86 | 17/20 |
| | learned - role rule | +1.76 | 1.38 | 5.73 | 17/20 |
| | learned - timeout | +0.89 | 1.58 | 2.51 | 13/20 |
| | timeout - opening hours | +0.88 | 1.53 | 2.56 | 14/20 |
| Same-site peers | learned - opening hours | +1.75 | 1.37 | 5.71 | 17/20 |
| | learned - role rule | +1.79 | 1.41 | 5.69 | 17/20 |
| | learned - timeout | +0.91 | 1.52 | 2.68 | 13/20 |
| | timeout - opening hours | +0.84 | 1.14 | 3.28 | 16/20 |

### Key takeaways

- **Witness design matters most.** Overnight a server has no awake peers, so switching from same-site peers to an always-on router raises server detection from 47.6% to 100.0% (`timeout`/`role rule`) and 47.5% to 100.0% (`learned`). `opening hours` stays at 39.2% under both because it ignores nights.
- **Simultaneous site-wide kills blind peer-only witnesses.** When all five endpoints at a site go silent together, every detector catches 0.0% under `peers`, versus 100.0% for `timeout`, `role rule`, and `learned` while the router stays up.
- **A simple role rule matches the model at lower false-alarm volume.** Under the `router` witness, `role rule` matches `learned` on servers (100.0%) and site-wide kills (100.0%), edges it on reception PCs (91.1% vs 89.7%), and produces 1.76 fewer FA/wk (`t = 5.73`, 17/20 runs; under `peers`, 1.79 fewer FA/wk, `t = 5.69`). Part of that gap is due to integer score ties tightening `role rule`'s effective calibration rate (0.71 vs 0.96 alarms/device). `learned` avoids manual role labels and detects caught servers and reception PCs 10 minutes faster.
- **All detectors fail on laptops** (< 1% caught) because irregular laptop schedules dominate calibration peaks.
- **Test-set exceedance:** all four detectors exceed the nominal 3.75 FA/wk fleet budget in testing (4.8 to 6.6 FA/wk) due to finite-sample order-statistic variance from selecting thresholds on 4 weeks of calibration data.

## Follow-up: ask the network about the device, not the site

The detectors above fail on laptops because a closed laptop and a killed agent are both just silent. `presence.py` changes only the witness: silence counts only while the clinic network still sees **that device** connected. It reuses `silence_scores` and `QuietModel` unchanged. The design and predictions were written in `../PLAN.md` before the first run.

Headline setting (assumed, not measured): half of power-offs leave the device asleep but connected, and laptops spend 30% of days away. Same 20 fleets, attacks, and alarm budget.

| Method | Laptop % (SD) | Reception % | Server % | FA/wk |
|---|---|---|---|---|
| Site check + role rule | 0.4 (2.0) | 91.1 | 100.0 | 4.8 |
| Site check + learned | 0.7 (1.4) | 89.7 | 100.0 | 6.6 |
| Device check + fixed timeout | 5.6 (7.8) | 2.0 | 100.0 | 6.3 |
| Device check + role rule | **42.8 (6.7)** | 93.4 | 100.0 | 5.6 |
| Device check + learned | **41.7 (7.5)** | 91.9 | 100.0 | 7.0 |

- **The device check is what helps.** Laptop detection rises by 41 points with the learned model. Across the sweep it reaches 38% to 94%.
- **The learned model needs a reason to exist.** It beats a plain timeout by 36 points, because it learns when connected sleep is normal. It does not beat the simple role rule (-1.1 points, t = -1.17) and raises 1.5 more false alarms a week (t = 4.16). Its advantage is needing no role labels.
- **With no connected sleep, a plain timeout is best** (94.5% of laptop kills with the device check, no sleep and no off-site days). The sleep rate at a real clinic decides which method to use, so measure it first.
- **More than half of laptop kills are still missed** at the headline setting.
- **Still blind:** laptops away from the clinic, and any attacker who takes the device off the network. Real networks also have randomised MAC addresses and stale DHCP leases, which are not simulated.
- **Read the comparison loosely.** Methods do not end up at equal false-alarm rates, the t values are not corrected for multiple tests, and each fleet has only 6 laptops. The role-rule comparison was added while coding and was not in the written plan, so treat it as exploratory.

## Follow-up 2: extended clinic hours and matched false-alarm curve (`drift.py`)

To test when a local model earns its keep without manual edits, `drift.py` runs (1) a calibration-budget sweep (`0, 1, 2, 3, 4, 6` alarms/device) over the same 20 standard fleets, and (2) an extended-hours clinic (mean `Mon/Wed/Fri 08:00-18:00 (+/-30 min)`, `Tue/Thu 08:00-20:30 (+/-30 min)`, `Sat 08:00-13:00 (+/-15 min)`; laptop weekend work probability `0.45` Sat / `0.15` Sun; router witness, 20 seeded runs).

| Detector (extended hours) | FA/wk | Server % | Reception % | Laptop % |
|---|---:|---:|---:|---:|
| `timeout` | 6.1 | 99.9 | 0.0 | 0.0 |
| `opening hours` (Mon-Fri 08-18) | 5.2 | 39.6 | 76.9 | 0.0 |
| `role rule` (Mon-Fri 08-18) | 5.0 | 99.9 | 76.9 | 0.0 |
| `learned` (`QuietModel`) | 7.4 | 99.9 | **91.0** | 1.0 |

- Paired reception difference (`learned - role rule`): **+14.19 pts** (`91.0417%` vs `76.8542%`, `SD 2.12`, `t = 29.96`, `20/20` runs) with zero manual rule changes.
- Paired false-alarm difference (`learned - role rule`): **+2.40 FA/wk** (`SD 1.53`, `t = 7.00`, `19/20` runs). An administrator who manually edits the role rule for late Tue/Thu and Saturday hours would recover the detection gap.
- On the standard-hours matched-FA curve (device check, 50% sleep, 30% off-site), `role rule` edges `learned` near ~10 FA/wk (`54.1%` at `10.3 FA/wk` vs `49.1%` at `10.2 FA/wk`). At `b = 6`, `role rule` plateaus at `56.4%` (`16.0 FA/wk`), while `learned` reaches `63.6%` (`24.0 FA/wk`) because it still scores evenings and weekends (`timeout` reaches `62.8%` at `21.0 FA/wk`).

## Method notes

- Training (8 weeks), calibration (4), and testing (4) are strictly ordered. `QuietModel` masks outage slots (`site_up[:TRAIN]`) during training to match scoring.
- Scoring runs continuously across all 16 weeks; each silence episode is assigned to the split in which it ends (avoiding Monday-00:00 slice-boundary resets).
- If a device records zero positive silence peaks in calibration (e.g. seed 26), `calibrate_peaks` returns `0.0` (any positive silence triggers) rather than raising.
- `experiment.py` also calls `ledger.py` in `build_demo_ledger()` to produce and verify a 5-device sample chain set, Merkle root, and RFC 9162 inclusion proof. `verify([], key)` returns `True` vacuously; `seal()` rejects empty ledgers, empty chains, and dict keys that do not match the head record's `device`.
- Weekly patch reboots are simulated on Tuesdays (day 1, 0-indexed from Monday). Only same-site witnesses (router or peers) are simulated, not cross-site peers.
- Note on 1-decimal rounding: `opening hours` server detection under `router` is exactly `39.25%`. Python's round-half-to-even prints `39.2%`, while JavaScript's `toFixed(1)` rounds half away from zero (`39.3%`) in `simulator.html`.

## Verify recipe

```powershell
cd prototype
python -B -m unittest -v
ruff check --no-cache --isolated . ..\check_report.py
$a = (python -B experiment.py) -join "`n"
$b = (python -B experiment.py) -join "`n"
$a -eq $b  # expect True
```

Then serve the folder (`python -m http.server 8123 --bind 127.0.0.1`), open `/simulator.html`, click every sleep and off-site button, and check that the percentage bars fill. Re-run `python presence.py --export-js presence_data.js` after changing any simulation code; `git diff presence_data.js` should be empty unless you meant to change results.

## Limits

**These make the device check look better than it would in a real clinic:**

- The simulated network knows the true power state, with only 1% of sightings missed.
- The attacker is passive. One who waits for a laptop to sleep, go home or leave the network would do much better.
- Sleep and off-site rates are assumed and never change between training and testing.
- The role rule's 08:00 to 18:00 hours closely match the simulated schedules, so its tie with the learned model may not carry over.
- 42% is one point in a 38% to 94% range set by those assumptions.

**General limits:**

- All data is simulated, so figures show mechanism behaviour, not real-organisation performance.
- An intruder who keeps heartbeats running is not detected. A pilot could use TPM-backed signing keys for device identity. The HMAC key here (`local-sim-hmac-2026`) is a public simulation stand-in, not a secret.
- **Anchoring:** `python anchor.py` sends only the 32-byte `checkpoint_hash` (synthetic data) to OpenTimestamps calendars and saves `anchor/checkpoint.ots`. The proof starts as pending: a calendar later aggregates it into a Bitcoin transaction (hours). Upgrade with `ots upgrade anchor/checkpoint.ots`, then `python anchor.py --refresh` to update the page, and check with `ots verify anchor/checkpoint.ots` (needs `opentimestamps-client` and a Bitcoin node or a block explorer). `python anchor.py --dry-run` makes no network call. Until upgraded, nothing is confirmed in Bitcoin. The proof shows this digest existed by that time, not that the logged events are true or complete.
- The 64-character hex Merkle root (32 bytes) is computed locally and **not published**. Like RFC 9162, `merkle_root` does not hash `tree_size` into the root; `build_checkpoint` now binds `tree_size`, `epoch`, `model_hash`, and `prev_checkpoint` alongside `root` locally (still never broadcast; production use should separate HMAC keys/domain tags from per-record heartbeats and replace HMAC with a TPM/HSM key). Anchoring (e.g. via OpenTimestamps or RFC 3161) proves existence by a time, not truth.
- Cutting the site router or WAN link blinds a same-site router witness; an independent remote collector is still needed.
- An independent append-only log could replace a public blockchain; the argument for a public chain is that no single party, including the client, can rewrite it.
- Heartbeat timestamps reveal when staff work; treat raw heartbeat logs as sensitive.
