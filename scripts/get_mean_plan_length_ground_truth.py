"""
    Receives a path like "data/planning_problems/mazefree-5x5*.json" and obtains the mean plan length of the plans obtained by the ground-truth planner with bfs.
"""

import glob
import json
import sys

def mean_bfs_plan_length(path_pattern):
    plan_lengths = []

    for filepath in glob.glob(path_pattern):
        with open(filepath, "r") as f:
            data = json.load(f)

        # Access bfs -> 1000000 -> plan
        bfs_data = data.get("bfs", {})
        run_data = bfs_data.get("1000000", {})
        plan = run_data.get("plan")

        if plan is not None:
            plan_lengths.append(len(plan))

    if not plan_lengths:
        raise ValueError("No valid BFS plans found in the given files.")

    return sum(plan_lengths) / len(plan_lengths)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python mean_bfs_plan.py '<path_with_wildcards>'")
        sys.exit(1)

    path_pattern = sys.argv[1]
    mean_value = mean_bfs_plan_length(path_pattern)
    print(f"Mean BFS plan length: {mean_value}")