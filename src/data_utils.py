"""
> data_utils.py

Contains code for manipulating data, such as loading, storing and manipulating datasets.
"""

from typing import Tuple
import yaml
from yaml import CLoader as Loader # For fast YAML dataset loading
import torch
from torch.utils.data import Dataset
from torch.nn.utils.rnn import pad_sequence
from pathlib import Path

class CommonDataset(Dataset):
    """
    A dataset containing a sequence of action traces, optionally labeled as valid/invalid.
    """
    def __init__(self, filepath:Path):
        """
        TODO: add more initialization methods (e.g., from a PDDL problem+domain)
        """
        # Load the YAML file
        with open(filepath, 'r') as file:
            #data = yaml.safe_load(file) # Slow loading
            data = yaml.load(file, Loader=Loader) # Fast loading (approx. 6 times faster)

        self._actions = data['actions'] # NOTE: the order of the actions is important, as it defines the action indexes
        assert isinstance(self._actions, list) and len(self._actions) > 0, "Actions must be a non-empty list."
        self._actions_to_idx = {action: idx for idx, action in enumerate(self._actions)}
        self._idx_to_actions = {idx: action for idx, action in enumerate(self._actions)}

        # Traces are stored using action indexes instead of action names
        valid_traces = [ torch.tensor([self._actions_to_idx[a] for a in t], dtype=torch.int32, requires_grad=False) for t in data['valid_traces']] \
                        if data['valid_traces'] else []
        invalid_traces = [ torch.tensor([self._actions_to_idx[a] for a in t], dtype=torch.int32, requires_grad=False) for t in data['invalid_traces']] \
                        if data['invalid_traces'] else []
        
        self._X = valid_traces + invalid_traces
        assert len(self._X) > 0, "The dataset must contain at least one trace."

        # We use 0 for valid and 1 for invalid actions
        # Given a trace with n actions, we represent the label as a tensor of shape (n,) where the last element is 0 for valid traces and 1 for invalid traces   
        # We use float32 instead of int32 since otherwise we cannot calculate the loss with torch.nn.BCELoss
        y_valid = [torch.zeros((t.shape[0],), dtype=torch.float32, requires_grad=False) for t in valid_traces] if valid_traces else []
        y_invalid = [torch.tensor([0]*(t.shape[0]-1) + [1], dtype=torch.float32, requires_grad=False) for t in invalid_traces] if invalid_traces else []
        self._Y = y_valid + y_invalid

    @property
    def actions(self) -> list:
        return self._actions
    
    @property
    def num_actions(self) -> int:
        return len(self._actions)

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


def collate_fn(batch: list[Tuple[torch.Tensor, torch.Tensor]]) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, list[int]]:
    """
    batch: List of (x, y) pairs, where
      x: torch.Tensor of shape (num_actions_trajectory,) containing the action indices
      y: torch.Tensor of shape (num_actions_trajectory,) containing 0 at the i-th position if action x[i] is applicable, and 1 otherwise
    returns:
      X: torch.Tensor of shape (batch_size, max_num_actions_trajectory), corresponding to the stacked x
      Y: torch.Tensor of shape (batch_size, max_num_actions_trajectory), corresponding to the stacked y
      padding_mask: torch.Tensor of shape (batch_size, max_num_actions_trajectory), containing 1 for all the elements in each x and 0 for the padded elements
      lengths: list of lengths of each x

      max_num_actions_trajectories correspond to the length of the longest action sequence in the batch.
      We pad each element in X and Y with zeros, so that it has max_num_actions_trajectory elements.
    """
    # Unzip and record lengths
    xs, ys = zip(*batch)
    lengths = [x.size(0) for x in xs]

    # pad_sequence pads to max(lengths), batch_first -> (B, L_max)
    X = pad_sequence(xs, batch_first=True, padding_value=0).to(torch.int32)
    Y = pad_sequence(ys, batch_first=True, padding_value=0.0).to(torch.float32)

    # Build padding mask: 1 for real elements, 0 for padding
    L_max = X.size(1)
    arange = torch.arange(L_max, device=X.device)
    lengths_tensor = torch.tensor(lengths, device=X.device).unsqueeze(1)
    padding_mask = (arange.unsqueeze(0) < lengths_tensor).to(torch.int32)

    return X, Y, padding_mask, lengths