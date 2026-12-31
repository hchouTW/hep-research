"""Model side of the trainer: a registry of model classes and build_model (PyTorch).

A configuration is a dictionary of plain types: "type", the registered name, and the keyword arguments of the class, for
example {"type": "MLPClassifier", "input_dim": 4, "hidden_dim": 128, "num_classes": 1, "dropout": 0.2}. It is stored in the
checkpoint (metadata "model"), so load_model rebuilds the model from the file. A caller adds its own class before it
trains or loads:

    from training_models import build_model, register_model
    register_model("PulseNet", PulseNet)
    model = build_model({"type": "PulseNet", "samples": 32})

A model returns [N, C]: one column per class (one logit for two classes) or per output of a regression. "PFN" and
"ParTLite" are the set classifiers of set_classifier.py in this form; they are called with (particles, mask), the mask
True for a real particle:

    build_model({"type": "PFN", "n_feat": 5, "hidden": 64, "latent": 64, "pool": "sum", "n_out": 1})
    build_model({"type": "ParTLite", "n_feat": 5, "dim": 64, "heads": 4, "depth": 2, "ff": 128, "dropout": 0.0, "n_out": 1})

With "n_event": E they take event-level features [N, E] as a third input. Any configuration may also have "output_offset"
and "output_scale" (one number for all outputs): the model then returns offset + scale * output. A regression stores the mean
and the standard deviation of its training target there, so that the model gives values in the unit of the target.
"""
from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import set_classifier  # noqa: E402
from models import MLPClassifier  # noqa: E402


class SetModel(torch.nn.Module):
    """A network of set_classifier.py whose output is [N, C] also for one logit."""

    def __init__(self, network: torch.nn.Module):
        super().__init__()
        self.network = network

    def forward(self, particles, mask, event=None):
        logits = self.network(particles, mask, event)
        return logits.unsqueeze(-1) if logits.ndim == 1 else logits


class ScaledOutput(torch.nn.Module):
    """offset + scale * output of a network, in float32 also under autocast."""

    def __init__(self, network: torch.nn.Module, offset: float, scale: float):
        super().__init__()
        self.network, self.offset, self.scale = network, float(offset), float(scale)

    def forward(self, *inputs):
        return self.offset + self.scale * self.network(*inputs).float()


def _particle_flow_network(**arguments) -> SetModel:
    return SetModel(set_classifier.PFN(**arguments))


def _particle_transformer(**arguments) -> SetModel:
    return SetModel(set_classifier.ParTLite(**arguments))


MODEL_TYPES: dict[str, Callable] = {"MLPClassifier": MLPClassifier, "PFN": _particle_flow_network,
                                    "ParTLite": _particle_transformer}


def register_model(name: str, factory: Callable) -> None:
    """Add a class (or a function that returns a torch.nn.Module) under a name; a taken name is refused."""
    if MODEL_TYPES.get(name, factory) is not factory:
        raise ValueError(f"model type {name!r} is already registered for {MODEL_TYPES[name]!r}")
    MODEL_TYPES[name] = factory


def build_model(config: dict):
    """A new model from its configuration; ValueError for an unknown type or arguments that do not fit the class."""
    arguments = dict(config)
    name = arguments.pop("type", None)
    offset, scale = arguments.pop("output_offset", None), arguments.pop("output_scale", None)
    if name not in MODEL_TYPES:
        raise ValueError(f"unknown model type {name!r} (known: {sorted(MODEL_TYPES)}); add it with register_model")
    try:
        model = MODEL_TYPES[name](**arguments)
    except TypeError as exc:
        raise ValueError(f"the configuration does not fit model type {name!r}: {exc}") from exc
    if offset is None and scale is None:
        return model
    return ScaledOutput(model, 0.0 if offset is None else offset, 1.0 if scale is None else scale)
