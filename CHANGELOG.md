# Changelog

## 2026-12-18 (anchor)

- Added `anchor.py`: submits the 32-byte demo `checkpoint_hash` to OpenTimestamps public calendars and writes `anchor/checkpoint.ots`, `anchor/anchor.json` and `anchor_data.js`. Status is pending Bitcoin confirmation until `ots upgrade` succeeds. No wallet, fee or transaction of ours. Only a digest of synthetic data leaves the machine.
- Added an anchor block to the tamper lab (`anchor-view.js`), `test_anchor.py` (network-free), a browser assertion, and the new files in the `build.py` allowlist (subfolder supported). Benchmark output unchanged.

## 2026-12-18 (Studio v2)

- Added `model_digest`, `build_checkpoint`, and `verify_checkpoint` in `ledger.py` to commit `(epoch, tree_size, root, model_hash, prev_checkpoint)` and catch silent threshold tampering or tree truncation.
- Added `drift.py` (matched-FA budget sweep, extended-hours clinic study, and 7x24 `QuietModel` circadian surprise profiles) plus `test_drift.py` (6 tests; 39 total).
- Added zero-CDN inline SVG `charts.js` (grouped bars with SD whiskers, FA-vs-detection curve, standby sensitivity chart, interactive 168-hour heatmap, extended-hours bars, live 5-leaf RFC 9162 Merkle tree + checkpoint binding, and Topic 1/2 external evidence charts).
- Added `drift-view.js` with local CPU/storage/anchoring estimator, interactive Pyramid of Pain (Bianco, 2013; discussed in RFC 9424), and Topic 1/2 evidence filter.
- Consolidated `lab.css` into perceptual OKLCH tokens aligned with `docs/design.md`, added light/dark theme toggle, KPI strip, print-to-PDF rules, and replaced artwork with four zero-text WebP illustrations (`clinic.webp`, `art-pipeline.webp`, `art-merkle.webp`, `art-ransomware.webp`).
- Updated `build.py` allowlist (15 assets + `index.html`), `.github/workflows/check.yml`, and `browser_check.py`.

## 2026-12-18

- Added an interactive clinic timeline with four example days, a keyboard time control and signal interpretation.
- Redesigned the offline simulator and added original clinic artwork. Retained the two Python experiments and their data.
- Preserved device selection focus and invalid slot state. Clarified the local proof and the limits of network presence.
- Added an allowlisted static build, browser and packaging checks, type annotations, Pages headers and a verification workflow.
