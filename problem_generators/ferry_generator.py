#!/usr/bin/env python3
"""
Generate PDDL Ferry problems with (optionally) shared initial states and per-problem random goals.

Positional-arg interface (to mirror your bash script style):

  python gen_ferry_shared_init.py \
    num-cars num-ports num-problems num-init-states prefix out-dir init-initial-seed goal-initial-seed

Example:
  python gen_ferry_shared_init.py 12 10 100 2 ferry problems 5 123

Behavior:
- Init seeds: generated from init-initial-seed with random.Random(seed).randrange(1e9) for num-problems.
- Goal seeds: generated from goal-initial-seed similarly (unique, deterministic).
- Grouping: balanced contiguous groups; group g uses init seed SEEDS[g].
- Goal: only (at cX pY) for each car; no (in ...), (at-ferry ...), (empty) in the goal.
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import Dict, Tuple, Optional, List


def make_objects_block(num_cars: int, num_ports: int) -> str:
    car_objs = " ".join(f"c{i}" for i in range(num_cars)) if num_cars > 0 else ""
    port_objs = " ".join(f"p{i}" for i in range(num_ports))

    lines = ["(:objects "]
    if num_cars > 0:
        lines.append(f"{car_objs} - car")
        lines.append(f"          {port_objs} - port")
    else:
        lines.append(f"{port_objs} - port")
    lines[-1] += ")"
    return "\n".join(lines)


def sample_init_always_empty(
    rng: random.Random, num_cars: int, num_ports: int
) -> Tuple[str, bool, Optional[str], Dict[str, str]]:
    """
    Sample an initial state where the ferry is ALWAYS empty.

    Returns same tuple shape as before for minimal changes:
        ferry_port, ferry_empty(True), in_car(None), car_locs
    """
    if num_ports <= 0:
        raise ValueError("Number of ports must be >= 1")

    ferry_port = f"p{rng.randrange(num_ports)}"

    # Enforced: ferry always empty, no car in ferry
    ferry_empty = True
    in_car: Optional[str] = None

    car_locs: Dict[str, str] = {}
    for i in range(num_cars):
        c = f"c{i}"
        car_locs[c] = f"p{rng.randrange(num_ports)}"

    return ferry_port, ferry_empty, in_car, car_locs


def sample_goal(rng: random.Random, num_cars: int, num_ports: int) -> Dict[str, str]:
    """Assign each car to a random port for the goal: (at car port)."""
    if num_ports <= 0:
        raise ValueError("Number of ports must be >= 1")
    goal_locs: Dict[str, str] = {}
    for i in range(num_cars):
        goal_locs[f"c{i}"] = f"p{rng.randrange(num_ports)}"
    return goal_locs


def render_problem(
    problem_name: str,
    num_cars: int,
    num_ports: int,
    ferry_port: str,
    ferry_empty: bool,
    in_car: Optional[str],
    car_locs: Dict[str, str],
    goal_locs: Dict[str, str],
) -> str:
    lines: List[str] = []
    lines.append(";;; Ferry problem")
    lines.append("")
    lines.append(f"(define (problem {problem_name})")
    lines.append("(:domain ferry)")
    lines.append("")
    lines.append(make_objects_block(num_cars, num_ports))
    lines.append("")
    lines.append("(:init")

    # Enforced behavior: always empty => (empty) always present
    if ferry_empty:
        lines.append("    (empty)")

    for car in sorted(car_locs.keys()):
        lines.append(f"    (at {car} {car_locs[car]})")

    lines.append(f"    (at-ferry {ferry_port})")

    # Enforced behavior: no (in ...) atoms, but keep the guard anyway
    if in_car is not None:
        lines.append(f"    (in {in_car})")

    lines.append(")")
    lines.append("")
    lines.append("(:goal")
    lines.append("    (and")
    for car in sorted(goal_locs.keys()):
        lines.append(f"        (at {car} {goal_locs[car]})")
    lines.append("    )")
    lines.append(")")
    lines.append(")")
    lines.append("")
    return "\n".join(lines)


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


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="gen_ferry_shared_init.py",
        description="Generate Ferry PDDL problems with shared initial states and random goals.",
    )

    # Positional args
    parser.add_argument("cars", type=int, help="Number of cars (c0..c{cars-1}).")
    parser.add_argument("ports", type=int, help="Number of ports (p0..p{ports-1}).")
    parser.add_argument("num_problems", type=int, help="Number of problems to generate.")
    parser.add_argument("num_init_states", type=int, help="Number of distinct init states (1..num_problems).")
    parser.add_argument("prefix", type=str, help="Problem name / file prefix.")
    parser.add_argument("out_dir", type=str, help="Output directory.")
    parser.add_argument("init_seed", type=int, help="Initial seed for init-state seed stream.")
    parser.add_argument("goal_seed", type=int, help="Initial seed for goal seed stream.")

    args = parser.parse_args()

    if args.cars < 0:
        raise ValueError("cars must be >= 0")
    if args.ports <= 0:
        raise ValueError("ports must be >= 1")
    if args.num_problems <= 0:
        raise ValueError("num_problems must be >= 1")
    if args.num_init_states < 1 or args.num_init_states > args.num_problems:
        raise ValueError("num_init_states must be in [1, num_problems]")

    outdir = Path(args.out_dir)
    outdir.mkdir(parents=True, exist_ok=True)

    init_seeds = gen_seeds(args.init_seed, args.num_problems)
    goal_seeds = gen_unique_seeds(args.goal_seed, args.num_problems)

    group_starts, group_sizes = compute_group_starts_sizes(args.num_problems, args.num_init_states)

    # Pre-sample one init state per group (ALWAYS EMPTY)
    group_inits: List[Tuple[str, bool, Optional[str], Dict[str, str]]] = []
    for g in range(args.num_init_states):
        rng_init = random.Random(init_seeds[g])
        group_inits.append(sample_init_always_empty(rng_init, args.cars, args.ports))

    for i in range(args.num_problems):
        pname = f"{args.prefix}-{i+1}"
        path = outdir / f"{pname}.pddl"

        g = group_index_for_problem(i, group_starts, group_sizes)
        ferry_port, ferry_empty, in_car, car_locs = group_inits[g]

        rng_goal = random.Random(goal_seeds[i])
        goal_locs = sample_goal(rng_goal, args.cars, args.ports)

        print(
            f"Problem {i}: init-seed={init_seeds[g]} (group {g+1}/{args.num_init_states}), "
            f"goal-seed={goal_seeds[i]}"
        )

        pddl = render_problem(
            problem_name=pname,
            num_cars=args.cars,
            num_ports=args.ports,
            ferry_port=ferry_port,
            ferry_empty=ferry_empty,
            in_car=in_car,
            car_locs=car_locs,
            goal_locs=goal_locs,
        )
        path.write_text(pddl, encoding="utf-8")

    print(f"Generated {args.num_problems} problems in {outdir.resolve()}")


if __name__ == "__main__":
    main()