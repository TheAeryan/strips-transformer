#!/usr/bin/env python3
"""
Generate PDDL Logistics problems with fixed structure (3 cities, 5 cities, or 5 cities + 4 packages),
optionally sharing initial states across groups, and generating per-problem goals.

Positional args:
  python logistics_generator.py \
    variant num-problems num-init-states prefix out-dir init-initial-seed goal-initial-seed

Where:
  variant ∈ {"3c", "5c", "5c4p"}
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, List, Tuple


# ----------------------------
# Configs for 3c / 5c / 5c4p
# ----------------------------

@dataclass(frozen=True)
class LogisticsSpec:
    cities: List[str]
    airports: List[str]
    locations: List[str]
    trucks: List[str]
    airplanes: List[str]
    packages: List[str]
    in_city: Dict[str, str]
    truck_allowed: Dict[str, List[str]]
    package_allowed: List[str]
    objects_block: str
    in_city_block: str


def spec_3c() -> LogisticsSpec:
    cities = ["c0", "c1", "c2"]
    airports = ["a0", "a1", "a2"]
    locations = ["l00", "l10", "l20"]
    trucks = ["t0", "t1", "t2"]
    airplanes = ["ap0"]
    packages = ["p0", "p1"]

    in_city = {
        "a0": "c0", "l00": "c0",
        "a1": "c1", "l10": "c1",
        "a2": "c2", "l20": "c2",
    }

    truck_allowed = {
        "t0": ["a0", "l00"],
        "t1": ["a1", "l10"],
        "t2": ["a2", "l20"],
    }

    package_allowed = airports + locations

    objects_block = """(:objects c0 c1 c2 - city
          a0 a1 a2 - airport
          l00 l10 l20 - location
          t0 t1 t2 - truck
          ap0 - airplane
          p0 p1 - package)"""

    in_city_block = """    (in-city a0 c0)
    (in-city l00 c0)
    (in-city a1 c1)
    (in-city l10 c1)
    (in-city a2 c2)
    (in-city l20 c2)"""

    return LogisticsSpec(
        cities=cities,
        airports=airports,
        locations=locations,
        trucks=trucks,
        airplanes=airplanes,
        packages=packages,
        in_city=in_city,
        truck_allowed=truck_allowed,
        package_allowed=package_allowed,
        objects_block=objects_block,
        in_city_block=in_city_block,
    )


def spec_5c(packages_override: List[str] | None = None) -> LogisticsSpec:
    """
    5-city base structure. If packages_override is provided, use it instead of default 5 packages.
    This is used for 5c4p: same map/vehicles/cities, just fewer packages.
    """
    cities = ["c0", "c1", "c2", "c3", "c4"]
    airports = ["a0", "a1", "a2", "a3", "a4"]
    locations = ["l00", "l10", "l20", "l30", "l40"]
    trucks = ["t0", "t1", "t2", "t3", "t4"]
    airplanes = ["ap0"]
    packages = packages_override if packages_override is not None else ["p0", "p1", "p2", "p3", "p4"]

    in_city = {
        "a0": "c0", "l00": "c0",
        "a1": "c1", "l10": "c1",
        "a2": "c2", "l20": "c2",
        "a3": "c3", "l30": "c3",
        "a4": "c4", "l40": "c4",
    }

    truck_allowed = {
        "t0": ["a0", "l00"],
        "t1": ["a1", "l10"],
        "t2": ["a2", "l20"],
        "t3": ["a3", "l30"],
        "t4": ["a4", "l40"],
    }

    package_allowed = airports + locations

    # Objects block depends on how many packages we have
    cities_str = " ".join(cities)
    airports_str = " ".join(airports)
    locations_str = " ".join(locations)
    trucks_str = " ".join(trucks)
    packages_str = " ".join(packages)

    objects_block = f"""(:objects {cities_str} - city
          {airports_str} - airport
          {locations_str} - location
          {trucks_str} - truck
          ap0 - airplane
          {packages_str} - package)"""

    in_city_block = """    (in-city a0 c0)
    (in-city l00 c0)
    (in-city a1 c1)
    (in-city l10 c1)
    (in-city a2 c2)
    (in-city l20 c2)
    (in-city a3 c3)
    (in-city l30 c3)
    (in-city a4 c4)
    (in-city l40 c4)"""

    return LogisticsSpec(
        cities=cities,
        airports=airports,
        locations=locations,
        trucks=trucks,
        airplanes=airplanes,
        packages=packages,
        in_city=in_city,
        truck_allowed=truck_allowed,
        package_allowed=package_allowed,
        objects_block=objects_block,
        in_city_block=in_city_block,
    )


def get_spec(variant: str) -> LogisticsSpec:
    if variant == "3c":
        return spec_3c()
    if variant == "5c":
        return spec_5c()
    if variant == "5c4p":
        # exact same as 5c, but with 4 packages (p0..p3)
        return spec_5c(packages_override=["p0", "p1", "p2", "p3"])
    raise ValueError("variant must be '3c', '5c', or '5c4p'")


# ----------------------------
# Seed streams + grouping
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
# Sampling init / goal
# ----------------------------

def sample_init(rng: random.Random, spec: LogisticsSpec) -> Dict[str, str]:
    init: Dict[str, str] = {}

    for t in spec.trucks:
        init[t] = rng.choice(spec.truck_allowed[t])

    # Always "ap0" in these specs
    init["ap0"] = rng.choice(spec.airports)

    for p in spec.packages:
        init[p] = rng.choice(spec.package_allowed)

    return init


def sample_goal(rng: random.Random, spec: LogisticsSpec) -> Dict[str, str]:
    goal: Dict[str, str] = {}
    for p in spec.packages:
        goal[p] = rng.choice(spec.package_allowed)
    return goal


# ----------------------------
# Rendering
# ----------------------------

def render_problem(problem_name: str, spec: LogisticsSpec, init_pos: Dict[str, str], goal_pos: Dict[str, str]) -> str:
    lines: List[str] = []
    lines.append(f";;; Logistics problem ({len(spec.cities)} cities), small")
    lines.append("")
    lines.append(f"(define (problem {problem_name})")
    lines.append("(:domain logistics)")
    lines.append("")
    lines.append(spec.objects_block)
    lines.append("")
    lines.append("(:init")
    lines.append(spec.in_city_block)
    lines.append("")

    # Trucks
    for t in spec.trucks:
        lines.append(f"    (at {t} {init_pos[t]})")
    lines.append("")

    # Airplane
    lines.append(f"    (at ap0 {init_pos['ap0']})")
    lines.append("")

    # Packages
    for p in spec.packages:
        lines.append(f"    (at {p} {init_pos[p]})")

    lines.append(")")
    lines.append("")
    lines.append("(:goal")
    lines.append("    (and")
    for p in spec.packages:
        lines.append(f"        (at {p} {goal_pos[p]})")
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
        prog="logistics_generator.py",
        description="Generate Logistics PDDL problems (3c/5c/5c4p) with shared init states and per-problem goals.",
    )

    # Positional args
    parser.add_argument("variant", type=str, choices=["3c", "5c", "5c4p"], help="Problem type: 3c, 5c, or 5c4p.")
    parser.add_argument("num_problems", type=int, help="Number of problems to generate.")
    parser.add_argument("num_init_states", type=int, help="Number of distinct init states (1..num_problems).")
    parser.add_argument("prefix", type=str, help="Problem name / file prefix.")
    parser.add_argument("out_dir", type=str, help="Output directory.")
    parser.add_argument("init_seed", type=int, help="Initial seed for init-state seed stream.")
    parser.add_argument("goal_seed", type=int, help="Initial seed for goal seed stream.")

    # Optional flags
    parser.add_argument("--start-index", type=int, default=1, help="Starting index for numbering (default: 1).")

    args = parser.parse_args()

    if args.num_problems <= 0:
        raise ValueError("num_problems must be >= 1")
    if args.num_init_states < 1 or args.num_init_states > args.num_problems:
        raise ValueError("num_init_states must be in [1, num_problems]")

    spec = get_spec(args.variant)

    outdir = Path(args.out_dir)
    outdir.mkdir(parents=True, exist_ok=True)

    init_seeds = gen_seeds(args.init_seed, args.num_problems)
    goal_seeds = gen_unique_seeds(args.goal_seed, args.num_problems)

    group_starts, group_sizes = compute_group_starts_sizes(args.num_problems, args.num_init_states)

    # Pre-sample one init state per group using init_seeds[g]
    group_inits: List[Dict[str, str]] = []
    for g in range(args.num_init_states):
        rng_init = random.Random(init_seeds[g])
        group_inits.append(sample_init(rng_init, spec))

    # Generate problems
    for offset in range(args.num_problems):
        i = args.start_index + offset
        pname = f"{args.prefix}-{i}"
        path = outdir / f"{pname}.pddl"

        g = group_index_for_problem(offset, group_starts, group_sizes)
        init_pos = group_inits[g]

        rng_goal = random.Random(goal_seeds[offset])
        goal_pos = sample_goal(rng_goal, spec)

        print(
            f"Problem {i}: init-seed={init_seeds[g]} (group {g+1}/{args.num_init_states}), "
            f"goal-seed={goal_seeds[offset]}"
        )

        pddl = render_problem(pname, spec, init_pos, goal_pos)
        path.write_text(pddl, encoding="utf-8")

    print(f"Generated {args.num_problems} problems in {outdir.resolve()}")


if __name__ == "__main__":
    main()