"""
> propositional_transformer.py

This module implements all the functionality associated with the propositional (i.e., non-lifted) transformer, both in its discrete and continuous/trainable versions.
"""

from typing import Tuple, Optional
from pathlib import Path
import yaml
import torch
import torch.nn.functional as F
import math
import lightning.pytorch as pl

from src.constants_and_utils import FlowStyleList

class PropositionalTransformer(torch.nn.Module):
    def __init__(self, num_predicates:int, num_actions:int, setup_init_mode, setup_goal_mode, init_start_type, init_p_type, init_actions, idxs_init_actions,
                 goal_actions, idxs_goal_actions, verbose:bool):
        """
        Constructor for the PropositionalTransformer class.
        We set the shape of the weights W as (num_predicates, num_actions, 3), but they are not initialized until initialize_weights() is called.
        Optionally, the weights can be manually set with the W property, e.g., by loading from a YAML file using the LitPropositionalTransformer wrapper.

        NOTE: num_actions includes the setup actions for the init state and goal.
        """
        assert num_predicates > 0 and num_actions > 0, "num_predicates and num_actions must be positive integers."
          
        super(PropositionalTransformer, self).__init__()
        self._num_predicates = num_predicates
        self._num_actions = num_actions
        self._setup_init_mode = setup_init_mode
        self._setup_goal_mode = setup_goal_mode
        self._init_start_type = init_start_type
        self._init_p_type = init_p_type
        self._init_actions = init_actions
        self._idxs_init_actions = idxs_init_actions
        self._goal_actions = goal_actions
        self._idxs_goal_actions = idxs_goal_actions
        self.verbose = verbose

        # Weights must be later initialized with initialize_weights() or set with W property (e.g., by loading from a YAML file)
        self._W = None

        # In case we use init and/or goal actions, we assign a learned predicate to each action
        self._preds_init_actions, self._preds_goal_actions = self._get_preds_init_and_goal_actions()

    def _get_preds_init_and_goal_actions(self):
        """
        We first assign pred idxs to the init actions, from 0 to len(init_actions)-1.
        Then, we assign pred idxs to the goal actions, starting from the first unused idx by the init actions.
        For goal actions referencing the same predicate than an init action, they get assigned the same pred id (e.g., init-p and goal-p).
        If there are no init or goal actions we skip their idxs (they are assigned the empty list).
        """
        if self._setup_init_mode == 'atoms':
            preds_init_actions = list(range(len(self._init_actions[1:]))) # We skip the "init-start" action
        else:
            preds_init_actions = []
        
        if self._setup_goal_mode == 'atoms':
            preds_goal_actions = []
            curr_idx = len(preds_init_actions)
            # We obtain the atom associated with each init action by removing the "init-" from the action name
            init_atoms_to_idx = {a[5:]:idx for idx, a in enumerate(self._init_actions[1:])} # [5:] to remove the "init-"

            for goal_action in self._goal_actions:
                goal_atom = goal_action[5:] # [5:] to remove the "goal-"

                if goal_atom in init_atoms_to_idx: # There is a matching init action
                    preds_goal_actions.append(init_atoms_to_idx[goal_atom])
                else: # No matching init action -> we associate a new predicate to the goal action
                    preds_goal_actions.append(curr_idx)
                    curr_idx+=1
        else:       
            preds_goal_actions = []

        return preds_init_actions, preds_goal_actions

    def initialize_weights(self, init_method:str):
        """
        Initializes the weights W as a tensor of shape (num_predicates, num_actions, 3) for Q, K, V matrices.
        :param init_method: Method for initializing the weights. Options are 'u' (weights are sampled from a uniform distribution between 0 and 1)
                            or 'c' (constant, all weights are 0.5)
        NOTE: tensor values are of type float32, not int32.
        """
        assert self._W is None, "Weights have already been initialized. Call initialize_weights() only once."
        assert init_method in {'u', 'c', 'b', 'd', 'z'}, "init_method must be one of 'u', 'c', 'b', 'd', 'z."
        
        if init_method == 'u':
            tensor = torch.rand((self._num_predicates, self._num_actions, 3), dtype=torch.float32)  
        elif init_method == 'c':
            tensor = torch.full((self._num_predicates, self._num_actions, 3), 0.5, dtype=torch.float32)
        elif init_method == 'b':
            alpha_val = 10.0
            beta_val = 2.0
            tensor = torch.distributions.Beta(alpha_val, beta_val).sample((self._num_predicates, self._num_actions, 3)).to(dtype=torch.float32)
        elif init_method == 'd': # Discrete initialization to either 0.0 or 1.0
            tensor = torch.rand((self._num_predicates, self._num_actions, 3), dtype=torch.float32)
            tensor = (tensor > 0.5).float()
        elif init_method == 'z': # Zero initialization -> actions start without preconditions or effects
            eps=0.1 # Q and K initialized to U[0,eps], whereas V initialized to [0,1]
            tensor = torch.empty((self._num_predicates, self._num_actions, 3), dtype=torch.float32)
            tensor[:, :, 0:2] = torch.rand(self._num_predicates, self._num_actions, 2) * eps
            tensor[:, :, 2] = torch.rand(self._num_predicates, self._num_actions)


        assert self._init_start_type in {'uniform', 'false'}
        assert self._init_p_type in {'f', 'l'}

        # <Initialization of init actions>
        # If there are init_actions, we remove their preconditions (Q=0)
        # If self._setup_init_mode == 'state',
        #       - If self._init_start_type == 'uniform', then we initialize K to 1 and V to U[0,1] for all init actions
        #       - If self._init_start_type == 'false', then we initialize K to 1 and V to 1-U[0,0.1] for all init actions
        #       - V always initialized to U[0,1]
        # If self._setup_init_mode == 'atoms', then:
        #   - init-start (first action in self._idxs_init_actions):
        #       - If self._init_start_type == 'uniform', then we initialize K to 1 and V to U[0,1]
        #       - If self._init_start_type == 'false', then we initialize K to 1 and V to 1 -> makes all predicates false
        #   - init-<atom> actions make a single predicate true -> (K=1, V=0 for i-th predicate), where i is given by self._preds_init_actions
        #                                                         (K=0, V=0 for all other predicates)     
        #       - We initialize K and V to U[0,1]                          
        if self._idxs_init_actions:
            eps = 0.1

            # The init actions do not have preconditions, so we set their query (Q) weights to 0.0
            for idx in self._idxs_init_actions:
                tensor[:, idx, 0] = 0.0

            if self._setup_init_mode == 'state':
                
                if self._init_start_type == 'uniform': # K to 1 and V to U[0,1]
                    for idx in self._idxs_init_actions:
                        tensor[:, idx, 1] = 1.0 # K to 1
                        tensor[:, idx, 2] = torch.rand(self._num_predicates) # V to U[0,1]

                elif self._init_start_type == 'false': 
                    for idx in self._idxs_init_actions:
                        tensor[:, idx, 1] = 1.0 # K to 1
                        tensor[:, idx, 2] = 1.0 - (torch.rand(self._num_predicates) * eps) # V to 1-U[0,0.1]
    
            elif self._setup_init_mode == 'atoms':

                # init-start action
                if self._init_start_type == 'uniform':
                    tensor[:, self._idxs_init_actions[0], 1] = 1.0 # K to 1
                    tensor[:, self._idxs_init_actions[0], 2] = torch.rand(self._num_predicates) # V to U[0,1]

                elif self._init_start_type == 'false':
                    tensor[:, self._idxs_init_actions[0], 1] = 1.0 # K to 1
                    tensor[:, self._idxs_init_actions[0], 2] = 1.0 # V to 1 (all false)

                # init-<atom> (or init-p) actions
                if self._init_p_type == 'f': # Each init-<atom> action has a different single add effect, which is fixed and not learnable
                    for idx_action, idx_pred in zip(self._idxs_init_actions[1:], self.preds_init_actions):
                        # First, we set K=0, V=0 for all predicates -> no effects
                        tensor[:, idx_action, 1] = 0.0
                        tensor[:, idx_action, 2] = 0.0

                        # Then, we set K=1, V=0 for the i-th predicate -> makes i-th predicate true
                        # "i" is given by preds_init_actions
                        tensor[idx_pred, idx_action, 1] = 1.0 # K=1 for i-th predicate
                        tensor[idx_pred, idx_action, 2] = 0.0 # V=0 for i-th predicate

                else: # 'l' -> learnable positive effects for init-<atom>
                    for idx_action in self._idxs_init_actions[1:]:
                        # Values are 0 -> only positive effects
                        tensor[:, idx_action, 2] = 0.0

                        # Keys are initialized uniformly (u) or to U[0,eps] (z)
                        if init_method == 'u':
                            tensor[:, idx_action, 1] = torch.rand(self._num_predicates) 
                        elif init_method == 'z':
                            tensor[:, idx_action, 1] = torch.rand(self._num_predicates) * 0.1
                        else:
                            raise Exception("We only support init_methods u and z for init-p-type='l':", init_method)

        # <Initialization of goal actions>
        # Each goal action has no effects, and has as single precondition the i-th predicate,
        # where "i" is given be self.preds_goal_actions
        if self._setup_goal_mode == 'atoms':
            for idx in self._idxs_goal_actions: # No effects
                tensor[:, idx, 1] = 0.0
                tensor[:, idx, 2] = 0.0

            for idx_action, idx_pred in zip(self._idxs_goal_actions, self.preds_goal_actions):
                tensor[:, idx_action, 0] = 0.0 # No preconditions
                tensor[idx_pred, idx_action, 0] = 1.0 # i-th predicate as single precondition


        self._W = torch.nn.Parameter(tensor, requires_grad=True) # Register as a parameter so that it can be updated during training

    @property
    def num_predicates(self) -> int:
        return self._num_predicates
    
    @property
    def num_actions(self) -> int:
        return self._num_actions
    
    @property
    def setup_init_mode(self) -> str:
        return self._setup_init_mode
    
    @property
    def setup_goal_mode(self) -> str:
        return self._setup_goal_mode

    @property
    def init_start_type(self) -> str:
        return self._init_start_type

    @property
    def init_actions(self) -> list:
        return self._init_actions

    @property
    def idxs_init_actions(self) -> list:
        return self._idxs_init_actions

    @property
    def goal_actions(self) -> list:
        return self._goal_actions
    
    @property
    def idxs_goal_actions(self) -> list:
        return self._idxs_goal_actions

    @property
    def preds_init_actions(self) -> list:
        return self._preds_init_actions

    @property
    def preds_goal_actions(self) -> list:
        return self._preds_goal_actions

    @property
    def W(self) -> Optional[torch.Tensor]:
        """
        We only return the data of the weights, but not the parameter itself.
        """
        if self._W is None:
            return None
        
        return self._W.data

    @W.setter
    def W(self, weights: torch.Tensor):
        assert isinstance(weights, torch.Tensor)
        assert weights.dtype == torch.float32, f"Weights are of type {weights.dtype} but should be float32"
        assert weights.shape == (self._num_predicates, self._num_actions, 3)

        # Remove buffer if exists
        if '_W' in self._buffers:
            del self._buffers['_W']
        # Register as parameter
        self._W = torch.nn.Parameter(weights, requires_grad=True)

    def quantize_weights(self):
        """
        Converts continous weights in the [0,1] interval to binary weights that are either 0 or 1.
        Weights smaller than 0.5 are set to 0, and weights greater than or equal to 0.5 are set to 1.
        NOTE: for GPU support, we use dtype=torch.float32 for both continous and binary weights.
        """
        assert self._W is not None, "Weights must be initialized."
        self.W = (self._W >= 0.5).to(torch.float32)
            
    def _QKV_projection(self, T: torch.Tensor, W: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """
        T: (B, N)   batch of action‐indices
        W: (P, A, 3)   weights
        returns Q, K, V each of shape (B, P, N)
        """
        B, N = T.shape
        P, A, _ = W.shape

        # 1) expand W to (B, P, A, 3)
        W_exp = W.unsqueeze(0).expand(B, P, A, 3)

        # 2) build an index tensor of shape (B, P, N)
        idx = T.unsqueeze(1).expand(B, P, N)

        # 3) gather along the action‐axis (dim=2) → (B, P, N, X)
        gathered = torch.gather(
            W_exp,
            dim=2,
            index=idx.unsqueeze(-1).expand(B, P, N, 3).long() # torch.gather requires long datatype instead of int32
        )

        # 4) split off last dim into Q, K, V
        Q, K, V = gathered.unbind(dim=-1)  # each is (B, P, N)

        return Q, K, V

    def _get_attention_scores(self, Q:torch.Tensor, K:torch.Tensor) -> torch.Tensor:
        S = Q.unsqueeze(3) @ K.unsqueeze(2) # Batched matrix multiplication, where the first dimension (batch) and second dimension (predicate) both act like batch dimensions

        return S

    def _apply_future_mask(self, S:torch.Tensor, mask_value:float) -> torch.Tensor:
        len_t = S.shape[-1] # Length of the traces (number of actions)  
        future_mask = torch.tril(torch.ones(len_t,len_t,dtype=torch.bool,device=S.device), diagonal=-1) # We obtain a lower triangular matrix, where the diagonal and everything above is False
        # S_f = S.masked_fill(future_mask.unsqueeze(0).unsqueeze(0) == False, mask_value) # We mask each attention-head (and batch) separately (that's why we unsqueeze the mask)
        S_f = S.masked_fill(~future_mask[None, None, :, :], mask_value) # more concise than line above

        return S_f

    def _apply_invalid_mask(self, S:torch.Tensor, Y:torch.Tensor, mask_value:float) -> torch.Tensor:
        """
        S: (B, H, L, L)
        Y: (B, L) with 0=applicable, 1=inapplicable
        """
        # keys to mask: positions k where Y[i,k] == 1
        bad_keys = (Y == 1)                      # (B, L) bool
        bad_keys = bad_keys[:, None, None, :]    # (B, 1, 1, L) -> broadcast over H and query dim

        return S.masked_fill(bad_keys, mask_value)    

    def _stick_breaking_attention(self, S_f:torch.Tensor) -> torch.Tensor:
        """
        <Strick-breaking attention>
        For each i-th row S_i, we multiply each column value S_i,j by (1-S_{i,j+1}, 1-S_{i,j+2}, ..., 1-S_{i,n}).
        If each S_i,j is either 0 or 1, this is equivalent to doing argmax and selecting the right-most 1.
        If each S_i,j is a real value between 0 and 1, this is a continuous approximation of argmax where attention "flows from right to left",
        i.e., each S_i,j receives the "remaining attention" not "consumed" by the columns to the right.
        """
        # For each column i, we compute the product of the opposite (i.e., one minus each value) for all columns to the right (including i)
        suffix_prod_including_i = torch.cumprod((1-S_f).flip(-1), dim=-1).flip(-1)
        
        # We "shift" suffix_prod_including_i to the left by one column, so that suffix_prod_exclusive[:,:,i] contains the product ONLY for columns to the right of i (excluding i)
        # To do this, we need to pad the last column with ones
        B, P, N, _ = S_f.shape
        pad = torch.ones((B, P, N, 1), dtype=S_f.dtype, requires_grad=False, device=S_f.device)
        suffix_prod_exclusive = torch.cat([suffix_prod_including_i[:, :, :, 1:], pad], dim=-1)

        S_fa = S_f * suffix_prod_exclusive
        
        return S_fa
    
    def _aggregate_values(self, S_fa:torch.Tensor, V:torch.Tensor) -> torch.Tensor:
        # Batched matrix multiplication, where the first two dimensions (batch and predicate) act like batch dimensions
        App_p = (S_fa @ V.unsqueeze(-1)).squeeze(-1)
        
        return App_p

    def _calculate_or(self, App_p:torch.Tensor) -> torch.Tensor:
        """
        Computes a continuous approximation of the logical OR operation. It works for both discrete and real values.
        """
        # Numerically-stable version of 1 - (1 - App_p).prod(dim=1) (but does not work for int32 or values equal to 1)
        # App = 1 - torch.exp(torch.log1p(-App_p).sum(dim=1))
        
        App = 1 - torch.prod(1 - App_p, dim=1) # This is the original formula, but it can lead to underflow for small values

        return App

    def forward(self, T:torch.Tensor, Y:torch.Tensor, padding_mask:torch.Tensor) -> torch.Tensor:
        """
        Computes the forward pass for a batch of traces T, where the first dimension is the batch dimension.
        Given a tensor T of shape (num_traces, num_actions_in_traces) containing padded traces, it returns another tensor of the same shape,
        containing in each position if the corresponding action is applicable (0) or not (1).
        We return 0 for each position corresponding to a padded action (these positions should later be ignored).
        
        Y: a tensor of labels with the same shape as T, contining in each position 0 if the action in valid and 1 if it is invalid.
           It is used for masking the attention matrix S_f, so actions in a trace t \in T cannot attend to previous invalid actions.
        padding_mask: a tensor of the same shape as T, containing in each position True (if the corresponding action in T is NOT padded),
                      or False, if the corresponding action is padded. After doing the forward pass for T and obtaining App,
                      we set the masked values (according to padding_mask) to padding_value (0), so that during training the gradient
                      does not "care" about the padded actions.
        """
        assert self._W is not None, "Weights must be initialized before calling the forward method."
        assert T.dim() == 2 and T.shape[1] > 0, "T must be a tensor of shape (num_traces, num_actions_in_traces)."
        assert T.shape == padding_mask.shape, "T and padding_mask must have the same shape"
        assert Y.shape == T.shape, "T and Y must have the same shape"

        # We obtain the query Q, key K, and value V matrices for the traces in T
        # Each matrix is of shape (num_traces, num_predicates, len_traces), i.e., it represents the q/k/v value for each action t_i and attention head, for each trace
        Q, K, V = self._QKV_projection(T, self._W)

        if self.verbose:
            print("Q:", Q)
            print("K:", K)
            print("V:", V)

        # Compute the attention scores S=Q x K^T in parallel for all attention heads/predicates
        # Score matrix S has shape (num_predicates, len(t), len(t)), where S[i,j,k] encodes i-th predicate, j-th query/precondition and k-th key/effect
        S = self._get_attention_scores(Q, K)
        if self.verbose:
            print("S:", S)

        # Future masking
        # Mask the attention scores so that each action t_i can only attend to previous actions t_0..t_{i-1} (i.e., we use strict-future masking)
        mask_value = 0.0
        S_f = self._apply_future_mask(S, mask_value)
        if self.verbose:
            print("S_f:", S_f)

        # <New>
        # We mask attention scores so actions cannot attend to invalid actions
        S_f_i = self._apply_invalid_mask(S_f, Y, mask_value)
        if self.verbose:
            print("S_f_i:", S_f_i)

        # <Stick-breaking attention>
        # Each action must attend to the closest (i.e., right-most) previous action that affects it.
        # For the discrete transformer, this is equivalent to obtaining the right-most index j* containing a 1 (i.e., argmax).
        # For the continuous transformer, we use a continuous approximation of argmax, where scores to the right are increased.
        # Both cases are implemented with stick-breaking attention.
        S_fa = self._stick_breaking_attention(S_f_i)
        if self.verbose:
            print("S_fa:", S_fa)

        # We multiply the (masked) attention scores S_fa with the value V matrix to obtain the output of each attention head/predicate
        # The output is a matrix App_p of shape (num_predicates, len_t), where App_p[l,i] contains if the i-th action is applicable according to the l-th predicate
        App_p = self._aggregate_values(S_fa, V)
        if self.verbose:
            print("V:", V)
            print("App_p:", App_p)

        # Finally, we obtain the vector App where App[i] contains whether the i-th action is applicable (0) or not (1) 
        # (values will be discrete or continuous depending on the transformer type).
        # To do so, we aggregate App_p[:,i] across all predicates (:) using the logical OR operation.
        # For the discrete transformer, we simply compute the max value column-wise.
        # For the continuous transformer, we use a continuous approximation of the logical OR operation as 1 - ((1-r1) * (1-r2) * ... * (1-rn)), 
        App = self._calculate_or(App_p)
        if self.verbose:
            print("App:", App)

        # Due to rounding errors, the values in App may sometimes exceed 1 or be negative, so we clamp them to [0, 1] to
        # avoid raising an exception when this occurs
        App_clamped = App.clamp(0, 1)

        # Set the positions corresponding to padded actions to padding_value, so that they do not contribute to the loss
        padding_value = 0.0
        # App_masked = App_clamped.masked_fill(padding_mask == 0, padding_value)
        App_masked = App_clamped.masked_fill(~padding_mask, padding_value) # Now we use bool mask

        return App_masked

class LitPropositionalTransformer(pl.LightningModule):
    """
    A LightningModule wrapper for the Propositional Transformer.

    When training, we use float32 weights, which we then quantize to int32 for testing.
    """
    def __init__(self, num_predicates:int, num_actions:int, setup_init_mode=None, setup_goal_mode=None, 
                 init_actions=[], idxs_init_actions=[], goal_actions=[], idxs_goal_actions=[], 
                 weight_init_method:Optional[str]=None, init_start_type:str='uniform', init_p_type:str='f', lr:float=0.02, gamma:float=0, qk_reg_coeff:float=0,
                 weight_clip:float=0, bce_weight:float=0.5, focal_coeff:float=0, ckpt:str='t', log_every_n_steps:int=0, verbose=False):
        """
        Initializes a PropositionalTransformer instance with the given number of predicates and actions, using the specified weight initialization method.
        If weight_init_method is None, we do not initialize the weights and they must be set later (e.g., by loading from a YAML file).
        If instead we want to load the model weights from a YAML file, we should instead use the from_yaml method.
        """
        super(LitPropositionalTransformer, self).__init__()
        
        self._lr = lr
        self._gamma = gamma
        self._qk_reg_coeff = qk_reg_coeff
        self._bce_weight = bce_weight # Weight for the negative samples (i.e., invalid actions) when calculating the weighted BCE loss
        self._weight_clip = weight_clip # Value for clipping weights (q,k,v values) to improve training stability. Weights are clipped to [0+eps,1-eps].
        self._focal_coeff = focal_coeff # Focal loss coefficient. If > 0, we use focal loss instead of BCE loss. By default, we do not use focal loss (i.e., default value is 0).
        self._ckpt = ckpt
        self._log_every_n_steps = log_every_n_steps
        self._verbose = verbose
   
        self.model = PropositionalTransformer(num_predicates, num_actions, setup_init_mode, setup_goal_mode, init_start_type, init_p_type, init_actions, idxs_init_actions,
                                              goal_actions, idxs_goal_actions, verbose)
        # Initialize the weights if a weight initialization method is provided
        if weight_init_method is not None:
            self.model.initialize_weights(weight_init_method)

        # Attributes for storing the checkpoint (model weights) with best validation accuracy and the val accuracy itself
        self._best_val_acc = -1
        self._best_val_W = None

        # <Gradient mask>
        # It contains 0.0 for those weights that should not be updated during training, and 1.0 for those that can be updated.
        # This is used to avoid updating certain weights:
        #   - Precondition weights (Q) for init actions (these actions do not have preconditions)
        mask = self.get_gradient_mask(num_predicates, num_actions, setup_init_mode, setup_goal_mode, init_start_type, init_p_type, idxs_init_actions, idxs_goal_actions)
        self.register_buffer('_gradient_mask', mask) # We register it as a buffer so that it is moved to the correct device along with the model

        # <Actions mask>
        # Masks that encode which actions are domain actions and which ones are goal actions
        is_domain = torch.ones(num_actions, dtype=torch.bool)
        is_domain[self.idxs_init_actions] = False
        is_domain[self.idxs_goal_actions] = False
        self.register_buffer('_is_domain', is_domain)

        is_goal = torch.zeros(num_actions, dtype=torch.bool)
        is_goal[self.idxs_goal_actions] = True
        self.register_buffer('_is_goal', is_goal)

    @property
    def num_actions(self) -> int:
        return self.model.num_actions
    
    @property
    def setup_init_mode(self) -> str:
        return self.model.setup_init_mode

    @property
    def setup_goal_mode(self) -> str:
        return self.model.setup_goal_mode

    @property
    def idxs_init_actions(self) -> list:
        return self.model.idxs_init_actions

    @property
    def idxs_goal_actions(self) -> list:
        return self.model.idxs_goal_actions

    @property
    def init_actions(self) -> list:
        return self.model.init_actions
    
    @property
    def goal_actions(self) -> list:
        return self.model.goal_actions
    
    @property
    def preds_init_actions(self) -> list:
        return self.model.preds_init_actions
    
    @property
    def preds_goal_actions(self) -> list:
        return self.model.preds_goal_actions

    @property
    def num_predicates(self) -> int:
        return self.model.num_predicates

    @property
    def W(self) -> torch.Tensor:
        return self.model.W # only the data of the tensor is returned, not the parameter itself

    def quantize_weights(self):
        self.model.quantize_weights()

    @property
    def lr(self) -> float:
        return self._lr
    
    @property
    def gamma(self) -> float:
        return self._gamma
    
    @property
    def bce_weight(self) -> float:
        return self._bce_weight
    
    @property
    def weight_clip(self) -> float:
        return self._weight_clip
    
    @property
    def focal_coeff(self) -> float:
        return self._focal_coeff
    
    def get_gradient_mask(self, num_predicates, num_actions, setup_init_mode, setup_goal_mode, init_start_type, init_p_type, idxs_init_actions, idxs_goal_actions) -> torch.Tensor:
        """
        Returns a gradient mask tensor of the same shape as self.model.weights, containing 0.0 for those weights that should not be updated during training,
        and 1.0 for those that can be updated.
        """   
        gradient_mask = torch.ones((num_predicates, num_actions, 3), dtype=torch.float32, requires_grad=False)

        # <Init actions>
        if setup_init_mode == 'state':
            for idx in idxs_init_actions:
                gradient_mask[:, idx, 0] = 0.0
                gradient_mask[:, idx, 1] = 0.0

        elif setup_init_mode == 'atoms':
            for idx in idxs_init_actions:
                gradient_mask[:, idx, 0] = 0.0

            gradient_mask[:, idxs_init_actions[0], 1] = 0.0 # init-start does not modify its keys
            if init_start_type == 'false':
                gradient_mask[:, idxs_init_actions[0], 2] = 0.0 # fixed init-start

            if init_p_type == 'f': # Fixed init-p actions -> everything is fixed (Q,K,V)
                for idx in idxs_init_actions[1:]: # I skip the init-start action
                    gradient_mask[:, idx, 1] = 0.0
                    gradient_mask[:, idx, 2] = 0.0 
            else: # 'l' -> learnable init-p actions -> V are fixed (since effs are positive), but keys are learnable
                for idx in idxs_init_actions[1:]:
                    gradient_mask[:, idx, 2] = 0.0 


        # <Goal actions>
        # We do not update Q,K,V weights for goal actions -> they are frozen
        if setup_goal_mode == 'atoms':
            for idx in idxs_goal_actions:
                gradient_mask[:, idx, :] = 0.0

        return gradient_mask

    def on_train_start(self):
        """
        We zero out the gradient for those weights that should not be updated during training, according to self._gradient_mask.
        """
        self.model._W.register_hook(lambda grad: grad * self._gradient_mask)

    @classmethod
    def from_yaml(cls, filepath:Path, verbose=False):
        """
        Loads the weights of the transformer from a YAML file and sets self.model.W to the loaded weights.
        """    
        with open(filepath, 'r') as file:
            data = yaml.safe_load(file)

        # Load info from the YAML file
        num_actions = data['num_actions']
        num_predicates = data['num_predicates']
        setup_init_mode = data.get('setup_init_mode', None) # Default to None if not present
        setup_goal_mode = data.get('setup_goal_mode', None) # Default to None if not present
        init_start_type = data.get('init_start_type', 'uniform') # Default to 'uniform' if not present
        init_actions = data.get('init_actions', []) # Default to empty list if not present
        idxs_init_actions = data.get('idxs_init_actions', [])
        goal_actions = data.get('goal_actions', [])
        idxs_goal_actions = data.get('idxs_goal_actions', [])
        # We set requires_grad=True to allow resuming training, in case we support that in the future
        weights = torch.tensor(data['weights'], dtype=torch.float32, requires_grad=True)
        assert weights.dim() == 3 and weights.shape[0] == data['num_predicates'] and weights.shape[1] == data['num_actions'] \
            and weights.shape[2] == 3, f"Loaded weights have shape {weights.shape}, expected ({data['num_predicates']}, {data['num_actions']}, 3)."
        
        # Initialize the model with the loaded info and weights
        transformer = cls(num_predicates, num_actions, setup_init_mode, setup_goal_mode, init_actions, idxs_init_actions, 
                          goal_actions, idxs_goal_actions, weight_init_method=None, init_start_type=init_start_type, verbose=verbose)
        transformer.model.W = weights # Set the model weights to the loaded weights

        return transformer

    def save_weights_to_yaml(self, filepath:Path):
        """
        Saves the weights of the transformer to a YAML file. We assume the file does not exist and create it.
        If quantize is True, we quantize the weights to int32 (0 or 1 values) before saving them.
        """
        # We represent weights using yaml.Sequence so that they are serialized as a list in the YAML file (i.e., [...] instead of ---)
        # NOTE: The weight getter (model.W) always returns a tensor of shape (num_predicates, num_actions, 3), even if the model is well-founded (in such a case, it computes values as AND(query,key))
        weight_tensor = self.W
        weights = weight_tensor.tolist()
        weights = [[FlowStyleList(a) for a in p] for p in weights] # We use FlowStyleList so that q,k,v are output like [...] instead of - ...

        data = {
            'num_predicates': self.num_predicates,
            'num_actions': self.num_actions,
            'setup_init_mode': self.setup_init_mode,
            'setup_goal_mode': self.setup_goal_mode,
            'init_start_type': self.model.init_start_type,
            'init_actions': self.init_actions,
            'idxs_init_actions': self.idxs_init_actions,
            'goal_actions': self.goal_actions,
            'idxs_goal_actions': self.idxs_goal_actions,
            'weights': weights
        }

        with open(filepath, 'w') as file:
            yaml.dump(data, file, default_flow_style=False, sort_keys=False) # default_flow_style=False for human-readable YAML format

    def save_weights_as_pddl(self, filepath:Path, action_names:Optional[list]=None, domain_name:str='learned_domain'):
        """
        Translates the (quantized) weights of the transformer into a PDDL domain, and then saves it to a file.
        For now, the PDDL domain is propositional, i.e., without variables.
        For the actions, we use the names in action_names if provided, otherwise we use "a1, a2, a3..." as default names.
        """      
        weight_tensor = self.W
        
        predicates = [f"p{i+1}" for i in range(self.num_predicates)]
        actions = action_names if action_names is not None else [f"a{i+1}" for i in range(self.num_actions)]

        pddl_domain = f"(define (domain {domain_name})\n\n" # Domain header

        pddl_domain += " (:predicates\n \t" + "\n \t".join(f"({p})" for p in predicates) + "\n )\n\n" # Predicates section

        # Action schemas -> preconditions and effects are obtained from self.model.W
        for a_i, action_name in enumerate(actions):
            # We obtain a list with the predicates in the precondition, add effects and delete effects
            preconditions = [p_name for p_i, p_name in enumerate(predicates) if weight_tensor[p_i, a_i, 0] >= 0.5] # Precondition is true if W[p_i, a_i, 0] >= 0.5
            # The effect is present if W[p_i, a_i, 1] >= 0.5, and is true if W[p_i, a_i, 2] < 0.5 (add effect) or false if W[p_i, a_i, 2] >= 0.5 (delete effect)
            add_effects = [p_name for p_i, p_name in enumerate(predicates) if (weight_tensor[p_i, a_i, 1] >= 0.5 and weight_tensor[p_i, a_i, 2] < 0.5)]
            del_effects = [p_name for p_i, p_name in enumerate(predicates) if (weight_tensor[p_i, a_i, 1] >= 0.5 and weight_tensor[p_i, a_i, 2] >= 0.5)]

            pddl_domain += f" (:action {action_name}\n \t:parameters ()\n"
            pddl_domain += " \t:precondition (and\n \t\t" + "\n \t\t".join(f"({p})" for p in preconditions) + ")\n" if preconditions else " \t:precondition (and)\n"
            pddl_domain += " \t:effect (and" # Effects section
            if add_effects:
                pddl_domain += "\n \t\t" + "\n \t\t".join(f"({p})" for p in add_effects)
            if del_effects:
                pddl_domain += "\n \t\t" + "\n \t\t".join(f"(not ({p}))" for p in del_effects)
            
            pddl_domain += ")\n )\n\n" # Close effects and action schema

        pddl_domain += ")" # Close domain definition

        # Save the PDDL domain to a file
        with open(filepath, 'w') as file:
            file.write(pddl_domain)

    def focal_loss(self, output, target, domain_mask, goal_mask, term_1_weight, term_0_weight):
        """
        Focal loss. Variation of BCE loss that gives more weight to hard-to-classify examples.
        Additionally, we weight differently the classes 0 (valid) and 1 (invalid) by using the _bce_weight parameter.

        NOTE: the focal_loss for padded elements is 0, since both output and target are 0 for those positions.
              Therefore, we can calculate the focal_loss in parallel (as if there were no padded elements),
              and simply normalize by dividing it by the number of <unpadded> elements (instead of doing .mean(), which
              would normalize by the total number of elements.)

        @num_predicted_elems total num actions in traces that do not correspond to padded elements or setup init actions

        NEW: we now normalize the loss for each trace, ensuring that domain actions and goal actions of each trace contribute
             equally (0.5) to the loss. Initial state actions and padded actions are assigned a weight of 0.
             Also, now goal actions can have a different bce_weight, due to the term_1_weight and term_0_weight matrices.
        """
        eps = 1e-8
        #term_1_weight = self._bce_weight # Weight for the class/target 1
        #term_0_weight = 1 - term_1_weight # Weight for the class/target 0

        term_1 = term_1_weight * (1 - output) ** self._focal_coeff * target * torch.log(output + eps)
        term_0 = term_0_weight * output ** self._focal_coeff * (1 - target) * torch.log(1 - output + eps)
        loss = -(term_1 + term_0)  # (B, N)

        # counts per trace
        dom_cnt = domain_mask.sum(dim=1)  # (B,)
        goal_cnt = goal_mask.sum(dim=1)   # (B,)

        # per-position weights so each group sums to 0.5 per trace
        # (if cnt==0, that group's weights become 0 everywhere)
        w_dom  = 0.5 * domain_mask.to(loss.dtype) / dom_cnt.clamp_min(1).to(loss.dtype).unsqueeze(1)
        w_goal = 0.5 * goal_mask.to(loss.dtype)   / goal_cnt.clamp_min(1).to(loss.dtype).unsqueeze(1)

        w = w_dom + w_goal  # (B, N), zeros where both masks are False (i.e., init actions and padded positions)

        # weighted loss per trace, then average across traces
        loss_per_trace = (loss * w).sum(dim=1)  # (B,)
        return loss_per_trace.mean()

    def qk_reg_loss(self) -> torch.Tensor:
        """
        L1 regularization for Q,K, in order to minimize the number of preconds and effects of actions.
        NOTE: we ignore setup init and goal actions (i.e., only apply it to the domain actions).
        """
        W = self.model._W
        Q = W[:, :, 0]
        K = W[:, :, 1]

        # mask (P,A) for domain actions
        m = self._is_domain[None, :].expand(self.num_predicates, self.num_actions)

        Qd = Q[m]
        Kd = K[m]
        return Qd.abs().mean() + Kd.abs().mean()

    def entropy_reg_loss(self):
        """
        Calculates the entropy regularization term, according to self._gamma.
        If self._gamma=0, no entropy regularization is used.

        It also returns the weight entropy (without the reg_coeff factor), to use for logging.
        """
        # Each weight w can be seen as a Bernoulli distribution, where w would be the mean
        # Therefore, we calculate the entropy of each Bernoulli distribution and take the mean across all weights
        entropy_loss = -torch.distributions.Bernoulli(probs=self.model._W).entropy().mean()

        # Regularization coefficient is linearly annealed from gamma to -gamma over the training steps
        # <Actually, we obtain better results by annealing coeff from gamma to 0, instead of gamma to -gamma>
        # reg_coeff = self._gamma*(1 - 2*(self.global_step / (self.trainer.max_steps-1))) # gamma to -gamma
        # reg_coeff = self._gamma*(1 - (self.global_step / (self.trainer.max_steps-1))) # gamma to 0
        reg_coeff = -self._gamma*(self.global_step / (self.trainer.max_steps-1)) # 0 to -gamma

        return reg_coeff*entropy_loss, -entropy_loss

    def configure_optimizers(self):
        """
        We use the Adam optimizer with the specified learning rate.
        """
        optimizer = torch.optim.RAdam(self.parameters(), lr=self._lr)
        return optimizer
    
    def forward(self, T:torch.Tensor, Y:torch.Tensor, padding_mask:torch.Tensor) -> torch.Tensor:
        """
        Forward pass for a batch of traces T, where the first dimension is the batch dimension.
        Calls the forward method of the PropositionalTransformer instance.

        NOTE: we use Y so that actions do not attend to previous invalid actions in the trace.
              For test, we know that traces are either valid or invalid (so only the last action is invalid), and not mixed,
              so Y is not "cheating", i.e., it is not used for prediction.
        """
        return self.model(T, Y, padding_mask)

    def optimizer_step(self, *args, **kwargs):
        """
        We override the optimizer_step method to clamp the weights to [0, 1] after each optimizer step.
        """
        # Let Lightning do the optimizer step
        super().optimizer_step(*args, **kwargs)

        # Clamp the weights to [0+self._weight_clip, 1-self._weight_clip] after each optimizer step
        with torch.no_grad():
            for param in self.parameters():
                param.clamp_(0.0+self._weight_clip, 1.0-self._weight_clip)
                
    
    def training_step(self, batch, batch_idx):
        """
        Training step for a batch of traces.
        """
        # T: tensor corresponding to a batch of traces (tensors) of shape (B, N), y: label tensor of shape (B, N), 
        # padding_mask: tensor of shape (B, N) containing 1 for elements in each x and 0 for padded elements, lengths: list of lengths of each trace
        T, Y, padding_mask, lengths = batch

        # Obtain the model predictions for the batch of traces
        output = self.forward(T, Y, padding_mask)

        device = T.device
        num_actions = self.num_actions

        # We obtain masks encoding the positions of the domain actions and of the goal actions in each trace
        # Init actions and padded actions are ignored

        # > domain actions
        domain_mask = self._is_domain[T] & padding_mask

        # > goal actions
        goal_mask = self._is_goal[T] & padding_mask

        # We assign a different bce_weight to domain and goal actions
        goal_bce_weight = 0.5
        term_1_weight = torch.where(goal_mask, goal_bce_weight, self._bce_weight)
        term_0_weight = 1-term_1_weight

        # OLD
        # is_init = torch.zeros(num_actions, dtype=torch.bool, device=device)
        # is_init[self.idxs_init_actions] = True

        # # num_predicted_elems = (padding_mask & (~is_init[T])).sum().item()
        # num_predicted_elems_each_trace = (padding_mask & (~is_init[T])).sum(axis=1) # We now obtain the number of predicted element for each trace

        # Compute Focal Loss between the model predictions and the labels
        pred_loss = self.focal_loss(output, Y, domain_mask, goal_mask, term_1_weight=term_1_weight, term_0_weight=term_0_weight)

        # <Entropy regularization>
        weight_entropy_reg_term, weight_entropy = self.entropy_reg_loss()

        # <QK regularization>
        _qk_reg_val = self.qk_reg_loss()
        qk_reg_term = self._qk_reg_coeff * _qk_reg_val

        # Total loss is a weighted sum of the BCE loss and the regularization losses
        total_loss = pred_loss + weight_entropy_reg_term + qk_reg_term

        # Also print the loss to the terminal
        if self.global_step % self._log_every_n_steps == 0:
            print("> Pred loss:", pred_loss.item())

        # Logging to tensorboard
        if self.logger is not None and self.global_step % self._log_every_n_steps == 0:
            # I tried self.log() but it does not work and I don't know why
            self.logger.experiment.add_scalar("pred_loss", pred_loss.item(), self.global_step)
            self.logger.experiment.add_scalar("weight_entropy", weight_entropy.item(), self.global_step)
            self.logger.experiment.add_scalar("total_loss", total_loss.item(), self.global_step)

            self.logger.experiment.add_scalar("mean W", self.W.mean().item(), self.global_step)
            self.logger.experiment.add_scalar("min W", self.W.min().item(), self.global_step)
            self.logger.experiment.add_scalar("max W", self.W.max().item(), self.global_step)
            # Number of W weights that are between 0.4 and 0.6
            perc_uncertain_weights = ((self.W > 0.4) & (self.W < 0.6)).sum().item() / self.W.numel()
            self.logger.experiment.add_scalar("perc uncertain W", perc_uncertain_weights, self.global_step)

            self.logger.experiment.add_scalar("qk_reg_term", _qk_reg_val.item(), self.global_step) # Without multiplying by self._qk_reg_coeff

        return total_loss
    
    @staticmethod
    def _get_val_and_test_metrics(T, lengths, output, Y):
        """
        Processes the traces, labels and predictions and computes the metrics used for validation and test.
        First, the output is rounded to binary (0 or 1) values, to account for approximation errors due to float32 
        operations (e.g., 0.9999... -> 1.0)

        NOTE: we ensure that tensors are moved onto the CPU before returning them as part of the return dict
        """
        # We convert to int32 binary values (0 or 1), since the output is float32
        output_bin = torch.round(output).to(torch.int32).cpu()

        # Move tensors to CPU
        T_cpu = T.cpu()
        Y_cpu = Y.cpu()

        # Unpad T, output and Y, and make them into a list
        unpadded_T = [t[:l] for t, l in zip(T_cpu.unbind(0), lengths)]
        unpadded_output = [o[:l] for o, l in zip(output_bin.unbind(0), lengths)]
        unpadded_Y = [y[:l] for y, l in zip(Y_cpu.unbind(0), lengths)]

        # Get the last <unpadded> value of each Y, which is the label for the trace (0 for valid traces, 1 for invalid traces)
        Y_last = [int(y[-1].item()) for y in unpadded_Y]

        # Check if the model predictions match the labels
        # We only consider the prediction correct if the transformer correctly predicts the applicability for EACH action in the trace
        correct = [torch.equal(o, y) for o, y in zip(unpadded_output, unpadded_Y)]

        # Calculate the number of correct actions across all traces. We also store the number of actions in the batch, in order to later normalize
        # this quantity
        correct_actions = sum((o == y).sum().item() for o, y in zip(unpadded_output, unpadded_Y))
        num_actions = sum(len(y) for y in unpadded_Y)

        return {'traces':unpadded_T, 'labels':Y_last, 'predictions':unpadded_output, 'correct':correct, 'correct_actions':correct_actions, 'num_actions':num_actions}

    def on_validation_model_eval(self):
        """
        Called before each validation starts. We save the weights and quantize them for validation. They will be later restored in validation_epoch_end().
        """
        self._weights_backup = self.model._W.clone().detach() # Backup unquantized weights
        with torch.no_grad():
            self.model._W.data.copy_((self.model._W.data >= 0.5).to(torch.float32)) # We do not use self.quantize_weights because, in that case, the parameter will be substituted
                                                                                    # and, after validation, the weights will no longer be trained. We need to change the tensor parameter data in-place
    
    def on_validation_model_train(self):
        """
        Called after validation ends. We restore the (unquantized) weights.
        """
        self.model._W.data.copy_(self._weights_backup)
        del self._weights_backup

    def on_validation_epoch_start(self):
        """
        Called before validation. We set counters for computing the mean accuracy.
        """
        self._val_hits = 0 # Num correct samples
        self._val_total = 0 # Num total samples

        self._val_correct_actions = 0 # Used for calculating the val accuracy per action
        self._val_num_actions = 0

    def validation_step(self, batch, batch_idx):
        """
        Validation step for a batch of traces.
        """
        T, Y, padding_mask, lengths = batch

        # Compute predictions
        output = self.forward(T, Y, padding_mask)
        val_metrics = LitPropositionalTransformer._get_val_and_test_metrics(T, lengths, output, Y)

        # Accumulate accuracy components
        # Expecting val_metrics['correct'] to be a list[bool] per sample in the batch
        correct_list = val_metrics["correct"]
        self._val_hits  += int(sum(bool(c) for c in correct_list))
        self._val_total += int(len(correct_list))

        # Accumulate accuracy per action
        self._val_correct_actions += val_metrics["correct_actions"]
        self._val_num_actions += val_metrics["num_actions"]

    def on_validation_epoch_end(self):
        """
        Log the validation accuracy and save the best unquantized weights.
        (De-quantization is handled in on_validation_model_train.)
        """
        accuracy = (self._val_hits / self._val_total) if self._val_total else 0.0
        accuracy_per_action = (self._val_correct_actions / self._val_num_actions) if self._val_num_actions else 0.0

        # Log against training step on TensorBoard
        if self.logger is not None and hasattr(self.logger, "experiment"):
            self.logger.experiment.add_scalar("val_accuracy", accuracy, self.global_step)
            self.logger.experiment.add_scalar("val_accuracy_per_action", accuracy_per_action, self.global_step)

        # We use either the accuracy per trace or per action depending on the value of self._ckpt
        curr_accuracy = accuracy if self._ckpt == 't' else accuracy_per_action

        if curr_accuracy > self._best_val_acc:
            self._best_val_acc = curr_accuracy
            self._best_val_W = self._weights_backup.clone()

            # Perfect accuracy, we stop training early
            if self._val_total and self._val_hits == self._val_total:
                self.trainer.should_stop = True

    def predict_step(self, batch, batch_idx):
        """
        Predict step for a batch of traces.
        Calls the forward method of the PropositionalTransformer instance.
        """
        # T: tensor corresponding to a batch of traces (tensors) of shape (B, N), y: label tensor of shape (B, N), 
        # padding_mask: tensor of shape (B, N) containing 1 for elements in each x and 0 for padded elements, lengths: list of lengths of each trace
        T, Y, padding_mask, lengths = batch # T: tensor corresponding to a batch of traces (tensors) of shape (B, N), y: label tensor of shape (B, N), lengths: list of lengths of each trace
        
        # Compute predictions
        output = self.forward(T, Y, padding_mask)
        test_metrics = LitPropositionalTransformer._get_val_and_test_metrics(T, lengths, output, Y)

        return test_metrics

    def predict_epoch_end(self, outputs: list[dict], dataset_name: str) -> dict:
        """
        Aggregates the outputs of the predict_step across all samples.
        We transform from tensors to list/scalars to make it easier to work with the results.
        """
        agg_T = [t.tolist() for d in outputs for t in d['traces']]
        agg_Y = [y for d in outputs for y in d['labels']]
        agg_P = [p.tolist() for d in outputs for p in d['predictions']]
        agg_C = [c for d in outputs for c in d['correct']]
        accuracy = sum(agg_C) / len(agg_C) if agg_C else 0.0 # Calculate accuracy as the proportion of correct predictions

        total_correct_actions = sum(d['correct_actions'] for d in outputs)
        total_num_actions = sum(d['num_actions'] for d in outputs)
        accuracy_per_action = total_correct_actions / total_num_actions
        
        # Log accuracy to tensorboard
        # Since we are in the predict_epoch_end method, we cannot use self.log()
        if self.logger is not None and hasattr(self.logger, "experiment"):
            self.logger.experiment.add_scalar(f"{dataset_name}/accuracy", accuracy, 0)
            self.logger.experiment.add_scalar(f"{dataset_name}/accuracy_per_action", accuracy_per_action, 0)

        return {'accuracy': accuracy, 'accuracy_per_action': accuracy_per_action, 'traces': agg_T, 'labels': agg_Y, 'predictions': agg_P, 'correct': agg_C}
    
    def load_best_val_W(self):
        """
        We set self.model.W to the weights with the best val accuracy (given by self._best_val_W). If None (because no validation epoch has been done),
        then we do nothing (i.e., we use the current self.model.W, corresponding to the last training step).
        """
        if self._best_val_W is not None:
            self.model._W.data.copy_(self._best_val_W)