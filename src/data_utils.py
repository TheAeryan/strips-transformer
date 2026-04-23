"""
> data_utils.py

Contains code for manipulating data, such as loading, storing and manipulating datasets.
"""

from typing import Tuple
import json
import yaml
from yaml import CLoader as Loader # For fast YAML dataset loading
import torch
from torch.utils.data import Dataset
from torch.nn.utils.rnn import pad_sequence
from pathlib import Path

from typing import Optional

class CommonDataset(Dataset):
    """
    A dataset containing a sequence of action traces, optionally labeled as valid/invalid.
    """
    def __init__(self, filepath:Path, load_only_positive:bool=False, use_subtraces:bool=False):
        """
        If load_only_positive, the dataset discards the negative traces. This is used when training on only positive traces.
        Then, it performs data augmentation on the positive traces, to obtain a set of negative traces for training.
        """
        # Load the YAML file
        with open(filepath, 'r') as file:
            data = yaml.load(file, Loader=Loader) # Fast loading (approx. 6 times faster)

        # Also load the _info JSON file
        # Same name as file but now with _info.json at the end
        with open(filepath.parent / (filepath.stem + '_info.json'), 'r') as info_file:
            info_data = json.load(info_file)

        self._setup_init_mode = info_data['setup-init'] if 'setup-init' in info_data else None
        self._setup_goal_mode = info_data['setup-goal'] if 'setup-goal' in info_data else None
        self._domain_actions = data['domain_actions'] # NOTE: the order of the actions is important, as it defines the action indexes
        self._init_actions = data['init_actions'] if 'init_actions' in data and data['init_actions'] is not None else []
        self._goal_actions = data['goal_actions'] if 'goal_actions' in data and data['goal_actions'] is not None else []
        self._valid_traces_problems = data['valid_traces_problems'] if 'valid_traces_problems' in data else []
        self._invalid_traces_problems = data['invalid_traces_problems'] if 'invalid_traces_problems' in data else []
        self._mixed_traces_problems = data['mixed_traces_problems'] if 'mixed_traces_problems' in data else []
        valid_traces_goal_truth_vals = data['valid_traces_goal_truth_vals'] if 'valid_traces_goal_truth_vals' in data else []
        invalid_traces_goal_truth_vals = data['invalid_traces_goal_truth_vals'] if 'invalid_traces_goal_truth_vals' in data else []
        mixed_traces_goal_truth_vals = data['mixed_traces_goal_truth_vals'] if 'mixed_traces_goal_truth_vals' in data else []

        # Domain actions + init actions + goal actions
        self._all_actions = self._domain_actions + self._init_actions + self._goal_actions

        assert isinstance(self._domain_actions, list) and len(self._domain_actions) > 0, "self._domain_actions must be a non-empty list."
        if self._setup_init_mode == 'atoms':
            assert self._init_actions[0] == 'init-start', "If setup_init_mode is 'atoms', the first init action must be 'init-start'."

        if self._setup_goal_mode != 'atoms':
            assert self._goal_actions == [], "If setup_goal_mode is not 'atoms', then we cannot have any goal action"

        self._actions_to_idx = {action: idx for idx, action in enumerate(self._all_actions)}
        self._idx_to_actions = {idx: action for idx, action in enumerate(self._all_actions)}
 
        valid_traces = data['valid_traces'] if 'valid_traces' in data and data['valid_traces'] is not None else []
        invalid_traces = data['invalid_traces'] if 'invalid_traces' in data and data['invalid_traces'] is not None and not load_only_positive else []
        mixed_traces = data['mixed_traces'] if 'mixed_traces' in data and data['mixed_traces'] is not None else []
        labels_mixed_traces = data['labels_mixed_traces'] if 'labels_mixed_traces' in data and data['labels_mixed_traces'] is not None else []

        # Add all subtraces of positive traces to the dataset
        if use_subtraces:
            valid_traces = self.augment_with_subtraces(valid_traces)

        # Perform data augmentation for the dataset with only positive traces
        if load_only_positive:
            # If use_subtraces, we already calculated the prefixes (subtraces) of the valid_traces, so no need to calculate them again
            invalid_traces = self.augment_with_invalid_traces(valid_traces, calculate_prefixes=not use_subtraces)

        # Traces are stored using action indexes instead of action names
        # If self._setup_goal_mode == 'atoms' we add to the end of each valid trace all the goal actions (in order) and
        # to each invalid trace before the last action (i.e., the invalid action is applied after the goal actions)
        if self._setup_goal_mode == 'atoms':
            goal_actions_idxs = [self._actions_to_idx[a] for a in self._goal_actions]
            valid_traces_idxs = [torch.tensor([self._actions_to_idx[a] for a in t] + goal_actions_idxs, dtype=torch.int32, requires_grad=False) for t in valid_traces]
            invalid_traces_idxs = [torch.tensor([self._actions_to_idx[a] for a in t[:-1]] + goal_actions_idxs + [self._actions_to_idx[t[-1]]], dtype=torch.int32, requires_grad=False) for t in invalid_traces]
            mixed_traces_idxs = [torch.tensor([self._actions_to_idx[a] for a in t] + goal_actions_idxs, dtype=torch.int32, requires_grad=False) for t in mixed_traces]
        else:
            valid_traces_idxs = [torch.tensor([self._actions_to_idx[a] for a in t], dtype=torch.int32, requires_grad=False) for t in valid_traces]
            invalid_traces_idxs = [torch.tensor([self._actions_to_idx[a] for a in t], dtype=torch.int32, requires_grad=False) for t in invalid_traces]
            mixed_traces_idxs = [torch.tensor([self._actions_to_idx[a] for a in t], dtype=torch.int32, requires_grad=False) for t in mixed_traces]

        self._X = valid_traces_idxs + invalid_traces_idxs + mixed_traces_idxs
        assert len(self._X) > 0, "The dataset must contain at least one trace."

        # We use 0 for valid and 1 for invalid actions
        # Given a trace with n actions, we represent the label as a tensor of shape (n,) where the last element is 0 for valid traces and 1 for invalid traces   
        # We use float32 instead of int32 since otherwise we cannot calculate the loss with torch.nn.BCELoss
        
        # If self._setup_goal_mode == 'atoms', we add labels for the goal actions. A goal action is applicable if the corresponding atom is in the goal state of the trace
        # In the case of invalid traces, if it is in the state before applying the invalid action
        if self._setup_goal_mode == 'atoms':
            num_goal_actions = len(self._goal_actions)

            y_valid = [ torch.tensor([0]*(t.shape[0]-num_goal_actions) + goal_vals, dtype=torch.float32, requires_grad=False) \
                        for t, goal_vals in zip(valid_traces_idxs, valid_traces_goal_truth_vals) ]
            y_invalid = [ torch.tensor([0]*(t.shape[0]-num_goal_actions-1) + goal_vals + [1], dtype=torch.float32, requires_grad=False) \
                        for t, goal_vals in zip(invalid_traces_idxs, invalid_traces_goal_truth_vals) ]
            # We use the labels of each mixed trace
            y_mixed = [ torch.tensor(labels + goal_vals, dtype=torch.float32, requires_grad=False) \
                        for labels, goal_vals in zip(labels_mixed_traces, mixed_traces_goal_truth_vals) ]
        else:
            y_valid = [torch.zeros((t.shape[0],), dtype=torch.float32, requires_grad=False) for t in valid_traces_idxs]
            y_invalid = [torch.tensor([0]*(t.shape[0]-1) + [1], dtype=torch.float32, requires_grad=False) for t in invalid_traces_idxs]
            y_mixed = [torch.tensor(labels, dtype=torch.float32, requires_grad=False) for labels in labels_mixed_traces]
             
        self._Y = y_valid + y_invalid + y_mixed

    @property
    def X(self):
        return self._X
    
    @property
    def Y(self):
        return self._Y

    @property
    def setup_init_mode(self) -> str:
        return self._setup_init_mode

    @property
    def setup_goal_mode(self) -> str:
        return self._setup_goal_mode

    @property
    def domain_actions(self) -> list:
        return self._domain_actions
    
    @property
    def init_actions(self) -> list:
        return self._init_actions
    
    @property
    def goal_actions(self) -> list:
        return self._goal_actions

    @property
    def idxs_domain_actions(self) -> list[int]:
        """
        Returns the list of indexes corresponding to the domain actions (i.e., those that are not init nor goal actions).
        """
        return [self._actions_to_idx[a] for a in self._domain_actions]

    @property
    def idxs_init_actions(self) -> list[int]:
        """
        Returns the list of indexes corresponding to the setup init actions.
        """
        return [self._actions_to_idx[a] for a in self._init_actions]
    
    @property
    def idxs_goal_actions(self) -> list[int]:
        """
        Returns the list of indexes corresponding to the setup goal actions.
        """
        return [self._actions_to_idx[a] for a in self._goal_actions]
    
    @property
    def all_actions(self) -> list:
        return self._all_actions
    
    @property
    def num_actions(self) -> int:
        return len(self._all_actions) # Number of all actions, including setup actions

    @property
    def actions_to_idx(self) -> dict:   
        return self._actions_to_idx
    
    @property
    def idx_to_actions(self) -> dict:
        return self._idx_to_actions
    
    def __len__(self):
        return len(self._X)

    def __getitem__(self, idx):
        return self._X[idx], self._Y[idx]
    
    def augment_with_subtraces(self, valid_traces):
        """
        For each trace, we add all its subtraces (of length > 1) to the dataset. Example: (a,b,c,d) -> {(a,b), (a,b,c)}
        """
        raise NotImplementedError("It does not work with setup actions.")

        valid_traces_with_subtraces = [sub[:k] for sub in valid_traces for k in (range(len(sub), 1, -1) if len(sub) > 1 else [1])]
        return valid_traces_with_subtraces

    def augment_with_invalid_traces(self, valid_traces, calculate_prefixes):
        """
        For each positive trace t in valid_traces, we add as invalid trace (t[:-1],a), where a is each action in self._actions with the exception of t[-1].
        Example:
            - self._actions = {a,b,c}
            - positive trace: (a,b,a)
            - negative traces added: (a,b,b), (a,b,c)

        NOTE: we assume valid_traces is represented as in YAML, where each trace is a list of strings with the names of the actions.
        """
        raise NotImplementedError("It does not work with setup actions.")

        invalid_traces = [t[:-1] + [a] for t in valid_traces for a in self._all_actions if a != t[-1] and len(t) > 1]

        # Remove invalid traces that are contained in the valid_traces
        # We consider that a valid trace t contains an invalid trace t' if t=t' considering only the prefix (but discarding the suffix)
        # example: (a,b,c) == (a,b,c,d)
        #          (a,b,c) != (d,a,b,c)
        # If we assume the initial state of the traces is all-positive, then we can disregard both prefixes and suffixes (so (a,b,c) == (d,a,b,c))
        
        if calculate_prefixes:
            valid_traces_prefixes = set() # Set with all the prefixes of valid traces (example: (a,b,c) -> {(a), (a,b), (a,b,c)})
            for t in valid_traces:
                cur = []
                for x in t:
                    cur.append(x)
                    valid_traces_prefixes.add(tuple(cur))
        else:
            valid_traces_prefixes = set(tuple(t) for t in valid_traces)

        # Select invalid traces that are not in the prefixes and convert them to tensors
        invalid_traces = [t for t in invalid_traces if tuple(t) not in valid_traces_prefixes]

        return invalid_traces


def collate_fn(batch: list[Tuple[torch.Tensor, torch.Tensor]]) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, list[int]]:
    """
    batch: List of (x, y) pairs, where
      x: torch.Tensor of shape (num_actions_trajectory,) containing the action indices
      y: torch.Tensor of shape (num_actions_trajectory,) containing 0 at the i-th position if action x[i] is applicable, and 1 otherwise
    returns:
      X: torch.Tensor of shape (batch_size, max_num_actions_trajectory), corresponding to the stacked x
      Y: torch.Tensor of shape (batch_size, max_num_actions_trajectory), corresponding to the stacked y
      padding_mask: torch.Tensor of shape (batch_size, max_num_actions_trajectory), containing True for all the elements in each x and False for the padded elements
      lengths: list of lengths of each x

      max_num_actions_trajectories correspond to the length of the longest action sequence in the batch.
      We pad each element in X and Y with zeros, so that it has max_num_actions_trajectory elements.
    """
    # Unzip and record lengths
    xs, ys = zip(*batch)
    lengths = [x.size(0) for x in xs]

    # pad_sequence pads to max(lengths), batch_first -> (B, L_max)
    X = pad_sequence(xs, batch_first=True, padding_value=0).to(torch.int32) # Action indexes (X) are padded with 0 (which corresponds to the first action)
    Y = pad_sequence(ys, batch_first=True, padding_value=0.0).to(torch.float32) # We also pad with 0.0 since it corresponds to valid actions (although 1.0 would also work)

    # Build padding mask: 1 for real elements, 0 for padding
    L_max = X.size(1)
    arange = torch.arange(L_max, device=X.device)
    lengths_tensor = torch.tensor(lengths, device=X.device).unsqueeze(1)
    padding_mask = (arange.unsqueeze(0) < lengths_tensor)

    return X, Y, padding_mask, lengths


def remove_invalid_and_goal_actions_from_traces(num_actions:int, traces:list[torch.Tensor], labels:Optional[list[torch.Tensor]]=None, idxs_goal_actions: Optional[list[int]]=None):
    """
    We remove the invalid actions (those with labels==1) and goal actions (those whose idx is in idxs_goal_actions) from traces, and return them.
    """
    assert num_actions > 0
    if labels is None and idxs_goal_actions is None:
        return traces
    
    assert len(traces) == len(labels) or labels is None

    # Contains true for idxs associated with goal actions
    goal_mask = torch.zeros(num_actions, dtype=torch.bool, device=traces[0].device)
    if idxs_goal_actions:
        goal_mask[idxs_goal_actions] = True

    new_traces = []
    for i, t in enumerate(traces):
        assert labels is None or len(t) == len(labels[i])
        assert labels is None or t.device == labels[i].device
        device = t.device

        # Remove goal actions
        mask_no_goal = ~goal_mask[t.to(torch.long)]

        # Remove actions with label=1
        mask_no_invalid = (labels[i] == 0) if labels is not None else torch.ones_like(t, dtype=torch.bool, device=device)

        t = t[mask_no_goal & mask_no_invalid]

        new_traces.append(t)

    return new_traces



