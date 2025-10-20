#!/usr/bin/env python3
"""
> aggregate_accuracy.py
Script to aggregate accuracy values from YAML result files from experiments in the "experiments" folder.
It receives as a single argument a pattern (e.g., experiments/bw_3b_train_5000_p=16_i=u_lr=1.0e-02_b=32_g=0.0_bce=10.0_clip=0.01_its=5000_s=*),
and aggregates the accuracy values of the YAML files in the matching directories (e.g., the accuracy in "bw_3b_test.yaml" and "bw_3b_train_5000.yaml").

Usage:
    python aggregate_experiment_accuracies.py <folder_pattern>
Example:
    python scripts/aggregate_accuracy.py "experiments/bw_3b_train_10000_p=16_i=u_lr=1.0e-02_b=32_g=0_bce=10.0_wc=0_gc=0_its=5000_s=*"

NOTE: use "" for the provided path, as zsh expands * into all the files matched (and we want to avoid this).
"""
import sys
import os
import glob
import yaml
import re
import statistics

def find_experiment_dirs(pattern):
    # Use glob to expand shell-style wildcards
    dirs = [d for d in glob.glob(pattern) if os.path.isdir(d)]
    return sorted(dirs)


def collect_yaml_files(experiment_dirs):
    # Gather YAML filenames (excluding model.yaml) for each directory
    file_sets = []
    for d in experiment_dirs:
        ymls = [os.path.basename(p) for p in glob.glob(os.path.join(d, '*.yaml'))]
        filtered = [f for f in ymls if f != 'model.yaml']
        file_sets.append(set(filtered))
    return file_sets


def check_consistency(file_sets):
    # Ensure all sets are identical
    first = file_sets[0]
    for s in file_sets[1:]:
        if s != first:
            missing_in_first = s - first
            missing_in_other = first - s
            msg = []
            if missing_in_first:
                msg.append(f"Missing in first: {sorted(missing_in_first)}")
            if missing_in_other:
                msg.append(f"Missing in other: {sorted(missing_in_other)}")
            raise RuntimeError("YAML file mismatch:\n" + "\n".join(msg))


def get_accuracy(path):
    """
    Alternative method to yaml.save_load to extract the accuracy value from a YAML file (path).
    """
    _accuracy_re = re.compile(r'^\s*accuracy\s*:\s*([0-9]+(?:\.[0-9]+)?)')

    with open(path, 'r') as f:
        for line in f:
            m = _accuracy_re.match(line)
            if m:
                return float(m.group(1))
    raise KeyError(f"'accuracy' not found in {path!r}")

def aggregate_accuracies(experiment_dirs, filenames):
    results = {}
    for fname in filenames:
        values = []
        for d in experiment_dirs:
            path = os.path.join(d, fname)
            acc = get_accuracy(path) # We don't use yaml.safe_load because it is veeeery slow for large files
            if not isinstance(acc, (int, float)):
                raise ValueError(f"Accuracy in {path!r} is not a number: {acc!r}")
            values.append(float(acc))
        mean_val = statistics.mean(values)
        std_val = statistics.stdev(values) if len(values) > 1 else 0.0
        results[fname] = {'values': values, 'mean': mean_val, 'std': std_val}
    return results


def main():
    if len(sys.argv) != 2 and len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <folder_pattern> <--verbose (optionally)>")
        sys.exit(1)

    pattern = sys.argv[1]
    exp_dirs = find_experiment_dirs(pattern)
    if not exp_dirs:
        print(f"No experiment directories match pattern: {pattern}")
        sys.exit(1)

    # Only obtain the name, not the full path
    if len(sys.argv) == 3 and sys.argv[2] == '--verbose':
        print("> Experiment directories:", [os.path.basename(d) for d in exp_dirs], '\n')

    file_sets = collect_yaml_files(exp_dirs)
    try:
        check_consistency(file_sets)
    except RuntimeError as e:
        print(e)
        sys.exit(2)

    common_files = sorted(file_sets[0])
    aggregated = aggregate_accuracies(exp_dirs, common_files)

    for fname, stats in aggregated.items():
        print(f"> {fname}")
        print(f"values = {stats['values']}")
        print(f"mean = {stats['mean']:.3f}")
        print(f"std = {stats['std']:.3f}\n")

if __name__ == '__main__':
    main()
