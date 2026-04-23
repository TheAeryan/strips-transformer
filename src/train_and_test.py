#!/usr/bin/env python3
"""
> train_and_test.py
Run as: python -m src.train_and_test
Example for training and testing:
    python -m src.train_and_test --train-mode supersede --test-mode supersede --train-dataset train_0 --test-dataset test_0 --num-predicates 3 --weight-init-method c --train-steps 1000 --batch-size 16 --verbose

Main entry point/script for the project. It contains the functionality needed to train and test the model on a dataset.
"""

import argparse
from pathlib import Path
import os
from os.path import dirname, abspath
import yaml
from yaml import CDumper as Dumper  # For fast YAML dataset dumping
import json
import re
from random import choice, sample
from copy import deepcopy
from lifted_pddl import Parser
from collections import deque
from typing import Dict, List, Tuple, Optional, Any
import heapq
import time
import math

import torch
from torch.utils.data import DataLoader, WeightedRandomSampler, Subset
from lightning.pytorch import Trainer, seed_everything
from lightning.pytorch.loggers import TensorBoardLogger

from src.constants_and_utils import *
from src.data_utils import CommonDataset, collate_fn, remove_invalid_and_goal_actions_from_traces
from src.propositional_transformer import LitPropositionalTransformer
from src.vanilla_transformer import LitVanillaTransformer

import pymimir as mm
from pymimir.wrapper_heuristics import FFHeuristic
from pymimir import Heuristic, Problem, State, GroundAction
from pymimir.wrapper_search_brfs import brfs
from pymimir.wrapper_search_gbfs import gbfs_eager


# ----------------------------
# Heuristic: Goal-count (pymimir-compatible)
# ----------------------------

class GoalCountHeuristic(Heuristic):
    """
    Goal-count heuristic: h(s) = (# goals) - (# goals satisfied in s)

    Implemented to match pymimir's Heuristic abstract interface:
      - compute_value(self, state, goal=None) -> float
      - get_preferred_actions(self) -> set[GroundAction]
      - get_problem(self) -> Problem
    """
    def __init__(self, problem: 'Problem') -> None:
        super().__init__()
        assert isinstance(problem, Problem), "Problem must be an instance of Problem."
        self._problem = problem
        self._goal_literals = problem.get_goal_condition().get_literals()

    def get_problem(self) -> 'Problem':
        return self._problem

    def compute_value(self, state: 'State', goal=None) -> float:
        satisfied_goals = sum(1 for literal in self._goal_literals if state.literal_holds(literal))
        return float(len(self._goal_literals) - satisfied_goals)

    def get_preferred_actions(self) -> 'set[GroundAction]':
        # Goal-count does not provide preferred actions
        return set()


def parse_args():
    """
    Parses command line arguments.
    """
    parser = argparse.ArgumentParser(description="Script for training and testing the model.")

    # We use the parameter --name to test the ground truth models (i.e., those where weights are set by hand from the ground truth domain)
    parser.add_argument('--name', type=str, default=None,
                        help=('If this argument is used, we will not use the default experiment ID, but the provided name instead.'
                              'This is useful for debugging or running specific experiments.'))
    parser.add_argument('--datasets-dir', type=Path, default='data/datasets', help='Path to the datasets directory.')
    parser.add_argument('--experiments-dir', type=Path, default='experiments', help='Path to the experiments directory.')
    parser.add_argument('--train-mode', choices=('skip', 'missing', 'supersede'), default='skip',
                        help=('What to do in the training phase:'
                              ' > skip: do not train and jump right to testing'
                              ' > missing: train the model unless it already exists (i.e., the subfolder in experiments already exists)'
                              ' > supersede: train the model and overwrite it if it already exists'))
    parser.add_argument('--test-mode', choices=('skip', 'missing', 'supersede'), default='skip',
                        help=('What to do in the testing phase:'
                              ' > skip: do not test'
                              ' > missing: test the model unless it had already been tested (i.e., the test subfolder already exists)'
                              ' > supersede: test the model while overwriting previous results, if any'
                              'NOTE: we always test on the training dataset, regardless of this argument.'))
    parser.add_argument('--train-dataset', type=str, required=True,
                        help='Name of the training dataset inside the data/datasets folder. Just provide the name, without the YAML extension, e.g., "train_0".')
    parser.add_argument('--test-dataset', type=str, default=None,
                        help='Name of the test dataset inside the data/datasets folder. Just provide the name, without the YAML extension, e.g., "test_0".')
    parser.add_argument('--seed', type=int, default=1, help='Random seed for reproducibility.')
    parser.add_argument('--verbose', action='store_true', default=False,
                        help='Enable verbose output.')
    parser.add_argument('--num-predicates', type=int, default=5, help='Number of predicates/attention heads of the model.')
    parser.add_argument('--weight-init-method', choices=('u', 'c', 'b', 'd', 'z'), default='u',
                        help="Method for initializing the model weights: all constant to 0.5 ('c'), uniformly from [0,1) ('u'), beta distribution B(10,2) ('b'), or discrete (i.e., 0 or 1).")
    parser.add_argument('--train-steps', type=int, default=5000, help='Number of training steps over the whole dataset (the number of epochs will also depend on the dataset size and batch size).')
    parser.add_argument('--val-period', type=int, default=-1, help=('Validation period (in training steps). After training, we save the checkpoint with the best validation accuracy.'
                                                                    'If -1 (default value), we do not perform validation and we save the checkpoint corresponding to the last training step.'))
    parser.add_argument('--lr', type=float, default=0.01, help='Learning rate for the optimizer.')
    parser.add_argument('--batch-size', type=int, default=-1, help='Batch size for training. Use -1 to use the whole dataset as a single batch (i.e., no SGD).')
    parser.add_argument('--gamma', type=float, default=0, help='Weight for the entropy loss used for regularization. It is linearly annealed from gamma to -gamma over the training epochs.')
    parser.add_argument('--weight-clip', type=float, default=0, help='Value for clipping weights (q,k,v values) to improve training stability. Weights are clipped to [0+eps,1-eps].')
    parser.add_argument('--grad-clip', type=float, default=0, help='Gradient clipping value to prevent exploding gradients.')
    parser.add_argument('--bce-weight', type=float, default=0.5, help=('Weight for the negative samples (i.e., invalid actions with label=1) when calculating the weighted BCE loss. Must be between 0 and 1.'
                                                                       'If set to 0.5, it means that we treat positive and negative samples equally. If training from positive traces only, it must be 0.'))
    parser.add_argument('--focal-coeff', type=float, default=3, help='Focal loss coefficient. If > 0, we use focal loss instead of BCE loss. Set to 0 to use normal BCE Loss.')
    parser.add_argument('--log-every-n-steps', type=int, default=50, help='Logging period for Tensorboard (in training steps). Use 0 to disable logging.')
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cpu', help='Device to use for training and evaluation.')
    parser.add_argument('--only-positive-traces', action='store_true', default=False, help='If set, only positive traces will be used for training.')
    parser.add_argument('--only-last-action', action='store_true', default=False, help='If set, only the last action in each trace will be used for computing the gradient during training. Otherwise, all actions will be used.')
    parser.add_argument('--subtraces', action='store_true', default=False, help='If set, we will augment the training dataset with all subtraces of each trace. It can only be used with --only-last-action.')

    parser.add_argument('--save-pddl', dest='save_pddl', action='store_true', help='Translate the weights of the transformer (vanilla or STRIPS) to PDDL, i.e., obtain the PDDL domain.')
    parser.add_argument('--no-save-pddl', dest='save_pddl', action='store_false', help='Do NOT translate the weights of the transformer (vanilla or STRIPS) to PDDL, i.e., do NOT obtain the PDDL domain')
    parser.set_defaults(save_pddl=True)

    parser.add_argument('--plan-mode', choices=('skip', 'missing', 'supersede'), default='skip',
                        help=('What to do in the planning phase:'
                              ' > skip: do not plan'
                              ' > missing: if results.json exists for a given (search,max_nodes) planning folder, skip planning for that config'
                              ' > supersede: remove the entire planning folder for the config and plan again'))
    parser.add_argument('--planning-problems-dir', type=Path, default='data/planning_problems', help='Path to the planning problems directory.')
    parser.add_argument('--planning-problems', type=str, nargs='+', default=[], help='List of problem names (without .PDDL) inside --planning-problems-dir to use for planning.')

    # Planning config (now shared by STRIPS and vanilla)
    parser.add_argument('--plan-search', type=str, nargs='+', choices=('bfs', 'gbfs_goalcount', 'gbfs_ff'), default=['bfs', 'gbfs_ff'],
        help=("Planning search algorithms to use. "
              "Provide one or more of: bfs, gbfs_goalcount, gbfs_ff. "
        )
    )
    parser.add_argument('--plan-max-nodes', type=int, default=1000000,
                        help='Maximum number of generated nodes per problem (budget).')

    parser.add_argument('--qk-reg-coeff', type=float, default=0, help="Strenght of the L1 regularization that tries to push queries and keys (preconds and effects) to 0.")
    parser.add_argument('--init-start-type', choices=('uniform', 'false'), default='uniform', help=("In case we use setup init actions, the type of init-start (if using init atoms) or init-sX (if using init state)."
                                                                                                    "- Uniform: init-start/init-sX have learnable effects and are initialized from an uniform [0,1]"
                                                                                                    "- False: init-start is NOT learnable and makes every atom false (all delete effects). init-sX is learnable and initialized to U[0,0.1]"))
    parser.add_argument('--ckpt', choices=('t', 'a'), default='t', help=("If 't' we use save and test the checkpoint with the best val accuracy when computed per-trace (% traces correctly classified). If 'a' we use the checkpoint with the best val accuracy computed per action."))
    parser.add_argument('--init-p-type', choices=('f', 'l'), default='f', help="Type of effects for actions init-<atom> (when using setup init atoms). If 'f', each one has one single add effect, if 'l', they have learnable add effects.")

    # <Arguments for the Vanilla Transformer>
    parser.add_argument('--model', choices=('strips', 'vanilla'), default='strips', help='Which model to use: STRIPS Transformer or vanilla transformer baseline.')

    # --------------------------------------------------
    # Vanilla Transformer architecture
    # --------------------------------------------------
    parser.add_argument('--d-model', type=int, default=512, help='Embedding dimension of the vanilla transformer.')
    parser.add_argument('--n-heads', type=int, default=8, help='Number of attention heads in the vanilla transformer.')
    parser.add_argument('--n-layers', type=int, default=4, help='Number of transformer layers.')
    parser.add_argument('--d-ff', type=int, default=1024, help='Hidden dimension of the feed-forward network.')
    parser.add_argument('--dropout', type=float, default=0.1, help='Dropout probability for embeddings, FFN, and attention output.')
    parser.add_argument('--attn-dropout', type=float, default=0.1, help='Dropout probability for attention weights.')
    parser.add_argument('--activation', choices=('gelu', 'relu', 'silu'), default='gelu', help='Activation function in the feed-forward layers.')
    parser.add_argument('--norm-type', choices=('layernorm', 'rmsnorm'), default='layernorm', help='Normalization layer type.')

    # pre-norm / post-norm (default pre-norm=True)
    parser.add_argument('--pre-norm', dest='pre_norm', action='store_true', help='Use pre-norm transformer blocks.')
    parser.add_argument('--post-norm', dest='pre_norm', action='store_false', help='Use post-norm transformer blocks.')
    parser.set_defaults(pre_norm=True)

    parser.add_argument('--max-len', type=int, default=4096,
                        help='Maximum supported sequence length. Used for precomputing some values used by the transformer.')

    # --------------------------------------------------
    # Positional encoding / attention
    # --------------------------------------------------
    parser.add_argument('--positional-encoding', choices=('sinusoidal', 'rope', 'none'), default='none', help='Type of positional encoding.')
    parser.add_argument('--attention-aggregation', choices=('softmax', 'stick_breaking'), default='stick_breaking',
                        help='Attention aggregation mechanism. NOTE: when using stick_breaking, do not use positional encoding.')
    parser.add_argument('--rope-base', type=float, default=10000.0, help='Base for rotary positional embeddings (RoPE).')

    # --------------------------------------------------
    # Vanilla-specific optimization / regularization
    # --------------------------------------------------
    parser.add_argument('--weight-decay', type=float, default=0.0, help='L2 regularization strength (AdamW weight decay).')
    parser.add_argument('--init-std', type=float, default=0.02, help='Standard deviation for transformer parameter initialization.')

    # Vanilla planning (GPU batching)
    parser.add_argument('--plan-max-actions-batch', type=int, default=6500,
                        help=('[Vanilla planning] Maximum number of actions we can predict applicability for in parallel (due to max GPU VRAM). Used to set up batch size dynamically.'
                             'Also used when computing goal action applicability for translating the weights of the vanilla transformer to PDDL.'))

    # Vanilla-only pruning parameter (also logged in results.json) -> only used when planning with the transformer
    parser.add_argument(
        '--plan-max-trace-length',
        type=float,
        default=2.0,
        help=("When planning with the vanilla transformer, prune (do not expand) any trace/plan whose "
              "length is greater than plan_max_trace_length * ground_truth_plan_length for that problem "
              "(ground-truth length taken from <problem>_info.json for the same search and max_nodes).")
    )

    # Vanilla-only duplicate detection option -> only used when planning with the transformer
    parser.add_argument(
        '--plan-duplicate-detection',
        action='store_true',
        default=False,
        help=("If set (vanilla planning only), discard duplicate traces by state: when generating a child trace, "
              "compute its associated PDDL state and discard it immediately if that state has been visited before "
              "(closed list). Duplicate traces are discarded before checking applicability or goal test.")
    )

    # Options for vanilla planning -> we either plan with the transformer (--plan-vanilla-transformer) or the PDDL domain (--plan-vanilla-pddl)
    parser.add_argument('--plan-vanilla-transformer', dest='plan_vanilla_type', action='store_const', const='transformer',
                        help=("When planning with the vanilla model, use the transformer as before "
                              "(predict applicability + goal test via _solve_problem_vanilla_single)."))
    parser.add_argument('--plan-vanilla-pddl', dest='plan_vanilla_type', action='store_const', const='pddl',
                        help=("When planning with the vanilla model, use the translated PDDL domain (learned_domain.pddl) "
                              "and solve with mimir (do NOT use the transformer during planning)."))
    parser.set_defaults(plan_vanilla_type='pddl')

    args = parser.parse_args()
    return args


def validate_and_modify_args(args):
    """
    Makes sure the arguments are correct and modifies them if necessary.
    """
    if args.test_dataset is None and args.test_mode != 'skip':
        raise ValueError("test_dataset is not specified. Please provide a test dataset.")
    if args.train_mode != 'skip' and args.train_dataset is None:
        raise ValueError("train_mode is not 'skip', but train_dataset is not specified. Please provide a training dataset.")
    if args.test_mode != 'skip' and args.test_dataset is None:
        raise ValueError("test_mode is not 'skip', but test_dataset is not specified. Please provide a test dataset.")
    if args.num_predicates <= 0:
        raise ValueError("num_predicates must be a positive integer.")
    if args.train_steps < 0:
        raise ValueError("train_steps must be a positive integer.")
    if args.val_period <= 0 and args.val_period != -1:
        raise ValueError("val_period must be a positive integer or -1.")
    if args.lr <= 0:
        raise ValueError("lr (learning rate) must be a positive float.")
    if args.batch_size <= 0 and args.batch_size != -1:
        raise ValueError("batch_size must be either a positive integer or -1.")
    if args.weight_clip < 0:
        raise ValueError("weight_clip must be a non-negative float.")
    if args.grad_clip < 0:
        raise ValueError("grad_clip must be a positive float if specified.")
    if args.bce_weight < 0 or args.bce_weight > 1:
        raise ValueError("bce_weight must be a float between 0 and 1 (inclusive).")
    if args.focal_coeff < 0:
        raise ValueError("focal_coeff must be a non-negative float.")
    if args.log_every_n_steps < 0:
        raise ValueError("log_every_n_steps must be a non-negative integer.")
    if args.subtraces and not args.only_last_action:
        raise ValueError("subtraces can only be used with only_last_action.")

    # Modify the args to include the full paths to the datasets
    if args.train_dataset is not None:
        if any(c in args.train_dataset for c in {'/', '\\'}):
            raise ValueError("train_dataset must not contain slashes ('/' or '\\'). Just provide the name, without the YAML extension, e.g., 'train_0'.")
        args.train_dataset = args.datasets_dir / (args.train_dataset + DATASET_EXTENSION)
        if not args.train_dataset.is_file():
            raise FileNotFoundError(f"Train dataset file {args.train_dataset} does not exist. Please provide a valid dataset file.")

    if args.test_dataset is not None:
        if any(c in args.test_dataset for c in {'/', '\\'}):
            raise ValueError("test_dataset must not contain slashes ('/' or '\\'). Just provide the name, without the YAML extension, e.g., 'test_0'.")
        args.test_dataset = args.datasets_dir / (args.test_dataset + DATASET_EXTENSION)
        if not args.test_dataset.is_file():
            raise FileNotFoundError(f"Test dataset file {args.test_dataset} does not exist. Please provide a valid dataset file.")

    # Modify the args to include the full paths to the planning problems
    args.planning_problems = [args.planning_problems_dir / (p_name + '.pddl') for p_name in args.planning_problems]
    for problem in args.planning_problems:
        if not problem.is_file():
            raise FileNotFoundError(f"Planning problem file '{problem}' does not exist.")

    # Planning args (shared by both models)
    if args.plan_mode != "skip":
        if args.plan_max_nodes <= 0:
            raise ValueError("plan_max_nodes must be a positive integer.")

        if args.plan_max_trace_length <= 0:
            raise ValueError("plan_max_trace_length must be a positive float.")

        if args.model == 'vanilla' and args.plan_vanilla_type == 'transformer' and 'gbfs_ff' in args.plan_search:
            raise ValueError("gbfs_ff is not supported for planning with the vanilla transformer.")

        for s in args.plan_search:
            if s not in ("bfs", "gbfs_goalcount", "gbfs_ff"):
                raise ValueError(f"Unsupported planning search '{s}'.")

        # Vanilla-only planning constraint
        if args.model == "vanilla":
            if args.plan_max_actions_batch <= 0:
                raise ValueError("plan_max_actions_batch must be a positive integer.")

    # ----------------------------
    # Vanilla transformer args
    # ----------------------------
    if hasattr(args, "model") and args.model == "vanilla":
        # architecture
        if args.d_model <= 0:
            raise ValueError("d_model must be a positive integer.")
        if args.n_heads <= 0:
            raise ValueError("n_heads must be a positive integer.")
        if args.d_model % args.n_heads != 0:
            raise ValueError("d_model must be divisible by n_heads.")
        if args.n_layers <= 0:
            raise ValueError("n_layers must be a positive integer.")
        if args.d_ff <= 0:
            raise ValueError("d_ff must be a positive integer.")

        # dropouts
        if not (0.0 <= args.dropout <= 1.0):
            raise ValueError("dropout must be in [0,1].")
        if not (0.0 <= args.attn_dropout <= 1.0):
            raise ValueError("attn_dropout must be in [0,1].")

        # max len / positional encoding
        if args.max_len <= 0:
            raise ValueError("max_len must be a positive integer.")

        if args.positional_encoding == "rope":
            if args.rope_base <= 0:
                raise ValueError("rope_base must be a positive float.")
        if args.positional_encoding == "sinusoidal" and args.attention_aggregation != "softmax":
            raise ValueError("If positional_encoding='sinusoidal', attention_aggregation must be 'softmax'.")
        if args.positional_encoding == "rope" and args.attention_aggregation != "softmax":
            raise ValueError("If positional_encoding='rope', attention_aggregation must be 'softmax'.")
        if args.positional_encoding == "none" and args.attention_aggregation != "stick_breaking":
            raise ValueError("If positional_encoding='none', attention_aggregation must be 'stick_breaking'.")

        # regularization
        if args.weight_decay < 0:
            raise ValueError("weight_decay must be a non-negative float.")
        if args.init_std <= 0:
            raise ValueError("init_std must be a positive float.")


def get_experiment_id(args):
    """
    Unique id depending ONLY on training args.
    """
    # BACKWARDS COMPATIBILITY: STRIPS id must remain unchanged.
    if (not hasattr(args, "model")) or (args.model == "strips"):
        str_pos = 'pos_' if args.only_positive_traces else ''
        str_last = 'last_' if args.only_last_action else ''
        str_sub = 'sub_' if args.subtraces else ''

        id = (f"{str_pos}{str_last}{str_sub}{args.train_dataset.stem}_p={args.num_predicates}_ist={args.init_start_type}_i={args.weight_init_method}_ip={args.init_p_type}_lr={args.lr:.1e}_b={args.batch_size}_g={args.gamma}_qk={args.qk_reg_coeff:.1e}_"
              f"wc={args.weight_clip}_gc={args.grad_clip}_bce={args.bce_weight}-{args.focal_coeff}_its={args.train_steps}_val={args.val_period}_ckpt={args.ckpt}_s={args.seed}")
        return id

    if args.model == "vanilla":
        str_pos = 'pos_' if args.only_positive_traces else ''
        str_last = 'last_' if args.only_last_action else ''
        str_sub = 'sub_' if args.subtraces else ''

        id = (
            f"vanilla_{str_pos}{str_last}{str_sub}"
            f"{args.train_dataset.stem}_"
            f"dm={args.d_model}_h={args.n_heads}_L={args.n_layers}_ff={args.d_ff}_"
            f"pe={args.positional_encoding}_agg={args.attention_aggregation}_ml={args.max_len}"
        )

        if args.positional_encoding == "rope":
            id += f"_rb={args.rope_base:g}"

        id += (
            f"_do={args.dropout:g}_ado={args.attn_dropout:g}"
            f"_norm={args.norm_type}_pn={int(args.pre_norm)}_act={args.activation}"
            f"_wd={args.weight_decay:.1e}_"
            f"bce={args.bce_weight}-{args.focal_coeff}_"
            f"is={args.init_std:g}_"
            f"lr={args.lr:.1e}_b={args.batch_size}_gc={args.grad_clip}_"
            f"its={args.train_steps}_val={args.val_period}_ckpt={args.ckpt}_s={args.seed}"
        )
        return id

    raise ValueError(f"Unknown model type: {args.model}")


def _suggested_num_workers(use_cuda: bool):
    """
    Suggests a number of workers for DataLoader based on the number of available CPUs.
    """
    cpus = int(os.environ.get("SLURM_CPUS_PER_TASK", os.cpu_count() or 1))
    if use_cuda:
        return max(1, cpus - 1)
    else:
        return min(2, cpus)


def train(args, experiment_folder, model_path, learned_domain_path):
    """
    Trains the model on the dataset.
    """
    if args.train_mode == 'supersede':
        remove_if_exists(experiment_folder)

    if not model_path.exists():
        train_dataset = CommonDataset(args.train_dataset, load_only_positive=args.only_positive_traces, use_subtraces=args.subtraces)
        num_actions = train_dataset.num_actions
        setup_init_mode = train_dataset.setup_init_mode
        setup_goal_mode = train_dataset.setup_goal_mode
        idxs_init_actions = train_dataset.idxs_init_actions
        idxs_goal_actions = train_dataset.idxs_goal_actions
        init_actions = train_dataset.init_actions
        goal_actions = train_dataset.goal_actions

        print("> Loaded training dataset from", args.train_dataset)

        if args.model == "strips":
            model = LitPropositionalTransformer(
                args.num_predicates, num_actions, setup_init_mode, setup_goal_mode,
                init_actions, idxs_init_actions, goal_actions, idxs_goal_actions,
                args.weight_init_method, args.init_start_type, args.init_p_type,
                args.lr, args.gamma, args.qk_reg_coeff, args.weight_clip,
                args.bce_weight, args.focal_coeff, args.ckpt, args.log_every_n_steps,
                verbose=False
            )
            print(f"> Initialized STRIPS model with {model.num_actions} actions and {model.num_predicates} predicates.")

        elif args.model == "vanilla":
            model = LitVanillaTransformer(
                num_actions=num_actions,
                idxs_init_actions=idxs_init_actions,
                idxs_goal_actions=idxs_goal_actions,

                d_model=args.d_model,
                n_heads=args.n_heads,
                n_layers=args.n_layers,
                d_ff=args.d_ff,
                dropout=args.dropout,
                attn_dropout=args.attn_dropout,
                activation=args.activation,
                norm_type=args.norm_type,
                pre_norm=args.pre_norm,
                max_len=args.max_len,
                positional_encoding=args.positional_encoding,
                attention_aggregation=args.attention_aggregation,
                rope_base=args.rope_base,

                lr=args.lr,
                weight_decay=args.weight_decay,
                bce_weight=args.bce_weight,
                focal_coeff=args.focal_coeff,
                ckpt=args.ckpt,
                log_every_n_steps=args.log_every_n_steps,
                verbose=False,
                init_std=args.init_std,
            )
            print(f"> Initialized vanilla model with vocab/actions={num_actions}.")

        else:
            raise ValueError(f"Unknown model type: {args.model}")

        logger = TensorBoardLogger(save_dir=experiment_folder, name="logs", version="") if args.log_every_n_steps > 0 else None

        batch_size = args.batch_size if args.batch_size > 0 else len(train_dataset)
        use_cuda = (args.device == 'cuda')
        num_workers = _suggested_num_workers(use_cuda)
        train_dataloader = DataLoader(
            train_dataset,
            batch_size=batch_size,
            shuffle=True,
            collate_fn=collate_fn,
            pin_memory=use_cuda,
            num_workers=num_workers,
            persistent_workers=(num_workers > 0),
        )

        batch_size_val = args.batch_size if (args.batch_size > 0 and args.batch_size <= 32) else 32
        val_dataloader = DataLoader(
            train_dataset,
            batch_size=batch_size_val,
            shuffle=False,
            collate_fn=collate_fn,
            pin_memory=use_cuda,
            num_workers=num_workers,
            persistent_workers=(num_workers > 0),
        )

        trainer = Trainer(
            accelerator='gpu' if use_cuda else 'cpu',
            devices=1,
            logger=logger,
            enable_checkpointing=False,
            max_steps=args.train_steps,
            gradient_clip_val=args.grad_clip if args.grad_clip > 0 else None,
            gradient_clip_algorithm="norm",
            check_val_every_n_epoch=None,
            val_check_interval=args.val_period if args.val_period != -1 else 1,
            limit_val_batches=1.0,
            num_sanity_val_steps=0
        )

        print("> Starting training.")
        if args.val_period != -1:
            trainer.fit(model, train_dataloader, val_dataloader)
        else:
            trainer.fit(model, train_dataloader)
        print("> Training completed.")

        if args.model == "strips":
            model.load_best_val_W()
        else:
            model.load_best_val_state()

        model_path.parent.mkdir(parents=True, exist_ok=True)
        model.save_weights_to_yaml(model_path)
        print(f"> Model weights saved to {model_path}.")

        if args.save_pddl and args.model == "strips":
            model.save_weights_as_pddl(learned_domain_path, train_dataset.all_actions)

def save_and_print_test_results(pred_output, test_results_path, verbose):
    """
    We save the results to YAML and also print them to the console if verbose is True.
    """
    predictions_yaml = [FlowStyleList(p) for p in pred_output['predictions']]
    traces_yaml = [FlowStyleList(t) for t in pred_output['traces']]
    yaml_dict = {
        'accuracy': pred_output['accuracy'],
        'accuracy_per_action': pred_output.get('accuracy_per_action', None),
        'correct': pred_output['correct'],
        'labels': pred_output['labels'],
        'traces': traces_yaml,
        'predictions': predictions_yaml
    }

    with open(test_results_path, 'w') as file:
        yaml.dump(yaml_dict, file, Dumper=Dumper, default_flow_style=False, sort_keys=False)


def test(args, experiment_folder, model_path, test_results_path, dataset_path):
    """
    Tests the model on the dataset.
    """
    if args.test_mode == 'supersede':
        remove_if_exists(test_results_path)

    if not test_results_path.exists():
        if not model_path.exists():
            raise FileNotFoundError(f"Model file {model_path} does not exist. Please train the model first.")

        if args.model == "strips":
            model = LitPropositionalTransformer.from_yaml(model_path, verbose=False)
            model.quantize_weights()
            print(f"> Loaded STRIPS model from {model_path} with {model.num_actions} actions and {model.num_predicates} predicates.", flush=True)
        elif args.model == "vanilla":
            model = LitVanillaTransformer.from_yaml(model_path)
            print(f"> Loaded vanilla model from {model_path} with {model.num_actions} actions.", flush=True)
        else:
            raise ValueError(f"Unknown model type: {args.model}")

        model.eval()

        test_dataset = CommonDataset(dataset_path)
        assert test_dataset.num_actions == model.num_actions, \
            f"Number of actions in the test dataset ({test_dataset.num_actions}) does not match the number of actions in the model ({model.num_actions})."
        print("> Loaded test dataset from", dataset_path, flush=True)

        logger = TensorBoardLogger(save_dir=experiment_folder, name="logs", version="") if args.log_every_n_steps > 0 else None

        batch_size = args.batch_size if (args.batch_size > 0 and args.batch_size <= 8) else 8
        use_cuda = (args.device == 'cuda')
        num_workers = _suggested_num_workers(use_cuda)
        test_dataloader = DataLoader(
            test_dataset,
            batch_size=batch_size,
            shuffle=False,
            collate_fn=collate_fn,
            pin_memory=use_cuda,
            num_workers=num_workers,
            persistent_workers=(num_workers > 0)
        )

        trainer = Trainer(
            accelerator='gpu' if use_cuda else 'cpu',
            devices=1,
            logger=logger,
            enable_checkpointing=False
        )

        pred_output_samples = trainer.predict(model, test_dataloader)
        print("> Testing completed. Predictions obtained.", flush=True)

        pred_output = model.predict_epoch_end(pred_output_samples, test_results_path.stem)
        pred_output['traces'] = [[test_dataset.idx_to_actions[a] for a in t] for t in pred_output['traces']]
        print("> Finished post-processing test results.", flush=True)

        save_and_print_test_results(pred_output, test_results_path, args.verbose)
        print("> Saved test results to disk.", flush=True)


def to_learned_rep(a):
    """
    Given an action or atom in the hidden rep (name, list obj inds), it returns its representation in the learned domain
    name___obj_inds---
    """
    name, params = a
    return f"{name}___{'_'.join(map(str, params))}---"


def to_hidden_rep(a):
    """
    Given an action or atom in the learned rep "name___obj_inds---", it returns its representation in the hidden domain (name, list obj inds)
    """
    name = a[:a.find('___')]
    params = tuple(int(obj) for obj in a[a.find('___') + 3:a.find('---')].split('_') if obj != '')
    return (name, params)


# ----------------------------
# Ground-truth gating helpers
# ----------------------------

def _load_ground_truth_info(problem_path: Path) -> Dict[str, Any]:
    """
    Loads <stem>_info.json from the SAME directory as the .pddl problem.
    """
    info_path = problem_path.with_name(f"{problem_path.stem}_info.json")
    if not info_path.is_file():
        raise FileNotFoundError(f"Ground-truth info file not found: {info_path}")
    with open(info_path, "r") as f:
        return json.load(f)


def _gt_entry(problem_path: Path, search: str, max_nodes: int) -> Dict[str, Any]:
    """
    Returns the ground-truth entry for (search, max_nodes).
    If missing (i.e., GT did not try that pair), raises and aborts planning as requested.
    """
    info = _load_ground_truth_info(problem_path)
    if search not in info:
        raise KeyError(
            f"Ground-truth info for '{problem_path.name}' does not contain search='{search}'. "
            f"Refusing to continue planning (as requested)."
        )
    sd = info[search]
    key = str(int(max_nodes))
    if key not in sd:
        raise KeyError(
            f"Ground-truth info for '{problem_path.name}' does not contain max_nodes={max_nodes} under search='{search}'. "
            f"Refusing to continue planning (as requested)."
        )
    return sd[key]


def _gt_solved(problem_path: Path, search: str, max_nodes: int) -> bool:
    return _gt_entry(problem_path, search, max_nodes).get("status", None) == "solved"


# ----------------------------
# Translation utilities
# ----------------------------

def translate_problems_vanilla(
    planning_folder: Path,
    hidden_domain_path: Path,
    setup_init_mode: str,
    setup_goal_mode: str,
    planning_problems: List[Path],
    dataset_problems: List[Path],
    action_to_idx: Dict[str, int],
) -> Dict[Path, Tuple[List[int], List[int]]]:
    """
    For each planning problem:
      - Create placeholder '<stem>_translated.pddl' (ALWAYS; overwrites).
      - Build init action sequence (indices)
      - Build goal action sequence (indices)

    Returns dict: problem_path -> (init_idxs, goal_idxs)
    """
    assert setup_goal_mode == "atoms", "Vanilla planning currently assumes setup-goal='atoms'."
    assert setup_init_mode in ("state", "atoms"), "Vanilla planning supports setup-init in {'state','atoms'}."

    init_states_datasets = []
    if setup_init_mode == "state":
        for curr_problem in dataset_problems:
            parser = Parser()
            parser.parse_domain(hidden_domain_path)
            parser.parse_problem(curr_problem)
            init_states_datasets.append(parser.atoms)

    translations: Dict[Path, Tuple[List[int], List[int]]] = {}

    for curr_problem in planning_problems:
        translated_problem_path = planning_folder / f"{curr_problem.stem}_translated.pddl"
        with open(translated_problem_path, "w") as f:
            f.write("; Vanilla-planning placeholder. Real planning is done with the transformer.\n")

        parser = Parser()
        parser.parse_domain(hidden_domain_path)
        parser.parse_problem(curr_problem)

        # ----- init actions -----
        init_action_names: List[str] = []
        if setup_init_mode == "state":
            curr_init_state = parser.atoms
            idx_state = init_states_datasets.index(curr_init_state)
            init_action_names = [f"init-s{idx_state}"]
        else:
            init_action_names.append("init-start")
            atoms_sorted = sorted(list(parser.atoms), key=lambda a: f"init-{to_learned_rep(a)}")
            for atom in atoms_sorted:
                a_name = f"init-{to_learned_rep(atom)}"
                if a_name in action_to_idx:
                    init_action_names.append(a_name)

        # ----- goal actions -----
        goal_action_names: List[str] = []
        goals_pos = [g for g in parser.goals if g[0]]
        goals_pos_sorted = sorted(goals_pos, key=lambda g: f"goal-{to_learned_rep((g[1], g[2]))}")
        for g in goals_pos_sorted:
            a_name = f"goal-{to_learned_rep((g[1], g[2]))}"
            if a_name not in action_to_idx:
                raise KeyError(f"Goal action '{a_name}' not found in dataset actions. Cannot plan.")
            goal_action_names.append(a_name)

        init_idxs = [action_to_idx[n] for n in init_action_names]
        goal_idxs = [action_to_idx[n] for n in goal_action_names]

        translations[curr_problem] = (init_idxs, goal_idxs)

    return translations

def translate_problems_vanilla_pddl(planning_folder: Path, hidden_domain_path: Path, learned_domain_path: Path, planning_problems: List[Path]) -> None:
    """
    Translate each hidden problem into the learned vanilla PDDL predicate space.

    Vanilla learned predicates are 0-arity, encoding object ids in the predicate name:
      (clear 0)  -> (clear___0---)
      (on 0 1)   -> (on___0_1---)

    Therefore:
      - translated init atoms are (pred_name, tuple())
      - translated goals are (True, pred_name, tuple())
    """
    learned_parser = Parser()
    learned_parser.parse_domain(learned_domain_path)
    learned_parser_preds = set(p[0] for p in learned_parser.predicates)

    for curr_problem in planning_problems:
        translated_problem_path = planning_folder / f"{curr_problem.stem}_translated.pddl"

        hidden_parser = Parser()
        hidden_parser.parse_domain(hidden_domain_path)
        hidden_parser.parse_problem(curr_problem)

        # ---- translate init state ----
        # hidden_parser.atoms is a set of (pred_name, obj_inds_tuple)
        translated_init_state = set()
        for (p_name, obj_inds) in hidden_parser.atoms:
            pred0 = to_learned_rep((p_name, obj_inds))  # "name___obj...---"

            # We ensure that the atom is in the learned domain. For instance, in mazefree, connectivity atoms like "connected___37_44---" are not in the learned domain
            # so they should be ignored when translating the init state
            if pred0 in learned_parser_preds:
                translated_init_state.add((pred0, tuple()))  # 0-arity in learned domain

        # ---- translate goals ----
        # hidden_parser.goals contains tuples like (is_pos, pred_name, obj_inds_tuple)
        translated_goals = set()
        for g in hidden_parser.goals:
            assert len(g) == 3, f"Unexpected goal literal format: {g}"
            is_pos, g_name, g_obj = g
            assert is_pos, "Vanilla PDDL translation currently assumes only positive goals."
            pred0 = to_learned_rep((g_name, g_obj))

            if pred0 in learned_parser_preds: # This safeguard is probably not needed, but just in case
                translated_goals.add((True, pred0, tuple()))  # MUST be len==3

        # Build learned problem
        learned_parser.object_names = []
        learned_parser.object_types = []
        learned_parser.set_current_state(translated_init_state)
        learned_parser.goals = translated_goals

        with open(translated_problem_path, "w") as f:
            f.write(learned_parser.dump_pddl_problem(translated_problem_path.stem))

    print("\n> Vanilla-PDDL translation finished", flush=True)

def translate_problems(
    planning_folder: Path,
    hidden_domain_path: Path,
    learned_domain_path: Path,
    setup_init_mode: str,
    setup_goal_mode: str,
    planning_problems: List[Path],
    dataset_problems: List[Path],
):
    """
    For each problem in planning_problems, we create (overwrite) a translated problem
    <stem>_translated.pddl in planning_folder.
    """
    assert setup_goal_mode == 'atoms', "Currently, only setup-goal mode 'atoms' is supported for planning."
    assert setup_init_mode in ('state', 'atoms'), "Currently, only setup-init modes 'state' and 'atoms' are supported for planning."

    if setup_init_mode == 'state':
        init_states_datasets = []
        for curr_problem in dataset_problems:
            parser = Parser()
            parser.parse_domain(hidden_domain_path)
            parser.parse_problem(curr_problem)
            init_states_datasets.append(parser.atoms)

    learned_parser = Parser()
    learned_parser.parse_domain(learned_domain_path)
    learned_parser_actions = {action[0]: (action[1], action[2], action[3]) for action in learned_parser.actions}
    learned_pred_names = [p[0] for p in learned_parser.predicates]

    for curr_problem in planning_problems:
        translated_problem_path = planning_folder / f"{curr_problem.stem}_translated.pddl"

        hidden_parser = Parser()
        hidden_parser.parse_domain(hidden_domain_path)
        hidden_parser.parse_problem(curr_problem)

        # Translate init state
        curr_problem_init_state = hidden_parser.atoms

        if setup_init_mode == 'state':
            init_action_name = f"init-s{init_states_datasets.index(curr_problem_init_state)}"
            init_action_effects = learned_parser_actions[init_action_name][-1]

            translated_init_state = {(p_name, tuple()) for p_name in learned_pred_names if (False, p_name, tuple()) not in init_action_effects}

        else:  # setup_init_mode == 'atoms'
            init_start_effects = learned_parser_actions['init-start'][-1]
            translated_init_state = {(p_name, tuple()) for p_name in learned_pred_names if (False, p_name, tuple()) not in init_start_effects}

            for atom in curr_problem_init_state:
                init_action = f'init-{to_learned_rep(atom)}'
                if init_action not in learned_parser_actions:
                    continue
                init_atom_effects = learned_parser_actions[init_action][-1]
                assert all(eff[0] for eff in init_atom_effects), f"The action init-{to_learned_rep(atom)} contains negative effects!"
                new_atoms = {(eff[1], eff[2]) for eff in init_atom_effects}
                translated_init_state.update(new_atoms)

        # Translate goal state
        curr_problem_goals = hidden_parser.goals
        assert all(g[0] for g in curr_problem_goals), "The problem contains negative goals!! (We only allow positive goals)"
        translated_goals = set()

        for goal in curr_problem_goals:
            goal_atom_preconds = learned_parser_actions[f'goal-{to_learned_rep((goal[1], goal[2]))}'][1]
            assert len(goal_atom_preconds) == 1 and goal_atom_preconds[0][0], f"The goal-<atom> actions must have a single positive precondition -- {goal_atom_preconds}"
            translated_goals.add(goal_atom_preconds[0])

        learned_parser.object_names = []
        learned_parser.object_types = []
        learned_parser.set_current_state(translated_init_state)
        learned_parser.goals = translated_goals

        with open(translated_problem_path, 'w') as f:
            f.write(learned_parser.dump_pddl_problem(translated_problem_path.stem))

    print("\n> Translation finished", flush=True)


def _remove_setup_actions_from_domain(domain_path, new_domain_path):
    """
    Auxiliary function that removes the actions whose name starts with "init-" or "goal-".
    """
    with open(domain_path, 'r') as f:
        pddl_domain = f.read()

    header_re = re.compile(r'\(\s*:action\s+([^\s()]+)', re.IGNORECASE)

    n = len(pddl_domain)
    i = 0
    out = []

    while i < n:
        m = header_re.search(pddl_domain, i)
        if not m:
            out.append(pddl_domain[i:])
            break

        start = m.start()
        name = m.group(1)
        out.append(pddl_domain[i:start])

        depth = 0
        j = start
        while j < n:
            ch = pddl_domain[j]
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
                if depth == 0:
                    j += 1
                    break
            j += 1

        if depth != 0:
            out.append(pddl_domain[start:])
            break

        block = pddl_domain[start:j]
        if name.startswith("init-") or name.startswith("goal-"):
            pass
        else:
            out.append(block)

        i = j

    remove_if_exists(new_domain_path)
    with open(new_domain_path, 'w') as f:
        f.write("".join(out))


# ----------------------------
# Vanilla planning helpers (GPU inference)
# ----------------------------

def _batchify_action_traces(traces: List[List[int]], device: torch.device, pad_token: int = 0) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    B = len(traces)
    lengths = torch.tensor([len(t) for t in traces], device=device, dtype=torch.long)
    Lmax = int(lengths.max().item()) if B > 0 else 0

    T = torch.full((B, Lmax), fill_value=pad_token, device=device, dtype=torch.long)
    padding_mask = torch.zeros((B, Lmax), device=device, dtype=torch.bool)

    for i, t in enumerate(traces):
        L = len(t)
        if L == 0:
            continue
        T[i, :L] = torch.tensor(t, device=device, dtype=torch.long)
        padding_mask[i, :L] = True

    return T, padding_mask, lengths


def _iter_dynamic_batches_by_padded_budget(traces: List[List[int]], max_actions_batch: int) -> List[List[List[int]]]:
    if max_actions_batch <= 0:
        raise ValueError("max_actions_batch must be positive.")

    batches: List[List[List[int]]] = []
    cur: List[List[int]] = []
    cur_B = 0
    cur_Lmax = 0

    for t in traces:
        L = len(t)

        if cur_B == 0:
            if 1 * L > max_actions_batch:
                batches.append([t])
                continue
            cur = [t]
            cur_B = 1
            cur_Lmax = L
            continue

        new_B = cur_B + 1
        new_Lmax = max(cur_Lmax, L)
        if new_B * new_Lmax <= max_actions_batch:
            cur.append(t)
            cur_B = new_B
            cur_Lmax = new_Lmax
        else:
            batches.append(cur)
            if 1 * L > max_actions_batch:
                batches.append([t])
                cur = []
                cur_B = 0
                cur_Lmax = 0
            else:
                cur = [t]
                cur_B = 1
                cur_Lmax = L

    if cur:
        batches.append(cur)

    return batches


@torch.no_grad()
def _predict_last_token_prob(model: "LitVanillaTransformer", traces: List[List[int]], device: torch.device, max_actions_batch: int) -> torch.Tensor:
    if not traces:
        return torch.empty((0,), dtype=torch.float32)

    vanilla = model.model
    outs: List[torch.Tensor] = []

    for bt in _iter_dynamic_batches_by_padded_budget(traces, max_actions_batch=max_actions_batch):
        T, padding_mask, lengths = _batchify_action_traces(bt, device=device, pad_token=0)
        probs = vanilla(T=T, padding_mask=padding_mask, Y=None)
        last_pos = (lengths - 1).clamp_min(0).unsqueeze(1)
        p_last = probs.gather(1, last_pos).squeeze(1)
        outs.append(p_last.detach().cpu())

    return torch.cat(outs, dim=0)


@torch.no_grad()
def _goal_applicable_count(model, traces_with_goal, goal_len, device, max_actions_batch):
    if goal_len == 0:
        return torch.zeros(len(traces_with_goal), dtype=torch.long)

    vanilla = model.model
    counts = []

    for batch in _iter_dynamic_batches_by_padded_budget(traces_with_goal, max_actions_batch):
        T, padding_mask, lengths = _batchify_action_traces(batch, device)
        probs = vanilla(T=T, padding_mask=padding_mask, Y=None)

        start = (lengths - goal_len).unsqueeze(1)
        idx = start + torch.arange(goal_len, device=device).unsqueeze(0)

        p_goal = probs.gather(1, idx)
        applicable = (p_goal < 0.5)
        counts.append(applicable.sum(dim=1).cpu())

    return torch.cat(counts, dim=0)


# ----------------------------
# Plan validation + formatting (hidden domain)
# ----------------------------

def _format_plan_with_object_names(hidden_parser: Parser, plan_hidden: List[Tuple[str, Tuple[int, ...]]]) -> List[str]:
    """
    Format a hidden-rep plan [(name, (i,j,...)), ...] as strings: "(name obj1 obj2 ...)".
    """
    obj_names = getattr(hidden_parser, "object_names", None) or []
    out: List[str] = []
    for name, params in plan_hidden:
        if params:
            if obj_names and max(params) < len(obj_names):
                args = " ".join(obj_names[i] for i in params)
            else:
                args = " ".join(str(i) for i in params)
            out.append(f"({name} {args})")
        else:
            out.append(f"({name})")
    return out


def _validate_plan_hidden(hidden_domain_path: Path, hidden_problem_path: Path, plan_hidden: List[Tuple[str, Tuple[int, ...]]]) -> str:
    """
    Returns status in:
      - correct
      - bad_goal
      - inapplicable_plan
    """
    hidden_parser = Parser()
    hidden_parser.parse_domain(hidden_domain_path)
    hidden_parser.parse_problem(hidden_problem_path)

    goal_state = {(g[1], g[2]) for g in hidden_parser.goals if g[0]}

    for (a_name, a_params) in plan_hidden:
        if hidden_parser.is_action_applicable(a_name, a_params):
            hidden_parser.set_current_state(hidden_parser.get_next_state(a_name, a_params, check_action_applicability=False))
        else:
            return "inapplicable_plan"

    if not goal_state.issubset(hidden_parser.atoms):
        return "bad_goal"

    return "correct"


# ----------------------------
# STRIPS planning (mimir) per problem
# ----------------------------

def _solve_translated_problem_with_mimir(
    translated_domain_path: Path,
    translated_problem_path: Path,
    search: str,
    max_nodes: int,
) -> Tuple[str, Optional[List[str]], float, int]:
    """
    Solve translated PDDL with mimir (BFS or GBFS+GoalCount).
    Returns: (status, plan_action_names_learned_rep, wall_time_sec, generated_states)

    NOTE:
      - generated_states is counted via on_generate_state callback.
      - If generated_states > max_nodes (mimir bug), caller should override to out_of_states and discard plan.
    """
    domain = mm.Domain(translated_domain_path)
    problem = mm.Problem(domain, translated_problem_path)

    generated_states = 0
    def on_generate_state(*_args) -> None:
        nonlocal generated_states
        generated_states += 1

    start = time.perf_counter()

    if search == "bfs":
        result = brfs(
            problem,
            problem.get_initial_state(),
            max_time_seconds=-1,
            max_num_states=max_nodes,
            on_generate_state=on_generate_state,
        )
    elif search == "gbfs_goalcount":
        heuristic = GoalCountHeuristic(problem)
        result = gbfs_eager(
            problem,
            problem.get_initial_state(),
            heuristic,
            max_time_seconds=-1,
            max_num_states=max_nodes,
            on_generate_state=on_generate_state,
        )
    elif search == "gbfs_ff":
        heuristic = FFHeuristic(problem)
        result = gbfs_eager(
            problem,
            problem.get_initial_state(),
            heuristic,
            max_time_seconds=-1,
            max_num_states=max_nodes,
            on_generate_state=on_generate_state,
        )
    else:
        raise ValueError(f"Unsupported STRIPS planning search: {search}")

    wall = time.perf_counter() - start
    status = getattr(result, "status", None)

    plan_learned: Optional[List[str]] = None
    if status == "solved":
        sol = getattr(result, "solution", None)
        if sol is None:
            plan_learned = []
        else:
            plan_learned = [a.get_action().get_name() for a in sol]

    return status, plan_learned, float(wall), int(generated_states)


# ----------------------------
# Vanilla planning (transformer) per problem
# ----------------------------

def _solve_problem_vanilla_single(
    model: LitVanillaTransformer,
    init_idxs: List[int],
    goal_idxs: List[int],
    domain_action_idxs: List[int],
    domain_action_hidden: List[Tuple[str, Tuple[int, ...]]],
    max_nodes: int,
    max_actions_batch: int,
    device: torch.device,
    max_len: int,
    search: str,
    ground_truth_plan_len: int,
    plan_max_trace_length_factor: float,
    hidden_domain_path: Path,
    hidden_problem_path: Path,
    plan_duplicate_detection: bool,
) -> Tuple[str, Optional[List[int]], float, int, Dict[str, Any]]:
    """
    Returns:
      status in {solved, out_of_states, unsolvable}
      solved_plan (list of action idxs) or None
      planning_time_sec
      num_generated_states (evaluated): number of child-action evaluations performed
      metrics dict with:
        - applicability_fp / applicability_fn (normalized)
        - goal_fp / goal_fn (normalized)
        - num_invalid_traces (count)
        - denominators + raw counts
    """
    model.to(device)
    model.eval()

    assert len(domain_action_idxs) == len(domain_action_hidden), "domain_action_idxs and domain_action_hidden must be aligned."

    init_len = len(init_idxs)
    goal_len = len(goal_idxs)

    # Hard cap due to transformer context length
    max_plan_len_token = max_len - init_len - goal_len
    if max_plan_len_token < 0:
        empty_metrics = {
            "applicability_fp": 0.0,
            "applicability_fn": 0.0,
            "goal_fp": 0.0,
            "goal_fn": 0.0,
            "num_invalid_traces": 0,
            "denom_applicability": 0,
            "denom_goal": 0,
            "raw_fp_applicability": 0,
            "raw_fn_applicability": 0,
            "raw_fp_goal": 0,
            "raw_fn_goal": 0,
            "ground_truth_plan_len": int(max(0, int(ground_truth_plan_len))),
        }
        return "unsolvable", None, 0.0, 0, empty_metrics

    # Additional cap based on GT plan length
    gt_len = int(max(0, int(ground_truth_plan_len)))
    max_plan_len_gt = int(math.floor(float(plan_max_trace_length_factor) * float(gt_len)))
    max_plan_len_effective = min(max_plan_len_token, max_plan_len_gt)

    # Parser/state tracking
    gt_parser = Parser()
    gt_parser.parse_domain(hidden_domain_path)
    gt_parser.parse_problem(hidden_problem_path)
    init_state = deepcopy(gt_parser.atoms)
    gt_goal_state = {(g[1], g[2]) for g in gt_parser.goals if g[0]}

    # Duplicate detection: states are computed by forced transitions (check_action_applicability=False),
    # but ONLY for children predicted applicable by the transformer.
    closed_states: Optional[set] = set() if plan_duplicate_detection else None
    if closed_states is not None:
        closed_states.add(frozenset(init_state))

    # Metrics (raw counts)
    fp_app = 0
    fn_app = 0
    fp_goal = 0
    fn_goal = 0
    denom_app = 0
    denom_goal = 0
    num_invalid_traces = 0

    evaluated = 0
    solved_plan: Optional[List[int]] = None

    start = time.perf_counter()

    # Frontier nodes:
    #   plan: List[int] (domain actions only; excludes init/goal tokens)
    #   invalid: bool (True if this trace is invalid due to a prior FP applicability wrt GT)
    #   state: set of atoms for THIS trace, computed by forced transitions
    if search == "bfs":
        frontier = deque()
        frontier.append(([], False, init_state))
    else:
        frontier = []
        root_goal_count = _goal_applicable_count(
            model, [init_idxs + goal_idxs], goal_len, device, max_actions_batch
        )[0].item()
        heapq.heappush(frontier, (-int(root_goal_count), 0, [], False, init_state))
        tie = 1

    # Trivial goal handling
    if goal_len == 0 or gt_goal_state.issubset(init_state):
        wall = time.perf_counter() - start
        metrics = {
            "applicability_fp": 0.0,
            "applicability_fn": 0.0,
            "goal_fp": 0.0,
            "goal_fn": 0.0,
            "num_invalid_traces": 0,
            "denom_applicability": 0,
            "denom_goal": 0,
            "raw_fp_applicability": 0,
            "raw_fn_applicability": 0,
            "raw_fp_goal": 0,
            "raw_fn_goal": 0,
            "ground_truth_plan_len": int(gt_len),
        }
        return "solved", [], float(wall), evaluated, metrics

    # Search loop
    while frontier and evaluated <= max_nodes:
        if search == "bfs":
            parent_plan, parent_invalid, parent_state = frontier.popleft()
        else:
            _, _, parent_plan, parent_invalid, parent_state = heapq.heappop(frontier)

        # Prune too-long traces (do not expand)
        if len(parent_plan) >= max_plan_len_effective:
            continue

        # ------------------------------------------------------------
        # 1) Transformer applicability prediction for ALL children
        # ------------------------------------------------------------
        child_plans = [parent_plan + [a_idx] for a_idx in domain_action_idxs]
        child_traces = [init_idxs + pl for pl in child_plans]

        # NO -> if we do this, we are also counting as generated nodes those corresponding to inapplicable actions
        # Generated nodes should be those corresponding ONLY to applicable actions (according to the transformer),
        # regardless of whether they are unique or not (i.e., in closed_states)
        # evaluated += len(domain_action_idxs)
        # if evaluated > max_nodes:
        #     break

        p_last = _predict_last_token_prob(
            model=model,
            traces=child_traces,
            device=device,
            max_actions_batch=max_actions_batch,
        ).numpy()
        pred_applicable = [prob < 0.5 for prob in p_last]  # ok_pred

        # ------------------------------------------------------------
        # 2) Build children predicted applicable (ok_pred == True),
        #    compute their forced next_state, then do duplicate filtering.
        #    IMPORTANT: closed_states is updated based ONLY on ok_pred,
        #    regardless of GT applicability.
        # ------------------------------------------------------------
        kept_children: List[Tuple[List[int], Tuple[str, Tuple[int, ...]], set]] = []
        if any(pred_applicable):
            for ok_pred, pl, (a_name, a_params) in zip(pred_applicable, child_plans, domain_action_hidden):
                if not ok_pred:
                    continue

                evaluated += 1 # We increase the number of generated nodes each time an applicable action is applied

                gt_parser.set_current_state(parent_state)
                next_state = gt_parser.get_next_state(a_name, a_params, check_action_applicability=False)

                if closed_states is not None:
                    key = frozenset(next_state)
                    if key in closed_states:
                        continue
                    closed_states.add(key)

                kept_children.append((pl, (a_name, a_params), next_state))

        # ------------------------------------------------------------
        # 3) Metrics + mark invalid children (GT-based), but keep states/children
        #    defined by transformer applicability + forced transitions.
        # ------------------------------------------------------------
        applicable_nodes: List[Tuple[List[int], bool, set]] = []

        if parent_invalid:
            # All descendants remain invalid; we do not update GT-based app/goal metrics.
            for pl, _a, st in kept_children:
                applicable_nodes.append((pl, True, st))
            num_invalid_traces += len(applicable_nodes)

        else:
            # Valid parent: compute GT applicability for FP/FN metrics.
            gt_parser.set_current_state(parent_state)
            denom_app += len(domain_action_idxs)

            # GT applicability for all actions (aligned)
            gt_app = [bool(gt_parser.is_action_applicable(a_name, a_params)) for (a_name, a_params) in domain_action_hidden]

            # Map kept predicted-applicable children by action (name,params) to retrieve their states
            kept_by_action = {a: (pl, st) for (pl, a, st) in kept_children}

            for ok_pred, ok_gt, pl, (a_name, a_params) in zip(pred_applicable, gt_app, child_plans, domain_action_hidden):
                if ok_pred:
                    # only those survived duplicates are enqueued/expanded
                    key_a = (a_name, a_params)
                    if key_a not in kept_by_action:
                        # predicted applicable but pruned as duplicate
                        # (still counts in denom_app, but not expanded)
                        if not ok_gt:
                            fp_app += 1
                        # if ok_gt and pruned, we do not count FN/TP here
                        continue

                    kept_pl, kept_state = kept_by_action[key_a]

                    if not ok_gt:
                        fp_app += 1
                        applicable_nodes.append((kept_pl, True, kept_state))
                        num_invalid_traces += 1
                    else:
                        applicable_nodes.append((kept_pl, False, kept_state))
                else:
                    if ok_gt:
                        fn_app += 1

        if not applicable_nodes:
            continue

        # ------------------------------------------------------------
        # 4) Goal checking for nodes that survived duplicate filtering.
        #    GT goal metrics only for valid nodes.
        # ------------------------------------------------------------
        traces_with_goal = [init_idxs + pl + goal_idxs for (pl, _inv, _st) in applicable_nodes]
        goal_counts = _goal_applicable_count(
            model=model,
            traces_with_goal=traces_with_goal,
            goal_len=goal_len,
            device=device,
            max_actions_batch=max_actions_batch,
        )

        found_solution = False
        for (pl, inv, st), c in zip(applicable_nodes, goal_counts):
            pred_goal_sat = (int(c.item()) == goal_len)

            if not inv:
                denom_goal += 1
                gt_goal_sat = gt_goal_state.issubset(st)
                if pred_goal_sat and (not gt_goal_sat):
                    fp_goal += 1
                elif (not pred_goal_sat) and gt_goal_sat:
                    fn_goal += 1

            if pred_goal_sat:
                solved_plan = pl
                found_solution = True
                break

        if found_solution:
            break

        # ------------------------------------------------------------
        # 5) Enqueue
        # ------------------------------------------------------------
        if search == "bfs":
            for pl, inv, st in applicable_nodes:
                frontier.append((pl, inv, st))
        else:
            for (pl, inv, st), c in zip(applicable_nodes, goal_counts):
                heapq.heappush(frontier, (-int(c.item()), tie, pl, inv, st))
                tie += 1

    wall = time.perf_counter() - start

    # Normalize metrics
    app_fp_norm = (fp_app / denom_app) if denom_app > 0 else 0.0
    app_fn_norm = (fn_app / denom_app) if denom_app > 0 else 0.0
    goal_fp_norm = (fp_goal / denom_goal) if denom_goal > 0 else 0.0
    goal_fn_norm = (fn_goal / denom_goal) if denom_goal > 0 else 0.0

    metrics = {
        "applicability_fp": float(app_fp_norm),
        "applicability_fn": float(app_fn_norm),
        "goal_fp": float(goal_fp_norm),
        "goal_fn": float(goal_fn_norm),
        "num_invalid_traces": int(num_invalid_traces),
        "denom_applicability": int(denom_app),
        "denom_goal": int(denom_goal),
        "raw_fp_applicability": int(fp_app),
        "raw_fn_applicability": int(fn_app),
        "raw_fp_goal": int(fp_goal),
        "raw_fn_goal": int(fn_goal),
        "ground_truth_plan_len": int(gt_len),
    }

    # We ensure we are withing the planning budget limit
    if evaluated > max_nodes:
        return "out_of_states", None, float(wall), evaluated, metrics

    if solved_plan is not None:
        return "solved", solved_plan, float(wall), evaluated, metrics

    return "unsolvable", None, float(wall), evaluated, metrics


# ----------------------------
# Planning aggregation + logging
# ----------------------------

def _compute_agg_metrics(problem_info: Dict[str, Dict[str, Any]], num_tried: int) -> Dict[str, Any]:
    """
    Percentages are computed over num_tried (i.e., ignoring too_complex).
    Mean/min/max plan length only consider status=correct.
    """
    if num_tried <= 0:
        denom = 1  # avoid div-by-zero in perc fields; still log zeros
    else:
        denom = num_tried

    counts = {
        "correct": 0,
        "inapplicable_plan": 0,
        "bad_goal": 0,
        "out_of_states": 0,
        "unsolvable": 0,
        "too_complex": 0,
    }

    correct_lens: List[int] = []

    for _, info in problem_info.items():
        st = info.get("status", None)
        if st in counts:
            counts[st] += 1

        if st == "correct":
            pl = info.get("plan_length", None)
            if isinstance(pl, int):
                correct_lens.append(pl)

    perc = {
        "perc_correct": counts["correct"] / denom,
        "perc_inapplicable_plan": counts["inapplicable_plan"] / denom,
        "perc_bad_goal": counts["bad_goal"] / denom,
        "perc_out_of_states": counts["out_of_states"] / denom,
        "perc_unsolvable": counts["unsolvable"] / denom,
    }

    if correct_lens:
        mean_len = sum(correct_lens) / len(correct_lens)
        min_len = min(correct_lens)
        max_len = max(correct_lens)
    else:
        mean_len = 0.0
        min_len = 0
        max_len = 0

    return {
        **perc,
        "mean_plan_length": float(mean_len),
        "min_plan_length": int(min_len),
        "max_plan_length": int(max_len),
        "num_correct_plans": int(len(correct_lens)),
    }


def _save_results_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, sort_keys=False)
    tmp.replace(path)


def _log_planning_metrics_to_tensorboard(experiment_folder: Path, prefix: str, metrics: Dict[str, Any]) -> None:
    logger = TensorBoardLogger(save_dir=experiment_folder, name="logs", version="")
    scalar_keys = [
        "num_problems_tried",
        "mean_plan_length",
        "min_plan_length",
        "max_plan_length",
        "perc_correct",
        "perc_inapplicable_plan",
        "perc_bad_goal",
        "perc_out_of_states",
        "perc_unsolvable",
    ]
    for k in scalar_keys:
        v = metrics.get(k, 0)
        if v is None:
            v = 0
        logger.experiment.add_scalar(f"{prefix}_{k}", float(v), 0)
    logger.experiment.flush()
    logger.experiment.close()


# ----------------------------
# Planning phase
# ----------------------------
def plan(args, learned_domain_path, experiment_folder, dataset_info_path, suffix_planning_folder=''):
    """
    NEW:
        suffix_planning_folder: used for adding some additional string (suffix) to the name of the planning folder
                                At the moment, we use it to add "_test" to the planning folders corresponding to the
                                learned_domain_test.pddl files, i.e., the domain learned on the test dataset instead of
                                the training dataset (this is used for the KR results of table 1)

    Planning phase:

      - For each (search, max_nodes), create folder:
          * STRIPS:  planning_<search>_<max_nodes>
          * Vanilla (transformer): planning_<search>_<max_nodes>
          * Vanilla (transformer + duplicate detection): planning_no-duplicates_<search>_<max_nodes>
          * Vanilla (PDDL): planning_pddl_<search>_<max_nodes>

      - If --plan-mode missing and results.json exists in that folder -> skip the whole config
      - If --plan-mode supersede -> remove that folder entirely and replan

    NOTE:
      - --plan-max-trace-length and --plan-duplicate-detection only apply to vanilla-transformer planning.
      - In vanilla-PDDL planning, we translate problems to the learned propositional domain predicates
        (e.g., (clear 0) -> (clear___0---)) and solve with mimir.
    """
    assert dataset_info_path.is_file(), f"Dataset info file '{dataset_info_path}' does not exist."

    with open(dataset_info_path, "r") as file:
        dataset_info = json.load(file)

    hidden_domain_path = Path(f"{dataset_info['domains_dir']}/{dataset_info['domain']}.pddl")
    assert hidden_domain_path.is_file(), f"Hidden domain file '{hidden_domain_path}' does not exist."

    dataset_problems = [Path(f"{dataset_info['problems_dir']}/{p_name}.pddl") for p_name in dataset_info["problems"]]
    assert all(p.is_file() for p in dataset_problems), "Some problem files listed in the dataset info do not exist."

    setup_init_mode = dataset_info["setup-init"]
    setup_goal_mode = dataset_info["setup-goal"]

    searches = list(args.plan_search)

    # ----------------------------
    # Vanilla backend selection
    # ----------------------------
    if args.model == "vanilla":
        if args.plan_vanilla_type == 'pddl':
            if not learned_domain_path.is_file():
                raise FileNotFoundError(
                    f"Vanilla PDDL planning requested, but learned domain file does not exist: {learned_domain_path}. "
                    f"Enable --save-pddl and train first."
                )

    # ----------------------------
    # For vanilla-transformer, load model + dataset mapping once
    # ----------------------------
    vanilla_model: Optional[LitVanillaTransformer] = None
    train_dataset: Optional[CommonDataset] = None
    domain_action_idxs: Optional[List[int]] = None
    domain_action_hidden: Optional[List[Tuple[str, Tuple[int, ...]]]] = None
    device: Optional[torch.device] = None

    if args.model == "vanilla" and args.plan_vanilla_type == 'transformer':
        model_path = experiment_folder / MODEL_NAME
        if not model_path.is_file():
            raise FileNotFoundError(f"Model file {model_path} does not exist. Train the model first.")

        train_dataset = CommonDataset(args.train_dataset, load_only_positive=args.only_positive_traces, use_subtraces=args.subtraces)
        num_actions = train_dataset.num_actions
        idxs_init_actions = train_dataset.idxs_init_actions
        idxs_goal_actions = train_dataset.idxs_goal_actions
        banned = set(idxs_init_actions) | set(idxs_goal_actions)
        domain_action_idxs = [i for i in range(num_actions) if i not in banned]

        # Hidden reps aligned with domain_action_idxs
        domain_action_hidden = [to_hidden_rep(train_dataset.idx_to_actions[i]) for i in domain_action_idxs]

        vanilla_model = LitVanillaTransformer.from_yaml(model_path)

        use_cuda = (args.device == "cuda")
        if use_cuda and not torch.cuda.is_available():
            raise RuntimeError("Requested CUDA for vanilla planning but CUDA is not available.")
        device = torch.device("cuda" if use_cuda else "cpu")

    # STRIPS requires learned domain
    if args.model == "strips":
        assert learned_domain_path.is_file(), f"Learned domain file '{learned_domain_path}' does not exist."

    # ----------------------------
    # Main loop over planning configs
    # ----------------------------
    for search in searches:
        # Folder naming
        if args.model == "vanilla" and args.plan_vanilla_type == 'pddl':
            planning_folder = experiment_folder / f"planning_pddl_{search}_{int(args.plan_max_nodes)}{suffix_planning_folder}"
        elif args.model == "vanilla" and args.plan_vanilla_type == 'transformer' and getattr(args, "plan_duplicate_detection", False):
            planning_folder = experiment_folder / f"planning_no-duplicates_{search}_{int(args.plan_max_nodes)}{suffix_planning_folder}"
        else:
            planning_folder = experiment_folder / f"planning_{search}_{int(args.plan_max_nodes)}{suffix_planning_folder}"

        results_path = planning_folder / PLANNING_RESULTS_FILE_NAME

        if args.plan_mode == "missing" and results_path.is_file():
            print(f"\n> [Planning] Skipping {planning_folder.name} because {PLANNING_RESULTS_FILE_NAME} exists.", flush=True)
            continue

        if args.plan_mode == "supersede":
            remove_if_exists(planning_folder)

        planning_folder.mkdir(parents=True, exist_ok=True)

        # --- Ground-truth gating check (MUST succeed for ALL problems or abort) ---
        gt_solved_map: Dict[Path, bool] = {}
        gt_plan_len_map: Dict[Path, int] = {}
        for p in args.planning_problems:
            entry = _gt_entry(p, search, args.plan_max_nodes)
            solved = (entry.get("status", None) == "solved")
            gt_solved_map[p] = solved
            if solved:
                plan = entry.get("plan", None)
                gt_plan_len_map[p] = len(plan) if isinstance(plan, list) else 0

        num_tried = sum(1 for v in gt_solved_map.values() if v)

        # --- Translation (for ALL problems) ---
        if args.model == "strips":
            learned_domain_no_setup = planning_folder / f"{learned_domain_path.stem}_no_setup.pddl"
            _remove_setup_actions_from_domain(learned_domain_path, learned_domain_no_setup)

            translate_problems(
                planning_folder=planning_folder,
                hidden_domain_path=hidden_domain_path,
                learned_domain_path=learned_domain_path,
                setup_init_mode=setup_init_mode,
                setup_goal_mode=setup_goal_mode,
                planning_problems=args.planning_problems,
                dataset_problems=dataset_problems,
            )
            translations = None

        else:
            assert args.model == "vanilla"
            if args.plan_vanilla_type == 'pddl':
                # Real PDDL problem translation to match learned vanilla predicates
                translate_problems_vanilla_pddl(
                    planning_folder=planning_folder,
                    hidden_domain_path=hidden_domain_path,
                    learned_domain_path=learned_domain_path,
                    planning_problems=args.planning_problems,
                )
                translations = None
            else:
                # Transformer planning needs init/goal action sequences and creates placeholder translated problems
                assert train_dataset is not None
                translations = translate_problems_vanilla(
                    planning_folder=planning_folder,
                    hidden_domain_path=hidden_domain_path,
                    setup_init_mode=setup_init_mode,
                    setup_goal_mode=setup_goal_mode,
                    planning_problems=args.planning_problems,
                    dataset_problems=dataset_problems,
                    action_to_idx=train_dataset.actions_to_idx,
                )

        # --- Planning + validation per problem (sequential) ---
        problem_info: Dict[str, Dict[str, Any]] = {}

        for hidden_problem_path in args.planning_problems:
            stem = hidden_problem_path.stem
            translated_problem_path = planning_folder / f"{stem}_translated.pddl"

            if not translated_problem_path.is_file():
                raise FileNotFoundError(f"Translated problem missing: {translated_problem_path}")

            if not gt_solved_map[hidden_problem_path]:
                # For vanilla-PDDL, fields related to transformer metrics should remain None.
                # For vanilla-transformer, they'll remain None too (because we don't compute those for too_complex).
                problem_info[stem] = {
                    "status": "too_complex",
                    "planning_time_sec": None,
                    "num_generated_states": None,
                    "plan_length": None,
                    "plan": None,
                    "applicability_fp": None,
                    "applicability_fn": None,
                    "goal_fp": None,
                    "goal_fn": None,
                    "num_invalid_traces": None,
                    "denom_applicability": None,
                    "denom_goal": None,
                    "ground_truth_plan_len": None,
                }
                continue

            # ----------------------------
            # STRIPS planning (mimir)
            # ----------------------------
            if args.model == "strips":
                learned_domain_no_setup = planning_folder / f"{learned_domain_path.stem}_no_setup.pddl"

                status, plan_learned, wall_time, num_gen = _solve_translated_problem_with_mimir(
                    translated_domain_path=learned_domain_no_setup,
                    translated_problem_path=translated_problem_path,
                    search=search,
                    max_nodes=args.plan_max_nodes,
                )

                if num_gen > args.plan_max_nodes:
                    status = "out_of_states"
                    plan_learned = None

                if status == "solved":
                    plan_hidden = [to_hidden_rep(a_name) for a_name in (plan_learned or [])]
                    val_status = _validate_plan_hidden(hidden_domain_path, hidden_problem_path, plan_hidden)

                    hidden_parser = Parser()
                    hidden_parser.parse_domain(hidden_domain_path)
                    hidden_parser.parse_problem(hidden_problem_path)
                    plan_str = _format_plan_with_object_names(hidden_parser, plan_hidden)

                    problem_info[stem] = {
                        "status": val_status,
                        "planning_time_sec": float(wall_time),
                        "num_generated_states": int(num_gen),
                        "plan_length": int(len(plan_str)),
                        "plan": plan_str,
                        "applicability_fp": None,
                        "applicability_fn": None,
                        "goal_fp": None,
                        "goal_fn": None,
                        "num_invalid_traces": None,
                        "denom_applicability": None,
                        "denom_goal": None,
                        "ground_truth_plan_len": None,
                    }
                else:
                    mapped = "out_of_states" if status == "out_of_states" else "unsolvable"
                    problem_info[stem] = {
                        "status": mapped,
                        "planning_time_sec": float(wall_time),
                        "num_generated_states": int(num_gen),
                        "plan_length": None,
                        "plan": None,
                        "applicability_fp": None,
                        "applicability_fn": None,
                        "goal_fp": None,
                        "goal_fn": None,
                        "num_invalid_traces": None,
                        "denom_applicability": None,
                        "denom_goal": None,
                        "ground_truth_plan_len": None,
                    }

            # ----------------------------
            # Vanilla planning
            # ----------------------------
            else:
                assert args.model == "vanilla"

                if args.plan_vanilla_type == 'pddl':
                    # PDDL backend: solve with mimir using learned_domain_path directly
                    status, plan_learned, wall_time, num_gen = _solve_translated_problem_with_mimir(
                        translated_domain_path=learned_domain_path,
                        translated_problem_path=translated_problem_path,
                        search=search,
                        max_nodes=args.plan_max_nodes,
                    )

                    if num_gen > args.plan_max_nodes:
                        status = "out_of_states"
                        plan_learned = None

                    if status == "solved":
                        plan_hidden = [to_hidden_rep(a_name) for a_name in (plan_learned or [])]
                        val_status = _validate_plan_hidden(hidden_domain_path, hidden_problem_path, plan_hidden)

                        hidden_parser = Parser()
                        hidden_parser.parse_domain(hidden_domain_path)
                        hidden_parser.parse_problem(hidden_problem_path)
                        plan_str = _format_plan_with_object_names(hidden_parser, plan_hidden)

                        problem_info[stem] = {
                            "status": val_status,
                            "planning_time_sec": float(wall_time),
                            "num_generated_states": int(num_gen),
                            "plan_length": int(len(plan_str)),
                            "plan": plan_str,
                            # Transformer-only metrics are not applicable here
                            "applicability_fp": None,
                            "applicability_fn": None,
                            "goal_fp": None,
                            "goal_fn": None,
                            "num_invalid_traces": None,
                            "denom_applicability": None,
                            "denom_goal": None,
                            "ground_truth_plan_len": None,
                        }
                    else:
                        mapped = "out_of_states" if status == "out_of_states" else "unsolvable"
                        problem_info[stem] = {
                            "status": mapped,
                            "planning_time_sec": float(wall_time),
                            "num_generated_states": int(num_gen),
                            "plan_length": None,
                            "plan": None,
                            "applicability_fp": None,
                            "applicability_fn": None,
                            "goal_fp": None,
                            "goal_fn": None,
                            "num_invalid_traces": None,
                            "denom_applicability": None,
                            "denom_goal": None,
                            "ground_truth_plan_len": None,
                        }

                else:
                    # Transformer backend (existing behavior)
                    assert args.plan_vanilla_type == 'transformer'
                    assert vanilla_model is not None and train_dataset is not None
                    assert domain_action_idxs is not None and domain_action_hidden is not None and device is not None
                    assert translations is not None

                    init_idxs, goal_idxs = translations[hidden_problem_path]
                    gt_len = gt_plan_len_map.get(hidden_problem_path, 0)

                    base_status, solved_plan_idxs, wall_time, num_gen, metrics = _solve_problem_vanilla_single(
                        model=vanilla_model,
                        init_idxs=init_idxs,
                        goal_idxs=goal_idxs,
                        domain_action_idxs=domain_action_idxs,
                        domain_action_hidden=domain_action_hidden,
                        max_nodes=args.plan_max_nodes,
                        max_actions_batch=args.plan_max_actions_batch,
                        device=device,
                        max_len=args.max_len,
                        search=search,
                        ground_truth_plan_len=gt_len,
                        plan_max_trace_length_factor=args.plan_max_trace_length,
                        hidden_domain_path=hidden_domain_path,
                        hidden_problem_path=hidden_problem_path,
                        plan_duplicate_detection=getattr(args, "plan_duplicate_detection", False),
                    )

                    if base_status == "solved" and solved_plan_idxs is not None:
                        plan_learned_names = [train_dataset.idx_to_actions[i] for i in solved_plan_idxs]
                        plan_hidden = [to_hidden_rep(a) for a in plan_learned_names]

                        val_status = _validate_plan_hidden(hidden_domain_path, hidden_problem_path, plan_hidden)

                        hidden_parser = Parser()
                        hidden_parser.parse_domain(hidden_domain_path)
                        hidden_parser.parse_problem(hidden_problem_path)
                        plan_str = _format_plan_with_object_names(hidden_parser, plan_hidden)

                        problem_info[stem] = {
                            "status": val_status,
                            "planning_time_sec": float(wall_time),
                            "num_generated_states": int(num_gen),
                            "plan_length": int(len(plan_str)),
                            "plan": plan_str,
                            "applicability_fp": metrics.get("applicability_fp", 0.0),
                            "applicability_fn": metrics.get("applicability_fn", 0.0),
                            "goal_fp": metrics.get("goal_fp", 0.0),
                            "goal_fn": metrics.get("goal_fn", 0.0),
                            "num_invalid_traces": metrics.get("num_invalid_traces", 0),
                            "denom_applicability": metrics.get("denom_applicability", 0),
                            "denom_goal": metrics.get("denom_goal", 0),
                            "ground_truth_plan_len": metrics.get("ground_truth_plan_len", gt_len),
                            "raw_fp_applicability": metrics.get("raw_fp_applicability", 0),
                            "raw_fn_applicability": metrics.get("raw_fn_applicability", 0),
                            "raw_fp_goal": metrics.get("raw_fp_goal", 0),
                            "raw_fn_goal": metrics.get("raw_fn_goal", 0),
                        }
                    else:
                        mapped = "out_of_states" if base_status == "out_of_states" else "unsolvable"
                        problem_info[stem] = {
                            "status": mapped,
                            "planning_time_sec": float(wall_time),
                            "num_generated_states": int(num_gen),
                            "plan_length": None,
                            "plan": None,
                            "applicability_fp": metrics.get("applicability_fp", 0.0),
                            "applicability_fn": metrics.get("applicability_fn", 0.0),
                            "goal_fp": metrics.get("goal_fp", 0.0),
                            "goal_fn": metrics.get("goal_fn", 0.0),
                            "num_invalid_traces": metrics.get("num_invalid_traces", 0),
                            "denom_applicability": metrics.get("denom_applicability", 0),
                            "denom_goal": metrics.get("denom_goal", 0),
                            "ground_truth_plan_len": metrics.get("ground_truth_plan_len", gt_len),
                            "raw_fp_applicability": metrics.get("raw_fp_applicability", 0),
                            "raw_fn_applicability": metrics.get("raw_fn_applicability", 0),
                            "raw_fp_goal": metrics.get("raw_fp_goal", 0),
                            "raw_fn_goal": metrics.get("raw_fn_goal", 0),
                        }

        # ----------------------------
        # Aggregate + save
        # ----------------------------
        agg = _compute_agg_metrics(problem_info, num_tried=num_tried)

        results = {
            "model": args.model,
            "search_algorithm": search,
            "max_nodes": int(args.plan_max_nodes),
            # > Only meaningful for vanilla-transformer
            "plan_vanilla_type": args.plan_vanilla_type if args.model == "vanilla" else None,
            "plan_duplicate_detection": bool(getattr(args, "plan_duplicate_detection", False)) if (args.model == "vanilla" and args.plan_vanilla_type == 'transformer') else None,
            "plan_max_trace_length": float(args.plan_max_trace_length) if (args.model == "vanilla" and args.plan_vanilla_type == 'transformer') else None,
            "num_problems_tried": int(num_tried),
            **agg,
            "problem_info": problem_info,
        }

        _save_results_json(results_path, results)

        log_metrics = {
            "num_problems_tried": results["num_problems_tried"],
            "mean_plan_length": results["mean_plan_length"],
            "min_plan_length": results["min_plan_length"],
            "max_plan_length": results["max_plan_length"],
            "perc_correct": results["perc_correct"],
            "perc_inapplicable_plan": results["perc_inapplicable_plan"],
            "perc_bad_goal": results["perc_bad_goal"],
            "perc_out_of_states": results["perc_out_of_states"],
            "perc_unsolvable": results["perc_unsolvable"],
        }
        _log_planning_metrics_to_tensorboard(experiment_folder, planning_folder.name, log_metrics)

        print(f"\n> [{planning_folder.name}] results saved to {results_path}", flush=True)
        print(f"  num_problems_tried: {results['num_problems_tried']}", flush=True)
        print(f"  perc_correct: {results['perc_correct']:.4f}", flush=True)
        print(f"  perc_inapplicable_plan: {results['perc_inapplicable_plan']:.4f}", flush=True)
        print(f"  perc_bad_goal: {results['perc_bad_goal']:.4f}", flush=True)
        print(f"  perc_out_of_states: {results['perc_out_of_states']:.4f}", flush=True)
        print(f"  perc_unsolvable: {results['perc_unsolvable']:.4f}", flush=True)
        print(f"  mean_plan_length (correct only): {results['mean_plan_length']:.3f}", flush=True)
        print(f"  min_plan_length (correct only): {results['min_plan_length']}", flush=True)
        print(f"  max_plan_length (correct only): {results['max_plan_length']}", flush=True)


def save_pddl_domain_vanilla_transformer(args, model_path, dataset_path, learned_domain_path):
    # NEW (for KR camera-ready) -> we extract pddl_domain on training and test traces
    # Train traces: learned_domain.pddl
    # Test traces: learned_domain_test.pddl
    assert args.model == "vanilla"
    if not model_path.exists():
        raise FileNotFoundError(f"Model file {model_path} does not exist. Please train the model first.")
    
    # Reload the model and training dataset
    device = torch.device("cuda" if args.device == "cuda" else "cpu")
    model = LitVanillaTransformer.from_yaml(model_path)
    model.to(device)
    model.eval()

    # NEW -> extract the learned domain both from the training traces (learned_domain.pddl) and from the test traces (learned_domain_test.pddl)
    dataset = CommonDataset(dataset_path, load_only_positive=args.only_positive_traces, use_subtraces=args.subtraces)
    num_actions = dataset.num_actions
    idxs_domain_actions = dataset.idxs_domain_actions
    idxs_init_actions = dataset.idxs_init_actions
    idxs_goal_actions = dataset.idxs_goal_actions

    # We use the first 100k traces from the dataset to translate the weights of the vanilla
    traces, labels = dataset.X[:100000], dataset.Y[:100000]
    assert len(traces) == len(labels)

    traces_no_goal_no_invalid = remove_invalid_and_goal_actions_from_traces(num_actions, traces, labels, idxs_goal_actions)

    model.translate_weights_to_pddl(learned_domain_path, traces_no_goal_no_invalid, idxs_domain_actions, idxs_init_actions,
                                    idxs_goal_actions, dataset.idx_to_actions, args.plan_max_actions_batch)

def main(args):
    experiment_id = get_experiment_id(args) if args.name is None else args.name

    experiment_folder = args.experiments_dir / experiment_id
    model_path = experiment_folder / MODEL_NAME
    learned_domain_path = experiment_folder / LEARNED_DOMAIN_NAME

    train_results_path = (experiment_folder / args.train_dataset.stem).with_suffix('.yaml')

    if args.train_mode != 'skip':
        train(args, experiment_folder, model_path, learned_domain_path)

        # For the vanilla transformer, we do the PDDL translation separately from training, since this is an expensive process
        # > NEW (for KR camera-ready) -> we extract pddl_domain on training and test traces
        # Train traces: learned_domain.pddl
        # Test traces: learned_domain_test.pddl
        learned_domain_path_test = experiment_folder / 'learned_domain_test.pddl'

        if args.model == "vanilla" and args.save_pddl:
            if not learned_domain_path.exists():
                save_pddl_domain_vanilla_transformer(args, model_path, args.train_dataset, learned_domain_path)
            if not learned_domain_path_test.exists():
                save_pddl_domain_vanilla_transformer(args, model_path, args.test_dataset, learned_domain_path_test)

        test(args, experiment_folder, model_path, train_results_path, args.train_dataset)

    if args.test_mode != 'skip':
        test_results_path = (experiment_folder / args.test_dataset.stem).with_suffix('.yaml')
        test(args, experiment_folder, model_path, test_results_path, args.test_dataset)

    if args.plan_mode != 'skip':
        dataset_info_path = args.train_dataset.with_name(args.train_dataset.stem + '_info.json')
        plan(args, learned_domain_path, experiment_folder, dataset_info_path)

        # > NEW
        # We obtain planning results using learned_domain_test.pddl (PDDL domain extracted on long, test traces)
        # for the SB and baseline transformers (this results are for KR paper, table 1)
        if args.model == "vanilla":
            dataset_info_path = args.test_dataset.with_name(args.test_dataset.stem + '_info.json')
            learned_domain_path_test = experiment_folder / 'learned_domain_test.pddl'
            plan(args, learned_domain_path_test, experiment_folder, dataset_info_path, suffix_planning_folder="_test")


if __name__ == "__main__":
    os.chdir(dirname(dirname(abspath(__file__))))

    args = parse_args()
    validate_and_modify_args(args)

    seed_everything(args.seed, workers=True)
    main(args)