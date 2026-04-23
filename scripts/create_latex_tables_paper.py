#!/usr/bin/env python3
"""
> create_latex_tables_paper.py 

-----------------
Call for table 1/2 (main experiment results) of ICML paper:
> python scripts/create_latex_tables_paper.py --fields train_acc test_acc "planning_bfs_1000000/perc_correct" "planning_gbfs_goalcount_1000000/perc_correct" --col-names Train Test "Plan (bfs)" "Plan (gc)"

Call for table 3 (extra planning results) of ICML paper:
> python scripts/create_latex_tables_paper.py --split-tables --fields "planning_gbfs_goalcount_1000000/perc_correct" "planning_gbfs_goalcount_1000000/perc_inapplicable_plan" "planning_gbfs_goalcount_1000000/perc_bad_goal" "planning_gbfs_goalcount_1000000/perc_out_of_states+planning_gbfs_goalcount_1000000/perc_unsolvable" "planning_gbfs_goalcount_1000000/mean_plan_length{.1f}" "planning_gbfs_goalcount_1000000/max_plan_length{.1f}" "planning_gbfs_goalcount_1000000/planning_time_sec{.4f}" "planning_gbfs_goalcount_1000000/num_generated_states{.0f}" --col-names Correct Inapplicable "Bad goal" Unsolved "Mean len" "Max len" "Time (s)" "\# states"

Call for table 6 (FP/FN app and goal) of ICML paper:
> python scripts/create_latex_tables_paper.py --split-tables --fields "planning_gbfs_goalcount_1000000/perc_correct" "planning_gbfs_goalcount_1000000/raw_fp_applicability{.1f}" "planning_gbfs_goalcount_1000000/raw_fn_applicability{.1f}" "planning_gbfs_goalcount_1000000/raw_fp_goal{.1f}" "planning_gbfs_goalcount_1000000/raw_fn_goal{.1f}" "planning_gbfs_goalcount_1000000/num_invalid_traces{.1f}" --col-names Correct "FP app" "FN app" "FP goal" "FN goal" "\# invalid states"

Call for table 8 (planning results vanilla transformer graph search) of ICML paper:
> python scripts/create_latex_tables_paper.py --split-tables --fields "planning_no-duplicates_gbfs_goalcount_1000000/perc_correct" "planning_no-duplicates_gbfs_goalcount_1000000/perc_inapplicable_plan" "planning_no-duplicates_gbfs_goalcount_1000000/perc_bad_goal" "planning_no-duplicates_gbfs_goalcount_1000000/perc_out_of_states+planning_no-duplicates_gbfs_goalcount_1000000/perc_unsolvable" "planning_no-duplicates_gbfs_goalcount_1000000/mean_plan_length{.1f}" "planning_no-duplicates_gbfs_goalcount_1000000/max_plan_length{.1f}" "planning_no-duplicates_gbfs_goalcount_1000000/planning_time_sec{.4f}" "planning_no-duplicates_gbfs_goalcount_1000000/num_generated_states{.0f}" --col-names Correct Inapplicable "Bad goal" Unsolved "Mean len" "Max len" "Time (s)" "\# states"

>>> New calls for KR paper:

Main table (1 and 2) of KR paper:
> python scripts/create_latex_tables_paper.py --fields-strips train_acc test_acc "planning_bfs_1000000/perc_correct" "planning_gbfs_ff_1000000/perc_correct" --fields-vanilla train_acc test_acc "planning_pddl_bfs_1000000/perc_correct" "planning_pddl_gbfs_ff_1000000/perc_correct" --col-names Train Test "Plan (bfs)" "Plan (FF)"

Extended planning results of KR paper:
> python scripts/create_latex_tables_paper.py --split-tables --fields-strips "planning_gbfs_ff_1000000/perc_correct" "planning_gbfs_ff_1000000/perc_inapplicable_plan" "planning_gbfs_ff_1000000/perc_bad_goal" "planning_gbfs_ff_1000000/perc_out_of_states+planning_gbfs_ff_1000000/perc_unsolvable" "planning_gbfs_ff_1000000/mean_plan_length{.1f}" "planning_gbfs_ff_1000000/max_plan_length{.1f}" "planning_gbfs_ff_1000000/planning_time_sec{.4f}" "planning_gbfs_ff_1000000/num_generated_states{.0f}" --fields-vanilla "planning_pddl_gbfs_ff_1000000/perc_correct" "planning_pddl_gbfs_ff_1000000/perc_inapplicable_plan" "planning_pddl_gbfs_ff_1000000/perc_bad_goal" "planning_pddl_gbfs_ff_1000000/perc_out_of_states+planning_pddl_gbfs_ff_1000000/perc_unsolvable" "planning_pddl_gbfs_ff_1000000/mean_plan_length{.1f}" "planning_pddl_gbfs_ff_1000000/max_plan_length{.1f}" "planning_pddl_gbfs_ff_1000000/planning_time_sec{.4f}" "planning_pddl_gbfs_ff_1000000/num_generated_states{.0f}" --col-names Correct Inapplicable "Bad goal" Unsolved "Mean len" "Max len" "Time (s)" "\# states"

-----------------

Generate LaTeX tables from experiment results by CALLING:
  python scripts/aggregate_experiment_results.py "<PATTERN>"

We parse the stdout of aggregate_experiment_results.py and build the LaTeX
tables in the same style as your current table, but with configurable columns.

Key features:
- Domain tables with two sizes (small/large) per domain.
- Rows: STRIPS 50/100/atoms, then Vanilla 50/100/atoms.
- Each cell prints: mean (best) with your "leading dot" style (e.g., .987),
  and "1.0" when the value is 1.
- Bolding rule (simple + consistent):
    - if mean == 1.0 => bold mean
    - if best == 1.0 => bold best

Configurable columns:
  --fields    train_acc test_acc planning_bfs_1000000/perc_correct ...
  --col-names Train Test "Plan (bfs)" ...

Planning fields use the syntax:
  <planning_folder>/<attribute_name>
Example:
  planning_gbfs_goalcount_1000000/perc_correct

Notes:
- This script relies on your aggregate_experiment_results.py output format:
    - name line: "- name: <experiment_name>"
    - root metric: "- train_acc: [...] - <mean> (best)" or "- ... - <mean> ±<std> (best)"
    - planning folder header: "> planning_xxx:"
    - planning metric: "        - perc_correct: [...] - <mean> (best)" (±std optional)
- You MUST edit the *_CALL patterns below to match your repo naming.
  I provide sane templates; adapt them to your exact experiment IDs.
"""

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

# ------------------------------------------------------------
# EDIT THESE PATTERNS (your provided calls)
# ------------------------------------------------------------

# Blocksworld
BLOCKSWORLD_SMALL_STRIPS_CALL = "experiments/blocksworld_5b_*_train_100000_p=50_ist=*_i=*_ip=f_lr=1.0e-02_b=16_g=0_qk=1.0e-04_wc=0_gc=0_bce=0.999-1.0_its=500000_val=20000_ckpt=t_s=**"
BLOCKSWORLD_SMALL_VANILLA_CALL = "experiments/vanilla_blocksworld_5b_all_*_train_100000_dm=512_h=8_L=4_ff=1024_pe=none_agg=stick_breaking_ml=4096_do=0.1_ado=0.1_norm=layernorm_pn=1_act=gelu_wd=0.0e+00_bce=0.999-1.0_is=0.02_lr=5.0e-05_b=16_gc=0_its=500000_val=20000_ckpt=t_s=**"
BLOCKSWORLD_LARGE_STRIPS_CALL = "experiments/blocksworld_8b_*_train_100000_p=100_ist=*_i=*_ip=f_lr=1.0e-02_b=64_g=0_qk=1.0e-04_wc=0_gc=0_bce=0.999-1.0_its=500000_val=20000_ckpt=t_s=**"
BLOCKSWORLD_LARGE_VANILLA_CALL = "experiments/vanilla_blocksworld_8b_all_*_train_100000_dm=512_h=8_L=4_ff=1024_pe=none_agg=stick_breaking_ml=4096_do=0.1_ado=0.1_norm=layernorm_pn=1_act=gelu_wd=0.0e+00_bce=0.999-1.0_is=0.02_lr=5.0e-05_b=64_gc=0_its=500000_val=20000_ckpt=t_s=**"

# Ferry
FERRY_SMALL_STRIPS_CALL = "experiments/ferry_5c_*_train_100000_p=50_ist=*_i=*_ip=f_lr=1.0e-02_b=16_g=0_qk=1.0e-04_wc=0_gc=0_bce=0.999-1.0_its=500000_val=20000_ckpt=t_s=**"
FERRY_SMALL_VANILLA_CALL = "experiments/vanilla_ferry_5c_all_*_train_100000_dm=512_h=8_L=4_ff=1024_pe=none_agg=stick_breaking_ml=4096_do=0.1_ado=0.1_norm=layernorm_pn=1_act=gelu_wd=0.0e+00_bce=0.999-1.0_is=0.02_lr=5.0e-05_b=16_gc=0_its=500000_val=20000_ckpt=t_s=**"
# I use lr=0.005 (since init-atoms uses a different lr) -> Therefore, I need to obtain results for init-state-50 and 100 by manually calling aggregate_experiment_results.py
FERRY_LARGE_STRIPS_CALL = "experiments/ferry_8c_*_train_100000_p=100_ist=*_i=*_ip=f_lr=5.0e-03_b=64_g=0_qk=1.0e-04_wc=0_gc=0_bce=0.999-1.0_its=500000_val=20000_ckpt=t_s=**"
FERRY_LARGE_VANILLA_CALL = "experiments/vanilla_ferry_8c_all_*_train_100000_dm=512_h=8_L=4_ff=1024_pe=none_agg=stick_breaking_ml=4096_do=0.1_ado=0.1_norm=layernorm_pn=1_act=gelu_wd=0.0e+00_bce=0.999-1.0_is=0.02_lr=5.0e-05_b=64_gc=0_its=500000_val=20000_ckpt=t_s=**"

# Npuzzle
NPUZZLE_SMALL_STRIPS_CALL = "experiments/npuzzle_5t_*_train_100000_p=50_ist=*_i=*_ip=f_lr=1.0e-02_b=16_g=0_qk=1.0e-04_wc=0_gc=0_bce=0.999-1.0_its=500000_val=20000_ckpt=t_s=**"
NPUZZLE_SMALL_VANILLA_CALL = "experiments/vanilla_npuzzle_5t_all_*_train_100000_dm=512_h=8_L=4_ff=1024_pe=none_agg=stick_breaking_ml=4096_do=0.1_ado=0.1_norm=layernorm_pn=1_act=gelu_wd=0.0e+00_bce=0.999-1.0_is=0.02_lr=5.0e-05_b=16_gc=0_its=500000_val=20000_ckpt=t_s=**"
NPUZZLE_LARGE_STRIPS_CALL = "experiments/npuzzle_8t_*_train_100000_p=100_ist=*_i=*_ip=f_lr=1.0e-02_b=64_g=0_qk=1.0e-04_wc=0_gc=0_bce=0.999-1.0_its=500000_val=20000_ckpt=t_s=**"
NPUZZLE_LARGE_VANILLA_CALL = "experiments/vanilla_npuzzle_8t_all_*_train_100000_dm=512_h=8_L=4_ff=1024_pe=none_agg=stick_breaking_ml=4096_do=0.1_ado=0.1_norm=layernorm_pn=1_act=gelu_wd=0.0e+00_bce=0.999-1.0_is=0.02_lr=5.0e-05_b=64_gc=0_its=500000_val=20000_ckpt=t_s=**"

# MazeFree
MAZE_SMALL_STRIPS_CALL = "experiments/mazefree_5x5_*_train_100000_p=50_ist=*_i=*_ip=f_lr=1.0e-02_b=16_g=0_qk=1.0e-04_wc=0_gc=0_bce=0.999-1.0_its=500000_val=20000_ckpt=t_s=**"
MAZE_SMALL_VANILLA_CALL = "experiments/vanilla_mazefree_5x5_all_*_train_100000_dm=512_h=8_L=4_ff=1024_pe=none_agg=stick_breaking_ml=4096_do=0.1_ado=0.1_norm=layernorm_pn=1_act=gelu_wd=0.0e+00_bce=0.999-1.0_is=0.02_lr=5.0e-05_b=16_gc=0_its=500000_val=20000_ckpt=t_s=**"
# We use traces l200 for mazefree 7x7 for both vanilla and strips transformer
MAZE_LARGE_STRIPS_CALL = "experiments/mazefree_7x7_*_train_100000_l200_p=100_ist=*_i=*_ip=f_lr=1.0e-02_b=64_g=0_qk=1.0e-04_wc=0_gc=0_bce=0.999-1.0_its=500000_val=20000_ckpt=t_s=**"
MAZE_LARGE_VANILLA_CALL = "experiments/vanilla_mazefree_7x7_all_*_train_100000_l200_dm=512_h=8_L=4_ff=1024_pe=none_agg=stick_breaking_ml=4096_do=0.1_ado=0.1_norm=layernorm_pn=1_act=gelu_wd=0.0e+00_bce=0.999-1.0_is=0.02_lr=5.0e-05_b=64_gc=0_its=500000_val=20000_ckpt=t_s=**"

# Logistics
LOGISTICS_SMALL_STRIPS_CALL = "experiments/logistics_3c_*_train_100000_p=50_ist=*_i=*_ip=f_lr=1.0e-02_b=16_g=0_qk=1.0e-04_wc=0_gc=0_bce=0.999-1.0_its=500000_val=20000_ckpt=t_s=**"
LOGISTICS_SMALL_VANILLA_CALL = "experiments/vanilla_logistics_3c_all_*_train_100000_dm=512_h=8_L=4_ff=1024_pe=none_agg=stick_breaking_ml=4096_do=0.1_ado=0.1_norm=layernorm_pn=1_act=gelu_wd=0.0e+00_bce=0.999-1.0_is=0.02_lr=5.0e-05_b=16_gc=0_its=500000_val=20000_ckpt=t_s=**"
LOGISTICS_LARGE_STRIPS_CALL = "experiments/logistics_5c4p_*_train_100000_p=100_ist=*_i=*_ip=f_lr=1.0e-02_b=64_g=0_qk=1.0e-04_wc=0_gc=0_bce=0.999-1.0_its=500000_val=20000_ckpt=t_s=**"
LOGISTICS_LARGE_VANILLA_CALL = "experiments/vanilla_logistics_5c4p_all_*_train_100000_dm=512_h=8_L=4_ff=1024_pe=none_agg=stick_breaking_ml=4096_do=0.1_ado=0.1_norm=layernorm_pn=1_act=gelu_wd=0.0e+00_bce=0.999-1.0_is=0.02_lr=5.0e-05_b=64_gc=0_its=500000_val=20000_ckpt=t_s=**"


# ------------------------------------------------------------
# Domain/table specification
# ------------------------------------------------------------

@dataclass(frozen=True)
class DomainSpec:
    title: str

    size1_label: str
    size1_strips_call: str
    size1_vanilla_call: str

    size2_label: str
    size2_strips_call: str
    size2_vanilla_call: str


BLOCKSWORLD = DomainSpec(
    "Blocksworld", "5 blocks",
    BLOCKSWORLD_SMALL_STRIPS_CALL, BLOCKSWORLD_SMALL_VANILLA_CALL,
    "8 blocks",
    BLOCKSWORLD_LARGE_STRIPS_CALL, BLOCKSWORLD_LARGE_VANILLA_CALL,
)
FERRY = DomainSpec(
    "Ferry", "5 cars",
    FERRY_SMALL_STRIPS_CALL, FERRY_SMALL_VANILLA_CALL,
    "8 cars",
    FERRY_LARGE_STRIPS_CALL, FERRY_LARGE_VANILLA_CALL,
)
NPUZZLE = DomainSpec(
    "Npuzzle", "5 tiles",
    NPUZZLE_SMALL_STRIPS_CALL, NPUZZLE_SMALL_VANILLA_CALL,
    "8 tiles",
    NPUZZLE_LARGE_STRIPS_CALL, NPUZZLE_LARGE_VANILLA_CALL,
)
MAZE = DomainSpec(
    "Maze", "5x5",
    MAZE_SMALL_STRIPS_CALL, MAZE_SMALL_VANILLA_CALL,
    "7x7",
    MAZE_LARGE_STRIPS_CALL, MAZE_LARGE_VANILLA_CALL,
)
LOGISTICS = DomainSpec(
    "Logistics", "3 cities",
    LOGISTICS_SMALL_STRIPS_CALL, LOGISTICS_SMALL_VANILLA_CALL,
    "5 cities",
    LOGISTICS_LARGE_STRIPS_CALL, LOGISTICS_LARGE_VANILLA_CALL,
)

# Default grouping when NOT split
PART1 = [BLOCKSWORLD, FERRY, NPUZZLE]
PART2 = [MAZE, LOGISTICS]

# Grouping when --split-tables
SPLIT_GROUP_1 = [BLOCKSWORLD, FERRY]
SPLIT_GROUP_2 = [NPUZZLE, MAZE]
SPLIT_GROUP_3 = [LOGISTICS]

MODEL_ROWS = [
    ("STRIPS 50 states",  "strips",  "init-state-50"),
    ("STRIPS 100 states", "strips",  "init-state-100"),
    ("STRIPS atoms",      "strips",  "init-atoms"),
    ("Vanilla 50 states", "vanilla", "init-state-50"),
    ("Vanilla 100 states","vanilla", "init-state-100"),
    ("Vanilla atoms",     "vanilla", "init-atoms"),
]


# ------------------------------------------------------------
# Parsing aggregate_experiment_results.py output
# ------------------------------------------------------------

_METRIC_LINE_RE = re.compile(
    r'^\s*-\s*(?P<key>[^:]+)\s*:\s*\[.*?\]\s*-\s*(?P<mean>[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)'
    r'(?:\s*±\s*[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)?'
    r'\s*\((?P<best>[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)\)\s*$'
)
_NAME_LINE_RE = re.compile(r'^\s*-\s*name\s*:\s*(?P<name>.+?)\s*$')
_PLANNING_HDR_RE = re.compile(r'^\s*>\s*(?P<folder>[^:]+)\s*:\s*$')


def run_aggregator(aggregator_script: str, pattern: str) -> str:
    cmd = [sys.executable, aggregator_script, pattern]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        raise RuntimeError(
            f"Aggregator failed for pattern:\n  {pattern}\n\nSTDERR:\n{p.stderr}\n\nSTDOUT:\n{p.stdout}"
        )
    return p.stdout


def parse_aggregator_output(text: str) -> Dict[str, Dict[str, Tuple[float, float]]]:
    """
    Returns:
      experiments[name][metric_key] = (mean, best)

    Planning metrics are stored with keys:
      "{planning_folder}/{metric}"
    """
    experiments: Dict[str, Dict[str, Tuple[float, float]]] = {}
    cur_exp: Optional[str] = None
    cur_planning_folder: Optional[str] = None

    for raw in text.splitlines():
        line = raw.rstrip("\n")

        if line.strip().startswith("----------------------------------"):
            cur_planning_folder = None
            continue

        mname = _NAME_LINE_RE.match(line)
        if mname:
            cur_exp = mname.group("name").strip()
            experiments.setdefault(cur_exp, {})
            cur_planning_folder = None
            continue

        mph = _PLANNING_HDR_RE.match(line)
        if mph and cur_exp is not None:
            cur_planning_folder = mph.group("folder").strip()
            continue

        mmet = _METRIC_LINE_RE.match(line)
        if mmet and cur_exp is not None:
            key = mmet.group("key").strip()
            mean = float(mmet.group("mean"))
            best = float(mmet.group("best"))
            full_key = f"{cur_planning_folder}/{key}" if cur_planning_folder else key
            experiments[cur_exp][full_key] = (mean, best)

    return experiments


# ------------------------------------------------------------
# Selecting the correct experiment per row
# ------------------------------------------------------------

def select_experiment_name(exps: Dict[str, Dict[str, Tuple[float, float]]], init_tag: str) -> Optional[str]:
    cands: List[str] = [n for n in exps.keys() if init_tag in n]
    if not cands:
        return None
    cands.sort()
    if len(cands) > 1:
        print(f"[WARN] Multiple experiments match init={init_tag}: {cands}. Using {cands[0]}.", file=sys.stderr)
    return cands[0]


# ------------------------------------------------------------
# Field parsing: optional "{.Nf}" suffix
# ------------------------------------------------------------

_FIELD_FMT_RE = re.compile(r"^(?P<expr>.+?)\s*\{\s*\.(?P<n>\d+)\s*f\s*\}\s*$")


def split_field_and_fmtN(field: str) -> Tuple[str, Optional[int]]:
    """
    Accepts:
      - "train_acc"
      - "train_acc{.4f}"
      - "a+b{.4f}"
    Returns:
      (expr_without_fmt, N_override_or_None)
    """
    m = _FIELD_FMT_RE.match(field.strip())
    if not m:
        return field.strip(), None
    expr = m.group("expr").strip()
    n = int(m.group("n"))
    return expr, n


def default_decimals_for_expr(expr: str, base_precision: int, perc_precision: int) -> int:
    terms = [t.strip() for t in expr.split("+") if t.strip()]
    for t in terms:
        if "/perc_" in t or t.startswith("perc_") or t.endswith("perc_correct") or t.endswith("perc_bad_goal") \
           or t.endswith("perc_out_of_states") or t.endswith("perc_unsolvable") or t.endswith("perc_inapplicable_plan"):
            return perc_precision
    return base_precision


# ------------------------------------------------------------
# Field evaluation (including SUM with '+')
# ------------------------------------------------------------

def eval_field_expr(metrics: Dict[str, Tuple[float, float]], expr: str) -> Optional[Tuple[float, float]]:
    """
    expr can be:
      - "train_acc"
      - "planning_x/perc_correct"
      - "a+b+c"
    Returns (mean_sum, best_sum) if all terms exist; else None.
    """
    terms = [t.strip() for t in expr.split("+") if t.strip()]
    if not terms:
        return None
    mean_sum = 0.0
    best_sum = 0.0
    for t in terms:
        if t not in metrics:
            return None
        mean_t, best_t = metrics[t]
        mean_sum += float(mean_t)
        best_sum += float(best_t)
    return (mean_sum, best_sum)


# ------------------------------------------------------------
# LaTeX number formatting (adaptive decimals when using {.Nf})
# ------------------------------------------------------------

def _num_integer_digits(x: float) -> int:
    """
    M = number of integer digits of x (ignoring sign).
    For |x| < 1 => M = 0
    For |x| in [1, 9.999...] => M = 1, etc.
    """
    ax = abs(float(x))
    if ax < 1.0:
        return 0
    # int(ax) >= 1
    return len(str(int(ax)))


def _decimals_from_N(x: float, N: int) -> int:
    M = _num_integer_digits(x)
    d = N - M
    return d if d > 0 else 0


def _rounds_to_one(x: float, decimals: int) -> bool:
    try:
        return round(float(x), decimals) == 1.0
    except Exception:
        return False


def fmt_num_with_decimals(x: float, decimals: int) -> str:
    """
    - If rounds to 1.0 -> "1.0"
    - Else fixed decimals (decimals)
    - Drop leading zero for 0.xxx => ".xxx"
    """
    if _rounds_to_one(x, decimals):
        s = "1.0"
    else:
        s = f"{float(x):.{decimals}f}"

    if s.startswith("0."):
        s = s[1:]
    elif s.startswith("-0."):
        s = "-" + s[2:]
    return s


def bold_if_one(formatted: str) -> str:
    return f"\\textbf{{{formatted}}}" if formatted == "1.0" else formatted


def fmt_num(x: float, default_decimals: int, fmtN: Optional[int]) -> str:
    """
    If fmtN is provided (from "{.Nf}"):
      use decimals = max(0, N - M(x)) where M is integer-digit count.
    Else:
      use default_decimals.
    """
    if fmtN is None:
        dec = default_decimals
    else:
        dec = _decimals_from_N(x, fmtN)
    return fmt_num_with_decimals(x, dec)


def fmt_cell(mean_best: Tuple[float, float], default_decimals: int, fmtN: Optional[int]) -> str:
    mean, best = mean_best
    s_mean = bold_if_one(fmt_num(mean, default_decimals, fmtN))
    s_best = bold_if_one(fmt_num(best, default_decimals, fmtN))
    return f"{s_mean} ({s_best})"


# ------------------------------------------------------------
# Collecting metrics for a (domain, size)
# ------------------------------------------------------------

@dataclass(frozen=True)
class SizeRuns:
    label: str
    strips_call: str
    vanilla_call: str


def get_size_runs(domain: DomainSpec, which: int) -> SizeRuns:
    if which == 1:
        return SizeRuns(domain.size1_label, domain.size1_strips_call, domain.size1_vanilla_call)
    if which == 2:
        return SizeRuns(domain.size2_label, domain.size2_strips_call, domain.size2_vanilla_call)
    raise ValueError("which must be 1 or 2")


def collect_family_exps(aggregator_script: str, call_pattern: str) -> Dict[str, Dict[str, Tuple[float, float]]]:
    out = run_aggregator(aggregator_script, call_pattern)
    return parse_aggregator_output(out)


# ------------------------------------------------------------
# Build tabulars
# ------------------------------------------------------------

def latex_tabular_two_sizes(domain: DomainSpec,
                           fields_raw_strips: List[str],
                           fields_raw_vanilla: List[str],
                           col_names: List[str],
                           aggregator_script: str,
                           base_precision: int,
                           perc_precision: int) -> str:
    """
    One tabular with two sizes side-by-side.
    """
    fields_strips: List[Tuple[str, Optional[int]]] = [split_field_and_fmtN(f) for f in fields_raw_strips]
    fields_vanilla: List[Tuple[str, Optional[int]]] = [split_field_and_fmtN(f) for f in fields_raw_vanilla]
    F = len(fields_strips)
    if F != len(col_names):
        raise ValueError("--fields-strips, --fields-vanilla and --col-names must have the same length.")

    exps1_strips = collect_family_exps(aggregator_script, domain.size1_strips_call)
    exps1_vanilla = collect_family_exps(aggregator_script, domain.size1_vanilla_call)
    exps2_strips = collect_family_exps(aggregator_script, domain.size2_strips_call)
    exps2_vanilla = collect_family_exps(aggregator_script, domain.size2_vanilla_call)

    colspec = "@{}l" + ("c" * (2 * F)) + "@{}"

    lines: List[str] = []
    lines.append("\\begin{tabular}{" + colspec + "}")
    lines.append("\\toprule")
    lines.append(f" & \\multicolumn{{{2*F}}}{{c}}{{{domain.title}}} \\\\")
    lines.append(f" & \\multicolumn{{{F}}}{{c}}{{{domain.size1_label}}} & \\multicolumn{{{F}}}{{c}}{{{domain.size2_label}}} \\\\")
    lines.append(f"\\cmidrule(lr){{2-{1+F}}}\\cmidrule(lr){{{2+F}-{1+2*F}}}")

    header_cols = " & ".join(col_names + col_names)
    lines.append(f"Model & {header_cols} \\\\")
    lines.append("\\midrule")

    for row_label, model_kind, init_tag in MODEL_ROWS:
        if model_kind == "strips":
            exp1 = select_experiment_name(exps1_strips, init_tag)
            exp2 = select_experiment_name(exps2_strips, init_tag)
            m1 = exps1_strips.get(exp1, {}) if exp1 else {}
            m2 = exps2_strips.get(exp2, {}) if exp2 else {}
            fields = fields_strips
        else:
            exp1 = select_experiment_name(exps1_vanilla, init_tag)
            exp2 = select_experiment_name(exps2_vanilla, init_tag)
            m1 = exps1_vanilla.get(exp1, {}) if exp1 else {}
            m2 = exps2_vanilla.get(exp2, {}) if exp2 else {}
            fields = fields_vanilla

        row_cells: List[str] = [row_label]

        # size1
        for expr, fmtN in fields:
            mb = eval_field_expr(m1, expr)
            if mb is None:
                row_cells.append("")
            else:
                dec_default = default_decimals_for_expr(expr, base_precision, perc_precision)
                row_cells.append(fmt_cell(mb, dec_default, fmtN))

        # size2
        for expr, fmtN in fields:
            mb = eval_field_expr(m2, expr)
            if mb is None:
                row_cells.append("")
            else:
                dec_default = default_decimals_for_expr(expr, base_precision, perc_precision)
                row_cells.append(fmt_cell(mb, dec_default, fmtN))

        lines.append(" & ".join(row_cells) + " \\\\")
        if row_label == "STRIPS atoms":
            lines.append("\\midrule")

    lines.append("\\bottomrule")
    lines.append("\\end{tabular}")
    return "\n".join(lines)


def latex_tabular_one_size(domain_title: str,
                           size: SizeRuns,
                           fields_raw_strips: List[str],
                           fields_raw_vanilla: List[str],
                           col_names: List[str],
                           aggregator_script: str,
                           base_precision: int,
                           perc_precision: int) -> str:
    """
    One tabular for a single size (used when --split-tables).
    """
    fields_strips: List[Tuple[str, Optional[int]]] = [split_field_and_fmtN(f) for f in fields_raw_strips]
    fields_vanilla: List[Tuple[str, Optional[int]]] = [split_field_and_fmtN(f) for f in fields_raw_vanilla]
    F = len(fields_strips)
    if F != len(col_names):
        raise ValueError("--fields-strips, --fields-vanilla and --col-names must have the same length.")

    exps_strips = collect_family_exps(aggregator_script, size.strips_call)
    exps_vanilla = collect_family_exps(aggregator_script, size.vanilla_call)

    colspec = "@{}l" + ("c" * F) + "@{}"

    lines: List[str] = []
    lines.append("\\begin{tabular}{" + colspec + "}")
    lines.append("\\toprule")
    lines.append(f" & \\multicolumn{{{F}}}{{c}}{{{domain_title}}} \\\\")
    lines.append(f" & \\multicolumn{{{F}}}{{c}}{{{size.label}}} \\\\")
    lines.append(f"\\cmidrule(lr){{2-{1+F}}}")

    header_cols = " & ".join(col_names)
    lines.append(f"Model & {header_cols} \\\\")
    lines.append("\\midrule")

    for row_label, model_kind, init_tag in MODEL_ROWS:
        if model_kind == "strips":
            exp = select_experiment_name(exps_strips, init_tag)
            m = exps_strips.get(exp, {}) if exp else {}
            fields = fields_strips
        else:
            exp = select_experiment_name(exps_vanilla, init_tag)
            m = exps_vanilla.get(exp, {}) if exp else {}
            fields = fields_vanilla

        row_cells: List[str] = [row_label]

        for expr, fmtN in fields:
            mb = eval_field_expr(m, expr)
            if mb is None:
                row_cells.append("")
            else:
                dec_default = default_decimals_for_expr(expr, base_precision, perc_precision)
                row_cells.append(fmt_cell(mb, dec_default, fmtN))

        lines.append(" & ".join(row_cells) + " \\\\")
        if row_label == "STRIPS atoms":
            lines.append("\\midrule")

    lines.append("\\bottomrule")
    lines.append("\\end{tabular}")
    return "\n".join(lines)


# ------------------------------------------------------------
# Table environments
# ------------------------------------------------------------

def latex_table(domains: List[DomainSpec],
                fields_strips: List[str],
                fields_vanilla: List[str],
                col_names: List[str],
                aggregator_script: str,
                base_precision: int,
                perc_precision: int,
                caption: str,
                label: str,
                split_tables: bool) -> str:
    parts: List[str] = []
    parts.append("\\begin{table*}[t]")
    parts.append(f"\\caption{{{caption}}}")
    parts.append("\\centering")
    parts.append("\\small")
    parts.append("")

    first = True
    for d in domains:
        if not first:
            parts.append("")
            parts.append("\\vspace{0.1cm}")
            parts.append("")
        first = False

        if not split_tables:
            parts.append(latex_tabular_two_sizes(
                domain=d,
                fields_raw_strips=fields_strips,
                fields_raw_vanilla=fields_vanilla,
                col_names=col_names,
                aggregator_script=aggregator_script,
                base_precision=base_precision,
                perc_precision=perc_precision,
            ))
        else:
            s1 = get_size_runs(d, 1)
            s2 = get_size_runs(d, 2)

            parts.append(latex_tabular_one_size(
                domain_title=d.title,
                size=s1,
                fields_raw_strips=fields_strips,
                fields_raw_vanilla=fields_vanilla,
                col_names=col_names,
                aggregator_script=aggregator_script,
                base_precision=base_precision,
                perc_precision=perc_precision,
            ))
            parts.append("")
            parts.append("\\vspace{0.1cm}")
            parts.append("")
            parts.append(latex_tabular_one_size(
                domain_title=d.title,
                size=s2,
                fields_raw_strips=fields_strips,
                fields_raw_vanilla=fields_vanilla,
                col_names=col_names,
                aggregator_script=aggregator_script,
                base_precision=base_precision,
                perc_precision=perc_precision,
            ))

    parts.append(f"\\label{{{label}}}")
    parts.append("\\end{table*}")
    return "\n".join(parts)


# ------------------------------------------------------------
# CLI
# ------------------------------------------------------------

def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--fields-strips", nargs="+", required=True,
        help=(
            "List of fields to place as columns for the STRIPS transformer. "
            "Supports optional format suffix: field{.Nf} with adaptive decimals. "
            "Supports SUM with '+': a+b."
        )
    )
    ap.add_argument(
        "--fields-vanilla", nargs="+", required=True,
        help=(
            "List of fields to place as columns for the vanilla transformer. "
            "Supports optional format suffix: field{.Nf} with adaptive decimals. "
            "Supports SUM with '+': a+b."
        )
    )
    ap.add_argument(
        "--col-names", nargs="+", required=True,
        help="Column display names for both vanilla and strips transformer. Use quotes for spaces."
    )
    ap.add_argument(
        "--aggregator-script", default="scripts/aggregate_experiment_results.py",
        help="Path to aggregate_experiment_results.py"
    )
    ap.add_argument(
        "--precision", type=int, default=3,
        help="Default decimals for non-percentage metrics (default: 3)."
    )
    ap.add_argument(
        "--perc-precision", type=int, default=2,
        help="Default decimals for percentage metrics (perc_*) (default: 2)."
    )
    ap.add_argument(
        "--split-tables", action="store_true",
        help="If set, use 3 tables (BW+Ferry, Npuzzle+Maze, Logistics) and one tabular per size."
    )
    ap.add_argument(
        "--caption1", default="\\textbf{NEW RESULTS}.",
        help="Caption for the first table."
    )
    ap.add_argument(
        "--caption2", default="\\textbf{NEW RESULTS} (continued).",
        help="Caption for the second table."
    )
    ap.add_argument(
        "--caption3", default="\\textbf{NEW RESULTS} (continued).",
        help="Caption for the third table (used only with --split-tables)."
    )
    ap.add_argument(
        "--label1", default="tab:results_part1",
        help="LaTeX label for the first table."
    )
    ap.add_argument(
        "--label2", default="tab:results_part2",
        help="LaTeX label for the second table."
    )
    ap.add_argument(
        "--label3", default="tab:results_part3",
        help="LaTeX label for the third table (used only with --split-tables)."
    )
    return ap.parse_args()


def main():
    args = parse_args()
    if len(args.fields_strips) != len(args.col_names) or len(args.fields_vanilla) != len(args.col_names) :
        raise ValueError("--fields-strips, --fields-vanilla and --col-names must have the same length.")

    if not args.split_tables:
        t1 = latex_table(
            domains=PART1,
            fields_strips=args.fields_strips,
            fields_vanilla=args.fields_vanilla,
            col_names=args.col_names,
            aggregator_script=args.aggregator_script,
            base_precision=args.precision,
            perc_precision=args.perc_precision,
            caption=args.caption1,
            label=args.label1,
            split_tables=False,
        )
        t2 = latex_table(
            domains=PART2,
            fields_strips=args.fields_strips,
            fields_vanilla=args.fields_vanilla,
            col_names=args.col_names,
            aggregator_script=args.aggregator_script,
            base_precision=args.precision,
            perc_precision=args.perc_precision,
            caption=args.caption2,
            label=args.label2,
            split_tables=False,
        )
        print(t1)
        print("\n")
        print(t2)
    else:
        t1 = latex_table(
            domains=SPLIT_GROUP_1,
            fields_strips=args.fields_strips,
            fields_vanilla=args.fields_vanilla,
            col_names=args.col_names,
            aggregator_script=args.aggregator_script,
            base_precision=args.precision,
            perc_precision=args.perc_precision,
            caption=args.caption1,
            label=args.label1,
            split_tables=True,
        )
        t2 = latex_table(
            domains=SPLIT_GROUP_2,
            fields_strips=args.fields_strips,
            fields_vanilla=args.fields_vanilla,
            col_names=args.col_names,
            aggregator_script=args.aggregator_script,
            base_precision=args.precision,
            perc_precision=args.perc_precision,
            caption=args.caption2,
            label=args.label2,
            split_tables=True,
        )
        t3 = latex_table(
            domains=SPLIT_GROUP_3,
            fields_strips=args.fields_strips,
            fields_vanilla=args.fields_vanilla,
            col_names=args.col_names,
            aggregator_script=args.aggregator_script,
            base_precision=args.precision,
            perc_precision=args.perc_precision,
            caption=args.caption3,
            label=args.label3,
            split_tables=True,
        )
        print(t1)
        print("\n")
        print(t2)
        print("\n")
        print(t3)


if __name__ == "__main__":
    main()