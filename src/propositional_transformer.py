"""
> propositional_transformer.py

This module implements all the functionality associated with the propositional (i.e., non-lifted) transformer, both in its discrete and continuous/trainable versions.
"""

from typing import Tuple, Optional
from pathlib import Path
import yaml
import torch
import math
import lightning.pytorch as pl

from src.constants_and_utils import FlowStyleList

class PropositionalTransformer(torch.nn.Module):
    def __init__(self, num_predicates:int, num_actions:int, verbose:bool):
        """
        Constructor for the PropositionalTransformer class.
        We set the shape of the weights W as (num_predicates, num_actions, 3), but they are not initialized until initialize_weights() is called.
        Optionally, the weights can be manually set with the W property, e.g., by loading from a YAML file using the LitPropositionalTransformer wrapper.
        """
        assert num_predicates > 0 and num_actions > 0, "num_predicates and num_actions must be positive integers."
          
        super(PropositionalTransformer, self).__init__()
        self._num_predicates = num_predicates
        self._num_actions = num_actions
        self.verbose = verbose

        # Weights must be later initialized with initialize_weights() or set with W property (e.g., by loading from a YAML file)
        self._W = None

    def initialize_weights(self, init_method:str):
        """
        Initializes the weights W as a tensor of shape (num_predicates, num_actions, 3) for Q, K, V matrices.
        :param init_method: Method for initializing the weights. Options are 'u' (weights are sampled from a uniform distribution between 0 and 1)
                            or 'c' (constant, all weights are 0.5)
        NOTE: tensor values are of type float32, not int32.
        """
        assert self._W is None, "Weights have already been initialized. Call initialize_weights() only once."
        assert init_method in {'u', 'c'}, "init_method must be one of 'u', 'c'."
        
        if init_method == 'u':
            tensor = torch.rand((self._num_predicates, self._num_actions, 3), dtype=torch.float32)  
            # tensor = torch.empty((self._num_predicates, self._num_actions, 3), dtype=torch.float32).uniform_(0.7-eps, 0.7+eps)
        elif init_method == 'c':
            tensor = torch.full((self._num_predicates, self._num_actions, 3), 0.5, dtype=torch.float32)

        self._W = torch.nn.Parameter(tensor, requires_grad=True) # Register as a parameter so that it can be updated during training

    @property
    def num_predicates(self) -> int:
        return self._num_predicates
    
    @property
    def num_actions(self) -> int:
        return self._num_actions

    @property
    def W(self) -> Optional[torch.Tensor]:
        """
        We only return the data of the weights, but not the parameter itself.
        """
        return self._W.data if self._W is not None else None

    @W.setter
    def W(self, weights: torch.Tensor):
        """
        We should use this method instead of directly setting self._W as it handles both float32 and int32 weights and registers them as a parameter or buffer accordingly.
        """
        assert isinstance(weights, torch.Tensor)
        assert weights.dtype in {torch.float32, torch.int32}
        assert weights.shape == (self._num_predicates, self._num_actions, 3)

        if weights.dtype == torch.float32: # Load them as a model parameter so that they can be trained
            # Remove buffer if exists
            if '_W' in self._buffers:
                del self._buffers['_W']
            # Register as parameter
            self._W = torch.nn.Parameter(weights, requires_grad=True)
        else:  # Load them as a buffer since nn.parameters cannot be of type int32
            # Remove parameter if exists
            if '_W' in self._parameters:
                del self._parameters['_W']
            # Register as buffer
            self.register_buffer('_W', weights)

    @property
    def is_quantized(self) -> bool:
        """
        Returns True if the weights are quantized (0 or 1) (i.e., of type torch.int32), False otherwise.
        """
        assert self._W is not None, "Weights must be initialized before checking if they are quantized."
        return self._W.dtype == torch.int32

    def quantize_weights(self):
        """
        Converts real-valued (torch.float32) weights to integer (torch.int32) weights that either 0 or 1.
        Weights smaller than 0.5 are set to 0, and weights greater than or equal to 0.5 are set to 1.
        """
        assert self._W is not None, "Weights must be initialized."
        self.W = (self._W >= 0.5).to(torch.int32)  # Convert to int32, where values >= 0.5 become 1 and < 0.5 become 0
    
    def _QKV_projection(self, T: torch.LongTensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """
        T: (B, N)   batch of action‐indices
        W: (P, A, 3)   weights
        returns Q, K, V each of shape (B, P, N)
        """
        B, N = T.shape
        P, A, _ = self._W.shape

        # 1) expand W to (B, P, A, 3)
        W_exp = self._W.unsqueeze(0).expand(B, P, A, 3)

        # 2) build an index tensor of shape (B, P, N)
        idx = T.unsqueeze(1).expand(B, P, N)

        # 3) gather along the action‐axis (dim=2) → (B, P, N, 3)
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
        S_f = S.masked_fill(future_mask.unsqueeze(0).unsqueeze(0) == False, mask_value) # We mask each attention-head (and batch) separately (that's why we unsqueeze the mask)
        
        return S_f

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
        # suffix_prod_including_i = torch.exp(torch.cumsum(torch.log1p(-S_f.flip(-1)), dim=-1)).flip(-1) # Numerically stable version, but breaks for scores equal to 1, and does not work for int32
        # We "shift" suffix_prod_including_i to the left by one column, so that suffix_prod_exclusive[:,:,i] contains the product ONLY for columns to the right of i (excluding i)
        # To do this, we need to pad the last column with ones
        B, P, N, _ = S_f.shape
        pad = torch.ones((B, P, N, 1), dtype=S_f.dtype, requires_grad=False, device=S_f.device)
        suffix_prod_exclusive = torch.cat([suffix_prod_including_i[:, :, :, 1:], pad], dim=-1)

        S_fa = S_f * suffix_prod_exclusive
        
        return S_fa

    def _aggregate_values(self, S_fa:torch.Tensor, V:torch.Tensor) -> torch.Tensor:
        is_float = (V.dtype == torch.float32)

        # Batched matrix multiplication, where the first two dimensions (batch and predicate) act like batch dimensions
        # Matrix multiplication only works for float32, so we convert tensors to float32 before multiplying
        # if they are not already float32 (and then convert the result back to int32)
        App_p = (S_fa @ V.unsqueeze(-1)).squeeze(-1) if is_float else \
                (S_fa.to(torch.float32) @ V.to(torch.float32).unsqueeze(-1)).squeeze(-1).to(torch.int32)
        
        return App_p

    def _calculate_or(self, App_p:torch.Tensor) -> torch.Tensor:
        """
        Computes a continuous approximation of the logical OR operation. It works for both discrete and real values.
        """
        # Numerically-stable version of 1 - (1 - App_p).prod(dim=1) (but does not work for int32 or values equal to 1)
        # App = 1 - torch.exp(torch.log1p(-App_p).sum(dim=1))
        App = 1 - torch.prod(1 - App_p, dim=1) # This is the original formula, but it can lead to underflow for small values
        return App

    def forward(self, T:torch.Tensor, padding_mask:torch.Tensor) -> torch.Tensor:
        """
        Computes the forward pass for a batch of traces T, where the first dimension is the batch dimension.
        Given a tensor T of shape (num_traces, num_actions_in_traces) containing padded traces, it returns another tensor of the same shape,
        containing in each position if the corresponding action is applicable (0) or not (1).
        We return 0 for each position corresponding to a padded action (these positions should later be ignored).
        
        padding_mask: a tensor of the same shape as T, containing in each position a 1 (if the corresponding action in T is NOT padded),
                      or a 0, if the corresponding action is padded. After doing the forward pass for T and obtaining App,
                      we set the masked values (according to padding_mask) to padding_value (0), so that during training the gradient
                      does not "care" about the padded actions.
        """
        assert self._W is not None, "Weights must be initialized before calling the forward method."
        assert T.dim() == 2 and T.shape[1] > 0, "T must be a tensor of shape (num_traces, num_actions_in_traces)."
        assert T.shape == padding_mask.shape, "T and padding_mask must have the same shape"

        # We obtain the query Q, key K, and value V matrices for the traces in T
        # Each matrix is of shape (num_traces, num_predicates, len_traces), i.e., it represents the q/k/v value for each action t_i and attention head
        Q, K, V = self._QKV_projection(T)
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

        # <Stick-breaking attention>
        # Each action must attend to the closest (i.e., right-most) previous action that affects it.
        # For the discrete transformer, this is equivalent to obtaining the right-most index j* containing a 1 (i.e., argmax).
        # For the continuous transformer, we use a continuous approximation of argmax, where scores to the right are increased.
        # Both cases are implemented with stick-breaking attention.
        S_fa = self._stick_breaking_attention(S_f)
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
        App_masked = App_clamped.masked_fill(padding_mask == 0, padding_value)

        return App_masked

class LitPropositionalTransformer(pl.LightningModule):
    """
    A LightningModule wrapper for the Propositional Transformer.

    When training, we use float32 weights, which we then quantize to int32 for testing.
    """
    def __init__(self, num_predicates:int, num_actions:int, weight_init_method:Optional[str]=None, lr:float=0.001, gamma:float=1,
                 weight_clip:float=0, bce_weight:float=1, focal_coeff:float=0, log_every_n_steps:int=0, verbose=False):
        """
        Initializes a PropositionalTransformer instance with the given number of predicates and actions, using the specified weight initialization method.
        If weight_init_method is None, we do not initialize the weights and they must be set later (e.g., by loading from a YAML file).
        If instead we want to load the model weights from a YAML file, we should instead use the from_yaml method.
        """
        super(LitPropositionalTransformer, self).__init__()
        
        self._lr = lr
        self._gamma = gamma
        self._bce_weight = bce_weight # Weight for the negative samples (i.e., invalid actions) when calculating the weighted BCE loss
        self._weight_clip = weight_clip # Value for clipping weights (q,k,v values) to improve training stability. Weights are clipped to [0+eps,1-eps].
        self._focal_coeff = focal_coeff # Focal loss coefficient. If > 0, we use focal loss instead of BCE loss. By default, we do not use focal loss (i.e., default value is 0).
        self._log_every_n_steps = log_every_n_steps
        self._verbose = verbose
        
        self.model = PropositionalTransformer(num_predicates, num_actions, verbose)
        # Initialize the weights if a weight initialization method is provided
        if weight_init_method is not None:
            self.model.initialize_weights(weight_init_method)

    @property
    def num_actions(self) -> int:
        return self.model.num_actions
    
    @property
    def num_predicates(self) -> int:
        return self.model.num_predicates

    @property
    def W(self) -> torch.Tensor:
        return self.model.W
    
    @property
    def is_quantized(self) -> bool:
        """
        Returns True if the weights are quantized (0 or 1) (i.e., of type torch.int32), False otherwise.
        """
        return self.model.is_quantized

    def quantize_weights(self):
        """
        Converts real-valued (torch.float32) weights to integer (torch.int32) weights that either 0 or 1.
        Weights smaller than 0.5 are set to 0, and weights greater than or equal to 0.5 are set to 1.
        """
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
    
    @classmethod
    def from_yaml(cls, filepath:Path, lr:float=0.001, gamma:float=1, verbose=False):
        """
        Loads the weights of the transformer from a YAML file and sets self.model.W to the loaded weights.
        The loaded weights can be either int32 or float32, depending on the 'weights_dtype' field in the YAML file.
        """    
        with open(filepath, 'r') as file:
            data = yaml.safe_load(file)

        # Load info from the YAML file
        num_actions = data['num_actions']
        num_predicates = data['num_predicates']
        weights_dtype = torch.int32 if data['weights_dtype'] == 'int' else torch.float32
        # We set requires_grad=True to allow resuming training, in case we support that in the future
        weights = torch.tensor(data['weights'], dtype=weights_dtype, requires_grad=(weights_dtype==torch.float32))     
        assert weights.dim() == 3 and weights.shape[0] == data['num_predicates'] and weights.shape[1] == data['num_actions'] \
            and weights.shape[2] == 3, f"Loaded weights have shape {weights.shape}, expected ({data['num_predicates']}, {data['num_actions']}, 3)."
        
        # Initialize the model with the loaded info and weights
        transformer = cls(num_predicates, num_actions, None, lr, gamma, verbose)
        transformer.model.W = weights # Set the model weights to the loaded weights

        return transformer

    def save_weights_to_yaml(self, filepath:Path, quantize:bool=False):
        """
        Saves the weights of the transformer to a YAML file. We assume the file does not exist and create it.
        If quantize is True, we quantize the weights to int32 (0 or 1 values) before saving them.
        """
        if quantize:
            self.quantize_weights()
        
        # We represent weights using yaml.Sequence so that they are serialized as a list in the YAML file (i.e., [...] instead of ---)
        weights = self.model.W.tolist()
        weights = [[FlowStyleList(a) for a in p] for p in weights] # We use FlowStyleList so that q,k,v are output like [...] instead of - ...

        data = {
            'num_predicates': self.model.num_predicates,
            'num_actions': self.model.num_actions,
            'weights_dtype': 'float' if self.model.W.dtype == torch.float32 else 'int',
            'weights': weights
        }

        with open(filepath, 'w') as file:
            yaml.dump(data, file, default_flow_style=False, sort_keys=False) # default_flow_style=False for human-readable YAML format

    def save_weights_as_pddl(self, filepath:Path, action_names:Optional[list]=None, domain_name:str='learned_domain'):
        """
        Translates the (quantized) weights of the transformer into a PDDL domain, and then saves it to a file.
        For now, the PDDL domain is propositiona, i.e., without variables.
        For the actions, we use the names in action_names if provided, otherwise we use "a1, a2, a3..." as default names.
        """      
        predicates = [f"p{i+1}" for i in range(self.model.num_predicates)]
        actions = action_names if action_names is not None else [f"a{i+1}" for i in range(self.model.num_actions)]

        pddl_domain = f"(define (domain {domain_name})\n\n" # Domain header

        pddl_domain += " (:predicates\n \t" + "\n \t".join(f"({p})" for p in predicates) + "\n )\n\n" # Predicates section

        # Action schemas -> preconditions and effects are obtained from self.model.W
        for a_i, action_name in enumerate(actions):
            # We obtain a list with the predicates in the precondition, add effects and delete effects
            preconditions = [p_name for p_i, p_name in enumerate(predicates) if self.model.W[p_i, a_i, 0] >= 0.5] # Precondition is true if W[p_i, a_i, 0] >= 0.5
            # The effect is present if W[p_i, a_i, 1] >= 0.5, and is true if W[p_i, a_i, 2] < 0.5 (add effect) or false if W[p_i, a_i, 2] >= 0.5 (delete effect)
            add_effects = [p_name for p_i, p_name in enumerate(predicates) if (self.model.W[p_i, a_i, 1] >= 0.5 and self.model.W[p_i, a_i, 2] < 0.5)]
            del_effects = [p_name for p_i, p_name in enumerate(predicates) if (self.model.W[p_i, a_i, 1] >= 0.5 and self.model.W[p_i, a_i, 2] >= 0.5)]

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

    def focal_loss(self, output, target, lengths):
        """
        Focal loss. Variation of BCE loss that gives more weight to hard-to-classify examples.
        Additionally, we weight differently the classes 0 (valid) and 1 (invalid) by using the _bce_weight parameter.

        NOTE: the focal_loss for padded elements is 0, since both output and target are 0 for those positions.
              Therefore, we can calculate the focal_loss in parallel (as if there were no padded elements),
              and simply normalize by dividing it by the number of <unpadded> elements (instead of doing .mean(), which
              would normalize by the total number of elements.)
        """
        eps = 1e-8
        term_1_weight = self._bce_weight # Weight for the class/target 1
        term_0_weight = 1 - term_1_weight # Weight for the class/target 0

        # Term for target=1: α * (1-p)^γ * y * log(p)
        term_1 = term_1_weight * (1 - output) ** self._focal_coeff * target * torch.log(output + eps)

        # Term for target=0: (1-p)^γ_neg * (1-y) * log(1-p)
        term_0 = term_0_weight * output ** self._focal_coeff * (1 - target) * torch.log(1 - output + eps)

        loss = - (term_1 + term_0)

        # total number of unpadded elements across the batch
        # We do not use .mean() to aggregate the loss because, that way, we would consider the padded elements
        num_unpadded_elems = sum(lengths)

        # sum up all losses (zeros at padded positions) and divide by total valid elements
        return loss.sum() / num_unpadded_elems

    def configure_optimizers(self):
        """
        We use the Adam optimizer with the specified learning rate.
        """
        optimizer = torch.optim.RAdam(self.parameters(), lr=self._lr)   
        return optimizer
    
    def forward(self, T:torch.Tensor, padding_mask:torch.Tensor) -> torch.Tensor:
        """
        Forward pass for a batch of traces T, where the first dimension is the batch dimension.
        Calls the forward method of the PropositionalTransformer instance.
        """
        return self.model(T, padding_mask)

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
        output = self.forward(T, padding_mask)

        # Compute Focal Loss between the model predictions and the labels
        pred_loss = self.focal_loss(output, Y, lengths)

        # <Entropy regularization>
        # Each weight w can be seen as a Bernoulli distribution, where w would be the mean
        # Therefore, we calculate the entropy of each Bernoulli distribution and take the mean across all weights
        entropy_loss = -torch.distributions.Bernoulli(probs=self.model._W).entropy().mean()

        # Regularization coefficient is linearly annealed from gamma to -gamma over the training steps
        # <We obtain better results by annealing coeff from gamma to 0, instead of gamma to -gamma>
        # reg_coeff = self._gamma*(1 - 2*(self.global_step / (self.trainer.max_steps-1))) # gamma to -gamma
        reg_coeff = self._gamma*(1 - (self.global_step / (self.trainer.max_steps-1))) # gamma to 0


        # Total loss is a weighted sum of the BCE loss and the entropy loss
        total_loss = pred_loss + reg_coeff*entropy_loss

        # Also print the loss to the terminal
        if self.global_step % self._log_every_n_steps == 0:
            print("> Pred loss:", pred_loss.item())

        # Logging to tensorboard
        if self.logger is not None and self.global_step % self._log_every_n_steps == 0:
            # I tried self.log() but it does not work and I don't know why
            self.logger.experiment.add_scalar("pred_loss", pred_loss.item(), self.global_step)
            self.logger.experiment.add_scalar("weight_entropy", -entropy_loss.item(), self.global_step)
            self.logger.experiment.add_scalar("total_loss", total_loss.item(), self.global_step)

        return total_loss
    
    def predict_step(self, batch, batch_idx):
        """
        Predict step for a batch of traces.
        Calls the forward method of the PropositionalTransformer instance.
        """
        # T: tensor corresponding to a batch of traces (tensors) of shape (B, N), y: label tensor of shape (B, N), 
        # padding_mask: tensor of shape (B, N) containing 1 for elements in each x and 0 for padded elements, lengths: list of lengths of each trace
        T, Y, padding_mask, lengths = batch # T: tensor corresponding to a batch of traces (tensors) of shape (B, N), y: label tensor of shape (B, N), lengths: list of lengths of each trace
        
        # Compute predictions
        output = self.forward(T, padding_mask)

        # Unpad T, output and Y, and make them into a list
        unpadded_T = [t[:l] for t, l in zip(T.unbind(0), lengths)]
        unpadded_output = [o[:l] for o, l in zip(output.unbind(0), lengths)]
        unpadded_Y = [y[:l] for y, l in zip(Y.unbind(0), lengths)]

        # Get the last <unpadded> value of each Y, which is the label for the trace (0 for valid traces, 1 for invalid traces)
        Y_last = [int(y[-1].cpu().item()) for y in unpadded_Y]

        # Check if the model predictions match the labels
        # We only consider the prediction correct if the transformer correctly predicts the applicability for EACH action in the trace
        correct = [torch.equal(o, y) for o, y in zip(unpadded_output, unpadded_Y)]

        return {'traces':unpadded_T, 'labels':Y_last, 'predictions':unpadded_output, 'correct':correct}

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
        
        # Log accuracy to tensorboard
        # Since we are in the predict_epoch_end method, we cannot use self.log()
        if self.logger is not None and hasattr(self.logger, "experiment"):
            self.logger.experiment.add_scalar(f"{dataset_name}/accuracy", accuracy, 0)

        return {'accuracy': accuracy, 'traces': agg_T, 'labels': agg_Y, 'predictions': agg_P, 'correct': agg_C}