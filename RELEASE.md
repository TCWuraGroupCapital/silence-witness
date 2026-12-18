# Verify and package Silence Witness

Work in this simulator repository. Python 3.12 and Node 24 match CI.
The offline site needs only a browser. There are no runtime dependencies,
accounts, secrets, environment settings, APIs, cookies or database migrations.
Use only simulated data. The published files would be visible to everyone.

## Local checks in PowerShell

Use a development environment for the quality tools and Chrome. They are excluded
from the site. Stop at any failing command.

```powershell
python -m pip install ruff==0.17.6 mypy==1.19.1 playwright==1.62.0
python -m playwright install chrome
python -m mypy .
ruff check .
python -m unittest -v
Get-ChildItem *.js | ForEach-Object { node --check $_.Name; if ($LASTEXITCODE) { throw $_.Name } }
python build.py
python browser_check.py dist/index.html
```

The builder requires a new directory so old files never leak into a release.
For a second run use `python build.py dist-next` with a fresh name. Only use
output after a successful build. Open the resulting index.html locally.
Test the witness selectors, proof failure and reset at phone and desktop sizes.
The workflow in `.github/workflows/check.yml` also regenerates all three datasets
in temporary storage and checks byte equality. It never publishes.

## Anchoring (optional)

`python anchor.py --dry-run` checks the digest without network access. `python anchor.py` submits it once to OpenTimestamps calendars (only the 32-byte digest of synthetic data leaves the machine) and writes `anchor/` plus `anchor_data.js`; commit both. Later run `ots upgrade anchor/checkpoint.ots` then `python anchor.py --refresh`. If `experiment.py` ever changes the checkpoint hash, the page shows "anchor is for an older checkpoint" until you re-anchor. `build.py` ships `anchor/checkpoint.ots`.

## Hosting and rollback

Keep the simulator offline unless sharing and deployment have been approved.
For an approved Cloudflare Pages build from this repository, use no framework,
build command `python build.py`, output directory `dist`, Python 3.12 and no
secrets. Publish only that output. Keep automatic production releases off
until separately authorised. No Worker or Wrangler configuration is required.
Check both entry points, use browser developer tools to verify the
[Pages headers](https://developers.cloudflare.com/pages/configuration/headers/)
and ensure no unexpected network calls or console errors. The policy permits
inline styles for the existing charts and blocks inline scripts and framing.
Local file previews cannot test HTTP response headers.

Keep a copy of the previous verified site and commit ID. For local rollback,
reopen that copy. For a hosted rollback, obtain approval and restore the
previous verified deployment, then repeat the same smoke tests.
