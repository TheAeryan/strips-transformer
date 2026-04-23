"""
This script generates the all-true init state that we need to provide (in PDDL format) to translate_and_plan.py.
It takes as input the path to a PDDL domain and a sequence of object names. Then, it returns all the ground atoms (without repeated obj indexes). At the moment,
we do not take into consideration the object types of predicates.

Example:
    > python scripts/generate_all_true_init_state.py data/domains/blocksworld.pddl "b1 b2 b3"

NOTE: this script is not suited for domain with types and other restrictions on the set of ground atoms (e.g., for logistics, etc.)
"""

from lifted_pddl import Parser
from pathlib import Path
import argparse
import itertools


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Generate all-true init state for a given PDDL domain and object names."
    )
    parser.add_argument(
        "domain_path",
        type=Path,
        help="Path to the PDDL domain file.",
    )
    parser.add_argument(
        "objects",
        type=str,
        help="Space-separated list of object names.",
    )
    
    args = parser.parse_args()
    
    args.objects = args.objects.split()

    return args


if __name__ == "__main__":
    # Parse args
    args = parse_arguments()
    object_inds = tuple(range(len(args.objects)))

    # Parse domain
    parser = Parser()
    parser.parse_domain(args.domain_path)

    # We iterate over the predicates in the domain
    # For each predicate, we obtain all the possible instantiations, which do not include repeated objs
    atoms = []

    for pred_name, pred_args in parser.predicates:
        arity = len(pred_args)

        if arity > 0:
            obj_tuples = itertools.product(object_inds, repeat=arity)
            atoms_curr_pred = [(pred_name, t) for t in obj_tuples if len(t) == len(set(t))]
        else:
            atoms_curr_pred = [(pred_name, tuple())]

        atoms.extend(atoms_curr_pred)

    # We convert to a PDDL problem using the lifted-pddl parser
    # NOTE: for now, we need to set the type of each object by hand
    parser.object_names = list(args.objects)
    parser.object_types = ["object" for _ in args.objects]
    parser.atoms = atoms
    parser.goals = set() # We don't need a goal

    # We just print to the terminal
    print(parser.dump_pddl_problem("all_true_init_state_problem"))

    # We also print the number of atoms generated
    print("\n > Num Atoms generated:", len(atoms))
