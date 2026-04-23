#!/usr/bin/env python3
"""
> We base our generator on the <maze-dataset> library: github.com/understanding-search/maze-dataset
    Arxiv paper: arxiv.org/abs/2309.10498
    Install pip package dependency: pip install maze-dataset

Generate PDDL problems for the "maze" domain using maze-dataset.

Positional args (same style as other generators):
  python maze_generator.py \
    grid_size num-problems num-init-states prefix out-dir init-initial-seed goal-initial-seed

Example:
  python maze_generator.py 5 10 2 maze problems 5 123 --overwrite

Behavior:
- Shared-init grouping (contiguous, balanced groups):
  * each init-group g uses init-seed SEEDS[g] to generate:
      - one DFS maze (connected adjacency / walls)
      - one initial position (at pX)
  * each problem uses its own goal-seed to pick a goal position (at pY), with pY != pX
- Because mazes are generated via DFS (all cells mutually reachable), the goal is always achievable.
- Position numbering: p1 is top-left, then left->right, top->bottom (row-major).

New flag:
  --all-start-positions
    If passed, the init position is deterministic per init-group:
      group 0 -> (at p1)
      group 1 -> (at p2)
      ...
      group (Npos-1) -> (at p{Npos})
      group Npos -> (at p1) again (wrap-around)
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import List, Set, Tuple

from maze_dataset import MazeDataset, MazeDatasetConfig, LatticeMazeGenerators
from maze_dataset.tokenization import (
    MazeTokenizerModular,
    PromptSequencers,
    AdjListTokenizers,
    EdgePermuters,
)

import warnings

warnings.filterwarnings(
    "ignore",
    message=".*trying to override GLOBAL_SEED.*",
    category=UserWarning,
)


# ----------------------------
# Coordinate / position mapping
# ----------------------------

def coord_to_pos_index(r: int, c: int, n: int) -> int:
    """Row-major: top-left is index 1."""
    return r * n + c + 1


def pos_index_to_name(i: int) -> str:
    return f"p{i}"


def coord_token_to_rc(tok: str) -> Tuple[int, int]:
    """Parse token like '(4,0)' -> (4, 0)."""
    s = tok.strip()
    if not (s.startswith("(") and s.endswith(")")):
        raise ValueError(f"Bad coord token: {tok}")
    inner = s[1:-1]
    a, b = inner.split(",")
    return int(a), int(b)


# ----------------------------
# Shared-init mechanics (same as previous generators)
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
# Maze generation and parsing
# ----------------------------

def generate_maze_adjacency_tokens(grid_n: int, seed: int) -> List[str]:
    """
    Generate one DFS maze of size grid_n x grid_n and return adjacency tokens
    between <ADJLIST_START> and <ADJLIST_END>.
    """
    cfg_kwargs = dict(
        name="generator_config",
        grid_n=grid_n,
        n_mazes=1,
        maze_ctor=LatticeMazeGenerators.gen_dfs,
    )
    cfg = MazeDatasetConfig(**cfg_kwargs, seed=seed)

    dataset = MazeDataset.from_config(cfg, load_local=False, save_local=False, do_download=False)
    m = dataset[0]

    tokenizer = MazeTokenizerModular(
        prompt_sequencer=PromptSequencers.AOTP(
            adj_list_tokenizer=AdjListTokenizers.AdjListCoord(
                edge_permuter=EdgePermuters.BothCoords()
            )
        )
    )
    tokens = m.as_tokens(maze_tokenizer=tokenizer)

    # Robust extraction: do not assume fixed indices beyond the presence of these sentinels
    try:
        start = tokens.index("<ADJLIST_START>") + 1
        end = tokens.index("<ADJLIST_END>")
    except ValueError as e:
        raise RuntimeError("Could not find <ADJLIST_START>/<ADJLIST_END> in maze tokens.") from e

    return tokens[start:end]


def adjacency_tokens_to_edges(adj_tokens: List[str], grid_n: int) -> Set[Tuple[int, int]]:
    """
    Convert adjacency tokens into a set of directed edges (u, v) over position indices 1..N.

    Token stream pattern:
      (r1,c1) '<-->' (r2,c2) ';' ...
    We add both directions for each pair.
    """
    edges: Set[Tuple[int, int]] = set()
    i = 0
    L = len(adj_tokens)
    while i < L:
        if adj_tokens[i] == ";":
            i += 1
            continue
        if i + 2 >= L:
            break

        a = adj_tokens[i]
        arrow = adj_tokens[i + 1]
        b = adj_tokens[i + 2]
        if arrow != "<-->":
            raise ValueError(f"Unexpected token sequence near {i}: {adj_tokens[i:i+6]}")

        r1, c1 = coord_token_to_rc(a)
        r2, c2 = coord_token_to_rc(b)
        if not (0 <= r1 < grid_n and 0 <= c1 < grid_n and 0 <= r2 < grid_n and 0 <= c2 < grid_n):
            raise ValueError(f"Coordinate out of bounds for grid {grid_n}: {a}, {b}")

        u = coord_to_pos_index(r1, c1, grid_n)
        v = coord_to_pos_index(r2, c2, grid_n)
        edges.add((u, v))
        edges.add((v, u))

        i += 3
        if i < L and adj_tokens[i] == ";":
            i += 1

    return edges


# ----------------------------
# PDDL rendering
# ----------------------------

def make_objects_block(grid_n: int) -> str:
    n_positions = grid_n * grid_n
    pos_objs = " ".join(pos_index_to_name(i) for i in range(1, n_positions + 1))
    return "\n".join(
        [
            "(:objects",
            f"        {pos_objs} - position",
            ")",
        ]
    )


def render_problem(
    problem_name: str,
    grid_n: int,
    edges: Set[Tuple[int, int]],
    init_at: int,
    goal_at: int,
) -> str:
    n_positions = grid_n * grid_n
    lines: List[str] = []
    lines.append(f";;; maze problem {grid_n}x{grid_n}")
    lines.append(f";;; positions: p1 .. p{n_positions} (row-major)")
    lines.append("")
    lines.append(f"(define (problem {problem_name})")
    lines.append("(:domain maze)")
    lines.append("")
    lines.append(make_objects_block(grid_n))
    lines.append("")
    lines.append("(:init")

    for (u, v) in sorted(edges):
        lines.append(f"    (connected {pos_index_to_name(u)} {pos_index_to_name(v)})")

    lines.append("")
    lines.append(f"    (at {pos_index_to_name(init_at)})")
    lines.append(")")
    lines.append("")
    lines.append("(:goal")
    lines.append("    (and")
    lines.append(f"        (at {pos_index_to_name(goal_at)})")
    lines.append("    )")
    lines.append(")")
    lines.append(")")
    lines.append("")
    return "\n".join(lines)


# ----------------------------
# Main
# ----------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        prog="gen_maze_shared_init.py",
        description="Generate maze PDDL problems using maze-dataset, with shared init states and random goals.",
    )

    # Positional args
    parser.add_argument("grid_n", type=int, help="Maze size N for an NxN grid.")
    parser.add_argument("num_problems", type=int, help="Number of problems to generate.")
    parser.add_argument("num_init_states", type=int, help="Number of distinct init states (1..num_problems).")
    parser.add_argument("prefix", type=str, help="Problem name / file prefix.")
    parser.add_argument("out_dir", type=str, help="Output directory.")
    parser.add_argument("init_seed", type=int, help="Initial seed for init-state seed stream.")
    parser.add_argument("goal_seed", type=int, help="Initial seed for goal seed stream.")

    # Optional flags
    parser.add_argument("--start-index", type=int, default=1, help="Starting index for numbering (default: 1).")

    # NEW flag
    parser.add_argument(
        "--all-start-positions",
        action="store_true",
        help=(
            "If set, choose init (at pX) deterministically by init-group: "
            "group0->p1, group1->p2, ... wrapping after p{N*N}."
        ),
    )

    args = parser.parse_args()

    if args.grid_n < 2:
        raise ValueError("grid_n must be >= 2")
    if args.num_problems <= 0:
        raise ValueError("num_problems must be >= 1")
    if args.num_init_states < 1 or args.num_init_states > args.num_problems:
        raise ValueError("num_init_states must be in [1, num_problems]")

    outdir = Path(args.out_dir)
    outdir.mkdir(parents=True, exist_ok=True)

    n_positions = args.grid_n * args.grid_n

    init_seeds = gen_seeds(args.init_seed, args.num_problems)
    goal_seeds = gen_unique_seeds(args.goal_seed, args.num_problems)

    group_starts, group_sizes = compute_group_starts_sizes(args.num_problems, args.num_init_states)

    # Pre-generate per-init-group:
    # - maze connectivity (connected ...)
    # - initial position (at ...)
    group_edges: List[Set[Tuple[int, int]]] = []
    group_init_pos: List[int] = []

    for g in range(args.num_init_states):
        rng_init = random.Random(init_seeds[g])

        maze_seed = rng_init.randrange(1_000_000_000)
        adj_tokens = generate_maze_adjacency_tokens(args.grid_n, maze_seed)
        edges = adjacency_tokens_to_edges(adj_tokens, args.grid_n)

        if args.all_start_positions:
            # Deterministic init position by group index, wrapping after N*N
            init_at = (g % n_positions) + 1
        else:
            init_at = rng_init.randrange(1, n_positions + 1)

        group_edges.append(edges)
        group_init_pos.append(init_at)

    # Generate problems
    for offset in range(args.num_problems):
        i = args.start_index + offset
        pname = f"{args.prefix}-{i}"
        path = outdir / f"{pname}.pddl"

        g = group_index_for_problem(offset, group_starts, group_sizes)
        edges = group_edges[g]
        init_at = group_init_pos[g]

        rng_goal = random.Random(goal_seeds[offset])
        goal_at = rng_goal.randrange(1, n_positions + 1)
        if n_positions > 1:
            while goal_at == init_at:
                goal_at = rng_goal.randrange(1, n_positions + 1)

        print(
            f"Problem {i}: init-seed={init_seeds[g]} (group {g+1}/{args.num_init_states}), "
            f"goal-seed={goal_seeds[offset]}, init-at={pos_index_to_name(init_at)}, goal-at={pos_index_to_name(goal_at)}"
        )

        pddl = render_problem(
            problem_name=pname,
            grid_n=args.grid_n,
            edges=edges,
            init_at=init_at,
            goal_at=goal_at,
        )
        path.write_text(pddl, encoding="utf-8")

    print(f"Generated {args.num_problems} problems in {outdir.resolve()}")


if __name__ == "__main__":
    main()