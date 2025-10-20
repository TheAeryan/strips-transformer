#!/usr/bin/env python3
"""
> create_table_accuracy.py

This script uses aggregate_accuracy.py to aggregate the accuracies (mean,std,best for training and test) across different experiments
and format them as a Latex table.

Example: python scripts/create_table_accuracy.py "experiments/bw_2b_train_**_p=9_i=u_lr=2.0e-02_b=8_g=0_wc=0_gc=0_bce=0.9-3.0_its=100000_s=*"

With this call, it would aggregate the results across different seeds for every value "**" matches (in this case, the dataset size 50, 100, 200...).
Therefore, the output table will contain the accuracies for different dataset sizes (for bw_2b).

NOTE: this script assumes that aggregate_accuracy.py is located in the same folder.
NOTE2: use "" for the provided path, as zsh expands * into all the files matched (and we want to avoid this).
"""

from __future__ import annotations

import sys
import os
import re
import glob
import ast
import subprocess
from typing import List, Tuple, Dict, Any
from decimal import Decimal, ROUND_HALF_UP

# Variables to control the precision of the results (mean, std, best accuracy) in the Latex table
# We round values to these number of decimal places
MEAN_PREC = 3
STD_PREC  = 3
BEST_PREC = 3

def strip_leading_zero(numstr: str) -> str:
    """Remove leading zero on decimals: 0.123 -> .123, -0.123 -> -.123. Leave '0' alone."""
    if numstr.startswith("-0"):
        return "-" + numstr[2:]
    if numstr.startswith("0") and numstr != "0" and not numstr.startswith("0e"):
        return numstr[1:]
    return numstr


def qround_str(x: float, places: int, fixed: bool) -> str:
    """
    Round using HALF_UP to the given number of decimal places and return as string.
    - If fixed=True: keep exactly 'places' decimals (e.g., 0.9 -> '0.900' for places=3).
    - If fixed=False: trim trailing zeros and trailing dot, but keep at least one decimal.
    - Always drop leading zero for |x|<1 (e.g., '.933').
    """
    d = Decimal(str(x))
    quant = Decimal("1").scaleb(-places) if places > 0 else Decimal("1")
    dq = d.quantize(quant, rounding=ROUND_HALF_UP)

    # Normalized fixed string, preserve trailing zeros for fixed=True
    s = format(dq, "f")

    # Normalize '-0.000' to '0.000' (or '0' when places=0)
    if dq == 0:
        s = s.lstrip("-")

    if not fixed:
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        if "." not in s:
            # keep at least one decimal for readability
            s += ".0"

    # Remove leading zero for small magnitudes
    s = strip_leading_zero(s)
    return s


def fmt_mean_std(x: float, places: int) -> str:
    return qround_str(x, places, fixed=True)


def fmt_best(x: float, places: int) -> str:
    return qround_str(x, places, fixed=False)


def build_capture_regex(pattern: str) -> re.Pattern:
    """
    Convert pattern with ** (captured) and * (wild) to a regex:
    - ** -> (.*?)   (capturing, non-greedy)
    - *  -> .*?     (non-capturing wildcard)
    """
    i = 0
    rx = ["^"]
    while i < len(pattern):
        ch = pattern[i]
        if ch == "*":
            if i + 1 < len(pattern) and pattern[i + 1] == "*":
                rx.append("(.*?)")
                i += 2
            else:
                rx.append(".*?")
                i += 1
        else:
            rx.append(re.escape(ch))
            i += 1
    rx.append("$")
    return re.compile("".join(rx))


def substitute_double_star(pattern: str, captured: Tuple[str, ...]) -> str:
    i = 0
    out = []
    cap_i = 0
    while i < len(pattern):
        if pattern[i] == "*" and i + 1 < len(pattern) and pattern[i + 1] == "*":
            out.append(captured[cap_i])
            cap_i += 1
            i += 2
        else:
            out.append(pattern[i])
            i += 1
    return "".join(out)


def try_numeric(s: str):
    if re.fullmatch(r"-?\d+", s):
        try:
            return int(s)
        except Exception:
            pass
    if re.fullmatch(r"-?\d+\.\d+", s):
        try:
            return float(s)
        except Exception:
            pass
    return s


def posix(path: str) -> str:
    return os.path.normpath(path).replace(os.sep, "/")


def expand_double_star(user_pattern: str) -> Tuple[List[str], List[Tuple[str, ...]]]:
    """Expand ** to existing values, keep * intact."""
    scan_glob = user_pattern.replace("**", "*")
    matched_paths = [posix(p) for p in glob.glob(scan_glob, recursive=True)]

    cap_re = build_capture_regex(posix(user_pattern))
    captures_set = set()
    for p in matched_paths:
        m = cap_re.match(p)
        if m:
            captures_set.add(m.groups())

    if not captures_set:
        return [], []

    captures = sorted(list(captures_set), key=lambda t: [try_numeric(x) for x in t])
    expanded = [substitute_double_star(user_pattern, cap) for cap in captures]
    return expanded, captures


def run_aggregate(pattern: str) -> str:
    """
    Run aggregate_accuracy.py located in THIS SCRIPT'S FOLDER.
    Pattern is interpreted relative to current working directory.
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))
    agg_path = os.path.join(script_dir, "aggregate_accuracy.py")
    if not os.path.isfile(agg_path):
        raise RuntimeError(f"Cannot find aggregate_accuracy.py at: {agg_path}")
    cmd = [sys.executable, agg_path, pattern]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(
            f"aggregate_accuracy.py failed for pattern '{pattern}' "
            f"(exit {res.returncode}). Stderr:\n{res.stderr.strip()}"
        )
    return res.stdout


def parse_block(block_text: str) -> Dict[str, Any]:
    """Parse 'values = [...]', 'mean = X', 'std = Y' from a block body using regex."""
    out: Dict[str, Any] = {"values": [], "mean": None, "std": None}
    mv = re.search(r"values\s*=\s*(\[[^\]]*\])", block_text, flags=re.IGNORECASE)
    if mv:
        try:
            out["values"] = [float(x) for x in ast.literal_eval(mv.group(1))]
        except Exception:
            pass
    mm = re.search(r"mean\s*=\s*([+-]?\d+(?:\.\d+)?)", block_text, flags=re.IGNORECASE)
    if mm:
        out["mean"] = float(mm.group(1))
    ms = re.search(r"std\s*=\s*([+-]?\d+(?:\.\d+)?)", block_text, flags=re.IGNORECASE)
    if ms:
        out["std"] = float(ms.group(1))
    return out


def parse_output(text: str) -> Dict[str, Dict[str, Any]]:
    """
    Parse stdout from aggregate_accuracy.py into {'train': {...}, 'test': {...}}.
    Blocks begin with a line starting with '>' and continue until next '>' or EOF.
    Train/test determined by 'train'/'test' in the header line.
    """
    results: Dict[str, Dict[str, Any]] = {}
    block_re = re.compile(r"^[ \t]*>\s*(.+?)\s*$([\s\S]*?)(?=^[ \t]*>|\Z)", re.MULTILINE)

    for m in block_re.finditer(text):
        header = m.group(1)
        body = m.group(2)
        kind = "train" if "train" in header.lower() else "test" if "test" in header.lower() else None
        if not kind:
            continue
        results[kind] = parse_block(body)

    # Compute bests
    if "train" in results:
        train_vals = results["train"].get("values") or []
        if train_vals:
            best_idx = max(range(len(train_vals)), key=lambda i: train_vals[i])
            results["train"]["best"] = train_vals[best_idx]
            results["train"]["best_idx"] = best_idx
        else:
            results["train"]["best"] = None
            results["train"]["best_idx"] = None

    if "test" in results:
        test_vals = results["test"].get("values") or []
        best_idx = results.get("train", {}).get("best_idx")
        if best_idx is not None and 0 <= best_idx < len(test_vals):
            results["test"]["best"] = test_vals[best_idx]
        else:
            results["test"]["best"] = None

    return results


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python aggregate_experiments.py \"experiments/results_**_its=1000_s=*\"", file=sys.stderr)
        sys.exit(1)

    user_pattern = sys.argv[1]
    expanded, captures = expand_double_star(user_pattern)

    if not expanded:
        print("No matches found for the given pattern.", file=sys.stderr)
        sys.exit(2)

    print("Matched patterns:")
    for p in expanded:
        print(p)

    rows: List[Tuple[str, str]] = []

    for pattern, cap in zip(expanded, captures):
        row_key = "" if len(cap) == 0 else " ".join(str(c) for c in cap)

        try:
            out = run_aggregate(pattern)
        except Exception as e:
            print(f"[WARN] Skipping '{pattern}' due to error: {e}", file=sys.stderr)
            continue

        parsed = parse_output(out)
        train = parsed.get("train", {})
        test = parsed.get("test", {})

        t_mean, t_std, t_best = train.get("mean"), train.get("std"), train.get("best")
        s_mean, s_std, s_best = test.get("mean"), test.get("std"), test.get("best")

        if None in (t_mean, t_std) or None in (s_mean, s_std):
            print(f"[WARN] Incomplete metrics for '{pattern}'. Parsed: {parsed}", file=sys.stderr)
            continue

        train_cell = f"$" + fmt_mean_std(t_mean, MEAN_PREC) + r"\pm" + fmt_mean_std(t_std, STD_PREC) + f"$ ({fmt_best(t_best, BEST_PREC)})"
        test_cell  = f"$" + fmt_mean_std(s_mean, MEAN_PREC) + r"\pm" + fmt_mean_std(s_std, STD_PREC) + f"$ ({fmt_best(s_best, BEST_PREC)})"

        latex_row = f"{row_key}  & {train_cell} & {test_cell} \\\\"
        rows.append((row_key, latex_row))

    print("\n>>> Latex output")
    rows.sort(key=lambda x: try_numeric(x[0]))
    for _, r in rows:
        print(r)


if __name__ == "__main__":
    main()