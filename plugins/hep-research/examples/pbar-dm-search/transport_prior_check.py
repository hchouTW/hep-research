#!/usr/bin/env python3
"""The transport-prior gate of the p-bar/p dark-matter search (cr-flux-fits P2, criterion P2-1, route M).

Card §P2 step 1: transport parameters come from B/C, either fitted jointly in one likelihood or as a prior with the
full covariance of the C2 posterior; never a Gaussian on delta alone. Route M (decisions.md, escalation 76 (b);
VALIDATION.md CRFLUX-P2, "Transport route for P2-1"): each propagation family is held at its F1C-R16 point and its
full Fisher covariance block over its constrained provider transport coordinates is propagated to every prediction
through the Jacobian. This module refuses any transport-prior input that is not that:

  - a covariance that lacks a constrained coordinate of the family (BIG: ln(D0_cm2_s), delta, V_c_kms, R_break_gv,
    delta_below; SLIM: ln(D0_cm2_s), delta, R_break_gv, delta_below), or names a coordinate that is not one of them
    (BIG's V_A_kms is held at its point, not marginalised: its Jacobian column is reported, it has no Fisher sigma);
  - a covariance that lacks its off-diagonal terms: any off-diagonal element missing, null or exactly zero (an inverse
    Fisher block has no exact zeros; the smallest F1C correlation, SLIM delta x R_break, is 0.01, not 0), and, when the
    reference block of the family's F1C record is given, any element that differs from it by more than
    REFERENCE_RTOL x sqrt(C_ii C_jj);
  - a Gaussian on delta alone, in any form (kind "gaussian", per-parameter sigmas, or a 1 x 1 covariance on delta);
  - a matrix that is not square, finite, symmetric (relative REFERENCE_RTOL) and positive definite.
A joint fit (kind "joint-fit") is accepted when every constrained coordinate of the family is free in it.

Input (a JSON object):
  {"kind": "covariance", "family": "BIG", "coordinates": [...], "matrix": [[...], ...], "source": "..."}
  {"kind": "joint-fit", "family": "SLIM", "free": [...]}
The reference block is inv(fisher_full.matrix) of the family's F1C result restricted to its constrained coordinates
(covariance_from_fisher_full), the same block as Sigma_T of P2's design record.

API: transport_prior_problems(prior, family, reference=None) -> list of reasons (empty: accepted);
require_transport_prior(...) raises TransportPriorRefused with those reasons.
CLI: transport_prior_check.py PRIOR.json [--reference F1C_RESULT.json]
  prints {"status": "passed"|"rejected", "family", "problems"}; exit 0 accepted, 1 refused, 2 unreadable input.
Requires numpy. No provider run.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

REFERENCE_RTOL = 1e-6
DELTA = "delta"
# Route M families (VALIDATION.md CRFLUX-P2, rule P2-R4): the constrained provider transport coordinates of each F1C
# record (fit coordinates, as in its fisher_full), and the coordinates held at their point (not marginalised).
FAMILIES = {
    "BIG": {"record": "f1c/record/r16-BIG-6",
            "constrained": ["ln(D0_cm2_s)", "delta", "V_c_kms", "R_break_gv", "delta_below"],
            "held": ["V_A_kms"]},
    "SLIM": {"record": "f1c/record/r17-SLIM-final",
             "constrained": ["ln(D0_cm2_s)", "delta", "R_break_gv", "delta_below"],
             "held": []},
}


class TransportPriorRefused(ValueError):
    """A transport-prior input that is not the family's full covariance or a joint fit (P2-1)."""

    def __init__(self, family, problems):
        self.family, self.problems = family, list(problems)
        super().__init__(f"transport prior refused for family {family}: " + "; ".join(self.problems))


def d_transport(family: str) -> int:
    """d_T of the budget derivation: constrained coordinates plus the held ones (BIG 6, SLIM 4)."""
    fam = FAMILIES[family]
    return len(fam["constrained"]) + len(fam["held"])


def covariance_from_fisher_full(fisher_full: dict, family: str) -> dict:
    """The family's reference block: inv(fisher_full.matrix) over its constrained coordinates (a covariance prior)."""
    import numpy as np

    coords = list(fisher_full["coordinates"])
    missing = [c for c in FAMILIES[family]["constrained"] if c not in coords]
    if missing:
        raise ValueError(f"the fisher_full of the record lacks {missing}")
    cov = np.linalg.inv(np.asarray(fisher_full["matrix"], dtype=float))
    ix = [coords.index(c) for c in FAMILIES[family]["constrained"]]
    return {"kind": "covariance", "family": family, "coordinates": list(FAMILIES[family]["constrained"]),
            "matrix": cov[np.ix_(ix, ix)].tolist(), "source": f"inv(fisher_full) of {FAMILIES[family]['record']}"}


def _is_number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _delta_alone(prior: dict) -> bool:
    kind = prior.get("kind")
    if kind == "gaussian" or "sigma" in prior or "sigmas" in prior:
        return True
    return kind == "covariance" and prior.get("coordinates") == [DELTA]


def transport_prior_problems(prior, family: str | None = None, reference: dict | None = None) -> list[str]:
    """Reasons to refuse a transport-prior input for P2 (empty list: accepted). family defaults to prior['family']."""
    import numpy as np

    if not isinstance(prior, dict):
        return ["the transport prior must be an object"]
    family = family or prior.get("family")
    if family not in FAMILIES:
        return [f"unknown propagation family {family!r} (route M families: {sorted(FAMILIES)})"]
    if prior.get("family") not in (None, family):
        return [f"the prior is for family {prior.get('family')!r}, not {family!r}"]
    fam = FAMILIES[family]
    constrained, held = fam["constrained"], fam["held"]
    if _delta_alone(prior):
        return ["a Gaussian on delta alone is refused (card §P2 step 1, P2-1): give the family's full covariance over "
                f"{constrained} or fit transport jointly"]
    kind = prior.get("kind")
    if kind == "joint-fit":
        free = prior.get("free")
        if not isinstance(free, list):
            return ["a joint fit lists its free transport coordinates in 'free'"]
        missing = [c for c in constrained if c not in free]
        return [f"the joint fit leaves constrained coordinates fixed: {missing}"] if missing else []
    if kind != "covariance":
        return [f"kind {kind!r} is not a transport prior P2 accepts (covariance or joint-fit)"]

    coords, matrix = prior.get("coordinates"), prior.get("matrix")
    problems = []
    if not isinstance(coords, list) or not all(isinstance(c, str) for c in coords) or len(set(coords)) != len(coords):
        return ["'coordinates' must be a list of distinct coordinate names"]
    missing = [c for c in constrained if c not in coords]
    if missing:
        problems.append(f"the covariance lacks constrained coordinates of family {family}: {missing} (route M "
                        "propagates the full F1C block)")
    held_given = [c for c in coords if c in held]
    if held_given:
        problems.append(f"{held_given} are held at the family's point (no Fisher sigma in F1C), not marginalised")
    unknown = [c for c in coords if c not in constrained and c not in held]
    if unknown:
        problems.append(f"coordinates not in family {family}'s transport block: {unknown}")
    n = len(coords)
    if not isinstance(matrix, list) or len(matrix) != n or any(not isinstance(r, list) or len(r) != n for r in matrix):
        return problems + [f"'matrix' must be a {n} x {n} list of rows"]
    absent = [(coords[i], coords[j]) for i in range(n) for j in range(n) if i != j and matrix[i][j] is None]
    if absent:
        problems.append(f"the covariance lacks off-diagonal terms {absent[:4]}{' ...' if len(absent) > 4 else ''}")
    bad = [(i, j) for i in range(n) for j in range(n) if matrix[i][j] is not None and not _is_number(matrix[i][j])]
    if bad or absent:
        return problems + ([f"non-numeric or non-finite matrix elements at {bad[:4]}"] if bad else [])
    c = np.asarray(matrix, dtype=float)
    scale = np.sqrt(np.abs(np.outer(np.diag(c), np.diag(c))))
    if np.any(np.diag(c) <= 0):
        problems.append("every diagonal variance must be positive")
        return problems
    zero = [(coords[i], coords[j]) for i in range(n) for j in range(i + 1, n) if c[i, j] == 0.0 and c[j, i] == 0.0]
    if zero:
        what = "all its off-diagonal terms (a diagonal covariance)" if len(zero) == n * (n - 1) // 2 else \
            f"off-diagonal terms {zero[:4]}{' ...' if len(zero) > 4 else ''}"
        problems.append(f"the covariance lacks {what}: route M needs the full Fisher block with its correlations")
    if np.any(np.abs(c - c.T) > REFERENCE_RTOL * scale):
        problems.append(f"the covariance is not symmetric (relative {REFERENCE_RTOL})")
    else:
        try:
            np.linalg.cholesky(0.5 * (c + c.T))
        except np.linalg.LinAlgError:
            problems.append("the covariance is not positive definite")
    if reference is not None and not problems:
        ref_coords = list(reference["coordinates"])
        if sorted(ref_coords) != sorted(coords):
            problems.append(f"the reference block covers {ref_coords}, the prior {coords}")
        else:
            r = np.asarray(reference["matrix"], dtype=float)
            perm = [ref_coords.index(x) for x in coords]
            r = r[np.ix_(perm, perm)]
            dev = np.abs(c - r) / np.sqrt(np.outer(np.diag(r), np.diag(r)))
            if np.any(dev > REFERENCE_RTOL):
                i, j = np.unravel_index(int(np.argmax(dev)), dev.shape)
                problems.append(f"the covariance differs from the family's F1C reference block (largest at "
                                f"{coords[i]} x {coords[j]}: {dev[i, j]:.3g} x sqrt(C_ii C_jj); off-diagonal terms "
                                "dropped or altered)")
    return problems


def require_transport_prior(prior, family: str | None = None, reference: dict | None = None) -> dict:
    """The prior if accepted; else TransportPriorRefused."""
    problems = transport_prior_problems(prior, family, reference)
    if problems:
        raise TransportPriorRefused(family or (prior.get("family") if isinstance(prior, dict) else None), problems)
    return prior


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("prior", type=Path, help="transport-prior JSON (see the module docstring)")
    ap.add_argument("--family", choices=sorted(FAMILIES), help="the family (default: the prior's 'family')")
    ap.add_argument("--reference", type=Path,
                    help="the family's F1C result.json (fits[0].fisher_full) to compare the block with")
    args = ap.parse_args(argv)
    try:
        prior = json.loads(args.prior.read_text(encoding="utf-8"))
        family = args.family or (prior.get("family") if isinstance(prior, dict) else None)
        reference = None
        if args.reference:
            doc = json.loads(args.reference.read_text(encoding="utf-8"))
            fits = doc.get("fits") if isinstance(doc, dict) else None
            reference = covariance_from_fisher_full((fits[0] if fits else doc)["fisher_full"], family)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        print(json.dumps({"status": "rejected", "error": f"{type(exc).__name__}: {exc}"}))
        return 2
    problems = transport_prior_problems(prior, family, reference)
    print(json.dumps({"status": "rejected" if problems else "passed", "family": family, "problems": problems},
                     indent=1))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
