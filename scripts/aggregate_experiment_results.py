#!/usr/bin/env python3
"""
> agg_metrics_across_seeds.py

Aggregate metrics across:
  1) multiple experiments
  2) multiple seeds within each experiment

Input pattern (custom wildcard semantics):
- You pass ONE pattern that can contain:
    *   -> matches different experiment names (anything except path separator)
    **  -> matches seed values (typically the numeric part in ..._s=**)

Example call for blocksworld 5b: 
> python scripts/aggregate_experiment_results.py "experiments/blocksworld_5b_*_train_p=50_ist=*_i=*_ip=f_lr=1.0e-02_b=16_g=0_qk=1.0e-04_wc=0_gc=0_bce=0.999-1.0_its=500000_val=20000_ckpt=t_s=**"

How it works:
- We first turn your pattern into a real glob by replacing ** -> * (seed_glob_pattern),
  then we glob for matching directories.
- We then GROUP those directories by "experiment key", which is simply the matched
  directory path where the seed substring (the part matched by ** in your input
  pattern) is replaced by the literal "**".
  This ensures all seeds of the same experiment fall into the same group.

Output format (per experiment):
----------------------------------
- name: EXPERIMENT_NAME
- train_acc: [..] - mean ± std (best_seed_value)
- test_acc:  [..] - mean ± std (best_seed_value)

> planning_bfs_1000000:
        - perc_correct: [..] - mean ± std (best_seed_value)
        ...
----------------------------------

Skipping rules (robust):
- Root YAML metrics: only print a metric if the YAML file exists for ALL seeds of that experiment
  AND we can parse "accuracy:" from all of them.
- Planning folders: only consider planning folders that:
    1) match ^planning_(?P<alg>.+)_(?P<max>\\d+)$
    2) exist in ALL seeds of that experiment
    3) contain results.json in ALL seeds of that experiment
- Within a planning folder: only print a metric if it can be computed for ALL seeds
  (but keep other metrics of that same folder).

Precision:
- Most metrics use --precision (default 3 decimals).
- Percent planning metrics (perc_*) use 2 decimals.
"""

import sys
import os
import glob
import re
import json
import statistics


# -----------------------------
# Utilities
# -----------------------------

def _to_posix(p: str) -> str:
    return p.replace("\\", "/")


def find_experiment_dirs(glob_pattern: str):
    """Return sorted directories matching glob_pattern."""
    dirs = [d for d in glob.glob(glob_pattern) if os.path.isdir(d)]
    return sorted(dirs)


def list_root_yaml_files(exp_dir: str):
    """YAML files directly under exp_dir (exclude model.yaml)."""
    ymls = [os.path.basename(p) for p in glob.glob(os.path.join(exp_dir, "*.yaml"))]
    return sorted([f for f in ymls if f != "model.yaml"])


_accuracy_re = re.compile(r"^\s*accuracy\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*$")


def get_accuracy_fast(path: str) -> float:
    """Fast line scan for 'accuracy: <float>'."""
    with open(path, "r") as f:
        for line in f:
            m = _accuracy_re.match(line)
            if m:
                return float(m.group(1))
    raise KeyError(f"'accuracy' not found in {path!r}")


def mean_or_zero(xs):
    return statistics.mean(xs) if xs else 0.0

def std_or_zero(xs):
    return statistics.stdev(xs) if len(xs) >= 2 else 0.0


def parse_args_cli(argv):
    """
    Usage:
      agg_metrics_across_seeds.py <pattern_with_*_and_**> [--verbose] [--precision N]
    """
    if len(argv) < 2:
        print(f"Usage: {argv[0]} <pattern> [--verbose] [--precision N]")
        sys.exit(1)

    pattern = argv[1]
    verbose = False
    precision = 3

    i = 2
    while i < len(argv):
        a = argv[i]
        if a == "--verbose":
            verbose = True
            i += 1
        elif a == "--precision":
            if i + 1 >= len(argv):
                print("Error: --precision requires an integer argument.")
                sys.exit(1)
            try:
                precision = int(argv[i + 1])
            except ValueError:
                print("Error: --precision must be an integer.")
                sys.exit(1)
            if precision < 0:
                print("Error: --precision must be >= 0.")
                sys.exit(1)
            i += 2
        else:
            print(f"Unknown argument: {a}")
            print(f"Usage: {argv[0]} <pattern> [--verbose] [--precision N]")
            sys.exit(1)

    return pattern, verbose, precision


def fmt(x: float, precision: int):
    return f"{x:.{precision}f}"


def fmt_float(x: float, precision: int) -> str:
    """
    Custom float formatting:
    - 0 < x < 1   -> '.xyz'   (no leading zero)
    - x == 1      -> '1.0'
    - otherwise   -> standard fixed precision
    """
    eps = 10 ** (-(precision + 1))

    if abs(x - 1.0) < eps:
        return "1.0"

    s = f"{x:.{precision}f}"

    if s.startswith("0."):
        return s[1:]
    if s.startswith("-0."):
        return "-" + s[2:]

    return s


def fmt_list(xs, precision: int):
    return "[" + ", ".join(fmt(float(x), precision) for x in xs) + "]"


def extract_seed_from_dirname(d: str) -> int:
    """
    Extract seed from directory basename.
    Expected patterns include: "..._s=3", "..._s=3_..."
    """
    m = re.search(r"(?:^|_)s=(\d+)(?:_|$)", d)
    if not m:
        raise ValueError(f"Could not parse seed from dir name: {d}")
    return int(m.group(1))


def label_for_root_file(fname: str):
    if 'train' in fname:
        return "train_acc" 
    if 'test' in fname:
        return "test_acc"
    return fname


# -----------------------------
# Planning metrics (NEW FORMAT)
# -----------------------------

# Must match planning_<alg_name>_<max_nodes>, where <alg_name> may contain underscores.
# _PLANNING_DIR_RE = re.compile(r"^planning_(?P<alg>.+)_(?P<max>\d+)$")
_PLANNING_DIR_RE = re.compile(r"^planning_(.+)") # We now match any directory whose names starts with "planning_"

def list_planning_subdirs(exp_dir: str):
    """Return basenames of planning subdirs matching ^planning_(?P<alg>.+)_(?P<max>\\d+)$."""
    out = []
    try:
        names = os.listdir(exp_dir)
    except FileNotFoundError:
        return []
    for name in names:
        p = os.path.join(exp_dir, name)
        if os.path.isdir(p) and _PLANNING_DIR_RE.match(name):
            out.append(name)
    return sorted(out)


def _safe_read_json(path: str):
    with open(path, "r") as f:
        return json.load(f)


def _extract_status(problem_info_entry):
    if isinstance(problem_info_entry, dict):
        return problem_info_entry.get("status", None)
    if isinstance(problem_info_entry, str):
        return problem_info_entry
    return None


def _extract_float(problem_info_entry, key: str):
    if not isinstance(problem_info_entry, dict):
        return None
    v = problem_info_entry.get(key, None)
    if v is None:
        return None
    try:
        return float(v)
    except Exception:
        return None


def _mean_over_all_problems(problem_info: dict, key: str) -> float:
    """
    Mean of entry[key] over ALL problems (including non-correct),
    ignoring missing / non-numeric values.
    Returns -1 if no values exist.
    """
    xs = []
    for entry in (problem_info or {}).values():
        v = _extract_float(entry, key)
        if v is not None:
            xs.append(v)
    return float(mean_or_zero(xs)) if xs else -1


def get_planning_metrics(planning_dir: str):
    """
    Compute per-seed planning metrics for ONE planning folder.
    Returns dict with floats (including num_problems_tried as float for uniform printing).
    Raises FileNotFoundError if results.json missing (caller may skip folder).

    NEW: also aggregates additional per-problem metrics over ALL problems
         (including non-solved), while IGNORING missing metrics.
    """
    results_path = os.path.join(planning_dir, "results.json")
    if not os.path.isfile(results_path):
        raise FileNotFoundError(f"Missing results.json in planning dir: {planning_dir}")

    data = _safe_read_json(results_path) or {}
    problem_info = data.get("problem_info", {}) or {}

    # num_problems_tried (top-level authoritative; fallback computed)
    num_tried = data.get("num_problems_tried", None)
    if num_tried is None:
        statuses = [_extract_status(v) for v in problem_info.values()]
        num_tried = sum(1 for s in statuses if s is not None and s != "too_complex")

    # perc_* and plan length stats are expected top-level in new format
    perc_correct = data.get("perc_correct", None)
    perc_inapplicable_plan = data.get("perc_inapplicable_plan", None)
    perc_bad_goal = data.get("perc_bad_goal", None)
    perc_out_of_states = data.get("perc_out_of_states", None)
    perc_unsolvable = data.get("perc_unsolvable", None)

    mean_plan_length = data.get("mean_plan_length", None)
    min_plan_length = data.get("min_plan_length", None)
    max_plan_length = data.get("max_plan_length", None)

    # Additional existing metrics:
    # mean planning_time_sec and num_generated_states among problems with status="correct"
    correct_entries = []
    for _, entry in problem_info.items():
        if _extract_status(entry) == "correct":
            correct_entries.append(entry)

    if correct_entries:
        times = []
        gens = []
        for entry in correct_entries:
            t = _extract_float(entry, "planning_time_sec")
            g = _extract_float(entry, "num_generated_states")
            if t is not None:
                times.append(t)
            if g is not None:
                gens.append(g)
        planning_time_sec = float(mean_or_zero(times)) if times else 0.0
        num_generated_states = float(mean_or_zero(gens)) if gens else 0.0
    else:
        planning_time_sec = 0.0
        num_generated_states = 0.0

    # NEW: aggregate per-problem metrics over ALL problems, ignoring missing
    new_keys = [
        "applicability_fp",
        "applicability_fn",
        "goal_fp",
        "goal_fn",
        "num_invalid_traces",
        "denom_applicability",
        "denom_goal",
        "ground_truth_plan_len",
        "raw_fp_applicability",
        "raw_fn_applicability",
        "raw_fp_goal",
        "raw_fn_goal",
    ]
    aggregated_new = {k: _mean_over_all_problems(problem_info, k) for k in new_keys}

    return {
        "num_problems_tried": float(int(num_tried) if num_tried is not None else 0),
        "perc_correct": float(perc_correct) if perc_correct is not None else 0.0,
        "perc_inapplicable_plan": float(perc_inapplicable_plan) if perc_inapplicable_plan is not None else 0.0,
        "perc_bad_goal": float(perc_bad_goal) if perc_bad_goal is not None else 0.0,
        "perc_out_of_states": float(perc_out_of_states) if perc_out_of_states is not None else 0.0,
        "perc_unsolvable": float(perc_unsolvable) if perc_unsolvable is not None else 0.0,
        "mean_plan_length": float(mean_plan_length) if mean_plan_length is not None else 0.0,
        "min_plan_length": float(min_plan_length) if min_plan_length is not None else 0.0,
        "max_plan_length": float(max_plan_length) if max_plan_length is not None else 0.0,
        "planning_time_sec": float(planning_time_sec),
        "num_generated_states": float(num_generated_states),
        **aggregated_new,
    }


# -----------------------------
# Printing helpers (requested format)
# -----------------------------

def _print_array_mean_std_best_dash(metric_name: str, values, best_idx: int, decimals: int):
    mean_val = mean_or_zero(values)
    best_val = float(values[best_idx]) if values else 0.0
    arr = fmt_list(values, decimals)
    print(f"- {metric_name}: {arr} - {fmt_float(mean_val, decimals)} ({fmt_float(best_val, decimals)})")


def _print_planning_folder_block(planning_name: str, metrics_lists: dict, best_idx: int, precision: int):
    """
    Print:
    > planning_name:
            - metric: [..] - mean (best_seed_value)

    - perc_* metrics => 2 decimals
    - plan_length metrics => 1 decimal
    - num_generated_states => 0 decimals
    - planning_time_sec => 4 decimals
    - count-like new metrics: show with 3 decimals unless overridden
    """
    print(f"> {planning_name}:")

    order = [
        "num_problems_tried",
        "perc_correct",
        "perc_inapplicable_plan",
        "perc_bad_goal",
        "perc_out_of_states",
        "perc_unsolvable",
        "mean_plan_length",
        "min_plan_length",
        "max_plan_length",
        "planning_time_sec",
        "num_generated_states",

        # NEW aggregated planning metrics (means over ALL problems, ignoring missing)
        "applicability_fp",
        "applicability_fn",
        "goal_fp",
        "goal_fn",
        "num_invalid_traces",
        "denom_applicability",
        "denom_goal",
        "ground_truth_plan_len",
        "raw_fp_applicability",
        "raw_fn_applicability",
        "raw_fp_goal",
        "raw_fn_goal",
    ]

    for k in order:
        vals = metrics_lists.get(k, None)
        if not vals:
            continue

        if k.startswith("perc_"):
            dec = 2
        elif "plan_length" in k:
            dec = 1
        elif k == "num_generated_states":
            dec = 0
        elif k == "planning_time_sec":
            dec = 4
        elif k in ("num_problems_tried",):
            dec = precision
        else:
            # For the new per-problem aggregated metrics:
            # - normalized error rates (fp/fn) => 6 (because the values can be very small)
            # - denominator/raw counts/lengths => 1 decimal by default (they are means across problems)
            if k in ("applicability_fp", "applicability_fn", "goal_fp", "goal_fn"):
                dec = 7
            else:
                dec = 1

        mean_val = mean_or_zero(vals)
        best_val = float(vals[best_idx]) if vals else 0.0

        if k == "num_problems_tried":
            arr_int = "[" + ", ".join(str(int(round(v))) for v in vals) + "]"
            print(f"        - {k}: {arr_int} - {fmt(mean_val, dec)} ({fmt(best_val, dec)})")
        else:
            arr = fmt_list(vals, dec)
            print(f"        - {k}: {arr} - {fmt_float(mean_val, dec)} ({fmt_float(best_val, dec)})")

    print("")


# -----------------------------
# Grouping across experiments (custom '*' and '**')
# -----------------------------

def _compile_grouping_regex(user_pattern: str) -> re.Pattern:
    """
    Build a regex that matches the FULL directory path (posix),
    with a named group 'seed' at the position of '**'.

    - '**' -> (?P<seed>[^/]+)
    - '*'  -> [^/]+

    Anchored ^...$.
    """
    pat = _to_posix(user_pattern)

    esc = re.escape(pat)

    esc = esc.replace(r"\*\*", r"(?P<seed>[^/]+)")
    esc = esc.replace(r"\*", r"[^/]+")

    return re.compile(r"^" + esc + r"$")


def _experiment_group_key(user_pattern: str, matched_dir: str) -> str:
    """
    Return a group key for this matched dir by replacing the substring matched by '**'
    (seed group) with the literal '**'. If the pattern doesn't contain '**' or the
    match fails, fall back to replacing '_s=<digits>' with '_s=**' in the basename.
    """
    pat = _to_posix(user_pattern)
    mdir = _to_posix(os.path.normpath(matched_dir))

    if "**" in pat:
        rx = _compile_grouping_regex(pat)
        m = rx.match(mdir)
        if m and "seed" in m.groupdict():
            span = m.span("seed")
            return mdir[:span[0]] + "**" + mdir[span[1]:]

    base = os.path.basename(mdir)
    base2 = re.sub(
        r"(?:^|_)s=\d+(?:_|$)",
        lambda mm: mm.group(0).replace(re.search(r"s=\d+", mm.group(0)).group(0), "s=**"),
        base
    )
    return base2


def _seed_glob_pattern(user_pattern: str) -> str:
    """
    Convert the user's custom '**' into a real glob that matches seed dirs.
    We treat '**' as "one path segment" (like '*') per your convention.
    """
    return user_pattern.replace("**", "*")


# -----------------------------
# Per-experiment aggregation
# -----------------------------

def aggregate_one_experiment(exp_dirs, exp_name: str, verbose: bool, precision: int):
    """
    Aggregate metrics across seeds for one experiment.
    exp_dirs: list of seed directories for this experiment.
    exp_name: string printed as the experiment name.
    """
    if not exp_dirs:
        return

    seed_pairs = []
    for d in exp_dirs:
        try:
            s = extract_seed_from_dirname(os.path.basename(d))
            seed_pairs.append((s, d))
        except Exception:
            seed_pairs.append((10**18, d))
    seed_pairs.sort(key=lambda t: (t[0], t[1]))
    seeds = [s for s, _ in seed_pairs]
    exp_dirs = [d for _, d in seed_pairs]

    print("----------------------------------")
    print(f"- name: {exp_name}")

    if verbose:
        print(f"> seeds: {seeds}")
        print(f"> dirs: {[os.path.basename(d) for d in exp_dirs]}")
        print("")

    # -----------------------------
    # Root YAML metrics (skip missing per metric)
    # -----------------------------
    all_root_files = set()
    per_dir_files = []
    for d in exp_dirs:
        fs = set(list_root_yaml_files(d))
        per_dir_files.append(fs)
        all_root_files |= fs

    root_yaml_files = sorted(all_root_files)

    train_yaml = None
    for f in root_yaml_files:
        if f.endswith("_train.yaml"):
            train_yaml = f
            break
    if train_yaml is None:
        for f in root_yaml_files:
            lf = f.lower()
            if "train" in lf and "test" not in lf:
                train_yaml = f
                break

    best_idx = 0
    if train_yaml is not None:
        have = []
        for i, d in enumerate(exp_dirs):
            path = os.path.join(d, train_yaml)
            if os.path.isfile(path):
                try:
                    v = float(get_accuracy_fast(path))
                    have.append((i, v))
                except Exception:
                    pass
        if have:
            best_idx = max(have, key=lambda t: (t[1], -seeds[t[0]]))[0]
        else:
            best_idx = 0

    ordered_root_files = []
    if train_yaml is not None:
        ordered_root_files.append(train_yaml)
    for f in root_yaml_files:
        if f.endswith("_test.yaml") and f not in ordered_root_files:
            ordered_root_files.append(f)
    for f in root_yaml_files:
        if f not in ordered_root_files:
            ordered_root_files.append(f)

    printed_any_root = False
    for fname in ordered_root_files:
        if any(fname not in fs for fs in per_dir_files):
            continue

        vals = []
        ok = True
        for d in exp_dirs:
            path = os.path.join(d, fname)
            try:
                vals.append(float(get_accuracy_fast(path)))
            except Exception:
                ok = False
                break
        if not ok:
            continue

        metric_name = label_for_root_file(fname)
        _print_array_mean_std_best_dash(metric_name, vals, best_idx, precision)
        printed_any_root = True

    if printed_any_root:
        print("")

    # -----------------------------
    # Planning metrics (skip folders not common across seeds)
    # -----------------------------
    per_dir_planning = [set(list_planning_subdirs(d)) for d in exp_dirs]
    common_planning = set.intersection(*per_dir_planning) if per_dir_planning else set()
    planning_dirnames = sorted(common_planning)

    if not planning_dirnames:
        if verbose:
            print("> No common planning dirs matching planning_<alg>_<max_nodes>.\n")
    else:
        for pd in planning_dirnames:
            per_seed_metrics = []
            folder_ok = True
            for d in exp_dirs:
                pdir = os.path.join(d, pd)
                try:
                    m = get_planning_metrics(pdir)
                    per_seed_metrics.append(m)
                except Exception:
                    folder_ok = False
                    break
            if not folder_ok:
                continue

            all_keys = set()
            for m in per_seed_metrics:
                all_keys |= set(m.keys())

            per_metric_lists = {}
            for k in all_keys:
                vals = []
                ok = True
                for m in per_seed_metrics:
                    if k not in m:
                        ok = False
                        break
                    try:
                        vals.append(float(m[k]))
                    except Exception:
                        ok = False
                        break
                if ok:
                    per_metric_lists[k] = vals

            if per_metric_lists:
                _print_planning_folder_block(pd, per_metric_lists, best_idx, precision)

    if verbose:
        if 0 <= best_idx < len(seeds):
            print(f"> best_idx={best_idx}, best_seed={seeds[best_idx]}")
        else:
            print(f"> best_idx={best_idx}")
    print("----------------------------------\n")


# -----------------------------
# Main
# -----------------------------

def main():
    user_pattern, verbose, precision = parse_args_cli(sys.argv)

    seed_glob = _seed_glob_pattern(user_pattern)

    all_dirs = find_experiment_dirs(seed_glob)
    if not all_dirs:
        print(f"No experiment directories match pattern: {user_pattern}")
        sys.exit(1)

    groups = {}
    for d in all_dirs:
        gkey = _experiment_group_key(user_pattern, d)
        groups.setdefault(gkey, []).append(d)

    ordered = sorted(groups.items(), key=lambda kv: os.path.basename(kv[0]))

    for gkey, dirs in ordered:
        exp_name = os.path.basename(gkey)
        aggregate_one_experiment(dirs, exp_name=exp_name, verbose=verbose, precision=precision)


if __name__ == "__main__":
    main()