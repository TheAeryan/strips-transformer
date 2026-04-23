#!/usr/bin/env python3
"""
get_init_atoms_maze.py

Print (newline-separated) all possible:
  - (connected pi pj) atoms for an NxN grid (4-neighborhood, directed)
  - (at pX) atoms for all positions

Numbering:
  p1 is the top-left corner, then left->right, top->bottom (row-major).

Usage:
  python get_init_atoms_maze.py 5
"""

from __future__ import annotations

import argparse
from typing import List, Tuple


def pos_name(i: int) -> str:
    return f"p{i}"


def build_directed_grid_edges(n: int) -> List[Tuple[int, int]]:
    """
    All possible directed edges (i -> j) between 4-neighbor cells in an NxN grid.
    Positions are 1-indexed in row-major order.
    """
    edges: List[Tuple[int, int]] = []
    total = n * n

    def rc_to_idx(r: int, c: int) -> int:
        return r * n + c + 1

    for idx in range(1, total + 1):
        r = (idx - 1) // n
        c = (idx - 1) % n

        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nr, nc = r + dr, c + dc
            if 0 <= nr < n and 0 <= nc < n:
                j = rc_to_idx(nr, nc)
                edges.append((idx, j))

    return edges


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="get_init_atoms_maze.py",
        description="Print all possible (connected pi pj) and (at pX) atoms for an NxN maze grid.",
    )
    parser.add_argument("size", type=int, help="Maze size N for an NxN grid (N>=2).")
    args = parser.parse_args()

    n = args.size
    if n < 2:
        raise ValueError("size must be >= 2")

    # connected atoms (directed)
    edges = build_directed_grid_edges(n)
    for u, v in edges:
        print(f"(connected {pos_name(u)} {pos_name(v)})")

    # at atoms
    for i in range(1, n * n + 1):
        print(f"(at {pos_name(i)})")


if __name__ == "__main__":
    main()