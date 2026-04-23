#!/usr/bin/env python3
"""
Lift a "grounded-by-name" PDDL domain where predicate/action identifiers encode objects as:

  predname___obj1_obj2...---
  predname___---                (arity 0)

and actions are fully grounded with :parameters ().

What this script does
---------------------
1) Predicates:
   - From the domain (:predicates ...) section, it produces a lifted predicate set by
     grouping by (base_name, arity) and outputting one predicate per group:
       (clear ?x)
       (on ?x ?y)
       (handempty)

2) Actions:
   - For each grounded action instance (e.g., unstack___7_4---), it creates a lifted
     action instance by mapping the objects in the action name to variables (?x, ?y, ?z, ...),
     and applying the substitution inside preconditions/effects.
   - Then, for each base action name (e.g., "unstack"), it aggregates all lifted instances
     and builds ONE lifted action schema via majority vote over literals (strict > 50%).
   - It also reports, for each base action, the distribution of distinct lifted variants:
     the % of grounded actions that resulted in each lifted (pre/effect) structure.

Output
------
- Writes the lifted domain to stdout by default (or to -o / --output).
- Writes variant statistics to stderr by default (or to --stats as JSON).

Usage
-----
  python lift_ground_pddl_domain.py path/to/domain.pddl > lifted_domain.pddl

Optional:
  python lift_ground_pddl_domain.py in.pddl -o out.pddl --stats stats.json
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


# ---------------------------
# Small S-expression parser
# ---------------------------

_TOKEN_RE = re.compile(r"\(|\)|[^\s()]+", re.UNICODE)


def _strip_pddl_comments(text: str) -> str:
    # PDDL comments start with ';' and run to end of line
    return re.sub(r";[^\n]*", "", text)


def tokenize_pddl(text: str) -> List[str]:
    text = _strip_pddl_comments(text)
    return _TOKEN_RE.findall(text)


def parse_sexpr(tokens: List[str]) -> Any:
    """Parse tokens into nested Python lists/strings."""
    i = 0

    def parse_one() -> Any:
        nonlocal i
        if i >= len(tokens):
            raise ValueError("Unexpected end of tokens.")
        tok = tokens[i]
        if tok == "(":
            i += 1
            out = []
            while i < len(tokens) and tokens[i] != ")":
                out.append(parse_one())
            if i >= len(tokens) or tokens[i] != ")":
                raise ValueError("Missing ')'.")
            i += 1
            return out
        if tok == ")":
            raise ValueError("Unexpected ')'.")
        i += 1
        return tok

    exprs = []
    while i < len(tokens):
        exprs.append(parse_one())

    if len(exprs) != 1:
        # PDDL files typically contain exactly one top-level (define ...)
        # but be permissive: if multiple, wrap them
        return ["__TOP__"] + exprs
    return exprs[0]


# ---------------------------
# Ground-name decoding
# ---------------------------

_ENC_SUFFIX = "---"
_ENC_MID = "___"


def decode_encoded_symbol(sym: str) -> Tuple[str, List[str]]:
    """
    Decode 'base___obj1_obj2---' into ('base', ['obj1','obj2']).
    Decode 'base___---' into ('base', []).
    """
    if _ENC_MID not in sym or not sym.endswith(_ENC_SUFFIX):
        raise ValueError(f"Symbol does not match expected encoding: {sym!r}")

    base, _, rest = sym.partition(_ENC_MID)
    rest = rest[: -len(_ENC_SUFFIX)]  # remove trailing '---'
    objs = [] if rest == "" else rest.split("_")
    return base, objs


# ---------------------------
# Lifting utilities
# ---------------------------

_VAR_POOL = [
    "?x", "?y", "?z", "?w", "?v", "?u", "?t", "?s", "?r", "?q", "?p", "?o", "?n", "?m", "?l", "?k",
    "?j", "?i", "?h", "?g", "?f", "?e", "?d", "?c", "?b", "?a",
]


def ensure_var_pool(n: int) -> List[str]:
    if n <= len(_VAR_POOL):
        return _VAR_POOL[:n]
    # Extend deterministically if needed
    extra = [f"?v{i}" for i in range(n - len(_VAR_POOL))]
    return _VAR_POOL + extra


def is_list(x: Any) -> bool:
    return isinstance(x, list)


def extract_and_literals(expr: Any) -> List[Any]:
    """
    Normalize precondition/effect expression into a flat list of literals.
    Accepts:
      (and lit1 lit2 ...)  -> [lit1, lit2, ...]
      (p___...---)         -> [[p___...---]]
      (not (p___...---))   -> [['not', ['p___...---']]]
      () or missing        -> []
    """
    if expr is None:
        return []
    if expr == []:
        return []
    if is_list(expr) and len(expr) > 0 and expr[0] == "and":
        return list(expr[1:])
    return [expr]


@dataclass(frozen=True)
class LiftedLiteral:
    neg: bool                    # True if (not ...)
    pred: str                    # base predicate name, e.g., "on"
    args: Tuple[str, ...]        # variables, e.g., ("?x","?y")

    def atom_key(self) -> Tuple[str, Tuple[str, ...]]:
        return (self.pred, self.args)

    def to_pddl(self) -> str:
        if len(self.args) == 0:
            atom = f"({self.pred})"
        else:
            atom = f"({self.pred} {' '.join(self.args)})"
        return f"(not {atom})" if self.neg else atom


@dataclass(frozen=True)
class LiftedActionInstance:
    base_name: str
    param_vars: Tuple[str, ...]          # (?x ?y ...)
    pre: Tuple[LiftedLiteral, ...]
    eff: Tuple[LiftedLiteral, ...]


def lift_ground_action_instance(action_form: List[Any]) -> LiftedActionInstance:
    """
    action_form is like:
      [':action', 'unstack___7_4---', ':parameters', [], ':precondition', [...], ':effect', [...]]
    """
    if not action_form or action_form[0] != ":action":
        raise ValueError("Not an :action form")

    if len(action_form) < 2 or not isinstance(action_form[1], str):
        raise ValueError("Malformed :action form (missing name)")

    ground_name = action_form[1]
    base_action, name_objs = decode_encoded_symbol(ground_name)

    # Parse key-value sections
    kv: Dict[str, Any] = {}
    i = 2
    while i < len(action_form):
        key = action_form[i]
        if not isinstance(key, str) or not key.startswith(":"):
            raise ValueError(f"Malformed :action sections near token {action_form[i]!r} in {ground_name}")
        if i + 1 >= len(action_form):
            raise ValueError(f"Missing value for key {key} in {ground_name}")
        kv[key] = action_form[i + 1]
        i += 2

    pre_expr = kv.get(":precondition", [])
    eff_expr = kv.get(":effect", [])
    pre_lits_expr = extract_and_literals(pre_expr)
    eff_lits_expr = extract_and_literals(eff_expr)

    # Collect all objects appearing in literals (should match name_objs; if not, include extras)
    seen_objs: List[str] = list(name_objs)
    seen_set = set(seen_objs)

    def collect_objs_from_literal(lit_expr: Any) -> None:
        # lit_expr: (p___...---) as ['p___...---'] or (not (p___...---)) as ['not', ['p___...---']]
        if not is_list(lit_expr) or len(lit_expr) == 0:
            return
        if lit_expr[0] == "not":
            if len(lit_expr) < 2:
                return
            atom = lit_expr[1]
        else:
            atom = lit_expr

        if not is_list(atom) or len(atom) == 0 or not isinstance(atom[0], str):
            return
        sym = atom[0]
        try:
            _, objs = decode_encoded_symbol(sym)
        except ValueError:
            return

        for o in objs:
            if o not in seen_set:
                seen_set.add(o)
                seen_objs.append(o)

    for le in pre_lits_expr:
        collect_objs_from_literal(le)
    for le in eff_lits_expr:
        collect_objs_from_literal(le)

    if len(seen_objs) != len(name_objs):
        extras = [o for o in seen_objs if o not in set(name_objs)]
        print(
            f"[WARN] Action {ground_name}: found objects in literals not in action name: {extras}. "
            f"These will be added as extra parameters.",
            file=sys.stderr,
        )

    var_pool = ensure_var_pool(len(seen_objs))
    obj2var = {obj: var_pool[idx] for idx, obj in enumerate(seen_objs)}
    param_vars = tuple(obj2var[o] for o in seen_objs)  # include extras if any

    def lift_literal(lit_expr: Any) -> LiftedLiteral:
        if not is_list(lit_expr) or len(lit_expr) == 0:
            raise ValueError(f"Unexpected literal expression in {ground_name}: {lit_expr!r}")

        neg = False
        atom = lit_expr
        if lit_expr[0] == "not":
            neg = True
            if len(lit_expr) != 2:
                raise ValueError(f"Malformed (not ...) literal in {ground_name}: {lit_expr!r}")
            atom = lit_expr[1]

        if not is_list(atom) or len(atom) != 1 or not isinstance(atom[0], str):
            raise ValueError(f"Expected atom of form (sym) in {ground_name}, got: {atom!r}")

        sym = atom[0]
        pred_base, objs = decode_encoded_symbol(sym)
        args = tuple(obj2var[o] for o in objs)
        return LiftedLiteral(neg=neg, pred=pred_base, args=args)

    lifted_pre = tuple(lift_literal(le) for le in pre_lits_expr)
    lifted_eff = tuple(lift_literal(le) for le in eff_lits_expr)

    return LiftedActionInstance(
        base_name=base_action,
        param_vars=param_vars,
        pre=lifted_pre,
        eff=lifted_eff,
    )


def literal_sort_key(l: LiftedLiteral) -> Tuple:
    # Positive before negative, then by predicate, then by arity, then args
    return (1 if l.neg else 0, l.pred, len(l.args), l.args)


def majority_vote_literals(instances: Sequence[LiftedActionInstance]) -> Tuple[List[LiftedLiteral], List[LiftedLiteral]]:
    """
    Strict majority vote (> 50%) on preconditions and effects separately.
    Conflict resolution: if both positive and negative forms for the same atom
    pass the threshold, keep the more frequent one; if tie, drop both.
    """
    if not instances:
        return [], []

    n = len(instances)

    def vote(field: str) -> List[LiftedLiteral]:
        # Count signed literals
        cnt_signed: Counter[LiftedLiteral] = Counter()
        # Also track signed counts per underlying atom (pred,args) for conflict resolution
        cnt_by_atom_sign: Dict[Tuple[str, Tuple[str, ...]], Dict[bool, int]] = defaultdict(lambda: {False: 0, True: 0})

        for inst in instances:
            lits = getattr(inst, field)
            # treat as set for voting presence/absence per instance
            s = set(lits)
            for lit in s:
                cnt_signed[lit] += 1
                cnt_by_atom_sign[lit.atom_key()][lit.neg] += 1

        # First, candidates that pass strict majority
        candidates = {lit for lit, c in cnt_signed.items() if c > n / 2}

        # Resolve conflicts where both signs got in
        final: List[LiftedLiteral] = []
        for atom_key, sign_counts in cnt_by_atom_sign.items():
            pos_lit = LiftedLiteral(neg=False, pred=atom_key[0], args=atom_key[1])
            neg_lit = LiftedLiteral(neg=True, pred=atom_key[0], args=atom_key[1])
            pos_in = pos_lit in candidates
            neg_in = neg_lit in candidates

            if pos_in and not neg_in:
                final.append(pos_lit)
            elif neg_in and not pos_in:
                final.append(neg_lit)
            elif pos_in and neg_in:
                # pick the higher count; if tie, drop both
                cp = sign_counts[False]
                cn = sign_counts[True]
                if cp > cn:
                    final.append(pos_lit)
                elif cn > cp:
                    final.append(neg_lit)
                else:
                    pass  # tie -> drop

        final.sort(key=literal_sort_key)
        return final

    voted_pre = vote("pre")
    voted_eff = vote("eff")
    return voted_pre, voted_eff


# ---------------------------
# Domain extraction / formatting
# ---------------------------

def sexpr_is(form: Any, head: str) -> bool:
    return is_list(form) and len(form) > 0 and form[0] == head


def format_simple_form(form: Any, indent: int = 0) -> str:
    """
    Generic formatter for "other" domain forms we keep unchanged (e.g., :requirements).
    This is not a perfect pretty-printer; it’s intended to be valid PDDL.
    """
    sp = " " * indent

    if isinstance(form, str):
        return sp + form

    if not is_list(form):
        return sp + str(form)

    # If it's flat (no nested lists), print in one line
    if all(isinstance(x, str) for x in form):
        return sp + "(" + " ".join(form) + ")"

    # Otherwise multi-line
    out = [sp + "(" + (form[0] if isinstance(form[0], str) else "")]
    for item in form[1:]:
        out.append(format_simple_form(item, indent + 2))
    out.append(sp + ")")
    return "\n".join(out)


def build_lifted_predicates(pred_forms: List[Any]) -> List[Tuple[str, int]]:
    """
    pred_forms: list like [['clear___0---'], ['on___0_1---'], ...]
    Returns sorted list of (base_pred, arity).
    """
    groups = set()
    for pf in pred_forms:
        if not is_list(pf) or len(pf) != 1 or not isinstance(pf[0], str):
            raise ValueError(f"Unexpected predicate entry in (:predicates ...): {pf!r}")
        base, objs = decode_encoded_symbol(pf[0])
        groups.add((base, len(objs)))

    return sorted(groups, key=lambda x: (x[0], x[1]))


def format_predicate_decl(base: str, arity: int, indent: int = 4) -> str:
    vars_ = ensure_var_pool(arity)
    args = "" if arity == 0 else " " + " ".join(vars_)
    return (" " * indent) + f"({base}{args})"


def format_literal_line(lit: LiftedLiteral, indent: int = 6) -> str:
    return (" " * indent) + lit.to_pddl()


def format_action_schema(
    name: str,
    param_vars: Sequence[str],
    pre_lits: Sequence[LiftedLiteral],
    eff_lits: Sequence[LiftedLiteral],
    indent: int = 2,
) -> str:
    sp = " " * indent
    params_str = " ".join(param_vars)
    out = []
    out.append(f"{sp}(:action {name}")
    out.append(f"{sp} :parameters ({params_str})")

    # Precondition
    out.append(f"{sp} :precondition (and")
    for lit in pre_lits:
        out.append(format_literal_line(lit, indent=indent + 4))
    out.append(f"{sp} )")

    # Effect
    out.append(f"{sp} :effect (and")
    for lit in eff_lits:
        out.append(format_literal_line(lit, indent=indent + 4))
    out.append(f"{sp} )")

    out.append(f"{sp})")
    return "\n".join(out)


# ---------------------------
# Main
# ---------------------------

def lift_domain(domain_sexpr: Any) -> Tuple[str, List[str], Dict[str, Any]]:
    """
    Returns:
      domain_name, list_of_action_schema_strings, stats_dict
    """
    if not is_list(domain_sexpr) or len(domain_sexpr) < 2 or domain_sexpr[0] != "define":
        raise ValueError("Expected top-level (define ...) in the domain file.")

    # Find (domain <name>)
    domain_name = None
    body_forms = []
    for item in domain_sexpr[1:]:
        if sexpr_is(item, "domain") and len(item) >= 2 and isinstance(item[1], str):
            domain_name = item[1]
        else:
            body_forms.append(item)
    if domain_name is None:
        raise ValueError("Could not find (domain <name>) in the domain file.")

    # Separate :predicates, :action, and other forms
    pred_section = None
    action_forms: List[List[Any]] = []
    other_forms: List[Any] = []

    for form in body_forms:
        if sexpr_is(form, ":predicates"):
            pred_section = form
        elif sexpr_is(form, ":action"):
            action_forms.append(form)  # type: ignore[arg-type]
        else:
            other_forms.append(form)

    if pred_section is None:
        raise ValueError("Domain has no (:predicates ...) section.")

    # Lift predicates
    pred_forms = pred_section[1:]
    lifted_pred_groups = build_lifted_predicates(pred_forms)

    # Lift each grounded action instance
    lifted_instances_by_base: Dict[str, List[LiftedActionInstance]] = defaultdict(list)
    for af in action_forms:
        inst = lift_ground_action_instance(af)
        lifted_instances_by_base[inst.base_name].append(inst)

    # For each base action: compute variant distribution + majority-vote schema
    stats: Dict[str, Any] = {"domain": domain_name, "actions": {}}
    lifted_action_schemas: List[str] = []

    for base_action in sorted(lifted_instances_by_base.keys()):
        instances = lifted_instances_by_base[base_action]

        # Handle possible differing arities: vote on the most common param length
        arity_counts = Counter(len(i.param_vars) for i in instances)
        chosen_arity, _ = arity_counts.most_common(1)[0]
        chosen_instances = [i for i in instances if len(i.param_vars) == chosen_arity]
        dropped = len(instances) - len(chosen_instances)
        if dropped > 0:
            print(
                f"[WARN] Action {base_action}: multiple arities found {dict(arity_counts)}. "
                f"Using arity={chosen_arity} for voting; dropped {dropped} instances.",
                file=sys.stderr,
            )

        # Variant distribution (over ALL instances, including different arities)
        variant_counter: Counter[Tuple[int, frozenset, frozenset]] = Counter()
        for inst in instances:
            sig = (
                len(inst.param_vars),
                frozenset(inst.pre),
                frozenset(inst.eff),
            )
            variant_counter[sig] += 1

        total = len(instances)
        variants_out = []
        for sig, c in variant_counter.most_common():
            arity, pre_set, eff_set = sig
            variants_out.append(
                {
                    "arity": arity,
                    "count": c,
                    "percent": 100.0 * c / total,
                    "pre": sorted([l.to_pddl() for l in pre_set]),
                    "eff": sorted([l.to_pddl() for l in eff_set]),
                }
            )

        # Majority vote schema (on chosen arity subset)
        voted_pre, voted_eff = majority_vote_literals(chosen_instances)
        param_vars = ensure_var_pool(chosen_arity)
        schema_str = format_action_schema(
            name=base_action,
            param_vars=param_vars,
            pre_lits=voted_pre,
            eff_lits=voted_eff,
            indent=2,
        )
        lifted_action_schemas.append(schema_str)

        stats["actions"][base_action] = {
            "num_ground_actions": total,
            "arity_counts": dict(arity_counts),
            "all_share_same_lifted_action": (len(variant_counter) == 1),
            "variants": variants_out,
            "majority_voted_schema": {
                "arity": chosen_arity,
                "parameters": list(param_vars),
                "pre": [l.to_pddl() for l in voted_pre],
                "eff": [l.to_pddl() for l in voted_eff],
            },
        }

    # Build the final lifted domain text
    out_lines: List[str] = []
    out_lines.append(f"(define (domain {domain_name})")

    # Keep other forms (requirements/types/constants/...)
    for form in other_forms:
        out_lines.append(format_simple_form(form, indent=2))

    # Predicates
    out_lines.append("  (:predicates")
    for base, arity in lifted_pred_groups:
        out_lines.append(format_predicate_decl(base, arity, indent=4))
    out_lines.append("  )")
    out_lines.append("")

    # Actions
    for a in lifted_action_schemas:
        out_lines.append(a)
        out_lines.append("")

    out_lines.append(")")
    lifted_domain_text = "\n".join(out_lines)

    return lifted_domain_text, lifted_action_schemas, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("domain_path", type=Path, help="Path to the grounded PDDL domain file")
    ap.add_argument("-o", "--output", type=Path, default=None, help="Write lifted domain to this file (default: stdout)")
    args = ap.parse_args()

    text = args.domain_path.read_text(encoding="utf-8", errors="replace")
    tokens = tokenize_pddl(text)
    sexpr = parse_sexpr(tokens)

    # If multiple top-level forms were wrapped, try to find the first (define ...)
    if is_list(sexpr) and len(sexpr) > 0 and sexpr[0] == "__TOP__":
        define_forms = [f for f in sexpr[1:] if sexpr_is(f, "define")]
        if not define_forms:
            raise ValueError("No (define ...) form found in the file.")
        sexpr = define_forms[0]

    lifted_domain_text, _, stats = lift_domain(sexpr)

    # Output lifted domain
    if args.output is None:
        sys.stdout.write(lifted_domain_text)
        if not lifted_domain_text.endswith("\n"):
            sys.stdout.write("\n")
    else:
        args.output.write_text(lifted_domain_text + ("\n" if not lifted_domain_text.endswith("\n") else ""), encoding="utf-8")

    # Output stats
    print("\n----- Lifted action - % ground actions that agree -----\n")

    for act_name in sorted(stats["actions"].keys()):
        act_info = stats["actions"][act_name]
        total = act_info["num_ground_actions"]
        variants = act_info["variants"]  # already sorted by count desc in lift_domain()

        if total == 0 or not variants:
            agree_pct = 0.0
        else:
            # The first variant is the most common lifted variant among ground actions
            agree_pct = variants[0]["percent"]

        # Format like your example (no extra fields)
        if abs(agree_pct - 100.0) < 1e-12:
            agree_str = "100%"
        else:
            # tweak decimals if you prefer
            agree_str = f"{agree_pct:.2f}%"

        print(f"> {act_name} - {agree_str} ground actions")



if __name__ == "__main__":
    main()