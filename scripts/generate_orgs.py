"""Generate the fictional organisations (``make generate-orgs``).

Writes the 4 showcase organisations to ``data/showcase/`` and the evaluation set
(one per evaluation archetype, fixed seed) to ``data/eval_orgs/``. Deterministic:
``--check`` regenerates into a temporary folder and fails if anything differs from
the committed files.
"""

from __future__ import annotations

import argparse
import filecmp
import shutil
import sys
import tempfile
from pathlib import Path

from oluso.adapters.organisation_files import write_organisation
from oluso.config import project_root
from oluso.synthetic.generator import EVAL_SEED, eval_count, evaluation_set, showcase

ROOT = project_root()
SHOWCASE = ROOT / "data" / "showcase"
EVAL = ROOT / "data" / "eval_orgs"


def write_sets(showcase_root: Path, eval_root: Path) -> None:
    for root in (showcase_root, eval_root):
        if root.exists():
            shutil.rmtree(root)
    for profile, truth in showcase():
        write_organisation(showcase_root / profile.id, profile, truth)
    for profile, truth in evaluation_set(eval_count(), EVAL_SEED):
        write_organisation(eval_root / profile.id, profile, truth)


def _differences(a: Path, b: Path) -> list[str]:
    comparison = filecmp.dircmp(a, b)
    found = [*comparison.left_only, *comparison.right_only, *comparison.diff_files]
    for name in comparison.common_dirs:
        found += [f"{name}/{d}" for d in _differences(a / name, b / name)]
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare with the committed files")
    args = parser.parse_args()
    if not args.check:
        write_sets(SHOWCASE, EVAL)
        print(f"Wrote {SHOWCASE.relative_to(ROOT)} and {EVAL.relative_to(ROOT)}")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        fresh_showcase, fresh_eval = Path(tmp) / "showcase", Path(tmp) / "eval_orgs"
        write_sets(fresh_showcase, fresh_eval)
        diffs = _differences(SHOWCASE, fresh_showcase) + _differences(EVAL, fresh_eval)
    if diffs:
        print("Committed organisations differ from a fresh generation:", *diffs, sep="\n  ")
        return 1
    print("Committed organisations match a fresh generation.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
