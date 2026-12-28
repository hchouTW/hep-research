"""Join JN-4: the checks of test_join_search_bdt.py for a search over the PyTorch trainer, as a classifier and as a regression."""
import importlib.util
import unittest

from tests.skills.hep_ml import test_join_search_bdt as chain
from tests.skills.hep_ml.test_search_hyperparameters import Workspace

HAS_TORCH = chain.np is not None and importlib.util.find_spec("torch") is not None
NETWORK = {"trainer": "train_classifier", "halving": {"min_budget": 3, "max_budget": 9, "factor": 3, "candidates": "grid"},
           "ranges": {"hidden_dim": [8, 24]}, "fixed": {"lr": 0.03}, "trainer_options": {"batch_size": 16, "num_workers": 0},
           "reference": {"hidden_dim": 1, "epochs": 3}, "confirm": {"replicas": 4}}


@unittest.skipUnless(HAS_TORCH, "PyTorch not installed")
class ClassificationNetwork(chain.SearchChain, Workspace):
    product, config = True, NETWORK  # one hidden unit cannot follow a product


@unittest.skipUnless(HAS_TORCH, "PyTorch not installed")
class RegressionNetwork(chain.SearchChain, Workspace):
    task, config = "regression", NETWORK


if __name__ == "__main__":
    unittest.main()
