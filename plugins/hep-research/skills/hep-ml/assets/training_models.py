"""Model side of the classifier trainer: a registry of model classes and build_model (PyTorch).

A configuration is a dictionary of plain types: "type", the registered name, and the keyword arguments of the class, for
example {"type": "MLPClassifier", "input_dim": 4, "hidden_dim": 128, "num_classes": 1, "dropout": 0.2}. It is stored in the
checkpoint (metadata "model"), so load_model rebuilds the model from the file. A caller adds its own class before it
trains or loads:

    from training_models import build_model, register_model
    register_model("PulseNet", PulseNet)
    model = build_model({"type": "PulseNet", "samples": 32})
"""
from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from models import MLPClassifier  # noqa: E402

MODEL_TYPES: dict[str, Callable] = {"MLPClassifier": MLPClassifier}


def register_model(name: str, factory: Callable) -> None:
    """Add a class (or a function that returns a torch.nn.Module) under a name; a taken name is refused."""
    if MODEL_TYPES.get(name, factory) is not factory:
        raise ValueError(f"model type {name!r} is already registered for {MODEL_TYPES[name]!r}")
    MODEL_TYPES[name] = factory


def build_model(config: dict):
    """A new model from its configuration; ValueError for an unknown type or arguments that do not fit the class."""
    arguments = dict(config)
    name = arguments.pop("type", None)
    if name not in MODEL_TYPES:
        raise ValueError(f"unknown model type {name!r} (known: {sorted(MODEL_TYPES)}); add it with register_model")
    try:
        return MODEL_TYPES[name](**arguments)
    except TypeError as exc:
        raise ValueError(f"the configuration does not fit model type {name!r}: {exc}") from exc
