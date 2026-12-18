"""Package only the public, offline simulation into a new directory."""

import argparse
from pathlib import Path

ASSETS = (
    "simulator.html",
    "simulator.js",
    "charts.js",
    "drift-view.js",
    "results_data.js",
    "presence_data.js",
    "drift_data.js",
    "anchor_data.js",
    "anchor-view.js",
    "anchor/checkpoint.ots",
    "presence-view.js",
    "lab.css",
    "lab.js",
    "clinic.webp",
    "art-pipeline.webp",
    "art-merkle.webp",
    "art-ransomware.webp",
    "_headers",
)


def build(source: Path, output: Path) -> None:
    files = {}
    for name in ASSETS:
        path = source / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing, empty or linked asset: {name}")
        files[name] = path.read_bytes()
    files["index.html"] = files["simulator.html"]
    output.mkdir()
    for name, content in files.items():
        (output / name).parent.mkdir(exist_ok=True)
        (output / name).write_bytes(content)
    print(f"{len(files)} files, {sum(map(len, files.values())):,} bytes in {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, default=Path("dist"))
    build(Path(__file__).resolve().parent, parser.parse_args().output)
