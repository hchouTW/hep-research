"""Metamorphic test framework (hep-statistics T1; task specification Part B §7.3): after a known transformation of
the input, the output of a tool must change in a predictable way.

A case is one transformation applied to one tool: Case(id, transformation, check, needs). check(tc) receives the
running unittest.TestCase, computes the source and the follow-up output and asserts the expected relation with tc's
assert methods (subTest is available). needs names optional modules ("numpy", "scipy", "hypothesis"); the case is
skipped, with the module named, when one is missing. Cases with fixed inputs or seeded random inputs only, so a
failure reproduces; the suite needs no hypothesis.

Registering cases (other packages, later): put the cases in a module of your own that defines CASES (a list of
Case) and optionally PENDING (a list of Pending), and append ONE line with its dotted name to CASE_MODULES below.
Never edit another package's case module. A transformation of §7.3 that has no case yet is named by a Pending entry
(the package expected to add it and why); once any case for it is registered, the Pending entry no longer counts and
may stay. tests/core/test_metamorphic.py runs every registered case as its own test method and checks the registry:
unique ids, known transformations, and every §7.3 transformation covered by a case or a Pending entry.
"""
from __future__ import annotations

import importlib
import importlib.util
from dataclasses import dataclass, field
from typing import Callable

# The transformations of Part B §7.3 (key -> expectation, condensed), then the ones taken from the deferred lists of
# earlier work-package records (docs/dev/hep-statistics-plan/<WP>.md, development records; source repository only).
SECTION_7_3 = {
    "bin-reordering": "independent bins (covariance and response permuted alike): result unchanged",
    "monotonic-reparametrization": "likelihood-ratio, profile and FC endpoints transform with the map; Wald need not; "
                                   "equal-tailed credible intervals transform when the prior carries the Jacobian",
    "amplitude-scaling": "Gaussian/chi2 model linear in its amplitudes, data x c and covariance x c^2: amplitudes x c, "
                         "shape and location unchanged, chi2_min unchanged (not for Poisson counts)",
    "nll-doubling": "NLL doubled (data duplicated, nuisances fixed): MLE unchanged, Wald errors / sqrt(2), the profile "
                    "interval at Delta NLL = 0.5 equals the original one at 0.25 (not exact Poisson constructions)",
    "sample-splitting": "two independent subsamples fitted and combined give the full-sample result (large samples)",
    "component-label-swap": "symmetric two-component fit, both yields free: labels swapped, results swapped",
    "adjacent-cut-swap": "two commuting adjacent cuts swapped: final count unchanged, conditional efficiencies outside "
                         "the pair unchanged; independent cuts swap their efficiencies within errors",
}
DEFERRED = {
    "parameter-table-permutation": "R1b: Delta NLL and the MLE (by name) invariant under a permutation of the "
                                   "parameter table",
    "data-block-reordering": "R1b: data_sha256 invariant under a reordering of the data-block mapping",
    "multistart-start-permutation": "R7a: the best minimum of multistart invariant under a permutation of the starts",
}
TRANSFORMATIONS = {**SECTION_7_3, **DEFERRED}

# One dotted module name per line; packages append their own line (keep the trailing comma).
CASE_MODULES = (
    "tests.core.metamorphic_cases_t1",
    "tests.core.metamorphic_cases_tst3",
    "tests.core.metamorphic_cases_r10b",
    "tests.core.metamorphic_cases_sel3",
)


@dataclass(frozen=True)
class Case:
    id: str                                 # lower-case letters, digits and hyphens; unique over all case modules
    transformation: str                     # a key of TRANSFORMATIONS
    check: Callable                         # check(tc: unittest.TestCase) -> None, asserting with tc
    needs: tuple = field(default=())        # optional modules the case imports


@dataclass(frozen=True)
class Pending:
    transformation: str                     # a key of TRANSFORMATIONS
    owner: str                              # the work package expected to register a case
    reason: str


def missing(needs) -> list:
    """The optional modules of needs that cannot be imported."""
    return [m for m in needs if importlib.util.find_spec(m) is None]


def load(modules=CASE_MODULES) -> tuple[list, list]:
    """(cases, pending) of every registered case module, in registration order."""
    cases, pending = [], []
    for name in modules:
        mod = importlib.import_module(name)
        cases.extend(getattr(mod, "CASES", []))
        pending.extend(getattr(mod, "PENDING", []))
    return cases, pending
