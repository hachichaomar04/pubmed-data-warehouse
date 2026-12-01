"""Copy a small, representative sample of the PubMed XML files to data/sample/.

The sample is committed to GitHub so that anyone can run the pipeline without the
full course dataset. It mixes valid files with every kind of defect handled by the
ETL (repaired and quarantined files), chosen deterministically.

    python scripts/build_sample.py            # 100 files by default
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pubmed_dwh.xml_repair import parse_file  # noqa: E402

DATA = ROOT / "data"
SAMPLE = DATA / "sample"
TARGET = {"valid": 80, "repaired": 15, "quarantined": 5}


def main(total: int = 100) -> None:
    scale = total / sum(TARGET.values())
    quota = {k: max(1, round(v * scale)) for k, v in TARGET.items()}
    picked: dict[str, list[Path]] = {k: [] for k in quota}
    files = sorted(DATA.glob("*.xml"), key=lambda p: int(p.stem) if p.stem.isdigit() else p.stem)
    step = max(1, len(files) // (total * 3))
    # first pass: spread over the whole folder; second pass: fill the rarer statuses
    for candidates in (files[::step], files):
        for path in candidates:
            status = parse_file(path).status
            if status in picked and len(picked[status]) < quota[status] and path not in picked[status]:
                picked[status].append(path)
            if all(len(picked[k]) == quota[k] for k in quota):
                break
    if SAMPLE.exists():
        shutil.rmtree(SAMPLE)
    SAMPLE.mkdir(parents=True)
    for paths in picked.values():
        for p in paths:
            shutil.copy2(p, SAMPLE / p.name)
    print({k: len(v) for k, v in picked.items()}, "->", SAMPLE.relative_to(ROOT))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
