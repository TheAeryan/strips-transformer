#!/usr/bin/env python3

"""
> Script I created for obtaining the best hyperparameter values from the hyperparameter tuning experiments of the vanilla transformer on bw 7b.

Grid-search aggregator for vanilla transformer experiments.

For every combination of:
  - d_model in [256, 512]
  - n_heads in [4, 8]
  - n_layers in [4, 8]
  - positional_encoding in ["sinusoidal", "rope", "stick-breaking"]
  - init_type in ["init-state-100", "init-atoms"]
(and multiple seeds via wildcard _s=*),

this script calls your existing aggregator:
  python scripts/aggregate_accuracy.py "<glob>"

Then it parses the printed block for "*_test.yaml" and extracts:
  mean = <float>

It reports:
  - mean test accuracy
  - mean test error = 1 - mean test accuracy
and prints the best config (highest mean test accuracy) separately for each init_type.
"""

from __future__ import annotations

import argparse
import itertools
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Dict, Tuple, List


# -------------------------
# Defaults (taken from your example IDs)
# -------------------------
DEFAULTS = dict(
    d_ff=1024,
    max_len=4096,
    rope_base=10000,
    dropout=0.1,
    attn_dropout=0.1,
    norm_type="layernorm",
    pre_norm=1,
    activation="gelu",
    weight_decay="0.0e+00",   # keep formatting identical to your IDs
    bce_weight=0.999,
    focal_coeff=3,
    init_std=0.02,
    lr="5.0e-05",             # keep formatting identical to your IDs
    batch_size=64,
    grad_clip=0,
    train_steps=500000,
    val_period=20000,
    ckpt="t",
)

GRID = dict(
    d_model=[256, 512],
    n_heads=[4, 8],
    n_layers=[4, 8],
    pos_type=["sinusoidal", "rope", "stick-breaking"],  # logical types you care about
    init_type=["init-state-100", "init-atoms"],
)


@dataclass(frozen=True)
class Config:
    init_type: str
    pos_type: str          # logical: sinusoidal | rope | stick-breaking
    d_model: int
    n_heads: int
    n_layers: int


MEAN_RE = re.compile(r"^mean\s*=\s*([0-9]*\.[0-9]+|[0-9]+)\s*$", re.MULTILINE)


def pos_type_to_id_fields(pos_type: str) -> Tuple[str, str]:
    """
    Map your logical pos_type to the actual ID fields (pe, agg) used on disk.

    From your examples:
      - sinusoidal: pe=sinusoidal, agg=softmax
      - rope:       pe=rope,       agg=softmax  (+ _rb=...)
      - stick-breaking: pe=none,    agg=stick_breaking
    """
    pos_type = pos_type.strip().lower()
    if pos_type == "sinusoidal":
        return "sinusoidal", "softmax"
    if pos_type == "rope":
        return "rope", "softmax"
    if pos_type in {"stick-breaking", "stick_breaking", "stickbreaking"}:
        return "none", "stick_breaking"
    raise ValueError(f"Unknown pos_type: {pos_type}")


def build_experiment_glob(
    experiments_dir: Path,
    dataset_prefix: str,
    cfg: Config,
) -> str:
    """
    Reconstruct the experiment ID pattern, ending with _s=* (seed wildcard),
    matching your naming scheme.
    """
    pe, agg = pos_type_to_id_fields(cfg.pos_type)

    train_dataset_stem = f"{dataset_prefix}_{cfg.init_type}_train"

    exp_id = (
        f"vanilla_{train_dataset_stem}_"
        f"dm={cfg.d_model}_h={cfg.n_heads}_L={cfg.n_layers}_ff={DEFAULTS['d_ff']}_"
        f"pe={pe}_agg={agg}_ml={DEFAULTS['max_len']}"
    )

    # rope adds rope base
    if pe == "rope":
        exp_id += f"_rb={DEFAULTS['rope_base']:g}"

    exp_id += (
        f"_do={DEFAULTS['dropout']:g}_ado={DEFAULTS['attn_dropout']:g}"
        f"_norm={DEFAULTS['norm_type']}_pn={int(DEFAULTS['pre_norm'])}_act={DEFAULTS['activation']}"
        f"_wd={DEFAULTS['weight_decay']}_"
        f"bce={DEFAULTS['bce_weight']}-{DEFAULTS['focal_coeff']}_"
        f"is={DEFAULTS['init_std']:g}_"
        f"lr={DEFAULTS['lr']}_b={DEFAULTS['batch_size']}_gc={DEFAULTS['grad_clip']}_"
        f"its={DEFAULTS['train_steps']}_val={DEFAULTS['val_period']}_ckpt={DEFAULTS['ckpt']}_s=*"
    )

    return str(experiments_dir / exp_id)


def run_aggregate_and_get_test_mean(
    aggregator_script: Path,
    exp_glob: str,
) -> Optional[float]:
    """
    Runs:
      python scripts/aggregate_accuracy.py "<exp_glob>"
    and parses the *test.yaml block to extract mean.
    Returns None if the call fails or parsing fails.
    """
    cmd = [sys.executable, str(aggregator_script), exp_glob]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except Exception:
        return None

    if proc.returncode != 0:
        return None

    out = proc.stdout

    # Select the block whose header line contains "_test.yaml"
    blocks = re.split(r"(?m)^\s*>\s*", out)
    for b in blocks:
        b = b.strip()
        if not b:
            continue
        first_line = b.splitlines()[0].strip()
        if "_test.yaml" in first_line:
            m = MEAN_RE.search(b)
            if m:
                try:
                    return float(m.group(1))
                except ValueError:
                    return None
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--experiments-dir",
        type=Path,
        default=Path("experiments"),
        help='Path to experiments folder (default: "experiments")',
    )
    ap.add_argument(
        "--aggregator-script",
        type=Path,
        default=Path("scripts/aggregate_accuracy.py"),
        help='Path to your aggregate script (default: "scripts/aggregate_accuracy.py")',
    )
    ap.add_argument(
        "--dataset-prefix",
        type=str,
        default="blocksworld_7b",
        help='Prefix used in the dataset stem, e.g. "blocksworld_7b" (default)',
    )
    ap.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Print top-k configs per init_type (default: 5)",
    )
    ap.add_argument(
        "--print-globs-on-missing",
        action="store_true",
        help="If set, prints the full glob for missing runs (can be long).",
    )
    args = ap.parse_args()

    aggregator_script: Path = args.aggregator_script
    if not aggregator_script.exists():
        print(f"[ERROR] aggregator script not found: {aggregator_script}", file=sys.stderr)
        return 2

    results: Dict[str, List[Tuple[Config, float, float]]] = {k: [] for k in GRID["init_type"]}
    missing: List[Tuple[Config, str]] = []

    for init_type, pos_type, dm, h, L in itertools.product(
        GRID["init_type"],
        GRID["pos_type"],
        GRID["d_model"],
        GRID["n_heads"],
        GRID["n_layers"],
    ):
        cfg = Config(init_type=init_type, pos_type=pos_type, d_model=dm, n_heads=h, n_layers=L)
        exp_glob = build_experiment_glob(args.experiments_dir, args.dataset_prefix, cfg)

        mean_test_acc = run_aggregate_and_get_test_mean(aggregator_script, exp_glob)
        if mean_test_acc is None:
            missing.append((cfg, exp_glob))
            continue

        mean_test_err = 1.0 - mean_test_acc
        results[init_type].append((cfg, mean_test_acc, mean_test_err))

    # Sort + report
    print("\n============================")
    print("Aggregated mean test results")
    print("============================")

    for init_type in GRID["init_type"]:
        rows = results[init_type]
        rows.sort(key=lambda x: x[1], reverse=True)  # by mean test accuracy desc

        print(f"\n--- init_type = {init_type} ---")
        if not rows:
            print("No results found.")
            continue

        best_cfg, best_acc, best_err = rows[0]
        print("BEST:")
        print(
            f"  pos={best_cfg.pos_type:>13}  dm={best_cfg.d_model:>3}  "
            f"h={best_cfg.n_heads:>2}  L={best_cfg.n_layers:>2}  "
            f"mean_test_acc={best_acc:.6f}  mean_test_err={best_err:.6f}"
        )

        k = max(1, int(args.top_k))
        print(f"\nTop-{k}:")
        for cfg, acc, err in rows[:k]:
            print(
                f"  pos={cfg.pos_type:>13}  dm={cfg.d_model:>3}  "
                f"h={cfg.n_heads:>2}  L={cfg.n_layers:>2}  "
                f"acc={acc:.6f}  err={err:.6f}"
            )

    if missing:
        print("\n----------------------------")
        print(f"Missing / unparsable runs: {len(missing)}")
        print("(showing up to 15)")
        for (cfg, glb) in missing[:15]:
            pe, agg = pos_type_to_id_fields(cfg.pos_type)
            if args.print_globs_on_missing:
                glob_str = glb
            else:
                glob_str = "(use --print-globs-on-missing to show)"
            print(
                f"  init={cfg.init_type:>13}  pos={cfg.pos_type:>13}  "
                f"(pe={pe}, agg={agg})  dm={cfg.d_model:>3} h={cfg.n_heads:>2} L={cfg.n_layers:>2}  {glob_str}"
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())