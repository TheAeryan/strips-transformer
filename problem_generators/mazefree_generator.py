#!/usr/bin/env python3
"""
Generate PDDL problems for the "mazefree" domain.

Key behavior (base):
1) Pick a "growth start" cell pX:
   - deterministic with --all-start-positions, else random using the init-state seed stream.
2) Run DFS-like growth from that growth-start to generate additional free positions until free_ratio reached.
   - do_forks=True (allows branching)
   - restart-until-target if we get stuck / or if the sampled free-set is "too clustered"
   - anti-cluster neighbor selection to make big contiguous "rooms" less likely (but not forbidden)
3) Choose init/goal:
   - default: init = growth-start; goal sampled uniformly from free cells using goal-seed (goal != init)
   - --far-goal: init = growth-start; goal = farthest reachable free cell from init (goal-seed ignored)
   - --far-init-and-goal: layout is IDENTICAL to default (same growth-start + same layout RNG);
     init/goal are changed afterwards by picking the most separated pair among free cells,
     with the constraint that the growth-start itself is NOT used as an endpoint
     (goal-seed ignored). The growth-start remains free and can be used in the path.

Static:
- (connected ...) facts are the full 4-neighborhood adjacency of the grid (directed).

Positional args:
  python mazefree_generator.py \
    grid_n num_problems num_init_states prefix out_dir init_seed goal_seed

Optional:
  --all-start-positions
  --free-ratio FLOAT (default 0.5)
  --anti-cluster-alpha FLOAT (default 2.0; higher => fewer clusters)
  --square-penalty-alpha FLOAT (default 4.0; higher => fewer 2x2 rooms)
  --fork-prob FLOAT (default 0.35; higher => more branching)
  --max-cycle-ratio FLOAT (default 1.12; lower => fewer "roomy" areas, more corridor-ish)
  --far-goal
  --far-init-and-goal
  --start-index INT (default 1)
"""

from __future__ import annotations

import argparse
import math
import random
from collections import deque
from pathlib import Path
from typing import List, Set, Tuple, Optional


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
# Grid indexing
# ----------------------------

def pos_index_to_name(i: int) -> str:
    return f"p{i}"


def idx0_to_rc(idx0: int, n: int) -> Tuple[int, int]:
    return (idx0 // n, idx0 % n)


def rc_to_idx0(r: int, c: int, n: int) -> int:
    return r * n + c


def idx0_to_pos1(idx0: int) -> int:
    return idx0 + 1


def pos1_to_idx0(pos1: int) -> int:
    return pos1 - 1


def neighbors_idx0(idx0: int, grid_n: int) -> List[int]:
    r, c = idx0_to_rc(idx0, grid_n)
    out: List[int] = []
    for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        nr, nc = r + dr, c + dc
        if 0 <= nr < grid_n and 0 <= nc < grid_n:
            out.append(rc_to_idx0(nr, nc, grid_n))
    return out


def all_directed_grid_edges(grid_n: int) -> List[Tuple[int, int]]:
    """
    All possible directed edges (u->v) for 4-neighborhood in an NxN grid.
    u and v are 1-based position indices.
    """
    npos = grid_n * grid_n
    edges: List[Tuple[int, int]] = []
    for idx0 in range(npos):
        for nb0 in neighbors_idx0(idx0, grid_n):
            edges.append((idx0_to_pos1(idx0), idx0_to_pos1(nb0)))
    return edges


# ----------------------------
# Anti-cluster utilities
# ----------------------------

def _free_neighbor_count_idx0(nb0: int, visited0: Set[int], grid_n: int) -> int:
    return sum((x in visited0) for x in neighbors_idx0(nb0, grid_n))


def _would_create_2x2_idx0(visited0: Set[int], nb0: int, grid_n: int) -> bool:
    """
    True if adding nb0 would complete any 2x2 all-free block.
    Works with 0-based indices.
    """
    r, c = idx0_to_rc(nb0, grid_n)

    for dr in (0, -1):
        for dc in (0, -1):
            r0, c0 = r + dr, c + dc
            if 0 <= r0 < grid_n - 1 and 0 <= c0 < grid_n - 1:
                block = [
                    rc_to_idx0(r0,     c0,     grid_n),
                    rc_to_idx0(r0 + 1, c0,     grid_n),
                    rc_to_idx0(r0,     c0 + 1, grid_n),
                    rc_to_idx0(r0 + 1, c0 + 1, grid_n),
                ]
                if nb0 in block and all((x == nb0) or (x in visited0) for x in block):
                    return True
    return False


def _induced_edges_and_components(visited0: Set[int], grid_n: int) -> Tuple[int, int]:
    """
    For the induced subgraph over free cells (4-neighborhood):
    - count undirected adjacency edges among free cells
    - count connected components
    """
    if not visited0:
        return 0, 0

    edges = 0
    for v in visited0:
        for u in neighbors_idx0(v, grid_n):
            if u in visited0 and u > v:
                edges += 1

    unseen = set(visited0)
    comps = 0
    while unseen:
        comps += 1
        start = next(iter(unseen))
        dq = deque([start])
        unseen.remove(start)
        while dq:
            x = dq.popleft()
            for y in neighbors_idx0(x, grid_n):
                if y in unseen:
                    unseen.remove(y)
                    dq.append(y)

    return edges, comps


def _weighted_sample_without_replacement(
    rng: random.Random,
    items: List[int],
    weights: List[float],
    k: int
) -> List[int]:
    """
    Simple weighted sampling without replacement.
    """
    assert len(items) == len(weights)
    chosen: List[int] = []
    pool_items = items[:]
    pool_w = weights[:]

    for _ in range(min(k, len(pool_items))):
        total = sum(pool_w)
        if total <= 0.0:
            idx = rng.randrange(len(pool_items))
        else:
            x = rng.random() * total
            acc = 0.0
            idx = 0
            for i, w in enumerate(pool_w):
                acc += w
                if acc >= x:
                    idx = i
                    break
        chosen.append(pool_items.pop(idx))
        pool_w.pop(idx)

    return chosen


# ----------------------------
# Far endpoints utilities
# ----------------------------

def _farthest_from_source_in_free_set(
    grid_n: int,
    free_set_pos1: Set[int],
    source_pos1: int,
    *,
    disallow: Optional[Set[int]] = None,
) -> int:
    """
    Return the farthest reachable free cell from source within the induced graph of free cells.
    Tie-break: maximize distance, then minimize position index.
    """
    if disallow is None:
        disallow = set()

    npos = grid_n * grid_n
    free_mask = [False] * npos
    for p in free_set_pos1:
        free_mask[pos1_to_idx0(p)] = True

    src0 = pos1_to_idx0(source_pos1)
    if not free_mask[src0]:
        raise ValueError("source_pos1 must be in free_set_pos1")

    seen = [False] * npos
    dist = [-1] * npos

    dq = deque([src0])
    seen[src0] = True
    dist[src0] = 0

    best_d = -1
    best_pos1 = source_pos1

    while dq:
        x = dq.popleft()
        dx = dist[x]
        x_pos1 = idx0_to_pos1(x)

        if x_pos1 not in disallow:
            if dx > best_d or (dx == best_d and x_pos1 < best_pos1):
                best_d = dx
                best_pos1 = x_pos1

        for y in neighbors_idx0(x, grid_n):
            if free_mask[y] and not seen[y]:
                seen[y] = True
                dist[y] = dx + 1
                dq.append(y)

    if best_pos1 in disallow:
        # fallback: pick any allowed free cell (deterministic)
        for p in sorted(free_set_pos1):
            if p not in disallow:
                return p
        return source_pos1

    return best_pos1


def _diameter_endpoints_in_free_set(
    grid_n: int,
    free_set_pos1: Set[int],
    *,
    banned_endpoints: Optional[Set[int]] = None,
) -> Tuple[int, int]:
    """
    Compute EXACT diameter endpoints (u,v) of the induced unweighted graph over free cells.
    Returns endpoints as 1-based position indices.

    If banned_endpoints is provided, endpoints are constrained to not be in that set.
    Distances are still computed in the full induced graph over all free cells.

    Tie-breaking (deterministic):
      - maximize distance
      - then minimize min(u,v)
      - then minimize max(u,v)
    """
    if not free_set_pos1:
        raise ValueError("free_set is empty.")
    if banned_endpoints is None:
        banned_endpoints = set()

    candidates_pos1 = [p for p in free_set_pos1 if p not in banned_endpoints]
    if len(candidates_pos1) < 2:
        # Not enough candidates under the restriction; fall back to unrestricted endpoints
        banned_endpoints = set()
        candidates_pos1 = list(free_set_pos1)

    npos = grid_n * grid_n
    free_mask = [False] * npos
    free_nodes0: List[int] = []
    for p in free_set_pos1:
        idx0 = pos1_to_idx0(p)
        free_mask[idx0] = True
        free_nodes0.append(idx0)

    neigh = [neighbors_idx0(i, grid_n) for i in range(npos)]

    seen_stamp = [0] * npos
    dist = [0] * npos
    stamp = 0

    best_d = -1
    best_a = 10**18
    best_b = 10**18

    candidates0 = [pos1_to_idx0(p) for p in candidates_pos1]
    banned0 = {pos1_to_idx0(p) for p in banned_endpoints}

    for src in candidates0:
        stamp += 1
        dq = deque([src])
        seen_stamp[src] = stamp
        dist[src] = 0

        far_d = -1
        far_node = src

        while dq:
            x = dq.popleft()
            dx = dist[x]

            if x not in banned0:
                if dx > far_d or (dx == far_d and x < far_node):
                    far_d = dx
                    far_node = x

            for y in neigh[x]:
                if free_mask[y] and seen_stamp[y] != stamp:
                    seen_stamp[y] = stamp
                    dist[y] = dx + 1
                    dq.append(y)

        if far_d < 0:
            continue

        a0, b0 = (src, far_node) if src <= far_node else (far_node, src)
        if (far_d > best_d) or (far_d == best_d and (a0 < best_a or (a0 == best_a and b0 < best_b))):
            best_d = far_d
            best_a = a0
            best_b = b0

    if best_d < 0:
        # extreme fallback (should not happen)
        ps = sorted(free_set_pos1)
        return ps[0], ps[-1]

    return idx0_to_pos1(best_a), idx0_to_pos1(best_b)


# ----------------------------
# DFS-like growth with do_forks=True + restarts + anti-cluster
# ----------------------------

def _dfs_forky_once(
    grid_n: int,
    rng: random.Random,
    start0: int,
    target: int,
    *,
    anti_cluster_alpha: float,
    square_penalty_alpha: float,
    fork_prob: float,
    max_cycle_ratio: float,
    max_local_degree_soft: int = 2,
) -> Optional[Set[int]]:
    """
    One attempt of 'forky DFS' (do_forks=True) that is anti-cluster biased.
    Returns visited idx0 set if it reaches target and passes clustering checks,
    else returns None (caller should restart).
    """
    visited0: Set[int] = {start0}
    stack: List[int] = [start0]

    while stack and len(visited0) < target:
        current0 = stack.pop()

        cands = [nb for nb in neighbors_idx0(current0, grid_n) if nb not in visited0]
        if not cands:
            continue

        weights: List[float] = []
        for nb0 in cands:
            deg = _free_neighbor_count_idx0(nb0, visited0, grid_n)

            deg_pen = math.exp(-anti_cluster_alpha * (max(0, deg - 1) ** 2))

            if deg > max_local_degree_soft:
                deg_pen *= math.exp(-anti_cluster_alpha * (deg - max_local_degree_soft) * 2.0)

            if square_penalty_alpha > 0.0 and _would_create_2x2_idx0(visited0, nb0, grid_n):
                deg_pen *= math.exp(-square_penalty_alpha)

            weights.append(deg_pen)

        if len(cands) > 1 and rng.random() < fork_prob:
            stack.append(current0)

        k = 1
        if len(cands) > 1:
            for _ in range(len(cands) - 1):
                if rng.random() < fork_prob:
                    k += 1
        k = min(k, len(cands))

        chosen = _weighted_sample_without_replacement(rng, cands, weights, k)

        for nb0 in chosen:
            visited0.add(nb0)
            stack.append(nb0)
            if len(visited0) >= target:
                break

        if len(visited0) >= max(8, target // 3):
            edges, comps = _induced_edges_and_components(visited0, grid_n)
            forest_edges = max(1, len(visited0) - comps)
            cycle_ratio = edges / forest_edges
            if cycle_ratio > max_cycle_ratio:
                return None

    if len(visited0) < target:
        return None

    edges, comps = _induced_edges_and_components(visited0, grid_n)
    forest_edges = max(1, len(visited0) - comps)
    cycle_ratio = edges / forest_edges
    if cycle_ratio > max_cycle_ratio:
        return None

    return visited0


def gen_free_set_dfs_from_start(
    grid_n: int,
    rng: random.Random,
    free_ratio: float,
    start_pos1: int,
    *,
    anti_cluster_alpha: float,
    square_penalty_alpha: float,
    fork_prob: float,
    max_cycle_ratio: float,
    max_restarts: int = 10000,
) -> Set[int]:
    """
    Generate a (mostly) corridor-ish but fork-capable connected free-set using an anti-cluster biased DFS.
    If we get stuck before target OR the shape is too "roomy" (clustered), restart until acceptable.

    Determinism: we draw an 'attempt_seed' from rng per restart; same init_seed => same result.
    """
    if not (0.0 < free_ratio <= 1.0):
        raise ValueError("free_ratio must be in (0, 1].")
    if anti_cluster_alpha < 0.0:
        raise ValueError("anti_cluster_alpha must be >= 0.")
    if square_penalty_alpha < 0.0:
        raise ValueError("square_penalty_alpha must be >= 0.")
    if not (0.0 <= fork_prob <= 1.0):
        raise ValueError("fork_prob must be in [0,1].")
    if max_cycle_ratio < 1.0:
        raise ValueError("max_cycle_ratio must be >= 1.0 (1.0 corresponds to a forest).")

    npos = grid_n * grid_n
    if not (1 <= start_pos1 <= npos):
        raise ValueError(f"start_pos1 out of range: {start_pos1} not in [1, {npos}]")

    target = int(round(free_ratio * npos))
    target = max(2, min(npos, target))

    start0 = pos1_to_idx0(start_pos1)

    for _attempt in range(max_restarts + 1):
        attempt_seed = rng.randrange(2**32)
        rng_attempt = random.Random(attempt_seed)

        visited0 = _dfs_forky_once(
            grid_n=grid_n,
            rng=rng_attempt,
            start0=start0,
            target=target,
            anti_cluster_alpha=anti_cluster_alpha,
            square_penalty_alpha=square_penalty_alpha,
            fork_prob=fork_prob,
            max_cycle_ratio=max_cycle_ratio,
        )
        if visited0 is not None and len(visited0) >= target:
            return {idx0_to_pos1(x) for x in visited0}

    raise RuntimeError(
        f"DFS restarts exceeded max_restarts={max_restarts} without reaching target={target} "
        f"on grid {grid_n}x{grid_n}. Try lowering free_ratio, increasing max_cycle_ratio, "
        f"or decreasing anti_cluster_alpha/square_penalty_alpha."
    )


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
    directed_edges: List[Tuple[int, int]],
    free_set: Set[int],
    init_at: int,
    goal_at: int,
) -> str:
    lines: List[str] = []
    n_positions = grid_n * grid_n

    lines.append(f";;; mazefree problem {grid_n}x{grid_n}")
    lines.append(f";;; positions: p1 .. p{n_positions} (row-major)")
    lines.append("")
    lines.append(f"(define (problem {problem_name})")
    lines.append("(:domain mazefree)")
    lines.append("")
    lines.append(make_objects_block(grid_n))
    lines.append("")
    lines.append("(:init")

    for (u, v) in directed_edges:
        lines.append(f"    (connected {pos_index_to_name(u)} {pos_index_to_name(v)})")

    lines.append("")
    for p in sorted(free_set):
        lines.append(f"    (free {pos_index_to_name(p)})")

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
        prog="mazefree_generator.py",
        description="Generate mazefree PDDL problems with shared init states and per-problem goals.",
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
    parser.add_argument(
        "--all-start-positions",
        action="store_true",
        help=(
            "If set, choose the growth-start deterministically by init-group: "
            "group0->p1, group1->p2, ... wrapping after p{N*N}."
        ),
    )
    parser.add_argument(
        "--free-ratio",
        type=float,
        default=0.5,
        help="Proportion of grid cells to mark as (free ...) (default: 0.5).",
    )
    parser.add_argument(
        "--anti-cluster-alpha",
        type=float,
        default=2.0,
        help=(
            "Bias strength against creating contiguous clusters. "
            "Higher => fewer/lower-likelihood clusters (default: 2.0)."
        ),
    )
    parser.add_argument(
        "--square-penalty-alpha",
        type=float,
        default=4.0,
        help=(
            "Extra penalty when adding a cell would complete a 2x2 all-free block. "
            "Higher => fewer small 'rooms' (default: 4.0)."
        ),
    )
    parser.add_argument(
        "--fork-prob",
        type=float,
        default=0.35,
        help=(
            "Probability controlling branching when do_forks=True: "
            "higher => more forks, lower => more corridor-like (default: 0.35)."
        ),
    )
    parser.add_argument(
        "--max-cycle-ratio",
        type=float,
        default=1.12,
        help=(
            "Reject layouts that are too dense ('roomy'). "
            "1.0 ~ forest-like; larger allows more cycles/rooms (default: 1.12)."
        ),
    )
    parser.add_argument(
        "--far-goal",
        action="store_true",
        help=(
            "Keep init as the growth-start. Set goal to the farthest reachable free cell from init. "
            "Goal seed is ignored."
        ),
    )
    parser.add_argument(
        "--far-init-and-goal",
        action="store_true",
        help=(
            "Generate the layout exactly as usual (same growth-start and RNG). Then change init/goal "
            "to the most separated pair of free cells, with the constraint that the growth-start itself "
            "is not used as an endpoint. Goal seed is ignored."
        ),
    )

    args = parser.parse_args()

    if args.grid_n < 2:
        raise ValueError("grid_n must be >= 2")
    if args.num_problems <= 0:
        raise ValueError("num_problems must be >= 1")
    if args.num_init_states < 1 or args.num_init_states > args.num_problems:
        raise ValueError("num_init_states must be in [1, num_problems]")
    if not (0.0 < args.free_ratio <= 1.0):
        raise ValueError("--free-ratio must be in (0,1].")
    if args.anti_cluster_alpha < 0.0:
        raise ValueError("--anti-cluster-alpha must be >= 0.")
    if args.square_penalty_alpha < 0.0:
        raise ValueError("--square-penalty-alpha must be >= 0.")
    if not (0.0 <= args.fork_prob <= 1.0):
        raise ValueError("--fork-prob must be in [0,1].")
    if args.max_cycle_ratio < 1.0:
        raise ValueError("--max-cycle-ratio must be >= 1.0.")
    if args.far_goal and args.far_init_and_goal:
        raise ValueError("Choose at most one of --far-goal or --far-init-and-goal.")

    outdir = Path(args.out_dir)
    outdir.mkdir(parents=True, exist_ok=True)

    npos = args.grid_n * args.grid_n

    directed_edges = all_directed_grid_edges(args.grid_n)

    init_seeds = gen_seeds(args.init_seed, args.num_problems)
    goal_seeds = gen_unique_seeds(args.goal_seed, args.num_problems)

    group_starts, group_sizes = compute_group_starts_sizes(args.num_problems, args.num_init_states)

    # Per init-group: layout + (possibly) fixed init/goal
    group_free_sets: List[Set[int]] = []
    group_growth_start: List[int] = []
    group_init_pos: List[int] = []
    group_goal_pos: List[int] = []

    for g in range(args.num_init_states):
        rng_init = random.Random(init_seeds[g])

        # Growth-start is chosen exactly as in the default behavior.
        if args.all_start_positions:
            growth_start = (g % npos) + 1
        else:
            growth_start = rng_init.randrange(1, npos + 1)

        free_set = gen_free_set_dfs_from_start(
            grid_n=args.grid_n,
            rng=rng_init,  # IMPORTANT: deterministic restarts for a given init seed
            free_ratio=args.free_ratio,
            start_pos1=growth_start,
            anti_cluster_alpha=args.anti_cluster_alpha,
            square_penalty_alpha=args.square_penalty_alpha,
            fork_prob=args.fork_prob,
            max_cycle_ratio=args.max_cycle_ratio,
        )

        # Default endpoints
        init_at = growth_start
        goal_at = -1  # placeholder if per-problem

        if args.far_goal:
            goal_at = _farthest_from_source_in_free_set(
                grid_n=args.grid_n,
                free_set_pos1=free_set,
                source_pos1=init_at,
                disallow={init_at},
            )

        elif args.far_init_and_goal:
            # Layout must remain identical to default; only endpoints change afterwards.
            # Constraint: growth_start is not an endpoint, but it remains free and usable in paths.
            init_at, goal_at = _diameter_endpoints_in_free_set(
                grid_n=args.grid_n,
                free_set_pos1=free_set,
                banned_endpoints={growth_start},
            )
            if init_at == goal_at and len(free_set) > 1:
                # deterministic fallback
                alt = next(p for p in sorted(free_set) if p != init_at)
                goal_at = alt

        group_free_sets.append(free_set)
        group_growth_start.append(growth_start)
        group_init_pos.append(init_at)
        group_goal_pos.append(goal_at)

    # Generate problems
    for offset in range(args.num_problems):
        i = args.start_index + offset
        pname = f"{args.prefix}-{i}"
        path = outdir / f"{pname}.pddl"

        g = group_index_for_problem(offset, group_starts, group_sizes)
        free_set = group_free_sets[g]
        init_at = group_init_pos[g]
        growth_start = group_growth_start[g]

        if args.far_goal or args.far_init_and_goal:
            goal_at = group_goal_pos[g]
            if goal_at == -1:
                raise RuntimeError("Internal error: goal_at not set for far-* mode.")

            mode = "far-goal" if args.far_goal else "far-init-and-goal"
            extra = f"growth-start={pos_index_to_name(growth_start)}, goal-seed={goal_seeds[offset]} (ignored)"

            print(
                f"Problem {i}: init-seed={init_seeds[g]} (group {g+1}/{args.num_init_states}), "
                f"{extra}, free={len(free_set)}, "
                f"init-at={pos_index_to_name(init_at)}, goal-at={pos_index_to_name(goal_at)} [{mode}]"
            )
        else:
            rng_goal = random.Random(goal_seeds[offset])
            free_list = sorted(free_set)

            goal_at = rng_goal.choice(free_list)
            while goal_at == init_at:
                goal_at = rng_goal.choice(free_list)

            print(
                f"Problem {i}: init-seed={init_seeds[g]} (group {g+1}/{args.num_init_states}), "
                f"goal-seed={goal_seeds[offset]}, free={len(free_set)}, "
                f"init-at={pos_index_to_name(init_at)}, goal-at={pos_index_to_name(goal_at)}"
            )

        pddl = render_problem(
            problem_name=pname,
            grid_n=args.grid_n,
            directed_edges=directed_edges,
            free_set=free_set,
            init_at=init_at,
            goal_at=goal_at,
        )
        path.write_text(pddl, encoding="utf-8")

    print(f"Generated {args.num_problems} problems in {outdir.resolve()}")


if __name__ == "__main__":
    main()