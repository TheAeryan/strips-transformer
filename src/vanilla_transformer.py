"""
> vanilla_transformer.py

Vanilla transformer implementation, to use as a baseline for comparing against our STRIPS Transformer.
"""

from __future__ import annotations

import math
from typing import Optional, Literal, Tuple
from pathlib import Path
import yaml
from yaml import CDumper as Dumper # For fast YAML dataset dumping
from yaml import CLoader as Loader # For fast YAML dataset loading

import torch
import torch.nn as nn
import torch.nn.functional as F
import lightning.pytorch as pl


# ----------------------------
# Normalization layers
# ----------------------------

class RMSNorm(nn.Module):
    """RMSNorm (no mean centering)."""
    def __init__(self, d_model: int, eps: float = 1e-8):
        super().__init__()
        self.eps = eps
        self.weight = nn.Parameter(torch.ones(d_model))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        rms = x.pow(2).mean(dim=-1, keepdim=True).add(self.eps).sqrt()
        return (x / rms) * self.weight


def make_norm(norm_type: Literal["layernorm", "rmsnorm"], d_model: int, eps: float = 1e-5) -> nn.Module:
    if norm_type == "layernorm":
        return nn.LayerNorm(d_model, eps=eps)
    if norm_type == "rmsnorm":
        return RMSNorm(d_model, eps=eps)
    raise ValueError(f"Unknown norm_type: {norm_type}")


# ----------------------------
# Positional encodings
# ----------------------------

class SinusoidalPositionalEncoding(nn.Module):
    """Sinusoidal positional encoding (Attention is All You Need)."""
    def __init__(self, d_model: int, max_len: int = 4096):
        super().__init__()
        pe = torch.zeros(max_len, d_model, dtype=torch.float32)
        position = torch.arange(0, max_len, dtype=torch.float32).unsqueeze(1)
        div_term = torch.exp(
            torch.arange(0, d_model, 2, dtype=torch.float32) * (-math.log(10000.0) / d_model)
        )
        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term)
        self.register_buffer("pe", pe, persistent=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        L = x.size(1)
        if L > self.pe.size(0):
            raise ValueError(f"Sequence length {L} exceeds sinusoidal max_len {self.pe.size(0)}.")
        return x + self.pe[:L].unsqueeze(0).to(dtype=x.dtype, device=x.device)


class RotaryEmbedding(nn.Module):
    """Rotary Position Embedding (RoPE)."""
    def __init__(self, head_dim: int, max_len: int = 4096, base: float = 10000.0):
        super().__init__()
        if head_dim % 2 != 0:
            raise ValueError("RoPE requires an even head_dim.")
        inv_freq = 1.0 / (base ** (torch.arange(0, head_dim, 2, dtype=torch.float32) / head_dim))
        self.register_buffer("inv_freq", inv_freq, persistent=False)
        self.max_len = max_len
        self.head_dim = head_dim

        t = torch.arange(max_len, dtype=torch.float32)
        freqs = torch.einsum("i,j->ij", t, self.inv_freq)
        cos = freqs.cos()
        sin = freqs.sin()
        cos = torch.repeat_interleave(cos, repeats=2, dim=-1)
        sin = torch.repeat_interleave(sin, repeats=2, dim=-1)
        self.register_buffer("cos_cached", cos, persistent=False)
        self.register_buffer("sin_cached", sin, persistent=False)

    @staticmethod
    def _rotate_half(x: torch.Tensor) -> torch.Tensor:
        x_even = x[..., 0::2]
        x_odd = x[..., 1::2]
        return torch.stack((-x_odd, x_even), dim=-1).reshape_as(x)

    def apply_rotary(self, q: torch.Tensor, k: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        L = q.size(2)
        if L > self.max_len:
            raise ValueError(f"Sequence length {L} exceeds RoPE max_len {self.max_len}.")
        cos = self.cos_cached[:L].to(device=q.device, dtype=q.dtype).view(1, 1, L, self.head_dim)
        sin = self.sin_cached[:L].to(device=q.device, dtype=q.dtype).view(1, 1, L, self.head_dim)
        q_rot = (q * cos) + (self._rotate_half(q) * sin)
        k_rot = (k * cos) + (self._rotate_half(k) * sin)
        return q_rot, k_rot


# ----------------------------
# Attention (softmax or stick-breaking)
# ----------------------------

def stick_breaking_weights(S: torch.Tensor) -> torch.Tensor:
    """
    Stick-breaking transformation of per-query scores in [0,1] to attention weights.

    S: (B, H, Lq, Lk) in [0,1], already masked so disallowed keys have S=0.
    """
    S = S.clamp(0.0, 1.0 - 1e-6)
    log_terms = torch.log1p(-S.flip(-1))
    log_suffix_incl = torch.cumsum(log_terms, dim=-1)
    suffix_prod_incl = torch.exp(log_suffix_incl).flip(-1)

    pad_ones = torch.ones_like(suffix_prod_incl[..., :1])
    suffix_prod_excl = torch.cat([suffix_prod_incl[..., 1:], pad_ones], dim=-1)

    return S * suffix_prod_excl


class MultiheadSelfAttention(nn.Module):
    def __init__(
        self,
        d_model: int,
        n_heads: int,
        attn_dropout: float = 0.0,
        out_dropout: float = 0.0,
        attention_type: Literal["softmax", "stick_breaking"] = "softmax",
        use_rope: bool = False,
        rope_max_len: int = 4096,
        rope_base: float = 10000.0,
    ):
        super().__init__()
        if d_model % n_heads != 0:
            raise ValueError("d_model must be divisible by n_heads.")
        self.d_model = d_model
        self.n_heads = n_heads
        self.head_dim = d_model // n_heads
        self.scale = 1.0 / math.sqrt(self.head_dim)

        self.attention_type = attention_type

        self.qkv = nn.Linear(d_model, 3 * d_model, bias=True)
        self.out_proj = nn.Linear(d_model, d_model, bias=True)

        self.attn_drop = nn.Dropout(attn_dropout)
        self.out_drop = nn.Dropout(out_dropout)

        self.use_rope = use_rope
        self.rope = RotaryEmbedding(self.head_dim, max_len=rope_max_len, base=rope_base) if use_rope else None

    def _strict_past_allowed_mask(self, L: int, device: torch.device) -> torch.Tensor:
        # True where attention is allowed: strictly to the past (j < i). Diagonal is NOT allowed.
        return torch.tril(torch.ones(L, L, dtype=torch.bool, device=device), diagonal=-1)

    def forward(
        self,
        x: torch.Tensor,                          # (B, L, d_model)
        padding_mask: Optional[torch.Tensor] = None,  # (B, L) True=real token, False=pad
        y_key_mask: Optional[torch.Tensor] = None,    # (B, L) with 1=invalid key to mask, 0=ok
    ) -> torch.Tensor:
        B, L, _ = x.shape

        qkv = self.qkv(x)  # (B, L, 3*d_model)
        q, k, v = qkv.chunk(3, dim=-1)

        # (B, H, L, head_dim)
        q = q.view(B, L, self.n_heads, self.head_dim).transpose(1, 2)
        k = k.view(B, L, self.n_heads, self.head_dim).transpose(1, 2)
        v = v.view(B, L, self.n_heads, self.head_dim).transpose(1, 2)

        if self.use_rope:
            q, k = self.rope.apply_rotary(q, k)

        scores = torch.matmul(q, k.transpose(-2, -1)) * self.scale  # (B, H, L, L)

        # Strict past masking (no self-attend)
        allowed = self._strict_past_allowed_mask(L, device=x.device)
        scores = scores.masked_fill((~allowed).view(1, 1, L, L), float("-inf"))

        # Key padding mask
        if padding_mask is not None:
            bad_keys = (~padding_mask).view(B, 1, 1, L)
            scores = scores.masked_fill(bad_keys, float("-inf"))

        # Optional: mask invalid keys (Y==1)
        if y_key_mask is not None:
            # NOTE: y_key_mask may be float32 (0.0/1.0) in your pipeline; this still works.
            bad_keys = (y_key_mask == 1).view(B, 1, 1, L)
            scores = scores.masked_fill(bad_keys, float("-inf"))

        if self.attention_type == "softmax":
            # BUG AVOIDANCE: with strict-past, row i=0 has all -inf -> softmax would NaN.
            all_masked = ~torch.isfinite(scores).any(dim=-1, keepdim=True)  # (B, H, L, 1)
            scores_safe = torch.where(all_masked, torch.zeros_like(scores), scores)
            attn = F.softmax(scores_safe, dim=-1)
            attn = torch.where(all_masked, torch.zeros_like(attn), attn)
            attn = self.attn_drop(attn)

        elif self.attention_type == "stick_breaking":
            # Convert logits -> [0,1], masked positions become 0.
            S = torch.sigmoid(scores)  # sigmoid(-inf)=0
            S = torch.where(torch.isfinite(scores), S, torch.zeros_like(S))
            attn = stick_breaking_weights(S)
            attn = self.attn_drop(attn)

        else:
            raise ValueError(f"Unknown attention_type: {self.attention_type}")

        out = torch.matmul(attn, v)  # (B, H, L, head_dim)
        out = out.transpose(1, 2).contiguous().view(B, L, self.d_model)
        out = self.out_proj(out)
        out = self.out_drop(out)
        return out


# ----------------------------
# Transformer block
# ----------------------------

class TransformerBlock(nn.Module):
    def __init__(
        self,
        d_model: int,
        n_heads: int,
        d_ff: int,
        dropout: float,
        attn_dropout: float,
        activation: Literal["gelu", "relu", "silu"] = "gelu",
        norm_type: Literal["layernorm", "rmsnorm"] = "layernorm",
        pre_norm: bool = True,
        attention_type: Literal["softmax", "stick_breaking"] = "softmax",
        use_rope: bool = False,
        rope_max_len: int = 4096,
        rope_base: float = 10000.0,
    ):
        super().__init__()
        self.pre_norm = pre_norm
        self.norm1 = make_norm(norm_type, d_model)
        self.norm2 = make_norm(norm_type, d_model)

        self.attn = MultiheadSelfAttention(
            d_model=d_model,
            n_heads=n_heads,
            attn_dropout=attn_dropout,
            out_dropout=dropout,
            attention_type=attention_type,
            use_rope=use_rope,
            rope_max_len=rope_max_len,
            rope_base=rope_base,
        )

        act = nn.GELU() if activation == "gelu" else (nn.ReLU() if activation == "relu" else nn.SiLU())
        self.ff = nn.Sequential(
            nn.Linear(d_model, d_ff),
            act,
            nn.Dropout(dropout),
            nn.Linear(d_ff, d_model),
            nn.Dropout(dropout),
        )

    def forward(
        self,
        x: torch.Tensor,                           # (B, L, d_model)
        padding_mask: Optional[torch.Tensor] = None,  # (B, L) True=token, False=pad
        y_key_mask: Optional[torch.Tensor] = None,    # (B, L) 1=invalid key to mask
    ) -> torch.Tensor:
        if self.pre_norm:
            x = x + self.attn(self.norm1(x), padding_mask=padding_mask, y_key_mask=y_key_mask)
            x = x + self.ff(self.norm2(x))
            return x
        x = self.norm1(x + self.attn(x, padding_mask=padding_mask, y_key_mask=y_key_mask))
        x = self.norm2(x + self.ff(x))
        return x


# ----------------------------
# VanillaTransformer (baseline)
# ----------------------------

class VanillaTransformer(nn.Module):
    """
    Standard transformer baseline for per-token binary classification.

    Output (like your PropositionalTransformer):
      App_masked: (B, L) float in [0,1]
        - Each position is P(class=1 | token), i.e., probability of "inapplicable"
        - Padded positions are set to padding_value
    """

    def __init__(
        self,
        vocab_size: int,
        d_model: int = 256,
        n_heads: int = 8,
        n_layers: int = 4,
        d_ff: int = 1024,
        dropout: float = 0.1,
        attn_dropout: float = 0.1,
        activation: Literal["gelu", "relu", "silu"] = "gelu",
        norm_type: Literal["layernorm", "rmsnorm"] = "layernorm",
        pre_norm: bool = True,
        max_len: int = 4096,
        positional_encoding: Literal["sinusoidal", "rope", "none"] = "sinusoidal",
        attention_aggregation: Literal["softmax", "stick_breaking"] = "softmax",
        rope_base: float = 10000.0,
        padding_value: float = 0.0,
        goal_action_idxs: Optional[list[int]] = None
    ):
        super().__init__()

        if positional_encoding == "rope" and (d_model // n_heads) % 2 != 0:
            raise ValueError("With RoPE, head_dim must be even. Choose d_model/n_heads even.")

        self.vocab_size = vocab_size
        self.d_model = d_model
        self.padding_value = float(padding_value)

        self.token_emb = nn.Embedding(vocab_size, d_model)
        self.emb_drop = nn.Dropout(dropout)

        self.positional_encoding = positional_encoding
        self.sin_pe = SinusoidalPositionalEncoding(d_model, max_len=max_len) if positional_encoding == "sinusoidal" else None
        self.use_rope = (positional_encoding == "rope")

        self.blocks = nn.ModuleList([
            TransformerBlock(
                d_model=d_model,
                n_heads=n_heads,
                d_ff=d_ff,
                dropout=dropout,
                attn_dropout=attn_dropout,
                activation=activation,
                norm_type=norm_type,
                pre_norm=pre_norm,
                attention_type=attention_aggregation,
                use_rope=self.use_rope,
                rope_max_len=max_len,
                rope_base=rope_base,
            )
            for _ in range(n_layers)
        ])

        self.final_norm = make_norm(norm_type, d_model) if pre_norm else nn.Identity()

        # Single logit per token -> sigmoid -> probability of class 1 ("inapplicable")
        self.classifier = nn.Linear(d_model, 1)

        # Keys that must be invisible to attention (goal actions)
        is_goal_key = torch.zeros(vocab_size, dtype=torch.bool)
        if goal_action_idxs:
            is_goal_key[torch.tensor(goal_action_idxs, dtype=torch.long)] = True
        self.register_buffer("_is_goal_key", is_goal_key)


    def forward(
        self,
        T: torch.Tensor,                        # (B, L)
        padding_mask: Optional[torch.Tensor],    # (B, L) bool
        Y: Optional[torch.Tensor] = None,        # (B, L) 0/1 optional (can be float)
    ) -> torch.Tensor:
        if T.dim() != 2:
            raise ValueError("T must be of shape (B, L).")
        if padding_mask is not None and padding_mask.shape != T.shape:
            raise ValueError("padding_mask must have the same shape as T.")
        if Y is not None and Y.shape != T.shape:
            raise ValueError("Y must have the same shape as T if provided.")

        x = self.token_emb(T.long())  # (B, L, d_model)
        x = x * math.sqrt(self.d_model)

        if self.positional_encoding == "sinusoidal":
            x = self.sin_pe(x)
        elif self.positional_encoding in {"rope", "none"}:
            pass
        else:
            raise ValueError(f"Unknown positional_encoding: {self.positional_encoding}")

        x = self.emb_drop(x)

        # --- Make goal actions invisible as keys ---
        # goal_key_mask: (B, L) True where token is a goal-action
        goal_key_mask = self._is_goal_key[T.long()]  # bool (B, L)

        # Combine with the existing key-masking (Y==1 invalid keys) if provided.
        if Y is None:
            y_key_mask = goal_key_mask.to(dtype=torch.int32)
        else:
            y_key_mask = (goal_key_mask | (Y == 1)).to(dtype=torch.int32)

        for blk in self.blocks:
            x = blk(x, padding_mask=padding_mask, y_key_mask=y_key_mask)

        x = self.final_norm(x)

        logits = self.classifier(x).squeeze(-1)      # (B, L)
        App = torch.sigmoid(logits)                  # (B, L) in [0,1] = P(class 1)

        if padding_mask is not None:
            App = App.masked_fill(~padding_mask, self.padding_value)

        return App
    
    @property
    def num_actions(self) -> int:
        return self.vocab_size


# ----------------------------
# LitVanillaTransformer
# ----------------------------

class LitVanillaTransformer(pl.LightningModule):
    """
    LightningModule wrapper for VanillaTransformer baseline.

    Differences vs LitPropositionalTransformer:
      - No weight quantization; we quantize outputs (>=0.5) for metrics.
      - Standard transformer "regularization" = AdamW weight_decay (L2-like).
      - Ignore init-actions and padded positions in the loss; also force output=0 on init actions.
      - YAML save/load of model + hyperparameters (state_dict).
    """

    def __init__(
        self,
        num_actions: int,
        idxs_init_actions: list[int],
        idxs_goal_actions: list[int],

        # model
        d_model: int = 256,
        n_heads: int = 8,
        n_layers: int = 4,
        d_ff: int = 1024,
        dropout: float = 0.1,
        attn_dropout: float = 0.1,
        activation: Literal["gelu", "relu", "silu"] = "gelu",
        norm_type: Literal["layernorm", "rmsnorm"] = "layernorm",
        pre_norm: bool = True,
        max_len: int = 4096,
        positional_encoding: Literal["sinusoidal", "rope", "none"] = "sinusoidal",
        attention_aggregation: Literal["softmax", "stick_breaking"] = "softmax",
        rope_base: float = 10000.0,
        padding_value: float = 0.0,

        # optimization / loss
        lr: float = 2e-4,
        weight_decay: float = 0.0,     # AdamW weight decay
        bce_weight: float = 0.5,
        goal_bce_weight: float = 0.5,
        focal_coeff: float = 0.0,

        # checkpoint / logging
        ckpt: Literal["t", "a"] = "t",
        log_every_n_steps: int = 0,
        verbose: bool = False,

        # init
        init_std: float = 0.02,
    ):
        super().__init__()

        # Store for YAML & Lightning
        self.save_hyperparameters()

        self._lr = lr
        self._weight_decay = weight_decay
        self._bce_weight = bce_weight
        self._goal_bce_weight = goal_bce_weight
        self._focal_coeff = focal_coeff
        self._ckpt = ckpt
        self._log_every_n_steps = log_every_n_steps
        self._verbose = verbose

        self.model = VanillaTransformer(
            vocab_size=num_actions,
            d_model=d_model,
            n_heads=n_heads,
            n_layers=n_layers,
            d_ff=d_ff,
            dropout=dropout,
            attn_dropout=attn_dropout,
            activation=activation,
            norm_type=norm_type,
            pre_norm=pre_norm,
            max_len=max_len,
            positional_encoding=positional_encoding,
            attention_aggregation=attention_aggregation,
            rope_base=rope_base,
            padding_value=padding_value,
            goal_action_idxs=idxs_goal_actions,
        )

        self.model.apply(lambda m: self._init_weights(m, std=init_std))

        self._best_val_acc = -1.0
        self._best_val_state_dict = None

        # ---- action-type masks ----
        is_domain = torch.ones(num_actions, dtype=torch.bool)
        if idxs_init_actions:
            is_domain[torch.tensor(idxs_init_actions, dtype=torch.long)] = False
        if idxs_goal_actions:
            is_domain[torch.tensor(idxs_goal_actions, dtype=torch.long)] = False
        self.register_buffer("_is_domain", is_domain)

        is_goal = torch.zeros(num_actions, dtype=torch.bool)
        if idxs_goal_actions:
            is_goal[torch.tensor(idxs_goal_actions, dtype=torch.long)] = True
        self.register_buffer("_is_goal", is_goal)

        is_init = torch.zeros(num_actions, dtype=torch.bool)
        if idxs_init_actions:
            is_init[torch.tensor(idxs_init_actions, dtype=torch.long)] = True
        self.register_buffer("_is_init", is_init)

    @property
    def num_actions(self) -> int:
        return self.model.num_actions
        
    # ----------------------------
    # Init helper
    # ----------------------------

    @staticmethod
    def _init_weights(m: nn.Module, std: float = 0.02):
        if isinstance(m, nn.Linear):
            nn.init.normal_(m.weight, mean=0.0, std=std)
            if m.bias is not None:
                nn.init.zeros_(m.bias)
        elif isinstance(m, nn.Embedding):
            nn.init.normal_(m.weight, mean=0.0, std=std)
        elif isinstance(m, nn.LayerNorm):
            nn.init.ones_(m.weight)
            nn.init.zeros_(m.bias)
        elif m.__class__.__name__ == "RMSNorm":
            if hasattr(m, "weight") and isinstance(m.weight, torch.nn.Parameter):
                nn.init.ones_(m.weight)

    # ----------------------------
    # Optimizer
    # ----------------------------

    def configure_optimizers(self):
        decay, no_decay = [], []
        for name, p in self.named_parameters():
            if not p.requires_grad:
                continue
            if p.dim() >= 2:
                decay.append(p)
            else:
                no_decay.append(p)

        optimizer = torch.optim.AdamW(
            [{"params": decay, "weight_decay": self._weight_decay},
            {"params": no_decay, "weight_decay": 0.0}],
            lr=self._lr,
        )
        return optimizer

    # ----------------------------
    # Forward
    # ----------------------------

    def forward(self, T: torch.Tensor, Y: torch.Tensor, padding_mask: torch.Tensor) -> torch.Tensor:
        App = self.model(T=T, padding_mask=padding_mask, Y=Y)  # (B, L) in [0,1]

        # Force init-actions to 0.0 (only on real tokens)
        init_pos = self._is_init[T.long()] & padding_mask
        App = App.masked_fill(init_pos, 0.0)

        return App

    # ----------------------------
    # Loss
    # ----------------------------

    def focal_loss(
        self,
        output: torch.Tensor,      # (B, L)
        target: torch.Tensor,      # (B, L)
        domain_mask: torch.Tensor, # (B, L)
        goal_mask: torch.Tensor,   # (B, L)
        term_1_weight: torch.Tensor,
        term_0_weight: torch.Tensor,
    ) -> torch.Tensor:
        eps = 1e-8

        term_1 = term_1_weight * (1 - output) ** self._focal_coeff * target * torch.log(output + eps)
        term_0 = term_0_weight * output ** self._focal_coeff * (1 - target) * torch.log(1 - output + eps)
        loss = -(term_1 + term_0)  # (B, L)

        dom_cnt = domain_mask.sum(dim=1)  # (B,)
        goal_cnt = goal_mask.sum(dim=1)   # (B,)

        w_dom  = 0.5 * domain_mask.to(loss.dtype) / dom_cnt.clamp_min(1).to(loss.dtype).unsqueeze(1)
        w_goal = 0.5 * goal_mask.to(loss.dtype)   / goal_cnt.clamp_min(1).to(loss.dtype).unsqueeze(1)
        w = w_dom + w_goal  # zeros for init + padding + everything outside domain/goal

        loss_per_trace = (loss * w).sum(dim=1)
        return loss_per_trace.mean()

    # ----------------------------
    # Training
    # ----------------------------

    def training_step(self, batch, batch_idx):
        T, Y, padding_mask, lengths = batch

        output = self.forward(T, Y, padding_mask)  # (B, L)

        # IMPORTANT BUGFIX: exclude init-actions explicitly from loss weighting
        # (domain_mask already does it if idxs_init_actions were removed from is_domain;
        #  but we also ensure they are not counted if someone passes inconsistent indices.)
        not_init = ~self._is_init[T.long()]

        domain_mask = self._is_domain[T.long()] & padding_mask & not_init
        goal_mask = self._is_goal[T.long()] & padding_mask & not_init

        term_1_weight = torch.where(goal_mask,
                                    torch.tensor(self._goal_bce_weight, device=T.device, dtype=output.dtype),
                                    torch.tensor(self._bce_weight, device=T.device, dtype=output.dtype))
        term_0_weight = 1.0 - term_1_weight

        pred_loss = self.focal_loss(
            output=output,
            target=Y,
            domain_mask=domain_mask,
            goal_mask=goal_mask,
            term_1_weight=term_1_weight,
            term_0_weight=term_0_weight,
        )

        total_loss = pred_loss

        if self._log_every_n_steps and (self.global_step % self._log_every_n_steps == 0):
            print("> Pred loss:", float(pred_loss.item()))
            if self.logger is not None and hasattr(self.logger, "experiment"):
                self.logger.experiment.add_scalar("pred_loss", float(pred_loss.item()), self.global_step)
                self.logger.experiment.add_scalar("total_loss", float(total_loss.item()), self.global_step)

        return total_loss

    # ----------------------------
    # Metrics
    # ----------------------------

    @staticmethod
    def _get_val_and_test_metrics(T, lengths, output, Y):
        # Quantize output probs -> {0,1} at 0.5
        output_bin = (output >= 0.5).to(torch.int32).cpu()

        T_cpu = T.cpu()
        Y_cpu = Y.cpu()

        unpadded_T = [t[:l] for t, l in zip(T_cpu.unbind(0), lengths)]
        unpadded_output = [o[:l] for o, l in zip(output_bin.unbind(0), lengths)]
        unpadded_Y = [y[:l] for y, l in zip(Y_cpu.unbind(0), lengths)]

        Y_last = [int(y[-1].item()) for y in unpadded_Y]
        correct = [torch.equal(o, y.to(torch.int32)) for o, y in zip(unpadded_output, unpadded_Y)]

        correct_actions = sum((o == y.to(torch.int32)).sum().item() for o, y in zip(unpadded_output, unpadded_Y))
        num_actions = sum(len(y) for y in unpadded_Y)

        return {
            "traces": unpadded_T,
            "labels": Y_last,
            "predictions": unpadded_output,
            "correct": correct,
            "correct_actions": correct_actions,
            "num_actions": num_actions,
        }

    # ----------------------------
    # Validation
    # ----------------------------

    def on_validation_epoch_start(self):
        self._val_hits = 0
        self._val_total = 0
        self._val_correct_actions = 0
        self._val_num_actions = 0

    def validation_step(self, batch, batch_idx):
        T, Y, padding_mask, lengths = batch
        output = self.forward(T, Y, padding_mask)

        val_metrics = LitVanillaTransformer._get_val_and_test_metrics(T, lengths, output, Y)

        correct_list = val_metrics["correct"]
        self._val_hits += int(sum(bool(c) for c in correct_list))
        self._val_total += int(len(correct_list))

        self._val_correct_actions += int(val_metrics["correct_actions"])
        self._val_num_actions += int(val_metrics["num_actions"])

    def on_validation_epoch_end(self):
        accuracy = (self._val_hits / self._val_total) if self._val_total else 0.0
        accuracy_per_action = (self._val_correct_actions / self._val_num_actions) if self._val_num_actions else 0.0

        if self.logger is not None and hasattr(self.logger, "experiment"):
            self.logger.experiment.add_scalar("val_accuracy", accuracy, self.global_step)
            self.logger.experiment.add_scalar("val_accuracy_per_action", accuracy_per_action, self.global_step)

        curr_accuracy = accuracy if self._ckpt == "t" else accuracy_per_action

        if curr_accuracy > self._best_val_acc:
            self._best_val_acc = curr_accuracy
            self._best_val_state_dict = {k: v.detach().cpu().clone() for k, v in self.model.state_dict().items()}

            if self._val_total and self._val_hits == self._val_total:
                self.trainer.should_stop = True

    def load_best_val_state(self):
        if self._best_val_state_dict is not None:
            self.model.load_state_dict(self._best_val_state_dict, strict=True)

    # ----------------------------
    # Predict
    # ----------------------------

    def predict_step(self, batch, batch_idx):
        T, Y, padding_mask, lengths = batch
        output = self.forward(T, Y, padding_mask)
        return LitVanillaTransformer._get_val_and_test_metrics(T, lengths, output, Y)

    def predict_epoch_end(self, outputs: list[dict], dataset_name: str) -> dict:
        agg_T = [t.tolist() for d in outputs for t in d["traces"]]
        agg_Y = [y for d in outputs for y in d["labels"]]
        agg_P = [p.tolist() for d in outputs for p in d["predictions"]]
        agg_C = [c for d in outputs for c in d["correct"]]

        accuracy = sum(agg_C) / len(agg_C) if agg_C else 0.0

        total_correct_actions = sum(d["correct_actions"] for d in outputs)
        total_num_actions = sum(d["num_actions"] for d in outputs)
        accuracy_per_action = total_correct_actions / total_num_actions if total_num_actions else 0.0

        if self.logger is not None and hasattr(self.logger, "experiment"):
            self.logger.experiment.add_scalar(f"{dataset_name}/accuracy", accuracy, 0)
            self.logger.experiment.add_scalar(f"{dataset_name}/accuracy_per_action", accuracy_per_action, 0)

        return {
            "accuracy": accuracy,
            "accuracy_per_action": accuracy_per_action,
            "traces": agg_T,
            "labels": agg_Y,
            "predictions": agg_P,
            "correct": agg_C,
        }

    # ----------------------------
    # YAML save/load
    # ----------------------------

    @staticmethod
    def _tensor_to_yaml_entry(t: torch.Tensor) -> dict:
        t_cpu = t.detach().cpu()
        return {
            "shape": list(t_cpu.shape),
            "dtype": str(t_cpu.dtype).replace("torch.", ""),
            "data": t_cpu.reshape(-1).tolist(),
        }

    @staticmethod
    def _yaml_entry_to_tensor(entry: dict) -> torch.Tensor:
        dtype_map = {
            "float32": torch.float32,
            "float": torch.float32,
            "float16": torch.float16,
            "bfloat16": torch.bfloat16,
            "int64": torch.int64,
            "int32": torch.int32,
            "int16": torch.int16,
            "int8": torch.int8,
            "uint8": torch.uint8,
            "bool": torch.bool,
        }
        dtype = dtype_map.get(entry["dtype"], None)
        if dtype is None:
            raise ValueError(f"Unsupported dtype in YAML: {entry['dtype']}")
        t = torch.tensor(entry["data"], dtype=dtype)
        return t.view(entry["shape"])

    def save_weights_to_yaml(self, filepath: Path):
        state_dict = self.model.state_dict()
        serial_sd = {k: self._tensor_to_yaml_entry(v) for k, v in state_dict.items()}

        # Save hparams exactly as Lightning stored them (plain dict)
        data = {
            "kind": "LitVanillaTransformer",
            "hparams": dict(self.hparams),
            "state_dict": serial_sd,
        }

        with open(filepath, "w") as f:
            yaml.dump(data, f, Dumper=Dumper, sort_keys=False)

    @classmethod
    def from_yaml(cls, filepath: Path) -> "LitVanillaTransformer":
        with open(filepath, "r") as f:
            data = yaml.load(f, Loader=Loader)

        hp = data["hparams"]
        module = cls(**hp)

        sd_entries = data["state_dict"]
        sd = {k: cls._yaml_entry_to_tensor(v) for k, v in sd_entries.items()}
        module.model.load_state_dict(sd, strict=True)

        return module
    
    @torch.no_grad()
    def _predict_goal_states_for_traces(self, traces: list[torch.Tensor], idxs_init_actions: list[int], idxs_goal_actions: list[int],
        max_actions_batch: int = 6500, device: Optional[torch.device] = None) -> Tuple[list[list[set]], list[list[int]]]:
        """
        For each trace t = [init..., a1, a2, ..., aN] (no goal tokens inside),
        computes states s0..sN where:
          s_k is the set of goal-action indices predicted APPLICABLE (label=0) after
          the prefix [init..., a1..a_k] (so s_0 is "before a1", s_N is "after aN").

        Returns:
          states_per_trace: list over traces; each element is [s0, s1, ..., sN]
          dom_actions_per_trace: list over traces; each element is [a1, ..., aN]
        """
        device = torch.device("cpu") if device is None else device

        init_set = set(int(x) for x in idxs_init_actions)
        goal_idxs = [int(g) for g in idxs_goal_actions]
        goal_len = len(goal_idxs)
        if goal_len == 0:
            raise ValueError("idxs_goal_actions is empty; cannot build goal-based states.")

        # Prepare per-trace init_len and domain-action sequences
        dom_actions_per_trace: list[list[int]] = []
        init_lens: list[int] = []

        for t in traces:
            if not isinstance(t, torch.Tensor):
                raise TypeError("Each element in traces must be a torch.Tensor.")
            t_cpu = t.detach().cpu().to(torch.long).tolist()

            init_len = 0
            while init_len < len(t_cpu) and (t_cpu[init_len] in init_set):
                init_len += 1

            # everything after init is considered domain actions (by contract)
            dom = t_cpu[init_len:]
            init_lens.append(init_len)
            dom_actions_per_trace.append(dom)

        # Allocate output container: states_per_trace[i] has length (len(dom)+1)
        states_per_trace: list[list[Optional[set]]] = [
            [None] * (len(dom_actions_per_trace[i]) + 1) for i in range(len(traces))
        ]

        # Build all query sequences: prefix + [goal_idxs...]
        # We group by total sequence length (no padding), then batch by max_actions_batch budget.
        goal_tail = torch.tensor(goal_idxs, dtype=torch.long)  # keep on CPU for assembly

        by_len: dict[int, list[Tuple[int, int, torch.Tensor]]] = {}
        # each entry: (trace_i, state_pos_k, seq_tensor_long_cpu)

        for i, t in enumerate(traces):
            t_cpu = t.detach().cpu().to(torch.long)
            init_len = init_lens[i]
            dom_len = len(dom_actions_per_trace[i])

            for k in range(dom_len + 1):
                prefix_len = init_len + k
                if prefix_len > t_cpu.numel():
                    raise ValueError("Computed prefix_len exceeds trace length; traces may be malformed.")
                seq = torch.cat([t_cpu[:prefix_len], goal_tail], dim=0)  # (prefix+G,)
                L = int(seq.numel())
                by_len.setdefault(L, []).append((i, k, seq))

        # Run inference length-bucketed, and within each bucket budgeted by max_actions_batch
        self.model.to(device)
        self.model.eval()

        for L, items in by_len.items():
            if L <= 0:
                continue
            batch_size = max(1, int(max_actions_batch) // int(L))

            for start in range(0, len(items), batch_size):
                chunk = items[start : start + batch_size]
                T = torch.stack([seq for (_i, _k, seq) in chunk], dim=0).to(device)  # (B, L)
                padding_mask = torch.ones_like(T, dtype=torch.bool, device=device)

                App = self.model(T=T, padding_mask=padding_mask, Y=None)  # (B, L), prob of inapplicable
                goal_probs = App[:, -goal_len:]  # (B, G)

                # applicable iff prob(inapplicable) < 0.5  -> label 0
                applicable = (goal_probs < 0.5).to(torch.bool)

                for r, (trace_i, state_k, _seq) in enumerate(chunk):
                    st = {goal_idxs[j] for j in range(goal_len) if bool(applicable[r, j].item())}
                    states_per_trace[trace_i][state_k] = st

        # Sanity check: all filled
        for i, st_list in enumerate(states_per_trace):
            for k, st in enumerate(st_list):
                if st is None:
                    raise RuntimeError(f"Missing predicted state for trace {i}, state {k}.")
        # Cast away Optional
        states_per_trace_final: list[list[set]] = [[st for st in st_list] for st_list in states_per_trace]  # type: ignore

        return states_per_trace_final, dom_actions_per_trace

    @torch.no_grad()
    def translate_weights_to_pddl(self, filepath: Path, traces: list[torch.Tensor], idxs_domain_actions: list[int], idxs_init_actions: list[int],
        idxs_goal_actions: list[int], idx_to_action_names: dict[int, str], max_actions_batch: int = 6500, precond_threshold: float = 0.95,
        domain_name: str = "learned_domain") -> None:
        """
        Translate the vanilla transformer into a propositional PDDL domain by:
          (1) predicting goal-action applicability for each trace prefix to obtain "states"
          (2) inferring action preconditions/effects over these states (predicates = goal-atoms)
          (3) writing the resulting domain to `filepath`.

        Notes:
          - A goal action g is treated as a predicate named idx_to_action_names[g] with "goal-" stripped.
          - A goal action is in a state iff it is predicted applicable (label=0, i.e., App<0.5).
          - Duplicate detection / GT parser is NOT used here; this is purely a translation from the model’s behavior.
        """
        domain_set = set(int(a) for a in idxs_domain_actions)
        goal_list = [int(g) for g in idxs_goal_actions]

        if not traces:
            raise ValueError("traces is empty.")
        if not goal_list:
            raise ValueError("idxs_goal_actions is empty.")
        if not domain_set:
            raise ValueError("idxs_domain_actions is empty.")

        # ---------------------------------------------------------------------
        # 1) Predict states for each trace (s0..sN) using goal-action applicability
        # ---------------------------------------------------------------------
        states_per_trace, dom_actions_per_trace = self._predict_goal_states_for_traces(
            traces=traces,
            idxs_init_actions=idxs_init_actions,
            idxs_goal_actions=idxs_goal_actions,
            max_actions_batch=max_actions_batch,
            device=next(self.parameters()).device if any(True for _ in self.parameters()) else None,
        )

        # ---------------------------------------------------------------------
        # 2) Infer preconditions and effects for each domain action
        # ---------------------------------------------------------------------
        # Effects decided by majority among {ADD, DEL, NONE}; ties -> NONE (conservative)

        # Precompute predicate names for goals
        def goal_idx_to_pred(g_idx: int) -> str:
            name = idx_to_action_names.get(int(g_idx), None)
            if name is None:
                raise KeyError(f"Goal idx {g_idx} not found in idx_to_action_names.")
            if name.startswith("goal-"):
                name = name[len("goal-") :]
            return name

        goal_pred_names = [goal_idx_to_pred(g) for g in goal_list]

        # Data structures
        occ_count: dict[int, int] = {}  # occurrences of action a
        precond_count: dict[int, dict[int, int]] = {}  # precond_count[a][g] = times g in pre-state
        eff_count: dict[int, dict[int, dict[str, int]]] = {}  # eff_count[a][g]["ADD"/"DEL"/"NONE"]

        for trace_states, trace_dom in zip(states_per_trace, dom_actions_per_trace):
            # trace_states has length len(trace_dom)+1
            if len(trace_states) != len(trace_dom) + 1:
                raise RuntimeError("State/trace length mismatch.")

            for i, a in enumerate(trace_dom):
                a = int(a)
                if a not in domain_set:
                    # By contract this should not happen, but we tolerate it.
                    continue

                s_before = trace_states[i]
                s_after = trace_states[i + 1]

                occ_count[a] = occ_count.get(a, 0) + 1
                precond_count.setdefault(a, {})
                eff_count.setdefault(a, {})
                for g in goal_list:
                    g = int(g)

                    # precondition evidence
                    precond_count[a][g] = precond_count[a].get(g, 0) + (1 if (g in s_before) else 0)

                    # effect evidence
                    eff_count[a].setdefault(g, {"ADD": 0, "DEL": 0, "NONE": 0})
                    before = (g in s_before)
                    after = (g in s_after)

                    if before and (not after):
                        eff_count[a][g]["DEL"] += 1
                    elif (not before) and after:
                        eff_count[a][g]["ADD"] += 1
                    else:
                        eff_count[a][g]["NONE"] += 1

        # Build final schemas
        action_schemas: dict[int, dict[str, list[str]]] = {}
        for a in sorted(domain_set):
            a = int(a)
            n = occ_count.get(a, 0)
            action_schemas[a] = {"pre": [], "add": [], "del": []}

            if n == 0:
                continue  # never observed -> empty pre/effects

            # Preconditions
            for g, pred_name in zip(goal_list, goal_pred_names):
                cnt = precond_count.get(a, {}).get(int(g), 0)
                if (cnt / n) >= precond_threshold:
                    action_schemas[a]["pre"].append(pred_name)

            # Effects (majority among ADD/DEL/NONE; ties => NONE)
            for g, pred_name in zip(goal_list, goal_pred_names):
                c = eff_count.get(a, {}).get(int(g), {"ADD": 0, "DEL": 0, "NONE": 0})
                add_c, del_c, none_c = c["ADD"], c["DEL"], c["NONE"]
                m = max(add_c, del_c, none_c)

                # tie handling -> NONE
                num_max = int((add_c == m) + (del_c == m) + (none_c == m))
                if num_max != 1:
                    continue

                if add_c == m and m > 0:
                    action_schemas[a]["add"].append(pred_name)
                elif del_c == m and m > 0:
                    action_schemas[a]["del"].append(pred_name)
                else:
                    pass

        # ---------------------------------------------------------------------
        # 3) Write PDDL
        # ---------------------------------------------------------------------
        # Predicates = all goal predicates (keep stable order, but you can sort if preferred)
        predicates = goal_pred_names

        def fmt_pred(p: str) -> str:
            return f"({p})"

        def fmt_not_pred(p: str) -> str:
            return f"(not ({p}))"

        pddl = []
        pddl.append(f"(define (domain {domain_name})\n")
        pddl.append(" (:predicates\n")
        for p in predicates:
            pddl.append(f"  {fmt_pred(p)}\n")
        pddl.append(" )\n\n")

        for a in sorted(domain_set):
            a_name = idx_to_action_names.get(int(a), f"a{int(a)}")

            pre = action_schemas[a]["pre"]
            add = action_schemas[a]["add"]
            dele = action_schemas[a]["del"]

            pddl.append(f" (:action {a_name}\n")
            pddl.append("  :parameters ()\n")

            # Preconditions
            if pre:
                pddl.append("  :precondition (and\n")
                for p in pre:
                    pddl.append(f"   {fmt_pred(p)}\n")
                pddl.append("  )\n")
            else:
                pddl.append("  :precondition (and)\n")

            # Effects
            pddl.append("  :effect (and")
            if add:
                pddl.append("\n")
                for p in add:
                    pddl.append(f"   {fmt_pred(p)}\n")
            if dele:
                if not add:
                    pddl.append("\n")
                for p in dele:
                    pddl.append(f"   {fmt_not_pred(p)}\n")
            pddl.append("  )\n")  # close effect
            pddl.append(" )\n\n")  # close action

        pddl.append(")\n")  # close domain

        filepath.parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, "w") as f:
            f.write("".join(pddl))