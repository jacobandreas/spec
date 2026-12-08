"""Build truncated problem copies for the from-scratch baseline.

For each problem with n checkpoints and each k in 1..n, write
    $SPEC_ROOT/scratch_problems/k{k}/{problem}/
whose config.yaml keeps only checkpoints 1..k; every other file is a symlink
to the original problem. Running the harness in `one_shot` mode on k{k} then
gives the agent an empty workspace plus specs 1..k concatenated, and scores it
on checkpoint k's tests (which include regression tests for 1..k-1).
"""
import os
from pathlib import Path

import yaml

src_root = Path(os.environ["SCBENCH_PROBLEMS_PATH"])
dst_root = Path(os.environ["SPEC_ROOT"]) / "scratch_problems"

for problem in sorted(src_root.iterdir()):
    config_path = problem / "config.yaml"
    if not config_path.exists():
        continue
    config = yaml.safe_load(config_path.read_text())
    n = len(config["checkpoints"])
    for k in range(1, n + 1):
        dst = dst_root / f"k{k}" / problem.name
        dst.mkdir(parents=True, exist_ok=True)
        for entry in problem.iterdir():
            if entry.name != "config.yaml" and not (dst / entry.name).exists():
                (dst / entry.name).symlink_to(entry)
        truncated = dict(config)
        truncated["checkpoints"] = {
            name: cp for name, cp in config["checkpoints"].items() if cp["order"] <= k
        }
        (dst / "config.yaml").write_text(yaml.safe_dump(truncated, sort_keys=False))
    print(problem.name, n)
