"""
Given a list of PDDL problem files, it obtains a copy for each of them where the init state of each problem is given by --source-init.
This way, we can have a set of problems with different goals but all with the same init state.
"""

#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path


def find_balanced_paren_block(text: str, start_idx: int) -> tuple[int, int]:
    """
    Given text and an index that points to a '(' that starts a block,
    returns (start, end) where end is the index *after* the matching ')'.
    """
    if start_idx < 0 or start_idx >= len(text) or text[start_idx] != "(":
        raise ValueError("start_idx must point to '('")

    depth = 0
    for i in range(start_idx, len(text)):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return start_idx, i + 1

    raise ValueError("Unbalanced parentheses: could not find end of block.")


def extract_init_block(pddl: str) -> str:
    """Returns the whole '(:init ...)' block including outer parentheses."""
    key = "(:init"
    idx = pddl.find(key)
    if idx == -1:
        raise ValueError("Could not find '(:init' in source file.")
    start, end = find_balanced_paren_block(pddl, idx)
    return pddl[start:end]


def replace_init_block(pddl: str, new_init_block: str) -> str:
    """Replaces the first '(:init ...)' block with new_init_block."""
    key = "(:init"
    idx = pddl.find(key)
    if idx == -1:
        raise ValueError("Could not find '(:init' in target file.")
    start, end = find_balanced_paren_block(pddl, idx)
    return pddl[:start] + new_init_block + pddl[end:]


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Copy init state from a source PDDL problem into selected PDDL problem files."
    )
    ap.add_argument(
        "--source-init",
        type=Path,
        required=True,
        help="PDDL problem file that provides the (:init ...) block.",
    )
    ap.add_argument(
        "--problems",
        type=Path,
        nargs="+",
        required=True,
        help="List of PDDL problem files to modify.",
    )
    ap.add_argument(
        "--suffix",
        type=str,
        default="_newinit",
        help="Suffix appended to each output filename (before extension).",
    )
    ap.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite output files if they already exist.",
    )
    args = ap.parse_args()

    source_text = args.source_init.read_text(encoding="utf-8")
    new_init = extract_init_block(source_text)

    for prob_path in args.problems:
        prob_path = prob_path.resolve()
        if not prob_path.is_file():
            print(f"[SKIP] Not a file: {prob_path}")
            continue

        target_text = prob_path.read_text(encoding="utf-8")
        try:
            modified = replace_init_block(target_text, new_init)
        except ValueError as e:
            print(f"[SKIP] {prob_path.name}: {e}")
            continue

        out_path = prob_path.with_name(prob_path.stem + args.suffix + prob_path.suffix)
        if out_path.exists() and not args.overwrite:
            print(f"[SKIP] {out_path} exists (use --overwrite).")
            continue

        out_path.write_text(modified, encoding="utf-8")
        print(f"[OK]  {prob_path.name} -> {out_path.name}")

if __name__ == "__main__":
    main()