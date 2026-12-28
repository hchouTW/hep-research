"""Training side of the classifier trainer: the epoch loop, prediction, metrics and checkpoints (PyTorch).

  fit(model, batches, validation, loss, settings)   trains any model with any loss; no command-line namespace
  batch_loader           shuffled (inputs, targets, weights) batches with their own seeded generator;
                         several inputs and extra columns for the loss are possible
  predict                outputs of a model for arrays, as probabilities or raw
  classification_loss    signed-weight binary or softmax cross-entropy
  evaluate, working_points_val, working_points_test   weighted metrics with signed weights
  save_checkpoint, load_model   checkpoints of plain types and tensors, read with weights_only=True
"""
from __future__ import annotations

import contextlib
import copy
import math
import os
import random
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader, TensorDataset

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hep_losses import batch_weight_report, weighted_bce  # noqa: E402
from hep_metrics import (effective_entries, efficiency_with_uncertainty,  # noqa: E402
                         rejection_at_signal_efficiency, weighted_auc)
from training_models import build_model  # noqa: E402


class FitError(RuntimeError):
    """Training gave nothing to select: no finite validation value, or no batch."""


@dataclass(frozen=True)
class FitSettings:
    """What fit needs besides the model, the batches, the validation and the loss."""

    epochs: int
    learning_rate: float = 1e-3
    weight_decay: float = 1e-4
    grad_clip: float = 1.0  # largest gradient norm; 0 switches the clipping off
    precision: str = "fp32"  # fp32, bf16, or fp16 (CUDA only)
    device: str | torch.device = "cpu"
    n_classes: int | None = None  # with a number, targets are class indices and the net weight is checked per class
    validation_name: str = "val_loss_weighted"
    extra_columns: int = 0  # arrays per batch after the weights; the loss gets them, the model does not
    keep_best: bool = True  # leave the model with the weights of the best epoch, not of the last one


# ---------------------------------------------------------------- setup

def seed_everything(seed: int) -> dict:
    random.seed(seed)
    np.random.seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    return {"torch": seed, "numpy": seed, "python": seed}


def get_device(name: str) -> torch.device:
    if name != "auto":
        return torch.device(name)
    if torch.cuda.is_available():
        return torch.device("cuda")
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def autocast(device: torch.device, precision: str):
    if precision == "fp32":
        return contextlib.nullcontext()
    dtype = torch.bfloat16 if precision == "bf16" else torch.float16
    return torch.autocast(device_type=device.type, dtype=dtype)


# ---------------------------------------------------------------- training

def classification_loss(logits: torch.Tensor, targets: torch.Tensor, weights: torch.Tensor) -> torch.Tensor:
    """Signed-weight loss of a classifier: one logit gives binary cross-entropy, several give softmax cross-entropy."""
    logits = logits.float()
    if logits.shape[1] == 1:
        return weighted_bce(logits, targets, weights, norm="abs")
    per_event = torch.nn.functional.cross_entropy(logits, targets, reduction="none")
    return (weights * per_event).sum() / weights.abs().sum().clamp(min=torch.finfo(per_event.dtype).tiny)


def nonpositive_classes(targets: torch.Tensor, weights: torch.Tensor, n_classes: int) -> list[int]:
    """Classes present in the batch whose net weight is <= 0."""
    if n_classes == 2:
        report = batch_weight_report(targets, weights)
        sums = [report["background"]["sum_w"], report["signal"]["sum_w"]]
        present = [bool((targets == c).any()) for c in range(2)]
    else:
        sums = [float(weights[targets == c].sum()) for c in range(n_classes)]
        present = [bool((targets == c).any()) for c in range(n_classes)]
    return [c for c in range(n_classes) if present[c] and sums[c] <= 0]


def batch_loader(inputs, targets, weights, *, extra=(), batch_size: int, seed: int, num_workers: int = 0,
                 pin_memory: bool = False) -> DataLoader:
    """Shuffled batches (input, ..., targets, weights, extra, ...) from arrays; the order depends on the seed only.

    inputs: one array, or a tuple of arrays in the order of the model's arguments, for example (particles, mask); a
    boolean array stays boolean, everything else becomes float32. extra: more float32 columns for the loss, for example a
    protected variable; set FitSettings.extra_columns to their number.
    """
    arrays = inputs if isinstance(inputs, tuple) else (inputs,)
    columns = [*(_input_tensor(a, "cpu") for a in arrays), torch.as_tensor(targets),
               *(torch.as_tensor(a, dtype=torch.float32) for a in (weights, *extra))]
    if len({len(c) for c in columns}) != 1:
        raise ValueError(f"inputs, targets, weights and extra have different numbers of rows: {[len(c) for c in columns]}")
    rows = TensorDataset(*columns)
    return DataLoader(rows, batch_size=batch_size, shuffle=True, num_workers=num_workers, pin_memory=pin_memory,
                      persistent_workers=num_workers > 0, generator=torch.Generator().manual_seed(seed))


def _train_one_epoch(model, batches, loss, optimizer, scaler, device, settings: FitSettings) -> dict:
    model.train()
    total_loss, total_abs_w, bad_batches, n_batches = 0.0, 0.0, 0, 0
    for batch in batches:
        columns = [t.to(device, non_blocking=True) for t in batch]
        split = len(columns) - settings.extra_columns
        (*inputs, targets, weights), extra = columns[:split], columns[split:]
        n_batches += 1
        if (nonpositive_classes(targets, weights, settings.n_classes) if settings.n_classes
                else float(weights.sum()) <= 0):
            bad_batches += 1
        optimizer.zero_grad(set_to_none=True)
        with autocast(device, settings.precision):
            outputs = model(*inputs)
        batch_loss = loss(outputs, targets, weights, *extra)
        scaler.scale(batch_loss).backward()
        if settings.grad_clip and settings.grad_clip > 0:
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), settings.grad_clip)
        scaler.step(optimizer)
        scaler.update()
        abs_w = float(weights.abs().sum())
        total_loss += batch_loss.item() * abs_w
        total_abs_w += abs_w
    if not n_batches:
        raise FitError("an epoch had no batch; batches must be iterable once per epoch, not a used-up generator")
    return {"loss_weighted": total_loss / max(total_abs_w, 1e-300), "nonpositive_net_weight_batches": bad_batches,
            "batches": n_batches}


def fit(model, batches, validation: Callable, loss: Callable, settings: FitSettings,
        on_epoch: Callable | None = None) -> dict:
    """Train with AdamW and a cosine schedule over settings.epochs; select the epoch with the lowest validation value.

    batches      iterable once per epoch, each batch (input, ..., targets, weights) of tensors; model(input, ...) is called.
                 With settings.extra_columns = n, n more tensors follow the weights
    validation   validation(model) -> number, lower is better; it must use the validation split only
    loss         loss(outputs, targets, weights) -> scalar tensor, normalized by the sum of |weights| of the batch;
                 loss(outputs, targets, weights, *extra) with extra columns
    on_epoch     on_epoch(state, improved) after every epoch, for example to print or to save a checkpoint; state holds
                 model, optimizer, scheduler, scaler, epoch (from 0), best {"name", "value", "epoch"} and history
    Returns the last state. FitError when no epoch gives a finite validation value.
    """
    device = torch.device(settings.device)
    model = model.to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=settings.learning_rate, weight_decay=settings.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(settings.epochs, 1))
    scaler = torch.amp.GradScaler("cuda", enabled=settings.precision == "fp16")
    name = settings.validation_name
    state = {"model": model, "optimizer": optimizer, "scheduler": scheduler, "scaler": scaler, "epoch": -1,
             "best": {"name": name, "value": math.inf, "epoch": -1}, "history": []}
    best_weights = None
    for epoch in range(settings.epochs):
        train_metrics = _train_one_epoch(model, batches, loss, optimizer, scaler, device, settings)
        value = float(validation(model))
        scheduler.step()
        state["epoch"] = epoch
        state["history"].append({"epoch": epoch, "train": train_metrics, name: value})
        improved = value < state["best"]["value"]
        if improved:  # update first, so on_epoch sees the best value including this epoch
            state["best"] = {"name": name, "value": value, "epoch": epoch}
            if settings.keep_best:
                best_weights = copy.deepcopy(model.state_dict())
        if on_epoch is not None:
            on_epoch(state, improved)
    if state["best"]["epoch"] < 0:
        raise FitError("no epoch produced a finite validation loss; nothing to select")
    if best_weights is not None:
        model.load_state_dict(best_weights)
    return state


def _input_tensor(array: np.ndarray, device) -> torch.Tensor:
    """float32 on the device; a boolean mask stays boolean."""
    dtype = torch.bool if np.asarray(array).dtype == bool else torch.float32
    return torch.as_tensor(array, dtype=dtype, device=device)


def predict(model, inputs, *, device="cpu", precision: str = "fp32", batch_size: int = 4096,
            output_kind: str = "probability") -> np.ndarray:
    """Outputs for all rows, float64. inputs: one array, or a tuple of arrays for a model with several inputs.

    output_kind "probability": P(signal) [N] for one logit, class probabilities [N, C] for several; "raw": the model's own
    output [N, C], for a regression or a density ratio. No rows give an empty array of the same form.
    """
    if output_kind not in ("probability", "raw"):
        raise ValueError(f"output_kind must be probability or raw, not {output_kind!r}")
    arrays = tuple(np.asarray(a) for a in (inputs if isinstance(inputs, tuple) else (inputs,)))
    if len(arrays[0]) == 0:  # the model tells the number of outputs, asked with one row of zeros
        one_row = tuple(np.zeros((1, *a.shape[1:]), dtype=a.dtype) for a in arrays)
        return predict(model, one_row, device=device, precision=precision, output_kind=output_kind)[:0]
    device = torch.device(device)
    model.eval()
    out = []
    with torch.inference_mode():
        for start in range(0, len(arrays[0]), batch_size):
            batch = [_input_tensor(a[start:start + batch_size], device) for a in arrays]
            with autocast(device, precision):
                values = model(*batch).float()
            if output_kind == "probability":
                values = torch.sigmoid(values[:, 0]) if values.shape[1] == 1 else torch.softmax(values, 1)
            out.append(values.cpu())
    return torch.cat(out).numpy().astype(np.float64)


# ---------------------------------------------------------------- metrics

def weighted_loss_np(scores: np.ndarray, y: np.ndarray, w: np.ndarray) -> float:
    eps = 1e-12
    if scores.ndim == 1:
        per_event = -(y * np.log(scores + eps) + (1 - y) * np.log(1 - scores + eps))
    else:
        per_event = -np.log(scores[np.arange(y.size), y] + eps)
    return float(np.sum(w * per_event) / np.sum(np.abs(w)))


def evaluate(scores: np.ndarray, y: np.ndarray, w: np.ndarray, labels: list[str]) -> dict:
    """Weighted metrics (signed weights kept) on one split. No accuracy: a fraction correct at a 0.5 threshold depends
    on the class balance and the threshold and is not an analysis metric (F-11; see the working points)."""
    out = {"n_events": int(y.size), "loss_weighted": weighted_loss_np(scores, y, w),
           "sum_w_per_class": {name: float(w[y == c].sum()) for c, name in enumerate(labels)},
           "n_eff_per_class": {name: effective_entries(w[y == c]) for c, name in enumerate(labels)}}
    if scores.ndim == 1:
        out["auc_weighted"] = _safe_auc(scores, y, w)
    else:
        out["auc_weighted_one_vs_rest"] = {name: _safe_auc(scores[:, c], (y == c).astype(int), w)
                                           for c, name in enumerate(labels)}
    return out


def _safe_auc(score, y, w):
    try:
        return weighted_auc(score, y, w)
    except ValueError:  # a class with non-positive total weight: no AUC rather than a wrong one
        return None


def working_points_val(scores, y, w, targets) -> list[dict]:
    points = []
    for eff in targets:
        try:
            points.append(rejection_at_signal_efficiency(scores, y, w, eff))
        except ValueError as exc:
            points.append({"target_eff_s": eff, "error": str(exc)})
    return points


def working_points_test(scores, y, w, val_points) -> list[dict]:
    """Apply the validation thresholds unchanged to the test split."""
    points = []
    for vp in val_points:
        if "threshold" not in vp:
            points.append(dict(vp))
            continue
        sel = scores >= vp["threshold"]
        es, es_unc = efficiency_with_uncertainty(sel[y == 1], w[y == 1])
        eb, eb_unc = efficiency_with_uncertainty(sel[y == 0], w[y == 0])
        points.append({"target_eff_s": vp["target_eff_s"], "threshold_from": "val", "threshold": vp["threshold"],
                       "eff_s": es, "eff_s_unc": es_unc, "eff_b": eb, "eff_b_unc": eb_unc,
                       "rejection": 1.0 / eb if eb > 0 else None})
    return points


# ---------------------------------------------------------------- checkpoints

def save_checkpoint(path: Path, state: dict, metadata: dict, config: dict) -> None:
    """state: as fit passes it to on_epoch. metadata: what inference needs (interface I7). config: plain types only."""
    best = state["best"]
    torch.save({"epoch": state["epoch"], "model_state_dict": state["model"].state_dict(),
                "optimizer_state_dict": state["optimizer"].state_dict(),
                "scheduler_state_dict": state["scheduler"].state_dict(), "best_metric": best["value"],
                "best_metric_name": best["name"], "best_epoch": best["epoch"], "metadata": metadata,
                "config": config}, path)


def load_model(path: Path, device="cpu") -> tuple[torch.nn.Module, dict]:
    """(model in evaluation mode, checkpoint) from a file of save_checkpoint; plain types and tensors only."""
    checkpoint = torch.load(path, map_location=device, weights_only=True)
    model = build_model(checkpoint["metadata"]["model"]).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    return model.eval(), checkpoint
