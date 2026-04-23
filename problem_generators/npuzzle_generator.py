#!/usr/bin/env python3
"""
Generate PDDL npuzzle problems with (optionally) shared initial states and per-problem random, ACHIEVABLE goals.

Positional args (same style as ferry generator):
  python npuzzle_generator.py \
    rows cols num-problems num-init-states prefix out-dir init-initial-seed goal-initial-seed

Example:
  python npuzzle_generator.py 3 3 10 2 npuzzle-problem data/planning_problems 1 14

Key properties:
- The (neighbor ...) atoms are ALWAYS the same across all problems for a given rows x cols grid
  (row-major numbering: p1 is top-left, then left-to-right, top-to-bottom).
- Initial states can be shared across groups (num-init-states controls this).
- Goals are guaranteed achievable from the corresponding initial state by constructing each goal via
  a random walk of legal moves starting from the initial state (so parity/solvability is automatic).

Goal encoding:
- The goal contains ONLY (at tX pY) atoms for each tile.
- It does NOT mention (empty ...).

Optional flags:
  --start-index INT   (default 1)
  --goal-steps INT    number of random moves used to generate each goal from the initial state (default 100)
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import Dict, Tuple, List, Optional


# ----------------------------
# Grid / objects / neighbors
# ----------------------------

def make_objects_block(rows: int, cols: int) -> str:
    """
    (:objects ...) for npuzzle.

    positions: p1..pN where N=rows*cols (row-major)
    tiles:     t1..t{N-1}
    """
    n_positions = rows * cols
    if n_positions < 2:
        raise ValueError("rows * cols must be >= 2 (need at least one tile and one empty).")

    pos_objs = " ".join(f"p{i}" for i in range(1, n_positions + 1))
    tile_objs = " ".join(f"t{i}" for i in range(1, n_positions))  # N-1 tiles

    lines: List[str] = []
    lines.append("(:objects")
    lines.append(f"        {pos_objs} - position")
    lines.append(f"        {tile_objs} - tile")
    lines.append(")")
    return "\n".join(lines)


def build_adjacency(rows: int, cols: int) -> List[List[int]]:
    """
    Build adjacency list for positions 1..N (internally 0..N-1),
    using 4-neighborhood (up/down/left/right), row-major indexing.
    """
    n = rows * cols
    adj: List[List[int]] = [[] for _ in range(n)]

    for idx in range(n):
        r = idx // cols
        c = idx % cols
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols:
                j = nr * cols + nc
                adj[idx].append(j)
    return adj


def make_neighbors_block(rows: int, cols: int) -> List[str]:
    """
    Deterministic neighbor atoms (row-major numbering):
    p1 is top-left, then left-to-right, top-to-bottom.

    We output directed neighbors (neighbor pi pj) for each adjacency; both directions will appear.
    """
    n_positions = rows * cols
    adj = build_adjacency(rows, cols)

    lines: List[str] = []
    for i in range(n_positions):
        pi = f"p{i+1}"
        for j in adj[i]:
            pj = f"p{j+1}"
            lines.append(f"    (neighbor {pi} {pj})")
    return lines


# ----------------------------
# Initial state sampling
# ----------------------------

def sample_init(rng: random.Random, rows: int, cols: int) -> Tuple[str, Dict[str, str]]:
    """
    Sample an initial state for the npuzzle.

    Returns:
        empty_pos: e.g., "p6"
        tile_locs: mapping tile -> position, e.g., {"t1": "p1", ...}
    """
    n_positions = rows * cols
    all_positions = [f"p{i}" for i in range(1, n_positions + 1)]
    all_tiles = [f"t{i}" for i in range(1, n_positions)]  # N-1 tiles

    empty_pos = rng.choice(all_positions)
    available_positions = [p for p in all_positions if p != empty_pos]
    rng.shuffle(available_positions)

    tile_locs: Dict[str, str] = {}
    for tile, pos in zip(all_tiles, available_positions):
        tile_locs[tile] = pos

    return empty_pos, tile_locs


# ----------------------------
# Goal generation (guaranteed reachable)
# ----------------------------

def _state_from_init(rows: int, cols: int, empty_pos: str, tile_locs: Dict[str, str]) -> Tuple[List[Optional[str]], int]:
    """
    Convert init (empty_pos, tile_locs) into:
      - state: list of length N with tile name or None
      - blank_idx: index of None
    """
    n = rows * cols
    state: List[Optional[str]] = [None] * n

    blank_idx = int(empty_pos[1:]) - 1
    state[blank_idx] = None

    for tile, pos in tile_locs.items():
        idx = int(pos[1:]) - 1
        state[idx] = tile

    return state, blank_idx


def _tile_locs_from_state(state: List[Optional[str]]) -> Dict[str, str]:
    goal_locs: Dict[str, str] = {}
    for idx, tile in enumerate(state):
        if tile is None:
            continue
        goal_locs[tile] = f"p{idx+1}"
    return goal_locs


def sample_reachable_goal(
    rng: random.Random,
    rows: int,
    cols: int,
    init_empty_pos: str,
    init_tile_locs: Dict[str, str],
    steps: int,
) -> Dict[str, str]:
    """
    Generate a goal that is guaranteed reachable from the given initial state,
    by applying `steps` random legal moves from the initial state.
    """
    if steps < 1:
        steps = 1

    adj = build_adjacency(rows, cols)
    state, blank = _state_from_init(rows, cols, init_empty_pos, init_tile_locs)

    # Random walk
    for _ in range(steps):
        swap_idx = rng.choice(adj[blank])
        state[blank], state[swap_idx] = state[swap_idx], state[blank]
        blank = swap_idx

    # Avoid the trivial "goal == init" (rare but possible)
    goal_locs = _tile_locs_from_state(state)
    if goal_locs == init_tile_locs:
        swap_idx = rng.choice(adj[blank])
        state[blank], state[swap_idx] = state[swap_idx], state[blank]
        goal_locs = _tile_locs_from_state(state)

    return goal_locs


# ----------------------------
# Rendering
# ----------------------------

def render_problem(
    problem_name: str,
    rows: int,
    cols: int,
    neighbor_lines: List[str],
    empty_pos: str,
    tile_locs: Dict[str, str],
    goal_tile_locs: Dict[str, str],
) -> str:
    n_positions = rows * cols
    lines: List[str] = []

    lines.append(f";;; npuzzle problem {rows}x{cols}")
    lines.append(f";;; positions: p1 .. p{n_positions}")
    lines.append(f";;; tiles:     t1 .. t{n_positions - 1}")
    lines.append("")
    lines.append(f"(define (problem {problem_name})")
    lines.append("(:domain npuzzle)")
    lines.append("")
    lines.append(make_objects_block(rows, cols))
    lines.append("")
    lines.append("(:init")

    # Deterministic neighbors (same across all problems for this grid)
    lines.extend(neighbor_lines)
    lines.append("")

    # Empty position
    lines.append(f"    (empty {empty_pos})")

    # Tile locations
    for tile in sorted(tile_locs.keys()):
        lines.append(f"    (at {tile} {tile_locs[tile]})")

    lines.append(")")
    lines.append("")
    lines.append("(:goal")
    lines.append("    (and")
    for tile in sorted(goal_tile_locs.keys()):
        lines.append(f"        (at {tile} {goal_tile_locs[tile]})")
    lines.append("    )")
    lines.append(")")
    lines.append(")")
    lines.append("")
    return "\n".join(lines)


# ----------------------------
# Shared-init mechanics (same as ferry script)
# ----------------------------

def gen_seeds(initial_seed: int, n: int) -> List[int]:
    rng = random.Random(initial_seed)
    return [rng.randrange(1_000_000_000) for _ in range(n)]


def gen_unique_seeds(initial_seed: int, n: int) -> List[int]:
    rng = random.Random(initial_seed)
    used = set()
    out: List[int] = []
    while len(out) < n:
        s = rng.randrange(1_000_000_000)
        if s in used:
            continue
        used.add(s)
        out.append(s)
    return out


def compute_group_starts_sizes(n: int, k: int) -> Tuple[List[int], List[int]]:
    base = n // k
    rem = n % k
    starts: List[int] = []
    sizes: List[int] = []
    start = 0
    for g in range(k):
        size = base + (1 if g < rem else 0)
        starts.append(start)
        sizes.append(size)
        start += size
    return starts, sizes


def group_index_for_problem(idx: int, group_starts: List[int], group_sizes: List[int]) -> int:
    g = 0
    end = group_starts[0] + group_sizes[0]
    while idx >= end:
        g += 1
        end = group_starts[g] + group_sizes[g]
    return g


# ----------------------------
# Main
# ----------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        prog="gen_npuzzle_shared_init.py",
        description="Generate npuzzle PDDL problems with shared initial states and reachable random goals.",
    )

    # Positional args
    parser.add_argument("rows", type=int, help="Number of rows in the grid.")
    parser.add_argument("cols", type=int, help="Number of columns in the grid.")
    parser.add_argument("num_problems", type=int, help="Number of problems to generate.")
    parser.add_argument("num_init_states", type=int, help="Number of distinct init states (1..num_problems).")
    parser.add_argument("prefix", type=str, help="Problem name / file prefix.")
    parser.add_argument("out_dir", type=str, help="Output directory.")
    parser.add_argument("init_seed", type=int, help="Initial seed for init-state seed stream.")
    parser.add_argument("goal_seed", type=int, help="Initial seed for goal seed stream.")

    # Optional flags
    parser.add_argument("--start-index", type=int, default=1, help="Starting index for numbering (default: 1).")
    parser.add_argument(
        "--goal-steps",
        type=int,
        default=100,
        help="Number of random legal moves from init to generate the goal (default: 100).",
    )

    args = parser.parse_args()

    if args.rows <= 0 or args.cols <= 0:
        raise ValueError("rows and cols must be >= 1")
    if args.num_problems <= 0:
        raise ValueError("num_problems must be >= 1")
    if args.num_init_states < 1 or args.num_init_states > args.num_problems:
        raise ValueError("num_init_states must be in [1, num_problems]")

    n_positions = args.rows * args.cols
    if n_positions < 2:
        raise ValueError("rows * cols must be >= 2 (need at least one tile and one empty).")

    outdir = Path(args.out_dir)
    outdir.mkdir(parents=True, exist_ok=True)

    # Precompute deterministic neighbors once (same across all problems)
    neighbor_lines = make_neighbors_block(args.rows, args.cols)

    # Seed streams (same approach as ferry/bw scripts)
    init_seeds = gen_seeds(args.init_seed, args.num_problems)
    goal_seeds = gen_unique_seeds(args.goal_seed, args.num_problems)

    # Grouping for shared init states
    group_starts, group_sizes = compute_group_starts_sizes(args.num_problems, args.num_init_states)

    # Pre-sample one init state per group using init_seeds[g]
    group_inits: List[Tuple[str, Dict[str, str]]] = []
    for g in range(args.num_init_states):
        rng_init = random.Random(init_seeds[g])
        group_inits.append(sample_init(rng_init, args.rows, args.cols))

    # Generate problems
    for offset in range(args.num_problems):
        i = args.start_index + offset
        pname = f"{args.prefix}-{i}"
        path = outdir / f"{pname}.pddl"

        g = group_index_for_problem(offset, group_starts, group_sizes)
        empty_pos, tile_locs = group_inits[g]

        rng_goal = random.Random(goal_seeds[offset])
        goal_tile_locs = sample_reachable_goal(
            rng=rng_goal,
            rows=args.rows,
            cols=args.cols,
            init_empty_pos=empty_pos,
            init_tile_locs=tile_locs,
            steps=args.goal_steps,
        )

        print(
            f"Problem {i}: init-seed={init_seeds[g]} (group {g+1}/{args.num_init_states}), "
            f"goal-seed={goal_seeds[offset]}, goal-steps={args.goal_steps}"
        )

        pddl = render_problem(
            problem_name=pname,
            rows=args.rows,
            cols=args.cols,
            neighbor_lines=neighbor_lines,
            empty_pos=empty_pos,
            tile_locs=tile_locs,
            goal_tile_locs=goal_tile_locs,
        )
        path.write_text(pddl, encoding="utf-8")

    print(f"Generated {args.num_problems} problems in {outdir.resolve()}")


if __name__ == "__main__":
    main()