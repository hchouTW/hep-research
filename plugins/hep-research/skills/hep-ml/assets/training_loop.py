"""Training side of the trainer: the epoch loop, losses, prediction, metrics and checkpoints (PyTorch).

  fit(model, batches, validation, loss, settings)   trains any model with any loss; no command-line namespace.
                         Early stopping, and resuming from a checkpoint of save_checkpoint(..., resume=True)
  batch_loader           shuffled (inputs, targets, weights) batches with their own seeded generator, indexed in memory or
                         collated row by row by a DataLoader, in the same order; several inputs and extra columns for the
                         loss are possible
  predict                outputs of a model for arrays, as probabilities or raw
  classification_loss    signed-weight binary or softmax cross-entropy
  decorrelated_loss      the binary one plus the DisCo penalty on background events
  regression_loss        squared, absolute, Huber or quantile loss with signed weights
  evaluate, working_points_val, working_points_test, sculpting   weighted metrics of a classifier with signed weights
  evaluate_regression, regression_report   weighted metrics of a regression; response in bins of truth and prediction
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
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader, RandomSampler, Sampler, TensorDataset

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hep_losses import batch_weight_report, disco_penalty, weighted_bce  # noqa: E402
from hep_metrics import (distance_correlation_sq, effective_entries, efficiency_with_uncertainty,  # noqa: E402
                         mass_sculpting_jsd, rejection_at_signal_efficiency, weighted_auc)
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
    n_classes: int | None = None  # 2 or more: targets are class indices, net weight checked per class; else in total
    validation_name: str = "val_loss_weighted"
    extra_columns: int = 0  # arrays per batch after the weights; the loss gets them, the model does not
    keep_best: bool = True  # leave the model with the weights of the best epoch, not of the last one
    patience: int | None = None  # stop after this many epochs in a row without a better validation value
    stop_after_epoch: int | None = None  # end this call after so many epochs in total; the schedule stays that of `epochs`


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


def enough_background(targets: torch.Tensor, weights: torch.Tensor, min_events: int) -> bool:
    """Does the batch get the DisCo penalty: at least min_events (never fewer than 2) background events, with some weight?"""
    background = targets == 0
    return bool(background.sum() >= max(min_events, 2)) and bool(weights[background].float().abs().sum() > 0)


def background_dependence(logits: torch.Tensor, targets: torch.Tensor, weights: torch.Tensor,
                          protected: torch.Tensor, min_events: int = 2) -> torch.Tensor:
    """Squared distance correlation between P(signal) and a protected variable for the background events (target 0) of a
    batch, in float32, with the weights |w|; 0 when the batch has fewer than min_events of them, or no weight."""
    background = targets == 0
    size = weights[background].float().abs()
    if not enough_background(targets, weights, min_events):
        return logits.new_zeros((), dtype=torch.float32)
    score = torch.sigmoid(logits[background, 0].float())
    return disco_penalty(score, protected[background].float(), size, check_weights=False)


def decorrelated_loss(strength: float, min_events: int = 2) -> Callable:
    """loss(outputs, targets, weights, protected) = classification_loss + strength * background_dependence, for one logit.
    protected is an extra column of batch_loader; bring it to mean 0 and spread 1 first, the value does not depend on it.

    The distance correlation of n independent events is about 3 / n and not 0 (0.7 for 3 events, 0.15 for 20, 0.005 for
    500). So a last incomplete batch with a few background events would push the model with a term that is only bias:
    below min_events background events the penalty is left out. The batch still counts in the classification loss. It is
    neither dropped nor merged, so that a run with the penalty and its reference without it see the same batches.
    loss.batches_without_penalty counts them; set it back to 0 after every epoch."""
    def loss(outputs, targets, weights, protected):
        if outputs.shape[1] != 1:
            raise ValueError("the decorrelated loss needs a two-class model with one logit")
        loss.batches_without_penalty += not enough_background(targets, weights, min_events)
        return (classification_loss(outputs, targets, weights)
                + strength * background_dependence(outputs, targets, weights, protected, min_events))
    loss.batches_without_penalty = 0
    return loss


REGRESSION_LOSSES = ("mse", "l1", "huber", "quantile")


def regression_loss(kind: str, *, scale: float = 1.0, huber_delta: float = 1.0, quantile: float = 0.5) -> Callable:
    """loss(outputs, targets, weights) = sum(w * l(r / scale)) / sum|w| with signed weights, r = target - output.

    mse l = u^2 (learns the conditional mean); l1 |u| (median); huber u^2 / 2 up to d = huber_delta / scale, then
    d (|u| - d / 2) (between the two); quantile q u for u > 0, (q - 1) u else (the q quantile). huber_delta is in the
    unit of the target. scale: for example the spread of the target; it does not move the minimum."""
    if kind not in REGRESSION_LOSSES:
        raise ValueError(f"loss {kind!r} is not one of {REGRESSION_LOSSES}")
    if not (scale > 0 and huber_delta > 0 and 0 < quantile < 1):
        raise ValueError("a regression loss needs scale > 0, huber_delta > 0 and 0 < quantile < 1")

    def loss(outputs, targets, weights):
        if outputs.shape[1] != 1:
            raise ValueError("a regression loss needs a model with one output")
        outputs = outputs[:, 0] if outputs.dtype == torch.float64 else outputs[:, 0].float()
        u = (targets.to(outputs.dtype) - outputs) / scale
        if kind == "mse":
            per_event = u ** 2
        elif kind == "l1":
            per_event = u.abs()
        elif kind == "huber":
            d = huber_delta / scale
            per_event = torch.where(u.abs() <= d, 0.5 * u ** 2, d * (u.abs() - 0.5 * d))
        else:
            per_event = torch.maximum(quantile * u, (quantile - 1.0) * u)
        weights = weights.to(outputs.dtype)
        return (weights * per_event).sum() / weights.abs().sum().clamp(min=torch.finfo(outputs.dtype).tiny)
    return loss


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


class RowOrder(Sampler):
    """A new random order of the rows in every epoch, the same with every loader and number of workers.

    It is the order of DataLoader(shuffle=True, num_workers=0) with this generator: one number, which torch takes for its
    workers, then RandomSampler. With persistent workers torch takes that number in the first epoch only; then the order
    would depend on the workers, and a resumed run would differ from an uninterrupted one."""

    def __init__(self, n_rows: int, generator: torch.Generator):
        self.n_rows, self.generator = n_rows, generator

    def __len__(self) -> int:
        return self.n_rows

    def __iter__(self):
        torch.empty((), dtype=torch.int64).random_(generator=self.generator)
        yield from RandomSampler(range(self.n_rows), generator=self.generator)


class MemoryBatches:
    """Shuffled batches of tensors that are in memory, taken as whole batches by index. Iterable once per epoch."""

    def __init__(self, columns, batch_size: int, row_order: RowOrder, pin_memory: bool = False):
        self.columns, self.batch_size, self.row_order, self.pin_memory = columns, batch_size, row_order, pin_memory

    def __len__(self) -> int:
        return math.ceil(len(self.columns[0]) / self.batch_size)

    def __iter__(self):
        order = torch.tensor(list(self.row_order))
        for rows in order.split(self.batch_size):
            batch = [column.index_select(0, rows) for column in self.columns]
            yield [t.pin_memory() for t in batch] if self.pin_memory else batch


def batch_loader(inputs, targets, weights, *, extra=(), batch_size: int, seed: int, num_workers: int = 0,
                 pin_memory: bool = False, loader: str | None = None):
    """Shuffled batches (input, ..., targets, weights, extra, ...) from arrays; the order depends on the seed only.

    inputs: one array, or a tuple of arrays in the order of the model's arguments, for example (particles, mask); a
    boolean array stays boolean, everything else becomes float32. extra: more float32 columns for the loss with one value
    per row, for example a protected variable; set FitSettings.extra_columns to their number.
    loader: "memory" indexes whole batches, "dataloader" collates row by row, with num_workers processes. Default: "memory"
    without workers. Both give the same batches, with any number of workers.
    """
    loader = loader or ("dataloader" if num_workers else "memory")
    if loader not in ("memory", "dataloader") or (loader == "memory" and num_workers):
        raise ValueError(f"loader {loader!r} with {num_workers} workers: need memory without workers, or dataloader")
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    arrays = inputs if isinstance(inputs, tuple) else (inputs,)
    columns = [*(_input_tensor(a, "cpu") for a in arrays), torch.as_tensor(targets),
               *(torch.as_tensor(a, dtype=torch.float32) for a in (weights, *extra))]
    if len({len(c) for c in columns}) != 1:
        raise ValueError(f"inputs, targets, weights and extra have different numbers of rows: {[len(c) for c in columns]}")
    if any(c.ndim != 1 for c in columns[len(arrays) + 1:]):
        raise ValueError("weights and extra columns need one value per row")
    row_order = RowOrder(len(columns[0]), torch.Generator().manual_seed(seed))
    if loader == "memory":
        batches = MemoryBatches(columns, batch_size, row_order, pin_memory)
    else:
        batches = DataLoader(TensorDataset(*columns), batch_size=batch_size, sampler=row_order, num_workers=num_workers,
                             pin_memory=pin_memory, persistent_workers=num_workers > 0, generator=torch.Generator())
    batches.order_generator = row_order.generator  # its state goes into last.pt
    batches.extra_columns = len(extra)  # fit compares it with its settings
    return batches


def _train_one_epoch(model, batches, loss, optimizer, scaler, device, settings: FitSettings) -> dict:
    model.train()
    total_loss, total_abs_w, bad_batches, n_batches = 0.0, 0.0, 0, 0
    for batch in batches:
        columns = [t.to(device, non_blocking=True) for t in batch]
        split = len(columns) - settings.extra_columns
        (*inputs, targets, weights), extra = columns[:split], columns[split:]
        n_batches += 1
        if (nonpositive_classes(targets, weights, settings.n_classes) if (settings.n_classes or 0) > 1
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


def _random_states() -> dict:
    """The states of the global generators as plain types and tensors."""
    name, keys, position, has_gauss, cached = np.random.get_state()
    version, numbers, gauss = random.getstate()
    return {"torch": torch.get_rng_state(), "cuda": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else [],
            "numpy": [name, torch.from_numpy(keys.astype(np.int64)), int(position), int(has_gauss), float(cached)],
            "python": [version, list(numbers), gauss]}


def _restore_random_states(states: dict) -> None:
    name, keys, position, has_gauss, cached = states["numpy"]
    version, numbers, gauss = states["python"]
    torch.set_rng_state(states["torch"].cpu())
    if states["cuda"] and torch.cuda.is_available() and len(states["cuda"]) == torch.cuda.device_count():
        torch.cuda.set_rng_state_all([t.cpu() for t in states["cuda"]])
    np.random.set_state((name, keys.cpu().numpy().astype(np.uint32), position, has_gauss, cached))
    random.setstate((version, tuple(numbers), gauss))


def _fixed_settings(settings: FitSettings) -> dict:
    """The settings that a resumed run must share with the first part."""
    return {k: v for k, v in asdict(settings).items() if k not in ("device", "stop_after_epoch", "keep_best")}


def _resume(state: dict, checkpoint: dict, settings: FitSettings) -> None:
    """Bring a fresh state to the end of the last epoch of a checkpoint written with resume=True."""
    record = checkpoint.get("resume")
    if not isinstance(record, dict):
        raise ValueError("this checkpoint has no resume state; resume from last.pt")
    mine = _fixed_settings(settings)
    changed = sorted(k for k in mine if record["settings"].get(k) != mine[k])
    if changed:
        raise ValueError("a resumed run must keep its settings; changed: " + ", ".join(
            f"{k} ({record['settings'].get(k)} -> {mine[k]})" for k in changed)
            + (" (the cosine schedule depends on the number of epochs)" if "epochs" in changed else ""))
    if (record["generator"] is None) != (state["generator"] is None):
        raise ValueError("the batches of a resumed run need a generator exactly when those of the first part had one")
    device = next(state["model"].parameters()).device
    state["model"].load_state_dict(checkpoint["model_state_dict"])
    state["optimizer"].load_state_dict(checkpoint["optimizer_state_dict"])
    state["scheduler"].load_state_dict(checkpoint["scheduler_state_dict"])
    state["scaler"].load_state_dict(record["scaler_state_dict"])
    state.update(epoch=checkpoint["epoch"], history=copy.deepcopy(record["history"]),
                 epochs_without_improvement=record["epochs_without_improvement"],
                 best={"name": checkpoint["best_metric_name"], "value": checkpoint["best_metric"],
                       "epoch": checkpoint["best_epoch"]})
    if record["best_model_state_dict"] is not None:
        state["best_weights"] = {k: v.to(device).clone() for k, v in record["best_model_state_dict"].items()}
    elif settings.keep_best and state["best"]["epoch"] >= 0:
        raise ValueError("the first part ran with keep_best=False, so the weights of its best epoch are not known")
    if state["generator"] is not None:
        state["generator"].set_state(record["generator"].cpu())
    _restore_random_states(record["random_states"])


def fit(model, batches, validation: Callable, loss: Callable, settings: FitSettings,
        on_epoch: Callable | None = None, resume: dict | None = None) -> dict:
    """Train with AdamW and a cosine schedule over settings.epochs; select the epoch with the lowest validation value.

    batches      iterable once per epoch, each batch (input, ..., targets, weights) of tensors; model(input, ...) is called.
                 With settings.extra_columns = n, n more tensors follow the weights
    validation   validation(model) -> number, lower is better; it must use the validation split only
    loss         loss(outputs, targets, weights) -> scalar tensor, normalized by the sum of |weights| of the batch;
                 loss(outputs, targets, weights, *extra) with extra columns
    on_epoch     on_epoch(state, improved) after every epoch, for example to print or to save a checkpoint; state holds
                 model, optimizer, scheduler, scaler, epoch (from 0), best {"name", "value", "epoch"} and history
    resume       a loaded checkpoint of save_checkpoint(..., resume=True): training goes on after its last epoch, with the same
                 model, batches and settings. The order of the batches goes on too if they have the attribute `order_generator` or `generator`,
                 as those of batch_loader; other batches must not depend on a random state
    Returns the last state; state["stopped"] is "patience", "stop-after-epoch" or None (all epochs done). FitError when no
    epoch gives a finite validation value.
    """
    for name in ("patience", "stop_after_epoch"):
        if getattr(settings, name) is not None and getattr(settings, name) < 1:
            raise ValueError(f"{name} must be at least 1")
    if getattr(batches, "extra_columns", settings.extra_columns) != settings.extra_columns:
        raise ValueError(f"the batches have {batches.extra_columns} extra column(s), the settings {settings.extra_columns}")
    device = torch.device(settings.device)
    model = model.to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=settings.learning_rate, weight_decay=settings.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(settings.epochs, 1))
    scaler = torch.amp.GradScaler("cuda", enabled=settings.precision == "fp16")
    name = settings.validation_name
    state = {"model": model, "optimizer": optimizer, "scheduler": scheduler, "scaler": scaler, "epoch": -1,
             "best": {"name": name, "value": math.inf, "epoch": -1}, "history": [], "epochs_without_improvement": 0,
             "best_weights": None, "generator": getattr(batches, "order_generator", getattr(batches, "generator", None)),
             "settings": settings, "stopped": None}
    if resume is not None:
        _resume(state, resume, settings)
    for epoch in range(state["epoch"] + 1, settings.epochs):
        if settings.patience is not None and state["epochs_without_improvement"] >= settings.patience:
            state["stopped"] = "patience"
            break
        if settings.stop_after_epoch is not None and epoch >= settings.stop_after_epoch:
            state["stopped"] = "stop-after-epoch"
            break
        train_metrics = _train_one_epoch(model, batches, loss, optimizer, scaler, device, settings)
        value = float(validation(model))
        scheduler.step()
        state["epoch"] = epoch
        state["history"].append({"epoch": epoch, "train": train_metrics, name: value})
        improved = value < state["best"]["value"]
        state["epochs_without_improvement"] = 0 if improved else state["epochs_without_improvement"] + 1
        if improved:  # update first, so on_epoch sees the best value including this epoch
            state["best"] = {"name": name, "value": value, "epoch": epoch}
            if settings.keep_best:
                state["best_weights"] = copy.deepcopy(model.state_dict())
        if on_epoch is not None:
            on_epoch(state, improved)
    if state["best"]["epoch"] < 0:
        raise FitError("no epoch produced a finite validation loss; nothing to select")
    if settings.keep_best and state["best_weights"] is not None:
        model.load_state_dict(state["best_weights"])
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


DEPENDENCE_MAX_EVENTS = 5000  # the distance correlation needs memory of this number squared


def _chosen(rows: np.ndarray, limit: int, seed: int) -> np.ndarray:
    return rows if len(rows) <= limit else np.sort(np.random.default_rng(seed).choice(rows, limit, replace=False))


def validation_dependence(scores, y, w, protected, seed: int, chunk: int = 1024) -> float:
    """The DisCo penalty on the background of a split: the mean over chunks of about `chunk` events in a fixed random order,
    each with the estimator of the training batches."""
    rows = np.random.default_rng(seed).permutation(np.flatnonzero((y == 0) & (w != 0)))
    if len(rows) < 2:
        return 0.0
    parts = np.array_split(rows, math.ceil(len(rows) / chunk))
    values = [float(disco_penalty(*(torch.as_tensor(a, dtype=torch.float32) for a in (scores[p], protected[p], np.abs(w[p])))))
              for p in parts]
    return float(np.average(values, weights=[len(p) for p in parts]))


def sculpting(scores, y, w, protected, working_points: list[dict], seed: int = 0) -> dict:
    """How far a cut on the score shapes the protected variable of the background (y == 0) of one split.

    distance_correlation_sq  with the weights |w|, because it is not defined for signed ones, so with negative weights it
                             describes the penalty and not the physical sample; on at most DEPENDENCE_MAX_EVENTS events
    working_points           for every threshold: the Jensen-Shannon divergence between passing and failing events with the
                             signed weights, beside its noise level (hep_metrics.mass_sculpting_jsd), and the rejection
    """
    rows = np.flatnonzero(y == 0)
    part = _chosen(rows, DEPENDENCE_MAX_EVENTS, seed)
    points = []
    for point in working_points:
        entry = {k: point[k] for k in ("target_eff_s", "threshold", "rejection", "error") if k in point}
        if "threshold" in point:
            try:
                entry.update(mass_sculpting_jsd(protected[rows], scores[rows], point["threshold"], w[rows], baseline=True,
                                                seed=seed))
            except ValueError as exc:
                entry["error"] = str(exc)
        points.append(entry)
    return {"distance_correlation_sq": distance_correlation_sq(scores[part], protected[part], np.abs(w[part])),
            "distance_correlation_weights": "|w|", "n_background": int(len(rows)), "n_distance_correlation": int(len(part)), "working_points": points}


def evaluate_regression(prediction, truth, w, loss: Callable) -> dict:
    """Weighted metrics of a regression on one split, with signed weights (loss_weighted = sum(w l) / sum|w|, as in training). loss: as given by regression_loss with scale 1, in
    the unit of the target. rmse, bias and mean absolute error are null when the weights do not sum to a positive number."""
    residual, total = prediction - truth, float(w.sum())
    square = float(np.sum(w * residual ** 2)) / total if total > 0 else -1.0
    return {"n_events": int(truth.size), "n_eff": effective_entries(w),
            "loss_weighted": float(loss(*(torch.as_tensor(a, dtype=torch.float64) for a in (prediction[:, None], truth, w)))),
            "rmse_weighted": math.sqrt(square) if square >= 0 else None,
            "bias_weighted": float(np.sum(w * residual)) / total if total > 0 else None,
            "mean_absolute_error_weighted": float(np.sum(w * np.abs(residual))) / total if total > 0 else None,
            "fraction_truth_below_prediction": float(np.sum(w * (truth <= prediction))) / total if total > 0 else None}


def _signed_quantiles(values, w, probabilities) -> list[float | None]:
    """Quantiles of a sample with signed weights. C(v) = sum of w over values <= v, divided by the sum of w. Negative weights
    can make C cross q more than once: the quantile is the middle between the first value with C >= q and the value from
    which C stays >= q. Without negative weights both are the usual quantile. None when the net weight is not positive, or
    when n_eff min(q, 1 - q) < 1, with n_eff = (sum w)^2 / sum w^2: a sample of n_eff events has no event in that tail."""
    total, n_eff = float(w.sum()), effective_entries(w)
    if not total > 0:
        return [None] * len(probabilities)
    points, place = np.unique(values, return_inverse=True)
    reached = np.cumsum(np.bincount(place, weights=w)) / total
    reached[-1] = 1.0
    out = []
    for q in probabilities:
        above = reached >= q
        last = len(above) - int(np.argmin(above[::-1])) if not above.all() else 0
        out.append(float(0.5 * (points[np.argmax(above)] + points[last])) if n_eff * min(q, 1 - q) >= 1 else None)
    return out


def regression_report(prediction, truth, w, *, kind: str = "auto", bins: int = 10) -> dict:
    """The block regression_validation of an ml-artifact, for one split, with the signed weights.

    kind "ratio": response = prediction / truth, events with truth 0 left out and counted; "difference": prediction - truth,
    for targets that cross zero; "auto": ratio when every truth is positive. Per bin of the truth and of the prediction,
    with edges at the quantiles of the events: the weighted median (response) and half the 16-84% width (resolution).
    outlier_fraction: net weight beyond 5 resolutions from the median of all events. A number that the weights of its events
    do not allow is null (_signed_quantiles); n_eff stands beside it."""
    if kind not in ("auto", "ratio", "difference"):
        raise ValueError(f"response kind {kind!r} is not auto, ratio or difference")
    kind = ("ratio" if np.all(truth > 0) else "difference") if kind == "auto" else kind
    used = (truth != 0 if kind == "ratio" else np.ones(truth.size, dtype=bool)) & (w != 0)
    prediction, truth, w = prediction[used], truth[used], w[used]
    if not truth.size:
        raise ValueError("no event with a weight and a response")
    response = prediction / truth if kind == "ratio" else prediction - truth

    def summary(rows):
        low, middle, high = _signed_quantiles(response[rows], w[rows], (0.16, 0.5, 0.84))
        return middle, None if low is None or high is None else 0.5 * (high - low)

    def binned(variable):
        edges = np.unique(np.quantile(variable, np.linspace(0, 1, bins + 1)))
        place = np.clip(np.searchsorted(edges, variable, side="right") - 1, 0, max(len(edges) - 2, 0))
        rows = []
        for k in range(max(len(edges) - 1, 1)):
            inside = place == k
            if inside.any():
                middle, width = summary(inside)
                rows.append({"low": float(edges[k]), "high": float(edges[min(k + 1, len(edges) - 1)]), "n": int(inside.sum()),
                             "n_eff": effective_entries(w[inside]), "response": middle, "resolution": width})
        return rows
    middle, width = summary(np.ones(truth.size, dtype=bool))
    outside = None if width is None else float(w[np.abs(response - middle) > 5 * width].sum() / w.sum())
    return {"response_vs_truth": binned(truth), "response_vs_reco": binned(prediction),
            "closure_alt_spectrum": {"status": "not-run", "reason": "needs a second sample with another truth spectrum"},
            "outlier_fraction": outside, "response_kind": kind, "response_median": middle, "resolution": width,
            "n_events": int(truth.size), "n_eff": effective_entries(w), "n_left_out": int((~used).sum()),
            "definition": f"response = weighted median of prediction {'/' if kind == 'ratio' else '-'} truth; resolution = half "
                          "the weighted 16-84% width; outlier_fraction = net weight beyond 5 resolutions of the overall median; "
                          "signed weights; where the cumulative weight crosses a quantile more than once, the middle between the "
                          "first and the last crossing; null when the net weight is not positive or n_eff min(q, 1 - q) < 1"}


# ---------------------------------------------------------------- checkpoints

def save_checkpoint(path: Path, state: dict, metadata: dict, config: dict, *, resume: bool = False) -> None:
    """state: as fit passes it to on_epoch. metadata: what inference needs (interface I7). config: plain types only.
    resume=True adds what fit needs to go on after this epoch: call it from on_epoch, not after fit, which puts back the
    weights of the best epoch. The file is replaced in one step, so a killed run leaves the old one or the new one."""
    best = state["best"]
    content = {"epoch": state["epoch"], "model_state_dict": state["model"].state_dict(),
               "optimizer_state_dict": state["optimizer"].state_dict(),
               "scheduler_state_dict": state["scheduler"].state_dict(), "best_metric": best["value"],
               "best_metric_name": best["name"], "best_epoch": best["epoch"], "metadata": metadata, "config": config}
    if resume:
        content["resume"] = {
            "settings": _fixed_settings(state["settings"]), "scaler_state_dict": state["scaler"].state_dict(),
            "epochs_without_improvement": state["epochs_without_improvement"], "history": state["history"],
            "best_model_state_dict": state["best_weights"], "random_states": _random_states(),
            "generator": None if state["generator"] is None else state["generator"].get_state()}
    partial = Path(path).with_name(Path(path).name + ".partial")
    torch.save(content, partial)
    os.replace(partial, path)


def load_model(path: Path, device="cpu") -> tuple[torch.nn.Module, dict]:
    """(model in evaluation mode, checkpoint) from a file of save_checkpoint; plain types and tensors only."""
    checkpoint = torch.load(path, map_location=device, weights_only=True)
    model = build_model(checkpoint["metadata"]["model"]).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    return model.eval(), checkpoint
